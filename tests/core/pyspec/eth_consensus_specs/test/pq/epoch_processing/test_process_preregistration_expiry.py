from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.keys import privkeys, xmss_builder_pubkeys
from eth_consensus_specs.test.helpers.preregistrations import (
    build_pq_builder_preregistration,
    build_pq_validator_preregistration,
)

FRESH_INDEX = len(privkeys) - 1
FRESH_BUILDER_INDEX = len(xmss_builder_pubkeys) - 1


def set_slot_to_end_of_epoch(spec, state, epoch):
    state.slot = spec.compute_start_slot_at_epoch(epoch + 1) - 1


def set_latest_payload_epoch(spec, state, epoch):
    """
    Move to the end of ``epoch``, with the latest payload at its last slot.
    """
    set_slot_to_end_of_epoch(spec, state, epoch)
    state.latest_execution_payload_bid.slot = state.slot


@with_phases([PQ])
@spec_state_test
def test_expiry_sweep(spec, state):
    epoch = spec.PREREGISTRATION_EXPIRY_EPOCHS
    set_latest_payload_epoch(spec, state, epoch)
    state.validator_preregistrations.append(
        build_pq_validator_preregistration(spec, FRESH_INDEX, epoch)
    )
    state.validator_preregistrations.append(
        build_pq_validator_preregistration(spec, FRESH_INDEX - 1, epoch + 1)
    )
    unexpired = state.validator_preregistrations[1]

    yield from run_epoch_processing_with(spec, state, "process_preregistration_expiry")

    assert list(state.validator_preregistrations) == [unexpired]


@with_phases([PQ])
@spec_state_test
def test_expiry_sweep_no_expired_records(spec, state):
    set_latest_payload_epoch(spec, state, spec.GENESIS_EPOCH)
    state.validator_preregistrations.append(
        build_pq_validator_preregistration(spec, FRESH_INDEX, spec.PREREGISTRATION_EXPIRY_EPOCHS)
    )

    yield from run_epoch_processing_with(spec, state, "process_preregistration_expiry")

    assert len(state.validator_preregistrations) == 1


@with_phases([PQ])
@spec_state_test
def test_expiry_sweep_keeps_binding_through_empty_expiry_epoch(spec, state):
    epoch = spec.PREREGISTRATION_EXPIRY_EPOCHS
    set_latest_payload_epoch(spec, state, epoch - 1)
    # No block in ``epoch``, so the latest payload's requests are still to be applied
    set_slot_to_end_of_epoch(spec, state, epoch)
    state.validator_preregistrations.append(
        build_pq_validator_preregistration(spec, FRESH_INDEX, epoch)
    )

    yield from run_epoch_processing_with(spec, state, "process_preregistration_expiry")

    assert len(state.validator_preregistrations) == 1


@with_phases([PQ])
@spec_state_test
def test_expiry_sweep_multiple_expired(spec, state):
    epoch = spec.PREREGISTRATION_EXPIRY_EPOCHS
    set_latest_payload_epoch(spec, state, epoch)
    for index in [FRESH_INDEX, FRESH_INDEX - 1, FRESH_INDEX - 2]:
        state.validator_preregistrations.append(
            build_pq_validator_preregistration(spec, index, epoch)
        )
    state.validator_preregistrations.append(
        build_pq_validator_preregistration(spec, FRESH_INDEX - 3, epoch + 1)
    )
    unexpired = state.validator_preregistrations[3]

    yield from run_epoch_processing_with(spec, state, "process_preregistration_expiry")

    assert list(state.validator_preregistrations) == [unexpired]


@with_phases([PQ])
@spec_state_test
def test_expiry_sweep_builder_preregistrations(spec, state):
    epoch = spec.PREREGISTRATION_EXPIRY_EPOCHS
    set_latest_payload_epoch(spec, state, epoch)
    state.builder_preregistrations.append(
        build_pq_builder_preregistration(spec, FRESH_BUILDER_INDEX, epoch)
    )
    state.builder_preregistrations.append(
        build_pq_builder_preregistration(spec, FRESH_BUILDER_INDEX - 1, epoch + 1)
    )
    unexpired = state.builder_preregistrations[1]

    yield from run_epoch_processing_with(spec, state, "process_preregistration_expiry")

    assert list(state.builder_preregistrations) == [unexpired]


@with_phases([PQ])
@spec_state_test
def test_expiry_sweep_validator_and_builder_preregistrations(spec, state):
    epoch = spec.PREREGISTRATION_EXPIRY_EPOCHS
    set_latest_payload_epoch(spec, state, epoch)
    state.validator_preregistrations.append(
        build_pq_validator_preregistration(spec, FRESH_INDEX, epoch)
    )
    state.validator_preregistrations.append(
        build_pq_validator_preregistration(spec, FRESH_INDEX - 1, epoch + 1)
    )
    state.builder_preregistrations.append(
        build_pq_builder_preregistration(spec, FRESH_BUILDER_INDEX, epoch + 1)
    )
    state.builder_preregistrations.append(
        build_pq_builder_preregistration(spec, FRESH_BUILDER_INDEX - 1, epoch)
    )
    unexpired_validator = state.validator_preregistrations[1]
    unexpired_builder = state.builder_preregistrations[0]

    yield from run_epoch_processing_with(spec, state, "process_preregistration_expiry")

    assert list(state.validator_preregistrations) == [unexpired_validator]
    assert list(state.builder_preregistrations) == [unexpired_builder]
