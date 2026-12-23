from eth_consensus_specs.test.context import (
    expect_assertion_error,
    fork_epochs_at_genesis,
    spec_configured_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.attestations import build_attestation_data
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.attestations import get_single_attestations
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    state_transition_and_sign_block,
)


def core_members_of(spec, state, epoch):
    """
    The ``CoreMembers`` of the attesting set of ``epoch``, recomputed from
    ``state``: valid while no core member's effective balance has changed since
    the set was fixed.
    """
    attesting_set = spec.get_attesting_set(state, epoch)
    members = spec.compute_core_members(state, list(attesting_set.core))
    assert spec.hash_tree_root(members) == attesting_set.core_root
    return members


def apply_block(spec, state):
    """
    Apply an empty block for the next slot and return it signed.
    """
    block = build_empty_block_for_next_slot(spec, state)
    return state_transition_and_sign_block(spec, state, block)


def bootstrap_store(spec, state, signed_block):
    """
    A store initialized from the bootstrap for ``signed_block``, whose
    post-state is ``state``.
    """
    epoch = spec.compute_epoch_at_slot(signed_block.message.slot)
    bootstrap = spec.create_light_client_core_bootstrap(
        state, signed_block, core_members_of(spec, state, epoch)
    )
    trusted_root = spec.hash_tree_root(signed_block.message)
    return spec.initialize_light_client_core_store(trusted_root, bootstrap)


def votes_for_block(spec, state, signed_block, participants=None):
    """
    The single attestations of every committee of the block's slot for the
    block, after it was applied, by every member or by ``participants``.
    """
    slot = signed_block.message.slot
    data = build_attestation_data(spec, state, slot, 0)
    assert data.beacon_block_root == spec.hash_tree_root(signed_block.message)
    singles = []
    committee_count = spec.get_committee_count_per_slot(state, spec.compute_epoch_at_slot(slot))
    for committee_index in range(committee_count):
        singles += get_single_attestations(
            spec, state, data, spec.CommitteeIndex(committee_index), participants
        )
    return singles


def confirm_block(spec, state, store, signed_block, participants=None):
    header = spec.block_to_light_client_core_header(signed_block)
    return spec.create_light_client_head_confirmation(
        header,
        [],
        store.attesting_set,
        store.core_members,
        votes_for_block(spec, state, signed_block, participants),
    )


@with_phases([PQ])
@spec_configured_state_test(fork_epochs_at_genesis(PQ))
def test_bootstrap_from_block(spec, state):
    """
    A bootstrap for a block proves the attesting set of the block's epoch and
    the randao mix that seeds its committees under the block's state root, and
    its members hash to the committed core root.
    """
    next_epoch(spec, state)
    signed_block = apply_block(spec, state)

    store = bootstrap_store(spec, state, signed_block)

    epoch = spec.compute_epoch_at_slot(signed_block.message.slot)
    assert store.attesting_set == spec.get_attesting_set(state, epoch)
    assert spec.hash_tree_root(store.core_members) == store.attesting_set.core_root
    assert store.seed == spec.get_seed(state, epoch, spec.DOMAIN_BEACON_ATTESTER)
    assert store.head == store.header
    assert store.justified is None
    assert store.finalized is None
    yield (
        "bootstrap",
        spec.create_light_client_core_bootstrap(
            state, signed_block, core_members_of(spec, state, epoch)
        ),
    )


@with_phases([PQ])
@spec_configured_state_test(fork_epochs_at_genesis(PQ))
def test_bootstrap_rejects_other_block(spec, state):
    """
    A bootstrap whose header is not the trusted block is rejected.
    """
    next_epoch(spec, state)
    signed_block = apply_block(spec, state)
    epoch = spec.compute_epoch_at_slot(signed_block.message.slot)
    bootstrap = spec.create_light_client_core_bootstrap(
        state, signed_block, core_members_of(spec, state, epoch)
    )

    other_root = spec.hash_tree_root(signed_block.message.body)
    expect_assertion_error(lambda: spec.initialize_light_client_core_store(other_root, bootstrap))
    yield "bootstrap", bootstrap


@with_phases([PQ])
@spec_configured_state_test(fork_epochs_at_genesis(PQ))
def test_head_confirmation_by_slot_committee(spec, state):
    """
    The core members on duty in a slot confirm the block of that slot; their
    votes are grouped by attestation data and weighed against the core weight
    on duty.
    """
    next_epoch(spec, state)
    signed_block = apply_block(spec, state)
    store = bootstrap_store(spec, state, signed_block)
    # Confirm the next block with the stored set
    signed_block = apply_block(spec, state)

    confirmation = confirm_block(spec, state, store, signed_block)
    spec.process_head_confirmation(store, confirmation, state.slot, state.genesis_validators_root)

    assert store.head == spec.block_to_light_client_core_header(signed_block)
    on_duty = spec.get_slot_core_positions(store, signed_block.message.slot)
    signers = sum(len(attestation.signatures) for attestation in confirmation.attestations)
    assert signers == len(on_duty) > 0
    yield "confirmation", confirmation


