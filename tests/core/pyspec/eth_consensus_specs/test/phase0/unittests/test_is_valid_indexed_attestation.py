from eth_consensus_specs.test.context import always_bls, spec_state_test, with_phases
from eth_consensus_specs.test.helpers.attestations import sign_indexed_attestation
from eth_consensus_specs.test.helpers.attester_slashings import get_valid_attester_slashing
from eth_consensus_specs.test.helpers.constants import GLOAS, PHASE0


@with_phases([PHASE0, GLOAS])
@spec_state_test
@always_bls
def test_indexed_attestation_explicit_domain_preserves_default(spec, state):
    attestation = get_valid_attester_slashing(spec, state, signed_1=True).attestation_1
    assert spec.is_valid_indexed_attestation(state, attestation)
    assert spec.is_valid_indexed_attestation(state, attestation, domain=None)
    signing_state = state.copy()
    signing_state.fork.current_version = spec.Version("0x12345678")
    sign_indexed_attestation(spec, signing_state, attestation)
    assert not spec.is_valid_indexed_attestation(state, attestation)
    domain = spec.get_domain(
        signing_state, spec.DOMAIN_BEACON_ATTESTER, attestation.data.target.epoch
    )
    assert spec.is_valid_indexed_attestation(state, attestation, domain)
    attestation.signature = spec.BLSSignature()
    assert not spec.is_valid_indexed_attestation(state, attestation, domain)
