from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.izar.attesting_set import move_outside_attesting_set
from eth_consensus_specs.test.helpers.state import next_epoch


@with_izar_and_later
@spec_state_test
def test_penalty_weighs_attesting_set_stake(spec, state):
    """
    Half of the validators are outside the attesting set, and one of them is
    slashed. Its correlation penalty is the slashed share of the stake of the
    attesting set. Weighed against all active stake, which is twice as much, the
    penalty would be half.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    count = len(state.validators)
    for index in range(count // 2, count):
        move_outside_attesting_set(spec, state, index)

    slashed = count - 1
    epoch = spec.get_current_epoch(state)
    validator = state.validators[slashed]
    validator.slashed = True
    spec.initiate_validator_exit(state, slashed)
    validator.withdrawable_epoch = epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR // 2
    state.slashings[epoch % spec.EPOCHS_PER_SLASHINGS_VECTOR] = validator.effective_balance

    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    increments = int(validator.effective_balance) // increment
    slashing_balance = int(validator.effective_balance) * int(
        spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX
    )
    active_stake = int(spec.get_total_active_stake(state))
    attesting_stake = int(spec.get_total_active_balance(state))
    assert 2 * attesting_stake == active_stake
    expected = slashing_balance // (attesting_stake // increment) * increments
    assert 2 * (slashing_balance // (active_stake // increment) * increments) == expected

    pre_balance = None
    for name, value in run_epoch_processing_with(spec, state, "process_slashings"):
        if name == "pre":
            pre_balance = int(value.balances[slashed])
        yield name, value

    assert pre_balance - int(state.balances[slashed]) == expected
