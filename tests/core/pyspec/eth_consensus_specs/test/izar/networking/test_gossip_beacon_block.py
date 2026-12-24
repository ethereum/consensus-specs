from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.gloas.networking.test_gossip_beacon_block import (
    _assert_beacon_block_gossip,
)
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.izar.networking.test_gossip_attester_slashing import (
    append_signature,
    drop_last_signature,
    get_indexed_attestation,
    get_signed_attester_slashing,
)


def keep_signatures(spec, attestation):
    pass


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


def run_attester_slashing_signatures(spec, state, number, change_signatures, expected, reason=None):
    """
    Validate a block with one attester slashing, after ``change_signatures``
    changed the signatures of its indexed attestation ``number``.
    """

    def mutate(spec, block):
        attester_slashing = get_signed_attester_slashing(spec, state)
        change_signatures(spec, get_indexed_attestation(attester_slashing, number))
        block.body.attester_slashings = spec.AttesterSlashings(data=[attester_slashing])

    yield from _assert_beacon_block_gossip(spec, state, mutate, expected, reason)


def run_reject_attester_slashing_signatures(spec, state, number, change_signatures):
    yield from run_attester_slashing_signatures(
        spec,
        state,
        number,
        change_signatures,
        "reject",
        f"attester slashing attestation {number} has the wrong number of signatures",
    )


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


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_block__valid_attester_slashing_signatures(spec, state):
    """
    Test that a block whose attester slashing has one signature for each index
    of both indexed attestations is valid.
    """
    yield from run_attester_slashing_signatures(spec, state, 1, keep_signatures, "valid")


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_block__reject_attester_slashing_one_signature_short_1(spec, state):
    """
    Test that a block whose attester slashing has one signature fewer than
    indices in attestation_1 is rejected.
    """
    yield from run_reject_attester_slashing_signatures(spec, state, 1, drop_last_signature)


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_block__reject_attester_slashing_one_signature_short_2(spec, state):
    """
    Test that a block whose attester slashing has one signature fewer than
    indices in attestation_2 is rejected.
    """
    yield from run_reject_attester_slashing_signatures(spec, state, 2, drop_last_signature)


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_block__reject_attester_slashing_one_signature_extra_1(spec, state):
    """
    Test that a block whose attester slashing has one signature more than
    indices in attestation_1 is rejected.
    """
    yield from run_reject_attester_slashing_signatures(spec, state, 1, append_signature)


@with_izar_and_later
@spec_state_test
def test_gossip_beacon_block__reject_attester_slashing_one_signature_extra_2(spec, state):
    """
    Test that a block whose attester slashing has one signature more than
    indices in attestation_2 is rejected.
    """
    yield from run_reject_attester_slashing_signatures(spec, state, 2, append_signature)


@with_izar_and_later
@spec_configured_state_test({"ATTESTER_SLASHINGS_DISABLED_EPOCH": 0}, activate_at_genesis=True)
def test_gossip_beacon_block__valid_attester_slashing(spec, state):
    """
    Test that a block with an attester slashing is valid from Izar, though
    ``ATTESTER_SLASHINGS_DISABLED_EPOCH`` has passed.
    """
    yield from run_attester_slashing_signatures(spec, state, 1, keep_signatures, "valid")
