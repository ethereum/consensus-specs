from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.gloas.block_processing.test_process_builder_exit_request import (
    advance_past_finalization,
    prepare_builder_exit_request,
    run_builder_exit_request_processing,
)
from eth_consensus_specs.test.heze.block_processing.test_process_builder_pq_registration_request import (
    prepare_builder_pq_registration_request,
)


@with_heze_and_later
@spec_state_test
def test_process_builder_exit_request__removes_pq_registration(spec, state):
    advance_past_finalization(spec, state)
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 1, b"\x33" * 40)
    )
    request = prepare_builder_exit_request(spec, state, 0)

    yield from run_builder_exit_request_processing(spec, state, request)

    assert len(state.builder_pq_registrations) == 1
    assert state.builder_pq_registrations[0].builder_pubkey == state.builders[1].pubkey


@with_heze_and_later
@spec_state_test
def test_process_builder_exit_request__swaps_last_pq_registration(spec, state):
    advance_past_finalization(spec, state)
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 1, b"\x33" * 40)
    )
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 2, b"\x44" * 40)
    )
    request = prepare_builder_exit_request(spec, state, 0)

    yield from run_builder_exit_request_processing(spec, state, request)

    assert [registration.builder_pubkey for registration in state.builder_pq_registrations] == [
        state.builders[2].pubkey,
        state.builders[1].pubkey,
    ]


@with_heze_and_later
@spec_state_test
def test_process_builder_exit_request__no_pq_registration(spec, state):
    advance_past_finalization(spec, state)
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 1, b"\x33" * 40)
    )
    request = prepare_builder_exit_request(spec, state, 0)

    yield from run_builder_exit_request_processing(spec, state, request)

    assert len(state.builder_pq_registrations) == 1
    assert state.builder_pq_registrations[0].builder_pubkey == state.builders[1].pubkey


@with_heze_and_later
@spec_state_test
def test_process_builder_exit_request__rejected_exit_keeps_pq_registration(spec, state):
    """
    Test that an exit request from the wrong source address is ignored, so the
    PQ registration of the builder is kept.
    """
    advance_past_finalization(spec, state)
    assert spec.is_active_builder(state, 0)
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    wrong_address = spec.ExecutionAddress(b"\x42" * 20)
    assert state.builders[0].execution_address != wrong_address
    request = prepare_builder_exit_request(spec, state, 0, source_address=wrong_address)

    yield from run_builder_exit_request_processing(spec, state, request, valid=False)

    assert [registration.builder_pubkey for registration in state.builder_pq_registrations] == [
        state.builders[0].pubkey
    ]


@with_heze_and_later
@spec_state_test
def test_process_builder_exit_request__removes_last_pq_registration(spec, state):
    advance_past_finalization(spec, state)
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 0, b"\x22" * 40)
    )
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 1, b"\x33" * 40)
    )
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 2, b"\x44" * 40)
    )
    request = prepare_builder_exit_request(spec, state, 2)

    yield from run_builder_exit_request_processing(spec, state, request)

    assert [registration.builder_pubkey for registration in state.builder_pq_registrations] == [
        state.builders[0].pubkey,
        state.builders[1].pubkey,
    ]
