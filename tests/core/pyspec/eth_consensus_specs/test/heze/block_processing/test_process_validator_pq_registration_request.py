from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_except,
)
from eth_consensus_specs.test.helpers.constants import (
    HEZE,
    PQ,
)
from eth_consensus_specs.test.helpers.keys import pubkeys


def set_compounding_withdrawal_address(spec, state, validator_index, address):
    state.validators[validator_index].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address
    )


def prepare_validator_pq_registration_request(
    spec, state, validator_index, pq_data, source_address=None
):
    validator = state.validators[validator_index]
    if source_address is None:
        source_address = validator.withdrawal_credentials[12:]
    return spec.ValidatorPQRegistrationRequest(
        source_address=source_address,
        validator_pubkey=validator.pubkey,
        pq_data=pq_data,
    )


def consolidation_pq_data(spec, target_pubkey):
    return spec.PQ_CONSOLIDATION_PREFIX + target_pubkey


def register_pq_public_key(spec, state, validator_index):
    set_compounding_withdrawal_address(spec, state, validator_index, b"\x55" * 20)
    pq_data = bytes([validator_index + 1]) * 72
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, validator_index, pq_data)
    )
    return pq_data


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


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__success(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].validator_index == 0
    assert state.validator_pq_registrations[0].pq_data == b"\x22" * 72


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_registration(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    first_slot = state.slot
    state.slot += 3
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].pq_data == b"\x33" * 72
    # The registration records the slot of its latest request
    assert state.validator_pq_registrations[0].slot == first_slot + 3


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__records_slot(spec, state):
    state.slot += 3
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert state.validator_pq_registrations[0].slot == state.slot


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwrite_updates_slot(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    state.slot += 3
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert state.validator_pq_registrations[0].pq_data == b"\x33" * 72
    assert state.validator_pq_registrations[0].slot == state.slot


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__resubmission_updates_slot(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    state.slot += 3
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert state.validator_pq_registrations[0].pq_data == b"\x22" * 72
    assert state.validator_pq_registrations[0].slot == state.slot


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__registrations_for_two_validators(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 72)
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        1,
        0,
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__exited_validator(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.initiate_validator_exit(state, 0)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__slashed_validator(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.slash_validator(state, 0)
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__unknown_pubkey(spec, state):
    request = spec.ValidatorPQRegistrationRequest(
        source_address=b"\x11" * 20,
        validator_pubkey=pubkeys[len(state.validators)],
        pq_data=b"\x22" * 72,
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__bls_withdrawal_credentials(spec, state):
    state.validators[0].withdrawal_credentials = (
        spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(state.validators[0].pubkey)[1:]
    )
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 72, source_address=b"\x11" * 20
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__bls_credentials_matching_source_address(
    spec, state
):
    # The source address matches, so only the credential prefix check applies
    state.validators[0].withdrawal_credentials = (
        spec.BLS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    assert request.source_address == b"\x11" * 20

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__eth1_withdrawal_credentials(spec, state):
    state.validators[0].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].validator_index == 0
    assert state.validator_pq_registrations[0].pq_data == b"\x22" * 72


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__wrong_source_address(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    request = prepare_validator_pq_registration_request(
        spec, state, 0, b"\x22" * 72, source_address=b"\x44" * 20
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__pq_data_already_registered(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__resubmitted_registration(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwritten_pq_data_can_be_registered(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 72)
    )
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.validator_index, registration.pq_data)
        for registration in state.validator_pq_registrations
    ] == [
        (0, b"\x33" * 72),
        (1, b"\x22" * 72),
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__first_part_already_registered(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    # Same first part, different second part
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 36 + b"\x33" * 36)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_second_part(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    # Same first part, different second part
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 36 + b"\x33" * 36)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
    assert state.validator_pq_registrations[0].pq_data == b"\x22" * 36 + b"\x33" * 36


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__second_part_already_registered(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 36 + b"\x55" * 36),
    )
    # Different first part, same second part
    request = prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 36 + b"\x55" * 36)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.validator_index, registration.pq_data)
        for registration in state.validator_pq_registrations
    ] == [
        (0, b"\x22" * 36 + b"\x55" * 36),
        (1, b"\x33" * 36 + b"\x55" * 36),
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_prefix(spec, state):
    target_pq_data = register_pq_public_key(spec, state, 1)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    pq_data = consolidation_pq_data(spec, state.validators[1].pubkey)
    request = prepare_validator_pq_registration_request(spec, state, 0, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.validator_index, registration.pq_data)
        for registration in state.validator_pq_registrations
    ] == [
        (1, target_pq_data),
        (0, pq_data),
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_prefix_shared_target(spec, state):
    register_pq_public_key(spec, state, 2)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    pq_data = consolidation_pq_data(spec, state.validators[2].pubkey)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, pq_data)
    )
    request = prepare_validator_pq_registration_request(spec, state, 1, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        2,
        0,
        1,
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_prefix_different_addresses(
    spec, state
):
    # The withdrawal addresses are compared when migrating to post-quantum signatures
    register_pq_public_key(spec, state, 2)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x44" * 20)
    pq_data = consolidation_pq_data(spec, state.validators[2].pubkey)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, pq_data)
    )
    request = prepare_validator_pq_registration_request(spec, state, 1, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        2,
        0,
        1,
    ]


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_prefix_unknown_target(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    pq_data = consolidation_pq_data(spec, pubkeys[len(state.validators)])
    request = prepare_validator_pq_registration_request(spec, state, 0, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_prefix_unregistered_target(
    spec, state
):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    pq_data = consolidation_pq_data(spec, state.validators[1].pubkey)
    request = prepare_validator_pq_registration_request(spec, state, 0, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_prefix_consolidating_target(
    spec, state
):
    register_pq_public_key(spec, state, 2)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(
            spec, state, 1, consolidation_pq_data(spec, state.validators[2].pubkey)
        ),
    )
    pq_data = consolidation_pq_data(spec, state.validators[1].pubkey)
    request = prepare_validator_pq_registration_request(spec, state, 0, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_prefix_exited_target(spec, state):
    register_pq_public_key(spec, state, 1)
    spec.initiate_validator_exit(state, 1)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    pq_data = consolidation_pq_data(spec, state.validators[1].pubkey)
    request = prepare_validator_pq_registration_request(spec, state, 0, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__consolidation_prefix_builder_target(
    spec, state
):
    builder = state.builders[0]
    state.builder_pq_registrations.append(
        spec.BuilderPQRegistration(builder_pubkey=builder.pubkey, pq_data=b"\x22" * 36)
    )
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    pq_data = consolidation_pq_data(spec, builder.pubkey)
    request = prepare_validator_pq_registration_request(spec, state, 0, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_key_with_consolidation_prefix(
    spec, state
):
    register_pq_public_key(spec, state, 1)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)
    )
    pq_data = consolidation_pq_data(spec, state.validators[1].pubkey)
    request = prepare_validator_pq_registration_request(spec, state, 0, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.validator_index, registration.pq_data)
        for registration in state.validator_pq_registrations
    ][1] == (0, pq_data)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__overwrites_consolidation_prefix_with_key(
    spec, state
):
    register_pq_public_key(spec, state, 1)
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_registration_request(
            spec, state, 0, consolidation_pq_data(spec, state.validators[1].pubkey)
        ),
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 72)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.validator_index, registration.pq_data)
        for registration in state.validator_pq_registrations
    ][1] == (0, b"\x22" * 72)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__partial_consolidation_prefix(spec, state):
    # Only the first 23 bytes match the prefix, so the PQ data must be unique
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    set_compounding_withdrawal_address(spec, state, 1, b"\x11" * 20)
    pq_data = b"\x00" * 23 + b"\x01" + state.validators[2].pubkey
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, pq_data)
    )
    request = prepare_validator_pq_registration_request(spec, state, 1, pq_data)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__builder_pubkey(spec, state):
    builder = state.builders[0]
    assert builder.pubkey not in [validator.pubkey for validator in state.validators]
    request = spec.ValidatorPQRegistrationRequest(
        source_address=builder.execution_address,
        validator_pubkey=builder.pubkey,
        pq_data=b"\x22" * 72,
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_all_phases_from_except(HEZE, [PQ])
@spec_state_test
def test_process_validator_pq_registration_request__pq_data_registered_by_builder(spec, state):
    set_compounding_withdrawal_address(spec, state, 0, b"\x11" * 20)
    state.builder_pq_registrations.append(
        spec.BuilderPQRegistration(builder_pubkey=state.builders[0].pubkey, pq_data=b"\x22" * 36)
    )
    request = prepare_validator_pq_registration_request(spec, state, 0, b"\x22" * 36 + b"\x33" * 36)

    yield from run_validator_pq_registration_request_processing(spec, state, request)

    assert len(state.validator_pq_registrations) == 1
