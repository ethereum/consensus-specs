from eth_consensus_specs.test.context import (
    expect_assertion_error,
    fork_epochs_at_genesis,
    spec_configured_state_test,
    with_eip8576_and_later,
)
from eth_consensus_specs.test.helpers.attestations import build_attestation_data
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import IZAR
from eth_consensus_specs.test.helpers.izar.attestations import (
    get_single_attestations,
    next_epoch_with_attestations,
    state_transition_with_attestations,
)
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


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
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
    assert store.attesting_set == spec.create_attesting_set_summary(
        spec.get_attesting_set(state, epoch)
    )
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


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
def test_attesting_set_summary_root(spec, state):
    """
    The summary of an attesting set, with the core list replaced by its root,
    yields the hash tree root of the set, so the set's branch proves it.
    """
    next_epoch(spec, state)
    for epoch in range(spec.get_current_epoch(state) - 1, spec.get_current_epoch(state) + 2):
        attesting_set = spec.get_attesting_set(state, epoch)
        summary = spec.create_attesting_set_summary(attesting_set)
        assert spec.compute_attesting_set_root(summary) == spec.hash_tree_root(attesting_set)
        assert len(summary.orbit) == len(attesting_set.orbit)
    yield "summary", summary


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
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


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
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


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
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


def mark_slashed(spec, store, positions):
    """
    Mark the core members at ``positions`` of ``store`` as slashed, as a core
    root fixed after their slashing would.
    """
    for position in positions:
        member = store.core_members[position].copy()
        member.slashed = True
        store.core_members[position] = member
    store.attesting_set.core_root = spec.hash_tree_root(store.core_members)


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
def test_head_confirmation_ignores_slashed_votes(spec, state):
    """
    The votes of slashed core members add no weight, while their balance still
    counts in the weight on duty: with one member slashed the others confirm,
    with half of them slashed even the votes of all members do not.
    """
    next_epoch(spec, state)
    signed_block = apply_block(spec, state)
    store = bootstrap_store(spec, state, signed_block)
    signed_block = apply_block(spec, state)
    on_duty = sorted(spec.get_slot_core_positions(store, signed_block.message.slot))
    assert len(on_duty) >= 4
    all_votes = confirm_block(spec, state, store, signed_block)

    # A full node leaves the vote of a slashed member out, and the others confirm
    mark_slashed(spec, store, on_duty[:1])
    confirmation = confirm_block(spec, state, store, signed_block)
    signers = sum(len(attestation.signatures) for attestation in confirmation.attestations)
    assert signers == len(on_duty) - 1
    spec.validate_head_confirmation(store, confirmation, state.slot, state.genesis_validators_root)
    yield "confirmation", confirmation

    # Valid votes of slashed members do not help to reach the threshold
    mark_slashed(spec, store, on_duty[: len(on_duty) // 2])
    all_votes.core_root = store.attesting_set.core_root
    expect_assertion_error(
        lambda: spec.validate_head_confirmation(
            store, all_votes, state.slot, state.genesis_validators_root
        )
    )


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
def test_core_update_to_next_epoch(spec, state):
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
    update = spec.create_light_client_core_update(
        state,
        signed_block,
        confirmation,
        core_members_of(spec, state, epoch),
        core_members_of(spec, state, epoch + 1),
        None,
    )
    spec.process_core_update(store, update, state.slot, state.genesis_validators_root)

    assert store.attesting_set == spec.create_attesting_set_summary(
        spec.get_attesting_set(state, epoch + 1)
    )
    assert spec.hash_tree_root(store.core_members) == store.attesting_set.core_root
    assert store.seed == spec.get_seed(state, epoch + 1, spec.DOMAIN_BEACON_ATTESTER)
    assert store.header == spec.block_to_light_client_core_header(signed_block)
    yield "update", update


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
def test_core_update_from_bootstrap_header(spec, state):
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
    update = spec.create_light_client_core_update(
        state,
        signed_block,
        confirmation,
        core_members_of(spec, state, epoch),
        core_members_of(spec, state, epoch + 1),
        None,
    )
    spec.process_core_update(store, update, state.slot, state.genesis_validators_root)

    assert store.attesting_set == spec.create_attesting_set_summary(
        spec.get_attesting_set(state, epoch + 1)
    )
    assert spec.hash_tree_root(store.core_members) == store.attesting_set.core_root
    assert store.seed == spec.get_seed(state, epoch + 1, spec.DOMAIN_BEACON_ATTESTER)
    yield "update", update


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
def test_core_update_without_votes_rejected(spec, state):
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
    update = spec.create_light_client_core_update(
        state,
        signed_block,
        confirmation,
        core_members_of(spec, state, epoch),
        core_members_of(spec, state, epoch + 1),
        None,
    )
    expect_assertion_error(
        lambda: spec.process_core_update(store, update, state.slot, state.genesis_validators_root)
    )
    yield "update", update


def run_to_finality(spec, state):
    """
    Apply epochs with full attestations until the state finalizes a
    checkpoint. Return the signed blocks by root and the last block, the
    checkpoint block of the epoch the state is in.
    """
    blocks = {}
    for _ in range(8):
        for signed_block in next_epoch_with_attestations(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        ):
            blocks[spec.hash_tree_root(signed_block.message)] = signed_block
        if state.finalized_checkpoint.root != spec.Bytes32():
            return blocks, signed_block
    raise AssertionError("no finality within eight epochs")


def set_update_with_finality(spec, state, store, signed_block, finalized_block):
    """
    The set update from ``signed_block``, confirmed under ``store``, carrying
    ``finalized_block`` as the finalized header.
    """
    epoch = spec.compute_epoch_at_slot(signed_block.message.slot)
    confirmation = confirm_block(spec, state, store, signed_block)
    return spec.create_light_client_core_update(
        state,
        signed_block,
        confirmation,
        core_members_of(spec, state, epoch),
        core_members_of(spec, state, epoch + 1),
        finalized_block,
    )


def next_update_with_finality(spec, state, blocks, store):
    """
    Apply the first block of the next epoch with attestations and return the
    set update from it, carrying the finalized checkpoint its state records.
    """
    signed_block = state_transition_with_attestations(
        spec, state, fill_cur_epoch=True, fill_prev_epoch=True
    )
    blocks[spec.hash_tree_root(signed_block.message)] = signed_block
    finalized_block = blocks[state.finalized_checkpoint.root]
    update = set_update_with_finality(spec, state, store, signed_block, finalized_block)
    for _ in range(spec.SLOTS_PER_EPOCH - 1):
        later_block = state_transition_with_attestations(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        blocks[spec.hash_tree_root(later_block.message)] = later_block
    return update, finalized_block


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
def test_core_update_with_finality(spec, state):
    """
    A set update proves the finalized checkpoint recorded in the state of its
    attested header. The store starts with the bootstrap header as finalized
    and moves to a later checkpoint once an update records one.
    """
    blocks, checkpoint_block = run_to_finality(spec, state)
    store = bootstrap_store(spec, state, checkpoint_block)
    bootstrap_header = store.finalized_header

    for _ in range(6):
        update, finalized_block = next_update_with_finality(spec, state, blocks, store)
        assert spec.has_finalized_header(update)
        spec.process_core_update(store, update, state.slot, state.genesis_validators_root)
        assert store.finalized_header.beacon.slot >= bootstrap_header.beacon.slot
        if store.finalized_header != bootstrap_header:
            break
    else:
        raise AssertionError("the finalized header never passed the bootstrap header")

    assert store.finalized_header == spec.block_to_light_client_core_header(finalized_block)
    assert spec.hash_tree_root(store.finalized_header.beacon) == spec.hash_tree_root(
        finalized_block.message
    )
    yield "update", update


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
def test_core_update_rejects_wrong_finalized_header(spec, state):
    """
    A finalized header that is not the block of the recorded checkpoint fails
    the finality branch; the same update with the right header passes.
    """
    blocks, checkpoint_block = run_to_finality(spec, state)
    store = bootstrap_store(spec, state, checkpoint_block)
    update, _ = next_update_with_finality(spec, state, blocks, store)

    wrong = update.copy()
    wrong.finalized_header = update.confirmation.attested_header
    expect_assertion_error(
        lambda: spec.process_core_update(store, wrong, state.slot, state.genesis_validators_root)
    )
    spec.process_core_update(store, update, state.slot, state.genesis_validators_root)
    yield "update", wrong


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
def test_core_update_without_finality_keeps_finalized_header(spec, state):
    """
    An update without a finality branch leaves the stored finalized header,
    the bootstrap header, untouched.
    """
    next_epoch(spec, state)
    signed_block = apply_block(spec, state)
    store = bootstrap_store(spec, state, signed_block)
    bootstrap_header = store.finalized_header
    signed_block = apply_block(spec, state)

    update = set_update_with_finality(spec, state, store, signed_block, None)
    assert not spec.has_finalized_header(update)
    spec.process_core_update(store, update, state.slot, state.genesis_validators_root)

    assert store.finalized_header == bootstrap_header
    yield "update", update


@with_eip8576_and_later
@spec_configured_state_test(fork_epochs_at_genesis(IZAR))
def test_core_delta_round_trip(spec, state):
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
        slashed=first.slashed,
    )
    target = spec.CoreMembers(data=[changed[0]] + list(changed)[2:])

    delta = spec.create_core_delta(members, target)
    assert list(delta.removed) == [members[1].validator_index]
    assert list(delta.upserted) == [changed[0]]
    assert spec.apply_core_delta(members, delta) == target

    bad = delta.copy()
    bad.upserted.append(members[1])
    expect_assertion_error(lambda: spec.apply_core_delta(members, bad))
    yield "delta", delta
