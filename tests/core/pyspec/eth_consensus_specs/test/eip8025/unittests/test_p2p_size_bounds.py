import pytest
from ssz.exceptions import SSZValueError

from eth_consensus_specs.test.context import (
    single_phase,
    spec_test,
    with_eip8025_and_later,
)
from eth_consensus_specs.test.helpers.p2p_size_bounds import (
    build_max_size_signed_execution_proof_envelope,
)


@with_eip8025_and_later
@spec_test
@single_phase
def test_signed_execution_proof_envelope_rejects_oversize_proof_data(spec):
    encoded = build_max_size_signed_execution_proof_envelope(spec).encode_bytes()
    spec.SignedExecutionProofEnvelope.decode_bytes(encoded)

    # The proof data is the only variable-size field, so an extra byte exceeds its limit
    oversized = encoded + b"\x00"
    with pytest.raises(SSZValueError):
        spec.SignedExecutionProofEnvelope.decode_bytes(oversized)
