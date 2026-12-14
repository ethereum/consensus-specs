from eth_utils import encode_hex

from eth_consensus_specs.test.context import single_phase, spec_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.utils.manifest import manifest
from eth_consensus_specs.test.utils.template_test import template_test
from eth_consensus_specs.utils import xmss

# The test keys hold the leaves from TEST_KEY_FIRST_LEAF to
# TEST_KEY_FIRST_LEAF + TEST_KEY_LEAVES - 1, so a signature can only be made at
# one of those. A signature carries the leaf it was made at in its first four
# bytes, little-endian.
FIRST_LEAF = xmss.TEST_KEY_FIRST_LEAF
MIDDLE_LEAF = 2**15
LAST_LEAF = xmss.TEST_KEY_FIRST_LEAF + xmss.TEST_KEY_LEAVES - 1
BEYOND_KEY_LEAF = LAST_LEAF + 1

KEY = 1
OTHER_KEY = 2

# leanXMSS signs 36-byte messages, the signing roots.
MESSAGE = b"\x22" * 36
OTHER_MESSAGE = b"\x33" * 36


def _run_verify(spec, pubkey, message, signature, expected_result):
    result = spec.xmss_verify(pubkey, message, signature)

    assert result == expected_result

    yield (
        "data",
        "data",
        {
            "input": {
                "pubkey": encode_hex(pubkey),
                "message": encode_hex(message),
                "signature": encode_hex(signature),
            },
            "output": result,
        },
    )


@template_test
def _template_xmss_verify_valid(leaf_index: int, label: str):
    @manifest(preset_name="general", suite_name="xmss")
    @with_phases([PQ])
    @spec_test
    @single_phase
    def the_test(spec):
        signature = spec.xmss_sign(KEY, leaf_index, MESSAGE)
        yield from _run_verify(spec, xmss.SkToPk(KEY), MESSAGE, signature, expected_result=True)

    return (the_test, f"test_xmss_verify_valid_{label}_leaf")


for leaf_index, label in ((FIRST_LEAF, "first"), (MIDDLE_LEAF, "middle"), (LAST_LEAF, "last")):
    _template_xmss_verify_valid(leaf_index, label)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_wrong_message(spec):
    signature = spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE)
    yield from _run_verify(spec, xmss.SkToPk(KEY), OTHER_MESSAGE, signature, expected_result=False)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_wrong_pubkey(spec):
    signature = spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE)
    yield from _run_verify(spec, xmss.SkToPk(OTHER_KEY), MESSAGE, signature, expected_result=False)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_flipped_signature_byte(spec):
    signature = bytearray(spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE))
    # Flip one byte of the signature body, past the leaf index.
    signature[100] ^= 0xFF
    yield from _run_verify(spec, xmss.SkToPk(KEY), MESSAGE, bytes(signature), expected_result=False)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_leaf_beyond_key(spec):
    signature = bytearray(spec.xmss_sign(KEY, LAST_LEAF, MESSAGE))
    # A valid signature whose leaf bytes name a leaf beyond the key's range.
    signature[:4] = BEYOND_KEY_LEAF.to_bytes(4, "little")
    yield from _run_verify(spec, xmss.SkToPk(KEY), MESSAGE, bytes(signature), expected_result=False)


@manifest(preset_name="general", suite_name="xmss")
@with_phases([PQ])
@spec_test
@single_phase
def test_xmss_verify_invalid_wrong_length(spec):
    signature = spec.xmss_sign(KEY, MIDDLE_LEAF, MESSAGE)[:-1]
    # A raw-byte input: the typed XMSSSignature cannot decode a shorter one.
    yield from _run_verify(spec, xmss.SkToPk(KEY), MESSAGE, signature, expected_result=False)
