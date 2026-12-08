from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import (
    get_process_calls,
    run_epoch_processing_with,
)
from eth_consensus_specs.test.helpers.pq.reserve import (
    get_attester_activation_epoch,
    get_attester_exit_epoch,
    move_to_reserve,
    set_previous_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch


def run_process_reserve_rewards(spec, state):
    # Otherwise the pre state would be the state after the whole epoch processing
    assert "process_reserve_rewards" in get_process_calls(spec)
    yield from run_epoch_processing_with(spec, state, "process_reserve_rewards")


def expected_reward(spec, state, index):
    """
    The 9/10 share of the attestation reward of an active validator of
    ``index``'s effective balance, from the previous epoch's participation and
    a base reward over active and inactive stake.
    """
    previous_epoch = spec.get_previous_epoch(state)
    current_epoch = spec.get_current_epoch(state)
    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)

    def is_active(validator, epoch):
        return validator.activation_epoch <= epoch < validator.exit_epoch

    def attests(i, epoch):
        return is_active(state.validators[i], epoch) and get_attester_activation_epoch(
            spec, state, i
        ) <= epoch < get_attester_exit_epoch(spec, state, i)

    total_active = sum(
        int(validator.effective_balance)
        for i, validator in enumerate(state.validators)
        if attests(i, current_epoch)
    )
    total_inactive = sum(
        int(validator.effective_balance)
        for i, validator in enumerate(state.validators)
        if is_active(validator, current_epoch) and not attests(i, current_epoch)
    )
    per_increment = (
        increment
        * int(spec.BASE_REWARD_FACTOR)
        // spec.integer_squareroot(total_active + total_inactive)
    )
    base_reward = int(state.validators[index].effective_balance) // increment * per_increment
    reward = 0
    for flag_index, weight in enumerate(spec.PARTICIPATION_FLAG_WEIGHTS):
        # At least one increment, as `get_total_balance` returns
        participating = max(
            increment,
            sum(
                int(validator.effective_balance)
                for i, validator in enumerate(state.validators)
                if attests(i, previous_epoch)
                and not validator.slashed
                and spec.has_flag(state.previous_epoch_participation[i], flag_index)
            ),
        )
        reward += (
            base_reward
            * int(weight)
            * (participating // increment)
            // (total_active // increment * int(spec.WEIGHT_DENOMINATOR))
        )
    return reward - reward // int(spec.config.RESERVE_REWARD_QUOTIENT)


def setup_reserve(spec, state, inactive, participation_share):
    for index in inactive:
        move_to_reserve(spec, state, index, registered=False)
    next_epoch(spec, state)
    active = spec.get_active_validator_indices(state, spec.get_previous_epoch(state))
    participants = set(active[: len(active) * participation_share[0] // participation_share[1]])
    set_previous_participation(spec, state, participants)


@with_phases([PQ])
@spec_state_test
def test_reserve_paid_nine_tenths(spec, state):
    inactive = [1, 2, 5]
    setup_reserve(spec, state, inactive, (3, 4))
    # Different balances are paid in proportion
    state.validators[5].effective_balance = 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    state.validators[5].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + state.validators[5].withdrawal_credentials[1:]
    )
    pre_balances = [int(balance) for balance in state.balances]

    yield from run_process_reserve_rewards(spec, state)

    for index in inactive:
        assert int(state.balances[index]) - pre_balances[index] == expected_reward(
            spec, state, index
        )
        assert int(state.balances[index]) > pre_balances[index]


@with_phases([PQ])
@spec_state_test
def test_reserve_paid_with_full_participation(spec, state):
    inactive = [1, 2]
    setup_reserve(spec, state, inactive, (1, 1))
    pre_balances = [int(balance) for balance in state.balances]

    yield from run_process_reserve_rewards(spec, state)

    for index in inactive:
        assert int(state.balances[index]) - pre_balances[index] == expected_reward(
            spec, state, index
        )


@with_phases([PQ])
@spec_state_test
def test_reserve_without_participation(spec, state):
    # Nobody attested: the participating balance counts as one increment, as
    # in the reward of an active validator that attested
    inactive = [1, 2]
    setup_reserve(spec, state, inactive, (0, 1))
    pre_balances = [int(balance) for balance in state.balances]

    yield from run_process_reserve_rewards(spec, state)

    for index in inactive:
        assert int(state.balances[index]) - pre_balances[index] == expected_reward(
            spec, state, index
        )


@with_phases([PQ])
@spec_state_test
def test_reserve_unpaid_in_leak(spec, state):
    inactive = [1, 2]
    for index in inactive:
        move_to_reserve(spec, state, index, registered=False)
    for _ in range(int(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY) + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    set_previous_participation(
        spec, state, set(spec.get_active_validator_indices(state, spec.get_previous_epoch(state)))
    )
    pre_balances = [int(balance) for balance in state.balances]

    yield from run_process_reserve_rewards(spec, state)

    for index in inactive:
        assert int(state.balances[index]) == pre_balances[index]


@with_phases([PQ])
@spec_state_test
def test_full_exit_paid_for_epoch_before_exit(spec, state):
    """
    A validator that exited from the reserve is in it until its exit epoch, so
    it is paid for the epoch before.
    """
    move_to_reserve(spec, state, 1, registered=False)
    next_epoch(spec, state)
    # Its exit epoch is now
    state.validators[1].exit_epoch = spec.get_current_epoch(state)
    state.validators[1].withdrawable_epoch = (
        spec.get_current_epoch(state) + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    set_previous_participation(
        spec, state, set(spec.get_active_validator_indices(state, spec.get_previous_epoch(state)))
    )
    pre_balances = [int(balance) for balance in state.balances]

    yield from run_process_reserve_rewards(spec, state)

    assert int(state.balances[1]) - pre_balances[1] == expected_reward(spec, state, 1) > 0


@with_phases([PQ])
@spec_state_test
def test_validators_exited_without_being_active_unpaid(spec, state):
    """
    A validator that exited without ever being active is not in the reserve
    even for the epoch before its exit, so it is not paid for it.
    """
    move_to_reserve(spec, state, 1, registered=False)
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    # 2: did not register and was pending at the fork; 3: created by a deposit
    # after the fork. Both exit now, with their withdrawability delays
    for index, delay in (
        (2, spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY),
        (3, spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY),
    ):
        move_to_reserve(spec, state, index, registered=False)
        state.validators[index].activation_epoch = spec.FAR_FUTURE_EPOCH
        state.validators[index].exit_epoch = current_epoch
        state.validators[index].withdrawable_epoch = current_epoch + delay
    set_previous_participation(
        spec, state, set(spec.get_active_validator_indices(state, spec.get_previous_epoch(state)))
    )
    pre_balances = [int(balance) for balance in state.balances]

    yield from run_process_reserve_rewards(spec, state)

    assert int(state.balances[1]) > pre_balances[1]
    for index in (2, 3):
        assert int(state.balances[index]) == pre_balances[index]
