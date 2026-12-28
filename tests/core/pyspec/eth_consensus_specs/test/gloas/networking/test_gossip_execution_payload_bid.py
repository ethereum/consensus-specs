from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test_with_matching_config,
    with_gloas_and_later,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.execution_payload import (
    build_signed_execution_payload_envelope,
    commit_bid_to_execution_payload,
)
from eth_consensus_specs.test.helpers.gloas.bid import (
    activate_builders,
    append_head_with_requests,
    build_signed_bid,
    get_blocks_meta,
    record_block_in_store,
    record_head_payload,
    setup_store_advanced_for_bid,
    setup_store_finalized_with_head_payment,
    setup_store_finalized_with_pending_payment,
)
from eth_consensus_specs.test.helpers.gloas.proposer_preferences import (
    build_signed_proposer_preferences,
    find_upcoming_proposal_slot,
)
from eth_consensus_specs.test.helpers.gossip import (
    add_pending_block_to_store,
    get_filename,
    get_seen,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.keys import get_request_pubkey
from eth_consensus_specs.test.helpers.state import (
    state_transition_and_sign_block,
)


def _advance_to_payload_attestation_due(spec, store, bid_slot, current_time_ms):
    """
    Bids are ignored until the payload attestation deadline of the slot before
    ``bid_slot``. Return ``current_time_ms`` moved up to that deadline.
    """
    payload_attestation_due_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, spec.Slot(bid_slot - 1))
        + spec.get_payload_attestation_due_ms()
    )
    return max(current_time_ms, payload_attestation_due_time_ms)


