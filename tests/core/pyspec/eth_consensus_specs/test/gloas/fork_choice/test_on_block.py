from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_all_phases_from_to,
    with_gloas_and_later,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.constants import GLOAS, IZAR
from eth_consensus_specs.test.helpers.execution_payload import (
    build_signed_execution_payload_envelope,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    add_execution_payload,
    check_head_against_root,
    output_head_check,
    setup_one_block_store,
    tick_and_add_block,
    tick_store_to_slot,
)
from eth_consensus_specs.test.helpers.proposer_slashings import (
    get_valid_proposer_slashing,
)
from eth_consensus_specs.test.helpers.state import (
    state_transition_and_sign_block,
)


@with_gloas_and_later
@spec_state_test
def test_on_block_parent_full_rejects_unverified_payload(spec, state):
    """
    Test that on_block rejects a child claiming a full parent when the
    parent's execution payload has not been verified.
    """
    store, _, block_state, signed_block, test_steps = yield from setup_one_block_store(spec, state)

    # Build a child that points its bid at parent.bid.block_hash so it claims
    # the parent is FULL
    tick_store_to_slot(spec, store, block_state.slot + 1, test_steps)
    child_state = block_state.copy()
    child = build_empty_block_for_next_slot(spec, child_state)
    child.body.signed_execution_payload_bid.message.parent_block_hash = (
        signed_block.message.body.signed_execution_payload_bid.message.block_hash
    )
    child.body.signed_execution_payload_bid.message.block_hash = spec.Hash32(b"\x42" * 32)
    signed_child = state_transition_and_sign_block(spec, child_state, child)

    yield from tick_and_add_block(spec, store, signed_child, test_steps, valid=False)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


@with_gloas_and_later
@spec_state_test
def test_on_block_parent_full_accepts_verified_payload(spec, state):
    """
    Test that on_block accepts a child claiming a full parent when the
    parent's execution payload has been verified.
    """
    store, block_root, block_state, signed_block, test_steps = yield from setup_one_block_store(
        spec, state
    )

    # Deliver the parent's envelope so is_payload_verified returns True
    envelope = build_signed_execution_payload_envelope(spec, block_state, block_root, signed_block)
    yield from add_execution_payload(spec, store, envelope, test_steps)

    # Build the same FULL-claim child fixture as the rejection test
    tick_store_to_slot(spec, store, block_state.slot + 1, test_steps)
    child_state = block_state.copy()
    child = build_empty_block_for_next_slot(spec, child_state)
    child.body.signed_execution_payload_bid.message.parent_block_hash = (
        signed_block.message.body.signed_execution_payload_bid.message.block_hash
    )
    child.body.signed_execution_payload_bid.message.block_hash = spec.Hash32(b"\x42" * 32)
    signed_child = state_transition_and_sign_block(spec, child_state, child)

    yield from tick_and_add_block(spec, store, signed_child, test_steps)
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


@with_all_phases_from_to(GLOAS, IZAR)
@spec_configured_state_test({"ATTESTER_SLASHINGS_DISABLED_EPOCH": 0}, activate_at_genesis=True)
def test_on_block_rejects_attester_slashing(spec, state):
    """
    Test that on_block rejects a block with an attester slashing, and accepts
    the same block without it.
    """
    store, block_root, block_state, _, test_steps = yield from setup_one_block_store(spec, state)

    # The block is valid apart from its attester slashing
    attester_slashing = get_valid_attester_slashing(spec, block_state, signed_1=True, signed_2=True)
    slashing_state = block_state.copy()
    slashing_block = build_empty_block_for_next_slot(spec, slashing_state)
    slashing_block.body.attester_slashings = spec.AttesterSlashings(data=[attester_slashing])
    signed_slashing_block = state_transition_and_sign_block(spec, slashing_state, slashing_block)

    yield from tick_and_add_block(spec, store, signed_slashing_block, test_steps, valid=False)
    assert len(store.equivocating_indices) == 0
    check_head_against_root(spec, store, block_root)

    child_state = block_state.copy()
    child = build_empty_block_for_next_slot(spec, child_state)
    signed_child = state_transition_and_sign_block(spec, child_state, child)

    yield from tick_and_add_block(spec, store, signed_child, test_steps)
    check_head_against_root(spec, store, signed_child.message.hash_tree_root())
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps


@with_gloas_and_later
@spec_configured_state_test({"ATTESTER_SLASHINGS_DISABLED_EPOCH": 0}, activate_at_genesis=True)
def test_on_block_accepts_proposer_slashing(spec, state):
    """
    Test that on_block accepts a block with a proposer slashing, since only
    attester slashings are disabled.
    """
    store, _, block_state, _, test_steps = yield from setup_one_block_store(spec, state)

    proposer_slashing = get_valid_proposer_slashing(spec, block_state, signed_1=True, signed_2=True)
    child_state = block_state.copy()
    child = build_empty_block_for_next_slot(spec, child_state)
    child.body.proposer_slashings = spec.ProposerSlashings(data=[proposer_slashing])
    signed_child = state_transition_and_sign_block(spec, child_state, child)

    yield from tick_and_add_block(spec, store, signed_child, test_steps)
    check_head_against_root(spec, store, signed_child.message.hash_tree_root())
    output_head_check(spec, store, test_steps)
    yield "steps", test_steps
