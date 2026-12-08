from eth_consensus_specs.test.context import always_bls, spec_state_test, with_all_phases
from eth_consensus_specs.test.helpers.attester_slashings import get_valid_attester_slashing
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot, sign_block
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attester_slashing,
    get_genesis_forkchoice_store_and_block,
    tick_and_add_block,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


def _run_wire_slashing(spec, state, slashing, valid=True):
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    steps = []
    yield from add_attester_slashing(spec, store, slashing, steps, valid=valid)
    expected = set(slashing.attestation_1.attesting_indices) if valid else set()
    assert store.equivocating_indices == expected
    yield "steps", steps


@with_all_phases
@spec_state_test
@always_bls
def test_wire_slashing(spec, state):
    slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    yield from _run_wire_slashing(spec, state, slashing)


@with_all_phases
@spec_state_test
@always_bls
def test_invalid_second_signature(spec, state):
    slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    slashing.attestation_2.signature = spec.BLSSignature()
    yield from _run_wire_slashing(spec, state, slashing, valid=False)


@with_all_phases
@spec_state_test
@always_bls
def test_invalid_indices(spec, state):
    slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    index = slashing.attestation_2.attesting_indices[0]
    slashing.attestation_2.attesting_indices = spec.AttestingIndices(data=[index, index])
    yield from _run_wire_slashing(spec, state, slashing, valid=False)


@with_all_phases
@spec_state_test
@always_bls
def test_block_slashing(spec, state):
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    block = build_empty_block_for_next_slot(spec, state)
    block.body.attester_slashings = type(block.body.attester_slashings)(data=[slashing])
    signed_block = state_transition_and_sign_block(spec, state, block)
    steps = []
    yield from tick_and_add_block(spec, store, signed_block, steps)
    assert store.equivocating_indices == set(slashing.attestation_1.attesting_indices)
    yield "steps", steps


@with_all_phases
@spec_state_test
@always_bls
def test_block_with_invalid_slashing_signature(spec, state):
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    block = build_empty_block_for_next_slot(spec, state)
    block.body.attester_slashings = type(block.body.attester_slashings)(data=[slashing])
    signed_block = state_transition_and_sign_block(spec, state.copy(), block)
    signed_block.message.body.attester_slashings[0].attestation_2.signature = spec.BLSSignature()
    # Re-sign the containing block, isolating the invalid inner signature.
    signed_block = sign_block(spec, state, signed_block.message)
    steps = []
    yield from tick_and_add_block(spec, store, signed_block, steps, valid=False)
    assert signed_block.message.hash_tree_root() not in store.block_states
    assert not store.equivocating_indices
    yield "steps", steps
