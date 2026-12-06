from eth_consensus_specs.test.helpers.forks import is_post_pq
from eth_consensus_specs.utils import bls, xmss

# The leaf at which tests sign every XMSS message. Verification accepts a
# signature at any leaf, and signing at a single leaf keeps real signing fast.
XMSS_TEST_LEAF_INDEX = 1


def sign(spec, privkey, signing_root):
    """
    Sign ``signing_root`` with BLS, or from PQ onwards with XMSS.
    """
    if is_post_pq(spec):
        return spec.XMSSSignature(xmss.Sign(privkey, XMSS_TEST_LEAF_INDEX, signing_root))
    return bls.Sign(privkey, signing_root)


def get_execution_payload_bid_signature(spec, state, bid, privkey):
    """
    Sign ``bid`` with the key of its builder.
    """
    if is_post_pq(spec):
        return spec.get_execution_payload_bid_signature(state, bid, privkey, XMSS_TEST_LEAF_INDEX)
    return spec.get_execution_payload_bid_signature(state, bid, privkey)


def get_execution_payload_envelope_signature(spec, state, envelope, privkey):
    """
    Sign ``envelope`` with ``privkey``.
    """
    if is_post_pq(spec):
        return spec.get_execution_payload_envelope_signature(
            state, envelope, privkey, XMSS_TEST_LEAF_INDEX
        )
    return spec.get_execution_payload_envelope_signature(state, envelope, privkey)


def get_aggregate_and_proof_signature(spec, state, aggregate_and_proof, privkey):
    """
    Sign ``aggregate_and_proof`` with ``privkey``.
    """
    if is_post_pq(spec):
        return spec.get_aggregate_and_proof_signature(
            state, aggregate_and_proof, privkey, XMSS_TEST_LEAF_INDEX
        )
    return spec.get_aggregate_and_proof_signature(state, aggregate_and_proof, privkey)


def get_payload_attestation_message_signature(spec, state, attestation, privkey):
    """
    Sign ``attestation`` with ``privkey``.
    """
    if is_post_pq(spec):
        return spec.get_payload_attestation_message_signature(
            state, attestation, privkey, XMSS_TEST_LEAF_INDEX
        )
    return spec.get_payload_attestation_message_signature(state, attestation, privkey)


def aggregate(spec, signatures):
    return bls.Aggregate(signatures)


def get_empty_aggregate(spec):
    """
    The aggregate of no signatures.
    """
    return spec.G2_POINT_AT_INFINITY


def get_placeholder_signature(spec):
    """
    The signature placed where there is nothing to sign, such as a self-build
    bid.
    """
    if is_post_pq(spec):
        return spec.XMSSSignature()
    return spec.bls.G2_POINT_AT_INFINITY


def get_dummy_signature(spec):
    """
    The zero signature, for a message that is not signed.
    """
    if is_post_pq(spec):
        return spec.XMSSSignature()
    return spec.BLSSignature()
