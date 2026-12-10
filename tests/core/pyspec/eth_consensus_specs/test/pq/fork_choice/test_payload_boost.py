from eth_consensus_specs.test.context import (
    default_activation_threshold,
    single_phase,
    spec_test,
    with_custom_state,
    with_matching_spec_config,
    with_phases,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import (
    add_block,
    add_payload_attestation_message,
    add_payload_vote_checks,
    on_tick_and_append_step,
    output_head_check,
    tick_and_add_block,
)
from eth_consensus_specs.test.helpers.gloas.state import get_ptc_size
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.payload_attestation import (
    ptc_size_balances,
    setup_verified_parent_with_distinct_ptc,
)
from eth_consensus_specs.test.helpers.signatures import get_payload_attestation_message_signature
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

YES = (True, True)
NO = (False, True)


def get_boost(spec):
    return get_ptc_size(spec) * spec.config.PROPOSER_SCORE_BOOST // 100


def setup_votes(spec, state, votes):
    """
    Return a store whose block at ``state.slot + 1`` has a verified payload and
    the PTC votes ``votes``: one ``(payload_present, blob_data_available)``
    pair, or ``None`` for no vote, per PTC position.
    """
    store, block_root, block_state, test_steps = yield from setup_verified_parent_with_distinct_ptc(
        spec, state
    )
    assert len(votes) == get_ptc_size(spec)
    for position, vote in enumerate(votes):
        if vote is None:
            continue
        data = spec.PayloadAttestationData(
            beacon_block_root=block_root,
            slot=block_state.slot,
            payload_present=vote[0],
            blob_data_available=vote[1],
        )
        ptc_message = spec.PayloadAttestationMessage(
            validator_index=spec.ValidatorIndex(position), data=data
        )
        ptc_message.signature = get_payload_attestation_message_signature(
            spec, block_state, ptc_message, privkeys[position]
        )
        yield from add_payload_attestation_message(spec, store, ptc_message, test_steps)
    return store, block_root, block_state, test_steps


def split(spec, in_favor, against, vote_in_favor=YES, vote_against=NO):
    votes = [vote_in_favor] * in_favor + [vote_against] * against
    return votes + [None] * (get_ptc_size(spec) - len(votes))


def build_child(spec, block_state, full=False):
    """Build a block for the next slot on the parent's empty or full payload."""
    child_state = block_state.copy()
    child = build_empty_block_for_next_slot(spec, child_state)
    if full:
        bid = child.body.signed_execution_payload_bid.message
        bid.parent_block_hash = block_state.latest_execution_payload_bid.block_hash
        bid.block_hash = spec.Hash32(b"\x42" * 32)
    return state_transition_and_sign_block(spec, child_state, child)


def run_boosted_child(spec, store, block_state, test_steps, full=False):
    signed_child = build_child(spec, block_state, full=full)
    yield from tick_and_add_block(spec, store, signed_child, test_steps)
    child_root = signed_child.message.hash_tree_root()
    assert store.proposer_boost_root == child_root
    return child_root


def finish(store, block_root, spec, test_steps):
    add_payload_vote_checks(store, block_root, test_steps)
    output_head_check(spec, store, test_steps)


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_keeps_empty_proposer_against_thin_majority(spec, state):
    """
    A majority in favor of the payload that does not exceed the votes against
    by the boost does not overrule a timely proposer that built on empty.
    """
    size = get_ptc_size(spec)
    in_favor = size // 2 + 1
    assert 2 * in_favor - size <= get_boost(spec)
    store, block_root, block_state, test_steps = yield from setup_votes(
        spec, state, split(spec, in_favor, size - in_favor)
    )
    assert spec.payload_timeliness(store, block_root, timely=True)

    child_root = yield from run_boosted_child(spec, store, block_state, test_steps)

    assert not spec.should_extend_payload(store, block_root)
    assert spec.get_head(store).root == child_root
    finish(store, block_root, spec, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_overruled_by_wide_majority(spec, state):
    """
    Votes in favor that exceed those against by more than the boost still
    overrule a timely proposer that built on empty.
    """
    size = get_ptc_size(spec)
    in_favor = size // 2 + get_boost(spec) // 2 + 1
    assert 2 * in_favor - size > get_boost(spec)
    store, block_root, block_state, test_steps = yield from setup_votes(
        spec, state, split(spec, in_favor, size - in_favor)
    )

    yield from run_boosted_child(spec, store, block_state, test_steps)

    assert spec.should_extend_payload(store, block_root)
    head = spec.get_head(store)
    assert head.root == block_root
    assert head.payload_status == spec.PAYLOAD_STATUS_FULL
    finish(store, block_root, spec, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_margin_equal_to_boost_is_not_enough(spec, state):
    """
    With some members absent, votes in favor that exceed those against by
    exactly the boost do not overrule a timely proposer that built on empty.
    """
    size = get_ptc_size(spec)
    boost = get_boost(spec)
    against = max(size // 2 + 1 - boost, 0)
    in_favor = against + boost
    assert in_favor > size // 2
    assert in_favor + against < size
    store, block_root, block_state, test_steps = yield from setup_votes(
        spec, state, split(spec, in_favor, against)
    )

    yield from run_boosted_child(spec, store, block_state, test_steps)

    assert not spec.should_extend_payload(store, block_root)
    finish(store, block_root, spec, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_absent_members_do_not_count_against(spec, state):
    """
    Absent members count neither way: a margin of one more than the boost,
    with some members absent, overrules a timely proposer that built on empty.
    """
    size = get_ptc_size(spec)
    boost = get_boost(spec)
    against = max(size // 2 - boost, 0)
    in_favor = against + boost + 1
    assert in_favor > size // 2
    assert in_favor + against < size
    store, block_root, block_state, test_steps = yield from setup_votes(
        spec, state, split(spec, in_favor, against)
    )

    yield from run_boosted_child(spec, store, block_state, test_steps)

    assert spec.should_extend_payload(store, block_root)
    finish(store, block_root, spec, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_needs_a_majority(spec, state):
    """
    A margin above the boost without a majority of the committee in favor does
    not overrule a timely proposer that built on empty.
    """
    size = get_ptc_size(spec)
    in_favor = size // 2
    assert in_favor > get_boost(spec)
    store, block_root, block_state, test_steps = yield from setup_votes(
        spec, state, split(spec, in_favor, 0)
    )

    yield from run_boosted_child(spec, store, block_state, test_steps)

    assert not spec.should_extend_payload(store, block_root)
    finish(store, block_root, spec, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_applies_to_data_availability(spec, state):
    """
    A unanimous timeliness vote with only a thin majority for data
    availability does not overrule a timely proposer that built on empty.
    """
    size = get_ptc_size(spec)
    available = size // 2 + 1
    assert 2 * available - size <= get_boost(spec)
    store, block_root, block_state, test_steps = yield from setup_votes(
        spec, state, split(spec, available, size - available, YES, (True, False))
    )
    assert spec.payload_timeliness(store, block_root, timely=True)
    assert spec.payload_data_availability(store, block_root, available=True)

    yield from run_boosted_child(spec, store, block_state, test_steps)

    assert not spec.should_extend_payload(store, block_root)
    finish(store, block_root, spec, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_not_applied_for_full_proposer(spec, state):
    """
    A timely proposer that built on the full payload is followed whatever the
    margin, so a thin majority still extends the payload.
    """
    size = get_ptc_size(spec)
    store, block_root, block_state, test_steps = yield from setup_votes(
        spec, state, split(spec, size // 2 + 1, size // 2 - 1)
    )

    yield from run_boosted_child(spec, store, block_state, test_steps, full=True)

    assert spec.should_extend_payload(store, block_root)
    finish(store, block_root, spec, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_not_applied_for_proposer_on_other_parent(spec, state):
    """
    A timely proposer that built on another parent does not decide on this
    payload, so a thin majority still extends it.
    """
    size = get_ptc_size(spec)
    store, block_root, block_state, test_steps = yield from setup_votes(
        spec, state, split(spec, size // 2 + 1, size // 2 - 1)
    )

    parent_root = store.blocks[block_root].parent_root
    sibling_state = store.block_states[parent_root].copy()
    sibling = build_empty_block(spec, sibling_state, slot=block_state.slot + 1)
    signed_sibling = state_transition_and_sign_block(spec, sibling_state, sibling)
    yield from tick_and_add_block(spec, store, signed_sibling, test_steps)
    assert store.proposer_boost_root == signed_sibling.message.hash_tree_root()

    assert spec.should_extend_payload(store, block_root)
    finish(store, block_root, spec, test_steps)
    yield "steps", test_steps


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_not_applied_for_late_proposer(spec, state):
    """
    A proposer block that arrives late gets no proposer boost, so a thin
    majority in favor still extends the payload.
    """
    size = get_ptc_size(spec)
    store, block_root, block_state, test_steps = yield from setup_votes(
        spec, state, split(spec, size // 2 + 1, size // 2 - 1)
    )

    signed_child = build_child(spec, block_state)
    slot_start_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, signed_child.message.slot)
    late_ms = slot_start_ms + spec.config.SLOT_DURATION_MS // 2
    on_tick_and_append_step(spec, store, late_ms, test_steps)
    yield from add_block(spec, store, signed_child, test_steps)
    assert store.proposer_boost_root == spec.Root()

    assert spec.should_extend_payload(store, block_root)
    finish(store, block_root, spec, test_steps)
    yield "steps", test_steps
