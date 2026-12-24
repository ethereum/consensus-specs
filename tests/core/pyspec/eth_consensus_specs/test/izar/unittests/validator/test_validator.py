from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_attestation_signature,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.izar.attestations import (
    get_proposal_state,
    get_single_attestations,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.state import (
    next_slot,
    state_transition_and_sign_block,
)


def apply_block(spec, state):
    """
    Apply a block, so that the attestations of the slot of ``state`` vote for
    a block of their own slot.
    """
    block = build_empty_block_for_next_slot(spec, state)
    state_transition_and_sign_block(spec, state, block)


def get_single_attestation(spec, state, change_data=None, member=0):
    """
    The single attestation that a member of the first committee of the slot of
    ``state`` makes on ``state``, signed after ``change_data`` changed its data.
    """
    data = build_attestation_data(spec, state, state.slot, 0)
    if change_data is not None:
        change_data(data)
    committee_index = spec.CommitteeIndex(0)
    committee = spec.get_beacon_committee(state, data.slot, committee_index)
    single_attestations = get_single_attestations(
        spec, state, data, committee_index, participants={committee[member]}
    )
    return single_attestations[0]


def apply_block_with_single_attestations(spec, state, proposal_state, single_attestations):
    """
    Apply the block of the slot of ``proposal_state`` with the attestations
    that ``compute_block_attestations`` builds, and return the attestations.
    """
    block = build_empty_block(spec, state, slot=proposal_state.slot)
    attestations = spec.compute_block_attestations(proposal_state, single_attestations, [])
    for attestation in attestations:
        block.body.attestations.append(attestation)
    state_transition_and_sign_block(spec, state, block)
    return attestations


def run_invalid_single_attestation_for_block(spec, state, change_data=None, slots=1):
    """
    Check that the proposer ``slots`` slots later leaves out the single
    attestation of the slot of ``state``, after ``change_data`` changed its data.
    """
    apply_block(spec, state)
    single_attestation = get_single_attestation(spec, state, change_data)
    proposal_state = get_proposal_state(spec, state, state.slot + slots)

    assert not spec.is_valid_single_attestation_for_block(proposal_state, single_attestation)
    assert len(spec.compute_block_attestations(proposal_state, [single_attestation], [])) == 0


@with_izar_and_later
@spec_state_test
@always_bls
def test_is_valid_single_attestation_for_block(spec, state):
    """
    Test that a single attestation of the previous slot is valid for the block,
    and that the block with it is valid.
    """
    apply_block(spec, state)
    single_attestation = get_single_attestation(spec, state)
    proposal_state = get_proposal_state(spec, state, state.slot + 1)

    assert spec.is_valid_single_attestation_for_block(proposal_state, single_attestation)
    attestations = apply_block_with_single_attestations(
        spec, state, proposal_state, [single_attestation]
    )
    assert len(attestations) == 1


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__previous_epoch(spec, state):
    """
    Test that a single attestation is still valid for a block one epoch later,
    and that the block with it is valid.
    """
    apply_block(spec, state)
    single_attestation = get_single_attestation(spec, state)
    proposal_state = get_proposal_state(spec, state, state.slot + spec.SLOTS_PER_EPOCH)

    assert spec.is_valid_single_attestation_for_block(proposal_state, single_attestation)
    attestations = apply_block_with_single_attestations(
        spec, state, proposal_state, [single_attestation]
    )
    assert len(attestations) == 1


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__older_than_previous_epoch(spec, state):
    """
    Test that a single attestation is not valid for a block two epochs later,
    whose state no longer holds the attesting set of its epoch.
    """
    run_invalid_single_attestation_for_block(spec, state, slots=2 * spec.SLOTS_PER_EPOCH)


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__future_target_epoch(spec, state):
    """
    Test that a single attestation whose target epoch is after the epoch of the
    block is not valid for the block.
    """

    def change_data(data):
        data.target.epoch += 1

    run_invalid_single_attestation_for_block(spec, state, change_data)


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__target_epoch_not_of_slot(spec, state):
    """
    Test that a single attestation whose target epoch is the epoch after its
    slot's is not valid for a block of that target epoch.
    """

    def change_data(data):
        data.target.epoch += 1

    run_invalid_single_attestation_for_block(spec, state, change_data, slots=spec.SLOTS_PER_EPOCH)


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__slot_of_block(spec, state):
    """
    Test that a single attestation of the slot of the block is not valid for
    the block, which is before its inclusion delay.
    """
    apply_block(spec, state)
    proposal_state = get_proposal_state(spec, state, state.slot + 1)
    single_attestation = get_single_attestation(spec, proposal_state)

    assert not spec.is_valid_single_attestation_for_block(proposal_state, single_attestation)
    assert len(spec.compute_block_attestations(proposal_state, [single_attestation], [])) == 0


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__index_out_of_range(spec, state):
    """
    Test that a single attestation with a data index of 2 is not valid for the
    block.
    """

    def change_data(data):
        data.index = 2

    run_invalid_single_attestation_for_block(spec, state, change_data)


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__same_slot_payload_present(spec, state):
    """
    Test that a single attestation for the block of its own slot with a data
    index of 1 is not valid for the block.
    """

    def change_data(data):
        data.index = 1

    run_invalid_single_attestation_for_block(spec, state, change_data)


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__genesis_slot(spec, state):
    """
    Test that a single attestation of the genesis slot is valid for the block,
    and that the block with it is valid.
    """
    single_attestation = get_single_attestation(spec, state)
    proposal_state = get_proposal_state(spec, state, state.slot + 1)

    assert spec.is_valid_single_attestation_for_block(proposal_state, single_attestation)
    attestations = apply_block_with_single_attestations(
        spec, state, proposal_state, [single_attestation]
    )
    assert len(attestations) == 1


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__genesis_slot_payload_present(spec, state):
    """
    Test that a single attestation of the genesis slot with a data index of 1
    is not valid for the block.
    """

    def change_data(data):
        data.index = 1

    single_attestation = get_single_attestation(spec, state, change_data)
    proposal_state = get_proposal_state(spec, state, state.slot + 1)

    assert not spec.is_valid_single_attestation_for_block(proposal_state, single_attestation)
    assert len(spec.compute_block_attestations(proposal_state, [single_attestation], [])) == 0


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__empty_slot_payload_present(spec, state):
    """
    Test that a single attestation of a slot without a block, with a data
    index of 1, is valid for the block, and that the block with it is valid.
    """

    def change_data(data):
        data.index = 1

    apply_block(spec, state)
    next_slot(spec, state)
    single_attestation = get_single_attestation(spec, state, change_data)
    proposal_state = get_proposal_state(spec, state, state.slot + 1)

    assert spec.is_valid_single_attestation_for_block(proposal_state, single_attestation)
    attestations = apply_block_with_single_attestations(
        spec, state, proposal_state, [single_attestation]
    )
    assert len(attestations) == 1


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__late_block_payload_present(spec, state):
    """
    Test that a single attestation for the block of the slot before its own,
    whose block was late, with a data index of 1, is valid for the block, and
    that the block with it is valid.
    """
    apply_block(spec, state)
    apply_block(spec, state)
    block_root = spec.get_block_root_at_slot(state, state.slot - 1)

    def change_data(data):
        data.beacon_block_root = block_root
        data.index = 1

    single_attestation = get_single_attestation(spec, state, change_data)
    proposal_state = get_proposal_state(spec, state, state.slot + 1)

    assert spec.is_valid_single_attestation_for_block(proposal_state, single_attestation)
    attestations = apply_block_with_single_attestations(
        spec, state, proposal_state, [single_attestation]
    )
    assert len(attestations) == 1


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__wrong_source(spec, state):
    """
    Test that a single attestation whose source is not the justified
    checkpoint is not valid for the block, and that the proposer leaves it out
    of a block that is valid.
    """

    def change_data(data):
        data.source.root = b"\x42" * 32

    apply_block(spec, state)
    single_attestation = get_single_attestation(spec, state)
    wrong_source = get_single_attestation(spec, state, change_data, member=1)
    proposal_state = get_proposal_state(spec, state, state.slot + 1)

    assert not spec.is_valid_single_attestation_for_block(proposal_state, wrong_source)
    attestations = apply_block_with_single_attestations(
        spec, state, proposal_state, [single_attestation, wrong_source]
    )
    assert len(attestations) == 1
    assert attestations[0].data == single_attestation.data


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__wrong_source_previous_epoch(spec, state):
    """
    Test that a single attestation whose source is not the previous justified
    checkpoint is not valid for a block one epoch later.
    """

    def change_data(data):
        data.source.root = b"\x42" * 32

    run_invalid_single_attestation_for_block(spec, state, change_data, slots=spec.SLOTS_PER_EPOCH)


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__committee_index_out_of_range(spec, state):
    """
    Test that a single attestation whose committee index is the number of
    committees of its slot is not valid for the block.
    """
    apply_block(spec, state)
    single_attestation = get_single_attestation(spec, state)
    epoch = single_attestation.data.target.epoch
    single_attestation.committee_index = spec.get_committee_count_per_slot(state, epoch)
    proposal_state = get_proposal_state(spec, state, state.slot + 1)

    assert not spec.is_valid_single_attestation_for_block(proposal_state, single_attestation)
    assert len(spec.compute_block_attestations(proposal_state, [single_attestation], [])) == 0


@with_izar_and_later
@spec_state_test
def test_is_valid_single_attestation_for_block__attester_not_in_committee(spec, state):
    """
    Test that a single attestation signed by a validator outside its committee
    is not valid for the block.
    """
    apply_block(spec, state)
    single_attestation = get_single_attestation(spec, state)
    data = single_attestation.data
    committee = spec.get_beacon_committee(state, data.slot, single_attestation.committee_index)
    outsiders = [index for index in range(len(state.validators)) if index not in committee]
    single_attestation.attester_index = outsiders[0]
    privkey = privkeys[outsiders[0]]
    single_attestation.signature = get_attestation_signature(spec, state, data, privkey)
    proposal_state = get_proposal_state(spec, state, state.slot + 1)

    assert not spec.is_valid_single_attestation_for_block(proposal_state, single_attestation)
    assert len(spec.compute_block_attestations(proposal_state, [single_attestation], [])) == 0
