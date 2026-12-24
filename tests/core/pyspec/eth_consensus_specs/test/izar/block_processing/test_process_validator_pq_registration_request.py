from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    ADDRESS,
    exit_unregistered_validator,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch

# A registration window that closes two epochs after the upgrade
SHORT_WINDOW = {"UNREGISTERED_WITHDRAWABILITY_DELAY": 2}


def prepare_registration_request(spec, validator_index, key_index=None, sweep_threshold=0):
    """
    A registration request for the validator at ``validator_index``, naming its
    BLS public key and registering the XMSS public key and VRF root at
    ``key_index``.
    """
    if key_index is None:
        key_index = validator_index
    return spec.ValidatorPQRegistrationRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[validator_index],
        pq_data=xmss_pubkeys[key_index] + get_vrf_root(key_index),
        sweep_threshold=sweep_threshold,
    )


def run_validator_pq_registration_request_processing(spec, state, request, valid=True):
    """
    Run ``process_validator_pq_registration_request``, yielding:
      - pre-state ('pre')
      - validator_pq_registration_request ('validator_pq_registration_request')
      - post-state ('post').

    The function never raises. If ``valid`` is False, expect the request to be
    ignored without changing the state.
    """
    pre_state = state.copy()

    yield "pre", state
    yield "validator_pq_registration_request", request

    spec.process_validator_pq_registration_request(state, request)

    yield "post", state

    if not valid:
        assert state == pre_state


def assert_registered(spec, state, validator_index, key_index):
    validator = state.validators[validator_index]
    assert validator.pubkey == xmss_pubkeys[key_index]
    assert validator.vrf_root == get_vrf_root(key_index)
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.withdrawable_epoch == spec.FAR_FUTURE_EPOCH


@with_izar_and_later
@spec_state_test
def test_registration_queues_validator_for_activation(spec, state):
    """
    A validator that the upgrade exited for having no registration takes the
    registered key and VRF root, and enters the activation queue, eligible from
    the epoch after its registration.
    """
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    request = prepare_registration_request(spec, validator_index)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert_registered(spec, state, validator_index, validator_index)
    validator = state.validators[validator_index]
    current_epoch = spec.get_current_epoch(state)
    assert validator.activation_eligibility_epoch == current_epoch + 1
    assert not spec.is_active_validator(validator, current_epoch)


@with_izar_and_later
@spec_state_test
def test_registration_of_pending_validator_requeues_it(spec, state):
    """
    A validator that was in the activation queue when the upgrade exited it is
    eligible again only from the epoch after its registration, even if its
    earlier eligibility epoch is finalized.
    """
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    validator = state.validators[validator_index]
    validator.activation_epoch = spec.FAR_FUTURE_EPOCH
    assert validator.activation_eligibility_epoch <= state.finalized_checkpoint.epoch
    request = prepare_registration_request(spec, validator_index)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert_registered(spec, state, validator_index, validator_index)
    validator = state.validators[validator_index]
    assert validator.activation_eligibility_epoch == spec.get_current_epoch(state) + 1


@with_izar_and_later
@spec_state_test
def test_registration_of_validator_not_yet_eligible_keeps_it_out_of_queue(spec, state):
    """
    A validator that was not yet eligible for the activation queue when the
    upgrade exited it is still not eligible after its registration.
    """
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    validator = state.validators[validator_index]
    validator.activation_epoch = spec.FAR_FUTURE_EPOCH
    validator.activation_eligibility_epoch = spec.FAR_FUTURE_EPOCH
    request = prepare_registration_request(spec, validator_index)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert_registered(spec, state, validator_index, validator_index)
    validator = state.validators[validator_index]
    assert validator.activation_eligibility_epoch == spec.FAR_FUTURE_EPOCH


