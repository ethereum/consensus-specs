import random

from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_to,
    with_altair_and_later,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    next_epoch_with_attestations,
)
from eth_consensus_specs.test.helpers.block import (
    apply_empty_block,
    build_empty_block_for_next_slot,
    get_proposer_index_maybe,
)
from eth_consensus_specs.test.helpers.constants import (
    ALTAIR,
    GLOAS,
    MINIMAL,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attestation,
    add_attester_slashing,
    add_block,
    apply_next_epoch_with_attestations,
    apply_next_slots_with_attestations,
    check_head_against_root,
    get_anchor_root,
    get_fork_choice_node,
    get_formatted_head_output,
    get_genesis_forkchoice_store_and_block,
    on_tick_and_append_step,
    output_head_check,
    output_store_checks,
    tick_and_add_block,
    tick_and_run_on_attestation,
)
from eth_consensus_specs.test.helpers.forks import (
    is_post_altair,
    is_post_gloas,
)
from eth_consensus_specs.test.helpers.gloas.state import (
    get_ptc_size,
)
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    next_slots,
    state_transition_and_sign_block,
)


@with_altair_and_later
@spec_state_test
def test_genesis(spec, state):
    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block

    anchor_root = get_anchor_root(spec, state)
    check_head_against_root(spec, store, anchor_root)

    if is_post_gloas(spec):
        # Verify Gloas store fields
        assert hasattr(store, "payloads")
        assert hasattr(store, "payload_timeliness_vote")
        assert hasattr(store, "payload_data_availability_vote")
        # The anchor has no observed payload envelope
        assert anchor_root not in store.payloads
        # The anchor's PTC vote arrays are initialized with no votes cast
        assert anchor_root in store.payload_timeliness_vote
        assert anchor_root in store.payload_data_availability_vote
        assert len(store.payload_timeliness_vote[anchor_root]) == get_ptc_size(spec)
        assert len(store.payload_data_availability_vote[anchor_root]) == get_ptc_size(spec)
        assert all(vote is None for vote in store.payload_timeliness_vote[anchor_root])
        assert all(vote is None for vote in store.payload_data_availability_vote[anchor_root])

        # get_head returns ForkChoiceNode
        head = spec.get_head(store)
        assert isinstance(head, spec.ForkChoiceNode)

    test_steps.append(
        {
            "checks": {
                "genesis_time": int(spec.milliseconds_to_seconds(store.genesis_time_ms)),
                "head": get_formatted_head_output(spec, store),
            }
        }
    )

    yield "steps", test_steps

    if is_post_altair(spec):
        yield (
            "description",
            "meta",
            f"Although it's not phase 0, we may use {spec.fork} spec to start testnets.",
        )


@with_altair_and_later
@spec_state_test
def test_chain_no_attestations(spec, state):
    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block

    anchor_root = get_anchor_root(spec, state)
    check_head_against_root(spec, store, anchor_root)
    output_head_check(spec, store, test_steps)

    # On receiving a block of `GENESIS_SLOT + 1` slot
    block_1 = build_empty_block_for_next_slot(spec, state)
    signed_block_1 = state_transition_and_sign_block(spec, state, block_1)
    yield from tick_and_add_block(spec, store, signed_block_1, test_steps)

    # On receiving a block of next epoch
    block_2 = build_empty_block_for_next_slot(spec, state)
    signed_block_2 = state_transition_and_sign_block(spec, state, block_2)
    yield from tick_and_add_block(spec, store, signed_block_2, test_steps)
    check_head_against_root(spec, store, spec.hash_tree_root(block_2))
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
def test_split_tie_breaker_no_attestations(spec, state):
    test_steps = []
    genesis_state = state.copy()

    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    anchor_root = get_anchor_root(spec, state)
    check_head_against_root(spec, store, anchor_root)
    output_head_check(spec, store, test_steps)

    # Create block at slot 1
    block_1_state = genesis_state.copy()
    block_1 = build_empty_block_for_next_slot(spec, block_1_state)
    signed_block_1 = state_transition_and_sign_block(spec, block_1_state, block_1)

    # Create additional block at slot 1
    block_2_state = genesis_state.copy()
    block_2 = build_empty_block_for_next_slot(spec, block_2_state)
    block_2.body.graffiti = b"\x42" * 32
    signed_block_2 = state_transition_and_sign_block(spec, block_2_state, block_2)

    # Tick time past slot 1 so proposer score boost does not apply
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block_2.slot + 1)
    on_tick_and_append_step(spec, store, time_ms, test_steps)

    yield from add_block(spec, store, signed_block_1, test_steps)
    yield from add_block(spec, store, signed_block_2, test_steps)

    highest_root = max(spec.hash_tree_root(block_1), spec.hash_tree_root(block_2))
    check_head_against_root(spec, store, highest_root)
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
def test_shorter_chain_but_heavier_weight(spec, state):
    test_steps = []
    genesis_state = state.copy()

    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    anchor_root = get_anchor_root(spec, state)
    check_head_against_root(spec, store, anchor_root)
    output_head_check(spec, store, test_steps)

    # build longer tree
    long_state = genesis_state.copy()
    for _ in range(3):
        long_block = build_empty_block_for_next_slot(spec, long_state)
        signed_long_block = state_transition_and_sign_block(spec, long_state, long_block)
        yield from tick_and_add_block(spec, store, signed_long_block, test_steps)

    # build short tree
    short_state = genesis_state.copy()
    short_block = build_empty_block_for_next_slot(spec, short_state)
    short_block.body.graffiti = b"\x42" * 32
    signed_short_block = state_transition_and_sign_block(spec, short_state, short_block)
    yield from tick_and_add_block(spec, store, signed_short_block, test_steps)

    # Since the long chain has higher proposer_score at slot 1, the latest long block is the head
    check_head_against_root(spec, store, spec.hash_tree_root(long_block))

    short_attestation = get_valid_attestation(spec, short_state, short_block.slot, signed=True)
    yield from tick_and_run_on_attestation(spec, store, short_attestation, test_steps)

    check_head_against_root(spec, store, spec.hash_tree_root(short_block))
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
def test_filtered_block_tree(spec, state):
    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    anchor_root = get_anchor_root(spec, state)
    check_head_against_root(spec, store, anchor_root)
    output_head_check(spec, store, test_steps)

    # transition state past initial couple of epochs
    next_epoch(spec, state)
    next_epoch(spec, state)
    # fill in attestations for entire epoch, justifying the recent epoch
    prev_state, signed_blocks, state = next_epoch_with_attestations(
        spec, state, fill_cur_epoch=True, fill_prev_epoch=False
    )
    assert state.current_justified_checkpoint.epoch > prev_state.current_justified_checkpoint.epoch

    # tick time forward and add blocks and attestations to store
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    for signed_block in signed_blocks:
        yield from add_block(spec, store, signed_block, test_steps)

    assert store.justified_checkpoint == state.current_justified_checkpoint

    # the last block in the branch should be the head
    expected_head_root = spec.hash_tree_root(signed_blocks[-1].message)
    check_head_against_root(spec, store, expected_head_root)
    output_head_check(spec, store, test_steps)

    #
    # create branch containing the justified block but not containing enough on
    # chain votes to justify that block
    #

    # build a chain without attestations off of previous justified block
    non_viable_state = store.block_states[store.justified_checkpoint.root].copy()

    # ensure that next wave of votes are for future epoch
    next_epoch(spec, non_viable_state)
    next_epoch(spec, non_viable_state)
    next_epoch(spec, non_viable_state)
    assert spec.get_current_epoch(non_viable_state) > store.justified_checkpoint.epoch

    # create rogue block that will be attested to in this non-viable branch
    rogue_block = build_empty_block_for_next_slot(spec, non_viable_state)
    signed_rogue_block = state_transition_and_sign_block(spec, non_viable_state, rogue_block)

    # create an epoch's worth of attestations for the rogue block
    next_epoch(spec, non_viable_state)
    attestations = []
    for i in range(spec.SLOTS_PER_EPOCH):
        slot = rogue_block.slot + i
        for index in range(
            spec.get_committee_count_per_slot(non_viable_state, spec.compute_epoch_at_slot(slot))
        ):
            attestation = get_valid_attestation(spec, non_viable_state, slot, index, signed=True)
            attestations.append(attestation)

    # tick time forward to be able to include up to the latest attestation
    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, attestations[-1].data.slot + 1
    )
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)

    # include rogue block and associated attestations in the store
    yield from add_block(spec, store, signed_rogue_block, test_steps)

    for attestation in attestations:
        yield from tick_and_run_on_attestation(spec, store, attestation, test_steps)

    # ensure that get_head still returns the head from the previous branch
    check_head_against_root(spec, store, expected_head_root)
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


