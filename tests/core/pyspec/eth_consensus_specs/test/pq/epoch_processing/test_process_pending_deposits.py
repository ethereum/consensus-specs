from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.keys import pubkeys, xmss_pubkeys


def prepare_pending_deposit(spec, pubkey, amount, signature=bytes(96)):
    """
    A finalized pending deposit naming ``pubkey``, which is 48 bytes.
    """
    return spec.PendingDeposit(
        pubkey=spec.Bytes48(pubkey),
        withdrawal_credentials=spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x66" * 20,
        amount=amount,
        signature=spec.Bytes96(signature),
        slot=spec.GENESIS_SLOT,
    )


def run_process_pending_deposits(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")


@with_phases([PQ])
@spec_state_test
def test_new_validator_deposit(spec, state):
    index = len(state.validators)
    pubkey = xmss_pubkeys[index]
    vrf_root = b"\x88" * 32
    amount = spec.MIN_ACTIVATION_BALANCE
    deposit = prepare_pending_deposit(
        spec, spec.XMSS_DEPOSIT_PREFIX + pubkey, amount, vrf_root + bytes(64)
    )
    state.pending_deposits.append(deposit)
    state.deposit_balance_to_consume = amount

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    validator = state.validators[index]
    assert validator.pubkey == pubkey
    assert validator.vrf_root == vrf_root
    assert validator.withdrawal_credentials == deposit.withdrawal_credentials
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert state.balances[index] == amount
    assert len(state.pending_deposits) == 0


@with_phases([PQ])
@spec_state_test
def test_top_up_deposit(spec, state):
    validator_index = 0
    pre_validator_count = len(state.validators)
    pre_balance = state.balances[validator_index]
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    pubkey = spec.XMSS_DEPOSIT_PREFIX + state.validators[validator_index].pubkey
    state.pending_deposits.append(prepare_pending_deposit(spec, pubkey, amount))
    state.deposit_balance_to_consume = amount

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == pre_validator_count
    assert state.balances[validator_index] == pre_balance + amount
    assert len(state.pending_deposits) == 0


@with_phases([PQ])
@spec_state_test
def test_legacy_deposit_is_exited(spec, state):
    index = len(state.validators)
    bls_pubkey = pubkeys[index]
    amount = spec.MIN_ACTIVATION_BALANCE
    deposit = prepare_pending_deposit(spec, bls_pubkey, amount, signature=b"\x99" * 96)
    assert spec.is_legacy_pubkey(deposit.pubkey)
    state.pending_deposits.append(deposit)
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    validator = state.validators[index]
    assert validator.pubkey == spec.compute_legacy_xmss_pubkey(bls_pubkey)
    assert validator.vrf_root == spec.compute_legacy_vrf_root(bls_pubkey)
    assert validator.exit_epoch == spec.get_current_epoch(state)
    expected_withdrawable = (
        spec.get_current_epoch(state) + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert validator.withdrawable_epoch == expected_withdrawable
    assert state.balances[index] == amount
    assert len(state.pending_deposits) == 0
    assert state.deposit_balance_to_consume == 0


@with_phases([PQ])
@spec_state_test
def test_legacy_deposit_consumes_churn(spec, state):
    pre_validator_count = len(state.validators)
    bls_pubkey = pubkeys[pre_validator_count]
    churn = spec.get_activation_churn_limit(state)
    deposit = prepare_pending_deposit(spec, bls_pubkey, churn + spec.EFFECTIVE_BALANCE_INCREMENT)
    state.pending_deposits.append(deposit)
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == pre_validator_count
    assert len(state.pending_deposits) == 1
    assert state.pending_deposits[0] == deposit
    assert state.deposit_balance_to_consume == churn


@with_phases([PQ])
@spec_state_test
def test_legacy_top_up_active_validator_consumes_churn(spec, state):
    validator_index = 0
    bls_pubkey = pubkeys[len(state.validators)]
    state.validators[validator_index].pubkey = spec.compute_legacy_xmss_pubkey(bls_pubkey)
    pre_balance = state.balances[validator_index]
    churn = spec.get_activation_churn_limit(state)
    deposit = prepare_pending_deposit(spec, bls_pubkey, churn + spec.EFFECTIVE_BALANCE_INCREMENT)
    state.pending_deposits.append(deposit)
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[validator_index] == pre_balance
    assert len(state.pending_deposits) == 1
    assert state.pending_deposits[0] == deposit
    assert state.deposit_balance_to_consume == churn


@with_phases([PQ])
@spec_state_test
def test_legacy_top_up_exited_validator_postponed(spec, state):
    validator_index = 0
    bls_pubkey = pubkeys[len(state.validators)]
    validator = state.validators[validator_index]
    validator.pubkey = spec.compute_legacy_xmss_pubkey(bls_pubkey)
    validator.exit_epoch = spec.get_current_epoch(state)
    validator.withdrawable_epoch = (
        spec.get_current_epoch(state) + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    pre_balance = state.balances[validator_index]
    deposit = prepare_pending_deposit(spec, bls_pubkey, spec.EFFECTIVE_BALANCE_INCREMENT)
    state.pending_deposits.append(deposit)
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[validator_index] == pre_balance
    assert len(state.pending_deposits) == 1
    assert state.pending_deposits[0] == deposit


@with_phases([PQ])
@spec_state_test
def test_legacy_deposit_does_not_top_up_validator_with_other_credentials(spec, state):
    index = len(state.validators)
    bls_pubkey = pubkeys[index]
    # A regular deposit for the XMSS public key derived from ``bls_pubkey``, made
    # with other withdrawal credentials just before the legacy deposit
    regular = prepare_pending_deposit(
        spec,
        spec.XMSS_DEPOSIT_PREFIX + spec.compute_legacy_xmss_pubkey(bls_pubkey),
        spec.EFFECTIVE_BALANCE_INCREMENT,
    )
    regular.withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x77" * 20
    )
    legacy = prepare_pending_deposit(spec, bls_pubkey, spec.MIN_ACTIVATION_BALANCE)
    state.pending_deposits.append(regular)
    state.pending_deposits.append(legacy)
    state.deposit_balance_to_consume = regular.amount + legacy.amount

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.validators[index].withdrawal_credentials == regular.withdrawal_credentials
    assert state.balances[index] == regular.amount
    assert len(state.pending_deposits) == 0


@with_phases([PQ])
@spec_state_test
def test_legacy_top_up_withdrawn_validator_with_same_credentials(spec, state):
    validator_index = 0
    bls_pubkey = pubkeys[len(state.validators)]
    deposit = prepare_pending_deposit(spec, bls_pubkey, spec.EFFECTIVE_BALANCE_INCREMENT)
    validator = state.validators[validator_index]
    validator.pubkey = spec.compute_legacy_xmss_pubkey(bls_pubkey)
    validator.withdrawal_credentials = deposit.withdrawal_credentials
    validator.exit_epoch = spec.get_current_epoch(state)
    validator.withdrawable_epoch = spec.get_current_epoch(state)
    pre_balance = state.balances[validator_index]
    state.pending_deposits.append(deposit)
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[validator_index] == pre_balance + deposit.amount
    assert len(state.pending_deposits) == 0
