from eth_consensus_specs.test.context import spec_state_test, with_all_phases
from eth_consensus_specs.test.helpers.block import (
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    state_transition_and_sign_block,
)


@with_all_phases
@spec_state_test
def test_update_checkpoints_stores_justified_state(spec, state):
    store = get_genesis_forkchoice_store(spec, state)

    # A block in a later epoch, in the store but with no checkpoint state stored for it.
    next_epoch(spec, state)
    block = build_empty_block_for_next_slot(spec, state)
    state_transition_and_sign_block(spec, state, block)
    block_root = block.hash_tree_root()
    store.blocks[block_root] = block.copy()
    store.block_states[block_root] = state.copy()

    new_justified = spec.Checkpoint(
        epoch=spec.compute_epoch_at_slot(block.slot),
        root=block_root,
    )
    assert new_justified.epoch > store.justified_checkpoint.epoch
    assert new_justified not in store.checkpoint_states

    spec.update_checkpoints(store, new_justified, store.finalized_checkpoint)

    # The justified checkpoint moved, and get_weight can read its state without a KeyError.
    assert store.justified_checkpoint == new_justified
    assert store.justified_checkpoint in store.checkpoint_states