# This test is skipped in Gloas because the block's slot decides first on weight ties
@with_all_phases_from_to(ALTAIR, GLOAS)
@spec_state_test
def test_proposer_boost_correct_head(spec, state):
    test_steps = []
    genesis_state = state.copy()

    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    anchor_root = get_anchor_root(spec, state)
    check_head_against_root(spec, store, anchor_root)
    output_head_check(spec, store, test_steps)

    # Build block that serves as head ONLY on timely arrival, and ONLY in that slot
    state_1 = genesis_state.copy()
    next_slots(spec, state_1, 3)
    block_1 = build_empty_block_for_next_slot(spec, state_1)
    signed_block_1 = state_transition_and_sign_block(spec, state_1, block_1)

    # Build block that serves as current head, and remains the head after block_1.slot
    state_2 = genesis_state.copy()
    next_slots(spec, state_2, 2)
    block_2 = build_empty_block_for_next_slot(spec, state_2)
    signed_block_2 = state_transition_and_sign_block(spec, state_2.copy(), block_2)
    rng = random.Random(1001)
    while spec.hash_tree_root(block_1) >= spec.hash_tree_root(block_2):
        block_2.body.graffiti = spec.Bytes32(f"{rng.getrandbits(8 * 32):064x}")
        signed_block_2 = state_transition_and_sign_block(spec, state_2.copy(), block_2)
    assert spec.hash_tree_root(block_1) < spec.hash_tree_root(block_2)

    # Tick to block_1 slot time
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block_1.slot)
    on_tick_and_append_step(spec, store, time_ms, test_steps)

    # Process block_2
    yield from add_block(spec, store, signed_block_2, test_steps)
    assert store.proposer_boost_root == spec.Root()
    check_head_against_root(spec, store, spec.hash_tree_root(block_2))

    # Process block_1 on timely arrival
    # The head should temporarily change to block_1
    yield from add_block(spec, store, signed_block_1, test_steps)
    assert store.proposer_boost_root == spec.hash_tree_root(block_1)
    check_head_against_root(spec, store, spec.hash_tree_root(block_1))

    # After block_1.slot, the head should revert to block_2
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block_1.slot + 1)
    on_tick_and_append_step(spec, store, time_ms, test_steps)
    assert store.proposer_boost_root == spec.Root()
    check_head_against_root(spec, store, spec.hash_tree_root(block_2))
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
def test_proposer_boost_excludes_slashed_validators(spec, state):
    # Slash every validator except the block proposers and the slot 1 committee
    proposer_1 = get_proposer_index_maybe(spec, state, state.slot + 1)
    proposer_2 = get_proposer_index_maybe(spec, state, state.slot + 2)
    committee_1 = spec.get_beacon_committee(state, state.slot + 1, spec.CommitteeIndex(0))
    for index in spec.get_active_validator_indices(state, spec.get_current_epoch(state)):
        if index not in committee_1 and index not in (proposer_1, proposer_2):
            spec.slash_validator(state, index)

    test_steps = []
    genesis_state = state.copy()

    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    anchor_root = get_anchor_root(spec, state)
    check_head_against_root(spec, store, anchor_root)
    output_head_check(spec, store, test_steps)

    # Build block_1 at slot 1
    state_1 = genesis_state.copy()
    block_1 = build_empty_block_for_next_slot(spec, state_1)
    signed_block_1 = state_transition_and_sign_block(spec, state_1, block_1)

    # Build block_2 at slot 2, a sibling of block_1
    state_2 = genesis_state.copy()
    next_slots(spec, state_2, 1)
    block_2 = build_empty_block_for_next_slot(spec, state_2)
    signed_block_2 = state_transition_and_sign_block(spec, state_2, block_2)

    # Tick to block_2 slot time, so only block_2 receives the proposer boost
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block_2.slot)
    on_tick_and_append_step(spec, store, time_ms, test_steps)
    yield from add_block(spec, store, signed_block_1, test_steps)
    yield from add_block(spec, store, signed_block_2, test_steps)
    assert store.proposer_boost_root == spec.hash_tree_root(block_2)
    check_head_against_root(spec, store, spec.hash_tree_root(block_2))

    # Attest to block_1 with just enough weight to outweigh the proposer boost
    effective_balance = state.validators[committee_1[0]].effective_balance
    participant_num = spec.get_proposer_score(store) // effective_balance + 1

    # This weight would not outweigh a proposer boost that included slashed validators
    committee_weight = spec.get_total_active_balance(state) // spec.Uint64(spec.SLOTS_PER_EPOCH)
    assert participant_num * effective_balance < (
        committee_weight * spec.config.PROPOSER_SCORE_BOOST // 100
    )

    attestation = get_valid_attestation(
        spec,
        state_1,
        block_1.slot,
        signed=True,
        filter_participant_set=lambda participants: list(participants)[:participant_num],
    )
    yield from tick_and_run_on_attestation(spec, store, attestation, test_steps)
    check_head_against_root(spec, store, spec.hash_tree_root(block_1))
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
def test_justified_checkpoint_state_effective_balance(spec, state):
    """
    When the first slot of the justified epoch is empty, the justified checkpoint
    state is the state of a block from the previous epoch, advanced through the
    epoch transition. Fork choice weighs votes with the effective balances of the
    advanced state, which differ from those of the block's own state.
    """
    justified_epoch = spec.Epoch(2)
    hysteresis_increment = spec.EFFECTIVE_BALANCE_INCREMENT // spec.HYSTERESIS_QUOTIENT
    downward_threshold = hysteresis_increment * spec.HYSTERESIS_DOWNWARD_MULTIPLIER
    dropping_index = spec.ValidatorIndex(len(state.validators) - 1)
    steady_index = spec.ValidatorIndex(len(state.validators) - 2)
    effective_balance = state.validators[dropping_index].effective_balance
    lower_effective_balance = effective_balance - spec.EFFECTIVE_BALANCE_INCREMENT

    # The balance of the dropping validator sits at the downward threshold, so the penalties
    # for its missed epoch 0 attestations, applied at the transition to epoch 2, lower its
    # effective balance by one increment
    state.balances[dropping_index] = effective_balance - downward_threshold
    # The steady validator has one increment less and an equal balance, so its effective
    # balance stays
    state.validators[steady_index].effective_balance = lower_effective_balance
    state.balances[steady_index] = lower_effective_balance

    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    check_head_against_root(spec, store, get_anchor_root(spec, state))
    output_head_check(spec, store, test_steps)

    # The checkpoint block is at the last slot before the justified epoch
    next_slots(spec, state, spec.compute_start_slot_at_epoch(justified_epoch) - 2)
    checkpoint_block = build_empty_block_for_next_slot(spec, state)
    signed_checkpoint_block = state_transition_and_sign_block(spec, state, checkpoint_block)
    yield from tick_and_add_block(spec, store, signed_checkpoint_block, test_steps)
    checkpoint_root = checkpoint_block.hash_tree_root()

    # Leave the first slot of the justified epoch empty and justify the epoch with the others
    next_slots(spec, state, 1)
    state, store, _ = yield from apply_next_slots_with_attestations(
        spec,
        state,
        store,
        spec.SLOTS_PER_EPOCH - 1,
        fill_cur_epoch=True,
        fill_prev_epoch=False,
        test_steps=test_steps,
    )

    # Two blocks at the start of the next epoch
    block_states = []
    signed_blocks = []
    for graffiti in (b"\x00" * 32, b"\x42" * 32):
        block_state = state.copy()
        block = build_empty_block_for_next_slot(spec, block_state)
        block.body.graffiti = graffiti
        signed_blocks.append(state_transition_and_sign_block(spec, block_state, block))
        block_states.append(block_state)

    # Add them after the slots of both votes, so neither block gets the proposer boost
    assignments = {
        index: spec.get_committee_assignment(state, justified_epoch + 1, index)
        for index in (dropping_index, steady_index)
    }
    last_attestation_slot = max(slot for _, _, slot in assignments.values())
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, last_attestation_slot + 1)
    on_tick_and_append_step(spec, store, time_ms, test_steps)
    for signed_block in signed_blocks:
        yield from add_block(spec, store, signed_block, test_steps)

    # The checkpoint block of the previous epoch is the justified root
    assert store.justified_checkpoint == spec.Checkpoint(
        epoch=justified_epoch, root=checkpoint_root
    )

    # The effective balances are equal in the justified checkpoint state only
    checkpoint_validators = spec.get_checkpoint_state(store, store.justified_checkpoint).validators
    block_validators = store.block_states[checkpoint_root].validators
    assert block_validators[dropping_index].effective_balance == effective_balance
    assert checkpoint_validators[dropping_index].effective_balance == lower_effective_balance
    assert block_validators[steady_index].effective_balance == lower_effective_balance
    assert checkpoint_validators[steady_index].effective_balance == lower_effective_balance

    # Without votes, the block with the higher root wins the tie-break
    roots = [signed_block.message.hash_tree_root() for signed_block in signed_blocks]
    winner = roots.index(max(roots))
    loser = 1 - winner
    check_head_against_root(spec, store, roots[winner])
    output_head_check(spec, store, test_steps)

    def vote(index, target):
        _, committee_index, attestation_slot = assignments[index]
        attestation_state = block_states[target].copy()
        next_slots(spec, attestation_state, attestation_slot - attestation_state.slot)
        attestation = get_valid_attestation(
            spec,
            attestation_state,
            slot=attestation_slot,
            index=committee_index,
            signed=True,
            filter_participant_set=lambda participants: {index},
        )
        assert attestation.data.beacon_block_root == roots[target]
        return attestation

    # The vote of the dropping validator alone moves the head to the block that loses the tie-break
    yield from tick_and_run_on_attestation(spec, store, vote(dropping_index, loser), test_steps)
    check_head_against_root(spec, store, roots[loser])
    output_head_check(spec, store, test_steps)

    # The vote of the steady validator weighs as much, so the tie-break decides again
    yield from tick_and_run_on_attestation(spec, store, vote(steady_index, winner), test_steps)
    check_head_against_root(spec, store, roots[winner])
    output_head_check(spec, store, test_steps)
    output_store_checks(spec, store, test_steps, with_viable_for_head_weights=True)

    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
