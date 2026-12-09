from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.pq.reserve import (
    get_attester_activation_epoch,
    get_attester_exit_epoch,
    move_to_reserve,
    prepare_xmss_deposit,
    set_previous_participation,
)
from eth_consensus_specs.test.helpers.state import transition_to
from eth_consensus_specs.test.pq.epoch_processing.test_process_pending_deposits import (
    CAP,
    setup_replacement,
)


def run_epoch_transition(spec, state):
    """
    Process from the last slot of the current epoch across the epoch boundary.
    """
    slot = state.slot + spec.SLOTS_PER_EPOCH - (state.slot % spec.SLOTS_PER_EPOCH) - 1
    transition_to(spec, state, slot)
    yield "pre", state
    yield "slots", 1
    spec.process_slots(state, state.slot + 1)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_consolidation_into_reserve_target_below_effective_balance(spec, state):
    """
    A target in the reserve whose balance is below its effective balance, within
    the hysteresis band, receives a consolidation. Its effective balance is
    raised by the stake it receives before the effective balance updates, which
    then compare the balance with the raised effective balance, not with the one
    the epoch started with, and keep it. The validators did not register, so
    neither takes a seat in the epoch's seat update.
    """
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    source, target = 1, 2
    for index in (source, target):
        move_to_reserve(spec, state, index, registered=False)
    # Transition to the last slot of the epoch
    slot = state.slot + spec.SLOTS_PER_EPOCH - (state.slot % spec.SLOTS_PER_EPOCH) - 1
    transition_to(spec, state, slot)
    current_epoch = spec.get_current_epoch(state)
    state.validators[source].exit_epoch = current_epoch
    state.validators[source].withdrawable_epoch = current_epoch
    state.balances[target] = 32 * increment - increment // 5
    state.pending_consolidations = spec.PendingConsolidations(
        data=[spec.PendingConsolidation(source_index=source, target_index=target)]
    )

    yield "pre", state
    yield "slots", 1
    spec.process_slots(state, state.slot + 1)
    yield "post", state

    assert len(state.pending_consolidations) == 0
    # The balance stays below 64 ETH, within the hysteresis band of 64 ETH
    assert 63 * increment < state.balances[target] < 64 * increment
    assert state.validators[target].effective_balance == 64 * increment


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_unregistered_new_validators_exited_in_epoch_of_deposit(spec, state):
    """
    New validators that do not register, named by a BLS public key, by an XMSS
    public key that is already registered, or by an XMSS public key with less
    than `MIN_ACTIVATION_BALANCE`, are exited in the epoch processing that
    applies their deposits, without consuming exit churn.
    """
    setup_replacement(spec, state)
    first = len(state.validators)
    state.pending_deposits.append(prepare_pending_deposit(spec, first, 32 * 10**9, signed=True))
    state.pending_deposits.append(prepare_xmss_deposit(spec, 0, 64))
    state.pending_deposits.append(prepare_xmss_deposit(spec, first + 2, 31))
    pre_earliest_exit = state.earliest_exit_epoch
    epoch = spec.get_current_epoch(state) + 1
    epoch_processed = epoch - 1

    yield from run_epoch_transition(spec, state)

    assert spec.get_current_epoch(state) == epoch
    assert len(state.validators) == first + 3
    for index in range(first, first + 3):
        validator = state.validators[index]
        assert not spec.is_registered_validator(state, index)
        assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
        assert validator.exit_epoch == epoch_processed
        assert validator.withdrawable_epoch == (
            epoch_processed + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
        )
    assert state.earliest_exit_epoch == pre_earliest_exit


