from eth_consensus_specs.test.context import (
    fork_epochs_at_genesis,
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.constants import GLOAS, HEZE, IZAR
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.epoch_processing import (
    get_deposit_process_name,
    run_epoch_processing_with,
)
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    get_core,
    move_outside_attesting_set,
    prepare_xmss_deposit,
    set_fork_in_past,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys


def legacy_deposit(spec, index, amount, withdrawal_credentials=None):
    return spec.PendingDeposit(
        pubkey=pubkeys[index],
        withdrawal_credentials=withdrawal_credentials or b"\x01" + bytes(11) + b"\x05" * 20,
        amount=amount,
        slot=spec.GENESIS_SLOT,
    )


def run_process_pending_deposits(spec, state):
    yield from run_epoch_processing_with(spec, state, get_deposit_process_name(spec, state))


@with_izar_and_later
@spec_state_test
def test_new_validator_bls_named_deposit_gets_legacy_key(spec, state):
    """
    A pending deposit that names a new validator by a BLS public key creates
    it with the key derived from that key and its withdrawal credentials, and
    exits it at once.
    """
    index = len(state.validators)
    amount = spec.MIN_ACTIVATION_BALANCE
    deposit = legacy_deposit(spec, index, amount)
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    validator = state.validators[index]
    assert validator.pubkey == spec.compute_deposit_pubkey(
        pubkeys[index], deposit.withdrawal_credentials
    )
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
def test_new_validator_bls_named_deposits_other_credentials(spec, state):
    """
    Two pending deposits that name the same BLS public key with different
    withdrawal credentials each create their own validator, so the second does
    not top up the first.
    """
    index = len(state.validators)
    other_credentials = b"\x01" + b"\x00" * 11 + b"\x66" * 20
    first = legacy_deposit(
        spec, index, spec.EFFECTIVE_BALANCE_INCREMENT, withdrawal_credentials=other_credentials
    )
    second = legacy_deposit(spec, index, spec.MIN_ACTIVATION_BALANCE)
    for deposit in (first, second):
        state.pending_deposits.append(deposit)
    assert first.withdrawal_credentials != second.withdrawal_credentials

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 2
    for offset, deposit in enumerate((first, second)):
        validator = state.validators[index + offset]
        assert validator.execution_address == deposit.withdrawal_credentials[12:]
        assert validator.exit_epoch == spec.get_current_epoch(state)
        assert state.balances[index + offset] == deposit.amount
    assert len(state.pending_deposits) == 0


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(GLOAS), "HEZE_FORK_EPOCH": 1, "IZAR_FORK_EPOCH": 2}
)
def test_new_validator_bls_withdrawal_credentials_by_deposit_slot(spec, state):
    """
    A pending deposit for a new validator with BLS withdrawal credentials
    creates the validator if it was processed before Heze, and is skipped if it
    was processed at the Heze fork slot. The validator has no execution address,
    so its balance is never withdrawn.
    """
    set_fork_in_past(spec, state)
    heze_slot = spec.compute_start_slot_at_epoch(spec.config.HEZE_FORK_EPOCH)
    index = len(state.validators)
    amount = spec.MIN_ACTIVATION_BALANCE
    for offset, slot in enumerate((heze_slot - 1, heze_slot)):
        pubkey = pubkeys[index + offset]
        credentials = spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkey)[1:]
        deposit = legacy_deposit(spec, index + offset, amount, withdrawal_credentials=credentials)
        deposit.slot = slot
        state.pending_deposits.append(deposit)
    pre_heze_deposit = state.pending_deposits[0].copy()
    state.deposit_balance_to_consume = 2 * amount

    yield from run_process_pending_deposits(spec, state)

    assert len(state.pending_deposits) == 0
    assert len(state.validators) == index + 1
    validator = state.validators[index]
    assert validator.pubkey == spec.compute_deposit_pubkey(
        pre_heze_deposit.pubkey, pre_heze_deposit.withdrawal_credentials
    )
    assert validator.execution_address == spec.ExecutionAddress()
    assert validator.exit_epoch == spec.get_current_epoch(state)
    assert state.balances[index] == amount
    assert not spec.is_fully_withdrawable_validator(
        validator, state.balances[index], validator.withdrawable_epoch
    )


