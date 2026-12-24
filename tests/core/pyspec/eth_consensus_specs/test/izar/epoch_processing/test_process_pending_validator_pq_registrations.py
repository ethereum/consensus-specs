from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.izar.attesting_set import exit_unregistered_validator
from eth_consensus_specs.test.helpers.izar.pq_registrations import (
    prepare_validator_pq_registration_request,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch

# A registration window that closes four epochs after the upgrade
SHORT_WINDOW = {"UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY": 4}


def run_process_pending_validator_pq_registrations(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_pending_validator_pq_registrations")


def store_registration(spec, state, validator_index, sweep_threshold=0):
    """
    Exit the validator at ``validator_index`` as the upgrade exits one that did
    not register, and store a registration of its key for it.
    """
    exit_unregistered_validator(spec, state, validator_index)
    request = prepare_validator_pq_registration_request(
        spec, validator_index, sweep_threshold=sweep_threshold
    )
    spec.process_validator_pq_registration_request(state, request)
    registrations = state.pending_validator_pq_registrations
    registration = registrations[len(registrations) - 1]
    assert registration.validator_index == validator_index
    return registration


def finalize_registration(spec, state, registration):
    """
    Mock the finalization of the first checkpoint after ``registration``.
    """
    state.finalized_checkpoint.epoch = spec.compute_epoch_at_slot(registration.slot) + 1
    assert state.finalized_checkpoint.epoch <= spec.get_current_epoch(state)


def store_finalized_registration(spec, state, validator_index, sweep_threshold=0):
    """
    Store a registration for the validator at ``validator_index`` in the epoch
    after genesis, and move on to an epoch in which it is finalized.
    """
    next_epoch(spec, state)
    registration = store_registration(spec, state, validator_index, sweep_threshold)
    next_epoch(spec, state)
    next_epoch(spec, state)
    finalize_registration(spec, state, registration)


def assert_applied(spec, state, validator_index):
    validator = state.validators[validator_index]
    assert validator.pubkey == xmss_pubkeys[validator_index]
    assert validator.vrf_root == get_vrf_root(validator_index)
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.withdrawable_epoch == spec.FAR_FUTURE_EPOCH


def assert_not_applied(spec, state, validator_index):
    validator = state.validators[validator_index]
    assert validator.pubkey != xmss_pubkeys[validator_index]
    assert validator.exit_epoch == spec.config.IZAR_FORK_EPOCH


@with_izar_and_later
@spec_state_test
def test_finalized_registration_applied(spec, state):
    """
    A finalized registration gives the validator the registered key and VRF
    root, and makes it active again after the seed lookahead, not in the
    current epoch.
    """
    validator_index = 3
    store_finalized_registration(spec, state, validator_index)

    yield from run_process_pending_validator_pq_registrations(spec, state)

    assert_applied(spec, state, validator_index)
    assert len(state.pending_validator_pq_registrations) == 0
    validator = state.validators[validator_index]
    current_epoch = spec.get_current_epoch(state)
    activation_epoch = spec.compute_activation_exit_epoch(current_epoch)
    assert validator.activation_epoch == activation_epoch
    assert not spec.is_active_validator(validator, current_epoch)
    assert spec.is_active_validator(validator, activation_epoch)


@with_izar_and_later
@spec_state_test
def test_unfinalized_registration_kept(spec, state):
    next_epoch(spec, state)
    validator_index = 3
    registration = store_registration(spec, state, validator_index)
    finalized_slot = spec.compute_start_slot_at_epoch(state.finalized_checkpoint.epoch)
    assert registration.slot > finalized_slot

    yield from run_process_pending_validator_pq_registrations(spec, state)

    assert_not_applied(spec, state, validator_index)
    assert len(state.pending_validator_pq_registrations) == 1
    assert state.pending_validator_pq_registrations[0] == registration


@with_izar_and_later
@spec_state_test
def test_only_finalized_registrations_applied(spec, state):
    finalized_index = 3
    unfinalized_index = 4
    store_finalized_registration(spec, state, finalized_index)
    registration = store_registration(spec, state, unfinalized_index)
    finalized_slot = spec.compute_start_slot_at_epoch(state.finalized_checkpoint.epoch)
    assert registration.slot > finalized_slot

    yield from run_process_pending_validator_pq_registrations(spec, state)

    assert_applied(spec, state, finalized_index)
    assert_not_applied(spec, state, unfinalized_index)
    assert len(state.pending_validator_pq_registrations) == 1
    assert state.pending_validator_pq_registrations[0] == registration


@with_izar_and_later
@spec_state_test
def test_finalized_registration_of_pending_validator_keeps_it_in_queue(spec, state):
    """
    A validator that was not yet activated when the upgrade exited it stays in
    the activation queue.
    """
    validator_index = 3
    store_finalized_registration(spec, state, validator_index)
    validator = state.validators[validator_index]
    validator.activation_epoch = spec.FAR_FUTURE_EPOCH
    validator.activation_eligibility_epoch = spec.get_current_epoch(state)

    yield from run_process_pending_validator_pq_registrations(spec, state)

    assert_applied(spec, state, validator_index)
    assert state.validators[validator_index].activation_epoch == spec.FAR_FUTURE_EPOCH


@with_izar_and_later
@spec_state_test
def test_finalized_registration_of_slashed_validator_dropped(spec, state):
    validator_index = 3
    store_finalized_registration(spec, state, validator_index)
    state.validators[validator_index].slashed = True

    yield from run_process_pending_validator_pq_registrations(spec, state)

    assert_not_applied(spec, state, validator_index)
    assert len(state.pending_validator_pq_registrations) == 0


@with_izar_and_later
@spec_configured_state_test(SHORT_WINDOW, activate_at_genesis=True)
def test_finalized_registration_applied_in_last_epoch_of_window(spec, state):
    validator_index = 3
    store_finalized_registration(spec, state, validator_index)
    withdrawable_epoch = state.validators[validator_index].withdrawable_epoch
    assert spec.get_current_epoch(state) == withdrawable_epoch - 1

    yield from run_process_pending_validator_pq_registrations(spec, state)

    assert_applied(spec, state, validator_index)


@with_izar_and_later
@spec_configured_state_test(SHORT_WINDOW, activate_at_genesis=True)
def test_registration_dropped_once_validator_withdrawable(spec, state):
    """
    A registration not applied before its validator becomes withdrawable is
    dropped, even if it is finalized, since the validator's balance may
    already have been withdrawn.
    """
    validator_index = 3
    next_epoch(spec, state)
    registration = store_registration(spec, state, validator_index)
    next_epoch(spec, state)
    next_epoch(spec, state)
    next_epoch(spec, state)
    finalize_registration(spec, state, registration)
    withdrawable_epoch = state.validators[validator_index].withdrawable_epoch
    assert spec.get_current_epoch(state) == withdrawable_epoch

    yield from run_process_pending_validator_pq_registrations(spec, state)

    assert_not_applied(spec, state, validator_index)
    assert len(state.pending_validator_pq_registrations) == 0


@with_izar_and_later
@spec_state_test
def test_pending_deposit_to_legacy_pubkey_follows_registration(spec, state):
    """
    A pending deposit that names the legacy public key of a registering
    validator names its registered public key afterwards, and other pending
    deposits are unchanged.
    """
    validator_index = 3
    other_index = 5
    store_finalized_registration(spec, state, validator_index)
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    deposit = prepare_pending_deposit(spec, validator_index, amount)
    deposit.pubkey = spec.XMSS_DEPOSIT_PREFIX + state.validators[validator_index].pubkey
    other_deposit = prepare_pending_deposit(spec, other_index, amount)
    other_deposit.pubkey = spec.XMSS_DEPOSIT_PREFIX + state.validators[other_index].pubkey
    deposit_index = len(state.pending_deposits)
    state.pending_deposits.append(deposit)
    state.pending_deposits.append(other_deposit)

    yield from run_process_pending_validator_pq_registrations(spec, state)

    assert_applied(spec, state, validator_index)
    registered_pubkey = spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[validator_index]
    assert state.pending_deposits[deposit_index].pubkey == registered_pubkey
    assert state.pending_deposits[deposit_index + 1].pubkey == other_deposit.pubkey


@with_izar_and_later
@spec_state_test
def test_registration_sets_requested_sweep_threshold(spec, state):
    validator_index = 3
    store_finalized_registration(spec, state, validator_index, sweep_threshold=64)

    yield from run_process_pending_validator_pq_registrations(spec, state)

    validator = state.validators[validator_index]
    assert validator.max_effective_balance == 64 * spec.EFFECTIVE_BALANCE_INCREMENT


@with_izar_and_later
@spec_state_test
def test_registration_with_out_of_range_sweep_threshold_keeps_it(spec, state):
    validator_index = 3
    pre_max_effective_balance = state.validators[validator_index].max_effective_balance
    store_finalized_registration(spec, state, validator_index, sweep_threshold=31)

    yield from run_process_pending_validator_pq_registrations(spec, state)

    validator = state.validators[validator_index]
    assert validator.max_effective_balance == pre_max_effective_balance


@with_izar_and_later
@spec_state_test
def test_registration_raises_sweep_threshold_to_effective_balance(spec, state):
    validator_index = 3
    validator = state.validators[validator_index]
    validator.max_effective_balance = 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    validator.effective_balance = 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[validator_index] = 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    store_finalized_registration(spec, state, validator_index, sweep_threshold=48)

    yield from run_process_pending_validator_pq_registrations(spec, state)

    validator = state.validators[validator_index]
    assert validator.max_effective_balance == 64 * spec.EFFECTIVE_BALANCE_INCREMENT
