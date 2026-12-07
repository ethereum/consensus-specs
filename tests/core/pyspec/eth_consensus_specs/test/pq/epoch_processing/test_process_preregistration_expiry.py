from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.state import next_epoch


def run_process_preregistration_expiry(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_preregistration_expiry")


def add_preregistrations(spec, state, expiry_epochs):
    for index, expiry_epoch in enumerate(expiry_epochs):
        state.validator_preregistrations.append(
            spec.ValidatorPreregistration(
                pubkey=index.to_bytes(32, "little"),
                expiry_epoch=expiry_epoch,
            )
        )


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
