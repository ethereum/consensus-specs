from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.registry import get_validators


def run_reject_attesting_indices(spec, state, number, make_indices, expected_reason):
    """
    Replace the attesting indices of one indexed attestation and expect a rejection.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    indexed_attestation = (attester_slashing.attestation_1, attester_slashing.attestation_2)[
        number - 1
    ]
    indices = [int(index) for index in indexed_attestation.attesting_indices]
    assert len(indices) >= 2
    indexed_attestation.attesting_indices = spec.AttestingIndices(data=make_indices(spec, indices))

    yield get_filename(attester_slashing), attester_slashing

    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=attester_slashing
    )
    assert result == "reject"
    assert reason == expected_reason

    yield (
        "messages",
        "meta",
        [
            {
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


def run_reject_invalid_stark(spec, state, number):
    """
    Leave one indexed attestation without a valid stark and expect a rejection.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    attester_slashing = get_valid_attester_slashing(
        spec, state, signed_1=number != 1, signed_2=number != 2
    )

    yield get_filename(attester_slashing), attester_slashing

    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=attester_slashing
    )
    assert result == "reject"
    assert reason == f"invalid indexed attestation {number} stark"

    yield (
        "messages",
        "meta",
        [
            {
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


def run_reject_two_faults(
    spec, state, expected_reason, *, signed_1=True, signed_2=True, add_faults=None
):
    """
    Add two faults to an attester slashing and expect the rejection of the earlier check.
    """
    yield "topic", "meta", "attester_slashing"

    seen = get_seen(spec)

    attester_slashing = get_valid_attester_slashing(
        spec, state, signed_1=signed_1, signed_2=signed_2
    )
    if add_faults is not None:
        add_faults(spec, state, attester_slashing)

    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]
    yield get_filename(attester_slashing), attester_slashing

    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=attester_slashing
    )
    assert result == "reject"
    assert reason == expected_reason

    yield (
        "messages",
        "meta",
        [
            {
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


def too_many_indices(spec, indices):
    return [indices[0]] * (spec.MAX_VALIDATORS_PER_COMMITTEE * spec.MAX_COMMITTEES_PER_SLOT_PQ + 1)


def unsorted_indices(spec, indices):
    return indices[::-1]


def duplicate_indices(spec, indices):
    return [indices[0], *indices]


def slash_intersection(spec, state, attester_slashing):
    indices = set(attester_slashing.attestation_1.attesting_indices).intersection(
        attester_slashing.attestation_2.attesting_indices
    )
    for index in indices:
        get_validators(spec, state)[index].slashed = True


def unsort_indices(spec, indexed_attestation):
    indices = [int(index) for index in indexed_attestation.attesting_indices]
    assert len(indices) >= 2
    indexed_attestation.attesting_indices = spec.AttestingIndices(data=indices[::-1])


@with_phases([PQ])
@spec_state_test
def test_gossip_attester_slashing__reject_too_many_indices_1(spec, state):
    """
    Test that attestation_1 with more than the maximum number of indices is rejected.
    """
    yield from run_reject_attesting_indices(
        spec, state, 1, too_many_indices, "indexed attestation 1 has too many indices"
    )


@with_phases([PQ])
@spec_state_test
def test_gossip_attester_slashing__reject_too_many_indices_2(spec, state):
    """
    Test that attestation_2 with more than the maximum number of indices is rejected.
    """
    yield from run_reject_attesting_indices(
        spec, state, 2, too_many_indices, "indexed attestation 2 has too many indices"
    )


@with_phases([PQ])
@spec_state_test
def test_gossip_attester_slashing__reject_unsorted_indices_1(spec, state):
    """
    Test that attestation_1 with unsorted indices is rejected.
    """
    yield from run_reject_attesting_indices(
        spec, state, 1, unsorted_indices, "indexed attestation 1 indices are not sorted and unique"
    )


@with_phases([PQ])
@spec_state_test
def test_gossip_attester_slashing__reject_unsorted_indices_2(spec, state):
    """
    Test that attestation_2 with unsorted indices is rejected.
    """
    yield from run_reject_attesting_indices(
        spec, state, 2, unsorted_indices, "indexed attestation 2 indices are not sorted and unique"
    )


@with_phases([PQ])
@spec_state_test
def test_gossip_attester_slashing__reject_duplicate_indices_1(spec, state):
    """
    Test that attestation_1 with a duplicate index is rejected.
    """
    yield from run_reject_attesting_indices(
        spec, state, 1, duplicate_indices, "indexed attestation 1 indices are not sorted and unique"
    )


@with_phases([PQ])
@spec_state_test
def test_gossip_attester_slashing__reject_duplicate_indices_2(spec, state):
    """
    Test that attestation_2 with a duplicate index is rejected.
    """
    yield from run_reject_attesting_indices(
        spec, state, 2, duplicate_indices, "indexed attestation 2 indices are not sorted and unique"
    )


@with_phases([PQ])
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_invalid_stark_1(spec, state):
    """
    Test that attestation_1 without a valid stark is rejected.
    """
    yield from run_reject_invalid_stark(spec, state, 1)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_invalid_stark_2(spec, state):
    """
    Test that attestation_2 without a valid stark is rejected.
    """
    yield from run_reject_invalid_stark(spec, state, 2)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_no_slashable_validators_before_stark(spec, state):
    """
    Test that the slashable validator check runs before the starks.
    Every validator in the intersection is slashed and attestation_1 has no valid stark.
    """

    def add_faults(spec, state, attester_slashing):
        slash_intersection(spec, state, attester_slashing)

    yield from run_reject_two_faults(
        spec,
        state,
        "no slashable validators in intersection",
        signed_1=False,
        add_faults=add_faults,
    )


@with_phases([PQ])
@spec_state_test
def test_gossip_attester_slashing__reject_index_out_of_range_2_before_unsorted_indices_1(
    spec, state
):
    """
    Test that both index range checks run before the index shape checks.
    Attestation_1 has unsorted indices and attestation_2 has an index out of range.
    """

    def add_faults(spec, state, attester_slashing):
        unsort_indices(spec, attester_slashing.attestation_1)
        indices = [int(index) for index in attester_slashing.attestation_2.attesting_indices]
        attester_slashing.attestation_2.attesting_indices = spec.AttestingIndices(
            data=[*indices, len(get_validators(spec, state))]
        )

    yield from run_reject_two_faults(
        spec,
        state,
        "validator index out of range in indexed attestation 2",
        add_faults=add_faults,
    )


@with_phases([PQ])
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_unsorted_indices_2_before_stark_1(spec, state):
    """
    Test that the index shape checks run before the starks.
    Attestation_1 has no valid stark and attestation_2 has unsorted indices.
    """

    def add_faults(spec, state, attester_slashing):
        unsort_indices(spec, attester_slashing.attestation_2)

    yield from run_reject_two_faults(
        spec,
        state,
        "indexed attestation 2 indices are not sorted and unique",
        signed_1=False,
        add_faults=add_faults,
    )


@with_phases([PQ])
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_invalid_stark_1_before_stark_2(spec, state):
    """
    Test that the stark of attestation_1 is checked before the stark of attestation_2.
    """
    yield from run_reject_two_faults(
        spec, state, "invalid indexed attestation 1 stark", signed_1=False, signed_2=False
    )