def test_discard_equivocations_on_attester_slashing(spec, state):
    test_steps = []
    genesis_state = state.copy()

    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    anchor_root = get_anchor_root(spec, state)
    check_head_against_root(spec, store, anchor_root)
    output_head_check(spec, store, test_steps)

    # Build block that serves as head before discarding equivocations
    state_1 = genesis_state.copy()
    next_slots(spec, state_1, 2)
    block_1 = build_empty_block_for_next_slot(spec, state_1)
    signed_block_1 = state_transition_and_sign_block(spec, state_1, block_1)

    # Build equivocating attestations to feed to store
    state_eqv = state_1.copy()
    block_eqv = apply_empty_block(spec, state_eqv, state_eqv.slot + 1)
    attestation_eqv = get_valid_attestation(spec, state_eqv, slot=block_eqv.slot, signed=True)

    next_slots(spec, state_1, 1)
    attestation = get_valid_attestation(spec, state_1, slot=block_eqv.slot, signed=True)
    assert spec.is_slashable_attestation_data(attestation.data, attestation_eqv.data)

    indexed_attestation = spec.get_indexed_attestation(state_1, attestation)
    indexed_attestation_eqv = spec.get_indexed_attestation(state_eqv, attestation_eqv)
    attester_slashing = spec.AttesterSlashing(
        attestation_1=indexed_attestation, attestation_2=indexed_attestation_eqv
    )

    # Build block that serves as head after discarding equivocations
    state_2 = genesis_state.copy()
    next_slots(spec, state_2, 3)
    block_2 = build_empty_block_for_next_slot(spec, state_2)
    signed_block_2 = state_transition_and_sign_block(spec, state_2.copy(), block_2)
    rng = random.Random(1001)
    while spec.hash_tree_root(block_1) >= spec.hash_tree_root(block_2):
        block_2.body.graffiti = spec.Bytes32(f"{rng.getrandbits(8 * 32):064x}")
        signed_block_2 = state_transition_and_sign_block(spec, state_2.copy(), block_2)
    assert spec.hash_tree_root(block_1) < spec.hash_tree_root(block_2)

    # Tick to (block_eqv.slot + 2) slot time
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block_eqv.slot + 2)
    on_tick_and_append_step(spec, store, time_ms, test_steps)

    # Process block_1
    yield from add_block(spec, store, signed_block_1, test_steps)
    assert store.proposer_boost_root == spec.Root()
    check_head_against_root(spec, store, spec.hash_tree_root(block_1))

    # Process block_2 head should switch to block_2
    yield from add_block(spec, store, signed_block_2, test_steps)
    assert store.proposer_boost_root == spec.Root()
    check_head_against_root(spec, store, spec.hash_tree_root(block_2))

    # Process attestation
    # The head should change to block_1
    yield from add_attestation(spec, store, attestation, test_steps)
    check_head_against_root(spec, store, spec.hash_tree_root(block_1))

    # Process attester_slashing
    # The head should revert to block_2
    yield from add_attester_slashing(spec, store, attester_slashing, test_steps)
    check_head_against_root(spec, store, spec.hash_tree_root(block_2))
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
def test_discard_equivocations_slashed_validator_censoring(spec, state):
    # Check that the store does not count LMD votes from validators that are slashed in the justified state
    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)

    assert spec.compute_epoch_at_slot(spec.get_current_slot(store)) == 0
    assert state.current_justified_checkpoint.epoch == store.justified_checkpoint.epoch == 0
    assert state.finalized_checkpoint.epoch == store.finalized_checkpoint.epoch == 0

    # We will slash all validators voting at the 2nd slot of epoch 0
    current_slot = spec.get_current_slot(store)
    eqv_slot = current_slot + 1
    eqv_epoch = spec.compute_epoch_at_slot(eqv_slot)
    assert eqv_slot % spec.SLOTS_PER_EPOCH == 1
    assert eqv_epoch == 0
    slashed_validators = []
    comm_count = spec.get_committee_count_per_slot(state, eqv_epoch)
    for comm_index in range(comm_count):
        comm = spec.get_beacon_committee(state, eqv_slot, comm_index)
        slashed_validators += comm
    assert len(slashed_validators) > 0
    # The proposer of the slot must be able to propose
    proposer_state = state.copy()
    spec.process_slots(proposer_state, eqv_slot)
    proposer_index = spec.get_beacon_proposer_index(proposer_state)
    slashed_validators = [index for index in slashed_validators if index != proposer_index]

    # Slash those validators in the state
    for val_index in slashed_validators:
        state.validators[val_index].slashed = True

    # Store this state as the anchor state
    anchor_state = state.copy()
    # Generate an anchor block with correct state root
    anchor_block = spec.BeaconBlock(state_root=anchor_state.hash_tree_root())
    if is_post_gloas(spec):
        anchor_block.body.signed_execution_payload_bid.message = (
            anchor_state.latest_execution_payload_bid
        )
    yield "anchor_state", anchor_state
    yield "anchor_block", anchor_block

    # Get a new store with the anchor state & anchor block
    store = spec.get_forkchoice_store(anchor_state, anchor_block)

    # Now generate the store checks
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, anchor_state.slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    assert store.time_ms == current_time_ms

    # Create two competing blocks at eqv_slot
    next_slots(spec, state, eqv_slot - state.slot - 1)
    assert state.slot == eqv_slot - 1

    state_1 = state.copy()
    block_1 = build_empty_block_for_next_slot(spec, state_1)
    signed_block_1 = state_transition_and_sign_block(spec, state_1, block_1)

    state_2 = state.copy()
    block_2 = build_empty_block_for_next_slot(spec, state_2)
    block_2.body.graffiti = block_2.body.graffiti = b"\x42" * 32
    signed_block_2 = state_transition_and_sign_block(spec, state_2, block_2)

    assert block_1.slot == block_2.slot == eqv_slot

    # Add both blocks to the store
    yield from tick_and_add_block(spec, store, signed_block_1, test_steps)
    yield from tick_and_add_block(spec, store, signed_block_2, test_steps)

    # Find out which block will win in tie breaking
    if spec.hash_tree_root(block_1) < spec.hash_tree_root(block_2):
        block_low_root = block_1.hash_tree_root()
        block_low_root_post_state = state_1
        block_high_root = block_2.hash_tree_root()
    else:
        block_low_root = block_2.hash_tree_root()
        block_low_root_post_state = state_2
        block_high_root = block_1.hash_tree_root()
    assert block_low_root < block_high_root

    # Tick to next slot so proposer boost does not apply
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block_1.slot + 1)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)

    # Check that block with higher root wins
    check_head_against_root(spec, store, block_high_root)

    # Create attestation for block with lower root
    attestation = get_valid_attestation(
        spec, block_low_root_post_state, slot=eqv_slot, index=0, signed=True
    )
    # Check that all attesting validators were slashed in the anchor state
    att_comm = spec.get_beacon_committee(block_low_root_post_state, eqv_slot, 0)
    for i in att_comm:
        assert anchor_state.validators[i].slashed
    # Add attestation to the store
    yield from add_attestation(spec, store, attestation, test_steps)
    # Check that block with higher root still wins
    check_head_against_root(spec, store, block_high_root)
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
def test_voting_source_within_two_epoch(spec, state):
    """
    Check that the store allows for a head block that has:
    - store.voting_source[block_root].epoch != store.justified_checkpoint.epoch, and
    - store.unrealized_justifications[block_root].epoch >= store.justified_checkpoint.epoch, and
    - store.voting_source[block_root].epoch + 2 >= current_epoch, and
    - store.finalized_checkpoint.root == get_checkpoint_block(store, block_root, store.finalized_checkpoint.epoch)
    """
    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    assert store.time_ms == current_time_ms

    next_epoch(spec, state)
    on_tick_and_append_step(
        spec,
        store,
        spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot),
        test_steps,
    )

    # Fill epoch 1 to 3
    for _ in range(3):
        state, store, _ = yield from apply_next_epoch_with_attestations(
            spec, state, store, fill_cur_epoch=True, fill_prev_epoch=True, test_steps=test_steps
        )

    assert spec.compute_epoch_at_slot(spec.get_current_slot(store)) == 4
    assert state.current_justified_checkpoint.epoch == store.justified_checkpoint.epoch == 3
    assert store.finalized_checkpoint.epoch == 2

    # Copy the state to use later
    fork_state = state.copy()

    # Fill epoch 4
    state, store, _ = yield from apply_next_epoch_with_attestations(
        spec, state, store, fill_cur_epoch=True, fill_prev_epoch=True, test_steps=test_steps
    )

    assert spec.compute_epoch_at_slot(spec.get_current_slot(store)) == 5
    assert state.current_justified_checkpoint.epoch == store.justified_checkpoint.epoch == 4
    assert store.finalized_checkpoint.epoch == 3

    # Create a fork from the earlier saved state
    next_epoch(spec, fork_state)
    assert spec.compute_epoch_at_slot(fork_state.slot) == 5
    _, signed_blocks, fork_state = next_epoch_with_attestations(
        spec, fork_state, fill_cur_epoch=True, fill_prev_epoch=True
    )
    # Only keep the blocks from epoch 5, so discard the last generated block
    signed_blocks = signed_blocks[:-1]
    last_fork_block = signed_blocks[-1].message
    assert spec.compute_epoch_at_slot(last_fork_block.slot) == 5

    # Now add the fork to the store
    for signed_block in signed_blocks:
        yield from tick_and_add_block(spec, store, signed_block, test_steps)
    assert spec.compute_epoch_at_slot(spec.get_current_slot(store)) == 5
    assert state.current_justified_checkpoint.epoch == store.justified_checkpoint.epoch == 4
    assert store.finalized_checkpoint.epoch == 3

    # Check that the last block from the fork is the head
    # LMD votes for the competing branch are overwritten so this fork should win
    last_fork_block_root = last_fork_block.hash_tree_root()
    # assert store.voting_source[last_fork_block_root].epoch != store.justified_checkpoint.epoch
    assert (
        store.unrealized_justifications[last_fork_block_root].epoch
        >= store.justified_checkpoint.epoch
    )
    # assert store.voting_source[last_fork_block_root].epoch + 2 >= \
    #     spec.compute_epoch_at_slot(spec.get_current_slot(store))
    assert store.finalized_checkpoint.root == spec.get_checkpoint_block(
        store, last_fork_block_root, store.finalized_checkpoint.epoch
    )
    check_head_against_root(spec, store, last_fork_block_root)

    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
