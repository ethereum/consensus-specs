from eth_consensus_specs.test.context import spec_configured_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.reserve import (
    free_places,
    move_to_reserve,
    set_fork_in_past,
)

# Minimal genesis has 64 validators; the cap leaves room for the reserve
CAP = 60


def run_process_registry_updates(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_registry_updates")


def setup_full_active_set(spec, state, inactive, unregistered=()):
    """
    The fork some epochs ago, ``inactive`` in the reserve since it, and
    the active set at the cap.
    """
    set_fork_in_past(spec, state)
    for index in inactive:
        move_to_reserve(spec, state, index, registered=index not in unregistered)
    current_epoch = spec.get_current_epoch(state)
    assert len(spec.get_active_validator_indices(state, current_epoch)) == CAP


def set_balance(spec, state, index, eth):
    state.validators[index].effective_balance = eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[index] = eth * spec.EFFECTIVE_BALANCE_INCREMENT


def promoted(spec, state, indices):
    return [
        index
        for index in indices
        if state.validators[index].activation_epoch < spec.FAR_FUTURE_EPOCH
    ]


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_refill_largest_balance_first(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    for index, eth in ((1, 40), (2, 64), (3, 48), (4, 48)):
        set_balance(spec, state, index, eth)
    free_places(spec, state, [10, 11])

    yield from run_process_registry_updates(spec, state)

    # 2 is largest; 3 and 4 tie and the lower index goes
    assert promoted(spec, state, inactive) == [2, 3]
    assert state.validators[2].activation_epoch <= state.validators[3].activation_epoch
    assert state.validators[3].activation_epoch > spec.get_current_epoch(state)
    epoch = state.validators[3].activation_epoch
    assert len(spec.get_active_validator_indices(state, epoch)) == CAP


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_refill_waits_for_exit_epoch(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    # Exiting, but not yet exited: its place is still taken
    state.validators[10].exit_epoch = spec.get_current_epoch(state) + 1
    state.validators[10].withdrawable_epoch = spec.get_current_epoch(state) + 2

    yield from run_process_registry_updates(spec, state)

    assert promoted(spec, state, inactive) == []


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_refill_skips_unregistered_and_exited(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive, unregistered=[1])
    # 2 left the reserve by a full exit
    state.validators[2].exit_epoch = spec.get_current_epoch(state)
    state.validators[2].withdrawable_epoch = spec.get_current_epoch(state)
    free_places(spec, state, [10, 11, 12])

    yield from run_process_registry_updates(spec, state)

    assert promoted(spec, state, inactive) == [3, 4]


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_refill_waits_for_finalized_fork_epoch(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    state.finalized_checkpoint.epoch = state.fork.epoch - 1
    free_places(spec, state, [10])

    yield from run_process_registry_updates(spec, state)

    assert promoted(spec, state, inactive) == []


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2, "CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 64},
    activate_at_genesis=True,
)
def test_refill_stops_without_consolidation_churn(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    free_places(spec, state, [10])
    assert spec.get_consolidation_churn_limit(state) <= spec.MIN_ACTIVATION_BALANCE

    yield from run_process_registry_updates(spec, state)

    assert promoted(spec, state, inactive) == []


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_refill_charges_consolidation_churn(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    # More than one epoch of consolidation churn each
    for index in inactive:
        set_balance(spec, state, index, 96)
    free_places(spec, state, [10, 11, 12])
    pre_earliest = state.earliest_consolidation_epoch

    yield from run_process_registry_updates(spec, state)

    epochs = [state.validators[index].activation_epoch for index in promoted(spec, state, inactive)]
    assert len(epochs) == 3
    assert epochs[0] < epochs[1] < epochs[2]
    assert state.earliest_consolidation_epoch == epochs[2] > pre_earliest


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_refill_counts_scheduled_validators(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    free_places(spec, state, [10])
    # 1 is already scheduled into the freed place
    state.validators[1].activation_epoch = spec.compute_activation_exit_epoch(
        spec.get_current_epoch(state)
    )

    yield from run_process_registry_updates(spec, state)

    assert promoted(spec, state, inactive) == [1]


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_refill_skips_below_activation_balance(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    set_balance(spec, state, 1, 31)
    free_places(spec, state, [10])

    yield from run_process_registry_updates(spec, state)

    assert promoted(spec, state, inactive) == [2]


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_refill_returns_replaced_validator(spec, state):
    """
    A replaced validator that has left the active set is a refill candidate,
    and returns marked as the fork marks the registered reserve.
    """
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    current_epoch = spec.get_current_epoch(state)
    # 20 was replaced and left the active set last epoch, and is the largest
    state.validators[20].activation_eligibility_epoch = current_epoch - 1
    set_balance(spec, state, 20, 64)
    assert spec.is_replaced_validator(state.validators[20])
    assert spec.is_reserve_validator(state.validators[20], current_epoch)
    assert spec.is_refill_candidate(state, state.validators[20])
    # Its place is held by the validator that replaced it
    free_places(spec, state, [10])
    state.validators[1].activation_epoch = current_epoch - 1

    yield from run_process_registry_updates(spec, state)

    validator = state.validators[20]
    assert current_epoch < validator.activation_epoch < spec.FAR_FUTURE_EPOCH
    assert validator.activation_eligibility_epoch == spec.config.PQ_FORK_EPOCH
    assert not spec.is_replaced_validator(validator)
    assert promoted(spec, state, [2, 3, 4]) == []