@with_phases([PQ])
@spec_configured_state_test(fork_epochs_at_genesis(PQ))
def test_head_confirmation_below_threshold(spec, state):
    """
    Votes of fewer than two thirds of the core weight on duty do not confirm,
    and a vote of a core member that is not on duty in the slot does not count.
    """
    next_epoch(spec, state)
    signed_block = apply_block(spec, state)
    store = bootstrap_store(spec, state, signed_block)
    signed_block = apply_block(spec, state)

    on_duty = spec.get_slot_core_positions(store, signed_block.message.slot)
    on_duty_indices = [store.core_members[position].validator_index for position in on_duty]
    half = on_duty_indices[: len(on_duty_indices) // 2]
    confirmation = confirm_block(spec, state, store, signed_block, participants=half)
    expect_assertion_error(
        lambda: spec.validate_head_confirmation(
            store, confirmation, state.slot, state.genesis_validators_root
        )
    )

    # A vote outside the duty does not count, however valid its signature
    off_duty = [
        member.validator_index
        for member in store.core_members
        if member.validator_index not in on_duty_indices
    ]
    if len(off_duty) > 0:
        full = confirm_block(spec, state, store, signed_block)
        forged = full.copy()
        attestation = forged.attestations[0]
        position = next(
            position
            for position, member in enumerate(store.core_members)
            if member.validator_index == off_duty[0]
        )
        attestation.participation[position] = True
        attestation.signatures.append(attestation.signatures[0])
        expect_assertion_error(
            lambda: spec.validate_head_confirmation(
                store, forged, state.slot, state.genesis_validators_root
            )
        )
    yield "confirmation", confirmation


@with_phases([PQ])
@spec_configured_state_test(fork_epochs_at_genesis(PQ))
def test_core_set_update_to_next_epoch(spec, state):
    """
    A confirmed block of epoch e carries the attesting set of e + 1 and the
    randao mix that seeds its committees in its state; the delta turns the
    stored members into the committed members of e + 1.
    """
    next_epoch(spec, state)
    signed_block = apply_block(spec, state)
    store = bootstrap_store(spec, state, signed_block)
    signed_block = apply_block(spec, state)
    epoch = spec.compute_epoch_at_slot(signed_block.message.slot)

    confirmation = confirm_block(spec, state, store, signed_block)
    update = spec.create_light_client_core_set_update(
        state,
        signed_block,
        confirmation,
        core_members_of(spec, state, epoch),
        core_members_of(spec, state, epoch + 1),
    )
    spec.process_core_set_update(store, update, state.slot, state.genesis_validators_root)

    assert store.attesting_set == spec.get_attesting_set(state, epoch + 1)
    assert spec.hash_tree_root(store.core_members) == store.attesting_set.core_root
    assert store.seed == spec.get_seed(state, epoch + 1, spec.DOMAIN_BEACON_ATTESTER)
    assert store.header == spec.block_to_light_client_core_header(signed_block)
    yield "update", update


@with_phases([PQ])
@spec_configured_state_test(fork_epochs_at_genesis(PQ))
def test_core_set_update_from_bootstrap_header(spec, state):
    """
    The state of the bootstrap header was accepted at initialization, so the
    update that leaves its epoch names that header with a confirmation without
    votes.
    """
    next_epoch(spec, state)
    signed_block = apply_block(spec, state)
    store = bootstrap_store(spec, state, signed_block)
    epoch = spec.compute_epoch_at_slot(signed_block.message.slot)

    confirmation = spec.create_empty_head_confirmation(store.header, store.attesting_set)
    update = spec.create_light_client_core_set_update(
        state,
        signed_block,
        confirmation,
        core_members_of(spec, state, epoch),
        core_members_of(spec, state, epoch + 1),
    )
    spec.process_core_set_update(store, update, state.slot, state.genesis_validators_root)

    assert store.attesting_set == spec.get_attesting_set(state, epoch + 1)
    assert spec.hash_tree_root(store.core_members) == store.attesting_set.core_root
    assert store.seed == spec.get_seed(state, epoch + 1, spec.DOMAIN_BEACON_ATTESTER)
    yield "update", update


@with_phases([PQ])
@spec_configured_state_test(fork_epochs_at_genesis(PQ))
def test_core_set_update_without_votes_rejected(spec, state):
    """
    A confirmation without votes confirms nothing for a block the store has
    not accepted before.
    """
    next_epoch(spec, state)
    signed_block = apply_block(spec, state)
    store = bootstrap_store(spec, state, signed_block)
    signed_block = apply_block(spec, state)
    epoch = spec.compute_epoch_at_slot(signed_block.message.slot)

    header = spec.block_to_light_client_core_header(signed_block)
    confirmation = spec.create_empty_head_confirmation(header, store.attesting_set)
    update = spec.create_light_client_core_set_update(
        state,
        signed_block,
        confirmation,
        core_members_of(spec, state, epoch),
        core_members_of(spec, state, epoch + 1),
    )
    expect_assertion_error(
        lambda: spec.process_core_set_update(
            store, update, state.slot, state.genesis_validators_root
        )
    )
    yield "update", update


@with_phases([PQ])
@spec_configured_state_test(fork_epochs_at_genesis(PQ))
def test_core_set_delta_round_trip(spec, state):
    """
    A delta between two member lists removes, inserts and replaces by validator
    index and reproduces the target list; a delta that removes and upserts the
    same index is rejected.
    """
    epoch = spec.get_current_epoch(state)
    members = core_members_of(spec, state, epoch)
    assert len(members) >= 3
    changed = members.copy()
    first = changed[0]
    changed[0] = spec.CoreMember(
        validator_index=first.validator_index,
        pubkey=first.pubkey,
        effective_balance=first.effective_balance + spec.EFFECTIVE_BALANCE_INCREMENT,
    )
    target = spec.CoreMembers(data=[changed[0]] + list(changed)[2:])

    delta = spec.create_core_set_delta(members, target)
    assert list(delta.removed) == [members[1].validator_index]
    assert list(delta.upserted) == [changed[0]]
    assert spec.apply_core_set_delta(members, delta) == target

    bad = delta.copy()
    bad.upserted.append(members[1])
    expect_assertion_error(lambda: spec.apply_core_set_delta(members, bad))
    yield "delta", delta
