from eth_consensus_specs.test.context import (
    always_bls,
    fork_epochs_at_genesis,
    spec_configured_state_test,
    spec_state_test,
    with_all_phases_from_to,
    with_heze_and_later,
)
from eth_consensus_specs.test.helpers.constants import GLOAS, HEZE, IZAR
from eth_consensus_specs.test.helpers.deposits import (
    prepare_pending_deposit,
    run_pending_deposit_applying,
)
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.forks import is_post_izar
from eth_consensus_specs.test.helpers.keys import pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch


@with_heze_and_later
@spec_state_test
@always_bls
def test_new_bls_withdrawal_credentials_valid_signature(spec, state):
    validator_index = len(state.validators)
    withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkeys[validator_index])[1:]
    deposit = prepare_pending_deposit(
        spec,
        validator_index,
        spec.MIN_ACTIVATION_BALANCE,
        withdrawal_credentials=withdrawal_credentials,
        signed=True,
    )

    yield from run_pending_deposit_applying(spec, state, deposit, validator_index, effective=False)


@with_heze_and_later
@spec_state_test
@always_bls
def test_new_bls_withdrawal_credentials_invalid_signature(spec, state):
    validator_index = len(state.validators)
    withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkeys[validator_index])[1:]
    deposit = prepare_pending_deposit(
        spec,
        validator_index,
        spec.MIN_ACTIVATION_BALANCE,
        withdrawal_credentials=withdrawal_credentials,
        signed=False,
    )

    yield from run_pending_deposit_applying(spec, state, deposit, validator_index, effective=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
@always_bls
def test_bls_withdrawal_credentials_top_up_valid_signature(spec, state):
    validator_index = 0
    withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkeys[validator_index])[1:]
    state.validators[validator_index].withdrawal_credentials = withdrawal_credentials
    deposit = prepare_pending_deposit(
        spec,
        validator_index,
        spec.MIN_ACTIVATION_BALANCE,
        withdrawal_credentials=withdrawal_credentials,
        signed=True,
    )
    assert spec.is_valid_deposit_signature(
        deposit.pubkey, deposit.withdrawal_credentials, deposit.amount, deposit.signature
    )

    yield from run_pending_deposit_applying(spec, state, deposit, validator_index)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
@always_bls
def test_bls_withdrawal_credentials_top_up_invalid_signature(spec, state):
    validator_index = 0
    withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkeys[validator_index])[1:]
    state.validators[validator_index].withdrawal_credentials = withdrawal_credentials
    deposit = prepare_pending_deposit(
        spec,
        validator_index,
        spec.MIN_ACTIVATION_BALANCE,
        withdrawal_credentials=withdrawal_credentials,
        signed=False,
    )

    yield from run_pending_deposit_applying(spec, state, deposit, validator_index)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
@always_bls
def test_bls_withdrawal_credentials_followed_by_eth1_deposit(spec, state):
    validator_index = len(state.validators)
    bls_credentials = spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkeys[validator_index])[1:]
    eth1_credentials = spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x42" * 20
    amount = spec.MIN_ACTIVATION_BALANCE
    bls_deposit = prepare_pending_deposit(
        spec, validator_index, amount, withdrawal_credentials=bls_credentials, signed=True
    )
    eth1_deposit = prepare_pending_deposit(
        spec, validator_index, amount, withdrawal_credentials=eth1_credentials, signed=True
    )
    state.pending_deposits = spec.PendingDeposits.of(bls_deposit, eth1_deposit)
    state.deposit_balance_to_consume = 2 * amount

    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")

    assert len(state.validators) == validator_index + 1
    assert state.validators[validator_index].withdrawal_credentials == eth1_credentials
    assert state.balances[validator_index] == amount
    assert state.pending_deposits == spec.PendingDeposits()


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
@always_bls
def test_new_bls_withdrawal_credentials_consumes_churn(spec, state):
    """
    A skipped deposit with BLS withdrawal credentials still consumes churn, so
    the deposit after it does not fit in the remaining churn.
    """
    validator_index = len(state.validators)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    churn_limit = spec.get_activation_churn_limit(state)
    withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkeys[validator_index])[1:]
    # The skipped deposit leaves one increment of churn, the top-up needs two
    bls_deposit = prepare_pending_deposit(
        spec,
        validator_index,
        churn_limit - increment,
        withdrawal_credentials=withdrawal_credentials,
        signed=True,
    )
    top_up = prepare_pending_deposit(spec, 0, 2 * increment)
    state.pending_deposits = spec.PendingDeposits.of(bls_deposit, top_up)
    pre_balance = state.balances[0]

    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")

    assert len(state.validators) == validator_index
    assert state.balances[0] == pre_balance
    assert state.deposit_balance_to_consume == increment
    assert list(state.pending_deposits) == [top_up]


