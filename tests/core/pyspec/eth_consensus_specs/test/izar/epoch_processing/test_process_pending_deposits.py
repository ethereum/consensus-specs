from eth_consensus_specs.test.context import (
    always_bls,
    fork_epochs_at_genesis,
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.constants import HEZE
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    get_core,
    move_outside_attesting_set,
    prepare_xmss_deposit,
    set_fork_in_past,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys


def run_process_pending_deposits(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")


def prepare_legacy_deposit(spec, index, amount, withdrawal_credentials=None, signed=True):
    """
    A pending deposit from before the upgrade, which names a BLS public key.
    """
    deposit = prepare_pending_deposit(
        spec.heze, index, amount, withdrawal_credentials=withdrawal_credentials, signed=signed
    )
    return spec.PendingDeposit(
        pubkey=deposit.pubkey,
        withdrawal_credentials=deposit.withdrawal_credentials,
        amount=deposit.amount,
        signature=deposit.signature,
        slot=deposit.slot,
    )


@with_izar_and_later
@spec_state_test
@always_bls
def test_new_validator_bls_named_deposit_gets_legacy_key(spec, state):
    """
    A pending deposit that names a new validator by a BLS public key creates
    it with the key that the upgrade derives from that key, and exits it at
    once.
    """
    index = len(state.validators)
    amount = spec.MIN_ACTIVATION_BALANCE
    deposit = prepare_legacy_deposit(spec, index, amount)
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    validator = state.validators[index]
    assert validator.pubkey == spec.compute_legacy_xmss_pubkey(pubkeys[index])
    assert validator.vrf_root == spec.VRFRoot()
    assert validator.execution_address == deposit.withdrawal_credentials[12:]
    epoch = spec.get_current_epoch(state)
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.exit_epoch == epoch
    assert validator.withdrawable_epoch == epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    assert state.balances[index] == amount
    assert len(state.pending_deposits) == 0


@with_izar_and_later
@spec_state_test
@always_bls
def test_new_validator_bls_named_deposits_other_credentials(spec, state):
    """
    A pending deposit that names a BLS public key without a valid signature
    creates no validator, so it cannot take a later deposit that names the
    same key with other withdrawal credentials.
    """
    index = len(state.validators)
    other_credentials = b"\x01" + b"\x00" * 11 + b"\x66" * 20
    first = prepare_legacy_deposit(
        spec, index, spec.EFFECTIVE_BALANCE_INCREMENT, other_credentials, signed=False
    )
    second = prepare_legacy_deposit(spec, index, spec.MIN_ACTIVATION_BALANCE)
    assert first.withdrawal_credentials != second.withdrawal_credentials
    state.pending_deposits.append(first)
    state.pending_deposits.append(second)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    validator = state.validators[index]
    assert validator.execution_address == second.withdrawal_credentials[12:]
    assert validator.exit_epoch == spec.get_current_epoch(state)
    assert state.balances[index] == second.amount
    assert len(state.pending_deposits) == 0


@with_izar_and_later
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


@with_izar_and_later
@spec_state_test
def test_top_up_deposit_names_xmss_pubkey(spec, state):
    validator_index = 0
    pre_validator_count = len(state.validators)
    pre_balance = state.balances[validator_index]
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    deposit = prepare_pending_deposit(spec, validator_index, amount)
    assert deposit.pubkey == spec.XMSS_DEPOSIT_PREFIX + state.validators[validator_index].pubkey
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == pre_validator_count
    assert state.balances[validator_index] == pre_balance + amount
    assert len(state.pending_deposits) == 0


@with_izar_and_later
@spec_state_test
@always_bls
def test_top_up_legacy_deposit_matches_first_40_bytes(spec, state):
    """
    A pending deposit from before the upgrade tops up the validator whose XMSS
    public key is the first 40 bytes of the deposit's public key, even if that
    is not a valid BLS public key.
    """
    validator_index = 0
    pre_validator_count = len(state.validators)
    pre_balance = state.balances[validator_index]
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    deposit = prepare_legacy_deposit(spec, validator_index, amount, signed=False)
    deposit.pubkey = state.validators[validator_index].pubkey + b"\xff" * 8
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == pre_validator_count
    assert state.balances[validator_index] == pre_balance + amount
    assert len(state.pending_deposits) == 0


@with_izar_and_later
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


@with_izar_and_later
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


@with_izar_and_later
@spec_state_test
@always_bls
def test_repeat_deposit_to_new_legacy_validator_is_postponed(spec, state):
    """
    A new validator named by a BLS public key is exited at once, so a second
    deposit for it in the same epoch is a top-up to an exited validator,
    postponed until it is withdrawable.
    """
    index = len(state.validators)
    amount = spec.MIN_ACTIVATION_BALANCE
    deposit = prepare_legacy_deposit(spec, index, amount)
    state.pending_deposits.append(deposit)
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.balances[index] == amount
    assert state.validators[index].exit_epoch == spec.get_current_epoch(state)
    assert len(state.pending_deposits) == 1


# New validators named by an XMSS public key

CAP = 60


def setup_replacement(spec, state, smallest=5, smallest_eth=31):
    """
    The fork some epochs ago, with registered validators outside the core that
    hold less than the activation balance, and ``smallest`` the smallest
    validator of the core.
    """
    outside = (1, 2, 3, 4)
    # Holding the least from genesis on, they are left out of a full core (on
    # the minimal preset, they are the only ones), and they do not rotate into it
    for index in outside:
        state.validators[index].effective_balance = 24 * spec.EFFECTIVE_BALANCE_INCREMENT
        state.balances[index] = 24 * spec.EFFECTIVE_BALANCE_INCREMENT
    set_fork_in_past(spec, state)
    for index in outside:
        move_outside_attesting_set(spec, state, index)
    core = get_core(spec, state, spec.get_current_epoch(state))
    assert len(core) == spec.config.CORE_SIZE
    assert smallest in core
    state.validators[smallest].effective_balance = smallest_eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[smallest] = smallest_eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.deposit_balance_to_consume = 2048 * spec.EFFECTIVE_BALANCE_INCREMENT


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(HEZE), "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": 2}
)
def test_xmss_deposit_creates_entrant(spec, state):
    """
    A new validator named by a new XMSS public key, with at least the
    activation balance, gets that key, and then waits for activation as
    before the upgrade. It is not a candidate of the attesting set until its
    eligibility epoch, which the next registry update sets, is finalized.
    """
    setup_replacement(spec, state)
    index = len(state.validators)
    state.pending_deposits.append(prepare_xmss_deposit(spec, index, 64))
    pre_earliest = state.earliest_consolidation_epoch

    yield from run_process_pending_deposits(spec, state)

    current_epoch = spec.get_current_epoch(state)
    entrant = state.validators[index]
    assert entrant.effective_balance == 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    assert entrant.activation_eligibility_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.withdrawable_epoch == spec.FAR_FUTURE_EPOCH
    # It holds its key and VRF root
    assert state.validators[index].pubkey == xmss_pubkeys[index]
    assert state.validators[index].vrf_root == get_vrf_root(index)
    # No churn booked, and not in the attesting set
    assert state.earliest_consolidation_epoch == pre_earliest
    for epoch in (current_epoch, current_epoch + 1):
        assert not spec.is_active_validator(entrant, epoch)
        assert index not in spec.get_active_validator_indices(state, epoch)
        assert index not in spec.get_attesting_candidates(state, epoch)


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(HEZE), "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": 2}
)
def test_xmss_deposit_existing_key_tops_up(spec, state):
    """
    A deposit naming the XMSS public key of an existing validator tops it up.
    """
    setup_replacement(spec, state)
    count = len(state.validators)
    # The same epoch processing without the deposit
    control = state.copy()
    for _ in run_process_pending_deposits(spec, control):
        pass
    state.pending_deposits.append(prepare_xmss_deposit(spec, 0, 64))

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == count
    assert state.balances[0] == control.balances[0] + 64 * spec.EFFECTIVE_BALANCE_INCREMENT


@with_izar_and_later
@spec_state_test
def test_xmss_deposit_below_activation_balance(spec, state):
    """
    A new validator named by a new XMSS public key whose deposit is below
    `MIN_ACTIVATION_BALANCE` gets that key, as in EIP-8530. It is not
    activated until a top-up takes it to the activation balance.
    """
    index = len(state.validators)
    state.pending_deposits.append(prepare_xmss_deposit(spec, index, 31))

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.validators[index].pubkey == xmss_pubkeys[index]
    assert not spec.is_eligible_for_activation_queue(state.validators[index])