@with_izar_and_later
@spec_configured_state_test(SHORT_WINDOW, activate_at_genesis=True)
def test_registration_in_last_epoch_of_window(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    next_epoch(spec, state)
    deadline = spec.config.IZAR_FORK_EPOCH + spec.config.UNREGISTERED_WITHDRAWABILITY_DELAY
    assert spec.get_current_epoch(state) == deadline - 1
    request = prepare_registration_request(spec, validator_index)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert_registered(spec, state, validator_index, validator_index)


@with_izar_and_later
@spec_configured_state_test(SHORT_WINDOW, activate_at_genesis=True)
def test_registration_after_window_ignored(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    next_epoch(spec, state)
    next_epoch(spec, state)
    deadline = spec.config.IZAR_FORK_EPOCH + spec.config.UNREGISTERED_WITHDRAWABILITY_DELAY
    assert spec.get_current_epoch(state) == deadline
    request = prepare_registration_request(spec, validator_index)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_validator_with_other_withdrawable_epoch_ignored(spec, state):
    """
    A validator that is withdrawable at another epoch than the end of the
    window, such as one whose later withdrawal date the upgrade kept, cannot
    register.
    """
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    state.validators[validator_index].withdrawable_epoch += 1
    request = prepare_registration_request(spec, validator_index)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_validator_with_other_exit_epoch_ignored(spec, state):
    """
    A validator that exited at another epoch than the upgrade epoch, such as
    one that had already exited before the upgrade, cannot register.
    """
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    state.validators[validator_index].exit_epoch += 1
    request = prepare_registration_request(spec, validator_index)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_validator_created_by_deposit_ignored(spec, state):
    """
    A validator created after the upgrade by a pending deposit holds a key
    derived from the deposit rather than its legacy key, so a request naming
    the BLS public key of the deposit matches no validator, even when its exit
    and withdrawable epochs are those of a validator the upgrade exited.
    """
    validator_index = len(state.validators)
    deposit = prepare_pending_deposit(spec, validator_index, spec.MIN_ACTIVATION_BALANCE)
    deposit.pubkey = pubkeys[validator_index]
    spec.apply_pending_deposit(state, deposit)
    validator = state.validators[validator_index]
    assert validator.exit_epoch == spec.config.IZAR_FORK_EPOCH
    validator.withdrawable_epoch = (
        spec.config.IZAR_FORK_EPOCH + spec.config.UNREGISTERED_WITHDRAWABILITY_DELAY
    )
    request = prepare_registration_request(spec, validator_index, key_index=validator_index + 1)
    request.source_address = validator.execution_address

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_slashed_validator_ignored(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    state.validators[validator_index].slashed = True
    request = prepare_registration_request(spec, validator_index)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_registered_validator_ignored(spec, state):
    """
    A validator that registered before the upgrade holds its XMSS public key,
    so a request naming its BLS public key matches no validator.
    """
    validator_index = 3
    state.validators[validator_index].execution_address = ADDRESS
    request = prepare_registration_request(spec, validator_index, key_index=len(state.validators))

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_from_other_address_ignored(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    request = prepare_registration_request(spec, validator_index)
    request.source_address = b"\x33" * 20

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_public_key_in_use_ignored(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    request = prepare_registration_request(spec, validator_index, key_index=0)
    assert state.validators[0].pubkey == xmss_pubkeys[0]

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_consolidation_request_ignored(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    request = prepare_registration_request(spec, validator_index)
    request.pq_data = b"\x00" * 32 + pubkeys[0]

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_sets_requested_sweep_threshold(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    request = prepare_registration_request(spec, validator_index, sweep_threshold=64)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    validator = state.validators[validator_index]
    assert validator.max_effective_balance == 64 * spec.EFFECTIVE_BALANCE_INCREMENT


@with_izar_and_later
@spec_state_test
def test_registration_with_out_of_range_sweep_threshold_keeps_it(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    pre_max_effective_balance = state.validators[validator_index].max_effective_balance
    request = prepare_registration_request(spec, validator_index, sweep_threshold=31)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    validator = state.validators[validator_index]
    assert validator.max_effective_balance == pre_max_effective_balance


@with_izar_and_later
@spec_state_test
def test_registration_raises_sweep_threshold_to_effective_balance(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    validator = state.validators[validator_index]
    validator.max_effective_balance = 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    validator.effective_balance = 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[validator_index] = 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    request = prepare_registration_request(spec, validator_index, sweep_threshold=48)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    validator = state.validators[validator_index]
    assert validator.max_effective_balance == 64 * spec.EFFECTIVE_BALANCE_INCREMENT