def test_voting_source_beyond_two_epoch(spec, state):
    """
    Check that the store doesn't allow for a head block that has:
    - store.voting_source[block_root].epoch != store.justified_checkpoint.epoch, and
    - store.unrealized_justifications[block_root].epoch >= store.justified_checkpoint.epoch, and
    - store.voting_source[block_root].epoch + 2 < current_epoch, and
    - store.finalized_checkpoint.root == get_checkpoint_block(store, block_root, store.finalized_checkpoint.epoch)
    """
    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    assert store.time_ms == current_time_ms

    next_epoch(spec, state)
    on_tick_and_append_step(
        spec,
        store,
        spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot),
        test_steps,
    )

    # Fill epoch 1 to 3
    for _ in range(3):
        state, store, _ = yield from apply_next_epoch_with_attestations(
            spec, state, store, fill_cur_epoch=True, fill_prev_epoch=True, test_steps=test_steps
        )

    assert spec.compute_epoch_at_slot(spec.get_current_slot(store)) == 4
    assert state.current_justified_checkpoint.epoch == store.justified_checkpoint.epoch == 3
    assert store.finalized_checkpoint.epoch == 2

    # Copy the state to use later
    fork_state = state.copy()

    # Fill epoch 4 and 5
    for _ in range(2):
        state, store, _ = yield from apply_next_epoch_with_attestations(
            spec, state, store, fill_cur_epoch=True, fill_prev_epoch=True, test_steps=test_steps
        )

    assert spec.compute_epoch_at_slot(spec.get_current_slot(store)) == 6
    assert state.current_justified_checkpoint.epoch == store.justified_checkpoint.epoch == 5
    assert store.finalized_checkpoint.epoch == 4

    # Create a fork from the earlier saved state
    for _ in range(2):
        next_epoch(spec, fork_state)
    assert spec.compute_epoch_at_slot(fork_state.slot) == 6
    assert fork_state.current_justified_checkpoint.epoch == 3
    _, signed_blocks, fork_state = next_epoch_with_attestations(
        spec, fork_state, fill_cur_epoch=True, fill_prev_epoch=True
    )
    # Only keep the blocks from epoch 6, so discard the last generated block
    signed_blocks = signed_blocks[:-1]
    last_fork_block = signed_blocks[-1].message
    assert spec.compute_epoch_at_slot(last_fork_block.slot) == 6

    # Store the head before adding the fork to the store
    correct_head = spec.get_head(store).root

    # Now add the fork to the store
    for signed_block in signed_blocks:
        yield from tick_and_add_block(spec, store, signed_block, test_steps)
    assert spec.compute_epoch_at_slot(spec.get_current_slot(store)) == 6
    assert state.current_justified_checkpoint.epoch == store.justified_checkpoint.epoch == 5
    assert store.finalized_checkpoint.epoch == 4

    last_fork_block_root = last_fork_block.hash_tree_root()
    last_fork_block_state = store.block_states[last_fork_block_root]
    assert last_fork_block_state.current_justified_checkpoint.epoch == 3

    # Check that the head is unchanged
    # assert store.voting_source[last_fork_block_root].epoch != store.justified_checkpoint.epoch
    assert (
        store.unrealized_justifications[last_fork_block_root].epoch
        >= store.justified_checkpoint.epoch
    )
    # assert store.voting_source[last_fork_block_root].epoch + 2 < \
    #     spec.compute_epoch_at_slot(spec.get_current_slot(store))
    assert store.finalized_checkpoint.root == spec.get_checkpoint_block(
        store, last_fork_block_root, store.finalized_checkpoint.epoch
    )
    check_head_against_root(spec, store, correct_head)

    yield "steps", test_steps


