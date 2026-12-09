from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.reserve import (
    get_attester_activation_epoch,
    get_attester_exit_epoch,
    move_to_reserve,
    prepare_xmss_deposit,
    set_fork_in_past,
)


def run_process_pending_deposits(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")


def run_registry_updates_after_deposits(spec, state):
    """
    Apply the pending deposits, then run the next registry update, which
    exits the new validators that did not register and runs the seat update.
    """
    spec.process_pending_deposits(state)
    yield from run_epoch_processing_with(spec, state, "process_registry_updates")


@with_phases([PQ])
@spec_state_test
def test_new_validator_deposit_exited_at_registry_update(spec, state):
    """
    A pending deposit that creates a validator after the fork creates one that
    does not register, so the next registry update exits it and the validator
    sweep refunds it. It has no XMSS key and is never in the reserve.
    """
    index = len(state.validators)
    amount = spec.MIN_ACTIVATION_BALANCE
    deposit = prepare_pending_deposit(spec, index, amount, signed=True)
    state.pending_deposits.append(deposit)

    yield from run_registry_updates_after_deposits(spec, state)

    assert len(state.validators) == index + 1
    validator = state.validators[index]
    assert validator.pubkey == pubkeys[index]
    assert validator.withdrawal_credentials == deposit.withdrawal_credentials
    # It can never take a seat, so it is exited without exit churn and the
    # validator sweep refunds it
    current_epoch = spec.get_current_epoch(state)
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.exit_epoch == current_epoch
    assert validator.withdrawable_epoch == (
        current_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    for epoch in (current_epoch, current_epoch + 1):
        assert not spec.is_reserve_validator(state, index, epoch)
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


@with_phases([PQ])
@spec_state_test
def test_repeat_deposit_to_new_unregistered_validator_is_top_up(spec, state):
    """
    A new validator that does not register is exited only at the next registry
    update, so a second deposit for it in the same epoch is a top-up, charged
    to the deposit churn, and the sweep refunds both once it is exited.
    """
    index = len(state.validators)
    amount = spec.MIN_ACTIVATION_BALANCE
    deposit = prepare_pending_deposit(spec, index, amount, signed=True)
    state.pending_deposits.append(deposit)
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert state.balances[index] == 2 * amount
    assert state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH
    assert len(state.pending_deposits) == 0


# New validators named by an XMSS public key, and top-ups to the reserve

CAP = 60


def setup_replacement(spec, state, smallest=5, smallest_eth=31):
    """
    The fork some epochs ago and a full active set, in which ``smallest`` has
    the smallest effective balance. The registered validators of the reserve
    hold less than the activation balance, so that the seat update earlier in
    the same epoch processing leaves the attesting set alone.
    """
    set_fork_in_past(spec, state)
    for index in (1, 2, 3, 4):
        move_to_reserve(spec, state, index)
        state.validators[index].effective_balance = 24 * spec.EFFECTIVE_BALANCE_INCREMENT
        state.balances[index] = 24 * spec.EFFECTIVE_BALANCE_INCREMENT
    state.validators[smallest].effective_balance = smallest_eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[smallest] = smallest_eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.deposit_balance_to_consume = 2048 * spec.EFFECTIVE_BALANCE_INCREMENT


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_xmss_deposit_registers_entrant(spec, state):
    """
    A new validator named by an unregistered XMSS public key, with at least
    the activation balance, is only registered: it takes no seat and replaces
    nobody until its eligibility epoch, which the next registry update sets as
    before the upgrade, is finalized, and it is not in the reserve meanwhile.
    """
    setup_replacement(spec, state)
    index = len(state.validators)
    state.pending_deposits.append(prepare_xmss_deposit(spec, index, 64))
    pre_registrations = len(state.validator_pq_registrations)
    pre_earliest = state.earliest_consolidation_epoch

    yield from run_process_pending_deposits(spec, state)

    current_epoch = spec.get_current_epoch(state)
    entrant = state.validators[index]
    assert entrant.effective_balance == 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    assert entrant.activation_eligibility_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.withdrawable_epoch == spec.FAR_FUTURE_EPOCH
    # Its key and VRF root are registered
    assert len(state.validator_pq_registrations) == pre_registrations + 1
    assert spec.get_validator_xmss_pubkey(state, index) == xmss_pubkeys[index]
    assert spec.get_validator_vrf_root(state, index) == get_vrf_root(index)
    # No seat, no churn booked, and nobody replaced yet
    assert state.earliest_consolidation_epoch == pre_earliest
    assert all(
        record.attester_exit_epoch == spec.FAR_FUTURE_EPOCH for record in state.attester_records
    )
    assert index not in spec.get_attester_indices(state)
    for epoch in (current_epoch, current_epoch + 1, current_epoch + 2):
        assert not spec.is_active_validator(entrant, epoch)
        assert not spec.is_reserve_validator(state, index, epoch)
    # It becomes a seat candidate once its eligibility epoch is finalized
    assert not spec.is_seat_candidate(state, index)
    finalized = state.copy()
    finalized.validators[index].activation_eligibility_epoch = current_epoch + 1
    finalized.finalized_checkpoint.epoch = current_epoch + 1
    assert spec.is_seat_candidate(finalized, index)


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_xmss_deposit_registered_key_exited(spec, state):
    """
    A new validator named by an XMSS public key that is already registered is
    not registered again, so the next registry update exits it.
    """
    setup_replacement(spec, state)
    index = len(state.validators)
    # The XMSS public key that validator 0 registered
    state.pending_deposits.append(prepare_xmss_deposit(spec, 0, 64))
    pre_registrations = len(state.validator_pq_registrations)
    pre_earliest = state.earliest_consolidation_epoch

    yield from run_registry_updates_after_deposits(spec, state)

    current_epoch = spec.get_current_epoch(state)
    entrant = state.validators[index]
    assert entrant.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.exit_epoch == current_epoch
    assert entrant.withdrawable_epoch == (
        current_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert len(state.validator_pq_registrations) == pre_registrations
    assert state.earliest_consolidation_epoch == pre_earliest
    assert get_attester_exit_epoch(spec, state, 5) == spec.FAR_FUTURE_EPOCH
    assert not spec.is_seat_candidate(state, index)


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_top_up_to_refill_candidate_replaces_smallest(spec, state):
    """
    A top-up to a registered validator of the reserve does not raise its
    effective balance, but the next seat update ranks it by the effective
    balance its balance gives, so it replaces the smallest attesting validator.
    """
    setup_replacement(spec, state)
    # 1 is a registered validator of the reserve, whose effective balance after
    # the top-up is larger than that of 5
    assert spec.is_refill_candidate(state, 1)
    state.pending_deposits.append(
        prepare_pending_deposit(spec, 1, 32 * spec.EFFECTIVE_BALANCE_INCREMENT)
    )

    yield from run_registry_updates_after_deposits(spec, state)

    activation_epoch = get_attester_activation_epoch(spec, state, 1)
    assert spec.get_current_epoch(state) < activation_epoch < spec.FAR_FUTURE_EPOCH
    assert get_attester_exit_epoch(spec, state, 5) == activation_epoch


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_top_up_to_refill_candidate_frozen_below_smallest(spec, state):
    """
    A top-up that does not make a validator of the reserve enter is credited,
    but its effective balance does not grow, so the sweep withdraws it.
    """
    setup_replacement(spec, state, smallest=63, smallest_eth=32)
    # Its effective balance would be 32 ETH, not more than the smallest
    state.pending_deposits.append(
        prepare_pending_deposit(spec, 1, 8 * spec.EFFECTIVE_BALANCE_INCREMENT)
    )
    pre_effective_balance = state.validators[1].effective_balance
    assert pre_effective_balance == 24 * spec.EFFECTIVE_BALANCE_INCREMENT

    yield from run_process_pending_deposits(spec, state)

    assert 1 not in spec.get_attester_indices(state)
    # Credited, on top of its reserve reward for the previous epoch
    assert state.balances[1] >= pre_effective_balance + 8 * spec.EFFECTIVE_BALANCE_INCREMENT
    spec.process_effective_balance_updates(state)
    assert state.validators[1].effective_balance == pre_effective_balance
    # The sweep withdraws the balance above its effective balance
    state.next_withdrawal_validator_index = 1
    withdrawals, _, _ = spec.get_validators_sweep_withdrawals(state, spec.WithdrawalIndex(0), [])
    assert withdrawals[0].validator_index == 1
    assert withdrawals[0].amount == state.balances[1] - pre_effective_balance


@with_phases([PQ])
@with_presets([MINIMAL], reason="a refill needs consolidation churn above 32 ETH")
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_split_top_ups_to_refill_candidate_book_final_balance(spec, state):
    """
    Two top-ups to one refill candidate, the first already enough to replace the
    smallest attesting validator. The seat update runs once, on the final
    balance, so the churn booked is the same as for one top-up of the sum.
    """
    setup_replacement(spec, state)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    for _ in range(2):
        state.pending_deposits.append(prepare_pending_deposit(spec, 1, 8 * increment))
    expected = state.copy()
    expected_epoch = spec.compute_consolidation_epoch_and_update_churn(expected, 40 * increment)

    yield from run_registry_updates_after_deposits(spec, state)

    assert get_attester_activation_epoch(spec, state, 1) == expected_epoch
    assert get_attester_exit_epoch(spec, state, 5) == expected_epoch
    assert state.consolidation_balance_to_consume == expected.consolidation_balance_to_consume
