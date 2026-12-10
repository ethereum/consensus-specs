from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_attestation_signature,
    get_parent_slot,
    run_attestation_processing,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.state import (
    next_slot,
    next_slots,
    state_transition_and_sign_block,
)


def build_attestation(spec, state, slot, attesters):
    """
    An attestation for ``slot`` by ``attesters``, over the committees that hold
    them, signed in the order of the attester indices.
    """
    data = build_attestation_data(spec, state, slot, 0)
    committee_count = spec.get_committee_count_per_slot(state, spec.compute_epoch_at_slot(slot))
    committees = [
        spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index))
        for index in range(committee_count)
    ]
    committee_indices = [
        index
        for index, committee in enumerate(committees)
        if any(attester in committee for attester in attesters)
    ]
    bits = [
        validator_index in attesters
        for index in committee_indices
        for validator_index in committees[index]
    ]
    signers = sorted(attesters)
    signatures = [
        get_attestation_signature(spec, state, data, privkeys[signer]) for signer in signers
    ]
    attestation = spec.Attestation(
        aggregation_bits=spec.AggregationBits(data=bits),
        data=data,
        signature=spec.XMSSSignatures(data=b"".join(bytes(s) for s in signatures)),
        committee_bits=spec.CommitteeBits(
            data=[index in committee_indices for index in range(spec.MAX_COMMITTEES_PER_SLOT)]
        ),
    )
    return attestation, dict(zip(signers, signatures, strict=True))


def find_attesters_across_committees(spec, state):
    """
    A slot of the current epoch and two of its attesters, one in committee 0
    and one in committee 1, where the one in committee 0 has the larger index,
    so that the order of the aggregation bits is not the order of the indices.
    """
    epoch = spec.get_current_epoch(state)
    assert spec.get_committee_count_per_slot(state, epoch) >= 2
    start = spec.compute_start_slot_at_epoch(epoch)
    for slot in range(max(start, state.slot), start + spec.SLOTS_PER_EPOCH - 1):
        first = spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0))
        second = spec.get_beacon_committee(state, slot, spec.CommitteeIndex(1))
        if max(first) > min(second):
            return spec.Slot(slot), [max(first), min(second)]
    raise AssertionError("no slot with committees out of index order")


def find_attesters_within_committee(spec, state):
    """
    A slot of the current epoch and two members of its committee 0 whose order
    in the committee is not the order of their indices.
    """
    epoch = spec.get_current_epoch(state)
    start = spec.compute_start_slot_at_epoch(epoch)
    for slot in range(max(start, state.slot), start + spec.SLOTS_PER_EPOCH - 1):
        committee = spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0))
        for i in range(len(committee) - 1):
            if committee[i] > committee[i + 1]:
                return spec.Slot(slot), [committee[i], committee[i + 1]]
    raise AssertionError("no committee out of index order")


def prepare_attestation_across_committees(spec, state):
    next_slot(spec, state)
    slot, attesters = find_attesters_across_committees(spec, state)
    next_slots(spec, state, slot - state.slot)
    attestation, signatures = build_attestation(spec, state, slot, attesters)
    next_slot(spec, state)
    return attestation, attesters, signatures


def remove_registration(spec, state, validator_index):
    state.validator_pq_registrations = spec.ValidatorPQRegistrations(
        data=[
            registration
            for registration in state.validator_pq_registrations
            if registration.validator_index != validator_index
        ]
    )


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_signatures_in_index_order_across_committees(spec, state):
    """
    The signatures follow the order of the attesting indices, which differs
    from the order of the aggregation bits when a later committee has an
    attester with a lower index, and pass to the indexed attestation as they
    are.
    """
    attestation, attesters, signatures = prepare_attestation_across_committees(spec, state)
    higher, lower = attesters
    assert higher > lower
    assert bytes(attestation.signature) == bytes(signatures[lower]) + bytes(signatures[higher])
    indexed_attestation = spec.get_indexed_attestation(state, attestation)
    assert list(indexed_attestation.attesting_indices) == [lower, higher]
    assert bytes(indexed_attestation.signature) == (
        bytes(signatures[lower]) + bytes(signatures[higher])
    )

    yield from run_attestation_processing(spec, state, attestation)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_signatures_in_index_order_within_committee(spec, state):
    """
    Within a committee, the signatures follow the order of the indices, not
    the committee's order.
    """
    next_slot(spec, state)
    slot, attesters = find_attesters_within_committee(spec, state)
    next_slots(spec, state, slot - state.slot)
    attestation, signatures = build_attestation(spec, state, slot, attesters)
    next_slot(spec, state)
    first, second = attesters
    assert first > second
    assert bytes(attestation.signature) == bytes(signatures[second]) + bytes(signatures[first])

    yield from run_attestation_processing(spec, state, attestation)


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_invalid_signatures_in_committee_order(spec, state):
    """
    Signatures concatenated in the order of the aggregation bits, rather than
    of the attesting indices, are invalid when the orders differ.
    """
    attestation, attesters, signatures = prepare_attestation_across_committees(spec, state)
    higher, lower = attesters
    attestation.signature = spec.XMSSSignatures(
        data=bytes(signatures[higher]) + bytes(signatures[lower])
    )

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_invalid_signatures_one_byte_short(spec, state):
    attestation, _, _ = prepare_attestation_across_committees(spec, state)
    attestation.signature = spec.XMSSSignatures(data=bytes(attestation.signature)[:-1])

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_invalid_signatures_one_byte_long(spec, state):
    """
    A byte after the signatures of the attesters is rejected, even though each
    signature verifies.
    """
    attestation, _, _ = prepare_attestation_across_committees(spec, state)
    attestation.signature = spec.XMSSSignatures(data=bytes(attestation.signature) + b"\x00")

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_invalid_signature_of_unregistered_attester(spec, state):
    """
    An attester whose registration is gone has no key, so its signature does
    not verify, even though it was made with the key it registered.
    """
    attestation, attesters, _ = prepare_attestation_across_committees(spec, state)
    remove_registration(spec, state, attesters[1])
    assert spec.get_validator_xmss_pubkey(state, attesters[1]) == spec.XMSSPubkey()

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_registrations_out_of_index_order(spec, state):
    """
    Each attester's key is found by its index in the registrations, not by its
    position in the list.
    """
    state.validator_pq_registrations = spec.ValidatorPQRegistrations(
        data=list(reversed(list(state.validator_pq_registrations)))
    )
    attestation, _, _ = prepare_attestation_across_committees(spec, state)

    yield from run_attestation_processing(spec, state, attestation)


