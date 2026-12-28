from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_to,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import (
    GLOAS,
    IZAR,
)
from eth_consensus_specs.test.helpers.execution_payload import (
    build_signed_execution_payload_envelope,
    commit_bid_to_execution_payload,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    get_genesis_forkchoice_store_and_block,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_spec_block_payload_statuses,
    PAYLOAD_STATUS_INVALIDATED,
    PAYLOAD_STATUS_NOT_VALIDATED,
    PAYLOAD_STATUS_VALID,
    run_validate_gossip,
    wrap_genesis_block,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.state import next_slot, state_transition_and_sign_block


def create_signed_aggregate_and_proof(spec, state, attestation):
    committee_index = spec.get_committee_indices(attestation.committee_bits)[0]
    committee = spec.get_beacon_committee(state, attestation.data.slot, committee_index)

    aggregator_index = None
    for index in committee:
        privkey = privkeys[index]
        selection_proof = spec.get_slot_signature(state, attestation.data.slot, privkey)
        if spec.is_aggregator(state, attestation.data.slot, committee_index, selection_proof):
            aggregator_index = index
            break

    if aggregator_index is None:
        aggregator_index = committee[0]

    privkey = privkeys[aggregator_index]
    aggregate_and_proof = spec.get_aggregate_and_proof(
        state, aggregator_index, attestation, privkey
    )
    signature = spec.get_aggregate_and_proof_signature(state, aggregate_and_proof, privkey)

    return spec.SignedAggregateAndProof(message=aggregate_and_proof, signature=signature)


def prepare_signed_aggregate(spec, state):
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()
    next_slot(spec, state)
    attestation = get_valid_attestation(spec, state, signed=True, beacon_block_root=anchor_root)
    signed_agg = create_signed_aggregate_and_proof(spec, state, attestation)
    return store, signed_anchor, signed_agg


@with_all_phases_from_to(GLOAS, IZAR)
@spec_state_test
def test_gossip_beacon_aggregate_and_proof__reject_data_index_too_high(spec, state):
    """An aggregate with data.index >= 2 is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_aggregate_and_proof"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, signed_anchor, signed_agg = prepare_signed_aggregate(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    # Bump the data index past the gloas-allowed range.
    signed_agg.message.aggregate.data.index = spec.CommitteeIndex(2)

    yield get_filename(signed_agg), signed_agg

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, signed_agg.message.aggregate.data.slot
    )
    messages = []

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_aggregate_and_proof=signed_agg,
        current_time_ms=current_time_ms,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "aggregate data index must be 0 or 1"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_agg),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


def prepare_same_slot_aggregate(spec, state, payload_index):
    """
    Build a block at the next slot, register it in the store, then build a
    signed aggregate whose data.slot matches that block's slot.
    Returns (store, signed_anchor, signed_block, signed_agg, block_root).
    """
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    block = build_empty_block_for_next_slot(spec, state)
    signed_block = state_transition_and_sign_block(spec, state, block)
    block_root = signed_block.message.hash_tree_root()
    store.blocks[block_root] = signed_block.message
    store.block_states[block_root] = state.copy()

    attestation = get_valid_attestation(
        spec,
        state,
        beacon_block_root=block_root,
        payload_index=payload_index,
        signed=True,
    )
    signed_agg = create_signed_aggregate_and_proof(spec, state, attestation)
    return store, signed_anchor, signed_block, signed_agg, block_root


def prepare_past_slot_aggregate(spec, state, payload_index, install_payload=False):
    """
    Build a block, register it, advance state so data.slot != block.slot, then
    build a signed aggregate with the requested ``data.index``.
    When ``install_payload`` is set, the block's execution payload envelope is
    delivered to the store so ``is_payload_verified`` returns True.
    Returns (store, signed_anchor, signed_block, signed_agg, block_root,
    signed_envelope).
    """
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    block = build_empty_block_for_next_slot(spec, state)
    if install_payload:
        commit_bid_to_execution_payload(spec, state, block)
    signed_block = state_transition_and_sign_block(spec, state, block)
    block_root = signed_block.message.hash_tree_root()
    store.blocks[block_root] = signed_block.message
    store.block_states[block_root] = state.copy()

    signed_envelope = None
    if install_payload:
        signed_envelope = build_signed_execution_payload_envelope(
            spec, state, block_root, signed_block
        )
        store.payloads[block_root] = signed_envelope.message

    next_slot(spec, state)

    attestation = get_valid_attestation(
        spec,
        state,
        beacon_block_root=block_root,
        payload_index=payload_index,
        signed=True,
    )
    signed_agg = create_signed_aggregate_and_proof(spec, state, attestation)
    return store, signed_anchor, signed_block, signed_agg, block_root, signed_envelope


@with_all_phases_from_to(GLOAS, IZAR)
@spec_state_test
def test_gossip_beacon_aggregate_and_proof__reject_same_slot_with_payload(spec, state):
    """A same-slot aggregate with data.index != 0 is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_aggregate_and_proof"
    yield "state", anchor_state

    store, signed_anchor, signed_block, signed_agg, _ = prepare_same_slot_aggregate(
        spec, state, payload_index=1
    )
    seen = get_seen(spec)
    yield get_filename(signed_anchor), signed_anchor
    yield get_filename(signed_block), signed_block
    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {"block": get_filename(signed_block)},
        ],
    )
    yield get_filename(signed_agg), signed_agg

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, signed_agg.message.aggregate.data.slot
    )
    messages = []

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_aggregate_and_proof=signed_agg,
        current_time_ms=current_time_ms,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "same-slot attestation must attest with index 0"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_agg),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_all_phases_from_to(GLOAS, IZAR)
