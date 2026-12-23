from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_to,
)
from eth_consensus_specs.test.helpers.constants import (
    HEZE,
    IZAR,
)


def prepare_builder_pq_registration_request(
    spec, state, builder_index, pq_data, source_address=None
):
    builder = state.builders[builder_index]
    if source_address is None:
        source_address = builder.execution_address
    return spec.BuilderPQRegistrationRequest(
        source_address=source_address,
        builder_pubkey=builder.pubkey,
        pq_data=pq_data,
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


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__success(spec, state):
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert len(state.builder_pq_registrations) == 1
    assert state.builder_pq_registrations[0].builder_pubkey == state.builders[0].pubkey
    assert state.builder_pq_registrations[0].pq_data == b"\x22" * 40


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__overwrites_registration(spec, state):
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x33" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert len(state.builder_pq_registrations) == 1
    assert state.builder_pq_registrations[0].pq_data == b"\x33" * 40


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__records_slot(spec, state):
    state.slot += 3
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert state.builder_pq_registrations[0].slot == state.slot


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__overwrite_updates_slot(spec, state):
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    state.slot += 3
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x33" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert state.builder_pq_registrations[0].pq_data == b"\x33" * 40
    assert state.builder_pq_registrations[0].slot == state.slot


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__resubmission_keeps_slot(spec, state):
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    registered_slot = state.slot
    state.slot += 3
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)

    assert state.builder_pq_registrations[0].slot == registered_slot


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__registrations_for_two_builders(spec, state):
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 1, b"\x22" * 40)
    )
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x33" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert [registration.builder_pubkey for registration in state.builder_pq_registrations] == [
        state.builders[1].pubkey,
        state.builders[0].pubkey,
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__unknown_pubkey(spec, state):
    request = spec.BuilderPQRegistrationRequest(
        source_address=state.builders[0].execution_address,
        builder_pubkey=state.validators[0].pubkey,
        pq_data=b"\x22" * 40,
    )
    assert request.builder_pubkey not in [builder.pubkey for builder in state.builders]

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__wrong_source_address(spec, state):
    request = prepare_builder_pq_registration_request(
        spec, state, 0, b"\x22" * 40, source_address=b"\x99" * 20
    )

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__pq_data_already_registered(spec, state):
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    request = prepare_builder_pq_registration_request(spec, state, 1, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__pq_data_registered_by_validator(spec, state):
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(validator_index=0, pq_data=b"\x22" * 40 + b"\x33" * 40)
    )
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert len(state.builder_pq_registrations) == 1


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__builder_shares_validator_pubkey(spec, state):
    state.builders[0].pubkey = state.validators[0].pubkey
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(validator_index=0, pq_data=b"\x22" * 80)
    )
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x33" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert len(state.builder_pq_registrations) == 1
    assert state.builder_pq_registrations[0].builder_pubkey == state.validators[0].pubkey


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__exited_builder(spec, state):
    spec.initiate_builder_exit(state, 0)
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__overwritten_pq_data_can_be_registered(
    spec, state
):
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x33" * 40)
    )
    request = prepare_builder_pq_registration_request(spec, state, 1, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.builder_pubkey, registration.pq_data)
        for registration in state.builder_pq_registrations
    ] == [
        (state.builders[0].pubkey, b"\x33" * 40),
        (state.builders[1].pubkey, b"\x22" * 40),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__zero_prefix_pq_data(spec, state):
    # Unlike a validator request, a builder request is never a consolidation
    pq_data = b"\x00" * 32 + b"\x11" * 8
    request = prepare_builder_pq_registration_request(spec, state, 0, pq_data)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.builder_pubkey, registration.pq_data)
        for registration in state.builder_pq_registrations
    ] == [(state.builders[0].pubkey, pq_data)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_builder_pq_registration_request__pq_data_already_registered_keeps_existing(
    spec, state
):
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 1, b"\x33" * 40)
    )
    request = prepare_builder_pq_registration_request(spec, state, 1, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)

    assert [
        (registration.builder_pubkey, registration.pq_data)
        for registration in state.builder_pq_registrations
    ] == [
        (state.builders[0].pubkey, b"\x22" * 40),
        (state.builders[1].pubkey, b"\x33" * 40),
    ]
