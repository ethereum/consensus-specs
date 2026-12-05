from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.block import get_block_proof
from eth_consensus_specs.test.helpers.constants import PQ


def get_restated_indexed_attestation(spec, state, attestation, indices):
    """
    The indexed attestation of ``indices`` for ``attestation``, with its proof
    restated from the block proof of ``attestation``.
    """
    statements = spec.get_attestation_statements(state, attestation)
    proof = get_block_proof(spec, state, [attestation])
    statement = spec.XMSSAggregateStatement(
        pubkeys=[state.validators[index].pubkey for index in indices],
        message=statements[0].message,
    )
    return spec.IndexedAttestation(
        attesting_indices=spec.AttestingIndices(data=indices),
        data=attestation.data,
        proof=spec.stark_restate_aggregates(statements, proof, statement),
    )


@with_phases([PQ])
@spec_state_test
def test_restate_block_proof_for_one_attester(spec, state):
    attestation = get_valid_attestation(spec, state)
    attesting_indices = spec.get_attesting_indices(state, attestation)
    index = max(attesting_indices)

    indexed_attestation = get_restated_indexed_attestation(spec, state, attestation, [index])

    assert spec.is_valid_indexed_attestation(state, indexed_attestation)


@with_phases([PQ])
@spec_state_test
def test_restate_block_proof_for_sorted_attesters(spec, state):
    attestation = get_valid_attestation(spec, state)
    indices = sorted(spec.get_attesting_indices(state, attestation))

    indexed_attestation = get_restated_indexed_attestation(spec, state, attestation, indices)

    assert spec.is_valid_indexed_attestation(state, indexed_attestation)
