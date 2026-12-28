from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    get_valid_attestations_at_slot,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attester_slashing,
    add_block,
    check_head_against_root,
    get_anchor_root,
    get_genesis_forkchoice_store_and_block,
    on_tick_and_append_step,
    output_head_check,
    tick_and_add_block,
    tick_and_run_on_attestation,
)
from eth_consensus_specs.test.helpers.izar.attesting_set import move_core_to_orbit
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


@with_izar_and_later
@spec_state_test
def test_orbit_votes_carry_no_weight(spec, state):
    """
    Of two blocks at slot 1, the one that loses the tie-break stays behind when
    the orbit members of a committee of the slot vote for it, as fork choice
    weighs only the votes of the core, and becomes the head once the core
    member of that committee votes for it too.
    """
    slot = spec.Slot(1)
    committee_index = spec.CommitteeIndex(0)
    committee = list(spec.get_beacon_committee(state, slot, committee_index))
    assert len(committee) >= 3
    core_voter, orbit_voters = committee[0], committee[1:]
    move_core_to_orbit(spec, state, orbit_voters)
    assert list(spec.get_beacon_committee(state, slot, committee_index)) == committee

    test_steps = []
    genesis_state = state.copy()
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    check_head_against_root(spec, store, get_anchor_root(spec, state))
    output_head_check(spec, store, test_steps)

    # Two blocks at slot 1, added after it, so neither gets the proposer boost
    block_states = []
    signed_blocks = []
    for graffiti in (b"\x00" * 32, b"\x42" * 32):
        block_state = genesis_state.copy()
        block = build_empty_block_for_next_slot(spec, block_state)
        block.body.graffiti = graffiti
        signed_blocks.append(state_transition_and_sign_block(spec, block_state, block))
        block_states.append(block_state)
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, slot + 1)
    on_tick_and_append_step(spec, store, time_ms, test_steps)
    for signed_block in signed_blocks:
        yield from add_block(spec, store, signed_block, test_steps)

    roots = [signed_block.message.hash_tree_root() for signed_block in signed_blocks]
    winner = roots.index(max(roots))
    loser = 1 - winner
    check_head_against_root(spec, store, roots[winner])
    output_head_check(spec, store, test_steps)

    def vote_for_loser(voters):
        return get_valid_attestation(
            spec,
            block_states[loser],
            slot=slot,
            index=committee_index,
            signed=True,
            filter_participant_set=lambda participants: set(voters),
        )

    orbit_attestation = vote_for_loser(orbit_voters)
    assert orbit_attestation.data.beacon_block_root == roots[loser]
    yield from tick_and_run_on_attestation(spec, store, orbit_attestation, test_steps)
    check_head_against_root(spec, store, roots[winner])
    output_head_check(spec, store, test_steps)

    core_attestation = vote_for_loser([core_voter])
    yield from tick_and_run_on_attestation(spec, store, core_attestation, test_steps)
    check_head_against_root(spec, store, roots[loser])
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


def split_validators(spec, state, slot, core_members):
    """
    Leave half of the validators in the core and move the others to the orbit.
    Of the committees of ``slot``, the core keeps ``core_members`` members.
    Return these and the orbit members of the committees.
    """
    committees = []
    for index in range(spec.get_committee_count_per_slot(state, spec.GENESIS_EPOCH)):
        committees += spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index))
    core, orbit = committees[:core_members], committees[core_members:]
    others = [index for index in range(len(state.validators)) if index not in committees]
    half = len(state.validators) // 2
    move_core_to_orbit(spec, state, orbit + others[: half - len(orbit)])
    assert len(spec.get_attesting_set(state, spec.GENESIS_EPOCH).core) == half
    assert len(spec.get_attesting_set(state, spec.GENESIS_EPOCH).orbit) == half
    return core, orbit


def get_stake(state, indices):
    return sum(state.validators[index].effective_balance for index in indices)


