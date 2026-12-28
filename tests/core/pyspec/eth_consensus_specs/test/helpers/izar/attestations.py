from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_attestation_signature,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


def get_single_attestations(spec, state, data, committee_index, participants=None):
    """
    The signed ``SingleAttestation`` of each member of a committee for
    ``data``, in committee order, or of those in ``participants`` if given.
    """
    committee = spec.get_beacon_committee(state, data.slot, committee_index)
    return [
        spec.SingleAttestation(
            committee_index=committee_index,
            attester_index=index,
            data=data,
            signature=get_attestation_signature(spec, state, data, privkeys[index]),
        )
        for index in committee
        if participants is None or index in participants
    ]


def get_single_attestations_at_slot(spec, state, slot):
    """
    The single attestations that every committee of ``slot`` made on ``state``.
    """
    data = build_attestation_data(spec, state, slot, 0)
    singles = []
    committee_count = spec.get_committee_count_per_slot(state, spec.compute_epoch_at_slot(slot))
    for committee_index in range(committee_count):
        singles += get_single_attestations(spec, state, data, spec.CommitteeIndex(committee_index))
    return singles


def get_proposal_state(spec, state, slot):
    """
    The state that the proposer of ``slot`` builds its block on: ``state``
    processed to ``slot``.
    """
    proposal_state = state.copy()
    spec.process_slots(proposal_state, slot)
    return proposal_state


def get_block_attestations_at_slot(spec, state, proposal_state, slot):
    """
    The attestations that a proposer builds on ``proposal_state``, with
    ``compute_block_attestations``, from the single attestations that every
    committee of ``slot`` made on ``state``.
    """
    singles = get_single_attestations_at_slot(spec, state, slot)
    return spec.compute_block_attestations(proposal_state, singles, [])


def state_transition_with_attestations(spec, state, fill_cur_epoch, fill_prev_epoch, block=None):
    """
    Apply ``block``, or an empty block for the next slot, with the attestations
    of every committee of the slot one epoch back and/or of the last slot, as
    ``state_transition_with_full_block`` does before Izar.
    """
    if block is None:
        block = build_empty_block_for_next_slot(spec, state)
    slots = []
    if fill_cur_epoch and state.slot >= spec.MIN_ATTESTATION_INCLUSION_DELAY:
        slot = state.slot - spec.MIN_ATTESTATION_INCLUSION_DELAY + 1
        if slot >= spec.compute_start_slot_at_epoch(spec.get_current_epoch(state)):
            slots.append(slot)
    if fill_prev_epoch and state.slot >= spec.SLOTS_PER_EPOCH:
        slots.append(state.slot - spec.SLOTS_PER_EPOCH + 1)
    if len(slots) > 0:
        proposal_state = get_proposal_state(spec, state, block.slot)
    for slot in slots:
        for attestation in get_block_attestations_at_slot(spec, state, proposal_state, slot):
            block.body.attestations.append(attestation)
    return state_transition_and_sign_block(spec, state, block)


def next_epoch_with_attestations(spec, state, fill_cur_epoch, fill_prev_epoch):
    """
    Apply a block with attestations in every slot of the next epoch, and return
    the blocks.
    """
    assert state.slot % spec.SLOTS_PER_EPOCH == 0
    return [
        state_transition_with_attestations(spec, state, fill_cur_epoch, fill_prev_epoch)
        for _ in range(spec.SLOTS_PER_EPOCH)
    ]