"""
Note:
We are unable to generate test vectors that check failure of the correct_finalized condition.
We cannot generate a block that:
- has !correct_finalized, and
- has correct_justified, and
- is a descendant of store.justified_checkpoint.root

The block being a descendant of store.justified_checkpoint.root is necessary because
filter_node_tree descends the tree starting at store.justified_checkpoint.root

@with_altair_and_later
@spec_state_test
def test_incorrect_finalized(spec, state):
    # Check that the store doesn't allow for a head block that has:
    # - store.voting_source[block_root].epoch == store.justified_checkpoint.epoch, and
    # - store.finalized_checkpoint.epoch != GENESIS_EPOCH, and
    # - store.finalized_checkpoint.root != get_checkpoint_block(store, block_root, store.finalized_checkpoint.epoch)
    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield 'anchor_state', state
    yield 'anchor_block', anchor_block
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    assert store.time_ms == current_time_ms

    next_epoch(spec, state)
    on_tick_and_append_step(spec, store, spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot), test_steps)

    # Fill epoch 1 to 4
    for _ in range(4):
        state, store, _ = yield from apply_next_epoch_with_attestations(
            spec, state, store, True, True, test_steps=test_steps)

    assert spec.compute_epoch_at_slot(spec.get_current_slot(store)) == 5
    assert state.current_justified_checkpoint.epoch == store.justified_checkpoint.epoch == 4
    assert store.finalized_checkpoint.epoch == 3

    # Identify the fork block as the last block in epoch 4
    fork_block_root = state.latest_block_header.parent_root
    fork_block = store.blocks[fork_block_root]
    assert spec.compute_epoch_at_slot(fork_block.slot) == 4
    # Copy the state to use later
    fork_state = store.block_states[fork_block_root].copy()
    assert spec.compute_epoch_at_slot(fork_state.slot) == 4
    assert fork_state.current_justified_checkpoint.epoch == 3
    assert fork_state.finalized_checkpoint.epoch == 2

    # Create a fork from the earlier saved state
    for _ in range(2):
        next_epoch(spec, fork_state)
    assert spec.compute_epoch_at_slot(fork_state.slot) == 6
    assert fork_state.current_justified_checkpoint.epoch == 4
    assert fork_state.finalized_checkpoint.epoch == 3
    # Fill epoch 6
    signed_blocks = []
    _, signed_blocks_1, fork_state = next_epoch_with_attestations(spec, fork_state, True, False)
    signed_blocks += signed_blocks_1
    assert spec.compute_epoch_at_slot(fork_state.slot) == 7
    # Check that epoch 6 is justified in this fork - it will be used as voting source for the tip of this fork
    assert fork_state.current_justified_checkpoint.epoch == 6
    assert fork_state.finalized_checkpoint.epoch == 3
    # Create a chain in epoch 7 that has new justification for epoch 7
    _, signed_blocks_2, fork_state = next_epoch_with_attestations(spec, fork_state, True, False)
    # Only keep the blocks from epoch 7, so discard the last generated block
    signed_blocks_2 = signed_blocks_2[:-1]
    signed_blocks += signed_blocks_2
    last_fork_block = signed_blocks[-1].message
    assert spec.compute_epoch_at_slot(last_fork_block.slot) == 7

    # Now add the fork to the store
    for signed_block in signed_blocks:
        yield from tick_and_add_block(spec, store, signed_block, test_steps)
    assert spec.compute_epoch_at_slot(spec.get_current_slot(store)) == 7
    assert store.justified_checkpoint.epoch == 6
    assert store.finalized_checkpoint.epoch == 3

    # Fill epoch 5 and 6 in the original chain
    for _ in range(2):
        state, store, signed_head_block = yield from apply_next_epoch_with_attestations(
            spec, state, store, True, False, test_steps=test_steps)

    assert spec.compute_epoch_at_slot(spec.get_current_slot(store)) == 7
    assert state.current_justified_checkpoint.epoch == store.justified_checkpoint.epoch == 6
    assert store.finalized_checkpoint.epoch == 5
    # Store the expected head
    head_root = signed_head_block.message.hash_tree_root()

    # Check that the head is unchanged
    last_fork_block_root = last_fork_block.hash_tree_root()
    assert store.voting_source[last_fork_block_root].epoch == store.justified_checkpoint.epoch
    assert store.finalized_checkpoint.epoch != spec.GENESIS_EPOCH
    finalized_slot = spec.compute_start_slot_at_epoch(store.finalized_checkpoint.epoch)
    assert store.finalized_checkpoint.root != spec.get_checkpoint_block(
        store,
        block_root,
        store.finalized_checkpoint.epoch
    )
    assert spec.get_head(store) != last_fork_block_root
    check_head_against_root(spec, store, head_root)

    yield 'steps', test_steps
"""


