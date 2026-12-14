from contextlib import contextmanager

from eth_consensus_specs.test.context import (
    always_bls,
    default_activation_threshold,
    never_bls,
    single_phase,
    spec_state_test,
    spec_test,
    with_custom_state,
    with_matching_spec_config,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    process_attestation,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.pq.attestations import get_single_attestations
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    next_slot,
    state_transition_and_sign_block,
)


@contextmanager
def limits(spec, max_signatures, max_attestations):
    """
    Lower the per-block limits that ``compute_block_attestations`` reads, so
    that the minimal preset's few validators can reach them.
    """
    saved = spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK, spec.MAX_ATTESTATIONS_PQ
    spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK = max_signatures
    spec.MAX_ATTESTATIONS_PQ = max_attestations
    try:
        yield
    finally:
        spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK, spec.MAX_ATTESTATIONS_PQ = saved


@contextmanager
def orbit_limit(spec, max_orbit_signatures):
    """
    Lower the per-block limit on the signatures of the orbit.
    """
    saved = spec.MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK
    spec.MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK = max_orbit_signatures
    try:
        yield
    finally:
        spec.MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK = saved


def prepare_orbit_single_attestations(spec, state):
    """
    The single attestations of committee 0 of the next slot, the first three
    of validators moved from the core to the orbit, which leaves the committees
    as they are.
    """
    next_slot(spec, state)
    head = build_attestation_data(spec, state, state.slot, 0)
    committee = get_fake_single_attestations(spec, state, head, spec.CommitteeIndex(0))
    assert len(committee) >= 4
    orbit = [single.attester_index for single in committee[:3]]
    epoch = spec.get_current_epoch(state)
    attesting_set = spec.get_attesting_set(state, epoch)
    state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
        epoch=epoch,
        core=spec.AttestingSetIndices(
            data=[index for index in attesting_set.core if index not in orbit]
        ),
        orbit=spec.AttestingSetIndices(data=sorted(orbit)),
        orbit_candidate_count=spec.Uint64(7),
    )
    members = spec.get_beacon_committee(state, head.slot, spec.CommitteeIndex(0))
    assert [single.attester_index for single in committee] == list(members)
    return committee


def one_signature_per_test_key_balances(spec):
    """
    1,024 validators, one for each test XMSS key, so that a full epoch makes
    1,024 single attestations. The keys after the first 512 are the builders',
    so these states have no builders.
    """
    return [spec.MAX_EFFECTIVE_BALANCE] * 1024


def bits(bitlist):
    return [bool(bit) for bit in bitlist]


def fake_signature(spec, tag):
    """
    A signature distinct for each ``tag``, for tests that run with XMSS off,
    where every signature verifies.
    """
    return spec.XMSSSignature(
        (int(tag).to_bytes(4, "little") * spec.XMSS_SIGNATURE_SIZE)[: spec.XMSS_SIGNATURE_SIZE]
    )


def get_fake_single_attestations(spec, state, data, committee_index, tag_offset=0):
    """
    The ``SingleAttestation`` of each member of a committee for ``data``, in
    committee order, each with its own fake signature.
    """
    committee = spec.get_beacon_committee(state, data.slot, committee_index)
    return [
        spec.SingleAttestation(
            committee_index=committee_index,
            attester_index=index,
            data=data,
            signature=fake_signature(spec, tag_offset + index + 1),
        )
        for index in committee
    ]


def ordered_signatures(singles):
    """
    The signatures of ``singles`` in the order of their attester indices.
    """
    ordered = sorted(singles, key=lambda single: single.attester_index)
    return [single.signature for single in ordered]


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@never_bls
def test_block_attestations_from_single_attestations(spec, state):
    """
    Single attestations received out of order, from two committees, with two
    votes that differ only in their index and a later repeat with another
    signature, make one attestation per data, in the order each data was first
    seen, whose bits follow committee order and whose signatures are the first
    of each attester, in the order of the indices. The attestations are valid in a
    block, which credits every attester.
    """
    next_slot(spec, state)
    slot = state.slot
    assert spec.get_committee_count_per_slot(state, spec.get_current_epoch(state)) >= 2
    head = build_attestation_data(spec, state, slot, 0)
    other_index = head.copy()
    other_index.index = 1
    committee_0 = get_fake_single_attestations(spec, state, head, spec.CommitteeIndex(0))
    committee_1 = get_fake_single_attestations(spec, state, head, spec.CommitteeIndex(1))
    other = get_fake_single_attestations(
        spec, state, other_index, spec.CommitteeIndex(1), tag_offset=1000
    )[:1]
    repeat = committee_1[1].copy()
    repeat.signature = fake_signature(spec, 2000)
    # The later committee first, then the other vote, then the earlier
    # committee in reverse, then a repeat with another signature
    singles = committee_1[1:] + other + committee_0[::-1] + [repeat]

    attestations = spec.compute_block_attestations(state, singles, [])

    assert [attestation.data for attestation in attestations] == [head, other_index]
    first, second = attestations
    assert spec.get_committee_indices(first.committee_bits) == [0, 1]
    assert bits(first.aggregation_bits) == [True] * len(committee_0) + [False] + [True] * (
        len(committee_1) - 1
    )
    assert list(first.signature) == ordered_signatures(committee_0 + committee_1[1:])
    assert spec.get_committee_indices(second.committee_bits) == [1]
    assert bits(second.aggregation_bits) == [True] + [False] * (len(committee_1) - 1)
    assert list(second.signature) == ordered_signatures(other)

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations(data=attestations)
    state_transition_and_sign_block(spec, state, block)

    for single in committee_0 + committee_1[1:] + other:
        assert state.current_epoch_participation[single.attester_index] != 0


