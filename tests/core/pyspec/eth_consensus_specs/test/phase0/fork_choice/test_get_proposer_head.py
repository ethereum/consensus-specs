from eth_utils import encode_hex

from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_to,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestations_at_slot,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.constants import (
    ALTAIR,
    GLOAS,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attester_slashing,
    apply_next_epoch_with_attestations,
    apply_next_slots_with_attestations,
    get_genesis_forkchoice_store_and_block,
    on_tick_and_append_step,
    output_store_checks,
    tick_and_add_block,
    tick_and_run_on_attestation,
)
from eth_consensus_specs.test.helpers.forks import is_post_fulu
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    next_slot,
    state_transition_and_sign_block,
)


@with_all_phases_from_to(ALTAIR, GLOAS)
@spec_state_test
def test_basic_is_head_root(spec, state):
    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    assert store.time_ms == current_time_ms

    # On receiving a block of `GENESIS_SLOT + 1` slot
    block = build_empty_block_for_next_slot(spec, state)
    signed_block = state_transition_and_sign_block(spec, state, block)
    yield from tick_and_add_block(spec, store, signed_block, test_steps)
    head = spec.get_head(store)
    assert head.root == signed_block.message.hash_tree_root()

    # Proposing next slot
    next_slot(spec, state)
    slot = state.slot

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    proposer_head = spec.get_proposer_head(store, head, slot)
    assert proposer_head.root == head.root

    output_store_checks(spec, store, test_steps)
    test_steps.append(
        {
            "checks": {
                "get_proposer_head": encode_hex(proposer_head.root),
            }
        }
    )

    yield "steps", test_steps


def _run_is_parent_root(spec, state, at_epoch_boundary):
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
    assert state.finalized_checkpoint.epoch == store.finalized_checkpoint.epoch == 2

    if at_epoch_boundary:
        # Align the proposal slot with the next epoch boundary. Four slots are
        # consumed below: one initial block, the parent, the late head, and the proposal.
        state, store, _ = yield from apply_next_slots_with_attestations(
            spec,
            state,
            store,
            spec.SLOTS_PER_EPOCH - 4,
            fill_cur_epoch=True,
            fill_prev_epoch=True,
            test_steps=test_steps,
        )

    if at_epoch_boundary:
        # Include enough attestations before the parent to keep finalization healthy
        # without changing FFG information in the late head.
        state, store, _ = yield from apply_next_slots_with_attestations(
            spec,
            state,
            store,
            1,
            fill_cur_epoch=True,
            fill_prev_epoch=True,
            test_steps=test_steps,
        )
    else:
        # Make an empty block
        block = build_empty_block_for_next_slot(spec, state)
        signed_block = state_transition_and_sign_block(spec, state, block)
        yield from tick_and_add_block(spec, store, signed_block, test_steps)

    # Fill a slot (parent)
    state, store, signed_parent_block = yield from apply_next_slots_with_attestations(
        spec, state, store, 1, fill_cur_epoch=True, fill_prev_epoch=True, test_steps=test_steps
    )

    # Fill a slot with attestations to its parent
    block = build_empty_block_for_next_slot(spec, state)
    parent_block_slot = block.slot - 1
    block.body.attestations = spec.Attestations(
        data=get_valid_attestations_at_slot(
            state,
            spec,
            parent_block_slot,
        )
    )
    signed_block = state_transition_and_sign_block(spec, state, block)

    # Make the head block late
    # Round up to nearest second
    attestation_due_ms = spec.get_attestation_due_ms()
    attesting_cutoff = spec.milliseconds_to_seconds(attestation_due_ms - 1) + 1
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    current_time_ms += spec.seconds_to_milliseconds(attesting_cutoff)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    assert store.time_ms == current_time_ms

    yield from tick_and_add_block(spec, store, signed_block, test_steps)

    # Check conditions
    head = spec.get_head(store)
    head_block = store.blocks[head.root]
    parent_root = head_block.parent_root
    assert parent_root == signed_parent_block.message.hash_tree_root()
    parent_block = store.blocks[parent_root]

    # Proposing next slot
    next_slot(spec, state)
    slot = state.slot

    # Add attestations to the parent block
    attestations = get_valid_attestations_at_slot(
        state,
        spec,
        slot_to_attest=slot - 1,
        beacon_block_root=parent_root,
    )
    for attestation in attestations:
        yield from tick_and_run_on_attestation(spec, store, attestation, test_steps)

    # The conditions in `get_proposer_head`
    assert spec.is_head_late(store, head.root)
    if at_epoch_boundary:
        assert slot % spec.SLOTS_PER_EPOCH == 0
    else:
        assert slot % spec.SLOTS_PER_EPOCH != 0
    if is_post_fulu(spec):
        assert not hasattr(spec, "is_shuffling_stable")
    else:
        assert spec.is_shuffling_stable(slot) == (not at_epoch_boundary)
    assert spec.is_ffg_competitive(store, head.root, parent_root)
    assert spec.is_finalization_ok(store, slot)
    assert spec.is_proposing_on_time(store)

    parent_slot_ok = parent_block.slot + 1 == head_block.slot
    current_time_ok = head_block.slot + 1 == slot
    single_slot_reorg = parent_slot_ok and current_time_ok
    assert single_slot_reorg

    assert spec.is_head_weak(store, head.root)
    assert spec.is_parent_strong(store, head.root)

    proposer_head = spec.get_proposer_head(store, head, state.slot)
    expect_reorg = not at_epoch_boundary or is_post_fulu(spec)
    expected_root = parent_root if expect_reorg else head.root
    assert proposer_head.root == expected_root

    output_store_checks(spec, store, test_steps)
    test_steps.append(
        {
            "checks": {
                "get_proposer_head": encode_hex(proposer_head.root),
            }
        }
    )

    yield "steps", test_steps


