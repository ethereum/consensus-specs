"""
The payload vote thresholds at PQ, with the vote counts written out per preset.

The other threshold tests derive their counts from the formulas they test. These
tests state the counts, so a change to ``PTC_SIZE_IZAR`` or to a denominator fails
here.

- ``payload_timeliness`` and ``payload_data_availability`` (Gloas, unchanged in
  PQ) count the votes in favor against ``len(votes) // 2``, where
  ``len(votes)`` includes the absent seats. They need 17 of 32 on mainnet and 5
  of 8 on minimal.
- ``has_payload_vote_margin`` needs yes minus no above
  ``len(votes) * PROPOSER_SCORE_BOOST // 100``, again over the full list. With
  ``PROPOSER_SCORE_BOOST = 40`` it needs 13 of 32 on mainnet and 4 of 8 on
  minimal.
- ``should_extend_payload`` needs all three against a timely proposer that
  built on the empty payload.
"""

from typing import NamedTuple

from eth_consensus_specs.test.context import (
    default_activation_threshold,
    single_phase,
    spec_test,
    with_custom_state,
    with_matching_spec_config,
    with_phases,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import MAINNET, MINIMAL, PQ
from eth_consensus_specs.test.helpers.fork_choice import tick_and_add_block
from eth_consensus_specs.test.helpers.payload_attestation import (
    ptc_size_balances,
    setup_verified_parent_with_distinct_ptc,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


class Counts(NamedTuple):
    # PTC_SIZE_IZAR
    size: int
    # The fewest votes in favor for a majority
    majority: int
    # The smallest margin, yes minus no, that passes
    margin: int
    # A majority with room for votes against at that margin
    contested: int


COUNTS = {
    MAINNET: Counts(size=32, majority=17, margin=13, contested=22),
    MINIMAL: Counts(size=8, majority=5, margin=4, contested=5),
}


def pinned_counts(spec):
    """Check ``PTC_SIZE_IZAR`` against the pinned value, then return the pinned counts."""
    counts = COUNTS[spec.config.PRESET_BASE]
    assert counts.size == spec.PTC_SIZE_IZAR, (
        f"PTC_SIZE_IZAR is {spec.PTC_SIZE_IZAR} on {spec.config.PRESET_BASE}, but these "
        f"tests pin {counts.size}: update COUNTS for the new size"
    )
    assert spec.config.PROPOSER_SCORE_BOOST == 40
    return counts


def votes(size, yes, no=0):
    """``yes`` votes in favor, ``no`` against, and absent seats for the rest."""
    assert yes + no <= size
    return [True] * yes + [False] * no + [None] * (size - yes - no)


def setup_boosted_empty_child(spec, state):
    """
    Return a store with a verified parent block and a timely child that builds
    on the parent's empty payload and holds the proposer boost.
    """
    store, block_root, block_state, test_steps = yield from setup_verified_parent_with_distinct_ptc(
        spec, state
    )
    child_state = block_state.copy()
    child = build_empty_block_for_next_slot(spec, child_state)
    signed_child = state_transition_and_sign_block(spec, child_state, child)
    yield from tick_and_add_block(spec, store, signed_child, test_steps)
    assert store.proposer_boost_root == signed_child.message.hash_tree_root()
    assert not spec.is_parent_node_full(store, signed_child.message)
    return store, block_root


@with_phases([PQ])
@spec_test
@single_phase
def test_ptc_size_pq_is_pinned(spec):
    """``PTC_SIZE_IZAR`` is 32 on mainnet and 8 on minimal."""
    pinned_counts(spec)


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_majority_counts_absent_seats(spec, state):
    """
    Timeliness and data availability need 17 of 32 (5 of 8) votes in favor;
    16 of 32 (4 of 8) fail, since the absent seats count in the length.
    """
    size, majority, _, _ = pinned_counts(spec)
    store, block_root = yield from setup_boosted_empty_child(spec, state)

    store.payload_timeliness_vote[block_root] = votes(size, majority - 1)
    store.payload_data_availability_vote[block_root] = votes(size, majority - 1)
    assert not spec.payload_timeliness(store, block_root, timely=True)
    assert not spec.payload_data_availability(store, block_root, available=True)

    store.payload_timeliness_vote[block_root] = votes(size, majority)
    store.payload_data_availability_vote[block_root] = votes(size, majority)
    assert spec.payload_timeliness(store, block_root, timely=True)
    assert spec.payload_data_availability(store, block_root, available=True)


@with_phases([PQ])
@spec_test
@single_phase
def test_margin_counts_absent_seats(spec):
    """
    With the other seats absent, a margin of 12 of 32 (3 of 8) fails and
    13 of 32 (4 of 8) passes: the threshold is taken over the full list.
    """
    size, _, margin, _ = pinned_counts(spec)

    assert not spec.has_payload_vote_margin(votes(size, margin - 1))
    assert spec.has_payload_vote_margin(votes(size, margin))


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_extend_needs_the_margin(spec, state):
    """
    Against a boosted empty proposer, a majority with a margin of 12 of 32
    (3 of 8) keeps the empty payload, and a margin of 13 of 32 (4 of 8) with
    one more seat absent extends it.
    """
    counts = pinned_counts(spec)
    store, block_root = yield from setup_boosted_empty_child(spec, state)
    # Mainnet: 22 yes and 10 no, then 22 yes, 9 no and 1 absent.
    # Minimal: 5 yes, 2 no and 1 absent, then 5 yes, 1 no and 2 absent.
    yes = counts.contested
    assert yes >= counts.majority
    below = votes(counts.size, yes, yes - (counts.margin - 1))
    above = votes(counts.size, yes, yes - counts.margin)

    store.payload_timeliness_vote[block_root] = below
    store.payload_data_availability_vote[block_root] = list(above)
    assert spec.payload_timeliness(store, block_root, timely=True)
    assert not spec.should_extend_payload(store, block_root)

    store.payload_timeliness_vote[block_root] = list(above)
    store.payload_data_availability_vote[block_root] = list(below)
    assert spec.payload_data_availability(store, block_root, available=True)
    assert not spec.should_extend_payload(store, block_root)

    store.payload_data_availability_vote[block_root] = list(above)
    assert spec.should_extend_payload(store, block_root)


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_extend_needs_the_majority(spec, state):
    """
    Against a boosted empty proposer, 16 of 32 (4 of 8) unopposed votes clear
    the margin but not the majority, and keep the empty payload; 17 of 32
    (5 of 8) extend it.
    """
    size, majority, _, _ = pinned_counts(spec)
    store, block_root = yield from setup_boosted_empty_child(spec, state)
    below = votes(size, majority - 1)
    above = votes(size, majority)
    assert spec.has_payload_vote_margin(below)

    store.payload_timeliness_vote[block_root] = below
    store.payload_data_availability_vote[block_root] = list(above)
    assert not spec.should_extend_payload(store, block_root)

    store.payload_timeliness_vote[block_root] = list(above)
    store.payload_data_availability_vote[block_root] = list(below)
    assert not spec.should_extend_payload(store, block_root)

    store.payload_data_availability_vote[block_root] = list(above)
    assert spec.should_extend_payload(store, block_root)
