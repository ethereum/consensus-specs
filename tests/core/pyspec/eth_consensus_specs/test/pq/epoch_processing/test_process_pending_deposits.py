from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.reserve import move_to_reserve, set_fork_in_past


def run_process_pending_deposits(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")


@with_phases([PQ])
@spec_state_test
def test_new_validator_deposit_exited_at_once(spec, state):
    """
    A pending deposit that creates a validator after the fork creates one that
    is exited at once, so the validator sweep refunds it. It has no XMSS key
    and is not in the reserve.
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
        assert not spec.is_reserve_validator(validator, epoch)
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


# Replacement of the smallest active validator

CAP = 60
ADDRESS = b"\x22" * 20


def prepare_xmss_deposit(spec, state, key_index, eth, compounding=True):
    """
    A pending deposit for a new validator named by ``XMSS_DEPOSIT_PREFIX`` and
    the XMSS public key at ``key_index``, with its VRF root in the first 32
    bytes of the signature field.
    """
    prefix = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX if compounding else spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX
    )
    return spec.PendingDeposit(
        pubkey=spec.BLSPubkey(spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[key_index]),
        withdrawal_credentials=prefix + b"\x00" * 11 + ADDRESS,
        amount=eth * spec.EFFECTIVE_BALANCE_INCREMENT,
        signature=spec.BLSSignature(get_vrf_root(key_index) + b"\x00" * 64),
        slot=spec.GENESIS_SLOT,
    )


def setup_replacement(spec, state, smallest=5, smallest_eth=31):
    """
    The fork some epochs ago and a full active set, in which ``smallest`` has
    the smallest effective balance.
    """
    set_fork_in_past(spec, state)
    for index in (1, 2, 3, 4):
        move_to_reserve(spec, state, index)
    state.validators[smallest].effective_balance = smallest_eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[smallest] = smallest_eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.deposit_balance_to_consume = 2048 * spec.EFFECTIVE_BALANCE_INCREMENT


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_xmss_deposit_replaces_smallest_active_validator(spec, state):
    setup_replacement(spec, state)
    index = len(state.validators)
    state.pending_deposits.append(prepare_xmss_deposit(spec, state, index, 64))
    pre_registrations = len(state.validator_pq_registrations)

    yield from run_process_pending_deposits(spec, state)

    current_epoch = spec.get_current_epoch(state)
    entrant = state.validators[index]
    replaced = state.validators[5]
    activation_epoch = entrant.activation_epoch
    assert current_epoch < activation_epoch < spec.FAR_FUTURE_EPOCH
    # Booked on consolidation churn for its whole effective balance
    assert state.earliest_consolidation_epoch == activation_epoch
    assert entrant.effective_balance == 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    # Its key and VRF root are registered
    assert len(state.validator_pq_registrations) == pre_registrations + 1
    assert spec.get_validator_xmss_pubkey(state, index) == xmss_pubkeys[index]
    assert spec.get_validator_vrf_root(state, index) == get_vrf_root(index)
    # The replaced validator leaves the active set when the entrant joins it
    assert spec.is_replaced_validator(replaced)
    assert replaced.activation_eligibility_epoch == activation_epoch
    for epoch in (current_epoch, activation_epoch - 1):
        assert spec.is_active_validator(replaced, epoch)
        assert not spec.is_reserve_validator(replaced, epoch)
        assert not spec.is_active_validator(entrant, epoch)
        assert not spec.is_reserve_validator(entrant, epoch)
    assert not spec.is_active_validator(replaced, activation_epoch)
    assert spec.is_reserve_validator(replaced, activation_epoch)
    assert spec.is_active_validator(entrant, activation_epoch)
    # The entrant holds the seat from now on, and the active set stays at the cap
    assert spec.has_seat_validator(entrant, current_epoch)
    assert not spec.has_seat_validator(replaced, current_epoch)
    assert len(spec.get_active_validator_indices(state, activation_epoch)) == CAP


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_xmss_deposit_equal_to_smallest_exited(spec, state):
    """
    An entrant must hold strictly more than the validator it replaces, so that
    booking its effective balance covers both for the weak subjectivity period.
    """
    # All active validators hold 32 ETH, and the highest index would be replaced
    setup_replacement(spec, state, smallest=63, smallest_eth=32)
    index = len(state.validators)
    state.pending_deposits.append(prepare_xmss_deposit(spec, state, index, 32, compounding=False))
    pre_registrations = len(state.validator_pq_registrations)
    pre_earliest = state.earliest_consolidation_epoch

    yield from run_process_pending_deposits(spec, state)

    current_epoch = spec.get_current_epoch(state)
    entrant = state.validators[index]
    assert entrant.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.exit_epoch == current_epoch
    assert len(state.validator_pq_registrations) == pre_registrations
    assert state.earliest_consolidation_epoch == pre_earliest
    assert not spec.is_replaced_validator(state.validators[63])


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_xmss_deposit_registered_key_exited(spec, state):
    setup_replacement(spec, state)
    index = len(state.validators)
    # The XMSS public key that validator 0 registered
    state.pending_deposits.append(prepare_xmss_deposit(spec, state, 0, 64))
    pre_registrations = len(state.validator_pq_registrations)

    yield from run_process_pending_deposits(spec, state)

    assert state.validators[index].exit_epoch == spec.get_current_epoch(state)
    assert len(state.validator_pq_registrations) == pre_registrations
    assert not spec.is_replaced_validator(state.validators[5])


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_top_up_to_refill_candidate_replaces_smallest(spec, state):
    setup_replacement(spec, state)
    # 1 is a registered validator of the reserve, marked at the fork
    assert spec.is_refill_candidate(state, state.validators[1])
    state.pending_deposits.append(
        prepare_pending_deposit(spec, 1, 32 * spec.EFFECTIVE_BALANCE_INCREMENT)
    )

    yield from run_process_pending_deposits(spec, state)

    validator = state.validators[1]
    assert spec.get_current_epoch(state) < validator.activation_epoch < spec.FAR_FUTURE_EPOCH
    assert validator.activation_eligibility_epoch == spec.config.PQ_FORK_EPOCH
    assert state.validators[5].activation_eligibility_epoch == validator.activation_epoch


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
    state.validators[1].effective_balance = 24 * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[1] = 24 * spec.EFFECTIVE_BALANCE_INCREMENT
    # Its effective balance would be 32 ETH, not more than the smallest
    state.pending_deposits.append(
        prepare_pending_deposit(spec, 1, 8 * spec.EFFECTIVE_BALANCE_INCREMENT)
    )
    pre_effective_balance = state.validators[1].effective_balance

    yield from run_process_pending_deposits(spec, state)

    validator = state.validators[1]
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    # Credited, on top of its reserve reward for the previous epoch
    assert state.balances[1] >= pre_effective_balance + 8 * spec.EFFECTIVE_BALANCE_INCREMENT
    assert spec.get_max_effective_balance(validator) == pre_effective_balance
    spec.process_effective_balance_updates(state)
    assert state.validators[1].effective_balance == pre_effective_balance
    assert spec.is_partially_withdrawable_validator(validator, state.balances[1])


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_xmss_deposit_exited_when_every_active_validator_exits(spec, state):
    """
    When every active validator is exiting, none can be replaced, so a new
    validator does not enter even with churn to spare, and is exited at once.
    """
    setup_replacement(spec, state)
    current_epoch = spec.get_current_epoch(state)
    for index in spec.get_active_validator_indices(state, current_epoch):
        state.validators[index].exit_epoch = current_epoch + 10
        state.validators[index].withdrawable_epoch = current_epoch + 20
    assert spec.get_consolidation_churn_limit(state) > spec.MIN_ACTIVATION_BALANCE
    index = len(state.validators)
    state.pending_deposits.append(prepare_xmss_deposit(spec, state, index, 64))
    pre_registrations = len(state.validator_pq_registrations)
    pre_earliest = state.earliest_consolidation_epoch

    yield from run_process_pending_deposits(spec, state)

    entrant = state.validators[index]
    assert entrant.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.exit_epoch == spec.get_current_epoch(state)
    assert len(state.validator_pq_registrations) == pre_registrations
    assert state.earliest_consolidation_epoch == pre_earliest
    assert not any(spec.is_replaced_validator(validator) for validator in state.validators)
