from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.fork_choice import (
    add_block,
    check_head_against_root,
    get_anchor_root,
    get_genesis_forkchoice_store_and_block,
    on_tick_and_append_step,
    output_head_check,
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
