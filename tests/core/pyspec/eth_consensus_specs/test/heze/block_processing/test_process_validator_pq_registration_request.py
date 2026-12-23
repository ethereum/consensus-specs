from eth_consensus_specs.test.context import spec_state_test, with_all_phases_from_to
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.keys import pubkeys


def set_compounding_withdrawal_address(spec, state, validator_index, address):
    state.validators[validator_index].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address
    )


def prepare_validator_pq_registration_request(
    spec, state, validator_index, pq_data, source_address=None, sweep_threshold=32
):
    """
    Prepare a request from the validator with index ``validator_index``. It is
    a consolidation if the first 32 bytes of ``pq_data`` are zero.
    """
    validator = state.validators[validator_index]
    if source_address is None:
        source_address = validator.withdrawal_credentials[12:]
    return spec.ValidatorPQRegistrationRequest(
        source_address=source_address,
        validator_pubkey=validator.pubkey,
        pq_data=pq_data,
        sweep_threshold=sweep_threshold,
    )


def prepare_validator_pq_consolidation_request(
    spec, state, validator_index, target_index, source_address=None, sweep_threshold=0
):
    """
    Prepare a consolidation of the validator with index ``validator_index``
    into the validator with index ``target_index``.
    """
    return prepare_validator_pq_registration_request(
        spec,
        state,
        validator_index,
        b"\x00" * 32 + state.validators[target_index].pubkey,
        source_address=source_address,
        sweep_threshold=sweep_threshold,
    )


