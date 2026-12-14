from eth_consensus_specs.test.context import (
    default_activation_threshold,
    default_balances,
    MINIMAL,
    misc_balances,
    never_bls,
    only_generator,
    single_phase,
    spec_state_test,
    spec_test,
    with_altair_and_later,
    with_custom_state,
    with_electra_and_later,
    with_matching_spec_config,
    with_presets,
)
from eth_consensus_specs.test.helpers.deposits import (
    prepare_deposit_request,
)
from eth_consensus_specs.test.helpers.fast_confirmation import (
    FCRTest,
    get_fork_choice_voter_epoch,
    is_fork_choice_voter,
    Slashing,
)
from eth_consensus_specs.test.helpers.forks import is_post_pq
from eth_consensus_specs.test.helpers.registry import get_validators

"""
Test is_one_confirmed
"""


@only_generator("too slow")
@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_is_one_confirmed_passes_with_full_participation(spec, state):
    """
    Test that is_one_confirmed returns True for a block with 100% participation.

    1. Build chain through epoch 1 with 100% participation to establish balance source
    2. Propose block B with 100% attestations, advance, apply, run FCR
    3. Call is_one_confirmed directly on B and verify it returns True
    4. Inspect the individual terms of the inequality
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 1 to establish balance source
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)

    # Propose block B with 100% attestations — helper handles the full flow
    block_b = fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Verify no empty slot gap (consecutive slots)
    block = store.blocks[block_b]
    parent_block = store.blocks[block.parent_root]
    assert parent_block.slot + 1 == block.slot, "Test requires consecutive slots"

    # Get balance source
    balance_source = spec.get_current_balance_source(fcr_store)

    # Call is_one_confirmed directly
    assert spec.is_one_confirmed(store, balance_source, block_b), (
        "is_one_confirmed should return True with 100% participation"
    )

    # Inspect the individual terms of the inequality
    current_slot = spec.get_current_slot(store)
    node_b = spec.get_node_for_root(block_b)
    support = spec.get_attestation_score(store, node_b, balance_source)
    proposer_score = spec.compute_proposer_score(balance_source)
    maximum_support = spec.compute_committee_weight_between_slots(
        store, balance_source, spec.Slot(parent_block.slot + 1), spec.Slot(current_slot - 1)
    )
    support_discount = spec.get_support_discount(store, balance_source, block_b)
    adversarial_weight = spec.get_adversarial_weight(store, balance_source, block_b)

    # No empty slots → discount must be 0
    assert support_discount == 0, f"Expected 0 discount, got {support_discount}"

    # Verify the integer inequality directly
    lhs = 2 * support + support_discount
    rhs = maximum_support + proposer_score + 2 * adversarial_weight
    assert lhs > rhs, f"Inequality failed: lhs={lhs} vs rhs={rhs}"

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
@never_bls
def test_is_one_confirmed_fails_with_low_participation(spec, state):
    """
    Test that is_one_confirmed returns False when participation is too low.

    With β = 25%, the threshold is roughly 75-80% of committee weight.
    At 50% participation, the observed support is insufficient to rule out
    a competing sibling overtaking the branch.

    1. Build chain through epoch 1 with 100% participation to establish balance source
    2. Propose block B with only 50% attestations, advance, apply, run FCR
    3. Call is_one_confirmed directly on B and verify it returns False
    4. Inspect the terms to verify support is insufficient
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 1 to establish balance source
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)

    # Propose block B with only 50% attestations
    block_b = fcr.next_slot_with_block_and_fast_confirmation(participation_rate=50)

    # Verify no empty slot gap
    block = store.blocks[block_b]
    parent_block = store.blocks[block.parent_root]
    assert parent_block.slot + 1 == block.slot, "Test requires consecutive slots"

    # Get balance source
    balance_source = spec.get_current_balance_source(fcr_store)

    # Call is_one_confirmed directly
    assert not spec.is_one_confirmed(store, balance_source, block_b), (
        "is_one_confirmed should return False with only 50% participation"
    )

    # Inspect the individual terms
    current_slot = spec.get_current_slot(store)
    node_b = spec.get_node_for_root(block_b)
    support = spec.get_attestation_score(store, node_b, balance_source)
    proposer_score = spec.compute_proposer_score(balance_source)
    maximum_support = spec.compute_committee_weight_between_slots(
        store, balance_source, spec.Slot(parent_block.slot + 1), spec.Slot(current_slot - 1)
    )
    support_discount = spec.get_support_discount(store, balance_source, block_b)
    adversarial_weight = spec.get_adversarial_weight(store, balance_source, block_b)

    # Verify the inequality does NOT hold
    lhs = 2 * support + support_discount
    rhs = maximum_support + proposer_score + 2 * adversarial_weight
    assert lhs <= rhs, f"Inequality unexpectedly holds: lhs={lhs} > rhs={rhs} at 50% participation"

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_is_one_confirmed_slashing_supporters_does_not_hurt(spec, state):
    """
    Test that slashing validators who voted for block B does not break is_one_confirmed.

    Equivocators are proven Byzantine. Once identified:
    - Their votes are excluded from B's support
    - Their weight is subtracted from the adversarial budget

    For validators whose latest message points to B, the support loss and
    adversarial budget reduction largely cancel out. With sufficient initial
    margin (100% participation), slashing a moderate fraction does not flip
    is_one_confirmed from True to False.

    1. Build block B with 100% participation (is_one_confirmed = True)
    2. Slash 20% of validators randomly (at 100% participation, all are supporters)
    3. Verify is_one_confirmed remains True
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 1 to establish balance source
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)

    # Block B with 100% participation
    block_b = fcr.add_and_apply_block(parent_root=fcr.head_root())
    fcr.attest(block_root=block_b, participation_rate=100)

    # Slash 20% randomly — at 100% participation, these are all supporters of B
    Slashing(percentage=20, committee_slot_or_offset=fcr.current_slot()).execute(fcr)
    assert len(store.equivocating_indices) > 0, "Slashing had no effect"

    # Advance slot and run fast confirmation
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # is_one_confirmed must still hold
    assert fcr_store.confirmed_root == block_b, (
        "Slashing supporters should not break is_one_confirmed"
    )

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_is_one_confirmed_slashing_non_supporters_helps(spec, state):
    """
    Test that slashing non-supporting equivocators helps is_one_confirmed pass.

    When an equivocator's latest message does not point to block B:
    - B's support is unchanged (they weren't counting toward it)
    - Their weight is subtracted from the adversarial budget

    In the inequality: LHS unchanged, RHS drops → strictly helps.

    This models the scenario where adversarial validators are detected as
    equivocators and their latest visible vote was for a competing branch.
    Detecting them reduces the adversarial budget without affecting B's
    observed support, making the safety threshold easier to meet.

    With 64 validators in MINIMAL (8 per committee), at 88% participation
    is_one_confirmed fails. Slashing non-supporters reduces the adversarial
    budget enough to flip the predicate to True.

    1. Build block B with 88% participation (is_one_confirmed = False)
    2. Identify validators whose latest message does not point to B
    3. Slash those non-supporters
    4. Verify support unchanged, adversarial budget decreased, is_one_confirmed flips to True
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 1 to establish balance source
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)

    # Block B with 88% participation — fails is_one_confirmed
    block_b = fcr.next_slot_with_block_and_fast_confirmation(participation_rate=88)

    block = store.blocks[block_b]
    parent_block = store.blocks[block.parent_root]
    assert parent_block.slot + 1 == block.slot, "Test requires consecutive slots"

    balance_source = spec.get_current_balance_source(fcr_store)

    node_b = spec.get_node_for_root(block_b)
    support_before = spec.get_attestation_score(store, node_b, balance_source)
    adversarial_weight_before = spec.get_adversarial_weight(store, balance_source, block_b)

    assert not spec.is_one_confirmed(store, balance_source, block_b), (
        "Precondition: is_one_confirmed should fail at 88% participation"
    )

    # Identify non-supporters: validators whose latest message does not point to B
    block_b_committee = spec.get_slot_committee(store, block.slot)
    non_supporters = [
        i
        for i in block_b_committee
        if (i not in store.latest_messages or store.latest_messages[i].root != block_b)
        and not get_validators(spec, state)[i].slashed
        and i not in store.equivocating_indices
    ]
    assert len(non_supporters) > 0, "Need non-supporters to slash"

    # Slash non-supporters
    fcr.apply_attester_slashing(slashing_indices=non_supporters, slot=fcr.current_slot())

    # Support must be unchanged — we only slashed non-voters for B
    node_b = spec.get_node_for_root(block_b)
    support_after = spec.get_attestation_score(store, node_b, balance_source)
    assert support_after == support_before, (
        f"Support changed after slashing non-voters: {support_before} -> {support_after}"
    )

    # Adversarial budget must have decreased
    adversarial_weight_after = spec.get_adversarial_weight(store, balance_source, block_b)
    assert adversarial_weight_after < adversarial_weight_before, (
        f"Adversarial weight should decrease: {adversarial_weight_before} -> {adversarial_weight_after}"
    )

    # is_one_confirmed should now pass
    assert spec.is_one_confirmed(store, balance_source, block_b), (
        "Slashing non-supporters should help is_one_confirmed pass"
    )

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_is_one_confirmed_empty_slot_discount(spec, state):
    """
    Test that the empty slot discount correctly compensates for honest
    validators in skipped-slot committees whose latest vote points to the parent.

    When a block skips slots, honest validators in the skipped committees
    voted for parent(b) — their votes can't help any sibling of b.
    The discount credits this weight (minus a conservative β correction)
    to the LHS of the safety inequality.

    This test verifies:
    1. A block in a consecutive slot has support_discount == 0
    2. A block after an empty slot has support_discount > 0
    3. The discount value equals parent support in empty slots minus
       adversarial weight in those slots (matching the formula)
    4. With accumulation, the discount contributes to is_one_confirmed
       passing for the gapped block
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 1 to establish balance source
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)

    # Block A: consecutive slot (no empty slot gap)
    block_a = fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    block_a_data = store.blocks[block_a]
    parent_a = store.blocks[block_a_data.parent_root]
    assert parent_a.slot + 1 == block_a_data.slot, "Block A must be consecutive"

    balance_source = spec.get_current_balance_source(fcr_store)

    discount_a = spec.get_support_discount(store, balance_source, block_a)
    assert discount_a == 0, f"Block A discount should be 0, got {discount_a}"

    assert spec.is_one_confirmed(store, balance_source, block_a), (
        "Block A should pass is_one_confirmed (consecutive, 100%)"
    )

    # Block B: after an empty slot gap
    head_before_empty = fcr.head_root()

    # Empty slot: attest 100% to current head, advance, apply, run FCR — no block
    fcr.attest_and_next_slot_with_fast_confirmation(
        block_root=head_before_empty, participation_rate=100
    )

    # Propose block after the gap
    block_b = fcr.next_slot_with_block_and_fast_confirmation(
        parent_root=head_before_empty, participation_rate=100
    )

    block_b_data = store.blocks[block_b]
    parent_b = store.blocks[block_b_data.parent_root]
    assert parent_b.slot + 1 < block_b_data.slot, "Block B must have an empty slot gap"

    balance_source = spec.get_current_balance_source(fcr_store)

    # Discount must be positive
    discount_b = int(spec.get_support_discount(store, balance_source, block_b))
    assert discount_b > 0, "Block B discount should be > 0 with empty slot gap"

    # Verify the discount matches the formula:
    # discount = parent_support_in_empty_slots - adversarial_weight_in_empty_slots
    parent_support_in_empty = int(
        spec.get_node_support_between_slots(
            store,
            balance_source,
            {
                spec.get_node_for_root(block_b_data.parent_root),
                spec.get_ancestor(store, spec.get_node_for_root(block_b), parent_b.slot),
            },
            spec.Slot(parent_b.slot + 1),
            spec.Slot(block_b_data.slot - 1),
        )
    )
    adv_in_empty = int(
        spec.compute_adversarial_weight(
            store,
            balance_source,
            spec.Slot(parent_b.slot + 1),
            spec.Slot(block_b_data.slot - 1),
        )
    )
    assert discount_b == parent_support_in_empty - adv_in_empty, (
        f"Discount should equal parent_support - adv in empty slots: "
        f"discount={discount_b}, parent_support={parent_support_in_empty}, adv={adv_in_empty}"
    )

    # Accumulate support to show discount contributes to confirmation
    # At this point is_one_confirmed fails for block_b (one slot + empty slot gap).
    # Accumulate one more slot of attestations to dilute proposer boost.
    fcr.attest_and_next_slot_with_fast_confirmation(block_root=block_b, participation_rate=100)

    balance_source = spec.get_current_balance_source(fcr_store)

    # With accumulation, block_b should now pass
    assert spec.is_one_confirmed(store, balance_source, block_b), (
        "Block B should pass is_one_confirmed after accumulation"
    )

    # Verify the discount is still contributing: without it, would it still pass?
    current_slot = spec.get_current_slot(store)
    node_b = spec.get_node_for_root(block_b)
    support_b = int(spec.get_attestation_score(store, node_b, balance_source))
    proposer_b = int(spec.compute_proposer_score(balance_source))
    max_support_b = int(
        spec.compute_committee_weight_between_slots(
            store, balance_source, spec.Slot(parent_b.slot + 1), spec.Slot(current_slot - 1)
        )
    )
    adv_b = int(spec.get_adversarial_weight(store, balance_source, block_b))
    discount_b_now = int(spec.get_support_discount(store, balance_source, block_b))

    rhs_b = max_support_b + proposer_b + 2 * adv_b
    margin_without_discount = 2 * support_b - rhs_b
    margin_with_discount = 2 * support_b + discount_b_now - rhs_b

    assert margin_with_discount > margin_without_discount, (
        "Discount should still improve the margin after accumulation"
    )

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_is_one_confirmed_support_accumulates_over_slots(spec, state):
    """
    Test that is_one_confirmed can flip from False to True as more slots
    of attestation support accumulate.

    The safety inequality compares support against maximum_support. Both
    grow as more slots elapse after parent(b), but proposer_score is a
    fixed constant that doesn't scale with slots. As more committees
    accumulate, the relative impact of proposer_score shrinks, making
    confirmation easier.

    At 88% participation with one slot of support, is_one_confirmed fails
    because the proposer boost is ~40% of one committee's weight. With
    two slots, the boost drops to ~20% of the total budget, and the
    accumulated support is enough to satisfy the inequality.

    1. Build block B with 88% attestations, advance to s+1, run FCR
    2. At s+1: verify is_one_confirmed fails (one slot, boost too large)
    3. Attest 88% to B at s+1, advance to s+2, run FCR
    4. At s+2: verify is_one_confirmed passes (boost diluted by second committee)
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 1 to establish balance source
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)

    # Propose block B with 88% participation
    block_b = fcr.next_slot_with_block_and_fast_confirmation(participation_rate=88)

    balance_source = spec.get_current_balance_source(fcr_store)

    # At s+1: one slot of support — fails due to proposer boost
    assert not spec.is_one_confirmed(store, balance_source, block_b), (
        "is_one_confirmed should fail with one slot of support at 88%"
    )

    # Attest 88% to B at s+1, advance to s+2, apply, run FCR — no new block
    fcr.attest_and_next_slot_with_fast_confirmation(block_root=block_b, participation_rate=88)

    balance_source = spec.get_current_balance_source(fcr_store)

    # At s+2: two slots of support — boost diluted, passes
    assert spec.is_one_confirmed(store, balance_source, block_b), (
        "is_one_confirmed should pass with two slots of accumulated support"
    )

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_is_one_confirmed_epoch_crossing_block(spec, state):
    """
    Test is_one_confirmed for a block that crosses an epoch boundary
    (parent in epoch e-1, block in epoch e).

    When a block crosses an epoch boundary, get_adversarial_weight uses
    the first slot of the block's epoch as the start slot instead of the
    block's own slot. This widens the adversarial budget range to include
    earlier slots in the epoch.

    1. Build a chain to the last slot of epoch 1
    2. Propose a block at the second slot of epoch 2 with parent at last slot of epoch 1
       (crossing the epoch boundary, leaving first slot of epoch 2 empty)
    3. Verify the block crosses an epoch boundary
    4. Verify adversarial weight uses epoch start, not block slot
    5. Check is_one_confirmed with accumulated support
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through most of epoch 1 with full participation
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S - 1, participation_rate=100)

    # We're now at the last slot of epoch 1
    parent_root = fcr.head_root()

    # Skip the first slot of epoch 2 (empty slot at epoch boundary)
    fcr.attest_and_next_slot_with_fast_confirmation(block_root=parent_root, participation_rate=100)

    # Propose block at second slot of epoch 2 — crosses epoch boundary
    block_b = fcr.next_slot_with_block_and_fast_confirmation(
        parent_root=parent_root, participation_rate=100
    )

    block = store.blocks[block_b]
    block_epoch = spec.get_block_epoch(store, block_b)
    parent_block = store.blocks[block.parent_root]
    parent_block_epoch = spec.compute_epoch_at_slot(parent_block.slot)

    # Verify epoch crossing
    assert block_epoch > parent_block_epoch, (
        f"Block must cross epoch boundary: block_epoch={block_epoch}, parent_epoch={parent_block_epoch}"
    )

    balance_source = spec.get_current_balance_source(fcr_store)

    # Verify adversarial weight uses epoch start as start_slot
    current_slot = spec.get_current_slot(store)
    epoch_start = spec.compute_start_slot_at_epoch(block_epoch)

    # Adversarial weight with epoch start (what the code does for epoch-crossing)
    adv_from_epoch_start = int(
        spec.compute_adversarial_weight(
            store, balance_source, epoch_start, spec.Slot(current_slot - 1)
        )
    )

    # Adversarial weight with block slot (what the code would do without epoch-crossing logic)
    adv_from_block_slot = int(
        spec.compute_adversarial_weight(
            store, balance_source, block.slot, spec.Slot(current_slot - 1)
        )
    )

    # The actual adversarial weight used by is_one_confirmed
    adv_actual = int(spec.get_adversarial_weight(store, balance_source, block_b))

    # For epoch-crossing block, adversarial weight must use epoch start
    assert adv_actual == adv_from_epoch_start, (
        f"Adversarial weight should use epoch start: actual={adv_actual}, "
        f"from_epoch_start={adv_from_epoch_start}, from_block_slot={adv_from_block_slot}"
    )

    # Epoch start range is wider → adversarial budget should be >= block slot range
    assert adv_from_epoch_start >= adv_from_block_slot, (
        f"Epoch start range should give >= adversarial weight: "
        f"epoch_start={adv_from_epoch_start}, block_slot={adv_from_block_slot}"
    )

    # Accumulate more support to get is_one_confirmed to pass
    fcr.attest_and_next_slot_with_fast_confirmation(block_root=block_b, participation_rate=100)
    fcr.attest_and_next_slot_with_fast_confirmation(block_root=block_b, participation_rate=100)

    assert fcr_store.confirmed_root == block_b, (
        "Epoch-crossing block should pass is_one_confirmed with accumulated support"
    )

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_is_one_confirmed_fails_with_competing_branch(spec, state):
    """
    Test that is_one_confirmed fails when support is split between competing blocks.

    This models the core adversarial scenario: two sibling blocks B1 and B2
    (both children of the same parent) compete for attestation support.
    When support is split, neither block can accumulate enough to satisfy
    the safety inequality.

    The test verifies the split is the cause by accumulating additional
    support exclusively for B1. After enough slots, B1 passes while B2
    (with no additional votes) remains failed — demonstrating that the
    fork is resolved in B1's favor once honest validators consolidate.

    1. Build chain to establish balance source
    2. Create two competing blocks B1 and B2 from the same parent
    3. Split attestations: ~50% vote for B1, ~50% for B2
    4. Verify is_one_confirmed fails for both blocks
    5. Accumulate support for B1 only until it passes
    6. Verify B2 still fails throughout
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 1 to establish balance source
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)

    parent_root = fcr.head_root()

    # Create two competing sibling blocks from the same parent
    block_b1 = fcr.add_and_apply_block(parent_root=parent_root)
    block_b2 = fcr.add_and_apply_block(parent_root=parent_root)

    assert store.blocks[block_b1].parent_root == store.blocks[block_b2].parent_root, (
        "B1 and B2 must be siblings (same parent)"
    )

    # Split attestations: ~50% for B1, ~50% for B2
    fcr.attest(block_root=block_b1, participation_rate=50, pool_and_disseminate=True)
    fcr.attest(block_root=block_b2, participation_rate=50, pool_and_disseminate=True)

    fcr.next_slot()
    fcr.run_fast_confirmation()

    balance_source = spec.get_current_balance_source(fcr_store)

    # Both must have some support
    node_b1 = spec.get_node_for_root(block_b1)
    node_b2 = spec.get_node_for_root(block_b2)
    support_b1 = int(spec.get_attestation_score(store, node_b1, balance_source))
    support_b2 = int(spec.get_attestation_score(store, node_b2, balance_source))
    assert support_b1 > 0, "B1 should have some support"
    assert support_b2 > 0, "B2 should have some support"

    # Neither passes with split support
    assert not spec.is_one_confirmed(store, balance_source, block_b1), (
        "B1 should fail is_one_confirmed with split support"
    )
    assert not spec.is_one_confirmed(store, balance_source, block_b2), (
        "B2 should fail is_one_confirmed with split support"
    )

    # Accumulate support for B1 only — first additional slot
    fcr.attest_and_next_slot_with_fast_confirmation(block_root=block_b1, participation_rate=100)

    balance_source = spec.get_current_balance_source(fcr_store)

    # B1 still fails after one additional slot (initial split deficit too large)
    assert not spec.is_one_confirmed(store, balance_source, block_b1), (
        "B1 should still fail after one additional slot of support"
    )
    assert not spec.is_one_confirmed(store, balance_source, block_b2), (
        "B2 should still fail with no additional support"
    )

    # Accumulate support for B1 only — second additional slot
    fcr.attest_and_next_slot_with_fast_confirmation(block_root=block_b1, participation_rate=100)

    balance_source = spec.get_current_balance_source(fcr_store)

    # B1 now passes — enough accumulated support overcomes the split deficit
    assert spec.is_one_confirmed(store, balance_source, block_b1), (
        "B1 should pass is_one_confirmed after sufficient accumulation"
    )

    # B2 still fails — it never got additional support
    assert not spec.is_one_confirmed(store, balance_source, block_b2), (
        "B2 should still fail with no additional support"
    )

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_is_confirmed_chain_safe_passes_full_chain(spec, state):
    """
    Test that is_confirmed_chain_safe returns True when the entire chain
    from the anchor checkpoint to the confirmed block has full participation.

    is_confirmed_chain_safe walks from the confirmed block back to the
    checkpoint block, checking is_one_confirmed on every block along the
    way. If any block fails, the whole chain fails. With 100% participation,
    every block should individually pass, and the chain check should succeed.

    This test verifies:
    1. confirmed_root advances beyond genesis (FCR confirms blocks)
    2. The confirmed chain has multiple blocks
    3. is_confirmed_chain_safe returns True for the confirmed root
    4. Every individual block in the chain passes is_one_confirmed
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 2 with 100% participation
    fcr.run_slots_with_blocks_and_fast_confirmation(3 * S, participation_rate=100)

    confirmed_root = fcr_store.confirmed_root

    # Confirmed root must have advanced beyond genesis
    assert confirmed_root != state.latest_block_header.parent_root, (
        "confirmed_root should have advanced beyond genesis"
    )

    # Verify is_confirmed_chain_safe passes
    assert spec.is_confirmed_chain_safe(fcr_store, confirmed_root), (
        "is_confirmed_chain_safe should pass with 100% participation"
    )

    # Walk the chain from confirmed_root back toward the anchor and verify
    # each block individually passes is_one_confirmed
    balance_source = spec.get_previous_balance_source(fcr_store)
    block_root = confirmed_root
    anchor_root = fcr_store.previous_epoch_observed_justified_checkpoint.root
    blocks_checked = 0

    while block_root != anchor_root:
        block = store.blocks[block_root]
        assert spec.is_one_confirmed(store, balance_source, block_root), (
            f"Block at slot {block.slot} should individually pass is_one_confirmed"
        )
        block_root = block.parent_root
        blocks_checked += 1

    # The chain should have multiple blocks (non-trivial walk)
    assert blocks_checked > 1, f"Expected multi-block chain, only checked {blocks_checked} blocks"

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_altair_and_later
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_is_one_confirmed_epoch_crossing_adversarial_range_matters(spec, state):
    """
    Implementation-level test for epoch-crossing adversarial range.

    When a block crosses an epoch boundary (parent in epoch e-1, block in
    epoch e) with an empty slot at epoch start, the adversarial budget must
    include that empty slot's committee. If the implementation incorrectly
    used block.slot instead of epoch_start, the adversarial budget would be
    smaller and the block could be incorrectly confirmed.

    This test engineers a scenario where the margin between correct and
    incorrect adversarial ranges determines whether is_one_confirmed passes:
    - With correct range (from epoch_start): FAILS (margin = -102.4B)
    - With wrong range (from block.slot): WOULD PASS (margin = +25.6B)
    - The difference is exactly one committee's adversarial contribution (128B)

    The test verifies through confirmed_root that the epoch-crossing block
    is NOT confirmed — proving the implementation correctly uses the wider
    adversarial range.

    Setup:
    1. Build chain through epoch 1 with 100% participation
    2. Skip first slot of epoch 2 (empty)
    3. Propose block at slot 17 with parent at slot 15 (epoch crossing)
    4. Accumulate 88% support for 2 slots
    5. Verify block is NOT confirmed (correct adversarial range prevents it)
    6. Verify it WOULD be confirmed with the narrower (incorrect) range
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 1 with full participation
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)

    parent_root = fcr.head_root()

    # Skip first slot of epoch 2 (empty) — attest to parent
    fcr.attest_and_next_slot_with_fast_confirmation(block_root=parent_root, participation_rate=100)

    # Propose epoch-crossing block at slot 17 with parent at slot 15
    block_b = fcr.next_slot_with_block_and_fast_confirmation(
        parent_root=parent_root, participation_rate=88
    )

    # Verify epoch crossing
    block = store.blocks[block_b]
    block_epoch = spec.get_block_epoch(store, block_b)
    parent_block = store.blocks[block.parent_root]
    parent_epoch = spec.compute_epoch_at_slot(parent_block.slot)
    assert block_epoch > parent_epoch, (
        f"Block must cross epoch boundary: block_epoch={block_epoch}, parent_epoch={parent_epoch}"
    )

    # Verify there is a gap (empty slot between epoch_start and block.slot)
    epoch_start = spec.compute_start_slot_at_epoch(block_epoch)
    assert block.slot > epoch_start, (
        f"Block must be after epoch start to have a gap: block.slot={block.slot}, epoch_start={epoch_start}"
    )

    # Accumulate support at 88% for 2 more slots
    for _ in range(2):
        fcr.attest_and_next_slot_with_fast_confirmation(block_root=block_b, participation_rate=88)

    balance_source = spec.get_current_balance_source(fcr_store)
    current_slot = spec.get_current_slot(store)

    # Block should NOT be confirmed (correct adversarial range)
    assert not spec.is_one_confirmed(store, balance_source, block_b), (
        "Epoch-crossing block should NOT be confirmed with correct adversarial range"
    )

    # Verify the epoch-crossing logic is what prevents confirmation:
    # compute margins with correct vs wrong adversarial range
    adv_correct = int(
        spec.compute_adversarial_weight(
            store, balance_source, epoch_start, spec.Slot(current_slot - 1)
        )
    )
    adv_wrong = int(
        spec.compute_adversarial_weight(
            store, balance_source, block.slot, spec.Slot(current_slot - 1)
        )
    )

    node_b = spec.get_node_for_root(block_b)
    support = int(spec.get_attestation_score(store, node_b, balance_source))
    max_support = int(
        spec.compute_committee_weight_between_slots(
            store,
            balance_source,
            spec.Slot(parent_block.slot + 1),
            spec.Slot(current_slot - 1),
        )
    )
    proposer = int(spec.compute_proposer_score(balance_source))
    discount = int(spec.get_support_discount(store, balance_source, block_b))

    lhs = 2 * support + discount
    rhs_correct = max_support + proposer + 2 * adv_correct
    rhs_wrong = max_support + proposer + 2 * adv_wrong

    # With correct range: fails (negative margin)
    assert lhs <= rhs_correct, (
        f"Should fail with correct adversarial range: lhs={lhs}, rhs={rhs_correct}"
    )

    # With wrong range: would pass (positive margin)
    assert lhs > rhs_wrong, (
        f"Would pass with incorrect adversarial range: lhs={lhs}, rhs={rhs_wrong}"
    )

    # confirmed_root should NOT include block_b
    assert fcr_store.confirmed_root != block_b, (
        "confirmed_root should not advance to the epoch-crossing block"
    )

    yield from fcr.get_test_artefacts()


