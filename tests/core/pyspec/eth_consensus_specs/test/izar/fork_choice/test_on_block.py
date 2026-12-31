from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    check_head_against_root,
    output_head_check,
    setup_one_block_store,
    tick_and_add_block,
)
from eth_consensus_specs.test.helpers.state import (
    state_transition_and_sign_block,
)


@with_izar_and_later
@spec_configured_state_test({"ATTESTER_SLASHINGS_DISABLED_EPOCH": 0}, activate_at_genesis=True)
def test_on_block_accepts_attester_slashing(spec, state):
    """
    Test that on_block accepts a block with an attester slashing from Izar,
    though ``ATTESTER_SLASHINGS_DISABLED_EPOCH`` has passed.
    """
    store, _, block_state, _, test_steps = yield from setup_one_block_store(spec, state)

    attester_slashing = get_valid_attester_slashing(spec, block_state, signed_1=True, signed_2=True)
    child_state = block_state.copy()
    child = build_empty_block_for_next_slot(spec, child_state)
    child.body.attester_slashings = spec.AttesterSlashings(data=[attester_slashing])
    signed_child = state_transition_and_sign_block(spec, child_state, child)

    yield from tick_and_add_block(spec, store, signed_child, test_steps)
    assert store.equivocating_indices == set(attester_slashing.attestation_1.attesting_indices)
    check_head_against_root(spec, store, signed_child.message.hash_tree_root())
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps
