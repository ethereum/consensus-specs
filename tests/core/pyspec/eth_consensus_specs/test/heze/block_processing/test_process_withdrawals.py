from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.gloas.block_processing.test_process_withdrawals import (
    run_gloas_withdrawals_processing,
)
from eth_consensus_specs.test.helpers.withdrawals import (
    assert_process_withdrawals,
    prepare_process_withdrawals,
)


def _eth(spec, amount):
    return spec.Gwei(amount * spec.EFFECTIVE_BALANCE_INCREMENT)


def _prepare_sweep_threshold(spec, state, threshold, effective_balance, balance, index=0):
    prepare_process_withdrawals(
        spec,
        state,
        compounding_indices=[index],
        validator_balances={index: balance},
        validator_effective_balances={index: effective_balance},
        next_withdrawal_validator_index=index,
    )
    spec.set_sweep_threshold(state.validators[index], threshold)


@with_heze_and_later
@spec_state_test
def test_partial_withdrawal_above_custom_sweep_threshold(spec, state):
    _prepare_sweep_threshold(spec, state, _eth(spec, 64), _eth(spec, 64), _eth(spec, 70))

    pre_state = state.copy()
    yield from run_gloas_withdrawals_processing(spec, state)
    assert_process_withdrawals(
        spec,
        state,
        pre_state,
        withdrawal_count=1,
        balances={0: _eth(spec, 64)},
        withdrawal_index_delta=1,
    )
    assert state.payload_expected_withdrawals[0].amount == _eth(spec, 6)


@with_heze_and_later
@spec_state_test
def test_partial_withdrawal_at_min_activation_balance_sweep_threshold(spec, state):
    _prepare_sweep_threshold(
        spec,
        state,
        spec.MIN_ACTIVATION_BALANCE,
        spec.MIN_ACTIVATION_BALANCE,
        spec.MIN_ACTIVATION_BALANCE + _eth(spec, 1),
    )

    pre_state = state.copy()
    yield from run_gloas_withdrawals_processing(spec, state)
    assert_process_withdrawals(
        spec,
        state,
        pre_state,
        withdrawal_count=1,
        balances={0: spec.MIN_ACTIVATION_BALANCE},
        withdrawal_index_delta=1,
    )


@with_heze_and_later
@spec_state_test
def test_partial_withdrawal_effective_balance_above_custom_sweep_threshold(spec, state):
    _prepare_sweep_threshold(spec, state, _eth(spec, 64), _eth(spec, 100), _eth(spec, 100))

    pre_state = state.copy()
    yield from run_gloas_withdrawals_processing(spec, state)
    assert_process_withdrawals(
        spec,
        state,
        pre_state,
        withdrawal_count=1,
        balances={0: _eth(spec, 64)},
        withdrawal_index_delta=1,
    )


@with_heze_and_later
@spec_state_test
def test_no_partial_withdrawal_effective_balance_below_custom_sweep_threshold(spec, state):
    _prepare_sweep_threshold(spec, state, _eth(spec, 64), _eth(spec, 63), _eth(spec, 70))
    assert not spec.is_partially_withdrawable_validator(state.validators[0], state.balances[0])

    pre_state = state.copy()
    yield from run_gloas_withdrawals_processing(spec, state)
    assert_process_withdrawals(spec, state, pre_state, withdrawal_count=0)
    assert state.balances[0] == _eth(spec, 70)


@with_heze_and_later
@spec_state_test
def test_no_partial_withdrawal_balance_equal_to_custom_sweep_threshold(spec, state):
    _prepare_sweep_threshold(spec, state, _eth(spec, 64), _eth(spec, 64), _eth(spec, 64))
    assert not spec.is_partially_withdrawable_validator(state.validators[0], state.balances[0])

    pre_state = state.copy()
    yield from run_gloas_withdrawals_processing(spec, state)
    assert_process_withdrawals(spec, state, pre_state, withdrawal_count=0)
    assert state.balances[0] == _eth(spec, 64)