@with_izar_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
def test_top_up_bls_withdrawal_credentials(spec, state):
    """
    A pending top-up with BLS withdrawal credentials is credited even if it was
    processed after Heze.
    """
    validator_index = 0
    pre_validator_count = len(state.validators)
    pre_balance = state.balances[validator_index]
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    deposit = legacy_deposit(
        spec,
        validator_index,
        amount,
        withdrawal_credentials=spec.BLS_WITHDRAWAL_PREFIX + bytes(31),
    )
    deposit.pubkey = spec.XMSS_DEPOSIT_PREFIX + state.validators[validator_index].pubkey
    assert spec.compute_epoch_at_slot(deposit.slot) >= spec.config.HEZE_FORK_EPOCH
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.pending_deposits) == 0
    assert len(state.validators) == pre_validator_count
    assert state.balances[validator_index] == pre_balance + amount


@with_izar_and_later
@spec_state_test
def test_new_validator_deposit_consumes_no_churn(spec, state):
    """
    A deposit above the churn creates its validator at once. A top-up of the
    whole churn behind it is applied in the same epoch.
    """
    index = len(state.validators)
    churn = spec.get_activation_churn_limit(state)
    churn_eth = churn // spec.EFFECTIVE_BALANCE_INCREMENT
    pre_balance = state.balances[0]
    state.pending_validator_deposits.append(prepare_xmss_deposit(spec, index, churn_eth + 1))
    state.pending_validator_deposits.append(prepare_pending_deposit(spec, 0, churn))

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.balances[index] == churn + spec.EFFECTIVE_BALANCE_INCREMENT
    assert state.balances[0] == pre_balance + churn
    assert len(state.pending_validator_deposits) == 0
    assert state.deposit_balance_to_consume == 0


@with_izar_and_later
@spec_state_test
def test_top_up_of_new_validator_consumes_churn(spec, state):
    """
    A second deposit for a new validator is a top-up, so it consumes churn also
    in the epoch that creates the validator.
    """
    index = len(state.validators)
    churn = spec.get_activation_churn_limit(state)
    churn_eth = churn // spec.EFFECTIVE_BALANCE_INCREMENT
    top_up = prepare_xmss_deposit(spec, index, churn_eth + 1)
    state.pending_validator_deposits.append(prepare_xmss_deposit(spec, index, 1))
    state.pending_validator_deposits.append(top_up)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.balances[index] == spec.EFFECTIVE_BALANCE_INCREMENT
    assert list(state.pending_validator_deposits) == [top_up]
    assert state.deposit_balance_to_consume == churn


@with_izar_and_later
@spec_state_test
def test_new_validator_deposits_pass_waiting_top_ups(spec, state):
    """
    From the first top-up that does not fit in the churn, all top-ups wait in
    order at the front of the queue. Deposits for new validators pass them, and
    a top-up of an exiting validator goes to the back.
    """
    index = len(state.validators)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    churn = spec.get_activation_churn_limit(state)
    state.validators[3].exit_epoch = spec.get_current_epoch(state) + 1
    state.validators[3].withdrawable_epoch = spec.get_current_epoch(state) + 10
    pre_balances = state.balances.copy()
    applied = prepare_pending_deposit(spec, 0, increment)
    too_large = prepare_pending_deposit(spec, 1, churn)
    # This one alone would still fit
    small = prepare_pending_deposit(spec, 2, increment)
    exiting = prepare_pending_deposit(spec, 3, increment)
    not_finalized = prepare_pending_deposit(spec, 4, increment, slot=state.slot + 1)
    state.pending_validator_deposits = spec.PendingValidatorDeposits.of(
        applied,
        too_large,
        exiting,
        prepare_xmss_deposit(spec, index, 32),
        small,
        prepare_xmss_deposit(spec, index + 1, 32),
        not_finalized,
    )

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 2
    assert state.validators[index].pubkey == xmss_pubkeys[index]
    assert state.validators[index + 1].pubkey == xmss_pubkeys[index + 1]
    assert state.balances[0] == pre_balances[0] + increment
    for top_up_index in (1, 2, 3):
        assert state.balances[top_up_index] == pre_balances[top_up_index]
    assert list(state.pending_validator_deposits) == [too_large, small, not_finalized, exiting]
    # The rest of the churn is kept for the top-ups
    assert state.deposit_balance_to_consume == churn - increment


