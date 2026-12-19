from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.builder_deposit_requests import (
    prepare_process_builder_deposit_request,
)
from eth_consensus_specs.test.helpers.keys import builder_pubkeys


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


def replace_builder(spec, state, builder_index):
    """
    Exit and sweep the builder with index ``builder_index``, then deposit for a
    new builder, which reuses its index.
    """
    spec.initiate_builder_exit(state, builder_index)
    # Skip the withdrawability delay and the sweep
    state.builders[builder_index].withdrawable_epoch = spec.get_current_epoch(state)
    state.builders[builder_index].balance = 0
    pubkey = builder_pubkeys[len(state.builders)]
    spec.process_builder_deposit_request(
        state, prepare_process_builder_deposit_request(spec, state, pubkey=pubkey, signed=True)
    )
    assert state.builders[builder_index].pubkey == pubkey


def redeposit_builder(spec, state, builder_index, execution_address):
    """
    Replace the builder with index ``builder_index``, then deposit again with its
    public key and ``execution_address``. Return the index of the new builder.
    """
    pubkey = state.builders[builder_index].pubkey
    replace_builder(spec, state, builder_index)
    request = prepare_process_builder_deposit_request(
        spec,
        state,
        pubkey=pubkey,
        withdrawal_credentials=spec.BUILDER_WITHDRAWAL_PREFIX + b"\x00" * 11 + execution_address,
        signed=True,
    )
    spec.process_builder_deposit_request(state, request)
    return [builder.pubkey for builder in state.builders].index(pubkey)


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__success(spec, state):
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert len(state.builder_pq_registrations) == 1
    assert state.builder_pq_registrations[0].builder_pubkey == state.builders[0].pubkey
    assert state.builder_pq_registrations[0].pq_data == b"\x22" * 40


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__overwrites_registration(spec, state):
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x33" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert len(state.builder_pq_registrations) == 1
    assert state.builder_pq_registrations[0].pq_data == b"\x33" * 40


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__records_slot(spec, state):
    state.slot += 3
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert state.builder_pq_registrations[0].slot == state.slot


@with_heze_and_later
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


@with_heze_and_later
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


@with_heze_and_later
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


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__unknown_pubkey(spec, state):
    request = spec.BuilderPQRegistrationRequest(
        source_address=b"\x11" * 20,
        builder_pubkey=state.validators[0].pubkey,
        pq_data=b"\x22" * 40,
    )
    assert request.builder_pubkey not in [builder.pubkey for builder in state.builders]

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__wrong_source_address(spec, state):
    request = prepare_builder_pq_registration_request(
        spec, state, 0, b"\x22" * 40, source_address=b"\x99" * 20
    )

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__pq_data_already_registered(spec, state):
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    request = prepare_builder_pq_registration_request(spec, state, 1, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__pq_data_registered_by_validator(spec, state):
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(validator_index=0, pq_data=b"\x22" * 40 + b"\x33" * 40)
    )
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert len(state.builder_pq_registrations) == 1


@with_heze_and_later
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


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__exited_builder(spec, state):
    spec.initiate_builder_exit(state, 0)
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__pq_data_registered_by_replaced_builder(
    spec, state
):
    # The PQ data of a builder stays reserved after its index is reused
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    replace_builder(spec, state, 0)
    request = prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__redeposited_builder_new_address(spec, state):
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    builder_index = redeposit_builder(spec, state, 0, b"\x99" * 20)
    pubkey = state.builders[builder_index].pubkey
    # The new builder inherits the registration of its public key
    assert [
        (registration.builder_pubkey, registration.pq_data)
        for registration in state.builder_pq_registrations
    ] == [(pubkey, b"\x22" * 40)]
    state.slot += 3
    request = prepare_builder_pq_registration_request(spec, state, builder_index, b"\x33" * 40)

    yield from run_builder_pq_registration_request_processing(spec, state, request)

    assert [
        (registration.builder_pubkey, registration.pq_data, registration.slot)
        for registration in state.builder_pq_registrations
    ] == [(pubkey, b"\x33" * 40, state.slot)]


@with_heze_and_later
@spec_state_test
def test_process_builder_pq_registration_request__redeposited_builder_old_address(spec, state):
    old_address = state.builders[0].execution_address
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    builder_index = redeposit_builder(spec, state, 0, b"\x99" * 20)
    request = prepare_builder_pq_registration_request(
        spec, state, builder_index, b"\x33" * 40, source_address=old_address
    )

    yield from run_builder_pq_registration_request_processing(spec, state, request, valid=False)
