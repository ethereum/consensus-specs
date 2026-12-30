from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_all_phases_from_to,
    with_presets,
)
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.constants import (
    ALTAIR,
    IZAR,
    MINIMAL,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    get_genesis_forkchoice_store_and_block,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_far_future_slots,
    get_filename,
    get_seen,
    run_validate_gossip,
    wrap_genesis_block,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block, transition_to
from eth_consensus_specs.utils import bls


def get_sync_committee_member(spec, state):
    """Find a validator that is in the current sync committee and return (index, subnet_id)."""
    for validator_index in range(len(state.validators)):
        subnets = spec.compute_subnets_for_sync_committee(state, state.slot, validator_index)
        if len(subnets) > 0:
            return validator_index, next(iter(subnets))
    raise Exception("No sync committee member found")


def create_valid_sync_committee_message(spec, state, validator_index, slot=None, block_root=None):
    """Create a valid SyncCommitteeMessage."""
    if slot is None:
        slot = state.slot
    if block_root is None:
        block_root = spec.Root()

    epoch = spec.compute_epoch_at_slot(slot)
    domain = spec.get_domain(state, spec.DOMAIN_SYNC_COMMITTEE, epoch)
    signing_root = spec.compute_signing_root(block_root, domain)
    signature = bls.Sign(privkeys[validator_index], signing_root)

    return spec.SyncCommitteeMessage(
        slot=slot,
        beacon_block_root=block_root,
        validator_index=validator_index,
        signature=signature,
    )


@with_all_phases_from_to(ALTAIR, IZAR)
@spec_state_test
@always_bls
def test_gossip_sync_committee_message__valid(spec, state):
    """Test that a valid sync committee message passes gossip validation."""
    yield "topic", "meta", "sync_committee"
    yield "state", state
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    validator_index, subnet_id = get_sync_committee_member(spec, state)
    message = create_valid_sync_committee_message(spec, state, validator_index)

    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        sync_committee_message=message,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
    )
    assert result == "valid"
    assert reason is None

    yield (
        "messages",
        "meta",
        [
            {
                "current_time_ms": int(current_time_ms),
                "subnet_id": int(subnet_id),
                "message": get_filename(message),
                "expected": "valid",
            }
        ],
    )


@with_all_phases_from_to(ALTAIR, IZAR)
@spec_state_test
@always_bls
@with_presets([MINIMAL])
def test_gossip_sync_committee_message__missed_period_boundary_slot(spec, state):
    """Select the subnet for the message slot when the head is one slot behind it."""
    yield "topic", "meta", "sync_committee"

    period_length = spec.Uint64(spec.EPOCHS_PER_SYNC_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    message_slot = 2 * period_length - 1
    genesis_state = state.copy()
    store, genesis_block = get_genesis_forkchoice_store_and_block(spec, genesis_state)
    anchor = state_transition_and_sign_block(
        spec, state, build_empty_block(spec, state, message_slot - 1)
    )
    yield "state", genesis_state
    assert anchor.message.parent_root == genesis_block.hash_tree_root()
    signed_genesis = wrap_genesis_block(spec, genesis_block)
    yield get_filename(signed_genesis), signed_genesis
    yield get_filename(anchor), anchor
    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_genesis)},
            {"block": get_filename(anchor)},
        ],
    )

    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, anchor.message.slot))
    spec.on_block(store, anchor)
    assert spec.get_head(store).root == anchor.message.hash_tree_root()
    assert store.block_states[anchor.message.hash_tree_root()] == state
    duty_state = state.copy()
    transition_to(spec, duty_state, message_slot)
    assert state.current_sync_committee != state.next_sync_committee

    new_only = None
    old_only = None
    for validator_index in range(len(state.validators)):
        old_subnets = spec.compute_subnets_for_sync_committee(state, state.slot, validator_index)
        new_subnets = spec.compute_subnets_for_sync_committee(
            duty_state, duty_state.slot, validator_index
        )
        if new_only is None and new_subnets - old_subnets:
            new_only = validator_index, next(iter(new_subnets - old_subnets))
        if old_only is None and old_subnets - new_subnets:
            old_only = validator_index, next(iter(old_subnets - new_subnets))
        if new_only is not None and old_only is not None:
            break
    assert new_only is not None
    assert old_only is not None

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, message_slot) + 500
    seen = get_seen(spec)
    messages = []
    for (validator_index, subnet_id), expected, expected_reason in (
        (new_only, "valid", None),
        (old_only, "reject", "subnet_id is not valid for the validator"),
    ):
        message = create_valid_sync_committee_message(
            spec,
            state,
            validator_index,
            slot=message_slot,
            block_root=anchor.message.hash_tree_root(),
        )
        yield get_filename(message), message
        result, reason = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            sync_committee_message=message,
            current_time_ms=current_time_ms,
            subnet_id=subnet_id,
        )
        assert (result, reason) == (expected, expected_reason)
        messages.append(
            {
                "current_time_ms": int(current_time_ms),
                "subnet_id": int(subnet_id),
                "message": get_filename(message),
                "expected": expected,
                **({"reason": reason} if reason is not None else {}),
            }
        )
    yield "messages", "meta", messages