@with_izar_and_later
@spec_state_test
def test_pending_deposits_per_epoch_limit(spec, state):
    """
    An epoch processes at most `MAX_PENDING_DEPOSITS_PER_EPOCH_IZAR` deposits,
    all of which can be for new validators. Top-ups that wait for churn do not
    count, so they cannot fill the limit.
    """
    index = len(state.validators)
    limit = spec.MAX_PENDING_DEPOSITS_PER_EPOCH_IZAR
    churn = spec.get_activation_churn_limit(state)
    top_ups = [prepare_pending_deposit(spec, 0, churn + 1) for _ in range(limit + 1)]
    deposits = [prepare_xmss_deposit(spec, index + i, 32) for i in range(limit + 1)]
    state.pending_validator_deposits = spec.PendingValidatorDeposits.of(*top_ups, *deposits)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + limit
    assert list(state.pending_validator_deposits) == top_ups + deposits[limit:]


def run_test_pending_top_ups_per_epoch_limit(spec, state, applied):
    """
    An epoch processes at most `MAX_PENDING_TOP_UPS_PER_EPOCH` top-ups, here of
    validator 0. The other ones wait at the front of the queue without counting
    toward the limit of all deposits, and no churn is saved up for them.
    """
    index = len(state.validators)
    limit = spec.MAX_PENDING_DEPOSITS_PER_EPOCH_IZAR
    top_up_limit = spec.MAX_PENDING_TOP_UPS_PER_EPOCH
    pre_balance = state.balances[0]
    # They have different amounts, and all of them fit in the churn
    top_ups = [prepare_pending_deposit(spec, 0, i + 1) for i in range(limit + 1)]
    deposits = [prepare_xmss_deposit(spec, index + i, 32) for i in range(limit + 1)]
    state.pending_validator_deposits = spec.PendingValidatorDeposits.of(*top_ups, *deposits)

    yield from run_process_pending_deposits(spec, state)

    processed, waiting = top_ups[:top_up_limit], top_ups[top_up_limit:]
    new_validator_count = limit - top_up_limit
    assert len(state.validators) == index + new_validator_count
    remaining = waiting + deposits[new_validator_count:]
    if applied:
        assert state.balances[0] == pre_balance + sum(d.amount for d in processed)
        assert list(state.pending_validator_deposits) == remaining
    else:
        assert state.balances[0] == pre_balance
        assert list(state.pending_validator_deposits) == remaining + processed
    assert state.deposit_balance_to_consume == 0


@with_izar_and_later
@spec_state_test
def test_pending_top_ups_per_epoch_limit(spec, state):
    yield from run_test_pending_top_ups_per_epoch_limit(spec, state, applied=True)


@with_izar_and_later
@spec_state_test
def test_pending_top_ups_per_epoch_limit__after_new_validator(spec, state):
    """
    A deposit for a new validator does not count toward the limit of top-ups
    behind it.
    """
    index = len(state.validators)
    limit = spec.MAX_PENDING_TOP_UPS_PER_EPOCH
    top_ups = [prepare_pending_deposit(spec, 0, i + 1) for i in range(limit + 1)]
    state.pending_validator_deposits = spec.PendingValidatorDeposits.of(
        prepare_xmss_deposit(spec, index, 32), *top_ups
    )
    pre_balance = state.balances[0]

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.balances[0] == pre_balance + sum(deposit.amount for deposit in top_ups[:limit])
    assert list(state.pending_validator_deposits) == top_ups[limit:]


