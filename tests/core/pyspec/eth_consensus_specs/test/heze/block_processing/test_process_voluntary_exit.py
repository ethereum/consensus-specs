from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.bls_to_execution_changes import get_signed_address_change
from eth_consensus_specs.test.helpers.deposits import (
    make_withdrawal_credentials,
    mock_never_activated_validator,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.voluntary_exits import (
    run_voluntary_exit_processing,
    sign_voluntary_exit,
)


def prepare_signed_exit(spec, state, index):
    voluntary_exit = spec.VoluntaryExit(epoch=spec.get_current_epoch(state), validator_index=index)
    return sign_voluntary_exit(spec, state, voluntary_exit, privkeys[index])


def assert_gated_exit(spec, state, pre_state, index):
    current_epoch = spec.get_current_epoch(state)
    assert state.validators[index].exit_epoch == current_epoch
    assert state.validators[index].withdrawable_epoch == current_epoch
    assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH
    assert state.balances[index] == pre_state.balances[index]
    assert state.earliest_exit_epoch == pre_state.earliest_exit_epoch
    assert state.exit_balance_to_consume == pre_state.exit_balance_to_consume


@with_heze_and_later
@spec_state_test
def test_never_activated_eth1_withdrawal_credentials(spec, state):
    index = 0
    mock_never_activated_validator(
        spec,
        state,
        index,
        make_withdrawal_credentials(spec, spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX, b"\x22"),
    )
    signed_voluntary_exit = prepare_signed_exit(spec, state, index)
    pre_state = state.copy()

    yield from run_voluntary_exit_processing(spec, state, signed_voluntary_exit)

    assert_gated_exit(spec, state, pre_state, index)
    assert spec.is_fully_withdrawable_validator(
        state.validators[index], state.balances[index], spec.get_current_epoch(state)
    )


@with_heze_and_later
@spec_state_test
def test_never_activated_bls_withdrawal_credentials(spec, state):
    index = 0
    mock_never_activated_validator(spec, state, index)
    assert state.validators[index].withdrawal_credentials[:1] == spec.BLS_WITHDRAWAL_PREFIX
    signed_voluntary_exit = prepare_signed_exit(spec, state, index)
    pre_state = state.copy()

    yield from run_voluntary_exit_processing(spec, state, signed_voluntary_exit)

    assert_gated_exit(spec, state, pre_state, index)
    current_epoch = spec.get_current_epoch(state)
    assert not spec.is_fully_withdrawable_validator(
        state.validators[index], state.balances[index], current_epoch
    )
    spec.process_bls_to_execution_change(
        state, get_signed_address_change(spec, state, validator_index=index)
    )
    assert spec.is_fully_withdrawable_validator(
        state.validators[index], state.balances[index], current_epoch
    )


@with_heze_and_later
@spec_state_test
def test_invalid_never_activated_compounding_withdrawal_credentials(spec, state):
    index = 0
    mock_never_activated_validator(
        spec,
        state,
        index,
        make_withdrawal_credentials(spec, spec.COMPOUNDING_WITHDRAWAL_PREFIX, b"\x22"),
    )
    signed_voluntary_exit = prepare_signed_exit(spec, state, index)

    yield from run_voluntary_exit_processing(spec, state, signed_voluntary_exit, valid=False)


@with_heze_and_later
@spec_state_test
def test_invalid_never_activated_already_exited(spec, state):
    index = 0
    mock_never_activated_validator(
        spec,
        state,
        index,
        make_withdrawal_credentials(spec, spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX, b"\x22"),
    )
    spec.exit_gated_validator(state, index)
    signed_voluntary_exit = prepare_signed_exit(spec, state, index)

    yield from run_voluntary_exit_processing(spec, state, signed_voluntary_exit, valid=False)
