from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.reserve import (
    ADDRESS,
    move_to_reserve,
    set_attester_record,
)
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential_with_balance,
    set_eth1_withdrawal_credential_with_balance,
)


def prepare_withdrawal_request(spec, state, validator_index, address, amount):
    """
    A withdrawal request naming the BLS public key of the validator at
    ``validator_index``.
    """
    return spec.WithdrawalRequest(
        source_address=address,
        validator_pubkey=state.validators[validator_index].pubkey,
        amount=amount,
    )


def run_withdrawal_request_processing(spec, state, withdrawal_request):
    yield "pre", state
    yield "withdrawal_request", withdrawal_request

    spec.process_withdrawal_request(state, withdrawal_request)

    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_full_exit_request(spec, state):
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    validator_index = 0
    set_eth1_withdrawal_credential_with_balance(spec, state, validator_index, address=ADDRESS)
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, ADDRESS, spec.FULL_EXIT_REQUEST_AMOUNT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    validator = state.validators[validator_index]
    assert validator.exit_epoch < spec.FAR_FUTURE_EPOCH
    # The exit keeps the registration
    assert spec.get_validator_xmss_pubkey(state, validator_index) == xmss_pubkeys[validator_index]


@with_phases([PQ])
@spec_state_test
def test_full_exit_request_xmss_pubkey_ignored(spec, state):
    """
    A request that names the validator's XMSS public key, after 16 zero bytes,
    names no validator: requests name validators by BLS public key.
    """
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    validator_index = 0
    set_eth1_withdrawal_credential_with_balance(spec, state, validator_index, address=ADDRESS)
    withdrawal_request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=spec.BLSPubkey(b"\x00" * 16 + xmss_pubkeys[validator_index]),
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )
    pre_state = state.copy()

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state == pre_state


@with_phases([PQ])
@spec_state_test
def test_full_exit_request_unknown_pubkey(spec, state):
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    set_eth1_withdrawal_credential_with_balance(spec, state, 0, address=ADDRESS)
    withdrawal_request = spec.WithdrawalRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[len(state.validators)],
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )
    pre_state = state.copy()

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state == pre_state


@with_phases([PQ])
@spec_state_test
def test_partial_withdrawal_request(spec, state):
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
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


def age_past_shard_committee_period(spec, state):
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH


