from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test_with_matching_config,
    with_gloas_and_later,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.fork_choice import (
    get_genesis_forkchoice_store_and_block,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    import_diverged_branches,
    run_validate_gossip,
    setup_store_with_failed_block,
    wrap_genesis_block,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import (
    get_dummy_signature,
    sign,
)
from eth_consensus_specs.test.helpers.state import next_slot, state_transition_and_sign_block


def setup_store_with_one_block(spec, state):
    """
    Build the genesis store, then apply one block at the next slot so that we
    have a known beacon_block_root the PTC can attest to.
    """
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    block = build_empty_block_for_next_slot(spec, state)
    signed_block = state_transition_and_sign_block(spec, state, block)
    block_root = signed_block.message.hash_tree_root()
    store.blocks[block_root] = signed_block.message
    store.block_states[block_root] = state.copy()
    return store, [signed_anchor, signed_block], block_root


def build_payload_attestation_message(
    spec,
    state,
    slot,
    beacon_block_root,
    validator_index,
    payload_present=True,
    valid_signature=True,
):
    """Construct a PayloadAttestationMessage signed by ``validator_index``."""
    data = spec.PayloadAttestationData(
        beacon_block_root=beacon_block_root,
        slot=slot,
        payload_present=payload_present,
        blob_data_available=True,
    )
    message = spec.PayloadAttestationMessage(
        validator_index=validator_index,
        data=data,
        signature=get_dummy_signature(spec),
    )
    if valid_signature:
        domain = spec.get_domain(state, spec.DOMAIN_PTC_ATTESTER, spec.compute_epoch_at_slot(slot))
        signing_root = spec.compute_signing_root(data, domain)
        message.signature = sign(spec, privkeys[validator_index], signing_root)
    return message


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__valid(spec, state):
    """A PayloadAttestationMessage from a PTC member for the current slot passes."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    message = build_payload_attestation_message(
        spec, state, state.slot, block_root, validator_index
    )
    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__ignore_not_current_slot(spec, state):
    """A message whose slot is not the current slot is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    message = build_payload_attestation_message(
        spec, state, state.slot, block_root, validator_index
    )
    yield get_filename(message), message

    # Use a current_time well past the message's slot.
    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, state.slot
    ) + spec.seconds_to_milliseconds(1000)
    messages = []

    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "payload attestation is not for the current slot"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__valid_slot_at_lower_disparity(spec, state):
    """A message validated exactly at the lower clock-disparity edge is valid."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    message = build_payload_attestation_message(
        spec, state, state.slot, block_root, validator_index
    )
    yield get_filename(message), message

    # Lower edge: start(slot) - MAXIMUM_GOSSIP_CLOCK_DISPARITY is the earliest
    # time still counted as the current slot.
    current_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
        - spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY
    )
    messages = []

    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__ignore_slot_outside_lower_disparity(spec, state):
    """A message 1ms before the lower clock-disparity edge is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    message = build_payload_attestation_message(
        spec, state, state.slot, block_root, validator_index
    )
    yield get_filename(message), message

    current_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
        - spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY
        - 1
    )
    messages = []

    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "payload attestation is not for the current slot"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__valid_slot_at_upper_disparity(spec, state):
    """A message validated exactly at the upper clock-disparity edge is valid."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    message = build_payload_attestation_message(
        spec, state, state.slot, block_root, validator_index
    )
    yield get_filename(message), message

    # Upper edge: start(slot + 1) + MAXIMUM_GOSSIP_CLOCK_DISPARITY is the latest
    # time still counted as the current slot.
    current_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, spec.Slot(state.slot + 1))
        + spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY
    )
    messages = []

    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__ignore_slot_outside_upper_disparity(spec, state):
    """A message 1ms past the upper clock-disparity edge is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    message = build_payload_attestation_message(
        spec, state, state.slot, block_root, validator_index
    )
    yield get_filename(message), message

    current_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, spec.Slot(state.slot + 1))
        + spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY
        + 1
    )
    messages = []

    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "payload attestation is not for the current slot"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__ignore_duplicate(spec, state):
    """The second valid message from the same validator for the same slot is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    message = build_payload_attestation_message(
        spec, state, state.slot, block_root, validator_index
    )
    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
        }
    )

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "already seen payload attestation from this validator"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__ignore_block_unseen(spec, state):
    """A message attesting to an unknown beacon block is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, _ = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    unknown_root = spec.Root(b"\xee" * 32)
    message = build_payload_attestation_message(
        spec, state, state.slot, unknown_root, validator_index
    )
    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "payload attestation's block has not been seen"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__reject_validator_not_in_ptc(spec, state):
    """A message from a validator not in the PTC is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = set(spec.get_ptc(state, state.slot))
    outsider = next(spec.ValidatorIndex(i) for i in range(len(state.validators)) if i not in ptc)
    message = build_payload_attestation_message(spec, state, state.slot, block_root, outsider)
    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "validator is not in the payload timeliness committee"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
@always_bls
def test_gossip_payload_attestation_message__reject_invalid_signature(spec, state):
    """A message with an invalid signature is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    message = build_payload_attestation_message(
        spec, state, state.slot, block_root, validator_index, valid_signature=False
    )
    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "invalid payload attestation signature"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__reject_block_failed_validation(spec, state):
    """A message whose block failed validation is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, signed_anchor, signed_block = setup_store_with_failed_block(spec, state)
    block_root = signed_block.message.hash_tree_root()
    yield "state", anchor_state
    yield get_filename(signed_anchor), signed_anchor
    yield get_filename(signed_block), signed_block
    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {"block": get_filename(signed_block), "failed": True},
        ],
    )

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    message = build_payload_attestation_message(
        spec, state, state.slot, block_root, validator_index
    )
    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "payload attestation's block failed validation"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__reject_validator_index_out_of_range(spec, state):
    """A message whose validator index is past the validator registry is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    store, blocks, block_root = setup_store_with_one_block(spec, state)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    out_of_range_index = spec.ValidatorIndex(len(state.validators))
    # Build the message by hand because build_payload_attestation_message indexes
    # into privkeys for signing, which would fail for an out-of-range index.
    data = spec.PayloadAttestationData(
        beacon_block_root=block_root,
        slot=state.slot,
        payload_present=True,
        blob_data_available=True,
    )
    message = spec.PayloadAttestationMessage(
        validator_index=out_of_range_index,
        data=data,
        signature=get_dummy_signature(spec),
    )
    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "validator index out of range"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_payload_attestation_message__ignore_block_not_at_assigned_slot(spec, state):
    """A PTC message whose block.slot does not equal data.slot is ignored (assigned slot was empty)."""
    anchor_state = state.copy()
    yield "topic", "meta", "payload_attestation_message"

    # Apply a block at slot 1, advance state to slot 2 without applying a block
    # there. The PTC member for slot 2 would attest against the slot-1 block,
    # which the gossip rule must ignore because slot 2 was empty.
    store, blocks, block_1_root = setup_store_with_one_block(spec, state)
    next_slot(spec, state)
    assert state.slot == 2
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    ptc = spec.get_ptc(state, state.slot)
    validator_index = ptc[0]
    message = build_payload_attestation_message(
        spec, state, state.slot, block_1_root, validator_index
    )
    yield get_filename(message), message

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "payload attestation's block is not at the assigned slot"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
@always_bls
def test_gossip_payload_attestation_message__ptc_from_attested_block_branch(spec, state):
    """
    Two branches that split two epochs ago have different PTCs. A payload
    attestation is checked with the PTC of the block it votes for: a vote for
    either branch is valid, although only one of them is the head, and a vote
    from a member of only the other branch's PTC is rejected.
    """
    yield "topic", "meta", "payload_attestation_message"
    yield "state", state
    store, signed_anchor = get_store_from_state(spec, state)
    signed_blocks, branches = import_diverged_branches(spec, state, store)
    signed_blocks = [signed_anchor, *signed_blocks]
    for signed_block in signed_blocks:
        yield get_filename(signed_block), signed_block
    yield "blocks", "meta", [{"block": get_filename(b)} for b in signed_blocks]

    slot = branches[0][1].slot
    ptcs = [spec.get_ptc(branch_state, slot) for _, branch_state in branches]
    # For each branch, a validator that is only in its PTC
    members = [
        next(index for index in own if index not in other) for own, other in [ptcs, ptcs[::-1]]
    ]
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, slot) + 500

    seen = get_seen(spec)
    messages = []
    for voters, expected in [(members[::-1], "reject"), (members, "valid")]:
        for (block_root, branch_state), validator_index in zip(branches, voters, strict=True):
            payload_attestation_message = build_payload_attestation_message(
                spec, branch_state, slot, block_root, validator_index
            )
            yield get_filename(payload_attestation_message), payload_attestation_message
            result, reason = run_validate_gossip(
                spec,
                seen=seen,
                store=store,
                payload_attestation_message=payload_attestation_message,
                current_time_ms=current_time_ms,
            )
            assert result == expected, reason
            message = {
                "current_time_ms": int(current_time_ms),
                "message": get_filename(payload_attestation_message),
                "expected": result,
            }
            if expected == "reject":
                assert reason == "validator is not in the payload timeliness committee"
                message["reason"] = reason
            messages.append(message)
    yield "messages", "meta", messages