@with_izar_and_later
@spec_state_test
def test_pending_top_ups_per_epoch_limit__exiting(spec, state):
    state.validators[0].exit_epoch = spec.get_current_epoch(state)
    state.validators[0].withdrawable_epoch = spec.get_current_epoch(state) + 10
    yield from run_test_pending_top_ups_per_epoch_limit(spec, state, applied=False)


@with_izar_and_later
@spec_state_test
def test_pending_top_ups_per_epoch_limit__withdrawable(spec, state):
    state.validators[0].exit_epoch = spec.get_current_epoch(state)
    state.validators[0].withdrawable_epoch = spec.get_current_epoch(state)
    yield from run_test_pending_top_ups_per_epoch_limit(spec, state, applied=True)


@with_izar_and_later
@spec_state_test
def test_top_up_deposit_names_xmss_pubkey(spec, state):
    validator_index = 0
    pre_validator_count = len(state.validators)
    pre_balance = state.balances[validator_index]
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    deposit = prepare_pending_deposit(spec, validator_index, amount)
    assert deposit.pubkey == state.validators[validator_index].pubkey
    state.pending_validator_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == pre_validator_count
    assert state.balances[validator_index] == pre_balance + amount
    assert len(state.pending_validator_deposits) == 0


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
    state.pending_validator_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[validator_index] == pre_balance
    assert len(state.pending_validator_deposits) == 1
    assert state.pending_validator_deposits[0] == deposit


@with_izar_and_later
@spec_state_test
def test_saved_churn_dropped_when_top_up_postponed(spec, state):
    """
    Churn saved up for a large top-up is dropped once its validator exits, so
    the top-ups behind it use at most the churn of one epoch.
    """
    churn = spec.get_activation_churn_limit(state)
    large = prepare_pending_deposit(spec, 0, 4 * churn)
    state.pending_validator_deposits.append(large)
    for index in (1, 2, 3):
        state.pending_validator_deposits.append(prepare_pending_deposit(spec, index, churn))
    waiting = list(state.pending_validator_deposits)[2:]
    state.deposit_balance_to_consume = 2 * churn
    state.validators[0].exit_epoch = spec.get_current_epoch(state) + 5
    pre_balances = list(state.balances)[:4]

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[0] == pre_balances[0]
    assert state.balances[1] == pre_balances[1] + churn
    assert list(state.balances)[2:4] == pre_balances[2:4]
    assert list(state.pending_validator_deposits) == [*waiting, large]
    assert state.deposit_balance_to_consume == 0