def assert_exit_without_churn(spec, state, validator_index, current_epoch, pre_churn):
    """
    The validator exits at the earliest epoch with no churn, and stays slashable
    for the usual delay.
    """
    validator = state.validators[validator_index]
    assert validator.exit_epoch == spec.compute_activation_exit_epoch(current_epoch)
    assert validator.withdrawable_epoch == (
        validator.exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert (state.earliest_exit_epoch, state.exit_balance_to_consume) == pre_churn


@with_phases([PQ])
@spec_state_test
def test_reserve_full_exit_without_churn(spec, state):
    age_past_shard_committee_period(spec, state)
    validator_index = 1
    move_to_reserve(spec, state, validator_index)
    current_epoch = spec.get_current_epoch(state)
    pre_churn = (state.earliest_exit_epoch, state.exit_balance_to_consume)
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, ADDRESS, spec.FULL_EXIT_REQUEST_AMOUNT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert_exit_without_churn(spec, state, validator_index, current_epoch, pre_churn)
    exit_epoch = state.validators[validator_index].exit_epoch
    assert spec.is_reserve_validator(state, validator_index, exit_epoch - 1)
    assert not spec.is_reserve_validator(state, validator_index, exit_epoch)


@with_phases([PQ])
@spec_state_test
def test_reserve_unregistered_full_exit_without_churn(spec, state):
    """
    A validator in the reserve that did not register has a withdrawal
    address, so its full exit works as for a registered one.
    """
    age_past_shard_committee_period(spec, state)
    validator_index = 1
    move_to_reserve(spec, state, validator_index, registered=False)
    current_epoch = spec.get_current_epoch(state)
    pre_churn = (state.earliest_exit_epoch, state.exit_balance_to_consume)
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, ADDRESS, spec.FULL_EXIT_REQUEST_AMOUNT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert_exit_without_churn(spec, state, validator_index, current_epoch, pre_churn)


@with_phases([PQ])
@spec_state_test
def test_reserve_partial_withdrawal(spec, state):
    """
    A validator in the reserve is active, so its partial withdrawal is queued
    as an active validator's is, but without exit churn, even behind a long
    exit queue.
    """
    age_past_shard_committee_period(spec, state)
    validator_index = 1
    move_to_reserve(spec, state, validator_index)
    state.balances[validator_index] += spec.EFFECTIVE_BALANCE_INCREMENT
    current_epoch = spec.get_current_epoch(state)
    state.earliest_exit_epoch = current_epoch + 100
    state.exit_balance_to_consume = 0
    pre_churn = (state.earliest_exit_epoch, state.exit_balance_to_consume)
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, ADDRESS, spec.EFFECTIVE_BALANCE_INCREMENT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert len(state.pending_partial_withdrawals) == 1
    assert state.pending_partial_withdrawals[0].validator_index == validator_index
    assert state.pending_partial_withdrawals[0].withdrawable_epoch == (
        spec.compute_activation_exit_epoch(current_epoch)
        + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert (state.earliest_exit_epoch, state.exit_balance_to_consume) == pre_churn


@with_phases([PQ])
@spec_state_test
def test_reserve_full_exit_from_other_address_ignored(spec, state):
    validator_index = 1
    move_to_reserve(spec, state, validator_index)
    pre_validator = state.validators[validator_index].copy()
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, b"\x33" * 20, spec.FULL_EXIT_REQUEST_AMOUNT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state.validators[validator_index] == pre_validator


@with_phases([PQ])
@spec_state_test
def test_reserve_scheduled_full_exit_with_churn(spec, state):
    """
    A validator of the reserve scheduled to fill a seat can attest before it
    exits, so it exits through the exit queue.
    """
    age_past_shard_committee_period(spec, state)
    validator_index = 1
    move_to_reserve(spec, state, validator_index)
    current_epoch = spec.get_current_epoch(state)
    set_attester_record(spec, state, validator_index, current_epoch + 1)
    assert spec.has_seat(state, validator_index)
    pre_churn = (state.earliest_exit_epoch, state.exit_balance_to_consume)
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, ADDRESS, spec.FULL_EXIT_REQUEST_AMOUNT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state.validators[validator_index].exit_epoch < spec.FAR_FUTURE_EPOCH
    assert (state.earliest_exit_epoch, state.exit_balance_to_consume) != pre_churn


@with_phases([PQ])
@spec_state_test
def test_replaced_validator_full_exit_with_churn_until_it_leaves(spec, state):
    """
    A replaced validator attests until it leaves the attesting set, so until
    then it exits through the exit queue; after it, as the rest of the reserve.
    """
    age_past_shard_committee_period(spec, state)
    validator_index = 1
    set_compounding_withdrawal_credential_with_balance(
        spec, state, validator_index, effective_balance=spec.MIN_ACTIVATION_BALANCE, address=ADDRESS
    )
    current_epoch = spec.get_current_epoch(state)
    # Replaced, and leaving the attesting set at the next epoch
    set_attester_record(spec, state, validator_index, spec.GENESIS_EPOCH, current_epoch + 1)
    assert spec.is_attesting_validator(state, validator_index, current_epoch)
    assert not spec.has_seat(state, validator_index)
    pre_churn = (state.earliest_exit_epoch, state.exit_balance_to_consume)
    withdrawal_request = prepare_withdrawal_request(
        spec, state, validator_index, ADDRESS, spec.FULL_EXIT_REQUEST_AMOUNT
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state.validators[validator_index].exit_epoch < spec.FAR_FUTURE_EPOCH
    assert (state.earliest_exit_epoch, state.exit_balance_to_consume) != pre_churn
