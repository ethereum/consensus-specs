from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.pq.block_processing.test_process_builder_deposit_request import (
    builder_credentials,
)


def run_process_preregistration_expiry(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_preregistration_expiry")


def add_preregistrations(spec, state, expiry_epochs):
    for index, expiry_epoch in enumerate(expiry_epochs):
        state.validator_preregistrations.append(
            spec.ValidatorPreregistration(
                pubkey=index.to_bytes(36, "little"),
                expiry_epoch=expiry_epoch,
            )
        )


def add_builder_preregistrations(spec, state, expiry_epochs):
    for index, expiry_epoch in enumerate(expiry_epochs):
        state.builder_preregistrations.append(
            spec.BuilderPreregistration(
                pubkey=index.to_bytes(36, "big"),
                withdrawal_credentials=builder_credentials(spec),
                expiry_epoch=expiry_epoch,
            )
        )


def set_latest_payload_to_current_epoch(spec, state):
    """
    Move three epochs on, so that epochs before the latest payload's exist, and
    make the latest payload bid one of the current epoch. Return that epoch.
    """
    for _ in range(3):
        next_epoch(spec, state)
    payload_epoch = spec.get_current_epoch(state)
    state.latest_execution_payload_bid.slot = spec.compute_start_slot_at_epoch(payload_epoch)
    return payload_epoch


@with_phases([PQ])
@spec_state_test
def test_preregistration_expiry(spec, state):
    """
    The preregistrations whose ``expiry_epoch`` is not after the epoch of the
    latest payload are removed, and the others keep their order.
    """
    for _ in range(3):
        next_epoch(spec, state)
    payload_epoch = spec.get_current_epoch(state)
    state.latest_execution_payload_bid.slot = spec.compute_start_slot_at_epoch(payload_epoch)
    add_preregistrations(
        spec, state, [payload_epoch + 2, payload_epoch, payload_epoch + 1, payload_epoch - 1]
    )
    kept = [state.validator_preregistrations[0], state.validator_preregistrations[2]]

    yield from run_process_preregistration_expiry(spec, state)

    assert list(state.validator_preregistrations) == kept


@with_phases([PQ])
@spec_state_test
def test_preregistration_expiry_after_empty_epochs(spec, state):
    """
    Expiry follows the epoch of the latest payload, not the current epoch, so a
    preregistration is kept across epochs without a payload, whose requests are
    still to be checked against it.
    """
    payload_epoch = spec.get_current_epoch(state)
    state.latest_execution_payload_bid.slot = spec.compute_start_slot_at_epoch(payload_epoch)
    for _ in range(3):
        next_epoch(spec, state)
    add_preregistrations(spec, state, [payload_epoch + 1])
    pre_preregistrations = list(state.validator_preregistrations)
    assert spec.get_current_epoch(state) >= payload_epoch + 1

    yield from run_process_preregistration_expiry(spec, state)

    assert list(state.validator_preregistrations) == pre_preregistrations


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_expiry(spec, state):
    """
    A builder preregistration that expired before the epoch of the latest
    payload is removed, and one that expires after it is kept.
    """
    payload_epoch = set_latest_payload_to_current_epoch(spec, state)
    add_builder_preregistrations(spec, state, [payload_epoch + 2, payload_epoch - 1])
    kept = [state.builder_preregistrations[0]]

    yield from run_process_preregistration_expiry(spec, state)

    assert list(state.builder_preregistrations) == kept


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_expiry_boundary(spec, state):
    """
    A builder preregistration whose ``expiry_epoch`` is the epoch of the latest
    payload is removed, and one whose ``expiry_epoch`` is one epoch later is kept.
    """
    payload_epoch = set_latest_payload_to_current_epoch(spec, state)
    add_builder_preregistrations(spec, state, [payload_epoch + 1, payload_epoch])
    kept = [state.builder_preregistrations[0]]

    yield from run_process_preregistration_expiry(spec, state)

    assert list(state.builder_preregistrations) == kept


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_expiry_after_empty_epochs(spec, state):
    """
    Builder preregistrations also expire by the epoch of the latest payload, not
    the current epoch: one expiring the epoch after the latest payload's is kept
    across epochs without a payload, and one expiring at its epoch is removed.
    """
    payload_epoch = spec.get_current_epoch(state)
    state.latest_execution_payload_bid.slot = spec.compute_start_slot_at_epoch(payload_epoch)
    for _ in range(3):
        next_epoch(spec, state)
    add_builder_preregistrations(spec, state, [payload_epoch + 1, payload_epoch])
    kept = [state.builder_preregistrations[0]]
    assert spec.get_current_epoch(state) >= payload_epoch + 1

    yield from run_process_preregistration_expiry(spec, state)

    assert list(state.builder_preregistrations) == kept


@with_phases([PQ])
@spec_state_test
def test_validator_and_builder_preregistration_expiry(spec, state):
    """
    Validator and builder preregistrations expire in the same pass, and in each
    list the survivors keep their order, which is not the order of their
    ``expiry_epoch``.
    """
    payload_epoch = set_latest_payload_to_current_epoch(spec, state)
    add_preregistrations(
        spec,
        state,
        [payload_epoch + 3, payload_epoch, payload_epoch + 1, payload_epoch - 1, payload_epoch + 2],
    )
    add_builder_preregistrations(
        spec,
        state,
        [payload_epoch - 2, payload_epoch + 1, payload_epoch + 4, payload_epoch, payload_epoch + 2],
    )
    kept_validator_preregistrations = [state.validator_preregistrations[i] for i in (0, 2, 4)]
    kept_builder_preregistrations = [state.builder_preregistrations[i] for i in (1, 2, 4)]

    yield from run_process_preregistration_expiry(spec, state)

    assert list(state.validator_preregistrations) == kept_validator_preregistrations
    assert list(state.builder_preregistrations) == kept_builder_preregistrations