def _seed_bid_context(
    spec,
    state,
    store,
    head_payload,
    messages,
    current_time_ms,
    seed_prefs=True,
    seed_envelope=True,
    advance_to_payload_attestation_due=True,
):
    """
    Yield and validate the proposer preferences and payload envelope messages
    that seed ``seen`` for a fully valid bid, appending their entries to
    ``messages``. ``head_payload`` is the head block's envelope, already
    recorded in the store by ``record_head_payload``.

    Together with an advanced store and active builders, this satisfies every
    bid validation condition, so tests can flip exactly the one condition
    under test. The expected outcome then does not depend on the order in
    which a client checks independent conditions.

    Unless ``advance_to_payload_attestation_due`` is False, the returned time is
    moved up to the earliest time a bid for ``proposal_slot`` is accepted.

    Returns (seen, common_fee, parent_gas_limit, proposal_slot, parent_block_hash, current_time_ms).
    """
    seen = get_seen(spec)
    common_fee = spec.ExecutionAddress(b"\x11" * 20)
    # A target_gas_limit equal to the parent's payload gas_limit makes the
    # is_gas_limit_target_compatible check accept bid.gas_limit == target.
    parent_gas_limit = state.latest_execution_payload_bid.gas_limit
    parent_block_hash = state.latest_execution_payload_bid.block_hash
    proposal_slot, validator_index = find_upcoming_proposal_slot(spec, state)

    if seed_prefs:
        current_time_ms += 50
        signed_prefs = build_signed_proposer_preferences(
            spec,
            state,
            proposal_slot=proposal_slot,
            validator_index=validator_index,
            fee_recipient=common_fee,
            target_gas_limit=parent_gas_limit,
        )
        yield get_filename(signed_prefs), signed_prefs
        result, reason = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            signed_proposer_preferences=signed_prefs,
            current_time_ms=current_time_ms,
        )
        assert result == "valid"
        assert reason is None
        messages.append(
            {
                "current_time_ms": int(current_time_ms),
                "message": get_filename(signed_prefs),
                "expected": result,
            }
        )

    if seed_envelope:
        current_time_ms += 10
        assert head_payload.message.payload.block_hash == parent_block_hash
        yield get_filename(head_payload), head_payload
        result, reason = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            signed_execution_payload_envelope=head_payload,
        )
        assert result == "valid"
        assert reason is None
        messages.append(
            {
                "message": get_filename(head_payload),
                "expected": result,
            }
        )

    if advance_to_payload_attestation_due:
        current_time_ms = _advance_to_payload_attestation_due(
            spec, store, proposal_slot, current_time_ms
        )

    return seen, common_fee, parent_gas_limit, proposal_slot, parent_block_hash, current_time_ms


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid(spec, state):
    """A bid for the next slot from an active builder with matching preferences is valid."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


def _append_block(spec, state, store, blocks, parent_block_hash, block_hash, late=False):
    """
    Advance ``state`` with a block for the next slot whose bid builds on
    ``parent_block_hash`` and commits to ``block_hash``, record the block in
    ``store`` and append it to ``blocks``. Returns the block root.
    """
    block = build_empty_block_for_next_slot(spec, state)
    block.body.signed_execution_payload_bid.message.parent_block_hash = parent_block_hash
    block.body.signed_execution_payload_bid.message.block_hash = block_hash
    signed_block = state_transition_and_sign_block(spec, state, block)
    blocks.append(signed_block)
    return record_block_in_store(spec, store, signed_block, state.copy(), late=late)


def _setup_store_with_head_on_parent(spec, state, late, equivocation=False):
    """
    Append a head block to the advanced store, with the payload of the head's
    beacon parent recorded. A ``late`` head arrived after its slot's attestation
    deadline. With ``equivocation``, the head's proposer has published a second
    block for the head's slot, and either block may be the head. Returns (store,
    blocks, parent_root, head_root, parent_state, parent_payload,
    finalized_checkpoint_meta).
    """
    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    parent_state = state.copy()
    parent_block = blocks[-1]
    parent_block_hash = parent_block.message.body.signed_execution_payload_bid.message.block_hash

    head_slot_roots = []
    if equivocation:
        block_hash = spec.Hash32(b"\x04" + b"\x00" * 31)
        head_slot_roots.append(
            _append_block(spec, parent_state.copy(), store, blocks, parent_block_hash, block_hash)
        )
    block_hash = spec.Hash32(b"\x03" + b"\x00" * 31)
    head_slot_roots.append(
        _append_block(spec, state, store, blocks, parent_block_hash, block_hash, late=late)
    )
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    parent_state.finalized_checkpoint = state.finalized_checkpoint
    for root in (parent_root, *head_slot_roots):
        store.block_states[root].finalized_checkpoint = state.finalized_checkpoint

    parent_payload = build_signed_execution_payload_envelope(
        spec, parent_state, parent_root, parent_block
    )
    store.payloads[parent_root] = parent_payload.message

    head_root = spec.get_head(store).root
    head_block = store.blocks[head_root]
    head_bid = head_block.body.signed_execution_payload_bid.message
    assert head_root in head_slot_roots
    assert head_block.parent_root == parent_root
    assert head_bid.parent_block_hash == parent_payload.message.payload.block_hash
    assert spec.is_proposer_equivocation(store, head_root) == equivocation
    return (
        store,
        blocks,
        parent_root,
        head_root,
        parent_state,
        parent_payload,
        finalized_checkpoint_meta,
    )


def _run_bid_on_head_parent(
    spec, state, late, expected, reason=None, for_head_slot=False, equivocation=False
):
    """
    Validate a bid building on the head's beacon parent, which is only selected
    in a re-org of the head. The bid is for the slot after the head, unless
    ``for_head_slot`` makes it a bid for the head's own slot.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    (
        store,
        blocks,
        parent_root,
        head_root,
        parent_state,
        parent_payload,
        finalized_checkpoint_meta,
    ) = _setup_store_with_head_on_parent(spec, state, late=late, equivocation=equivocation)
    parent_randao = spec.get_randao_mix(parent_state, spec.get_current_epoch(parent_state))
    head_randao = spec.get_randao_mix(state, spec.get_current_epoch(state))
    assert parent_randao != head_randao

    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    blocks_meta = get_blocks_meta(blocks)
    parent_index = [signed.message.hash_tree_root() for signed in blocks].index(parent_root)
    blocks_meta[parent_index]["payload"] = get_filename(parent_payload)
    if late:
        blocks_meta[-1]["late"] = True
    yield "blocks", "meta", blocks_meta
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    head_slot_start_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    # The proposal slot is the one following the state the context is seeded
    # from: the parent state itself for the head's slot, otherwise the parent
    # state advanced to the head's slot.
    proposal_state = parent_state.copy()
    if not for_head_slot:
        spec.process_slots(proposal_state, state.slot)
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from (
        _seed_bid_context(spec, proposal_state, store, parent_payload, messages, head_slot_start_ms)
    )
    assert proposal_slot == (state.slot if for_head_slot else state.slot + 1)
    assert spec.get_shuffling_dependent_root(
        store, head_root, spec.compute_epoch_at_slot(proposal_slot)
    ) == spec.get_shuffling_dependent_root(
        store, parent_root, spec.compute_epoch_at_slot(proposal_slot)
    )

    signed_bid = build_signed_bid(
        spec,
        parent_state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
        prev_randao=parent_randao,
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, actual_reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == expected
    assert actual_reason == reason
    message = {
        "current_time_ms": int(current_time_ms),
        "message": get_filename(signed_bid),
        "expected": result,
    }
    if reason is not None:
        message["reason"] = reason
    messages.append(message)

    yield "messages", "meta", messages


def _run_bid_around_payload_attestation_due(spec, state, bid_time_offset_ms, expected, reason=None):
    """
    Validate an otherwise valid bid for the next slot, received at
    ``bid_time_offset_ms`` from the current slot's payload attestation deadline.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        _,
    ) = yield from _seed_bid_context(
        spec,
        state,
        store,
        head_payload,
        messages,
        current_time_ms,
        advance_to_payload_attestation_due=False,
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, spec.Slot(proposal_slot - 1))
        + spec.get_payload_attestation_due_ms()
        + bid_time_offset_ms
    )
    result, actual_reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == expected
    assert actual_reason == reason
    message = {
        "current_time_ms": int(current_time_ms),
        "message": get_filename(signed_bid),
        "expected": result,
    }
    if reason is not None:
        message["reason"] = reason
    messages.append(message)

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_on_head_parent_uses_parent_randao(spec, state):
    """A bid on the late head's beacon parent uses that parent's RANDAO mix."""
    yield from _run_bid_on_head_parent(spec, state, late=True, expected="valid")


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_on_head_parent_proposer_equivocation(spec, state):
    """A bid on the timely head's beacon parent is valid if the head's proposer equivocated."""
    yield from _run_bid_on_head_parent(spec, state, late=False, expected="valid", equivocation=True)


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_on_head_parent_timely_head(spec, state):
    """A bid on the head's beacon parent is ignored if the head arrived on time."""
    yield from _run_bid_on_head_parent(
        spec,
        state,
        late=False,
        expected="ignore",
        reason="bid is not compatible with the current head branch",
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_on_head_parent_for_head_slot(spec, state):
    """A bid on the head's beacon parent for the head's own slot is ignored."""
    yield from _run_bid_on_head_parent(
        spec,
        state,
        late=True,
        expected="ignore",
        reason="bid is not compatible with the current head branch",
        for_head_slot=True,
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_before_payload_attestation_due(spec, state):
    """A bid received 1ms before the previous slot's payload attestation deadline is ignored."""
    yield from _run_bid_around_payload_attestation_due(
        spec,
        state,
        bid_time_offset_ms=-1,
        expected="ignore",
        reason="bid is received before the payload attestation deadline",
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_at_payload_attestation_due(spec, state):
    """A bid received exactly at the previous slot's payload attestation deadline is valid."""
    yield from _run_bid_around_payload_attestation_due(
        spec, state, bid_time_offset_ms=0, expected="valid"
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_zero_value_first_bid(spec, state):
    """The first bid for a slot and parent is valid even with a zero value.

    Zero is a valid bid amount that block processing supports, so a first
    external-builder bid must not be ignored merely because the best-bid cache
    has no entry yet (which would otherwise default to zero).
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(0),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_slot_too_far_future(spec, state):
    """A bid whose slot is far in the future is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    seen, common_fee, parent_gas_limit, _, parent_block_hash, current_time_ms = yield from (
        _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)
    )

    far_slot = spec.Slot(state.slot + 100)
    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=far_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid's slot is not the current or next slot"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_slot_outside_lower_disparity(spec, state):
    """A bid whose slot is 1ms before the lower clock-disparity edge is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    # Lower edge: (bid_slot - 1)'s start - MAXIMUM_GOSSIP_CLOCK_DISPARITY. One
    # ms before that places the bid outside the disparity window. The seeding
    # messages are validated shortly before the edge.
    bid_slot = spec.Slot(state.slot + 1)
    current_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, spec.Slot(bid_slot - 1))
        - spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY
        - 1
    )
    current_time_ms -= 100
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(
        spec,
        state,
        store,
        head_payload,
        messages,
        current_time_ms,
        advance_to_payload_attestation_due=False,
    )
    assert proposal_slot == bid_slot

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=bid_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid's slot is not the current or next slot"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_slot_at_upper_disparity(spec, state):
    """A bid whose slot lands exactly on the upper clock-disparity edge is valid."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    seen = get_seen(spec)
    common_fee = spec.ExecutionAddress(b"\x11" * 20)
    parent_gas_limit = state.latest_execution_payload_bid.gas_limit
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    proposal_slot, validator_index = find_upcoming_proposal_slot(spec, state)
    signed_prefs = build_signed_proposer_preferences(
        spec,
        state,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=common_fee,
        target_gas_limit=parent_gas_limit,
    )
    yield get_filename(signed_prefs), signed_prefs
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_proposer_preferences=signed_prefs,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_prefs),
            "expected": result,
        }
    )

    yield get_filename(head_payload), head_payload
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=head_payload
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(head_payload),
            "expected": result,
        }
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=head_payload.message.payload.block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    # Validate the bid exactly at the upper edge of the disparity window.
    current_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, spec.Slot(proposal_slot + 1))
        + spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_slot_outside_upper_disparity(spec, state):
    """A bid whose slot is 1ms past the upper clock-disparity edge is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    # Upper edge: (bid_slot + 1)'s start + MAXIMUM_GOSSIP_CLOCK_DISPARITY. One
    # ms past that places the bid outside the disparity window.
    current_time_ms = (
        spec.compute_time_at_slot_ms(store.genesis_time_ms, spec.Slot(proposal_slot + 1))
        + spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY
        + 1
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid's slot is not the current or next slot"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_builder_bid_limit_reached(spec, state):
    """A bid past the builder's bid limit for the same slot and parent is ignored.

    Each bid up to the builder's limit is fully valid, filling its bid count, so
    the next (higher-value) bid from the same builder hits the bid limit check.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    builder_index = spec.BuilderIndex(0)
    bid_limit = spec.get_builder_bid_limit(state, builder_index)
    assert bid_limit > 1

    current_time_ms += 30
    for value in range(1, bid_limit + 1):
        bid = build_signed_bid(
            spec,
            state,
            builder_index=builder_index,
            slot=proposal_slot,
            parent_block_hash=parent_block_hash,
            parent_block_root=parent_root,
            fee_recipient=common_fee,
            gas_limit=parent_gas_limit,
            value=spec.Gwei(value),
        )
        yield get_filename(bid), bid

        current_time_ms += 10
        result, reason = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            signed_execution_payload_bid=bid,
            current_time_ms=current_time_ms,
        )
        assert result == "valid"
        assert reason is None
        messages.append(
            {
                "current_time_ms": int(current_time_ms),
                "message": get_filename(bid),
                "expected": result,
            }
        )

    # One more bid from the same builder for the same slot and parent, with a
    # higher value so only the bid limit check can trigger the ignore.
    extra_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(bid_limit + 1),
    )
    yield get_filename(extra_bid), extra_bid

    current_time_ms += 10
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=extra_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "builder has reached its bid limit for this slot and parent"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(extra_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_builder_bid_limit_excludes_pending_balance(
    spec, state
):
    """A builder's bid limit does not count balance owed in pending withdrawals.

    The parent's bid pays builder 0, and only a descendant block settles a
    payment, so the payment is still pending at the bid's slot. The builder's
    balance is a whole number of ETH, so the pending payment lowers its bid
    limit by one. The bids up to the lowered limit are valid, and the next
    (higher-value) bid, which the builder's full balance would have allowed,
    hits the bid limit check.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    requests = spec.ExecutionRequests()
    store, blocks, parent_root, builder_index, pending_value = (
        setup_store_finalized_with_head_payment(spec, state, requests)
    )
    head_payload = record_head_payload(spec, state, store, blocks, execution_requests=requests)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    advanced_state = store.block_states[parent_root].copy()
    spec.process_slots(advanced_state, proposal_slot)
    balance = advanced_state.builders[builder_index].balance
    assert balance % spec.ETH_TO_GWEI == 0
    assert 0 < pending_value < spec.ETH_TO_GWEI
    assert (
        spec.get_pending_balance_to_withdraw_for_builder(advanced_state, builder_index)
        == pending_value
    )
    bid_limit = spec.get_builder_bid_limit(advanced_state, builder_index)
    assert bid_limit == balance // spec.ETH_TO_GWEI - 1
    assert bid_limit > 0

    current_time_ms += 30
    for value in range(1, bid_limit + 1):
        bid = build_signed_bid(
            spec,
            state,
            builder_index=builder_index,
            slot=proposal_slot,
            parent_block_hash=parent_block_hash,
            parent_block_root=parent_root,
            fee_recipient=common_fee,
            gas_limit=parent_gas_limit,
            value=spec.Gwei(value),
        )
        yield get_filename(bid), bid

        current_time_ms += 10
        result, reason = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            signed_execution_payload_bid=bid,
            current_time_ms=current_time_ms,
        )
        assert result == "valid"
        assert reason is None
        messages.append(
            {
                "current_time_ms": int(current_time_ms),
                "message": get_filename(bid),
                "expected": result,
            }
        )

    # One more bid from the same builder for the same slot and parent, with a
    # higher value that the builder can cover, so only the bid limit check can
    # trigger the ignore.
    extra_value = spec.Gwei(bid_limit + 1)
    assert spec.can_builder_cover_bid(advanced_state, builder_index, extra_value)
    extra_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=extra_value,
    )
    yield get_filename(extra_bid), extra_bid

    current_time_ms += 10
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=extra_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "builder has reached its bid limit for this slot and parent"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(extra_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_not_highest_value(spec, state):
    """A bid whose value does not exceed the best bid for this slot/parent is ignored.

    A first fully valid bid from another builder seeds the best-bid cache, so
    the second builder's lower-value bid hits the highest-value check.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    best_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(100),
    )
    yield get_filename(best_bid), best_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=best_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(best_bid),
            "expected": result,
        }
    )

    # A lower-value bid from a different builder (so the bid limit check does
    # not apply) is not the highest bid for this slot and parent.
    lower_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(1),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(10),
    )
    yield get_filename(lower_bid), lower_bid

    current_time_ms += 10
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=lower_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid is not the highest value bid seen for this slot and parent"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(lower_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_equal_value(spec, state):
    """A bid whose value merely equals (does not exceed) the best bid is ignored.

    The highest-value check is ``bid.value <= best``, so a second bid from
    another builder whose value exactly equals the seeded best bid must be
    ignored rather than forwarded.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    best_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(100),
    )
    yield get_filename(best_bid), best_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=best_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(best_bid),
            "expected": result,
        }
    )

    # A second bid from a different builder (so the bid limit check does not
    # apply) with value exactly equal to the best is not strictly higher.
    equal_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(1),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(100),
    )
    yield get_filename(equal_bid), equal_bid

    current_time_ms += 10
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=equal_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid is not the highest value bid seen for this slot and parent"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(equal_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_higher_value(spec, state):
    """A bid whose value strictly exceeds the best bid for this slot/parent is valid.

    A first fully valid bid from another builder seeds the best-bid cache, so
    the second builder's higher-value bid passes the highest-value check.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    best_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(100),
    )
    yield get_filename(best_bid), best_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=best_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(best_bid),
            "expected": result,
        }
    )

    # A second bid from a different builder (so the bid limit check does not
    # apply) with a strictly higher value is the new highest bid.
    higher_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(1),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(200),
    )
    yield get_filename(higher_bid), higher_bid

    current_time_ms += 10
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=higher_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(higher_bid),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__reject_builder_index_out_of_range(spec, state):
    """A bid whose builder_index is past the builder registry is rejected.

    Every other condition is satisfied, so any client rejects regardless of
    check order. Conditions that require the builder record (coverage,
    activity, signature) can only be evaluated after the bounds check.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    out_of_range_index = spec.BuilderIndex(len(state.builders))
    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=out_of_range_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
        valid_signature=False,
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "builder index out of range"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_builder_cannot_cover(spec, state):
    """A bid whose value exceeds what the builder can cover is ignored."""
    # Leave the builder with only the minimum balance, so it cannot cover even
    # a tiny bid but is still allowed one bid. This is baked into the anchor
    # state so replaying the blocks preserves it. Builder activity does not
    # depend on balance, so this is the only failing condition.
    builder_index = spec.BuilderIndex(0)
    state.builders[builder_index].balance = spec.MIN_DEPOSIT_AMOUNT
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "builder cannot cover bid value"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


def _run_bid_after_old_full_parent(spec, state, covers_parent_payment, max_value=False):
    """
    Build a full parent whose bid pays builder 0, skip the rest of its epoch and
    the whole next epoch, then gossip a bid from builder 0 on that parent.

    The parent's payment entry is evicted by then, so the parent state advanced
    to the bid's slot does not count it. Applying the parent's payload adds it
    back to the builder's pending withdrawals. The bid value is the most the
    builder can cover with that payment (``covers_parent_payment``) or one Gwei
    more, which only the advanced parent state could cover. With ``max_value``
    the bid value is the maximum ``Gwei``, which no builder can cover.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    requests = spec.ExecutionRequests()
    store, blocks, parent_root, builder_index, pending_value = (
        setup_store_finalized_with_head_payment(spec, state, requests)
    )
    head_payload = record_head_payload(spec, state, store, blocks, execution_requests=requests)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)

    later_state = store.block_states[parent_root].copy()
    later_epoch = spec.get_current_epoch(later_state) + 2
    spec.process_slots(later_state, spec.compute_start_slot_at_epoch(later_epoch))

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, later_state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(
        spec, later_state, store, head_payload, messages, current_time_ms
    )

    advanced_state = later_state.copy()
    spec.process_slots(advanced_state, proposal_slot)
    builder = advanced_state.builders[builder_index]
    pending_balance = spec.get_pending_balance_to_withdraw_for_builder(
        advanced_state, builder_index
    )
    coverable_value = builder.balance - spec.MIN_DEPOSIT_AMOUNT - pending_balance
    if max_value:
        bid_value = spec.Gwei(2**64 - 1)
    else:
        bid_value = (
            coverable_value - pending_value
            if covers_parent_payment
            else coverable_value - pending_value + 1
        )

    # Block processing applies the parent's payload before the bid
    post_parent_state = advanced_state.copy()
    spec.apply_parent_execution_payload(post_parent_state, requests)
    assert spec.can_builder_cover_bid(advanced_state, builder_index, bid_value) != max_value
    assert (
        spec.can_builder_cover_bid(post_parent_state, builder_index, bid_value)
        == covers_parent_payment
    )

    signed_bid = build_signed_bid(
        spec,
        later_state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=bid_value,
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    if covers_parent_payment:
        assert result == "valid"
        assert reason is None
    elif max_value:
        assert result == "ignore"
        assert reason == "builder cannot cover bid value"
    else:
        assert result == "ignore"
        assert reason == "builder cannot cover bid value and parent payment"
    message = {
        "current_time_ms": int(current_time_ms),
        "message": get_filename(signed_bid),
        "expected": result,
    }
    if reason is not None:
        message["reason"] = reason
    messages.append(message)

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_builder_covers_old_parent_payment(spec, state):
    """
    A bid on a full parent from before the previous epoch is valid when the
    builder can cover both the bid and the parent's payment.
    """
    yield from _run_bid_after_old_full_parent(spec, state, covers_parent_payment=True)


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_builder_cannot_cover_old_parent_payment(spec, state):
    """
    A bid on a full parent from before the previous epoch is ignored when the
    builder cannot also cover the parent's payment, which applying the parent's
    payload adds to its pending withdrawals.
    """
    yield from _run_bid_after_old_full_parent(spec, state, covers_parent_payment=False)


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_max_value_after_old_parent_payment(spec, state):
    """
    A bid of the maximum value on a full parent from before the previous epoch
    is ignored. Adding the parent's payment to the bid value must not overflow.
    """
    yield from _run_bid_after_old_full_parent(
        spec, state, covers_parent_payment=False, max_value=True
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__reject_execution_payment_nonzero(spec, state):
    """A bid whose execution_payment is non-zero is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
        execution_payment=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "bid's execution payment must be zero"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__reject_builder_not_active(spec, state):
    """A bid from an inactive builder is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    builder_index = spec.BuilderIndex(0)
    # The chain of empty blocks never finalizes, so builder.deposit_epoch (0)
    # is not less than the finalized epoch (0) and is_active_builder returns
    # False. No finalized_checkpoint meta is emitted, deliberately.
    assert not spec.is_active_builder(state, builder_index)
    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "builder is not active"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__reject_builder_not_payload_version(spec, state):
    """A bid from a builder whose version is not PAYLOAD_BUILDER_VERSION is rejected.

    The builder is active and can cover the bid, so its version is the only
    failing condition and any client rejects regardless of check order. The
    version is baked into the anchor state so replaying the blocks preserves it.
    """
    # Mark builder 0 as a non-payload-version builder.
    builder_index = spec.BuilderIndex(0)
    state.builders[builder_index].version = spec.Uint8(spec.PAYLOAD_BUILDER_VERSION + 1)
    assert state.builders[builder_index].version != spec.PAYLOAD_BUILDER_VERSION
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "builder is not a payload builder"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_builder_exit_in_parent_payload(spec, state):
    """A bid from a builder that the full parent's payload exits is ignored.

    The parent's execution requests are applied by its descendant block, so the
    parent block's post-state still shows the builder as active. Block
    processing applies the exit before validating the bid, so a bid that
    validation accepts here sinks the proposal that includes it.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    builder_index = spec.BuilderIndex(0)
    store, blocks, _ = setup_store_advanced_for_bid(spec, state)
    builder = state.builders[builder_index]
    requests = spec.ExecutionRequests(
        builder_exits=spec.BuilderExitRequests.of(
            spec.BuilderExitRequest(
                source_address=builder.execution_address,
                pubkey=get_request_pubkey(spec, state.builders[builder_index].pubkey),
            )
        ),
    )
    parent_root = append_head_with_requests(spec, state, store, blocks, requests)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    assert spec.is_active_builder(state, builder_index)
    head_payload = record_head_payload(spec, state, store, blocks, execution_requests=requests)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "builder may exit"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_parent_exit_unknown_pubkey(spec, state):
    """A bid is valid when the full parent's exit request names no known builder.

    The request's pubkey does not match the bid's builder, so the exit check
    does not flag the bid.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    builder_index = spec.BuilderIndex(0)
    store, blocks, _ = setup_store_advanced_for_bid(spec, state)
    builder = state.builders[builder_index]
    unknown_pubkey = spec.BLSPubkey(b"\xab" * 48)
    assert unknown_pubkey not in [b.pubkey for b in state.builders]
    requests = spec.ExecutionRequests(
        builder_exits=spec.BuilderExitRequests.of(
            spec.BuilderExitRequest(
                source_address=builder.execution_address,
                pubkey=unknown_pubkey,
            )
        ),
    )
    parent_root = append_head_with_requests(spec, state, store, blocks, requests)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    assert spec.is_active_builder(state, builder_index)
    head_payload = record_head_payload(spec, state, store, blocks, execution_requests=requests)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_parent_exit_wrong_source_address(spec, state):
    """A bid is valid when the full parent's exit request is not authorized.

    The request's source address is not the builder's execution address, so the
    exit check does not flag the bid.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    builder_index = spec.BuilderIndex(0)
    store, blocks, _ = setup_store_advanced_for_bid(spec, state)
    builder = state.builders[builder_index]
    wrong_address = spec.ExecutionAddress(b"\xff" * 20)
    assert builder.execution_address != wrong_address
    requests = spec.ExecutionRequests(
        builder_exits=spec.BuilderExitRequests.of(
            spec.BuilderExitRequest(
                source_address=wrong_address,
                pubkey=get_request_pubkey(spec, state.builders[builder_index].pubkey),
            )
        ),
    )
    parent_root = append_head_with_requests(spec, state, store, blocks, requests)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    assert spec.is_active_builder(state, builder_index)
    head_payload = record_head_payload(spec, state, store, blocks, execution_requests=requests)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_builder_exit_with_pending_balance(spec, state):
    """A bid is ignored when a pending balance would block the requested exit.

    The full parent's bid pays builder 0, and only a descendant block settles a
    payment, so the builder has a pending balance when the parent's authorized
    exit request is applied. That blocks the exit, so block processing keeps the
    builder active and accepts the bid. Validation does not model the pending
    balance, so it ignores the bid regardless.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    builder_index = spec.BuilderIndex(0)
    builder = state.builders[builder_index]
    requests = spec.ExecutionRequests(
        builder_exits=spec.BuilderExitRequests.of(
            spec.BuilderExitRequest(
                source_address=builder.execution_address,
                pubkey=get_request_pubkey(spec, state.builders[builder_index].pubkey),
            )
        ),
    )
    store, blocks, parent_root, builder_index, pending_value = (
        setup_store_finalized_with_head_payment(spec, state, requests)
    )
    assert pending_value > 0
    assert spec.is_active_builder(state, builder_index)
    head_payload = record_head_payload(spec, state, store, blocks, execution_requests=requests)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)
    # The pending payment survives the advance to the bid's slot, which is what
    # blocks the exit that validation assumes.
    advanced_state = store.block_states[parent_root].copy()
    spec.process_slots(advanced_state, proposal_slot)
    assert (
        spec.get_pending_balance_to_withdraw_for_builder(advanced_state, builder_index)
        == pending_value
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "builder may exit"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__reject_too_many_blobs(spec, state):
    """A bid whose blob KZG commitment count exceeds the per-epoch limit is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    # Overfill blob commitments above the per-epoch limit. The commitments are
    # part of the signed message, so the signature stays valid.
    max_blobs = spec.get_blob_parameters(
        spec.compute_epoch_at_slot(proposal_slot)
    ).max_blobs_per_block
    over_limit = int(max_blobs) + 1
    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
        blob_kzg_commitments=spec.BlobKZGCommitments(data=([spec.KZGCommitment()] * over_limit)),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "too many blob kzg commitments"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_max_blobs(spec, state):
    """A bid with exactly the per-epoch blob KZG commitment limit is valid.

    This is the valid upper boundary of the ``len(...) > max_blobs`` reject
    check, complementing the max+1 reject case.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    # Fill blob commitments to exactly the per-epoch limit.
    max_blobs = spec.get_blob_parameters(
        spec.compute_epoch_at_slot(proposal_slot)
    ).max_blobs_per_block
    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
        blob_kzg_commitments=spec.BlobKZGCommitments(
            data=([spec.KZGCommitment()] * int(max_blobs))
        ),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_parent_block_unknown(spec, state):
    """A bid whose parent_block_root is not in store.blocks is ignored.

    Conditions that require the parent block or its state (lookahead,
    preferences, randao) can only be evaluated once the parent is known.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, _ = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(spec, state, store, head_payload, messages, current_time_ms)

    unknown_root = spec.Root(b"\xab" * 32)
    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=unknown_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid's parent block root is not a known beacon block"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__reject_slot_not_higher_than_parent(spec, state):
    """A bid whose slot is not greater than its parent block's slot is rejected.

    The preferences for the (current) bid slot are seeded at an earlier
    message time, while the slot was still upcoming, so the slot comparison is
    the only failing condition.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    # The bid targets the head's own slot, so bid.slot == parent.slot.
    assert blocks[-1].message.slot == state.slot
    bid_slot = spec.Slot(state.slot)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, bid_slot)
    current_time_ms -= spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY + 200
    messages = []
    seen, common_fee, parent_gas_limit, _, parent_block_hash, current_time_ms = yield from (
        _seed_bid_context(
            spec,
            state,
            store,
            head_payload,
            messages,
            current_time_ms,
            seed_prefs=False,
            advance_to_payload_attestation_due=False,
        )
    )

    # Seed preferences for the bid's (current) slot, validated while the slot
    # was still upcoming.
    current_time_ms += 10
    signed_prefs = build_signed_proposer_preferences(
        spec,
        state,
        proposal_slot=bid_slot,
        validator_index=spec.get_beacon_proposer_index(state),
        fee_recipient=common_fee,
        target_gas_limit=parent_gas_limit,
    )
    yield get_filename(signed_prefs), signed_prefs
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_proposer_preferences=signed_prefs,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_prefs),
            "expected": result,
        }
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=bid_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, bid_slot)

    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "bid's slot is not higher than its parent's slot"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_parent_block_hash_unknown(spec, state):
    """A bid whose parent_block_hash is not in seen.execution_payloads is ignored.

    No envelope is seeded, which is exactly the condition under test. The gas
    limit compatibility check requires the parent payload, so it can only be
    evaluated once the parent block hash is known.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield get_filename(head_payload), head_payload
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from (
        _seed_bid_context(
            spec, state, store, head_payload, messages, current_time_ms, seed_envelope=False
        )
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid's parent block hash is not a known execution payload"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_parent_state_unavailable(spec, state):
    """A bid whose parent block's state is missing is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, head_root = setup_store_advanced_for_bid(spec, state)
    head_signed_block = blocks[-1]
    # Build the bid's parent on a copy: it has been seen but not yet imported,
    # so it has no post-state and the yielded state stays at the head block.
    parent_state = state.copy()
    parent_block = build_empty_block_for_next_slot(spec, parent_state)
    signed_parent = state_transition_and_sign_block(spec, parent_state, parent_block)
    add_pending_block_to_store(store, signed_parent)
    parent_root = signed_parent.message.hash_tree_root()
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield get_filename(signed_parent), signed_parent
    yield (
        "blocks",
        "meta",
        [{"block": get_filename(b)} for b in blocks]
        + [{"block": get_filename(signed_parent), "pending": True}],
    )
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    seen = get_seen(spec)
    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, signed_parent.message.slot
    )
    messages = []

    # Make the bid's parent block hash a known execution payload by validating
    # a real envelope for the head block. The pending parent is an empty
    # block, so the bid builds on the same payload.
    current_time_ms += 50
    signed_envelope = build_signed_execution_payload_envelope(
        spec, state, head_root, head_signed_block
    )
    yield get_filename(signed_envelope), signed_envelope
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=signed_envelope
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(signed_envelope),
            "expected": result,
        }
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=spec.Slot(signed_parent.message.slot + 1),
        parent_block_hash=signed_envelope.message.payload.block_hash,
        parent_block_root=parent_root,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 50
    current_time_ms = _advance_to_payload_attestation_due(
        spec, store, signed_bid.message.slot, current_time_ms
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid's parent block post-state is unavailable"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_after_empty_epoch(spec, state):
    """
    A bid for a slot two epochs after its parent block is valid. Bid
    validation advances the parent state to the bid's slot, so the parent's
    own proposer lookahead does not bound the bid's slot.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield get_filename(head_payload), head_payload
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    # No blocks for the rest of the parent's epoch and the whole next epoch.
    # activate_builders edited the head state, so pin the header to the head
    # block's real state root to keep the block roots of the empty slots right.
    later_state = state.copy()
    later_state.latest_block_header.state_root = blocks[-1].message.state_root
    later_epoch = spec.get_current_epoch(state) + 2
    spec.process_slots(later_state, spec.compute_start_slot_at_epoch(later_epoch))

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, later_state.slot)
    messages = []
    (
        seen,
        common_fee,
        parent_gas_limit,
        proposal_slot,
        parent_block_hash,
        current_time_ms,
    ) = yield from _seed_bid_context(
        spec, later_state, store, head_payload, messages, current_time_ms
    )
    assert spec.compute_epoch_at_slot(proposal_slot) == later_epoch

    signed_bid = build_signed_bid(
        spec,
        later_state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_preferences_not_seen(spec, state):
    """A bid whose matching proposer preferences have not been seen is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    # The dependent root lookup subtracts MIN_SEED_LOOKAHEAD from the epoch,
    # so the parent state must already be at least MIN_SEED_LOOKAHEAD + 1 epochs
    # in for the lookup to land on a non-underflowing slot.
    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    head_payload = record_head_payload(spec, state, store, blocks)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    seen = get_seen(spec)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    # Make the bid's parent block hash a known execution payload by validating
    # a real envelope for the parent block. Leave seen.proposer_preferences
    # empty.
    current_time_ms += 50
    yield get_filename(head_payload), head_payload
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=head_payload
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(head_payload),
            "expected": result,
        }
    )

    next_slot_value = spec.Slot(state.slot + 1)
    builder_index = spec.BuilderIndex(0)
    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=next_slot_value,
        parent_block_hash=head_payload.message.payload.block_hash,
        parent_block_root=parent_root,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 50
    current_time_ms = _advance_to_payload_attestation_due(
        spec, store, signed_bid.message.slot, current_time_ms
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "matching proposer preferences have not been seen"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_fee_recipient_mismatch(spec, state):
    """A bid whose fee_recipient does not match the proposer's preference is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    seen = get_seen(spec)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    bid_fee = spec.ExecutionAddress(b"\xaa" * 20)
    prefs_fee = spec.ExecutionAddress(b"\xbb" * 20)
    parent_gas_limit = state.latest_execution_payload_bid.gas_limit
    current_time_ms += 50
    proposal_slot, validator_index = find_upcoming_proposal_slot(spec, state)
    signed_prefs = build_signed_proposer_preferences(
        spec,
        state,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=prefs_fee,
        target_gas_limit=parent_gas_limit,
    )
    yield get_filename(signed_prefs), signed_prefs
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_proposer_preferences=signed_prefs,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_prefs),
            "expected": result,
        }
    )

    current_time_ms += 10
    yield get_filename(head_payload), head_payload
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=head_payload
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(head_payload),
            "expected": result,
        }
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=head_payload.message.payload.block_hash,
        parent_block_root=parent_root,
        fee_recipient=bid_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    current_time_ms = _advance_to_payload_attestation_due(
        spec, store, signed_bid.message.slot, current_time_ms
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid's fee recipient does not match the proposer's preference"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_gas_limit_incompatible(spec, state):
    """A bid whose gas_limit is incompatible with the proposer's target is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    seen = get_seen(spec)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    common_fee = spec.ExecutionAddress(b"\x11" * 20)
    parent_gas_limit = state.latest_execution_payload_bid.gas_limit
    current_time_ms += 50
    proposal_slot, validator_index = find_upcoming_proposal_slot(spec, state)
    signed_prefs = build_signed_proposer_preferences(
        spec,
        state,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=common_fee,
        target_gas_limit=parent_gas_limit,
    )
    yield get_filename(signed_prefs), signed_prefs
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_proposer_preferences=signed_prefs,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_prefs),
            "expected": result,
        }
    )

    current_time_ms += 10
    yield get_filename(head_payload), head_payload
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=head_payload
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(head_payload),
            "expected": result,
        }
    )

    # Pick a gas_limit far outside the EIP-1559 step from parent.
    incompatible_gas_limit = spec.Uint64(int(parent_gas_limit) + 1_000_000)
    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=head_payload.message.payload.block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=incompatible_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    current_time_ms = _advance_to_payload_attestation_due(
        spec, store, signed_bid.message.slot, current_time_ms
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "ignore"
    assert reason == "bid's gas limit is not compatible with the proposer's target"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__reject_incorrect_prev_randao(spec, state):
    """A bid whose prev_randao does not match the parent state's RANDAO mix is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    seen = get_seen(spec)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    common_fee = spec.ExecutionAddress(b"\x11" * 20)
    parent_gas_limit = state.latest_execution_payload_bid.gas_limit
    current_time_ms += 50
    proposal_slot, validator_index = find_upcoming_proposal_slot(spec, state)
    signed_prefs = build_signed_proposer_preferences(
        spec,
        state,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=common_fee,
        target_gas_limit=parent_gas_limit,
    )
    yield get_filename(signed_prefs), signed_prefs
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_proposer_preferences=signed_prefs,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_prefs),
            "expected": result,
        }
    )

    current_time_ms += 10
    yield get_filename(head_payload), head_payload
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=head_payload
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(head_payload),
            "expected": result,
        }
    )

    # All other checks pass and only prev_randao is wrong. The expected value is
    # the parent state's current-epoch RANDAO mix, so use a clearly different one.
    expected_randao = spec.get_randao_mix(state, spec.get_current_epoch(state))
    wrong_randao = spec.Bytes32(b"\x42" * 32)
    assert wrong_randao != expected_randao
    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=head_payload.message.payload.block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
        prev_randao=wrong_randao,
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    current_time_ms = _advance_to_payload_attestation_due(
        spec, store, signed_bid.message.slot, current_time_ms
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "bid's previous randao is incorrect"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__reject_block_hash_equals_parent_block_hash(spec, state):
    """A bid whose block_hash equals its parent_block_hash is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    seen = get_seen(spec)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    common_fee = spec.ExecutionAddress(b"\x11" * 20)
    parent_gas_limit = state.latest_execution_payload_bid.gas_limit
    current_time_ms += 50
    proposal_slot, validator_index = find_upcoming_proposal_slot(spec, state)
    signed_prefs = build_signed_proposer_preferences(
        spec,
        state,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=common_fee,
        target_gas_limit=parent_gas_limit,
    )
    yield get_filename(signed_prefs), signed_prefs
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_proposer_preferences=signed_prefs,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_prefs),
            "expected": result,
        }
    )

    current_time_ms += 10
    yield get_filename(head_payload), head_payload
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=head_payload
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(head_payload),
            "expected": result,
        }
    )

    # All other checks pass and only block_hash is wrong: it equals the
    # parent_block_hash, which a real execution payload can never produce.
    parent_block_hash = head_payload.message.payload.block_hash
    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=parent_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
        block_hash=parent_block_hash,
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    current_time_ms = _advance_to_payload_attestation_due(
        spec, store, signed_bid.message.slot, current_time_ms
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "bid's block hash equals its parent block hash"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
@always_bls
def test_gossip_execution_payload_bid__reject_invalid_signature(spec, state):
    """A bid with an invalid signature is rejected once all other checks pass."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root = setup_store_advanced_for_bid(spec, state)
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    seen = get_seen(spec)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    common_fee = spec.ExecutionAddress(b"\x11" * 20)
    parent_gas_limit = state.latest_execution_payload_bid.gas_limit
    current_time_ms += 50
    proposal_slot, validator_index = find_upcoming_proposal_slot(spec, state)
    signed_prefs = build_signed_proposer_preferences(
        spec,
        state,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=common_fee,
        target_gas_limit=parent_gas_limit,
    )
    yield get_filename(signed_prefs), signed_prefs
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_proposer_preferences=signed_prefs,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_prefs),
            "expected": result,
        }
    )

    current_time_ms += 10
    yield get_filename(head_payload), head_payload
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=head_payload
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(head_payload),
            "expected": result,
        }
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=head_payload.message.payload.block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=spec.Gwei(1),
        valid_signature=False,
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    current_time_ms = _advance_to_payload_attestation_due(
        spec, store, signed_bid.message.slot, current_time_ms
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "invalid bid signature"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


def _run_bid_gas_limit_scenario(
    spec,
    state,
    parent_gas_limit,
    bid_gas_limit,
    target_gas_limit,
    expected_result,
    expected_reason,
):
    """
    Drive a full bid gossip validation with a specific (parent, bid, target)
    gas_limit triple and assert the expected outcome. Yields the standard
    bid-gossip reference fixture (state, blocks, seeded prefs + envelope,
    bid, messages).
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    # The head block's bid commits to parent_gas_limit, so the envelope's
    # payload.gas_limit (which gets seeded into seen.execution_payloads)
    # equals it.
    store, blocks, parent_root = setup_store_advanced_for_bid(
        spec, state, head_gas_limit=spec.Uint64(parent_gas_limit)
    )
    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    seen = get_seen(spec)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    common_fee = spec.ExecutionAddress(b"\x11" * 20)

    current_time_ms += 50
    proposal_slot, validator_index = find_upcoming_proposal_slot(spec, state)
    signed_prefs = build_signed_proposer_preferences(
        spec,
        state,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=common_fee,
        target_gas_limit=spec.Uint64(target_gas_limit),
    )
    yield get_filename(signed_prefs), signed_prefs
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_proposer_preferences=signed_prefs,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_prefs),
            "expected": result,
        }
    )

    current_time_ms += 10
    yield get_filename(head_payload), head_payload
    assert head_payload.message.payload.gas_limit == parent_gas_limit
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=head_payload
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(head_payload),
            "expected": result,
        }
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=head_payload.message.payload.block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=spec.Uint64(bid_gas_limit),
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    current_time_ms = _advance_to_payload_attestation_due(
        spec, store, signed_bid.message.slot, current_time_ms
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == expected_result
    assert reason == expected_reason
    entry = {
        "current_time_ms": int(current_time_ms),
        "message": get_filename(signed_bid),
        "expected": result,
    }
    if reason is not None:
        entry["reason"] = reason
    messages.append(entry)

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_gas_limit_after_empty_parent(spec, state):
    """A bid after an empty head uses its execution parent's gas limit."""
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, _ = setup_store_advanced_for_bid(spec, state)

    parent_gas_limit = spec.Uint64(30_000_000)
    payload_block = build_empty_block_for_next_slot(spec, state)
    payload_bid = payload_block.body.signed_execution_payload_bid.message
    payload_bid.gas_limit = parent_gas_limit
    commit_bid_to_execution_payload(spec, state, payload_block)
    payload_block_hash = payload_bid.block_hash
    signed_payload_block = state_transition_and_sign_block(spec, state, payload_block)
    payload_root = record_block_in_store(spec, store, signed_payload_block, state.copy())
    blocks.append(signed_payload_block)

    payload_state = state.copy()
    signed_envelope = build_signed_execution_payload_envelope(
        spec, payload_state, payload_root, signed_payload_block
    )
    store.payloads[payload_root] = signed_envelope.message

    # Leave the next block's payload unreceived so it becomes the empty head.
    empty_parent_gas_limit = spec.Uint64(30_029_295)
    empty_parent = build_empty_block_for_next_slot(spec, state)
    empty_parent_bid = empty_parent.body.signed_execution_payload_bid.message
    empty_parent_bid.parent_block_hash = payload_block_hash
    empty_parent_bid.gas_limit = empty_parent_gas_limit
    signed_empty_parent = state_transition_and_sign_block(spec, state, empty_parent)
    parent_root = record_block_in_store(spec, store, signed_empty_parent, state.copy())
    blocks.append(signed_empty_parent)

    finalized_checkpoint_meta = activate_builders(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield get_filename(signed_envelope), signed_envelope
    blocks_meta = get_blocks_meta(blocks)
    blocks_meta[-2]["payload"] = get_filename(signed_envelope)
    yield "blocks", "meta", blocks_meta
    yield "finalized_checkpoint", "meta", finalized_checkpoint_meta

    seen = get_seen(spec)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []
    common_fee = spec.ExecutionAddress(b"\x11" * 20)

    proposal_slot, validator_index = find_upcoming_proposal_slot(spec, state)
    current_time_ms += 50
    signed_prefs = build_signed_proposer_preferences(
        spec,
        state,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=common_fee,
        target_gas_limit=spec.Uint64(60_000_000),
    )
    yield get_filename(signed_prefs), signed_prefs
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_proposer_preferences=signed_prefs,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_prefs),
            "expected": result,
        }
    )

    current_time_ms += 10
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_envelope=signed_envelope,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(signed_envelope),
            "expected": result,
        }
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=spec.BuilderIndex(0),
        slot=proposal_slot,
        parent_block_hash=payload_block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=empty_parent_gas_limit,
        value=spec.Gwei(1),
    )
    yield get_filename(signed_bid), signed_bid

    assert spec.is_gas_limit_target_compatible(
        parent_gas_limit,
        signed_bid.message.gas_limit,
        signed_prefs.message.target_gas_limit,
    )
    assert not spec.is_gas_limit_target_compatible(
        empty_parent_gas_limit,
        signed_bid.message.gas_limit,
        signed_prefs.message.target_gas_limit,
    )

    current_time_ms += 40
    current_time_ms = _advance_to_payload_attestation_due(
        spec, store, signed_bid.message.slot, current_time_ms
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_gas_limit_increase_within_limit(spec, state):
    """A bid with gas_limit raised within the EIP-1559 step toward target is valid."""
    yield from _run_bid_gas_limit_scenario(
        spec,
        state,
        parent_gas_limit=60_000_000,
        bid_gas_limit=60_000_100,
        target_gas_limit=60_000_100,
        expected_result="valid",
        expected_reason=None,
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_gas_limit_increase_exceeding_limit(spec, state):
    """When target is above the EIP-1559 max, a bid pinned to the max value is valid."""
    # max_gas_limit_difference = 60_000_000 // 1024 - 1 = 58_592
    yield from _run_bid_gas_limit_scenario(
        spec,
        state,
        parent_gas_limit=60_000_000,
        bid_gas_limit=60_058_592,
        target_gas_limit=100_000_000,
        expected_result="valid",
        expected_reason=None,
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_gas_limit_increase_exceeding_limit_off_by_one(
    spec, state
):
    """A bid one over the EIP-1559 max (when target is above the max) is ignored."""
    yield from _run_bid_gas_limit_scenario(
        spec,
        state,
        parent_gas_limit=60_000_000,
        bid_gas_limit=60_058_593,
        target_gas_limit=100_000_000,
        expected_result="ignore",
        expected_reason="bid's gas limit is not compatible with the proposer's target",
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_gas_limit_decrease_within_limit(spec, state):
    """A bid with gas_limit lowered within the EIP-1559 step toward target is valid."""
    yield from _run_bid_gas_limit_scenario(
        spec,
        state,
        parent_gas_limit=60_000_000,
        bid_gas_limit=59_999_990,
        target_gas_limit=59_999_990,
        expected_result="valid",
        expected_reason=None,
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_gas_limit_decrease_exceeding_limit(spec, state):
    """When target is below the EIP-1559 min, a bid pinned to the min value is valid."""
    yield from _run_bid_gas_limit_scenario(
        spec,
        state,
        parent_gas_limit=60_000_000,
        bid_gas_limit=59_941_408,
        target_gas_limit=30_000_000,
        expected_result="valid",
        expected_reason=None,
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__ignore_gas_limit_decrease_exceeding_limit_off_by_one(
    spec, state
):
    """A bid one under the EIP-1559 min (when target is below the min) is ignored."""
    yield from _run_bid_gas_limit_scenario(
        spec,
        state,
        parent_gas_limit=60_000_000,
        bid_gas_limit=59_941_407,
        target_gas_limit=30_000_000,
        expected_result="ignore",
        expected_reason="bid's gas limit is not compatible with the proposer's target",
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_gas_limit_target_equals_parent(spec, state):
    """A bid whose gas_limit equals both target and parent gas_limit is valid."""
    yield from _run_bid_gas_limit_scenario(
        spec,
        state,
        parent_gas_limit=60_000_000,
        bid_gas_limit=60_000_000,
        target_gas_limit=60_000_000,
        expected_result="valid",
        expected_reason=None,
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_gas_limit_parent_under_step(spec, state):
    """A bid is valid when parent gas_limit is below the 1024 step (step floors to 1)."""
    yield from _run_bid_gas_limit_scenario(
        spec,
        state,
        parent_gas_limit=1023,
        bid_gas_limit=1023,
        target_gas_limit=60_000_000,
        expected_result="valid",
        expected_reason=None,
    )


@with_gloas_and_later
@spec_state_test_with_matching_config
def test_gossip_execution_payload_bid__valid_requires_state_advanced_across_epoch(spec, state):
    """
    A bid that is only coverable because validation advances the state across
    the epoch boundary.

    The chain finalizes epoch 1 organically (activating the builders), and a
    block then records a sub-quorum pending payment against builder 0. The
    bid's parent is at the last slot of an epoch, and the bid claims the
    builder's entire coverable balance, so the pending payment makes it
    uncoverable at the parent's slot. Validation advances the state to the
    bid's slot (the first slot of the next epoch), where
    process_builder_pending_payments has dropped the payment -- so the bid is
    valid. If the advance were removed, validation would yield an "ignore"
    instead.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload_bid"

    store, blocks, parent_root, builder_index, pending_value = (
        setup_store_finalized_with_pending_payment(spec, state)
    )
    head_payload = record_head_payload(spec, state, store, blocks)
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", get_blocks_meta(blocks, head_payload)

    # The bid claims the builder's entire coverable balance: coverable only
    # once the pending payment is dropped at the epoch transition.
    bid_value = spec.Gwei(state.builders[builder_index].balance - spec.MIN_DEPOSIT_AMOUNT)
    assert pending_value > 0
    assert not spec.can_builder_cover_bid(state, builder_index, bid_value)
    advanced_state = state.copy()
    spec.process_slots(advanced_state, spec.Slot(state.slot + 1))
    assert spec.can_builder_cover_bid(advanced_state, builder_index, bid_value)

    seen = get_seen(spec)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    messages = []

    common_fee = spec.ExecutionAddress(b"\x11" * 20)
    parent_gas_limit = state.latest_execution_payload_bid.gas_limit

    # The first proposal slot after the parent is the first slot of the next
    # epoch, so validating the bid must advance the state across the boundary.
    current_time_ms += 50
    proposal_slot, validator_index = find_upcoming_proposal_slot(spec, state)
    assert spec.compute_epoch_at_slot(proposal_slot) == spec.compute_epoch_at_slot(state.slot) + 1
    signed_prefs = build_signed_proposer_preferences(
        spec,
        state,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=common_fee,
        target_gas_limit=parent_gas_limit,
    )
    yield get_filename(signed_prefs), signed_prefs
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_proposer_preferences=signed_prefs,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_prefs),
            "expected": result,
        }
    )

    current_time_ms += 10
    yield get_filename(head_payload), head_payload
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=head_payload
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "message": get_filename(head_payload),
            "expected": result,
        }
    )

    signed_bid = build_signed_bid(
        spec,
        state,
        builder_index=builder_index,
        slot=proposal_slot,
        parent_block_hash=head_payload.message.payload.block_hash,
        parent_block_root=parent_root,
        fee_recipient=common_fee,
        gas_limit=parent_gas_limit,
        value=bid_value,
    )
    yield get_filename(signed_bid), signed_bid

    current_time_ms += 40
    current_time_ms = _advance_to_payload_attestation_due(
        spec, store, signed_bid.message.slot, current_time_ms
    )
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_execution_payload_bid=signed_bid,
        current_time_ms=current_time_ms,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_bid),
            "expected": result,
        }
    )

    yield "messages", "meta", messages
