from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    to_single_attestation,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.gossip import (
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    next_slot,
    state_transition_and_sign_block,
)


def validate(spec, store, attestation, state):
    committees_per_slot = spec.get_committee_count_per_slot(state, attestation.data.target.epoch)
    subnet_id = spec.compute_subnet_for_attestation(
        committees_per_slot, attestation.data.slot, attestation.committee_index
    )
    current_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot) + 500
    )
    return run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )


@with_phases([PQ])
@spec_state_test
def test_gossip_beacon_attestation__ignore_target_older_than_head_state_holds(spec, state):
    """
    An attestation whose target is two epochs before the head state's is
    ignored as not current or previous, before any committee is read: the head
    state no longer holds that epoch's attesting set.
    """
    old_state = state.copy()
    for _ in range(3):
        next_epoch(spec, state)
    attestation = to_single_attestation(
        spec, old_state, get_valid_attestation(spec, old_state, signed=False)
    )
    store, _ = get_store_from_state(spec, state)
    attestation.data.beacon_block_root = store.justified_checkpoint.root
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot) + 500

    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=spec.SubnetID(0),
        block_payload_statuses={},
    )

    assert result == "ignore"
    assert reason == "attestation epoch is not current or previous epoch"
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_gossip_beacon_attestation__valid_two_epochs_after_head_state(spec, state):
    """
    After a fully empty epoch the head state is two epochs behind the store.
    An attestation for the current epoch reads its committee from the head
    state processed to the target epoch, and is valid.
    """
    next_epoch(spec, state)
    store, _ = get_store_from_state(spec, state)
    head_root = spec.get_head(store).root
    future = state.copy()
    spec.process_slots(future, future.slot + 2 * spec.SLOTS_PER_EPOCH)
    attestation = to_single_attestation(
        spec,
        future,
        get_valid_attestation(spec, future, beacon_block_root=head_root, signed=False),
    )
    assert spec.get_current_epoch(state) + 2 == attestation.data.target.epoch

    result, reason = validate(spec, store, attestation, future)

    assert result == "valid", reason
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_gossip_beacon_attestation__ignore_two_epochs_back_within_clock_disparity(spec, state):
    """
    In the first ``MAXIMUM_GOSSIP_CLOCK_DISPARITY`` of epoch H the clock still
    admits a target of H - 2 as previous, but the head state of epoch H no
    longer holds that epoch's attesting set, so the attestation is ignored.
    """
    old_state = state.copy()
    for _ in range(2):
        next_epoch(spec, state)
    attestation = to_single_attestation(
        spec, old_state, get_valid_attestation(spec, old_state, signed=False)
    )
    store, _ = get_store_from_state(spec, state)
    attestation.data.beacon_block_root = store.justified_checkpoint.root
    assert attestation.data.target.epoch + 2 == spec.get_current_epoch(state)
    start_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    for offset in (0, spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY):
        result, reason = run_validate_gossip(
            spec,
            seen=get_seen(spec),
            store=store,
            attestation=attestation,
            current_time_ms=start_ms + offset,
            subnet_id=spec.SubnetID(0),
            block_payload_statuses={},
        )
        assert result == "ignore", (offset, result, reason)
        assert reason == "attestation epoch is older than the head state's previous epoch"
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_gossip_beacon_attestation__valid_target_one_epoch_before_head_state(spec, state):
    """
    At the start of epoch H, with the head block in H, an attestation of the
    previous epoch H - 1 is valid: the head state still holds that epoch's
    attesting set. Every epoch boundary carries such attestations.
    """
    store, anchor = get_store_from_state(spec, state)
    anchor_root = anchor.message.hash_tree_root()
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
    committees_per_slot = spec.get_committee_count_per_slot(head, attestation.data.target.epoch)

    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=spec.compute_subnet_for_attestation(
            committees_per_slot, attestation.data.slot, attestation.committee_index
        ),
        block_payload_statuses={},
    )

    assert result == "valid", reason
    yield "post", None
