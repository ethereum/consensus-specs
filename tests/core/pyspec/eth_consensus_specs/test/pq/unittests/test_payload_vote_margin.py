from eth_consensus_specs.test.context import (
    default_activation_threshold,
    single_phase,
    spec_test,
    with_custom_state,
    with_matching_spec_config,
    with_phases,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import tick_and_add_block
from eth_consensus_specs.test.helpers.payload_attestation import (
    ptc_size_balances,
    setup_verified_parent_with_distinct_ptc,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_pre_fork_votes_use_their_committee_payload_boost(spec, state):
    """
    Against a timely proposer that built on empty, the votes on the last block
    before the fork need a margin of ``PROPOSER_SCORE_BOOST`` percent of their
    own ``PTC_SIZE`` positions, not of ``PTC_SIZE_IZAR``.
    """
    store, block_root, block_state, test_steps = yield from setup_verified_parent_with_distinct_ptc(
        spec, state
    )
    child_state = block_state.copy()
    child = build_empty_block_for_next_slot(spec, child_state)
    signed_child = state_transition_and_sign_block(spec, child_state, child)
    yield from tick_and_add_block(spec, store, signed_child, test_steps)
    assert store.proposer_boost_root == signed_child.message.hash_tree_root()

    size = spec.heze.PTC_SIZE
    boost = size * spec.config.PROPOSER_SCORE_BOOST // 100
    in_favor = (size + boost) // 2
    margin = 2 * in_favor - size
    assert in_favor > size // 2
    assert spec.PTC_SIZE_IZAR * spec.config.PROPOSER_SCORE_BOOST // 100 < margin <= boost
    votes = [True] * in_favor + [False] * (size - in_favor)
    store.payload_timeliness_vote[block_root] = list(votes)
    store.payload_data_availability_vote[block_root] = list(votes)

    assert not spec.should_extend_payload(store, block_root)


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_payload_boost_needs_a_majority_on_each_vote(spec, state):
    """
    Against a timely proposer that built on empty, a margin above the boost
    on one vote does not replace that vote's majority, even when the other
    vote is unanimous.
    """
    store, block_root, block_state, test_steps = yield from setup_verified_parent_with_distinct_ptc(
        spec, state
    )
    child_state = block_state.copy()
    child = build_empty_block_for_next_slot(spec, child_state)
    signed_child = state_transition_and_sign_block(spec, child_state, child)
    yield from tick_and_add_block(spec, store, signed_child, test_steps)
    assert store.proposer_boost_root == signed_child.message.hash_tree_root()

    size = spec.PTC_SIZE_IZAR
    assert size // 2 > size * spec.config.PROPOSER_SCORE_BOOST // 100
    unanimous = [True] * size
    margin_without_majority = [True] * (size // 2) + [None] * (size - size // 2)

    store.payload_timeliness_vote[block_root] = list(margin_without_majority)
    store.payload_data_availability_vote[block_root] = list(unanimous)
    assert not spec.should_extend_payload(store, block_root)

    store.payload_timeliness_vote[block_root] = list(unanimous)
    store.payload_data_availability_vote[block_root] = list(margin_without_majority)
    assert not spec.should_extend_payload(store, block_root)

    store.payload_data_availability_vote[block_root] = list(unanimous)
    assert spec.should_extend_payload(store, block_root)