@with_phases([PQ])
@spec_state_test
@always_bls
def test_block_attestations_signatures_in_index_order(spec, state):
    """
    The single attestations of one committee, received in decreasing order of
    their attester indices, make one attestation whose signatures are in
    increasing order, valid in a block. One committee, so the test runs on any
    preset.
    """
    next_slot(spec, state)
    head = build_attestation_data(spec, state, state.slot, 0)
    singles = get_single_attestations(spec, state, head, spec.CommitteeIndex(0))
    assert len(singles) >= 2
    singles.sort(key=lambda single: single.attester_index, reverse=True)

    attestations = spec.compute_block_attestations(state, singles, [])

    assert len(attestations) == 1
    assert list(attestations[0].signature) == ordered_signatures(singles)

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations(data=attestations)
    state_transition_and_sign_block(spec, state, block)

    for single in singles:
        assert state.current_epoch_participation[single.attester_index] != 0


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs committees of at least four")
@spec_state_test
@never_bls
def test_block_attestations_stop_at_limits(spec, state):
    """
    Single attestations beyond the signature limit are left out, as are those
    whose data would need an attestation beyond the attestation limit, while
    later ones with data already included still fit. A repeat takes no room,
    reaching the signature limit leaves no empty attestation, and no single
    attestations make no attestations.
    """
    next_slot(spec, state)
    slot = state.slot
    head = build_attestation_data(spec, state, slot, 0)
    other_head = head.copy()
    other_head.beacon_block_root = spec.Root(b"\x01" * 32)
    committee = get_fake_single_attestations(spec, state, head, spec.CommitteeIndex(0))
    other = get_fake_single_attestations(
        spec, state, other_head, spec.CommitteeIndex(0), tag_offset=1000
    )
    assert len(committee) >= 4
    repeat = committee[0].copy()
    repeat.signature = fake_signature(spec, 2000)

    with limits(spec, max_signatures=3, max_attestations=1):
        attestations = spec.compute_block_attestations(
            state, committee[:1] + other[:1] + [repeat] + committee[1:], []
        )
    assert len(attestations) == 1
    assert attestations[0].data == head
    assert bits(attestations[0].aggregation_bits) == [True] * 3 + [False] * (len(committee) - 3)
    assert list(attestations[0].signature) == ordered_signatures(committee[:3])

    with limits(spec, max_signatures=2, max_attestations=2):
        attestations = spec.compute_block_attestations(state, committee[:2] + other[:1], [])
    assert [attestation.data for attestation in attestations] == [head]
    assert list(attestations[0].signature) == ordered_signatures(committee[:2])

    assert spec.compute_block_attestations(state, [], []) == []


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@never_bls
def test_block_attestations_skip_attester_outside_committee(spec, state):
    """
    A single attestation whose attester is not in its committee, or whose
    committee index is out of range, is skipped: it takes no room and does not
    keep out the attester's valid single attestation that follows.
    """
    next_slot(spec, state)
    slot = state.slot
    committees_per_slot = spec.get_committee_count_per_slot(state, spec.get_current_epoch(state))
    assert committees_per_slot >= 2
    head = build_attestation_data(spec, state, slot, 0)
    committee = get_fake_single_attestations(spec, state, head, spec.CommitteeIndex(0))
    wrong_committee = committee[0].copy()
    wrong_committee.committee_index = spec.CommitteeIndex(1)
    # A committee index one past the last of the slot reaches into the next
    # slot's first committee, so take an attester from there
    next_attester = spec.get_beacon_committee(state, slot + 1, spec.CommitteeIndex(0))[0]
    out_of_range = spec.SingleAttestation(
        committee_index=committees_per_slot,
        attester_index=next_attester,
        data=head,
        signature=fake_signature(spec, 3000),
    )
    assert next_attester in spec.get_beacon_committee(state, slot, committees_per_slot)

    with limits(spec, max_signatures=2, max_attestations=1):
        attestations = spec.compute_block_attestations(
            state, [wrong_committee, out_of_range] + committee, []
        )

    assert len(attestations) == 1
    assert spec.get_committee_indices(attestations[0].committee_bits) == [0]
    assert bits(attestations[0].aggregation_bits) == [True] * 2 + [False] * (len(committee) - 2)
    assert list(attestations[0].signature) == ordered_signatures(committee[:2])


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs committees of at least three")
@spec_state_test
@always_bls
def test_block_attestations_skip_signature_of_other_key(spec, state):
    """
    A single attestation whose signature does not verify against its
    attester's public key in the state, as when another branch gave the
    attester another key, is skipped and takes no room. The attestation made
    of the others is valid.
    """
    next_slot(spec, state)
    head = build_attestation_data(spec, state, state.slot, 0)
    members = spec.get_beacon_committee(state, head.slot, spec.CommitteeIndex(0))
    assert len(members) >= 3
    committee = get_single_attestations(
        spec, state, head, spec.CommitteeIndex(0), participants=members[:3]
    )
    other_key = committee[0].copy()
    other_key.signature = committee[2].signature

    with limits(spec, max_signatures=2, max_attestations=1):
        attestations = spec.compute_block_attestations(state, [other_key] + committee[1:], [])

    assert len(attestations) == 1
    attestation = attestations[0]
    assert bits(attestation.aggregation_bits) == [False, True, True] + [False] * (len(members) - 3)
    assert list(attestation.signature) == ordered_signatures(committee[1:3])

    next_slot(spec, state)
    process_attestation(spec, state, attestation)
    for single in committee[1:3]:
        assert state.current_epoch_participation[single.attester_index] != 0