def _check_latest_message(spec, store, validator_index, root, epoch, slot):
    latest_message = store.latest_messages[validator_index]
    assert latest_message.root == root
    if is_post_gloas(spec):
        # [Modified in Gloas:EIP7732] latest messages are keyed by slot
        assert latest_message.slot == slot
    else:
        assert latest_message.epoch == epoch


def _setup_two_competing_blocks(spec, state, test_steps):
    """
    Build two competing blocks A and B at slot 1, both children of genesis,
    and add them to the store after slot 1 so that proposer boost does not apply.
    """
    genesis_state = state.copy()

    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    anchor_root = get_anchor_root(spec, state)
    check_head_against_root(spec, store, anchor_root)
    output_head_check(spec, store, test_steps)

    state_a = genesis_state.copy()
    block_a = build_empty_block_for_next_slot(spec, state_a)
    signed_block_a = state_transition_and_sign_block(spec, state_a, block_a)

    state_b = genesis_state.copy()
    block_b = build_empty_block_for_next_slot(spec, state_b)
    block_b.body.graffiti = b"\x42" * 32
    signed_block_b = state_transition_and_sign_block(spec, state_b, block_b)

    # Tick past slot 1 so proposer score boost does not apply
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block_a.slot + 1)
    on_tick_and_append_step(spec, store, time_ms, test_steps)

    return store, anchor_block, state_a, signed_block_a, state_b, signed_block_b