@with_heze_and_later
@spec_state_test
@always_bls
def test_new_bls_withdrawal_credentials_count_toward_deposit_limit(spec, state):
    """
    Skipped deposits with BLS withdrawal credentials count toward the per-epoch
    deposit limit, so a deposit queued after the limit is not processed.
    """
    pre_validator_count = len(state.validators)
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    limit = (
        spec.MAX_PENDING_DEPOSITS_PER_EPOCH_IZAR
        if is_post_izar(spec)
        else spec.MAX_PENDING_DEPOSITS_PER_EPOCH
    )
    for i in range(limit):
        validator_index = pre_validator_count + i
        withdrawal_credentials = (
            spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkeys[validator_index])[1:]
        )
        state.pending_deposits.append(
            prepare_pending_deposit(
                spec,
                validator_index,
                amount,
                withdrawal_credentials=withdrawal_credentials,
                signed=True,
            )
        )
    top_up = prepare_pending_deposit(spec, 0, amount)
    state.pending_deposits.append(top_up)
    pre_balance = state.balances[0]

    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")

    assert len(state.validators) == pre_validator_count
    assert state.balances[0] == pre_balance
    # The limit was reached before the churn limit
    assert state.deposit_balance_to_consume == 0
    assert list(state.pending_deposits) == [top_up]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
@always_bls
def test_bls_withdrawal_credentials_top_up_after_new_validator_same_epoch(spec, state):
    """
    A deposit with BLS withdrawal credentials tops up the validator that an
    earlier deposit for the same pubkey created in the same epoch.
    """
    validator_index = len(state.validators)
    eth1_credentials = spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x42" * 20
    bls_credentials = spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkeys[validator_index])[1:]
    eth1_deposit = prepare_pending_deposit(
        spec,
        validator_index,
        spec.MIN_ACTIVATION_BALANCE,
        withdrawal_credentials=eth1_credentials,
        signed=True,
    )
    bls_deposit = prepare_pending_deposit(
        spec,
        validator_index,
        spec.EFFECTIVE_BALANCE_INCREMENT,
        withdrawal_credentials=bls_credentials,
        signed=True,
    )
    state.pending_deposits = spec.PendingDeposits.of(eth1_deposit, bls_deposit)

    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")

    assert len(state.validators) == validator_index + 1
    assert state.validators[validator_index].withdrawal_credentials == eth1_credentials
    assert (
        state.balances[validator_index]
        == spec.MIN_ACTIVATION_BALANCE + spec.EFFECTIVE_BALANCE_INCREMENT
    )
    assert state.pending_deposits == spec.PendingDeposits()


@with_all_phases_from_to(HEZE, IZAR)
@spec_configured_state_test({**fork_epochs_at_genesis(GLOAS), "HEZE_FORK_EPOCH": 1})
@always_bls
def test_new_bls_withdrawal_credentials_by_deposit_slot(spec, state):
    """
    A deposit for a new validator with BLS withdrawal credentials creates the
    validator if it was processed before the fork, and is skipped if it was
    processed at the fork slot.
    """
    fork_epoch = spec.config.HEZE_FORK_EPOCH
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    next_epoch(spec, state)
    next_epoch(spec, state)
    state.finalized_checkpoint.epoch = fork_epoch
    validator_index = len(state.validators)
    amount = spec.MIN_ACTIVATION_BALANCE
    pre_fork_deposit, post_fork_deposit = [
        prepare_pending_deposit(
            spec,
            validator_index + i,
            amount,
            withdrawal_credentials=(
                spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkeys[validator_index + i])[1:]
            ),
            signed=True,
            slot=slot,
        )
        for i, slot in enumerate((fork_slot - 1, fork_slot))
    ]
    state.pending_deposits = spec.PendingDeposits.of(pre_fork_deposit, post_fork_deposit)
    state.deposit_balance_to_consume = 2 * amount

    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")

    assert len(state.validators) == validator_index + 1
    assert state.validators[validator_index].pubkey == pre_fork_deposit.pubkey
    assert state.balances[validator_index] == amount
    assert state.pending_deposits == spec.PendingDeposits()