@spec_state_test
def test_gossip_beacon_aggregate_and_proof__ignore_payload_envelope_unseen(spec, state):
    """A data.index=1 aggregate with no known payload envelope is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_aggregate_and_proof"
    yield "state", anchor_state

    store, signed_anchor, signed_block, signed_agg, _, _ = prepare_past_slot_aggregate(
        spec, state, payload_index=1
    )
    seen = get_seen(spec)
    yield get_filename(signed_anchor), signed_anchor
    yield get_filename(signed_block), signed_block
    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {"block": get_filename(signed_block)},
        ],
    )
    yield get_filename(signed_agg), signed_agg

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, signed_agg.message.aggregate.data.slot
    )
    messages = []

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_aggregate_and_proof=signed_agg,
        current_time_ms=current_time_ms,
        block_payload_statuses={},
    )
    assert result == "ignore"
    assert reason == "execution payload envelope has not been seen"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_agg),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_all_phases_from_to(GLOAS, IZAR)
@spec_state_test
def test_gossip_beacon_aggregate_and_proof__ignore_payload_pending_el_validation(spec, state):
    """A data.index=1 aggregate with an optimistic payload is ignored."""
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_aggregate_and_proof"
    yield "state", anchor_state

    store, signed_anchor, signed_block, signed_agg, block_root, signed_envelope = (
        prepare_past_slot_aggregate(spec, state, payload_index=1, install_payload=True)
    )
    seen = get_seen(spec)
    yield get_filename(signed_anchor), signed_anchor
    yield get_filename(signed_block), signed_block
    yield get_filename(signed_envelope), signed_envelope
    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {
                "block": get_filename(signed_block),
                "payload": get_filename(signed_envelope),
                "payload_status": PAYLOAD_STATUS_NOT_VALIDATED,
            },
        ],
    )
    yield get_filename(signed_agg), signed_agg

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, signed_agg.message.aggregate.data.slot
    )
    messages = []

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_aggregate_and_proof=signed_agg,
        current_time_ms=current_time_ms,
        block_payload_statuses=get_spec_block_payload_statuses(
            spec, {block_root: PAYLOAD_STATUS_NOT_VALIDATED}
        ),
    )
    assert result == "ignore"
    assert reason == "attested payload is optimistic"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_agg),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_all_phases_from_to(GLOAS, IZAR)
@spec_state_test
def test_gossip_beacon_aggregate_and_proof__reject_payload_failed_el_validation(spec, state):
    """A data.index=1 aggregate whose payload was EL-invalidated is rejected."""
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_aggregate_and_proof"
    yield "state", anchor_state

    store, signed_anchor, signed_block, signed_agg, block_root, signed_envelope = (
        prepare_past_slot_aggregate(spec, state, payload_index=1, install_payload=True)
    )
    seen = get_seen(spec)
    yield get_filename(signed_anchor), signed_anchor
    yield get_filename(signed_block), signed_block
    yield get_filename(signed_envelope), signed_envelope
    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {
                "block": get_filename(signed_block),
                "payload": get_filename(signed_envelope),
                "payload_status": PAYLOAD_STATUS_INVALIDATED,
            },
        ],
    )
    yield get_filename(signed_agg), signed_agg

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, signed_agg.message.aggregate.data.slot
    )
    messages = []

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_aggregate_and_proof=signed_agg,
        current_time_ms=current_time_ms,
        block_payload_statuses=get_spec_block_payload_statuses(
            spec, {block_root: PAYLOAD_STATUS_INVALIDATED}
        ),
    )
    assert result == "reject"
    assert reason == "attested payload is invalid"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_agg),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_all_phases_from_to(GLOAS, IZAR)
@spec_state_test
def test_gossip_beacon_aggregate_and_proof__valid_payload_validated(spec, state):
    """A data.index=1 aggregate whose payload passed EL validation is valid."""
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_aggregate_and_proof"
    yield "state", anchor_state

    store, signed_anchor, signed_block, signed_agg, block_root, signed_envelope = (
        prepare_past_slot_aggregate(spec, state, payload_index=1, install_payload=True)
    )
    seen = get_seen(spec)
    yield get_filename(signed_anchor), signed_anchor
    yield get_filename(signed_block), signed_block
    yield get_filename(signed_envelope), signed_envelope
    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {
                "block": get_filename(signed_block),
                "payload": get_filename(signed_envelope),
                "payload_status": PAYLOAD_STATUS_VALID,
            },
        ],
    )
    yield get_filename(signed_agg), signed_agg

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, signed_agg.message.aggregate.data.slot
    )
    messages = []

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_aggregate_and_proof=signed_agg,
        current_time_ms=current_time_ms,
        block_payload_statuses=get_spec_block_payload_statuses(
            spec, {block_root: PAYLOAD_STATUS_VALID}
        ),
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_agg),
            "expected": result,
        }
    )

    yield "messages", "meta", messages


@with_all_phases_from_to(GLOAS, IZAR)
@spec_state_test
def test_gossip_beacon_aggregate_and_proof__ignore_payload_status_without_envelope(spec, state):
    """A data.index=1 aggregate is ignored when the payload envelope was not delivered.

    An EL validation status may be present for a block whose payload envelope
    has not been locally delivered. The payload-present vote must still be
    ignored, since ``is_payload_verified`` is False, rather than accepted on the
    strength of a status entry alone.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_aggregate_and_proof"
    yield "state", anchor_state

    # Note: install_payload is left False, so the envelope is never delivered.
    store, signed_anchor, signed_block, signed_agg, block_root, _ = prepare_past_slot_aggregate(
        spec, state, payload_index=1
    )
    seen = get_seen(spec)
    yield get_filename(signed_anchor), signed_anchor
    yield get_filename(signed_block), signed_block
    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {
                "block": get_filename(signed_block),
                "payload_status": PAYLOAD_STATUS_VALID,
            },
        ],
    )
    yield get_filename(signed_agg), signed_agg

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, signed_agg.message.aggregate.data.slot
    )
    messages = []

    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        signed_aggregate_and_proof=signed_agg,
        current_time_ms=current_time_ms,
        block_payload_statuses=get_spec_block_payload_statuses(
            spec, {block_root: PAYLOAD_STATUS_VALID}
        ),
    )
    assert result == "ignore"
    assert reason == "execution payload envelope has not been seen"
    messages.append(
        {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(signed_agg),
            "expected": result,
            "reason": reason,
        }
    )

    yield "messages", "meta", messages
