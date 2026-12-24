from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    ADDRESS,
    exit_unregistered_validator,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch


def run_process_registry_updates(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_registry_updates")


def register_after_upgrade(spec, state, index):
    """
    Register the validator at ``index`` after the upgrade exited it for having
    no registration, and return the epoch it registered in.
    """
    exit_unregistered_validator(spec, state, index)
    request = spec.ValidatorPQRegistrationRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[index],
        pq_data=xmss_pubkeys[index] + get_vrf_root(index),
    )
    spec.process_validator_pq_registration_request(state, request)
    assert state.validators[index].pubkey == xmss_pubkeys[index]
    return spec.get_current_epoch(state)


@with_izar_and_later
@spec_state_test
def test_registered_validator_not_activated_before_registration_finalized(spec, state):
    next_epoch(spec, state)
    next_epoch(spec, state)
    index = 3
    registration_epoch = register_after_upgrade(spec, state, index)
    next_epoch(spec, state)
    next_epoch(spec, state)
    state.finalized_checkpoint.epoch = registration_epoch

    yield from run_process_registry_updates(spec, state)

    assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH


@with_izar_and_later
@spec_state_test
def test_registered_validator_activated_once_registration_finalized(spec, state):
    next_epoch(spec, state)
    next_epoch(spec, state)
    index = 3
    registration_epoch = register_after_upgrade(spec, state, index)
    next_epoch(spec, state)
    next_epoch(spec, state)
    state.finalized_checkpoint.epoch = registration_epoch + 1

    yield from run_process_registry_updates(spec, state)

    current_epoch = spec.get_current_epoch(state)
    activation_epoch = spec.compute_activation_exit_epoch(current_epoch)
    assert state.validators[index].activation_epoch == activation_epoch
