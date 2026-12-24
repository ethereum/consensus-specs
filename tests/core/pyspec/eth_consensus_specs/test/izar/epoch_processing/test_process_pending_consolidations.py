from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.izar.attesting_set import move_outside_attesting_set


@with_izar_and_later
@spec_state_test
def test_consolidation_outside_attesting_set(spec, state):
    """
    A pending consolidation completes when its source and its target are in no
    attesting set.
    """
    source_index, target_index = 0, 1
    for index in (source_index, target_index):
        move_outside_attesting_set(spec, state, index)
    source = state.validators[source_index]
    source.exit_epoch = spec.get_current_epoch(state)
    source.withdrawable_epoch = source.exit_epoch + 1
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=source_index, target_index=target_index)
    )
    pre_balances = state.balances.copy()

    yield from run_epoch_processing_with(spec, state, "process_pending_consolidations")

    assert len(state.pending_consolidations) == 0
    assert state.balances[source_index] == 0
    assert state.balances[target_index] == pre_balances[target_index] + pre_balances[source_index]
