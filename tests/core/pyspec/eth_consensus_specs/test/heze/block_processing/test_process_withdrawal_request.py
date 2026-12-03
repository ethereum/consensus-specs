from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.deposits import (
    make_withdrawal_credentials,
    mock_never_activated_validator,
)


def run_withdrawal_request_processing(spec, state, withdrawal_request):
    yield "pre", state
    yield "withdrawal_request", withdrawal_request
    spec.process_withdrawal_request(state, withdrawal_request)
    yield "post", state


def prepare_withdrawal_request(spec, state, index, prefix, amount, source_address=b"\x22" * 20):
    mock_never_activated_validator(
        spec, state, index, make_withdrawal_credentials(spec, prefix, b"\x22")
    )
    return spec.WithdrawalRequest(
        source_address=source_address,
        validator_pubkey=state.validators[index].pubkey,
        amount=amount,
    )


@with_heze_and_later
@spec_state_test
def test_full_exit_never_activated_eth1_withdrawal_credentials(spec, state):
    index = 0
    withdrawal_request = prepare_withdrawal_request(
        spec, state, index, spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX, spec.FULL_EXIT_REQUEST_AMOUNT
    )
    pre_state = state.copy()

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    current_epoch = spec.get_current_epoch(state)
    assert state.validators[index].exit_epoch == current_epoch
    assert state.validators[index].withdrawable_epoch == current_epoch
    assert state.balances[index] == pre_state.balances[index]
    assert state.earliest_exit_epoch == pre_state.earliest_exit_epoch
    assert state.exit_balance_to_consume == pre_state.exit_balance_to_consume
    assert spec.is_fully_withdrawable_validator(
        state.validators[index], state.balances[index], current_epoch
    )


@with_heze_and_later
@spec_state_test
def test_partial_withdrawal_never_activated_eth1_withdrawal_credentials(spec, state):
    index = 0
    withdrawal_request = prepare_withdrawal_request(
        spec, state, index, spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX, spec.EFFECTIVE_BALANCE_INCREMENT
    )
    pre_state = state.copy()

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state == pre_state


@with_heze_and_later
@spec_state_test
def test_full_exit_never_activated_incorrect_source_address(spec, state):
    index = 0
    withdrawal_request = prepare_withdrawal_request(
        spec,
        state,
        index,
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX,
        spec.FULL_EXIT_REQUEST_AMOUNT,
        source_address=b"\x33" * 20,
    )
    pre_state = state.copy()

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state == pre_state


@with_heze_and_later
@spec_state_test
def test_full_exit_never_activated_already_exited(spec, state):
    index = 0
    withdrawal_request = prepare_withdrawal_request(
        spec, state, index, spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX, spec.FULL_EXIT_REQUEST_AMOUNT
    )
    state.validators[index].exit_epoch = spec.get_current_epoch(state)
    state.validators[index].withdrawable_epoch = spec.get_current_epoch(state) + 1
    pre_state = state.copy()

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state == pre_state


@with_heze_and_later
@spec_state_test
def test_full_exit_never_activated_compounding_withdrawal_credentials(spec, state):
    index = 0
    withdrawal_request = prepare_withdrawal_request(
        spec, state, index, spec.COMPOUNDING_WITHDRAWAL_PREFIX, spec.FULL_EXIT_REQUEST_AMOUNT
    )
    pre_state = state.copy()

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state == pre_state