@with_phases([PQ])
@with_presets(
    [MINIMAL],
    reason="on mainnet, MAX_ATTESTATION_SIGNATURES_PER_BLOCK signatures in at most "
    "MAX_ATTESTATIONS_PQ data need more validators than there are test keys",
)
@spec_test
@with_custom_state(
    balances_fn=one_signature_per_test_key_balances,
    threshold_fn=default_activation_threshold,
    builder_count=0,
)
@single_phase
@with_matching_spec_config()
@never_bls
def test_block_attestations_leave_room_for_attester_slashing(spec, state):
    """
    With 1,024 includable single attestations, more than a block can carry, and
    one attester slashing of one shared index, the attestations fill only the
    signatures the slashing leaves, and the block is valid.
    """
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    singles = []
    for slot in range(
        spec.compute_start_slot_at_epoch(previous_epoch),
        spec.compute_start_slot_at_epoch(previous_epoch + 1),
    ):
        data = build_attestation_data(spec, state, slot, 0)
        for committee_index in range(spec.get_committee_count_per_slot(state, previous_epoch)):
            singles += get_fake_single_attestations(
                spec, state, data, spec.CommitteeIndex(committee_index), tag_offset=len(singles)
            )
    assert len(singles) == 1024
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, [singles[0].attester_index], signed_1=True, signed_2=True
    )

    attestations = spec.compute_block_attestations(state, singles, [attester_slashing])

    block = build_empty_block_for_next_slot(spec, state)
    block.body.attester_slashings.append(attester_slashing)
    block.body.attestations = spec.Attestations(data=attestations)
    # The slashing's two signatures and the attestations' fill the block
    assert spec.get_attestation_signature_count(block.body) == (
        spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    )
    state_transition_and_sign_block(spec, state, block)

    assert state.validators[singles[0].attester_index].slashed


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs committees of at least four")
@spec_state_test
@never_bls
def test_block_attestations_stop_at_orbit_limit(spec, state):
    """
    Once the block holds ``MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK``
    signatures of the orbit, a further single attestation of the orbit is
    skipped, and those of the core that follow still fit. The attestation is
    valid in a block.
    """
    committee = prepare_orbit_single_attestations(spec, state)

    with orbit_limit(spec, 2):
        attestations = spec.compute_block_attestations(state, committee, [])

        assert len(attestations) == 1
        assert bits(attestations[0].aggregation_bits) == [True, True, False] + [True] * (
            len(committee) - 3
        )
        block = build_empty_block_for_next_slot(spec, state)
        block.body.attestations = spec.Attestations(data=attestations)
        assert spec.get_orbit_attestation_signature_count(state, block.body) == 2
        state_transition_and_sign_block(spec, state, block)

    for single in committee[:2] + committee[3:]:
        assert state.current_epoch_participation[single.attester_index] != 0
    assert state.current_epoch_participation[committee[2].attester_index] == 0


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs committees of at least four")
@spec_state_test
@never_bls
def test_invalid_block_over_orbit_limit(spec, state):
    """
    A block whose attestations carry one more signature of the orbit than
    ``MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK`` is invalid, though it is
    within ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``.
    """
    committee = prepare_orbit_single_attestations(spec, state)
    attestations = spec.compute_block_attestations(state, committee, [])
    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations(data=attestations)
    assert spec.get_orbit_attestation_signature_count(state, block.body) == 3
    assert spec.get_attestation_signature_count(block.body) <= (
        spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    )

    with orbit_limit(spec, 2):
        state_transition_and_sign_block(spec, state, block, expect_fail=True)
