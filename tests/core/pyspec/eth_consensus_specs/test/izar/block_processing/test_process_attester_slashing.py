from eth_consensus_specs.test.context import always_bls, spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.attestations import sign_indexed_attestation
from eth_consensus_specs.test.helpers.attester_slashings import get_valid_attester_slashing
from eth_consensus_specs.test.phase0.block_processing.test_process_attester_slashing import (
    run_attester_slashing_processing,
)


def run_double_vote_at_target_epoch(spec, state, target_epoch):
    """
    Process a double vote whose two attestations both have target epoch
    ``target_epoch``, each signed over the domain of that epoch. The signatures
    are at a leaf unrelated to that epoch, which verification accepts.
    """
    attester_slashing = get_valid_attester_slashing(spec, state)
    for indexed_attestation in (attester_slashing.attestation_1, attester_slashing.attestation_2):
        indexed_attestation.data.target.epoch = target_epoch
        sign_indexed_attestation(spec, state, indexed_attestation)

    yield from run_attester_slashing_processing(spec, state, attester_slashing)


@with_izar_and_later
@spec_state_test
@always_bls
def test_target_epoch_2_pow_29(spec, state):
    """
    Test that a double vote at target epoch ``2**29`` is slashable.
    """
    yield from run_double_vote_at_target_epoch(spec, state, spec.Epoch(2**29))


@with_izar_and_later
@spec_state_test
@always_bls
def test_target_epoch_2_pow_53(spec, state):
    """
    Test that a double vote at target epoch ``2**53`` is slashable.
    """
    yield from run_double_vote_at_target_epoch(spec, state, spec.Epoch(2**53))


@with_izar_and_later
@spec_state_test
@always_bls
def test_target_epoch_max(spec, state):
    """
    Test that a double vote at target epoch ``2**64 - 1`` is slashable.
    """
    yield from run_double_vote_at_target_epoch(spec, state, spec.Epoch(2**64 - 1))