_large_validator_index = 1


def _balances_with_large_validators(spec, large_val_indices, custom_balance=None):
    balances = default_balances(spec)
    if custom_balance is None:
        custom_balance = spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    for idx in large_val_indices:
        balances[idx] = custom_balance
    return balances


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=(
        lambda spec: _balances_with_large_validators(
            spec, large_val_indices=[_large_validator_index]
        )
    ),
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_passes_large_validator_supporting(spec, state):
    """
    Test with 2048 ETH validator supporting confirmed block
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    # Move to Slot 1
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Build a block and attest with just a large validator
    b_root = fcr.add_and_apply_block()
    fcr.attest(attester_indices=[_large_validator_index])
    fcr.next_slot()

    # Check precondition
    assert store.latest_messages.get(_large_validator_index).root == b_root

    # The block must be confirmed
    fcr.run_fast_confirmation()
    assert fcr_store.confirmed_root == b_root

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=(
        lambda spec: _balances_with_large_validators(
            spec, large_val_indices=[_large_validator_index]
        )
    ),
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_fails_large_validator_not_supporting(spec, state):
    """
    Test with 2048 ETH validator not supporting confirmed block
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    # Move to Slot 1
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Check precondition
    attesters = spec.get_slot_committee(store, fcr.current_slot())
    assert _large_validator_index in attesters

    # Build a block and attest with all validators except for a large one
    attesters.discard(_large_validator_index)
    assert _large_validator_index not in attesters
    b_root = fcr.add_and_apply_block()
    fcr.attest(attester_indices=attesters)
    fcr.next_slot()

    # Check precondition
    assert (
        _large_validator_index not in store.latest_messages
        or store.latest_messages.get(_large_validator_index).root != b_root
    )

    # The block must not be confirmed
    fcr.run_fast_confirmation()
    assert fcr_store.confirmed_root == store.finalized_checkpoint.root

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=(
        lambda spec: _balances_with_large_validators(
            spec, large_val_indices=[_large_validator_index]
        )
    ),
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_fails_large_validator_slashed(spec, state):
    """
    Test with 2048 ETH validator supporting a confirmed block got slashed,
    the rest validators comprise about 44% of the average committee weight in this case
    which prevents confirmation even though the adversarial weight is 0.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    # Move to Slot 1
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Check precondition
    attesters = spec.get_slot_committee(store, fcr.current_slot())
    assert _large_validator_index in attesters

    # Build a block and attest with all validators, then slash the large one
    b_root = fcr.add_and_apply_block()
    fcr.attest()
    fcr.apply_attester_slashing(slashing_indices=[_large_validator_index])
    fcr.next_slot()

    # Check precondition
    assert fcr.head_root() == b_root
    assert store.latest_messages.get(_large_validator_index) is None
    assert _large_validator_index in store.equivocating_indices

    # The block must not be confirmed
    fcr.run_fast_confirmation()
    assert fcr_store.confirmed_root == store.finalized_checkpoint.root

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=(
        lambda spec: _balances_with_large_validators(
            spec,
            large_val_indices=[_large_validator_index],
            custom_balance=66 * spec.EFFECTIVE_BALANCE_INCREMENT,
        )
    ),
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_passes_large_validator_slashed(spec, state):
    """
    Test with 66 ETH validator supporting a confirmed block but slashed.
    66 ETH would be slightly higher than 25% of the average committee weight,
    so the adversarial weight will be 0 which allows to confirm a block.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    # Move to Slot 1
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Check precondition
    attesters = spec.get_slot_committee(store, fcr.current_slot())
    assert _large_validator_index in attesters

    # Build a block and attest with all validators, then slash the large one
    b_root = fcr.add_and_apply_block()
    fcr.attest()
    fcr.apply_attester_slashing(slashing_indices=[_large_validator_index])
    fcr.next_slot()

    # Check precondition
    assert fcr.head_root() == b_root
    assert store.latest_messages.get(_large_validator_index) is None
    assert _large_validator_index in store.equivocating_indices

    # The block must be confirmed
    fcr.run_fast_confirmation()
    assert fcr_store.confirmed_root == b_root

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=(
        lambda spec: _balances_with_large_validators(
            spec,
            large_val_indices=[_large_validator_index],
            custom_balance=320 * spec.EFFECTIVE_BALANCE_INCREMENT,
        )
    ),
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_large_validator_voting_in_empty_slot(spec, state):
    """
    A large validator (320 ETH) voting in an empty slot provides a
    substantial support discount, but the safety threshold is still high enough
    and the block requires additional accumulated support before is_one_confirmed passes.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    # Move to Slot 1
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Check precondition
    attesters = spec.get_slot_committee(store, fcr.current_slot())
    assert _large_validator_index in attesters

    # Slot 1 is empty, attest with large validator only
    p_root = fcr.head_root()
    fcr.attest_and_next_slot_with_fast_confirmation(participation_rate=100)

    # Slot 2, build block B and attest with the slot 2 committee
    b_root = fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Check precondition: large validator still supports parent
    assert store.latest_messages.get(_large_validator_index).root == p_root

    # At this point (current slot = 3), is_one_confirmed should FAIL
    balance_source = spec.get_current_balance_source(fcr_store)
    assert not spec.is_one_confirmed(store, balance_source, b_root)

    # Accumulate additional support over 1 more slot
    fcr.attest_and_next_slot_with_fast_confirmation(block_root=b_root, participation_rate=100)

    # Check precondition: large validator still supports parent
    assert store.latest_messages.get(_large_validator_index).root == p_root

    # Verify FCR advances confirmed_root
    fcr.run_fast_confirmation()
    assert fcr_store.confirmed_root == b_root

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=default_balances,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_fails_recently_activated_validator_voting_in_empty_slot(spec, state):
    """
    1. Deposit a new validator with enough balance to affect empty slot discount.
    2. Move to the activationn epoch, validator is not yet active in the balance source.
    3. Check that even with a new validator supporting a parent block during empty slot,
       the confirmation doesn't happen instantly cause the new validator isn't yet active in the balance source.
    4. Move one epoch forward and do the same, this time the block must be confirmed if additional support
       is accumulated.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    # Move to Epoch 2 Slot 1
    while fcr.current_slot() < 2 * spec.SLOTS_PER_EPOCH + 1:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Create a block with a large validator deposit
    new_val_index = len(state.validators)
    new_val_balance = 8 * spec.MIN_ACTIVATION_BALANCE
    withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    deposit = prepare_deposit_request(
        spec,
        new_val_index,
        new_val_balance,
        withdrawal_credentials=withdrawal_credentials,
        signed=True,
    )
    fcr.add_and_apply_block(deposit_requests=[deposit])
    fcr.attest()
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Wait for a new validator to get onboarded
    while fcr.current_slot() < 10 * spec.SLOTS_PER_EPOCH:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    assert len(store.block_states[fcr.head_root()].validators) > new_val_index

    # Run to the activation epoch
    while fcr.current_epoch() < get_fork_choice_voter_epoch(
        spec, store.block_states[fcr.head_root()], new_val_index
    ):
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    assert is_fork_choice_voter(spec, spec.get_pulled_up_head_state(store), new_val_index)

    # Run to a slot where new_val_index is assigned as attester
    while new_val_index not in spec.get_slot_committee(store, fcr.current_slot()):
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Leave that slot empty and attest by all validators
    attesters = spec.get_slot_committee(store, fcr.current_slot())
    assert new_val_index in attesters
    p_node = fcr.head()
    p_root = p_node.root
    fcr.attest()
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Check precondition
    balance_source = spec.get_current_balance_source(fcr_store)
    # New validator is not yet active in the balance source
    assert not is_fork_choice_voter(spec, balance_source, new_val_index)
    # New validator has attested to the parent block
    for idx in attesters:
        assert store.latest_messages.get(idx).root == p_root
    parent_support_in_empty_slots = spec.get_node_support_between_slots(
        store,
        balance_source,
        {spec.get_node_for_root(p_root), p_node},
        spec.get_block_slot(store, p_root) + 1,
        spec.Slot(fcr.current_slot() - 1),
    )
    # New validator's balance does not contribute to parent_support_in_empty_slots
    # as it's yet inactive in the view of the balance source
    assert parent_support_in_empty_slots == (len(attesters) - 1) * spec.MIN_ACTIVATION_BALANCE

    # Build a block in the next slot and attempt to confirm
    b_root = fcr.add_and_apply_block()
    fcr.attest()
    fcr.next_slot()

    # The block must not be confirmed
    fcr.run_fast_confirmation()
    assert fcr_store.confirmed_root == p_root

    # In a new epoch run to a slot where new_val_index is assigned as attester
    next_epoch = fcr.current_epoch() + 1
    while fcr.current_epoch() < next_epoch:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    while new_val_index not in spec.get_slot_committee(store, fcr.current_slot()):
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Leave that slot empty again and attest by all validators
    attesters = spec.get_slot_committee(store, fcr.current_slot())
    assert new_val_index in attesters
    p_node = fcr.head()
    p_root = p_node.root
    fcr.attest(participation_rate=100)
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Check precondition
    balance_source = spec.get_current_balance_source(fcr_store)
    # New validator is now active in the balance source
    assert is_fork_choice_voter(spec, balance_source, new_val_index)
    # New validator has attested to the parent block
    for idx in attesters:
        assert store.latest_messages.get(idx).root == p_root
    parent_support_in_empty_slots = spec.get_node_support_between_slots(
        store,
        balance_source,
        {spec.get_node_for_root(p_root), p_node},
        spec.get_block_slot(store, p_root) + 1,
        spec.Slot(fcr.current_slot() - 1),
    )
    # New validator's balance now does contribute to parent_support_in_empty_slots
    assert (
        parent_support_in_empty_slots
        == (len(attesters) - 1) * spec.MIN_ACTIVATION_BALANCE + new_val_balance
    )

    # Build a block in the next slot and attempt to confirm
    b_root = fcr.add_and_apply_block()
    fcr.attest()
    fcr.next_slot()

    # The block must not be confirmed yet
    fcr.run_fast_confirmation()
    assert fcr_store.confirmed_root == p_root

    # Accumulate more support to confirm a block
    fcr.attest_and_next_slot_with_fast_confirmation()

    # The block must be confirmed
    assert fcr_store.confirmed_root == b_root

    yield from fcr.get_test_artefacts()


