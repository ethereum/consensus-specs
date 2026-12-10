"""
XMSS utilities backed by py-lean-pq's leanXMSS.
"""

from functools import lru_cache
from hashlib import shake_256

import py_lean_pq as leanpq

################################################################################
# Constants
################################################################################

PUBKEY_SIZE = 36
SIGNATURE_SIZE = 1894
SEED_SIZE = 32

STUB_SIGNATURE = b"\x11" * SIGNATURE_SIZE

# A full key hashes all 2**32 one-time keys, which takes hours, so test keys are
# pruned to the TEST_KEY_LEAVES leaves from TEST_KEY_FIRST_LEAF on, which hold
# the last reserved leaves and the first ones above them. Their public keys are
# not those of the full keys of the same seeds
TEST_KEY_FIRST_LEAF = 2**15 - 2**9
TEST_KEY_LEAVES = 2**10

################################################################################
# Decorators
################################################################################

# Flag to make XMSS active or not. Used for testing, do not ignore XMSS in
# production unless you know what you are doing.
xmss_active = True


def only_with_xmss(alt_return=None):
    """
    Decorator factory to make a function only run when XMSS is active.
    Otherwise return the default.
    """

    def runner(fn):
        def entry(*args, **kw):
            if xmss_active:
                return fn(*args, **kw)
            else:
                return alt_return

        return entry

    return runner


################################################################################
# Helpers
################################################################################


def _sk_to_seed(SK):
    """
    Convert a secret key ``SK`` (int or bytes) to a leanXMSS seed.
    """
    if isinstance(SK, int):
        return SK.to_bytes(SEED_SIZE, "big")
    return bytes(SK)


@lru_cache(maxsize=256)
def _secret_key(seed):
    """
    The test key grown from ``seed``, pruned to its ``TEST_KEY_LEAVES`` leaves
    from ``TEST_KEY_FIRST_LEAF`` on.
    """
    last_leaf = TEST_KEY_FIRST_LEAF + TEST_KEY_LEAVES - 1
    return leanpq.XmssSecretKey.from_seed_pruned(seed, TEST_KEY_FIRST_LEAF, last_leaf)


def _verify(PK, message, signature):
    """
    Verify one signature at the leaf it carries.
    """
    try:
        leanpq.xmss_verify(bytes(PK), bytes(message), bytes(signature))
        return True
    except (TypeError, ValueError, OverflowError, leanpq.LeanPqError):
        return False


################################################################################
# Keys
################################################################################


def StubPk(SK):
    """
    A placeholder public key for ``SK``, distinct for each key but not one
    that ``SK`` can sign for.
    """
    return shake_256(b"XMSS stub pubkey" + _sk_to_seed(SK)).digest(PUBKEY_SIZE)


def SkToPk(SK):
    """
    The public key of ``SK``. When XMSS is inactive, ``StubPk`` is returned
    instead.
    """
    if not xmss_active:
        return StubPk(SK)
    return _secret_key(_sk_to_seed(SK)).public_key


################################################################################
# Signatures
################################################################################


def Sign(SK, leaf_index, message):
    """
    Sign ``message`` at ``leaf_index``, one of the leaves of a test key.
    """
    if not xmss_active:
        return STUB_SIGNATURE
    return _secret_key(_sk_to_seed(SK)).sign(bytes(message), int(leaf_index))


@only_with_xmss(alt_return=2**32 - 1)
def LeafIndex(signature):
    """
    The index of the leaf that ``signature`` was made at, its first 4 bytes
    little-endian. When XMSS is inactive, the last leaf is returned, so that no
    leaf is rejected.
    """
    return int.from_bytes(bytes(signature)[:4], "little")


@only_with_xmss(alt_return=True)
def Verify(PK, message, signature):
    return _verify(PK, message, signature)