@with_altair_and_later
@spec_state_test
def test_latest_message_replaced_by_next_epoch_vote(spec, state):
    """
    A set of validators votes for block A in epoch 0, then for the competing
    block B in epoch 1. The later vote has a higher target epoch, so it replaces
    the earlier one and the head moves from A to B.
    """
    test_steps = []
    store, anchor_block, state_a, signed_block_a, state_b, signed_block_b = (
        _setup_two_competing_blocks(spec, state, test_steps)
    )
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    yield from add_block(spec, store, signed_block_a, test_steps)
    yield from add_block(spec, store, signed_block_b, test_steps)
    root_a = signed_block_a.message.hash_tree_root()
    root_b = signed_block_b.message.hash_tree_root()

    # Epoch 0: the slot 1 committee votes for A
    attestation_a = get_valid_attestation(spec, state_a, slot=1, signed=True)
    voters = set(spec.get_attesting_indices(state_a, attestation_a))
    assert len(voters) > 0
    yield from tick_and_run_on_attestation(spec, store, attestation_a, test_steps)

    check_head_against_root(spec, store, root_a)
    output_head_check(spec, store, test_steps)

    # Epoch 1: the same validators vote for B at their epoch 1 committee slots
    epoch_1_state = state_b.copy()
    spec.process_slots(epoch_1_state, spec.compute_start_slot_at_epoch(1))
    assignments = {}
    for validator_index in voters:
        _, committee_index, slot = spec.get_committee_assignment(
            epoch_1_state, spec.Epoch(1), validator_index
        )
        assignments.setdefault((slot, committee_index), set()).add(validator_index)

    vote_slots = {}
    for slot, committee_index in sorted(assignments):
        participants = assignments[(slot, committee_index)]
        for validator_index in participants:
            vote_slots[validator_index] = slot
        attesting_state = epoch_1_state.copy()
        if attesting_state.slot < slot:
            spec.process_slots(attesting_state, slot)
        attestation_b = get_valid_attestation(
            spec,
            attesting_state,
            slot=slot,
            index=committee_index,
            beacon_block_root=root_b,
            filter_participant_set=lambda committee, p=participants: committee & p,
            signed=True,
        )
        yield from tick_and_run_on_attestation(spec, store, attestation_b, test_steps)

    for validator_index in voters:
        _check_latest_message(
            spec, store, validator_index, root_b, epoch=1, slot=vote_slots[validator_index]
        )

    check_head_against_root(spec, store, root_b)
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
def test_latest_message_not_replaced_by_same_epoch_vote(spec, state):
    """
    A set of validators votes for block A in epoch 0, then votes again for the
    competing block B in the same epoch. The second vote does not have a higher
    target epoch, so it is ignored by fork choice and the head stays on A.
    """
    test_steps = []
    store, anchor_block, state_a, signed_block_a, state_b, signed_block_b = (
        _setup_two_competing_blocks(spec, state, test_steps)
    )
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    yield from add_block(spec, store, signed_block_a, test_steps)
    yield from add_block(spec, store, signed_block_b, test_steps)
    root_a = signed_block_a.message.hash_tree_root()
    root_b = signed_block_b.message.hash_tree_root()

    # Epoch 0: the slot 1 committee votes for A
    attestation_a = get_valid_attestation(spec, state_a, slot=1, signed=True)
    voters = set(spec.get_attesting_indices(state_a, attestation_a))
    assert len(voters) > 0
    yield from tick_and_run_on_attestation(spec, store, attestation_a, test_steps)

    check_head_against_root(spec, store, root_a)
    output_head_check(spec, store, test_steps)

    # Still epoch 0: the same committee votes for B
    attestation_b = get_valid_attestation(
        spec, state_b, slot=1, beacon_block_root=root_b, signed=True
    )
    assert set(spec.get_attesting_indices(state_b, attestation_b)) == voters
    yield from tick_and_run_on_attestation(spec, store, attestation_b, test_steps)

    for validator_index in voters:
        _check_latest_message(spec, store, validator_index, root_a, epoch=0, slot=1)

    check_head_against_root(spec, store, root_a)
    output_head_check(spec, store, test_steps)

    yield "steps", test_steps


