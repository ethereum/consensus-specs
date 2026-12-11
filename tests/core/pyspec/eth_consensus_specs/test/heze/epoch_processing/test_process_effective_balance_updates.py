from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential_with_balance,
)


def _eth(spec, amount):
    return spec.Gwei(amount * spec.EFFECTIVE_BALANCE_INCREMENT)


def _prepare_sweep_threshold(spec, state, threshold, effective_balance, balance, index=0):
    set_compounding_withdrawal_credential_with_balance(
        spec, state, index, effective_balance=effective_balance, balance=balance
    )
    spec.set_sweep_threshold(state.validators[index], threshold)


@with_heze_and_later
@spec_state_test
def test_effective_balance_capped_at_custom_sweep_threshold(spec, state):
    _prepare_sweep_threshold(spec, state, _eth(spec, 64), _eth(spec, 32), _eth(spec, 100))

    yield from run_epoch_processing_with(spec, state, "process_effective_balance_updates")

    assert state.validators[0].effective_balance == _eth(spec, 64)


@with_heze_and_later
@spec_state_test
def test_effective_balance_below_custom_sweep_threshold(spec, state):
    _prepare_sweep_threshold(spec, state, _eth(spec, 100), _eth(spec, 32), _eth(spec, 64))

    yield from run_epoch_processing_with(spec, state, "process_effective_balance_updates")

    assert state.validators[0].effective_balance == _eth(spec, 64)


@with_heze_and_later
@spec_state_test
def test_effective_balance_upward_hysteresis_lowers_to_custom_sweep_threshold(spec, state):
    _prepare_sweep_threshold(spec, state, _eth(spec, 40), _eth(spec, 100), _eth(spec, 140))

    yield from run_epoch_processing_with(spec, state, "process_effective_balance_updates")

    assert state.validators[0].effective_balance == _eth(spec, 40)


@with_heze_and_later
@spec_state_test
def test_effective_balance_above_custom_sweep_threshold_within_hysteresis(spec, state):
    _prepare_sweep_threshold(spec, state, _eth(spec, 64), _eth(spec, 100), _eth(spec, 100))

    yield from run_epoch_processing_with(spec, state, "process_effective_balance_updates")

    assert state.validators[0].effective_balance == _eth(spec, 100)