@with_izar_and_later
@spec_state_test
def test_proposer_boost_from_core_stake(spec, state):
    """
    The proposer boost is a fraction of the stake of the core. It outweighs one
    vote of the core for the block of the previous slot, whatever the votes of
    the orbit, but not two. With the stake of the orbit it would outweigh two.
    """
    slot = spec.Slot(1)
    core_voters, orbit_voters = split_validators(spec, state, slot, core_members=2)

    test_steps = []
    genesis_state = state.copy()
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block

    # The stake of the core and the orbit is twice that of the core
    boost = spec.get_proposer_score(store)
    assert get_stake(state, core_voters[:1]) < boost < get_stake(state, core_voters) < 2 * boost

    # A block at slot 1 and a boosted sibling at slot 2
    voted_state = genesis_state.copy()
    voted_block = build_empty_block(spec, voted_state, slot=slot)
    signed_voted_block = state_transition_and_sign_block(spec, voted_state, voted_block)
    voted_root = signed_voted_block.message.hash_tree_root()
    yield from tick_and_add_block(spec, store, signed_voted_block, test_steps)
    boosted_block = build_empty_block(spec, genesis_state, slot=slot + 1)
    signed_boosted_block = state_transition_and_sign_block(spec, genesis_state, boosted_block)
    boosted_root = signed_boosted_block.message.hash_tree_root()
    yield from tick_and_add_block(spec, store, signed_boosted_block, test_steps)
    assert store.proposer_boost_root == boosted_root

    for voters, head_root in (
        (orbit_voters, boosted_root),
        (core_voters[:1], boosted_root),
        (core_voters[1:], voted_root),
    ):
        attestations = get_valid_attestations_at_slot(
            voted_state,
            spec,
            slot,
            participation_fn=lambda _slot, _index, committee, voters=voters: (
                committee & set(voters)
            ),
        )
        for attestation in attestations:
            assert attestation.data.beacon_block_root == voted_root
            yield from tick_and_run_on_attestation(spec, store, attestation, test_steps)
        check_head_against_root(spec, store, head_root)
        output_head_check(spec, store, test_steps)

    yield "steps", test_steps


@with_izar_and_later
@spec_state_test
def test_head_weak_despite_orbit_equivocations(spec, state):
    """
    The proposer boost is withheld from a block on a weak parent whose proposer
    equivocated. Equivocating members of the orbit in the committees of the
    parent's slot do not make the parent strong, but one of the core does, as
    the threshold is a fraction of the stake of the core. With the stake of the
    orbit it would be above the stake of one validator.
    """
    slot = spec.Slot(1)
    core_members, orbit_members = split_validators(spec, state, slot, core_members=1)

    # The stake of the core and the orbit is twice that of the core
    threshold = spec.calculate_committee_fraction(state, spec.config.REORG_HEAD_WEIGHT_THRESHOLD)
    assert threshold <= get_stake(state, core_members) < 2 * threshold
    assert 2 * threshold <= get_stake(state, orbit_members)

    test_steps = []
    genesis_state = state.copy()
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block

    # Two timely blocks of the same proposer. The parent is the one that loses
    # the tie-break.
    siblings = []
    for graffiti in (b"\x00" * 32, b"\x42" * 32):
        block_state = genesis_state.copy()
        block = build_empty_block(spec, block_state, slot=slot)
        block.body.graffiti = graffiti
        signed_block = state_transition_and_sign_block(spec, block_state, block)
        siblings.append((signed_block.message.hash_tree_root(), signed_block, block_state))
        yield from tick_and_add_block(spec, store, signed_block, test_steps)
    (parent_root, _, parent_state), (sibling_root, _, _) = sorted(
        siblings, key=lambda sibling: sibling[0]
    )

    state = parent_state.copy()
    block = build_empty_block_for_next_slot(spec, state)
    signed_block = state_transition_and_sign_block(spec, state, block)
    block_root = signed_block.message.hash_tree_root()
    assert block.parent_root == parent_root
    yield from tick_and_add_block(spec, store, signed_block, test_steps)
    assert store.proposer_boost_root == block_root
    check_head_against_root(spec, store, sibling_root)
    output_head_check(spec, store, test_steps)

    for equivocators, head_root in ((orbit_members, sibling_root), (core_members, block_root)):
        attester_slashing = get_valid_attester_slashing_by_indices(
            spec, parent_state, sorted(equivocators), signed_1=True, signed_2=True
        )
        yield from add_attester_slashing(spec, store, attester_slashing, test_steps)
        check_head_against_root(spec, store, head_root)
        output_head_check(spec, store, test_steps)

    yield "steps", test_steps