def _run_balancing_attack(spec, state, adversary_above_proposer_boost, test_steps):
    """
    Balancing attack against LMD GHOST (Neu, Tas, Tse). Two sibling blocks L and R
    at slot 1 are kept at exactly equal weight by splitting the slot 1 committee.
    The slot 2 proposer builds a timely block X on the tie-break loser, so only
    proposer boost can make X the head. The adversary then releases withheld slot 1
    votes for the other branch, with weight either below or above the boost.
    """
    genesis_state = state.copy()
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    check_head_against_root(spec, store, get_anchor_root(spec, state))
    output_head_check(spec, store, test_steps)

    # Sibling blocks L and R at slot 1
    state_l = genesis_state.copy()
    signed_block_l = state_transition_and_sign_block(
        spec, state_l, build_empty_block_for_next_slot(spec, state_l)
    )
    state_r = genesis_state.copy()
    block_r = build_empty_block_for_next_slot(spec, state_r)
    block_r.body.graffiti = b"\x42" * 32
    signed_block_r = state_transition_and_sign_block(spec, state_r, block_r)

    # Receive both at the start of slot 2, so neither gets proposer boost
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, spec.Slot(2))
    on_tick_and_append_step(spec, store, time_ms, test_steps)
    yield from add_block(spec, store, signed_block_l, test_steps)
    yield from add_block(spec, store, signed_block_r, test_steps)

    # P loses the root tie-break and O wins it
    root_l = signed_block_l.message.hash_tree_root()
    root_r = signed_block_r.message.hash_tree_root()
    if root_l < root_r:
        root_p, state_p, root_o, state_o = root_l, state_l, root_r, state_r
    else:
        root_p, state_p, root_o, state_o = root_r, state_r, root_l, state_l

    # Split the slot 1 committees: k honest votes for each branch, the rest withheld
    def _slot_committees(attesting_state, slot):
        epoch = spec.compute_epoch_at_slot(slot)
        committee_count = spec.get_committee_count_per_slot(attesting_state, epoch)
        return [
            (index, set(spec.get_beacon_committee(attesting_state, slot, index)))
            for index in range(committee_count)
        ]

    def _attestations(attesting_state, slot, root, participants):
        # One attestation per committee that has participants
        attestations = []
        for index, committee in _slot_committees(attesting_state, slot):
            if committee & participants:
                attestations.append(
                    get_valid_attestation(
                        spec,
                        attesting_state,
                        slot=slot,
                        index=index,
                        beacon_block_root=root,
                        filter_participant_set=lambda c, p=participants: c & p,
                        signed=True,
                    )
                )
        return attestations

    slot_1_validators = sorted(
        v for _, committee in _slot_committees(state_o, spec.Slot(1)) for v in committee
    )
    balance = state.validators[slot_1_validators[0]].effective_balance
    assert all(state.validators[i].effective_balance == balance for i in slot_1_validators)
    proposer_score = spec.calculate_committee_fraction(state, spec.config.PROPOSER_SCORE_BOOST)
    if adversary_above_proposer_boost:
        adversary_count = proposer_score // balance + 1
        assert adversary_count * balance > proposer_score
    else:
        adversary_count = (proposer_score - 1) // balance
        assert 0 < adversary_count * balance < proposer_score
    k = (len(slot_1_validators) - adversary_count) // 2
    assert k > 0
    honest_p = set(slot_1_validators[:k])
    honest_o = set(slot_1_validators[k : 2 * k])
    adversary = set(slot_1_validators[2 * k : 2 * k + adversary_count])
    assert len(adversary) == adversary_count

    for attestation in _attestations(state_p, spec.Slot(1), root_p, honest_p):
        yield from add_attestation(spec, store, attestation, test_steps)
    for attestation in _attestations(state_o, spec.Slot(1), root_o, honest_o):
        yield from add_attestation(spec, store, attestation, test_steps)

    # Balanced: equal weight, so the head is decided by the root tie-break
    assert spec.get_weight(store, get_fork_choice_node(spec, root_p)) == spec.get_weight(
        store, get_fork_choice_node(spec, root_o)
    )
    check_head_against_root(spec, store, root_o)
    output_head_check(spec, store, test_steps)

    # A timely block X on P at slot 2 receives proposer boost, which breaks the tie
    state_x = state_p.copy()
    signed_block_x = state_transition_and_sign_block(
        spec, state_x, build_empty_block_for_next_slot(spec, state_x)
    )
    root_x = signed_block_x.message.hash_tree_root()
    yield from add_block(spec, store, signed_block_x, test_steps)
    assert store.proposer_boost_root == root_x
    check_head_against_root(spec, store, root_x)
    output_head_check(spec, store, test_steps)

    # Still in slot 2, the adversary releases its withheld votes for O
    for attestation in _attestations(state_o, spec.Slot(1), root_o, adversary):
        yield from add_attestation(spec, store, attestation, test_steps)
    if adversary_above_proposer_boost:
        check_head_against_root(spec, store, root_o)
        output_head_check(spec, store, test_steps)
        return

    check_head_against_root(spec, store, root_x)
    output_head_check(spec, store, test_steps)

    # The slot 2 committee saw X as head and votes for it. After the boost expires
    # in slot 3, these votes keep X as head and the balance is broken.
    slot_2_validators = set().union(*(c for _, c in _slot_committees(state_x, spec.Slot(2))))
    for attestation in _attestations(state_x, spec.Slot(2), root_x, slot_2_validators):
        yield from tick_and_run_on_attestation(spec, store, attestation, test_steps)
    assert spec.get_current_slot(store) == 3
    assert store.proposer_boost_root == spec.Root()
    check_head_against_root(spec, store, root_x)
    output_head_check(spec, store, test_steps)


@with_altair_and_later
@spec_state_test
def test_balancing_attack_adversary_below_proposer_boost(spec, state):
    test_steps = []
    yield from _run_balancing_attack(
        spec, state, adversary_above_proposer_boost=False, test_steps=test_steps
    )
    yield "steps", test_steps


@with_altair_and_later
@spec_state_test
def test_balancing_attack_adversary_above_proposer_boost(spec, state):
    test_steps = []
    yield from _run_balancing_attack(
        spec, state, adversary_above_proposer_boost=True, test_steps=test_steps
    )
    yield "steps", test_steps
