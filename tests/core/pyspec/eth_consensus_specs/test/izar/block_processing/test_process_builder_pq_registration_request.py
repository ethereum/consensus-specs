from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.keys import builder_pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch

# A registration window that closes two epochs after the upgrade
SHORT_WINDOW = {"UNREGISTERED_WITHDRAWABILITY_DELAY": 2}


def exit_unregistered_builder(spec, state, builder_index):
    """
    Leave the builder at ``builder_index`` as the upgrade leaves one that did
    not register: with a legacy key, withdrawable at the end of the
    registration window.
    """
    builder = state.builders[builder_index]
    builder.pubkey = spec.compute_legacy_xmss_pubkey(builder_pubkeys[builder_index])
    builder.withdrawable_epoch = (
        spec.config.IZAR_FORK_EPOCH + spec.config.UNREGISTERED_WITHDRAWABILITY_DELAY
    )


def prepare_registration_request(spec, state, builder_index, key_index):
    """
    A registration request for the builder at ``builder_index``, naming its BLS
    public key and registering the XMSS public key at ``key_index``.
    """
    return spec.BuilderPQRegistrationRequest(
        source_address=state.builders[builder_index].execution_address,
        builder_pubkey=builder_pubkeys[builder_index],
        pq_data=xmss_pubkeys[key_index],
    )


def run_builder_pq_registration_request_processing(spec, state, request, valid=True):
    """
    Run ``process_builder_pq_registration_request``, yielding:
      - pre-state ('pre')
      - builder_pq_registration_request ('builder_pq_registration_request')
      - post-state ('post').

    The function never raises. If ``valid`` is False, expect the request to be
    ignored without changing the state.
    """
    pre_state = state.copy()

    yield "pre", state
    yield "builder_pq_registration_request", request

    spec.process_builder_pq_registration_request(state, request)

    yield "post", state

    if not valid:
        assert state == pre_state


def get_unused_key_index(state):
    return len(state.validators)


@with_izar_and_later
@spec_state_test
def test_registration_makes_builder_active_again(spec, state):
    """
    A builder that the upgrade exited for having no registration takes the
    registered key and is active again at once.
    """
    builder_index = 0
    exit_unregistered_builder(spec, state, builder_index)
    key_index = get_unused_key_index(state)
    request = prepare_registration_request(spec, state, builder_index, key_index)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    builder = state.builders[builder_index]
    assert builder.pubkey == xmss_pubkeys[key_index]
    assert builder.withdrawable_epoch == spec.FAR_FUTURE_EPOCH


@with_izar_and_later
@spec_configured_state_test(SHORT_WINDOW, activate_at_genesis=True)
def test_registration_after_window_ignored(spec, state):
    builder_index = 0
    exit_unregistered_builder(spec, state, builder_index)
    next_epoch(spec, state)
    next_epoch(spec, state)
    deadline = spec.config.IZAR_FORK_EPOCH + spec.config.UNREGISTERED_WITHDRAWABILITY_DELAY
    assert spec.get_current_epoch(state) == deadline
    request = prepare_registration_request(spec, state, builder_index, get_unused_key_index(state))

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_builder_with_other_withdrawable_epoch_ignored(spec, state):
    """
    A builder that is withdrawable at another epoch than the end of the window,
    such as one that initiated an exit before the upgrade, cannot register.
    """
    builder_index = 0
    exit_unregistered_builder(spec, state, builder_index)
    state.builders[builder_index].withdrawable_epoch -= 1
    request = prepare_registration_request(spec, state, builder_index, get_unused_key_index(state))

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_registered_builder_ignored(spec, state):
    """
    A builder that registered before the upgrade holds its XMSS public key, so a
    request naming its BLS public key matches no builder.
    """
    request = prepare_registration_request(spec, state, 0, get_unused_key_index(state))

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_from_other_address_ignored(spec, state):
    builder_index = 0
    exit_unregistered_builder(spec, state, builder_index)
    request = prepare_registration_request(spec, state, builder_index, get_unused_key_index(state))
    request.source_address = b"\x33" * 20

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_public_key_in_use_ignored(spec, state):
    assert len(state.builders) >= 2
    builder_index = 0
    exit_unregistered_builder(spec, state, builder_index)
    request = prepare_registration_request(spec, state, builder_index, get_unused_key_index(state))
    request.pq_data = state.builders[1].pubkey

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)