@with_phases([PQ])
@with_presets([MINIMAL], reason="a seat entry needs consolidation churn above 32 ETH")
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_top_up_wins_seat_in_epoch_of_deposit(spec, state):
    """
    A top-up to a registered validator of the reserve does not raise its
    effective balance, but the seat update of the same epoch processing ranks
    it by the effective balance its balance gives, so it replaces the smallest
    attesting validator, and the effective balance update that follows raises
    its effective balance, before the sweep can withdraw the top-up.
    """
    setup_replacement(spec, state)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    assert spec.is_refill_candidate(state, 1)
    state.pending_deposits.append(prepare_pending_deposit(spec, 1, 32 * increment))

    yield from run_epoch_transition(spec, state)

    activation_epoch = get_attester_activation_epoch(spec, state, 1)
    assert spec.get_current_epoch(state) <= activation_epoch < spec.FAR_FUTURE_EPOCH
    assert get_attester_exit_epoch(spec, state, 5) == activation_epoch
    assert state.validators[1].effective_balance == 56 * increment


@with_phases([PQ])
@with_presets([MINIMAL], reason="a seat entry needs consolidation churn above 32 ETH")
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_split_top_ups_book_final_balance(spec, state):
    """
    Two top-ups to one refill candidate, the first already enough to replace the
    smallest attesting validator. The seat update runs once, after the
    deposits, on the final balance, so the churn booked is the same as for one
    top-up of the sum.
    """
    setup_replacement(spec, state)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    for _ in range(2):
        state.pending_deposits.append(prepare_pending_deposit(spec, 1, 8 * increment))
    processed = state.copy()
    slot = processed.slot + spec.SLOTS_PER_EPOCH - (processed.slot % spec.SLOTS_PER_EPOCH) - 1
    transition_to(spec, processed, slot)
    expected_epoch = spec.compute_consolidation_epoch_and_update_churn(processed, 40 * increment)

    yield from run_epoch_transition(spec, state)

    assert get_attester_activation_epoch(spec, state, 1) == expected_epoch
    assert get_attester_exit_epoch(spec, state, 5) == expected_epoch


@with_phases([PQ])
@with_presets([MINIMAL], reason="a seat entry needs consolidation churn above 32 ETH")
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_reward_crossing_increment_wins_seat(spec, state):
    """
    A registered validator of the reserve one Gwei short of 33 ETH ties with
    the 32 ETH attesting validators, and a tie keeps the holder. Its reserve
    reward of the epoch processing takes its balance to 33 ETH, which the seat
    update that follows ranks by, so it takes a seat. A client that ranks by
    the balances at the start of the epoch processing does not.
    """
    setup_replacement(spec, state, smallest_eth=32)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    state.validators[1].effective_balance = 32 * increment
    state.balances[1] = 33 * increment - 1
    current_epoch = spec.get_current_epoch(state)
    attesting = spec.get_active_validator_indices(state, current_epoch)
    set_previous_participation(spec, state, set(attesting))
    assert spec.get_seat_effective_balance(state, 1) == 32 * increment

    yield from run_epoch_transition(spec, state)

    assert state.balances[1] >= 33 * increment
    activation_epoch = get_attester_activation_epoch(spec, state, 1)
    assert spec.get_current_epoch(state) <= activation_epoch < spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_state_test
def test_same_epoch_top_up_to_unregistered_new_validator(spec, state):
    """
    Deposits for a new validator named by a BLS public key, which does not
    register: the second is a top-up, credited and charged to the deposit
    churn like any top-up, a third that does not fit in the churn waits, and
    the seat pass of the same epoch processing exits the validator.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    index = len(state.validators)
    state.deposit_balance_to_consume = 0
    churn = spec.get_activation_churn_limit(state)
    first = prepare_pending_deposit(spec, index, churn // 2, signed=True)
    second = prepare_pending_deposit(spec, index, churn // 2, signed=True)
    third = prepare_pending_deposit(spec, index, eth, signed=True)
    for deposit in (first, second, third):
        state.pending_deposits.append(deposit)
    epoch_processed = spec.get_current_epoch(state)

    yield from run_epoch_transition(spec, state)

    assert len(state.validators) == index + 1
    assert state.balances[index] == churn
    assert list(state.pending_deposits) == [third]
    validator = state.validators[index]
    assert not spec.is_registered_validator(state, index)
    assert validator.exit_epoch == epoch_processed