def _consecutive_slots_validator_and_slot(spec):
    """
    Return a validator and the last slot of an epoch such that the validator, when it is
    the large validator of the state, is assigned to that slot and to the next one.
    """
    # Post-PQ the RANDAO mix takes the proposer's VRF output, so the shuffling differs
    if is_post_pq(spec):
        return 23, 63
    return 35, 55


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=(
        lambda spec: _balances_with_large_validators(
            spec,
            large_val_indices=[_consecutive_slots_validator_and_slot(spec)[0]],
            custom_balance=128 * spec.EFFECTIVE_BALANCE_INCREMENT,
        )
    ),
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_with_empty_slot_and_attester_in_two_consecutive_slots_1(spec, state):
    """
    1. Run to the boundary of an epoch in which validator V is assigned to the last slot of the current
       and the first slot of the next epoch.
    2. Leave the first slot of the next epoch empty.
    3. Attest to parent block by the whole committee of the empty slot except for V.
    4. V has already attested to the parent block because it is in the parent's slot committee.
    5. Accumulate more support to confirm a block ensuring that V still supports the block's parent.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    # Move to the target slot
    _consecutive_slots_val_idx, target_slot = _consecutive_slots_validator_and_slot(spec)
    while fcr.current_slot() < target_slot:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Check precondition
    curr_committee = spec.get_slot_committee(store, fcr.current_slot())
    next_committee = spec.get_slot_committee(store, fcr.current_slot() + 1)
    assert _consecutive_slots_val_idx in curr_committee
    assert _consecutive_slots_val_idx in next_committee

    # Create a parent block and attest by the whole committee
    p_root = fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Leave the next slot empty and attest to parent
    # by everyone except for _consecutive_slots_val_idx
    next_committee.discard(_consecutive_slots_val_idx)
    fcr.attest(attester_indices=next_committee)
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Build block in the next slot and attest to it
    b_root = fcr.next_slot_with_block_and_fast_confirmation(
        participation_rate=100, graffiti="b_root"
    )

    # Run for more slots to accumulate enough support to confirm block b
    for _ in range(2):
        fcr.attest_and_next_slot_with_fast_confirmation(participation_rate=100)

    # Check that _consecutive_slots_val_idx support parent block
    assert store.latest_messages.get(_consecutive_slots_val_idx).root == p_root

    fcr.run_fast_confirmation()

    assert fcr_store.confirmed_root == b_root

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=(
        lambda spec: _balances_with_large_validators(
            spec,
            large_val_indices=[_consecutive_slots_validator_and_slot(spec)[0]],
            custom_balance=128 * spec.EFFECTIVE_BALANCE_INCREMENT,
        )
    ),
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_with_empty_slot_and_attester_in_two_consecutive_slots_2(spec, state):
    """
    1. Run to the boundary of an epoch in which validator V is assigned to the last slot of the current
       and the first slot of the next epoch.
    2. Leave the last slot of the current epoch empty.
    3. Attest to parent block by the whole committee of the empty slot except for V.
    4. Create a block in the first slot of the next epoch.
    5. Attest to that block by all committee members except for V, V attests to its parent
       as it has a stale view.
    6. Accumulate more support to confirma block ensuring that V still supports the block's parent.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    # Move to the target slot
    _consecutive_slots_val_idx, target_slot = _consecutive_slots_validator_and_slot(spec)
    while fcr.current_slot() < target_slot:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Check precondition
    curr_committee = spec.get_slot_committee(store, fcr.current_slot())
    next_committee = spec.get_slot_committee(store, fcr.current_slot() + 1)
    assert _consecutive_slots_val_idx in curr_committee
    assert _consecutive_slots_val_idx in next_committee

    # Leave the slot empty and attest to parent
    # by everyone except for _consecutive_slots_val_idx
    p_root = fcr.head_root()
    curr_committee.discard(_consecutive_slots_val_idx)
    fcr.attest(attester_indices=curr_committee)
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Check that _consecutive_slots_val_idx does not support parent block
    assert store.latest_messages.get(_consecutive_slots_val_idx).root != p_root

    # Attest to block with everyone except for _consecutive_slots_val_idx
    b_root = fcr.add_and_apply_block()
    next_committee.discard(_consecutive_slots_val_idx)
    fcr.attest(block_root=b_root, attester_indices=next_committee)
    # Attest to parent by _consecutive_slots_val_idx
    fcr.attest(block_root=p_root, attester_indices=[_consecutive_slots_val_idx])
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Run for more slots to accumulate enough support to confirm block b
    for _ in range(2):
        fcr.attest_and_next_slot_with_fast_confirmation(participation_rate=100)

    # Check that _consecutive_slots_val_idx support parent block
    assert store.latest_messages.get(_consecutive_slots_val_idx).root == p_root

    # The block must be confirmed
    assert fcr_store.confirmed_root == b_root

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=(
        lambda spec: _balances_with_large_validators(
            spec, large_val_indices=[_large_validator_index]
        )
    ),
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_passes_with_precise_committee_weight(spec, state):
    """
    This test engineers a scenario where the precise committee weight for a
    two-slot range is about two times lower than the estimated weight would be.

    1. Custom state with one large validator and 63 small validators.
    2. Run chain to epoch 2.
    3. Find two consecutive slots in epoch 2 that do NOT contain the large validator.
    4. Build a chain up to slot s-1, then block B at slot s.
    5. Attest to B in slot s and s+1 (100% participation).
    6. Run FCR at slot s+2.
    7. Assert confirmed block is advanced and old estimate would have failed.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 1 with 100% participation
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)

    # Find two consecutive slots in epoch 2 that do not contain the large validator
    epoch2_start = 2 * S
    epoch2_end = 3 * S - 1
    target_s = None
    for s in range(epoch2_start, epoch2_end):
        committee_s = spec.get_slot_committee(store, spec.Slot(s))
        committee_s1 = spec.get_slot_committee(store, spec.Slot(s + 1))
        if _large_validator_index not in committee_s and _large_validator_index not in committee_s1:
            target_s = spec.Slot(s)
            break

    assert target_s is not None

    # Build chain up to slot target_s (parent will be at target_s - 1)
    while fcr.current_slot() < target_s:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Build block B at slot target_s
    block_b = fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Attest to B at slot target_s + 1 (no new block), then advance and run FCR
    fcr.attest_and_next_slot_with_fast_confirmation(block_root=block_b, participation_rate=100)

    # Now current_slot = target_s + 2
    balance_source = spec.get_current_balance_source(fcr_store)

    # Verify that confirmed_root was advanced to a target block
    assert fcr_store.confirmed_root == block_b

    # Verify that the old estimate would have produced a higher threshold,
    # causing the check to fail.
    node_b = spec.get_node_for_root(block_b)
    support = spec.get_attestation_score(store, node_b, balance_source)
    proposer_score = spec.compute_proposer_score(balance_source)
    total_active_balance = spec.get_total_active_balance(balance_source)

    # Old-style estimate for the same range (2 slots within a single epoch)
    committee_weight_old = spec.Gwei(int(total_active_balance) // S)
    old_maximum_support = spec.Gwei(committee_weight_old * 2)
    old_adversarial_weight = spec.Gwei(
        int(old_maximum_support) // 100 * spec.config.CONFIRMATION_BYZANTINE_THRESHOLD
    )
    old_threshold = (
        spec.Gwei(old_maximum_support + proposer_score + 2 * old_adversarial_weight) // 2
    )

    # Support must NOT exceed the old threshold, proving the old logic would fail
    assert support <= old_threshold, (
        f"Old estimate would have incorrectly allowed confirmation: "
        f"support={support}, old_threshold={old_threshold}"
    )

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=(
        lambda spec: _balances_with_large_validators(
            spec, large_val_indices=[_large_validator_index]
        )
    ),
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_fails_with_precise_committee_weight(spec, state):
    """
    This test engineers a scenario where the precise committee weight for a
    three-slot range is higher than the estimated weight would be.

    1. Custom state with one large validator and 63 small validators.
    2. Run chain through epoch 1 and 2 with 100% participation.
    3. Find slot s in epoch 3 containing the large validator, with s+1 and s+2
       also in epoch 3, or in the first later epoch that has such a slot.
    4. Build block B at slot s and attest with ONLY the large validator.
    5. Advance 3 slots without additional attestations.
    6. At slot s+3, assert is_one_confirmed FAILS with precise computation
       but WOULD PASS with the old uniform estimate.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    S = spec.SLOTS_PER_EPOCH

    # Build through epoch 1 with 100% participation
    fcr.run_slots_with_blocks_and_fast_confirmation(2 * S, participation_rate=100)

    # Find a slot in epoch 2 containing the large validator,
    # with the next two slots also in epoch 2
    epoch3_start = 3 * S
    target_s = None
    for s in range(epoch3_start, epoch3_start + S - 2):
        committee = spec.get_slot_committee(store, spec.Slot(s))
        if _large_validator_index in committee:
            target_s = spec.Slot(s)
            break

    # If the shuffling leaves no such slot in that epoch,
    # run epoch by epoch to the first later epoch that has one
    while target_s is None and fcr.current_epoch() < 10:
        fcr.run_slots_with_blocks_and_fast_confirmation(S, participation_rate=100)
        epoch_start = spec.compute_start_slot_at_epoch(fcr.current_epoch() + 1)
        for s in range(epoch_start, epoch_start + S - 2):
            committee = spec.get_slot_committee(store, spec.Slot(s))
            if _large_validator_index in committee:
                target_s = spec.Slot(s)
                break

    assert target_s is not None

    # Build up to slot target_s (parent block will be at target_s - 1)
    while fcr.current_slot() < target_s:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # At slot target_s, build block B and attest with ONLY the large validator
    block_b = fcr.add_and_apply_block()
    fcr.attest(block_root=block_b, attester_indices=[_large_validator_index])
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Store a previously confirmed block
    previosly_confirmed_root = fcr_store.confirmed_root

    # Advance 2 slots without additional attestations
    fcr.attest_and_next_slot_with_fast_confirmation(participation_rate=0)
    fcr.attest_and_next_slot_with_fast_confirmation(participation_rate=0)

    # Precise computation: must FAIL; and not advance the confirmed block
    balance_source = spec.get_current_balance_source(fcr_store)
    assert not spec.is_one_confirmed(store, balance_source, block_b)
    assert fcr_store.confirmed_root == previosly_confirmed_root

    # Compute the old estimate threshold to prove it would have passed
    node_b = spec.get_node_for_root(block_b)
    support = spec.get_attestation_score(store, node_b, balance_source)
    proposer_score = spec.compute_proposer_score(balance_source)
    total_active_balance = spec.get_total_active_balance(balance_source)

    # Old-style estimate for 3 slots within a single epoch
    old_maximum_support = spec.Gwei(int(total_active_balance) // S * 3)
    old_adversarial_weight = spec.Gwei(
        int(old_maximum_support) // 100 * spec.config.CONFIRMATION_BYZANTINE_THRESHOLD
    )
    old_threshold = (
        spec.Gwei(old_maximum_support + proposer_score + 2 * old_adversarial_weight) // 2
    )

    # Support must exceed the old threshold, proving old logic would pass
    assert support > old_threshold, (
        f"Old estimate would have incorrectly failed confirmation: "
        f"support={support}, old_threshold={old_threshold}"
    )

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=default_balances,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_fails_inactive_attester_not_in_balance_source(spec, state):
    """
    1. Deposit a new validator with large balance.
    2. Wait for activation in the head state.
    3. Find a slot where the new validator is in the committee.
    4. Build block B and attest with the new validator + all-but-one small validators.
    5. With the real balance_source (new validator inactive): is_one_confirmed FAILS.
    6. With the head_state (new validator active): is_one_confirmed PASSES.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    # Adance to Epoch 2 with 100% participation
    while fcr.current_epoch() < 2:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Create a block with a new validator deposit
    new_val_index = len(state.validators)
    new_val_balance = 4 * spec.MIN_ACTIVATION_BALANCE
    withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    deposit = prepare_deposit_request(
        spec,
        new_val_index,
        new_val_balance,
        withdrawal_credentials=withdrawal_credentials,
        signed=True,
    )
    fcr.add_and_apply_block(deposit_requests=[deposit])
    fcr.attest()
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Wait for a new validator to get onboarded
    while fcr.current_slot() < 10 * spec.SLOTS_PER_EPOCH:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    assert len(store.block_states[fcr.head_root()].validators) > new_val_index

    # Run to the activation epoch
    while fcr.current_epoch() < get_fork_choice_voter_epoch(
        spec, store.block_states[fcr.head_root()], new_val_index
    ):
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    assert is_fork_choice_voter(spec, spec.get_pulled_up_head_state(store), new_val_index)

    # Find a slot in the current epoch where the new validator is in the committee
    while new_val_index not in spec.get_slot_committee(store, fcr.current_slot()):
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Build block B at this slot
    block_b = fcr.add_and_apply_block()

    # Get the committee and verify the new validator is in it
    committee_s = spec.get_slot_committee(store, fcr.current_slot())
    assert new_val_index in committee_s

    # Attest with the new validator + all-but-one of the other committee members
    small_committee = [i for i in committee_s if i != new_val_index]
    attesters = small_committee[:-1] + [new_val_index]
    fcr.attest(block_root=block_b, attester_indices=attesters)

    # Advance to the next slot so attestations are applied
    fcr.next_slot()

    balance_source = spec.get_current_balance_source(fcr_store)
    head_state = spec.get_pulled_up_head_state(store)

    # Preconditions: new validator is inactive in balance_source but active in head_state
    assert not is_fork_choice_voter(spec, balance_source, new_val_index)
    assert is_fork_choice_voter(spec, head_state, new_val_index)

    # With real balance_source (inactive): FAILs
    assert not spec.is_one_confirmed(store, balance_source, block_b)

    # With head_state (active): would PASS
    assert spec.is_one_confirmed(store, head_state, block_b)

    previously_confirmed_root = fcr_store.confirmed_root
    fcr.run_fast_confirmation()
    assert fcr_store.confirmed_root == previously_confirmed_root

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=default_balances,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_is_one_confirmed_passes_inactive_non_attester_not_in_balance_source(spec, state):
    """
    1. Deposit a new validator with large balance.
    2. Wait for activation in the head state.
    3. Find a slot where the new validator is in the committee.
    4. Build block B and attest with all committee members EXCEPT the new validator.
    5. With the real balance_source (new validator inactive): is_one_confirmed PASSES.
    6. With the head_state (new validator active): is_one_confirmed FAILS.
    """
    fcr = FCRTest(spec, seed=1)
    store, fcr_store = fcr.initialize(state)

    # Adance to Epoch 2 with 100% participation
    while fcr.current_epoch() < 2:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Create a block with a new validator deposit
    new_val_index = len(state.validators)
    new_val_balance = 4 * spec.MIN_ACTIVATION_BALANCE
    withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    deposit = prepare_deposit_request(
        spec,
        new_val_index,
        new_val_balance,
        withdrawal_credentials=withdrawal_credentials,
        signed=True,
    )
    fcr.add_and_apply_block(deposit_requests=[deposit])
    fcr.attest()
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Wait for a new validator to get onboarded
    while fcr.current_slot() < 10 * spec.SLOTS_PER_EPOCH:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    assert len(store.block_states[fcr.head_root()].validators) > new_val_index

    # Run to the activation epoch
    while fcr.current_epoch() < get_fork_choice_voter_epoch(
        spec, store.block_states[fcr.head_root()], new_val_index
    ):
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    assert is_fork_choice_voter(spec, spec.get_pulled_up_head_state(store), new_val_index)

    # Find a slot in the current epoch where the new validator is in the committee
    while new_val_index not in spec.get_slot_committee(store, fcr.current_slot()):
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Build block B at this slot
    block_b = fcr.add_and_apply_block(graffiti="target")

    # Get the committee and verify the new validator is in it
    committee_s = spec.get_slot_committee(store, fcr.current_slot())
    assert new_val_index in committee_s

    # Attest with all committee members EXCEPT the new validator
    small_committee = [i for i in committee_s if i != new_val_index]
    fcr.attest(block_root=block_b, attester_indices=small_committee)

    # Advance to the next slot so attestations are applied
    fcr.next_slot()

    balance_source = spec.get_current_balance_source(fcr_store)
    head_state = spec.get_pulled_up_head_state(store)

    # Preconditions: new validator is inactive in balance_source but active in head_state
    assert not is_fork_choice_voter(spec, balance_source, new_val_index)
    assert is_fork_choice_voter(spec, head_state, new_val_index)

    # With real balance_source (inactive): should PASS
    fcr.run_fast_confirmation()
    assert fcr_store.confirmed_root == block_b

    # With head_state (active): would FAIL
    assert not spec.is_one_confirmed(store, head_state, block_b)

    yield from fcr.get_test_artefacts()


"""
Test compute_committee_weight_between_slots
"""


def _assert_committee_weight_matches_fork_choice_weight(spec, fcr, block_b):
    """
    Check that the maximum support used by ``compute_safety_threshold`` for B
    equals the weight ``get_head`` assigns to B, given that every member of the
    committees from B's slot up to the previous slot has voted for B or its
    descendant. Return the slot range and the balance source.
    """
    store, fcr_store = fcr.store, fcr.fcr_store

    # Same slot range as compute_safety_threshold
    start_slot = fcr.get_parent(block_b).slot + 1
    end_slot = fcr.current_slot() - 1
    assert start_slot == store.blocks[block_b].slot

    # is_one_confirmed and get_weight read balances from the same state
    assert fcr_store.current_epoch_observed_justified_checkpoint == store.justified_checkpoint
    balance_source = spec.get_current_balance_source(fcr_store)
    # Proposer boost does not contribute to the weight
    assert store.proposer_boost_root == spec.Root()

    committee_weight = spec.compute_committee_weight_between_slots(
        store, balance_source, start_slot, end_slot
    )
    fork_choice_weight = spec.get_weight(store, spec.get_node_for_root(block_b))
    assert committee_weight == fork_choice_weight

    return start_slot, end_slot, balance_source


def _run_committee_weight_matches_fork_choice_weight(
    spec, state, block_slot, number_of_slots, expect_repeated_assignments=False
):
    """
    1. Build a chain with 100% participation up to ``block_slot``.
    2. Propose block B at ``block_slot`` and ``number_of_slots - 1`` descendants,
       every committee votes for the head, so all of them support B.
    3. Check that the committee weight matches the fork choice weight of B.
    """
    fcr = FCRTest(spec, seed=1)
    fcr.initialize(state)

    while fcr.current_slot() < block_slot:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    block_b = fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    for _ in range(number_of_slots - 1):
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    start_slot, end_slot, balance_source = _assert_committee_weight_matches_fork_choice_weight(
        spec, fcr, block_b
    )
    assert end_slot == start_slot + number_of_slots - 1

    # Check preconditions
    committees = [
        spec.get_slot_committee(fcr.store, spec.Slot(slot))
        for slot in range(start_slot, end_slot + 1)
    ]
    participants = set().union(*committees)
    # Participants have different effective balances
    assert (
        len(
            {
                get_validators(spec, balance_source)[index].effective_balance
                for index in participants
            }
        )
        > 1
    )
    # Some validators are assigned to more than one slot in the range
    if expect_repeated_assignments:
        assert sum(len(committee) for committee in committees) > len(participants)

    yield from fcr.get_test_artefacts()


@only_generator("too slow")
@with_altair_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=misc_balances,
    threshold_fn=lambda spec: spec.config.EJECTION_BALANCE,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_compute_committee_weight_between_slots_matches_fork_choice_weight_within_epoch(
    spec, state
):
    """
    The slot range is within a single epoch, each validator is assigned to at
    most one slot in the range, so the committee weight is the sum of the
    weights of the committees.
    """
    yield from _run_committee_weight_matches_fork_choice_weight(
        spec, state, block_slot=2 * spec.SLOTS_PER_EPOCH + 2, number_of_slots=4
    )


@only_generator("too slow")
@with_altair_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=misc_balances,
    threshold_fn=lambda spec: spec.config.EJECTION_BALANCE,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_compute_committee_weight_between_slots_matches_fork_choice_weight_across_epoch_boundary(
    spec, state
):
    """
    The slot range spans an epoch boundary without covering a full epoch.
    Validators assigned on both sides of the boundary are counted once in the
    committee weight, as their single latest message is counted once in the
    fork choice weight.
    """
    yield from _run_committee_weight_matches_fork_choice_weight(
        spec,
        state,
        block_slot=3 * spec.SLOTS_PER_EPOCH - 3,
        number_of_slots=5,
        expect_repeated_assignments=True,
    )


@only_generator("too slow")
@with_altair_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=misc_balances,
    threshold_fn=lambda spec: spec.config.EJECTION_BALANCE,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_compute_committee_weight_between_slots_matches_fork_choice_weight_full_epoch(spec, state):
    """
    The slot range covers a full epoch, so the committee weight is the total
    active balance of the balance source.
    """
    yield from _run_committee_weight_matches_fork_choice_weight(
        spec, state, block_slot=2 * spec.SLOTS_PER_EPOCH, number_of_slots=spec.SLOTS_PER_EPOCH
    )


@only_generator("too slow")
@with_electra_and_later
@with_presets([MINIMAL], reason="too slow")
@with_custom_state(
    balances_fn=default_balances,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
@never_bls
def test_compute_committee_weight_between_slots_matches_fork_choice_weight_inactive_in_balance_source(
    spec, state
):
    """
    1. Deposit a new validator with large balance.
    2. Move to the last slot before its activation epoch.
    3. Propose block B so that the slot range of the safety threshold is in the
       activation epoch and includes the slot the new validator is assigned to.
       The new validator votes for B, it is active in the head state but not
       in the balance source.
    4. Check that the committee weight leaves the new validator out, exactly as
       the fork choice weight does, and that both match.
    """
    fcr = FCRTest(spec, seed=1)
    store, _ = fcr.initialize(state)

    # Move to Epoch 2 Slot 1
    while fcr.current_slot() < 2 * spec.SLOTS_PER_EPOCH + 1:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    # Create a block with a new validator deposit
    new_val_index = len(state.validators)
    new_val_balance = 8 * spec.MIN_ACTIVATION_BALANCE
    withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x11" * 20
    deposit = prepare_deposit_request(
        spec,
        new_val_index,
        new_val_balance,
        withdrawal_credentials=withdrawal_credentials,
        signed=True,
    )
    fcr.add_and_apply_block(deposit_requests=[deposit])
    fcr.attest()
    fcr.next_slot()
    fcr.run_fast_confirmation()

    # Wait for a new validator to get onboarded
    while fcr.current_slot() < 10 * spec.SLOTS_PER_EPOCH:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    assert len(store.block_states[fcr.head_root()].validators) > new_val_index

    # Run to the last slot before the activation epoch
    while True:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
        activation_epoch = get_fork_choice_voter_epoch(
            spec, store.block_states[fcr.head_root()], new_val_index
        )
        if (
            activation_epoch != spec.FAR_FUTURE_EPOCH
            and fcr.current_slot() + 1 == spec.compute_start_slot_at_epoch(activation_epoch)
        ):
            break

    # Find the slot the new validator is assigned to in the activation epoch
    activation_start_slot = spec.compute_start_slot_at_epoch(activation_epoch)
    new_val_slot = None
    for slot in range(activation_start_slot, activation_start_slot + spec.SLOTS_PER_EPOCH):
        if new_val_index in spec.get_slot_committee(store, spec.Slot(slot)):
            new_val_slot = spec.Slot(slot)
            break
    assert new_val_slot is not None

    # Two-slot range within the activation epoch that includes the new validator's slot
    block_slot = max(activation_start_slot, new_val_slot - 1)
    while fcr.current_slot() < block_slot:
        fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    block_b = fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)
    fcr.next_slot_with_block_and_fast_confirmation(participation_rate=100)

    start_slot, end_slot, balance_source = _assert_committee_weight_matches_fork_choice_weight(
        spec, fcr, block_b
    )

    # Check preconditions
    assert start_slot <= new_val_slot <= end_slot
    assert not spec.is_full_validator_set_covered(start_slot, end_slot)
    participants = set()
    for slot in range(start_slot, end_slot + 1):
        participants.update(spec.get_slot_committee(store, spec.Slot(slot)))
    assert new_val_index in participants
    # New validator voted for B
    assert spec.is_ancestor(
        store,
        spec.get_supported_node(store, store.latest_messages[new_val_index]),
        spec.get_node_for_root(block_b),
    )
    # New validator is active in the head state, but not in the balance source
    head_state = store.block_states[fcr.head_root()]
    assert is_fork_choice_voter(spec, head_state, new_val_index)
    assert not is_fork_choice_voter(spec, balance_source, new_val_index)
    # Counting the new validator would make the committee weight exceed the fork choice weight
    committee_weight = spec.compute_committee_weight_between_slots(
        store, balance_source, start_slot, end_slot
    )
    assert spec.get_total_balance(balance_source, participants) == (
        committee_weight + get_validators(spec, balance_source)[new_val_index].effective_balance
    )

    yield from fcr.get_test_artefacts()