@with_all_phases_from_to(ALTAIR, GLOAS)
@spec_state_test
def test_basic_is_parent_root(spec, state):
    yield from _run_is_parent_root(spec, state, at_epoch_boundary=False)


@with_all_phases_from_to(ALTAIR, GLOAS)
@spec_state_test
def test_epoch_boundary(spec, state):
    yield from _run_is_parent_root(spec, state, at_epoch_boundary=True)


@with_all_phases_from_to(ALTAIR, GLOAS)
@spec_state_test
def test_equivocating_validators_count_for_head_weight(spec, state):
    """
    The weight of a head counts the equivocating validators of the committees of
    its slot, and no other equivocating validators. Attester slashings of a few
    such validators make a late head strong enough to keep, when every other
    re-org condition holds.
    """
    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)

    # A timely parent
    parent_block = build_empty_block_for_next_slot(spec, state)
    signed_parent_block = state_transition_and_sign_block(spec, state, parent_block)
    yield from tick_and_add_block(spec, store, signed_parent_block, test_steps)
    parent_root = parent_block.hash_tree_root()

    # A head that arrives after the attestation deadline of its slot
    head_block = build_empty_block_for_next_slot(spec, state)
    signed_head_block = state_transition_and_sign_block(spec, state, head_block)
    attestation_due_ms = spec.get_attestation_due_ms()
    attesting_cutoff = spec.milliseconds_to_seconds(attestation_due_ms - 1) + 1
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    current_time_ms += spec.seconds_to_milliseconds(attesting_cutoff)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    yield from tick_and_add_block(spec, store, signed_head_block, test_steps)
    head = spec.get_head(store)
    assert head.root == head_block.hash_tree_root()

    # Just enough validators of the head slot committees to reach the re-org threshold
    head_slot_committee = sorted(
        index
        for committee_index in range(
            spec.get_committee_count_per_slot(state, spec.compute_epoch_at_slot(head_block.slot))
        )
        for index in spec.get_beacon_committee(state, head_block.slot, committee_index)
    )
    justified_state = spec.get_checkpoint_state(store, store.justified_checkpoint)
    reorg_threshold = spec.calculate_committee_fraction(
        justified_state, spec.config.REORG_HEAD_WEIGHT_THRESHOLD
    )
    # All validators have the same effective balance at genesis
    effective_balance = justified_state.validators[head_slot_committee[0]].effective_balance
    assert all(
        validator.effective_balance == effective_balance for validator in justified_state.validators
    )
    equivocator_count = (reorg_threshold + effective_balance - 1) // effective_balance
    equivocating_indices = head_slot_committee[:equivocator_count]

    # Proposing next slot
    next_slot(spec, state)
    slot = state.slot
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)

    # The committees of the parent slot and the other validators of the head slot
    # committees vote for the parent
    attestations = get_valid_attestations_at_slot(
        state, spec, slot_to_attest=parent_block.slot, beacon_block_root=parent_root
    ) + get_valid_attestations_at_slot(
        state,
        spec,
        slot_to_attest=head_block.slot,
        participation_fn=lambda _, __, committee: committee - set(equivocating_indices),
        beacon_block_root=parent_root,
    )
    for attestation in attestations:
        yield from tick_and_run_on_attestation(spec, store, attestation, test_steps)

    # Every condition of the re-org holds, so the proposer builds on the parent
    assert spec.is_head_late(store, head.root)
    if not is_post_fulu(spec):
        assert spec.is_shuffling_stable(slot)
    assert spec.is_ffg_competitive(store, head.root, parent_root)
    assert spec.is_finalization_ok(store, slot)
    assert spec.is_proposing_on_time(store)
    assert parent_block.slot + 1 == head_block.slot
    assert head_block.slot + 1 == slot
    assert store.proposer_boost_root != head.root
    assert spec.is_head_weak(store, head.root)
    assert spec.is_parent_strong(store, head.root)
    assert not spec.is_proposer_equivocation(store, head.root)
    proposer_head = spec.get_proposer_head(store, head, slot)
    assert proposer_head.root == parent_root
    output_store_checks(spec, store, test_steps)
    test_steps.append({"checks": {"get_proposer_head": encode_hex(proposer_head.root)}})

    # All but one of the equivocating validators are slashed for a double vote in the
    # head slot, together with a validator of the current slot that did not vote
    current_slot_validator = spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0))[0]
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec,
        state,
        sorted(equivocating_indices[:-1] + [current_slot_validator]),
        slot=head_block.slot,
        signed_1=True,
        signed_2=True,
    )
    yield from add_attester_slashing(spec, store, attester_slashing, test_steps)
    assert store.equivocating_indices == set(equivocating_indices[:-1] + [current_slot_validator])

    # Only equivocating validators of the head slot committees count, so the head
    # is still weak and the proposer builds on the parent
    assert spec.is_head_weak(store, head.root)
    assert spec.is_parent_strong(store, head.root)
    proposer_head = spec.get_proposer_head(store, head, slot)
    assert proposer_head.root == parent_root
    output_store_checks(spec, store, test_steps)
    test_steps.append({"checks": {"get_proposer_head": encode_hex(proposer_head.root)}})

    # The last equivocating validator of the head slot is slashed too
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec,
        state,
        equivocating_indices[-1:],
        slot=head_block.slot,
        signed_1=True,
        signed_2=True,
    )
    yield from add_attester_slashing(spec, store, attester_slashing, test_steps)

    # Their weight now reaches the threshold, so the head is no longer weak and
    # the proposer builds on the head
    assert not spec.is_head_weak(store, head.root)
    assert spec.is_parent_strong(store, head.root)
    proposer_head = spec.get_proposer_head(store, head, slot)
    assert proposer_head.root == head.root
    output_store_checks(spec, store, test_steps)
    test_steps.append({"checks": {"get_proposer_head": encode_hex(proposer_head.root)}})

    yield "steps", test_steps