@with_izar_and_later
@spec_state_test
def test_saved_churn_limit_after_processed_deposit(spec, state):
    """
    A deposit postponed after others were applied leaves the deposits behind it
    one epoch of churn on top of what was applied, and never more than the
    churn available.
    """
    churn = spec.get_activation_churn_limit(state)
    state.deposit_balance_to_consume = churn // 4
    applied = prepare_pending_deposit(spec, 1, churn // 2)
    postponed = prepare_pending_deposit(spec, 0, spec.EFFECTIVE_BALANCE_INCREMENT)
    behind = prepare_pending_deposit(spec, 2, 3 * churn // 4)
    blocked = prepare_pending_deposit(spec, 3, spec.EFFECTIVE_BALANCE_INCREMENT)
    for deposit in (applied, postponed, behind, blocked):
        state.pending_validator_deposits.append(deposit)
    state.validators[0].exit_epoch = spec.get_current_epoch(state) + 5
    pre_balances = list(state.balances)[:4]

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[1] == pre_balances[1] + churn // 2
    assert state.balances[2] == pre_balances[2] + 3 * churn // 4
    assert state.balances[3] == pre_balances[3]
    assert list(state.pending_validator_deposits) == [blocked, postponed]
    assert state.deposit_balance_to_consume == 0


@with_izar_and_later
@spec_state_test
def test_saved_churn_kept_when_later_top_up_postponed(spec, state):
    """
    A waiting top-up keeps the churn saved up for it when a top-up behind it is
    postponed.
    """
    churn = spec.get_activation_churn_limit(state)
    large = prepare_pending_deposit(spec, 0, 4 * churn)
    postponed = prepare_pending_deposit(spec, 1, churn)
    state.pending_validator_deposits = spec.PendingValidatorDeposits.of(large, postponed)
    state.deposit_balance_to_consume = 2 * churn
    state.validators[1].exit_epoch = spec.get_current_epoch(state) + 5

    yield from run_process_pending_deposits(spec, state)

    assert list(state.pending_validator_deposits) == [large, postponed]
    assert state.deposit_balance_to_consume == 3 * churn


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
    state.pending_validator_deposits.append(prepare_pending_deposit(spec, validator_index, amount))
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert state.balances[validator_index] == pre_balance + amount
    assert len(state.pending_validator_deposits) == 0
    assert state.deposit_balance_to_consume == 0


@with_izar_and_later
@spec_state_test
def test_repeat_deposit_to_new_legacy_validator_is_postponed(spec, state):
    """
    A new validator named by a BLS public key is exited at once, so a second
    deposit for it in the same epoch is a top-up to an exited validator. It
    moves to the other queue, where it waits until the validator is
    withdrawable.
    """
    index = len(state.validators)
    amount = spec.MIN_ACTIVATION_BALANCE
    deposit = legacy_deposit(spec, index, amount)
    state.pending_deposits.append(deposit)
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.balances[index] == amount
    assert state.validators[index].exit_epoch == spec.get_current_epoch(state)
    assert len(state.pending_deposits) == 0
    assert list(state.pending_validator_deposits) == [
        spec.PendingValidatorDeposit(
            pubkey=state.validators[index].pubkey,
            amount=deposit.amount,
            slot=deposit.slot,
        )
    ]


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
    state.pending_validator_deposits.append(prepare_xmss_deposit(spec, index, 64))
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
    state.pending_validator_deposits.append(prepare_xmss_deposit(spec, 0, 64))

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
    state.pending_validator_deposits.append(prepare_xmss_deposit(spec, index, 31))

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.validators[index].pubkey == xmss_pubkeys[index]
    assert not spec.is_eligible_for_activation_queue(state.validators[index])


@with_izar_and_later
@spec_state_test
def test_legacy_refund_clears_churn_carry(spec, state):
    # The unused churn expires when the legacy queue drains.
    index = len(state.validators)
    churn = spec.get_activation_churn_limit(state)
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    legacy = legacy_deposit(spec, index, churn - unit)
    native = prepare_xmss_deposit(spec, index + 1, 2)
    state.pending_deposits.append(legacy)
    state.pending_validator_deposits.append(native)
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.validators[index].pubkey == spec.compute_deposit_pubkey(
        legacy.pubkey, legacy.withdrawal_credentials
    )
    assert state.validators[index].exit_epoch == spec.get_current_epoch(state)
    assert len(state.pending_deposits) == 0
    assert list(state.pending_validator_deposits) == [native]
    assert state.deposit_balance_to_consume == 0


@with_izar_and_later
@spec_state_test
def test_legacy_churn_block_prevents_native_processing(spec, state):
    churn = spec.get_activation_churn_limit(state)
    legacy = legacy_deposit(spec, len(state.validators), churn + 1)
    native = prepare_xmss_deposit(spec, 1, 1)
    state.pending_deposits.append(legacy)
    state.pending_validator_deposits.append(native)
    state.deposit_balance_to_consume = 0

    yield from run_process_pending_deposits(spec, state)

    assert list(state.pending_deposits) == [legacy]
    assert list(state.pending_validator_deposits) == [native]
    assert state.deposit_balance_to_consume == churn


@with_izar_and_later
@spec_state_test
def test_unfinalized_legacy_head_stops_both_queues(spec, state):
    legacy = legacy_deposit(spec, len(state.validators), spec.MIN_DEPOSIT_AMOUNT)
    legacy.slot = spec.compute_start_slot_at_epoch(state.finalized_checkpoint.epoch) + 1
    native = prepare_xmss_deposit(spec, 1, 1)
    native.slot = legacy.slot
    state.pending_deposits.append(legacy)
    state.pending_validator_deposits.append(native)

    yield from run_process_pending_deposits(spec, state)

    assert list(state.pending_deposits) == [legacy]
    assert list(state.pending_validator_deposits) == [native]
    assert state.deposit_balance_to_consume == 0


@with_izar_and_later
@spec_state_test
def test_native_deposit_sees_validator_created_by_legacy_queue(spec, state):
    index = len(state.validators)
    legacy = legacy_deposit(spec, index, spec.MIN_DEPOSIT_AMOUNT)
    native = spec.PendingValidatorDeposit(
        pubkey=spec.compute_deposit_pubkey(legacy.pubkey, legacy.withdrawal_credentials),
        execution_address=b"\x77" * 20,
        amount=spec.MIN_DEPOSIT_AMOUNT,
    )
    state.pending_deposits.append(legacy)
    state.pending_validator_deposits.append(native)

    yield from run_process_pending_deposits(spec, state)

    # The legacy entry created an exited validator. The native top-up therefore waits.
    assert len(state.validators) == index + 1
    assert state.validators[index].exit_epoch == spec.get_current_epoch(state)
    assert state.validators[index].execution_address == legacy.withdrawal_credentials[12:]
    assert state.balances[index] == legacy.amount
    assert len(state.pending_deposits) == 0
    assert list(state.pending_validator_deposits) == [native]


@with_izar_and_later
@spec_state_test
def test_legacy_new_validator_consumes_churn(spec, state):
    """
    A new validator from the legacy queue consumes churn, so the top-up of the
    whole churn behind it waits.
    """
    index = len(state.validators)
    churn = spec.get_activation_churn_limit(state)
    top_up = legacy_deposit(spec, 0, churn)
    top_up.pubkey = spec.XMSS_DEPOSIT_PREFIX + state.validators[0].pubkey
    legacy = legacy_deposit(spec, index, spec.EFFECTIVE_BALANCE_INCREMENT)
    state.pending_deposits = spec.PendingDeposits.of(legacy, top_up)
    pre_balance = state.balances[0]

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.balances[0] == pre_balance
    assert list(state.pending_deposits) == [top_up]
    assert state.deposit_balance_to_consume == churn - spec.EFFECTIVE_BALANCE_INCREMENT


@with_izar_and_later
@spec_state_test
def test_legacy_queue_keeps_deposit_limit(spec, state):
    """
    An epoch processes at most `MAX_PENDING_DEPOSITS_PER_EPOCH` deposits of the
    legacy queue, and none of the other queue.
    """
    index = len(state.validators)
    limit = spec.MAX_PENDING_DEPOSITS_PER_EPOCH
    deposits = [legacy_deposit(spec, index + i, spec.MIN_DEPOSIT_AMOUNT) for i in range(limit + 1)]
    native = prepare_xmss_deposit(spec, index + limit + 1, 32)
    state.pending_deposits = spec.PendingDeposits.of(*deposits)
    state.pending_validator_deposits.append(native)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + limit
    assert list(state.pending_deposits) == deposits[limit:]
    assert list(state.pending_validator_deposits) == [native]


@with_izar_and_later
@spec_state_test
def test_legacy_queue_drops_churn_saved_for_postponed_top_up(spec, state):
    """
    Churn saved up for a large legacy top-up is dropped once its validator
    exits. The deposits behind it use at most the churn of one epoch on top of
    what was applied before it.
    """
    index = len(state.validators)
    churn = spec.get_activation_churn_limit(state)
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    state.deposit_balance_to_consume = 5 * churn
    top_up = legacy_deposit(spec, 0, 6 * churn)
    top_up.pubkey = spec.XMSS_DEPOSIT_PREFIX + state.validators[0].pubkey
    state.validators[0].exit_epoch = spec.get_current_epoch(state) + 5
    blocked = legacy_deposit(spec, index + 2, unit)
    state.pending_deposits = spec.PendingDeposits.of(
        legacy_deposit(spec, index, unit),
        top_up,
        legacy_deposit(spec, index + 1, churn),
        blocked,
    )

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 2
    assert list(state.pending_deposits) == [blocked]
    assert [deposit.amount for deposit in state.pending_validator_deposits] == [6 * churn]
    assert state.deposit_balance_to_consume == 0
