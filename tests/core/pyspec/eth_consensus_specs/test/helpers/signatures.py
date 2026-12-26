from eth_consensus_specs.test.helpers.forks import is_post_izar
from eth_consensus_specs.test.helpers.keys import xmss_privkey_of_builder_privkey
from eth_consensus_specs.utils import bls, xmss

# The leaf at which tests sign every XMSS message, one of the leaves of a test
# key. Verification accepts a signature at any leaf.
XMSS_TEST_LEAF_INDEX = 0


def get_xmss_privkey(privkey):
    """
    The XMSS private key that the holder of the BLS test key ``privkey``
    registered. A builder registers the XMSS key of another test key.
    """
    return xmss_privkey_of_builder_privkey.get(privkey, privkey)


def sign(spec, privkey, signing_root):
    """
    Sign ``signing_root`` with BLS, or from Izar onwards with XMSS.
    """
    if is_post_izar(spec):
        return spec.XMSSSignature(
            xmss.Sign(get_xmss_privkey(privkey), XMSS_TEST_LEAF_INDEX, signing_root)
        )
    return bls.Sign(privkey, signing_root)


def get_execution_payload_bid_signature(spec, state, bid, privkey):
    """
    Sign ``bid`` with the key of its builder.
    """
    if is_post_izar(spec):
        return spec.get_execution_payload_bid_signature(
            state, bid, get_xmss_privkey(privkey), XMSS_TEST_LEAF_INDEX
        )
    return spec.get_execution_payload_bid_signature(state, bid, privkey)


def get_execution_payload_envelope_signature(spec, state, envelope, privkey):
    """
    Sign ``envelope`` with ``privkey``. From Izar onwards, a self-built envelope
    is no longer signed.
    """
    if is_post_izar(spec):
        if envelope.builder_index == spec.BUILDER_INDEX_SELF_BUILD:
            return get_placeholder_signature(spec)
        return spec.get_execution_payload_envelope_signature(
            state, envelope, get_xmss_privkey(privkey), XMSS_TEST_LEAF_INDEX
        )
    return spec.get_execution_payload_envelope_signature(state, envelope, privkey)


def get_payload_attestation_message_signature(spec, state, attestation, privkey):
    """
    Sign ``attestation`` with ``privkey``.
    """
    if is_post_izar(spec):
        return spec.get_payload_attestation_message_signature(
            state, attestation, privkey, XMSS_TEST_LEAF_INDEX
        )
    return spec.get_payload_attestation_message_signature(state, attestation, privkey)


def get_placeholder_signature(spec):
    """
    The signature placed where there is nothing to sign, such as a self-build
    bid.
    """
    if is_post_izar(spec):
        return spec.XMSSSignature()
    return spec.bls.G2_POINT_AT_INFINITY


def get_dummy_signature(spec):
    """
    The zero signature, for a message that is not signed.
    """
    if is_post_izar(spec):
        return spec.XMSSSignature()
    return spec.BLSSignature()


def get_empty_aggregate_signature(spec):
    """
    The signature of no signers: the BLS point at infinity, or from Izar onwards
    no XMSS signatures.
    """
    if is_post_izar(spec):
        return spec.XMSSSignatures()
    return spec.bls.G2_POINT_AT_INFINITY


def get_invalid_signature(spec):
    """
    A signature that verifies for no message and differs from the placeholder
    signature: the zero BLS signature, or from Izar onwards an XMSS signature of
    nonzero bytes, since the placeholder XMSS signature is the zero one.
    """
    if is_post_izar(spec):
        return spec.XMSSSignature(b"\xff" * spec.XMSS_SIGNATURE_SIZE)
    return spec.BLSSignature()
