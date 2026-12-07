from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_attestation_signature,
    run_attestation_processing,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.state import next_slot, next_slots


def build_attestation(spec, state, slot, attesters):
    """
    An attestation for ``slot`` by ``attesters``, over the committees that hold
    them, signed in the order of its aggregation bits: by committee index, then
    by position in the committee.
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
    bits = []
    signers = []
    for index in committee_indices:
        for validator_index in committees[index]:
            bits.append(validator_index in attesters)
            if validator_index in attesters:
                signers.append(validator_index)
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
def test_signatures_reordered_across_committees(spec, state):
    """
    The signatures, in the order of the aggregation bits, are verified in the
    order of the attesting indices, which differs when a later committee has
    an attester with a lower index.
    """
    attestation, attesters, signatures = prepare_attestation_across_committees(spec, state)
    higher, lower = attesters
    assert higher > lower
    assert bytes(attestation.signature) == bytes(signatures[higher]) + bytes(signatures[lower])
    indexed_attestation = spec.get_indexed_attestation(state, attestation)
    assert list(indexed_attestation.attesting_indices) == [lower, higher]
    assert bytes(indexed_attestation.signature) == (
        bytes(signatures[lower]) + bytes(signatures[higher])
    )

    yield from run_attestation_processing(spec, state, attestation)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_signatures_reordered_within_committee(spec, state):
    """
    Within a committee, the signatures follow the committee's order, not the
    order of the indices.
    """
    next_slot(spec, state)
    slot, attesters = find_attesters_within_committee(spec, state)
    next_slots(spec, state, slot - state.slot)
    attestation, signatures = build_attestation(spec, state, slot, attesters)
    next_slot(spec, state)
    first, second = attesters
    assert first > second
    assert bytes(attestation.signature) == bytes(signatures[first]) + bytes(signatures[second])

    yield from run_attestation_processing(spec, state, attestation)


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs two committees per slot")
@spec_state_test
@always_bls
def test_invalid_signatures_in_index_order(spec, state):
    """
    Signatures concatenated in the order of the attesting indices, rather than
    of the aggregation bits, are invalid when the orders differ.
    """
    attestation, attesters, signatures = prepare_attestation_across_committees(spec, state)
    higher, lower = attesters
    attestation.signature = spec.XMSSSignatures(
        data=bytes(signatures[lower]) + bytes(signatures[higher])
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