def get_validator_pq_registrations(state):
    return [
        (
            registration.validator_index,
            registration.target_index,
            registration.pq_data,
            registration.sweep_threshold,
        )
        for registration in state.validator_pq_registrations
    ]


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


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__success(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [(0, 0, b"\x22" * 80, 32)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_registration(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].pq_data == b"\x33" * 80


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__records_slot(spec, state):
    state.slot += 3
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert state.validator_pq_registrations[0].slot == state.slot


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__overwrite_updates_slot(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    )
    state.slot += 3
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert state.validator_pq_registrations[0].pq_data == b"\x33" * 80
    assert state.validator_pq_registrations[0].slot == state.slot


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__resubmission_updates_slot(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    )
    state.slot += 3
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert state.validator_pq_registrations[0].pq_data == b"\x22" * 80
    assert state.validator_pq_registrations[0].slot == state.slot


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__registrations_for_two_validators(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        1,
        0,
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__exit_initiated_validator(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.initiate_validator_exit(state, 0)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__slashed_validator(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.slash_validator(state, 0)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__unknown_pubkey(spec, state):
    request = spec.ValidatorPQRegistrationRequest(
        source_address=b"\x11" * 20,
        validator_pubkey=pubkeys[len(state.validators)],
        pq_data=b"\x22" * 80,
        sweep_threshold=32,
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__bls_withdrawal_credentials(spec, state):
    state.validators[0].withdrawal_credentials = (
        spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(state.validators[0].pubkey)[1:]
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 80, source_address=b"\x11" * 20
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__bls_credentials_matching_source_address(
    spec, state
):
    # The source address matches, so only the credential prefix check applies
    state.validators[0].withdrawal_credentials = (
        spec.BLS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    assert request.source_address == b"\x11" * 20

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__eth1_withdrawal_credentials(spec, state):
    state.validators[0].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].validator_index == 0
    assert state.validator_pq_registrations[0].pq_data == b"\x22" * 80


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__wrong_source_address(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 80, source_address=b"\x44" * 20
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__pq_data_already_registered(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    )
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__overwritten_pq_data_can_be_registered(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
    )
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.validator_index, registration.pq_data)
        for registration in state.validator_pq_registrations
    ] == [
        (0, b"\x33" * 80),
        (1, b"\x22" * 80),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__first_part_already_registered(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    )
    # Same first part, different second part
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 40 + b"\x33" * 40)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_second_part(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    )
    # Same first part, different second part
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 40 + b"\x33" * 40)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].pq_data == b"\x22" * 40 + b"\x33" * 40


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__second_part_already_registered(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 40 + b"\x55" * 40),
    )
    # Different first part, same second part
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 40 + b"\x55" * 40)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.validator_index, registration.pq_data)
        for registration in state.validator_pq_registrations
    ] == [
        (0, b"\x22" * 40 + b"\x55" * 40),
        (1, b"\x33" * 40 + b"\x55" * 40),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__builder_pubkey(spec, state):
    builder = state.builders[0]
    assert builder.pubkey not in [validator.pubkey for validator in state.validators]
    request = spec.ValidatorPQRegistrationRequest(
        source_address=builder.execution_address,
        validator_pubkey=builder.pubkey,
        pq_data=b"\x22" * 80,
        sweep_threshold=32,
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__pq_data_registered_by_builder(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    state.builder_pq_registrations.append(
        spec.BuilderPQRegistration(builder_pubkey=state.builders[0].pubkey, pq_data=b"\x22" * 40)
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 40 + b"\x33" * 40)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__zero_sweep_threshold(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 80, sweep_threshold=0
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [(0, 0, b"\x22" * 80, 0)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__max_sweep_threshold(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 80, sweep_threshold=2**16 - 1
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [(0, 0, b"\x22" * 80, 2**16 - 1)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_sweep_threshold(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    )
    # Same PQ data, different sweep threshold
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 80, sweep_threshold=64
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [(0, 0, b"\x22" * 80, 64)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__pending_consolidation_target(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    state.pending_consolidations.append(spec.PendingConsolidation(source_index=1, target_index=0))
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [(0, 0, b"\x22" * 80, 32)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__first_part_differs_only_in_last_byte(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(
            spec, state, 0, b"\x22" * 39 + b"\x01" + b"\x55" * 40
        ),
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 1, b"\x22" * 39 + b"\x02" + b"\x55" * 40
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.validator_index, registration.pq_data)
        for registration in state.validator_pq_registrations
    ] == [
        (0, b"\x22" * 39 + b"\x01" + b"\x55" * 40),
        (1, b"\x22" * 39 + b"\x02" + b"\x55" * 40),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__builder_withdrawal_prefix(spec, state):
    # A validator deposit with builder credentials adds a validator that keeps them
    state.validators[0].withdrawal_credentials = (
        spec.BUILDER_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    assert request.source_address == b"\x11" * 20

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x22" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_shared_target(spec, state):
    for validator_index in (0, 1, 2):
        set_compounding_withdrawal_address(spec, state, validator_index, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 0, 2),
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 1, 2)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (2, 2, b"\x22" * 80, 32),
        (0, 2, b"\x00" * 80, 0),
        (1, 2, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_different_withdrawal_addresses(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x22" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_eth1_withdrawal_credentials(
    spec, state
):
    state.validators[0].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x22" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_target_withdrawal_address(
    spec, state
):
    # The request comes from the withdrawal address of the target
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(
        spec, state, 0, 1, source_address=b"\x44" * 20
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_unknown_target(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = spec.ValidatorPQRegistrationRequest(
        source_address=b"\x11" * 20,
        validator_pubkey=state.validators[0].pubkey,
        pq_data=b"\x00" * 32 + pubkeys[len(state.validators)],
        sweep_threshold=0,
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_unregistered_target(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_target_initiated_exit(
    spec, state
):
    # Initiating an exit makes the target ineligible even though it remains registered
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    spec.initiate_validator_exit(state, 1)
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__inactive_validator(spec, state):
    # A validator that is not active yet can register for itself
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    state.validators[0].activation_epoch = spec.FAR_FUTURE_EPOCH
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [(0, 0, b"\x22" * 80, 32)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_inactive_target(spec, state):
    # The target has registered for itself, but it is not active yet
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    state.validators[1].activation_epoch = spec.FAR_FUTURE_EPOCH
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_target_activating(spec, state):
    # The target is active from the next epoch
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    state.validators[1].activation_epoch = spec.get_current_epoch(state) + 1
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_inactive_source(spec, state):
    # Only the target has to be active
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    state.validators[0].activation_epoch = spec.FAR_FUTURE_EPOCH
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x22" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__zero_pq_data(spec, state):
    # A consolidation into the public key of 48 zero bytes, which is unknown
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x00" * 80, sweep_threshold=0
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__zero_first_31_bytes(spec, state):
    # A registration, even though its last 48 bytes are a public key
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    pq_data = b"\x00" * 31 + b"\x01" + state.validators[1].pubkey
    request = prepare_validator_pq_registration_request(spec, state, 0, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x22" * 80, 32),
        (0, 0, pq_data, 32),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_into_itself(spec, state):
    # The validator keeps the registration it has for itself
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 0)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_sweep_threshold_of_target(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1, sweep_threshold=32)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_nonzero_sweep_threshold(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1, sweep_threshold=64)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_target_consolidating(spec, state):
    # The target has registered a consolidation, so it cannot be a target
    for validator_index in (0, 1, 2):
        set_compounding_withdrawal_address(spec, state, validator_index, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 1, 2),
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_loop(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 0, 1),
    )
    # The target has registered a consolidation into the source
    request = prepare_validator_pq_consolidation_request(spec, state, 1, 0)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_of_pending_consolidation_target(
    spec, state
):
    # The source is the target of a pending consolidation
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    state.pending_consolidations.append(spec.PendingConsolidation(source_index=2, target_index=0))
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x22" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_into_pending_consolidation_target(
    spec, state
):
    # The target is also the target of a pending consolidation
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    state.pending_consolidations.append(spec.PendingConsolidation(source_index=2, target_index=1))
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x22" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_registration_with_consolidation(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (0, 1, b"\x00" * 80, 0),
        (1, 1, b"\x22" * 80, 32),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_consolidation_with_registration(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x44" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 0, 1),
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (0, 0, b"\x33" * 80, 32),
        (1, 1, b"\x22" * 80, 32),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_consolidation_target(spec, state):
    for validator_index in (0, 1, 2):
        set_compounding_withdrawal_address(spec, state, validator_index, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x44" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x33" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 0, 1),
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 2)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (0, 2, b"\x00" * 80, 0),
        (1, 1, b"\x22" * 80, 32),
        (2, 2, b"\x33" * 80, 32),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_target_registers_consolidation(
    spec, state
):
    # The consolidation into the validator is kept when it registers its own
    for validator_index in (0, 1, 2):
        set_compounding_withdrawal_address(spec, state, validator_index, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x33" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 0, 1),
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 1, 2)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 2, b"\x00" * 80, 0),
        (2, 2, b"\x33" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_target_changes_pq_data(
    spec, state
):
    # The consolidation into the validator is kept when it changes its PQ data
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 0, 1),
    )
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 80)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x33" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_target_changes_sweep_threshold(
    spec, state
):
    # The consolidation into the validator is kept when it changes its sweep
    # threshold
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 0, 1),
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 1, b"\x22" * 80, sweep_threshold=64
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x22" * 80, 64),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_into_target_of_kept_consolidation(
    spec, state
):
    # The target has registered a consolidation, and the consolidation into it is kept
    for validator_index in (0, 1, 2, 3):
        set_compounding_withdrawal_address(spec, state, validator_index, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x33" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 0, 1),
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 1, 2),
    )
    assert get_validator_pq_registrations(state) == [
        (1, 2, b"\x00" * 80, 0),
        (2, 2, b"\x33" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]
    request = prepare_validator_pq_consolidation_request(spec, state, 3, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_into_eth1_target(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    state.validators[1].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x22" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_resubmission_updates_slot(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 0, 1),
    )
    registered_slot = state.slot
    state.slot += 3
    request = prepare_validator_pq_consolidation_request(spec, state, 0, 1)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x22" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]
    assert state.validator_pq_registrations[0].slot == registered_slot
    assert state.validator_pq_registrations[1].slot == state.slot


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_into_builder_pubkey(spec, state):
    # The builder has the same index as a validator that has registered for itself
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    builder_pubkey = state.builders[1].pubkey
    assert builder_pubkey not in [validator.pubkey for validator in state.validators]
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x00" * 32 + builder_pubkey, sweep_threshold=0
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)
