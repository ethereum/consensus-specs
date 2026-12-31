from eth_consensus_specs.test.context import (
    fork_epochs_at_genesis,
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.constants import IZAR
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    ADDRESS,
    advance_past_shard_committee_period,
    move_half_of_core_to_orbit,
    move_outside_attesting_set,
)
from eth_consensus_specs.test.helpers.keys import pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential_with_balance,
    set_eth1_withdrawal_credential_with_balance,
)


def prepare_withdrawal_request(spec, state, validator_index, address, amount):
    """
    A withdrawal request naming the XMSS public key of the validator at
    ``validator_index``.
    """
    return spec.WithdrawalRequest(
        source_address=address,
        validator_pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[validator_index].pubkey,
        amount=amount,
    )


def run_withdrawal_request_processing(spec, state, withdrawal_request):
    yield "pre", state
    yield "withdrawal_request", withdrawal_request

    spec.process_withdrawal_request(state, withdrawal_request)

    yield "post", state


@with_izar_and_later
@spec_state_test
def test_full_exit_request(spec, state):
    advance_past_shard_committee_period(spec, state)
    validator_index = 0
    set_eth1_withdrawal_credential_with_balance(spec, state, validator_index, address=ADDRESS)
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, ADDRESS, spec.FULL_EXIT_REQUEST_AMOUNT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    validator = state.validators[validator_index]
    assert validator.exit_epoch < spec.FAR_FUTURE_EPOCH
    # The exit keeps the key
    assert state.validators[validator_index].pubkey == xmss_pubkeys[validator_index]


@with_izar_and_later
@spec_state_test
def test_full_exit_request_bls_pubkey_ignored(spec, state):
    """
    A request that names the validator's BLS public key names no validator:
    requests name validators by XMSS public key.
    """
    advance_past_shard_committee_period(spec, state)
    validator_index = 0
    set_eth1_withdrawal_credential_with_balance(spec, state, validator_index, address=ADDRESS)
    withdrawal_request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[validator_index],
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )
    pre_state = state.copy()

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state == pre_state


@with_izar_and_later
@spec_state_test
def test_full_exit_request_unknown_pubkey(spec, state):
    advance_past_shard_committee_period(spec, state)
    set_eth1_withdrawal_credential_with_balance(spec, state, 0, address=ADDRESS)
    withdrawal_request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[len(state.validators)],
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )
    pre_state = state.copy()

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state == pre_state


@with_izar_and_later
@spec_state_test
def test_partial_withdrawal_request(spec, state):
    advance_past_shard_committee_period(spec, state)
    validator_index = 0
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    set_compounding_withdrawal_credential_with_balance(
        spec,
        state,
        validator_index,
        balance=spec.MIN_ACTIVATION_BALANCE + amount,
        address=ADDRESS,
    )
    withdrawal_request = prepare_withdrawal_request(spec, state, validator_index, ADDRESS, amount)

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert len(state.pending_partial_withdrawals) == 1
    assert state.pending_partial_withdrawals[0].validator_index == validator_index
    assert state.pending_partial_withdrawals[0].amount == amount


def assert_exit_with_churn(spec, pre_state, state, validator_index):
    """
    The validator exits through exit churn, as an attesting validator does,
    and stays slashable for the usual delay.
    """
    expected_state = pre_state.copy()
    expected_exit_epoch = spec.compute_exit_epoch_and_update_churn(
        expected_state, pre_state.validators[validator_index].effective_balance
    )
    validator = state.validators[validator_index]
    assert validator.exit_epoch == expected_exit_epoch
    assert validator.withdrawable_epoch == (
        validator.exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert state.earliest_exit_epoch == expected_state.earliest_exit_epoch
    assert state.exit_balance_to_consume == expected_state.exit_balance_to_consume


@with_izar_and_later
@spec_state_test
def test_outside_attesting_set_full_exit_with_churn(spec, state):
    advance_past_shard_committee_period(spec, state)
    validator_index = 1
    move_outside_attesting_set(spec, state, validator_index)
    pre_state = state.copy()
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, ADDRESS, spec.FULL_EXIT_REQUEST_AMOUNT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert_exit_with_churn(spec, pre_state, state, validator_index)


@with_izar_and_later
@spec_state_test
def test_outside_attesting_set_partial_withdrawal(spec, state):
    """
    A validator outside the attesting set is active, so its partial
    withdrawal is queued as an attesting validator's is, behind the exit
    queue.
    """
    advance_past_shard_committee_period(spec, state)
    validator_index = 1
    move_outside_attesting_set(spec, state, validator_index)
    state.balances[validator_index] += spec.EFFECTIVE_BALANCE_INCREMENT
    current_epoch = spec.get_current_epoch(state)
    state.earliest_exit_epoch = current_epoch + 100
    state.exit_balance_to_consume = 0
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, ADDRESS, spec.EFFECTIVE_BALANCE_INCREMENT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert len(state.pending_partial_withdrawals) == 1
    assert state.pending_partial_withdrawals[0].validator_index == validator_index
    assert state.pending_partial_withdrawals[0].withdrawable_epoch >= (
        current_epoch + 100 + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )


@with_izar_and_later
@spec_state_test
def test_outside_attesting_set_full_exit_from_other_address_ignored(spec, state):
    validator_index = 1
    move_outside_attesting_set(spec, state, validator_index)
    pre_validator = state.validators[validator_index].copy()
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, b"\x33" * 20, spec.FULL_EXIT_REQUEST_AMOUNT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state.validators[validator_index] == pre_validator


@with_izar_and_later
@spec_configured_state_test(
    {
        **fork_epochs_at_genesis(IZAR),
        "CHURN_LIMIT_QUOTIENT_GLOAS": 16,
        "MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA": 10**9,
    }
)
def test_exit_churn_is_share_of_core_stake(spec, state):
    """
    An exit uses churn that is a share of the stake of the core alone.
    """
    advance_past_shard_committee_period(spec, state)
    churn = move_half_of_core_to_orbit(spec, state) // 16
    set_eth1_withdrawal_credential_with_balance(spec, state, 0, address=ADDRESS)
    exit_balance = state.validators[0].effective_balance
    assert churn > exit_balance
    withdrawal_request = prepare_withdrawal_request(
        spec, state, 0, ADDRESS, spec.FULL_EXIT_REQUEST_AMOUNT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state.validators[0].exit_epoch < spec.FAR_FUTURE_EPOCH
    assert state.exit_balance_to_consume == churn - exit_balance
