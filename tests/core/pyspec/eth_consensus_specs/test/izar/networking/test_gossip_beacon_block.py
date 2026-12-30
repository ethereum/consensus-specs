from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.gloas.networking.test_gossip_beacon_block import (
    _assert_beacon_block_gossip,
)
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation


def keep_signatures(spec, attestation):
    pass


def drop_last_signature(spec, attestation):
    signatures = list(attestation.signature)
    attestation.signature = spec.XMSSSignatures(data=signatures[:-1])


def append_signature(spec, attestation):
    signatures = list(attestation.signature)
    attestation.signature = spec.XMSSSignatures(data=[*signatures, signatures[0]])


def run_attestation_signatures(spec, state, change_signatures, expected, reason=None):
    """
    Validate a block with one attestation, after ``change_signatures`` changed
    the signatures of the attestation.
    """

    def mutate(spec, block):
        attestation = get_valid_attestation(spec, state, signed=True)
        change_signatures(spec, attestation)
        block.body.attestations = spec.Attestations(data=[attestation])

    yield from _assert_beacon_block_gossip(spec, state, mutate, expected, reason)


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_block__valid_attestation_signatures(spec, state):
    """
    Test that a block whose attestation has one signature for each set
    aggregation bit is valid.
    """
    yield from run_attestation_signatures(spec, state, keep_signatures, "valid")


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_block__reject_attestation_one_signature_short(spec, state):
    """
    Test that a block whose attestation has one signature fewer than set
    aggregation bits is rejected.
    """
    yield from run_attestation_signatures(
        spec,
        state,
        drop_last_signature,
        "reject",
        "attestation has the wrong number of signatures",
    )


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_block__reject_attestation_one_signature_extra(spec, state):
    """
    Test that a block whose attestation has one signature more than set
    aggregation bits is rejected, though the bits are within the limits.
    """
    yield from run_attestation_signatures(
        spec,
        state,
        append_signature,
        "reject",
        "attestation has the wrong number of signatures",
    )
