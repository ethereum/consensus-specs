from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_izar_and_later,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_attestation_signature,
    get_parent_slot,
    run_attestation_processing,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import MINIMAL
from eth_consensus_specs.test.helpers.keys import privkeys, pubkeys
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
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
        signature=spec.XMSSSignatures(data=signatures),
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


def prepare_attestation_within_committee(spec, state):
    next_slot(spec, state)
    slot, attesters = find_attesters_within_committee(spec, state)
    next_slots(spec, state, slot - state.slot)
    attestation, signatures = build_attestation(spec, state, slot, attesters)
    next_slot(spec, state)
    return attestation, attesters, signatures


def give_legacy_key(spec, state, validator_index):
    state.validators[validator_index].pubkey = spec.compute_legacy_xmss_pubkey(
        pubkeys[validator_index]
    )


@with_izar_and_later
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
    assert list(attestation.signature) == [signatures[lower], signatures[higher]]
    indexed_attestation = spec.get_indexed_attestation(state, attestation)
    assert list(indexed_attestation.attesting_indices) == [lower, higher]
    assert list(indexed_attestation.signature) == [signatures[lower], signatures[higher]]

    yield from run_attestation_processing(spec, state, attestation)


@with_izar_and_later
@spec_state_test
@always_bls
def test_signatures_in_index_order_within_committee(spec, state):
    """
    Within a committee, the signatures follow the order of the indices, not
    the committee's order.
    """
    attestation, attesters, signatures = prepare_attestation_within_committee(spec, state)
    first, second = attesters
    assert first > second
    assert list(attestation.signature) == [signatures[second], signatures[first]]

    yield from run_attestation_processing(spec, state, attestation)


@with_izar_and_later
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_invalid_signatures_in_committee_order(spec, state):
    """
    Signatures listed in the order of the aggregation bits, rather than
    of the attesting indices, are invalid when the orders differ.
    """
    attestation, attesters, signatures = prepare_attestation_across_committees(spec, state)
    higher, lower = attesters
    attestation.signature = spec.XMSSSignatures(data=[signatures[higher], signatures[lower]])

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_izar_and_later
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_invalid_signatures_one_short(spec, state):
    """
    One signature fewer than the attesters, across two committees, is
    rejected.
    """
    attestation, _, _ = prepare_attestation_across_committees(spec, state)
    attestation.signature = spec.XMSSSignatures(data=list(attestation.signature)[:-1])

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_izar_and_later
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_invalid_signatures_one_extra(spec, state):
    """
    A signature after those of the attesters, across two committees, is
    rejected, even though each signature verifies.
    """
    attestation, _, _ = prepare_attestation_across_committees(spec, state)
    signatures = list(attestation.signature)
    attestation.signature = spec.XMSSSignatures(data=signatures + signatures[-1:])

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_izar_and_later
@spec_state_test
@always_bls
def test_invalid_signatures_one_short_within_committee(spec, state):
    """
    One signature fewer than two attesters of one committee is rejected, on
    any preset.
    """
    attestation, _, _ = prepare_attestation_within_committee(spec, state)
    attestation.signature = spec.XMSSSignatures(data=list(attestation.signature)[:-1])

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_izar_and_later
@spec_state_test
@always_bls
def test_invalid_signatures_one_extra_within_committee(spec, state):
    """
    A signature after those of two attesters of one committee is rejected,
    even though each signature verifies, on any preset.
    """
    attestation, _, _ = prepare_attestation_within_committee(spec, state)
    signatures = list(attestation.signature)
    attestation.signature = spec.XMSSSignatures(data=signatures + signatures[-1:])

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_izar_and_later
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_invalid_signature_of_legacy_key_attester(spec, state):
    """
    An attester holding a legacy key has no XMSS secret key, so a signature
    made with another key does not verify.
    """
    attestation, attesters, _ = prepare_attestation_across_committees(spec, state)
    give_legacy_key(spec, state, attesters[1])

    yield from run_attestation_processing(spec, state, attestation, valid=False)


@with_izar_and_later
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
    weight = sum(int(spec.PARTICIPATION_FLAG_WEIGHTS_IZAR[flag]) for flag in flags)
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


@with_izar_and_later
@spec_state_test
def test_proposer_reward_is_eighth_of_attesters_base_reward(spec, state):
    """
    A timely attestation with every flag pays its proposer 8/64 of the
    attesters' base rewards. The flags weigh 56 of 64, and the proposer's
    denominator, 56 * 64 / 8, turns that into 8 of 64. With the attesters' own
    56 of 64, the attestation pays out their full base reward.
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


@with_izar_and_later
@spec_state_test
def test_proposer_reward_scales_previous_epoch_orbit_attester(spec, state):
    """
    For an attestation of the previous epoch, the proposer's reward for an
    attester is scaled by the target epoch's orbit candidate count divided by
    its orbit size: a validator in that orbit but not in the current epoch's
    counts its base reward times that ratio.
    """
    next_epoch(spec, state)
    # The last slot of the target epoch, so the attestation is included in the next
    next_slots(spec, state, spec.SLOTS_PER_EPOCH - 1)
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
    assert spec.get_previous_epoch(state) == epoch
    # The current epoch's orbit does not hold the attester
    assert orbit_attester not in spec.get_attesting_set(state, epoch + 1).orbit
    flags = spec.get_attestation_participation_flag_indices(
        state, attestation.data, state.slot - slot, get_parent_slot(state)
    )
    weight = sum(int(spec.PARTICIPATION_FLAG_WEIGHTS_IZAR[flag]) for flag in flags)
    assert weight > 0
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
