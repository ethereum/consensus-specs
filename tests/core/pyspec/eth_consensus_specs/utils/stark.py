"""
A reference stand-in for STARK proofs of XMSS signatures.
"""

from itertools import pairwise

from eth_consensus_specs.utils import xmss

STUB_PROOF = b""

# A stand-in proof is a list of claims, each with a signature that supports it
CLAIM_SIZE = xmss.PUBKEY_SIZE + 32
ENTRY_SIZE = CLAIM_SIZE + xmss.SIGNATURE_SIZE


def _encode(entries):
    """
    Encode ``entries``, a map from claims to signatures, sorted by claim, as a
    leanVM proof publishes its claims.
    """
    return b"".join(claim + entries[claim] for claim in sorted(entries))


def _decode(proof):
    """
    Decode ``proof`` into its claims and signatures, or return ``None`` if it is
    malformed or its claims are not strictly sorted.
    """
    proof = bytes(proof)
    if len(proof) % ENTRY_SIZE != 0:
        return None
    entries = [proof[i : i + ENTRY_SIZE] for i in range(0, len(proof), ENTRY_SIZE)]
    claims = [entry[:CLAIM_SIZE] for entry in entries]
    if any(a >= b for a, b in pairwise(claims)):
        return None
    return {entry[:CLAIM_SIZE]: entry[CLAIM_SIZE:] for entry in entries}


def _claims(statements):
    """
    The claims of ``statements``: each public key of each statement with its
    message.
    """
    return {bytes(pubkey) + bytes(s.message) for s in statements for pubkey in s.pubkeys}


def ProveAggregates(statements, signatures):
    """
    Prove ``signatures``, for each of ``statements`` the signatures of its
    public keys in order. The proof covers the set of their claims, as leanVM's
    does. When XMSS is inactive, a stub proof is returned.
    """
    if not xmss.xmss_active:
        return STUB_PROOF
    assert len(statements) == len(signatures)
    entries = {}
    for statement, statement_signatures in zip(statements, signatures, strict=True):
        assert len(statement.pubkeys) == len(statement_signatures)
        for pubkey, signature in zip(statement.pubkeys, statement_signatures, strict=True):
            entries[bytes(pubkey) + bytes(statement.message)] = bytes(signature)
    return _encode(entries)


def MergeProofs(proofs):
    """
    Merge ``proofs`` into one proof of the union of their claims. When XMSS is
    inactive, a stub proof is returned.
    """
    if not xmss.xmss_active:
        return STUB_PROOF
    entries = {}
    for proof in proofs:
        decoded = _decode(proof)
        assert decoded is not None
        entries.update(decoded)
    return _encode(entries)


def VerifyAggregates(statements, proof):
    """
    Check that ``proof`` covers exactly the claims of ``statements``, whatever
    their order and multiplicity, each with a signature that ``xmss.Verify``
    accepts. When XMSS is inactive, every proof is accepted.
    """
    if not xmss.xmss_active:
        return True
    entries = _decode(proof)
    if entries is None or set(entries) != _claims(statements):
        return False
    return all(
        xmss.Verify(claim[: xmss.PUBKEY_SIZE], claim[xmss.PUBKEY_SIZE :], signature)
        for claim, signature in entries.items()
    )
