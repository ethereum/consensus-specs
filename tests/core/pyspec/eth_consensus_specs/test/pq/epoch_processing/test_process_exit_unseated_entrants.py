from eth_consensus_specs.test.context import spec_configured_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.reserve import (
    add_entrant,
    finalize_entry,
    free_places,
)
from eth_consensus_specs.test.pq.epoch_processing.test_process_seat_updates import (
    CAP,
    promoted,
    replaced,
    setup_full_active_set,
)


def run_process_exit_unseated_entrants(spec, state):
    yield from run_epoch_processing_with(spec, state, "exit_unseated_entrants")


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_entrant_equal_to_smallest_exited(spec, state):
    """
    An entrant must hold strictly more than the validator it replaces, so that
    booking its effective balance covers both for the weak subjectivity
    period. One that holds as much as the smallest active validator wins no
    seat, and is exited without consuming exit churn, so the sweep refunds it.
    """
    setup_full_active_set(spec, state, [1, 2, 3, 4])
    # All active validators hold 32 ETH
    index = add_entrant(spec, state, 32, compounding=False)
    finalize_entry(spec, state, index)
    pre_earliest = state.earliest_consolidation_epoch
    pre_earliest_exit = state.earliest_exit_epoch
    pre_exit_balance_to_consume = state.exit_balance_to_consume

    yield from run_process_exit_unseated_entrants(spec, state)

    current_epoch = spec.get_current_epoch(state)
    entrant = state.validators[index]
    assert entrant.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.exit_epoch == current_epoch
    assert entrant.withdrawable_epoch == (
        current_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert not spec.is_reserve_validator(state, index, current_epoch)
    assert state.earliest_consolidation_epoch == pre_earliest
    assert state.earliest_exit_epoch == pre_earliest_exit
    assert state.exit_balance_to_consume == pre_exit_balance_to_consume
    assert replaced(spec, state) == []


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_entrant_exited_when_every_active_validator_exits(spec, state):
    """
    When every active validator is exiting, each keeps its seat until its
    exit epoch, so no seat is left to win even with churn to spare, and the
    entrant is exited.
    """
    setup_full_active_set(spec, state, [1, 2, 3, 4])
    index = add_entrant(spec, state, 64)
    finalize_entry(spec, state, index)
    current_epoch = spec.get_current_epoch(state)
    for active_index in spec.get_active_validator_indices(state, current_epoch):
        state.validators[active_index].exit_epoch = current_epoch + 10
        state.validators[active_index].withdrawable_epoch = current_epoch + 20
    assert spec.get_consolidation_churn_limit(state) > spec.MIN_ACTIVATION_BALANCE
    pre_earliest = state.earliest_consolidation_epoch

    yield from run_process_exit_unseated_entrants(spec, state)

    entrant = state.validators[index]
    assert entrant.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.exit_epoch == current_epoch
    assert state.earliest_consolidation_epoch == pre_earliest
    assert replaced(spec, state) == []


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2, "CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 64},
    activate_at_genesis=True,
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_entrant_exited_without_consolidation_churn(spec, state):
    """
    While consolidations stop, no validator wins a seat, but an entrant whose
    entry is finalized is still exited, so the sweep refunds it.
    """
    setup_full_active_set(spec, state, [1, 2, 3, 4])
    index = add_entrant(spec, state, 64)
    finalize_entry(spec, state, index)
    free_places(spec, state, [10])
    assert spec.get_consolidation_churn_limit(state) <= spec.MIN_ACTIVATION_BALANCE

    yield from run_process_exit_unseated_entrants(spec, state)

    current_epoch = spec.get_current_epoch(state)
    entrant = state.validators[index]
    assert entrant.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.exit_epoch == current_epoch
    assert promoted(spec, state, [1, 2, 3, 4]) == []
    assert replaced(spec, state) == []
