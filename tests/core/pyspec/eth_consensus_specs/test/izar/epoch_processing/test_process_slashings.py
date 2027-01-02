from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    get_core,
    move_core_to_orbit,
    move_half_of_core_to_orbit,
    move_outside_attesting_set,
)
from eth_consensus_specs.test.helpers.state import next_epoch


def _slash_for_correlation(spec, state, indices):
    epoch = spec.get_current_epoch(state)
    slashed_balance = 0
    for index in indices:
        validator = state.validators[index]
        validator.slashed = True
        spec.initiate_validator_exit(state, index)
        validator.withdrawable_epoch = epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR // 2
        slashed_balance += int(validator.effective_balance)
    state.slashings[epoch % spec.EPOCHS_PER_SLASHINGS_VECTOR] = spec.Gwei(slashed_balance)
    return slashed_balance


@with_izar_and_later
@spec_state_test
def test_penalty_weighs_core_not_orbit(spec, state):
    """
    Half of the attesting set is in the orbit. A slashed validator's correlation
    penalty is weighed against the stake of the core, not the whole attesting
    set (core + orbit).
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    core_stake = move_half_of_core_to_orbit(spec, state)

    core = get_core(spec, state, spec.get_current_epoch(state))
    slashed = core[0]
    slashed_balance = _slash_for_correlation(spec, state, [slashed])

    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    increments = int(state.validators[slashed].effective_balance) // increment
    scaled_slashing = slashed_balance * int(spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX)
    attesting_stake = int(spec.get_total_active_balance(state))
    assert 2 * core_stake == attesting_stake
    assert int(spec.get_total_core_balance(state)) == core_stake

    expected = scaled_slashing // (core_stake // increment) * increments
    orbit_diluted = scaled_slashing // (attesting_stake // increment) * increments
    assert expected == 2 * orbit_diluted

    pre_balance = None
    for name, value in run_epoch_processing_with(spec, state, "process_slashings"):
        if name == "pre":
            pre_balance = int(value.balances[slashed])
        yield name, value

    assert pre_balance - int(state.balances[slashed]) == expected


@with_izar_and_later
@spec_state_test
def test_one_third_core_slashed_reaches_full_penalty_with_orbit(spec, state):
    """
    Half of the attesting set is in the orbit and just over a third of the core
    is slashed (about a sixth of core + orbit). The slashed validators still
    incur the full 100% correlation penalty.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    core_stake = move_half_of_core_to_orbit(spec, state)

    core = get_core(spec, state, spec.get_current_epoch(state))
    multiplier = int(spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX)
    slashed_indices = core[: len(core) // multiplier + 1]
    slashed_balance = _slash_for_correlation(spec, state, slashed_indices)

    attesting_stake = int(spec.get_total_active_balance(state))
    assert slashed_balance * multiplier >= core_stake
    assert slashed_balance * multiplier < attesting_stake

    pre_balances = {}
    for name, value in run_epoch_processing_with(spec, state, "process_slashings"):
        if name == "pre":
            pre_balances = {index: int(value.balances[index]) for index in slashed_indices}
        yield name, value

    for index in slashed_indices:
        assert pre_balances[index] > 0
        assert state.balances[index] == 0


@with_izar_and_later
@spec_state_test
def test_penalty_weighs_core_for_slashed_outside_attesting_set(spec, state):
    """
    Half of active validators are outside the attesting set and half of the
    attesting set is in the orbit. A slashed validator outside the attesting set
    still has its correlation penalty weighed against the stake of the core.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    count = len(state.validators)
    for index in range(count // 2, count):
        move_outside_attesting_set(spec, state, index)

    core_before = get_core(spec, state, spec.get_current_epoch(state))
    move_core_to_orbit(spec, state, core_before[1::2])

    slashed = count - 1
    slashed_balance = _slash_for_correlation(spec, state, [slashed])

    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    increments = int(state.validators[slashed].effective_balance) // increment
    scaled_slashing = slashed_balance * int(spec.PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX)
    core_stake = int(spec.get_total_core_balance(state))
    attesting_stake = int(spec.get_total_active_balance(state))
    active_stake = int(spec.get_total_active_stake(state))
    assert 2 * core_stake == attesting_stake
    assert 2 * attesting_stake == active_stake

    expected = scaled_slashing // (core_stake // increment) * increments

    pre_balance = None
    for name, value in run_epoch_processing_with(spec, state, "process_slashings"):
        if name == "pre":
            pre_balance = int(value.balances[slashed])
        yield name, value

    assert pre_balance - int(state.balances[slashed]) == expected
