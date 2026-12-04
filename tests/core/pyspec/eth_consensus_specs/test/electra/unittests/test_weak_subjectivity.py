from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_state_test,
    with_electra_and_later,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store
from eth_consensus_specs.test.helpers.state import (
    next_slots,
    state_transition_and_sign_block,
    transition_to,
)


def tick_to_slot(spec, store, slot):
    spec.on_tick(store, store.genesis_time_ms + slot * spec.config.SLOT_DURATION_MS)


@with_electra_and_later
@spec_state_test
def test_is_within_weak_subjectivity_period__block_at_epoch_start(spec, state):
    store = get_genesis_forkchoice_store(spec, state)
    epoch = spec.Epoch(2)
    transition_to(spec, state, spec.compute_start_slot_at_epoch(epoch) - 1)
    block = build_empty_block_for_next_slot(spec, state)
    signed_block = state_transition_and_sign_block(spec, state, block)
    checkpoint = spec.Checkpoint(epoch=epoch, root=signed_block.message.hash_tree_root())
    tick_to_slot(spec, store, state.slot)

    # The post-state of the block is at the first slot of the epoch
    assert state.slot == spec.compute_start_slot_at_epoch(epoch)
    assert spec.is_within_weak_subjectivity_period(store, state, checkpoint)

    # A later state of the same epoch holds the root in its block roots
    next_slots(spec, state, 1)
    assert spec.is_within_weak_subjectivity_period(store, state, checkpoint)


@with_electra_and_later
@spec_state_test
def test_is_within_weak_subjectivity_period__skipped_epoch_start(spec, state):
    store = get_genesis_forkchoice_store(spec, state)
    epoch = spec.Epoch(2)
    transition_to(spec, state, spec.compute_start_slot_at_epoch(epoch) - 2)
    block = build_empty_block_for_next_slot(spec, state)
    signed_block = state_transition_and_sign_block(spec, state, block)
    checkpoint = spec.Checkpoint(epoch=epoch, root=signed_block.message.hash_tree_root())

    # The checkpoint state is advanced through the empty first slot of the epoch
    transition_to(spec, state, spec.compute_start_slot_at_epoch(epoch))
    tick_to_slot(spec, store, state.slot)
    assert spec.is_within_weak_subjectivity_period(store, state, checkpoint)


@with_electra_and_later
@spec_state_test
def test_is_within_weak_subjectivity_period__wrong_root(spec, state):
    store = get_genesis_forkchoice_store(spec, state)
    epoch = spec.Epoch(2)
    transition_to(spec, state, spec.compute_start_slot_at_epoch(epoch))
    tick_to_slot(spec, store, state.slot)
    checkpoint = spec.Checkpoint(epoch=epoch, root=spec.Root(b"\x01" * 32))

    expect_assertion_error(
        lambda: spec.is_within_weak_subjectivity_period(store, state, checkpoint)
    )