@with_phases([PQ])
@spec_state_test
def test_proposer_reward_scales_orbit_attester(spec, state):
    """
    The proposer's reward for an orbit attester is built from its base reward
    multiplied by the orbit's candidates over its size, as its flag rewards
    are; a core attester's is not multiplied.
    """
    next_slot(spec, state)
    slot = state.slot
    epoch = spec.get_current_epoch(state)
    committee = spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0))
    core_attester, orbit_attester = committee[0], committee[1]
    # The same validators attest, so the committees do not change
    attesting_set = spec.get_attesting_set(state, epoch)
    candidates = 7
    state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
        epoch=epoch,
        core=spec.AttestingSetIndices(
            data=[index for index in attesting_set.core if index != orbit_attester]
        ),
        orbit=spec.AttestingSetIndices(data=[orbit_attester]),
        orbit_candidate_count=spec.Uint64(candidates),
    )
    assert spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0)) == committee
    attestation, _ = build_attestation(spec, state, slot, [core_attester, orbit_attester])
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY)
    flags = spec.get_attestation_participation_flag_indices(
        state, attestation.data, state.slot - slot, get_parent_slot(state)
    )
    weight = sum(int(spec.PARTICIPATION_FLAG_WEIGHTS[flag]) for flag in flags)
    numerator = weight * (
        int(spec.get_base_reward(state, core_attester))
        + int(spec.get_base_reward(state, orbit_attester)) * candidates
    )
    denominator = (
        (int(spec.WEIGHT_DENOMINATOR) - int(spec.PROPOSER_WEIGHT))
        * int(spec.WEIGHT_DENOMINATOR)
        // int(spec.PROPOSER_WEIGHT)
    )
    proposer = spec.get_beacon_proposer_index(state)
    pre_balance = int(state.balances[proposer])

    yield from run_attestation_processing(spec, state, attestation)

    assert int(state.balances[proposer]) - pre_balance == numerator // denominator


@with_phases([PQ])
@spec_state_test
def test_proposer_reward_is_eighth_of_attesters_base_reward(spec, state):
    """
    A timely attestation with every flag pays its proposer 8/64 of the
    attesters' base rewards: the flags weigh 56 of 64, over the denominator
    56 * 64 / 8. With the attesters' 56/64, that is their full base reward.
    """
    # A block in the attested slot, so that the head vote is timely
    state_transition_and_sign_block(spec, state, build_empty_block_for_next_slot(spec, state))
    slot = state.slot
    committee = list(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0)))
    attestation, _ = build_attestation(spec, state, slot, committee)
    next_slots(spec, state, spec.MIN_ATTESTATION_INCLUSION_DELAY)
    flags = spec.get_attestation_participation_flag_indices(
        state, attestation.data, state.slot - slot, get_parent_slot(state)
    )
    assert sorted(int(flag) for flag in flags) == [0, 1, 2]
    base_total = sum(int(spec.get_base_reward(state, index)) for index in committee)
    proposer = spec.get_beacon_proposer_index(state)
    pre_balance = int(state.balances[proposer])

    yield from run_attestation_processing(spec, state, attestation)

    assert int(state.balances[proposer]) - pre_balance == base_total * 56 // (56 * 64 // 8)
    assert base_total * 56 // (56 * 64 // 8) == base_total // 8
