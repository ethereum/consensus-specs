from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.keys import pubkeys


def run_process_pending_deposits(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")


@with_phases([PQ])
@spec_state_test
def test_new_validator_deposit_exited_at_once(spec, state):
    """
    A pending deposit that creates a validator after the fork creates one that
    is exited at once, so the validator sweep refunds it. It has no XMSS key
    and is not in the inactive set.
    """
    index = len(state.validators)
    amount = spec.MIN_ACTIVATION_BALANCE
    deposit = prepare_pending_deposit(spec, index, amount, signed=True)
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    validator = state.validators[index]
    assert validator.pubkey == pubkeys[index]
    assert validator.withdrawal_credentials == deposit.withdrawal_credentials
    # No validator is activated after the fork, so it is exited at once and the
    # validator sweep refunds it, and it consumes no exit churn
    current_epoch = spec.get_current_epoch(state)
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.exit_epoch == current_epoch
    assert validator.withdrawable_epoch == (
        current_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    for epoch in (current_epoch, current_epoch + 1):
        assert not spec.is_in_inactive_set(validator, epoch)
    assert spec.get_validator_xmss_pubkey(state, index) == spec.XMSSPubkey()
    assert state.balances[index] == amount
    assert len(state.pending_deposits) == 0


@with_phases([PQ])
@spec_state_test
def test_new_validator_deposit_consumes_churn(spec, state):
    """
    A deposit for a new validator is still charged to the deposit churn, so one
    above it waits.
    """
    pre_validator_count = len(state.validators)
    churn = spec.get_activation_churn_limit(state)
    deposit = prepare_pending_deposit(
        spec, pre_validator_count, churn + spec.EFFECTIVE_BALANCE_INCREMENT, signed=True
    )
    state.pending_deposits.append(deposit)
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == pre_validator_count
    assert len(state.pending_deposits) == 1
    assert state.pending_deposits[0] == deposit
    assert state.deposit_balance_to_consume == churn


@with_phases([PQ])
@spec_state_test
def test_top_up_deposit_names_bls_pubkey(spec, state):
    validator_index = 0
    pre_validator_count = len(state.validators)
    pre_balance = state.balances[validator_index]
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    deposit = prepare_pending_deposit(spec, validator_index, amount)
    assert deposit.pubkey == state.validators[validator_index].pubkey
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == pre_validator_count
    assert state.balances[validator_index] == pre_balance + amount
    assert len(state.pending_deposits) == 0


@with_phases([PQ])
@spec_state_test
def test_top_up_exited_validator_postponed(spec, state):
    """
    A top-up for a validator that the fork exited is postponed until the
    validator is withdrawable.
    """
    validator_index = 0
    validator = state.validators[validator_index]
    validator.exit_epoch = spec.get_current_epoch(state)
    validator.withdrawable_epoch = (
        spec.get_current_epoch(state) + spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    pre_balance = state.balances[validator_index]
    deposit = prepare_pending_deposit(spec, validator_index, spec.EFFECTIVE_BALANCE_INCREMENT)
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[validator_index] == pre_balance
    assert len(state.pending_deposits) == 1
    assert state.pending_deposits[0] == deposit


@with_phases([PQ])
@spec_state_test
def test_top_up_withdrawable_validator_applied_without_churn(spec, state):
    """
    Once the exited validator is withdrawable, its top-up is applied without
    consuming churn, so the validator sweep withdraws it.
    """
    validator_index = 0
    validator = state.validators[validator_index]
    validator.exit_epoch = spec.get_current_epoch(state)
    validator.withdrawable_epoch = spec.get_current_epoch(state)
    pre_balance = state.balances[validator_index]
    churn = spec.get_activation_churn_limit(state)
    amount = churn + spec.EFFECTIVE_BALANCE_INCREMENT
    state.pending_deposits.append(prepare_pending_deposit(spec, validator_index, amount))
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[validator_index] == pre_balance + amount
    assert len(state.pending_deposits) == 0
    assert state.deposit_balance_to_consume == 0
