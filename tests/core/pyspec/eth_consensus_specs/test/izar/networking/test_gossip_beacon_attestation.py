from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    to_single_attestation,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.izar.fork import advance_to_fork
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    next_slot,
    state_transition_and_sign_block,
)


def get_subnet(spec, state, attestation):
    committees_per_slot = spec.get_committee_count_per_slot(state, attestation.data.target.epoch)
    return spec.compute_subnet_for_attestation(
        committees_per_slot, attestation.data.slot, attestation.committee_index
    )


def validate(spec, seen, store, attestation, subnet_id, current_time_ms):
    """
    Validate ``attestation``, received on ``subnet_id`` at ``current_time_ms``.
    Return the spec's result and reason, and the ``messages`` entry recording
    them as the expected result.
    """
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    message = {
        "subnet_id": int(subnet_id),
        "current_time_ms": int(current_time_ms),
        "message": get_filename(attestation),
        "expected": result,
    }
    if reason is not None:
        message["reason"] = reason
    return result, reason, message


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_attestation__ignore_target_older_than_head_state_holds(spec, state):
    """
    An attestation whose target is three epochs before the head state's is
    ignored as not current or previous, before any committee is read: the head
    state no longer holds that epoch's attesting set.
    """
    yield "topic", "meta", "beacon_attestation"
    old_state = state.copy()
    for _ in range(3):
        next_epoch(spec, state)
    store, signed_anchor = get_store_from_state(spec, state)
    # A vote for the store's anchor, signed by a member of a committee of the
    # target epoch
    attestation = get_valid_attestation(
        spec, old_state, beacon_block_root=store.justified_checkpoint.root, signed=False
    )
    attestation = to_single_attestation(spec, old_state, attestation)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot) + 500
    yield "state", state
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]
    yield get_filename(attestation), attestation

    result, reason, message = validate(
        spec, get_seen(spec), store, attestation, spec.SubnetID(0), current_time_ms
    )

    assert result == "ignore"
    assert reason == "attestation epoch is not current or previous epoch"
    yield "messages", "meta", [message]


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_attestation__valid_two_epochs_after_head_state(spec, state):
    """
    After a fully empty epoch the head state is two epochs behind the store.
    An attestation for the current epoch reads its committee from the state of
    the attested block, here the head, processed to the target epoch, and is valid.
    """
    yield "topic", "meta", "beacon_attestation"
    next_epoch(spec, state)
    store, signed_anchor = get_store_from_state(spec, state)
    head_root = spec.get_head(store).root
    future = state.copy()
    spec.process_slots(future, future.slot + 2 * spec.SLOTS_PER_EPOCH)
    attestation = to_single_attestation(
        spec,
        future,
        get_valid_attestation(spec, future, beacon_block_root=head_root, signed=False),
    )
    assert spec.get_current_epoch(state) + 2 == attestation.data.target.epoch
    current_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot) + 500
    )
    yield "state", state
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]
    yield get_filename(attestation), attestation

    result, reason, message = validate(
        spec,
        get_seen(spec),
        store,
        attestation,
        get_subnet(spec, future, attestation),
        current_time_ms,
    )

    assert result == "valid", reason
    yield "messages", "meta", [message]


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_attestation__ignore_two_epochs_back_within_clock_disparity(spec, state):
    """
    In the first ``MAXIMUM_GOSSIP_CLOCK_DISPARITY`` of epoch H the clock still
    admits a target of H - 2 as previous, but the attested block's state of epoch H
    no longer holds that epoch's attesting set, so the attestation is ignored.
    """
    yield "topic", "meta", "beacon_attestation"
    old_state = state.copy()
    for _ in range(2):
        next_epoch(spec, state)
    store, signed_anchor = get_store_from_state(spec, state)
    # A vote for the store's anchor, signed by a member of a committee of the
    # target epoch
    attestation = get_valid_attestation(
        spec, old_state, beacon_block_root=store.justified_checkpoint.root, signed=False
    )
    attestation = to_single_attestation(spec, old_state, attestation)
    assert attestation.data.target.epoch + 2 == spec.get_current_epoch(state)
    start_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    yield "state", state
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]
    yield get_filename(attestation), attestation

    seen = get_seen(spec)
    messages = []
    for offset in (0, spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY):
        result, reason, message = validate(
            spec, seen, store, attestation, spec.SubnetID(0), start_ms + offset
        )
        assert result == "ignore", (offset, result, reason)
        assert reason == "attestation epoch is older than the attested block's previous epoch"
        messages.append(message)
    yield "messages", "meta", messages


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_attestation__valid_target_one_epoch_before_head_state(spec, state):
    """
    At the start of epoch H, with the head block in H, an attestation of the
    previous epoch H - 1 for a block of that epoch is valid. Every epoch
    boundary carries such attestations.
    """
    yield "topic", "meta", "beacon_attestation"
    yield "state", state
    store, signed_anchor = get_store_from_state(spec, state)
    anchor_root = signed_anchor.message.hash_tree_root()
    # An attestation in the second slot of the anchor's epoch, voting for the anchor
    attesting = state.copy()
    next_slot(spec, attesting)
    attestation = get_valid_attestation(
        spec, attesting, slot=attesting.slot, beacon_block_root=anchor_root, signed=False
    )
    attestation.data.target.root = anchor_root
    attestation = to_single_attestation(spec, attesting, attestation)
    # A head block at the start of the next epoch
    head_state = state.copy()
    next_epoch_slot = spec.compute_start_slot_at_epoch(spec.get_current_epoch(state) + 1)
    spec.process_slots(head_state, next_epoch_slot - 1)
    block = build_empty_block_for_next_slot(spec, head_state)
    signed_block = state_transition_and_sign_block(spec, head_state, block)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block.slot) + 500
    spec.on_tick(store, current_time_ms)
    spec.on_block(store, signed_block)
    head = store.block_states[spec.get_head(store).root]
    assert attestation.data.target.epoch + 1 == spec.get_current_epoch(head)
    yield get_filename(signed_anchor), signed_anchor
    yield get_filename(signed_block), signed_block
    yield (
        "blocks",
        "meta",
        [{"block": get_filename(signed_anchor)}, {"block": get_filename(signed_block)}],
    )
    yield get_filename(attestation), attestation

    result, reason, message = validate(
        spec,
        get_seen(spec),
        store,
        attestation,
        get_subnet(spec, head, attestation),
        current_time_ms,
    )

    assert result == "valid", reason
    yield "messages", "meta", [message]


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_attestation__committee_from_attested_block_not_checkpoint_state(spec, state):
    """
    The committees of the target epoch come from the state of the attested block,
    here the head, not from the justified checkpoint state. The head block's
    RANDAO reveal changes the committees of the epoch after next, so an
    attestation of that epoch from a member of only the head state's committee is
    valid, and one from a member of only the checkpoint state's committee is
    rejected.
    """
    yield "topic", "meta", "beacon_attestation"
    yield "state", state
    store, signed_anchor = get_store_from_state(spec, state)
    # The head block, in the second slot
    head_state = state.copy()
    block = build_empty_block_for_next_slot(spec, head_state)
    signed_block = state_transition_and_sign_block(spec, head_state, block)
    head_root = signed_block.message.hash_tree_root()
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, block.slot))
    spec.on_block(store, signed_block)
    assert spec.get_head(store).root == head_root
    yield get_filename(signed_anchor), signed_anchor
    yield get_filename(signed_block), signed_block
    yield (
        "blocks",
        "meta",
        [{"block": get_filename(signed_anchor)}, {"block": get_filename(signed_block)}],
    )

    # The first committee of the epoch after next, from the head state and
    # from the checkpoint state, which is both the justified and the finalized
    target_epoch = spec.get_current_epoch(head_state) + 2
    slot = spec.compute_start_slot_at_epoch(target_epoch)
    attesting = head_state.copy()
    spec.process_slots(attesting, slot)
    head_committee = spec.get_beacon_committee(attesting, slot, spec.CommitteeIndex(0))
    assert store.justified_checkpoint == store.finalized_checkpoint
    assert store.justified_checkpoint.root != head_root
    checkpoint_state = spec.get_checkpoint_state(store, store.justified_checkpoint).copy()
    spec.process_slots(checkpoint_state, slot)
    checkpoint_committee = spec.get_beacon_committee(checkpoint_state, slot, spec.CommitteeIndex(0))
    head_only = [index for index in head_committee if index not in checkpoint_committee]
    checkpoint_only = [index for index in checkpoint_committee if index not in head_committee]
    assert len(head_only) > 0
    assert len(checkpoint_only) > 0

    attestation = get_valid_attestation(
        spec, attesting, slot=slot, beacon_block_root=head_root, signed=False
    )
    assert attestation.data.target.root == head_root
    head_member = to_single_attestation(spec, attesting, attestation, attester_index=head_only[0])
    checkpoint_member = to_single_attestation(
        spec, attesting, attestation, attester_index=checkpoint_only[0]
    )
    yield get_filename(head_member), head_member
    yield get_filename(checkpoint_member), checkpoint_member
    subnet_id = get_subnet(spec, attesting, head_member)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, slot) + 500

    seen = get_seen(spec)
    result, reason, valid_message = validate(
        spec, seen, store, head_member, subnet_id, current_time_ms
    )
    assert result == "valid", reason
    result, reason, reject_message = validate(
        spec, seen, store, checkpoint_member, subnet_id, current_time_ms
    )
    assert result == "reject"
    assert reason == "attester is not a member of the committee"
    yield "messages", "meta", [valid_message, reject_message]


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_gossip_beacon_attestation__ignore_epoch_before_upgrade(spec, state):
    """
    In the upgrade epoch, an attestation of the last slot before the upgrade is
    of the previous epoch. It is ignored before any committee is read: the state
    holds no attesting set to draw that epoch's committees from.
    """
    yield "topic", "meta", "beacon_attestation"
    old_state = state.copy()
    fork_slot = spec.compute_start_slot_at_epoch(spec.config.IZAR_FORK_EPOCH)
    spec.process_slots(old_state, fork_slot - 1)
    advance_to_fork(spec, state)
    # Sign with the fork version that the state gives for the attestation's epoch
    old_state.fork = state.fork
    store, signed_anchor = get_store_from_state(spec, state)
    # A vote for the store's anchor, signed by a member of a committee of the
    # target epoch
    attestation = get_valid_attestation(
        spec, old_state, beacon_block_root=store.justified_checkpoint.root, signed=False
    )
    attestation = to_single_attestation(spec, old_state, attestation)
    assert attestation.data.target.epoch == spec.get_previous_epoch(state)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot) + 500
    yield "state", state
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]
    yield get_filename(attestation), attestation

    result, reason, message = validate(
        spec, get_seen(spec), store, attestation, spec.SubnetID(0), current_time_ms
    )

    assert result == "ignore"
    assert reason == "attestation epoch is before the izar upgrade"
    yield "messages", "meta", [message]
