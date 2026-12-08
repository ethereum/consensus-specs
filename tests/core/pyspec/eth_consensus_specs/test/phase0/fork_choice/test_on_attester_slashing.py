from eth_consensus_specs.test.context import always_bls, spec_state_test, with_all_phases
from eth_consensus_specs.test.helpers.attester_slashings import get_valid_attester_slashing
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attester_slashing,
    get_genesis_forkchoice_store_and_block,
    tick_and_add_block,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


@with_all_phases
@spec_state_test
@always_bls
def test_wire_slashing(spec, state):
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    steps = []
    yield from add_attester_slashing(spec, store, slashing, steps)
    assert store.equivocating_indices == set(slashing.attestation_1.attesting_indices)
    yield "steps", steps


@with_all_phases
@spec_state_test
@always_bls
def test_block_slashing(spec, state):
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    block = build_empty_block_for_next_slot(spec, state)
    block.body.attester_slashings = [slashing]
    signed_block = state_transition_and_sign_block(spec, state, block)
    steps = []
    yield from tick_and_add_block(spec, store, signed_block, steps)
    assert store.equivocating_indices == set(slashing.attestation_1.attesting_indices)
    yield "steps", steps