@with_all_phases_from_to(ALTAIR, IZAR)
@spec_state_test
def test_gossip_sync_committee_message__ignore_future_slot(spec, state):
    """Test that a sync committee message from a future slot is ignored."""
    yield "topic", "meta", "sync_committee"
    yield "state", state
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    validator_index, subnet_id = get_sync_committee_member(spec, state)

    # Create message for a future slot
    future_slot = state.slot + 1
    message = create_valid_sync_committee_message(spec, state, validator_index, slot=future_slot)

    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        sync_committee_message=message,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
    )
    assert result == "ignore"
    assert reason == "message is not for the current slot"

    yield (
        "messages",
        "meta",
        [
            {
                "current_time_ms": int(current_time_ms),
                "subnet_id": int(subnet_id),
                "message": get_filename(message),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(ALTAIR, IZAR)
@spec_state_test
def test_gossip_sync_committee_message__ignore_far_future_slot(spec, state):
    """Test that messages at slots whose start time overflows are ignored."""
    yield "topic", "meta", "sync_committee"
    yield "state", state
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    validator_index, subnet_id = get_sync_committee_member(spec, state)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    messages = []
    for slot in get_far_future_slots(spec):
        message = create_valid_sync_committee_message(spec, state, validator_index, slot=slot)

        yield get_filename(message), message

        result, reason = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            sync_committee_message=message,
            current_time_ms=current_time_ms,
            subnet_id=subnet_id,
        )
        assert result == "ignore"
        assert reason == "message is not for the current slot"
        messages.append(
            {
                "current_time_ms": int(current_time_ms),
                "subnet_id": int(subnet_id),
                "message": get_filename(message),
                "expected": "ignore",
                "reason": reason,
            }
        )

    yield "messages", "meta", messages


@with_all_phases_from_to(ALTAIR, IZAR)
@spec_state_test
def test_gossip_sync_committee_message__ignore_past_slot(spec, state):
    """Test that a sync committee message from a past slot is ignored."""
    yield "topic", "meta", "sync_committee"

    anchor_state = state.copy()
    yield "state", anchor_state
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    validator_index, subnet_id = get_sync_committee_member(spec, state)

    # Advance state so there's a past slot (gap >= 2 needed to exceed MAXIMUM_GOSSIP_CLOCK_DISPARITY)
    transition_to(spec, state, state.slot + 3)

    # Create message for a past slot
    past_slot = state.slot - 2
    message = create_valid_sync_committee_message(spec, state, validator_index, slot=past_slot)

    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        sync_committee_message=message,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
    )
    assert result == "ignore"
    assert reason == "message is not for the current slot"

    yield (
        "messages",
        "meta",
        [
            {
                "current_time_ms": int(current_time_ms),
                "subnet_id": int(subnet_id),
                "message": get_filename(message),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(ALTAIR, IZAR)
@spec_state_test
def test_gossip_sync_committee_message__reject_wrong_subnet(spec, state):
    """Test that a sync committee message on the wrong subnet is rejected."""
    yield "topic", "meta", "sync_committee"
    yield "state", state
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    validator_index, correct_subnet_id = get_sync_committee_member(spec, state)
    message = create_valid_sync_committee_message(spec, state, validator_index)

    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    # Use a wrong subnet_id
    wrong_subnet_id = (correct_subnet_id + 1) % spec.SYNC_COMMITTEE_SUBNET_COUNT

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        sync_committee_message=message,
        current_time_ms=current_time_ms,
        subnet_id=wrong_subnet_id,
    )
    assert result == "reject"
    assert reason == "subnet_id is not valid for the validator"

    yield (
        "messages",
        "meta",
        [
            {
                "current_time_ms": int(current_time_ms),
                "subnet_id": int(wrong_subnet_id),
                "message": get_filename(message),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(ALTAIR, IZAR)
@spec_state_test
def test_gossip_sync_committee_message__reject_validator_index_out_of_range(spec, state):
    """Test that a sync committee message with validator index out of range is rejected."""
    yield "topic", "meta", "sync_committee"
    yield "state", state
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    validator_index, subnet_id = get_sync_committee_member(spec, state)
    message = create_valid_sync_committee_message(spec, state, validator_index)

    message.validator_index = len(state.validators)

    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        sync_committee_message=message,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
    )
    assert result == "reject"
    assert reason == "validator index out of range"

    yield (
        "messages",
        "meta",
        [
            {
                "current_time_ms": int(current_time_ms),
                "subnet_id": int(subnet_id),
                "message": get_filename(message),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(ALTAIR, IZAR)
@spec_state_test
def test_gossip_sync_committee_message__ignore_duplicate(spec, state):
    """Test that a duplicate sync committee message is ignored."""
    yield "topic", "meta", "sync_committee"
    yield "state", state
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    messages = []
    seen = get_seen(spec)
    validator_index, subnet_id = get_sync_committee_member(spec, state)
    message = create_valid_sync_committee_message(spec, state, validator_index)

    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    # First validation should pass
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        sync_committee_message=message,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "subnet_id": int(subnet_id),
            "message": get_filename(message),
            "expected": "valid",
        }
    )

    # Second validation should be ignored
    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        sync_committee_message=message,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
    )
    assert result == "ignore"
    assert reason == "already seen message from this validator for this slot and subnet"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "subnet_id": int(subnet_id),
            "message": get_filename(message),
            "expected": "ignore",
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_all_phases_from_to(ALTAIR, IZAR)
@spec_state_test
@always_bls
def test_gossip_sync_committee_message__reject_invalid_signature(spec, state):
    """Test that a sync committee message with invalid signature is rejected."""
    yield "topic", "meta", "sync_committee"
    yield "state", state
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    validator_index, subnet_id = get_sync_committee_member(spec, state)

    # Create message with wrong key
    block_root = spec.Root()
    epoch = spec.compute_epoch_at_slot(state.slot)
    domain = spec.get_domain(state, spec.DOMAIN_SYNC_COMMITTEE, epoch)
    signing_root = spec.compute_signing_root(block_root, domain)
    # Sign with a different validator's key
    wrong_key = privkeys[(validator_index + 1) % len(privkeys)]
    signature = bls.Sign(wrong_key, signing_root)

    message = spec.SyncCommitteeMessage(
        slot=state.slot,
        beacon_block_root=block_root,
        validator_index=validator_index,
        signature=signature,
    )

    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        sync_committee_message=message,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
    )
    assert result == "reject"
    assert reason == "invalid sync committee message signature"

    yield (
        "messages",
        "meta",
        [
            {
                "current_time_ms": int(current_time_ms),
                "subnet_id": int(subnet_id),
                "message": get_filename(message),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(ALTAIR, IZAR)
@spec_state_test
@always_bls
def test_gossip_sync_committee_message__valid_pre_fork_head_state(spec, state):
    """
    Test that a message signed with the fork version of its slot is valid while the head
    state still has the previous fork version, as after a missed first slot of a fork.
    """
    # The head state has not gone through the fork of the message's slot
    head_state = state.copy()
    head_state.fork.current_version = head_state.fork.previous_version

    yield "topic", "meta", "sync_committee"
    yield "state", head_state
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, head_state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    validator_index, subnet_id = get_sync_committee_member(spec, state)
    message = create_valid_sync_committee_message(
        spec, state, validator_index, block_root=anchor_block.hash_tree_root()
    )
    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot) + 500
    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        sync_committee_message=message,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
    )
    assert result == "valid"
    assert reason is None

    yield (
        "messages",
        "meta",
        [
            {
                "current_time_ms": int(current_time_ms),
                "subnet_id": int(subnet_id),
                "message": get_filename(message),
                "expected": "valid",
            }
        ],
    )
