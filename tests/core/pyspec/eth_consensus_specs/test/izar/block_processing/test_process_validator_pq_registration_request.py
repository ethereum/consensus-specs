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
from eth_consensus_specs.test.helpers.izar.pq_registrations import (
    prepare_validator_pq_registration_request,
)
from eth_consensus_specs.test.helpers.keys import pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch

# A registration window that closes two epochs after the upgrade
SHORT_WINDOW = {"UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY": 2}


def run_validator_pq_registration_request_processing(spec, state, request, valid=True):
    """
    Run ``process_validator_pq_registration_request``, yielding:
      - pre-state ('pre')
      - validator_pq_registration_request ('validator_pq_registration_request')
      - post-state ('post').

    The function never raises. If ``valid`` is True, expect the request to be
    stored as a pending registration without changing any validator. If
    ``valid`` is False, expect the request to be ignored without changing the
    state.
    """
    pre_state = state.copy()

    yield "pre", state
    yield "validator_pq_registration_request", request

    spec.process_validator_pq_registration_request(state, request)

    yield "post", state

    if not valid:
        assert state == pre_state
        return

    assert state.validators == pre_state.validators
    pre_registrations = pre_state.pending_validator_pq_registrations
    registrations = state.pending_validator_pq_registrations
    assert len(registrations) == len(pre_registrations) + 1
    registration = registrations[len(registrations) - 1]
    assert pubkeys[registration.validator_index] == request.validator_pubkey
    assert registration.pubkey == request.pq_data[:40]
    assert registration.vrf_root == request.pq_data[40:]
    assert registration.sweep_threshold == request.sweep_threshold
    assert registration.slot == state.slot


@with_izar_and_later
@spec_state_test
def test_registration_stored(spec, state):
    """
    A registration for a validator that the upgrade exited for having no
    registration is stored until it is finalized, without changing the
    validator.
    """
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    request = prepare_validator_pq_registration_request(spec, validator_index, sweep_threshold=64)

    yield from run_validator_pq_registration_request_processing(spec, state, request)


@with_izar_and_later
@spec_configured_state_test(SHORT_WINDOW, activate_at_genesis=True)
def test_registration_in_last_epoch_of_window(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    next_epoch(spec, state)
    deadline = (
        spec.config.IZAR_FORK_EPOCH + spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert spec.get_current_epoch(state) == deadline - 1
    request = prepare_validator_pq_registration_request(spec, validator_index)

    yield from run_validator_pq_registration_request_processing(spec, state, request)


@with_izar_and_later
@spec_configured_state_test(SHORT_WINDOW, activate_at_genesis=True)
def test_registration_after_window_ignored(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    next_epoch(spec, state)
    next_epoch(spec, state)
    deadline = (
        spec.config.IZAR_FORK_EPOCH + spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert spec.get_current_epoch(state) == deadline
    request = prepare_validator_pq_registration_request(spec, validator_index)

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
    request = prepare_validator_pq_registration_request(spec, validator_index)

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
    request = prepare_validator_pq_registration_request(spec, validator_index)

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
        spec.config.IZAR_FORK_EPOCH + spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    request = prepare_validator_pq_registration_request(
        spec, validator_index, key_index=validator_index + 1
    )
    request.source_address = validator.execution_address

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_slashed_validator_ignored(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    state.validators[validator_index].slashed = True
    request = prepare_validator_pq_registration_request(spec, validator_index)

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
    request = prepare_validator_pq_registration_request(
        spec, validator_index, key_index=len(state.validators)
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_from_other_address_ignored(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    request = prepare_validator_pq_registration_request(spec, validator_index)
    request.source_address = b"\x33" * 20

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_public_key_in_use_ignored(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    request = prepare_validator_pq_registration_request(spec, validator_index, key_index=0)
    assert state.validators[0].pubkey == xmss_pubkeys[0]

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_public_key_pending_for_other_validator_ignored(spec, state):
    key_index = len(state.validators)
    exit_unregistered_validator(spec, state, 3)
    first = prepare_validator_pq_registration_request(spec, 3, key_index=key_index)
    spec.process_validator_pq_registration_request(state, first)
    assert len(state.pending_validator_pq_registrations) == 1
    exit_unregistered_validator(spec, state, 4)
    request = prepare_validator_pq_registration_request(spec, 4, key_index=key_index)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_second_registration_of_validator_ignored(spec, state):
    """
    Only the first registration of a validator is stored, so a later one
    cannot replace it before it is finalized.
    """
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    first = prepare_validator_pq_registration_request(spec, validator_index)
    spec.process_validator_pq_registration_request(state, first)
    assert len(state.pending_validator_pq_registrations) == 1
    request = prepare_validator_pq_registration_request(
        spec, validator_index, key_index=len(state.validators)
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_consolidation_request_ignored(spec, state):
    validator_index = 3
    exit_unregistered_validator(spec, state, validator_index)
    request = prepare_validator_pq_registration_request(spec, validator_index)
    request.pq_data = b"\x00" * 32 + pubkeys[0]

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)
