from contextlib import contextmanager

import pytest

from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot, sign_block
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.gossip import (
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

# Small enough for the minimal preset's validators to exceed
MAX_SIGNATURES = 16


@contextmanager
def signature_limit(spec, max_signatures):
    """
    Lower the per-block signature limits, which the gossip rule and block
    processing both read.
    """
    names = ("MAX_ATTESTATION_SIGNATURES_PER_BLOCK", "MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK")
    saved = {name: getattr(spec, name) for name in names}
    for name in names:
        setattr(spec, name, max_signatures)
    try:
        yield
    finally:
        for name, value in saved.items():
            setattr(spec, name, value)


def validate(spec, state, attester_slashing):
    store, _ = get_store_from_state(spec, state)
    return run_validate_gossip(
        spec, seen=get_seen(spec), store=store, attester_slashing=attester_slashing
    )


@with_phases([PQ])
@spec_state_test
def test_oversized_attester_slashing_rejected(spec, state):
    """
    An attester slashing with more signatures than a block can carry is
    rejected on gossip.
    """
    indices = list(range(MAX_SIGNATURES // 2 + 1))
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, indices, signed_1=True, signed_2=True
    )

    with signature_limit(spec, MAX_SIGNATURES):
        result, reason = validate(spec, state, attester_slashing)

    assert result == "reject"
    assert reason == "too many attester slashing signatures"


@with_phases([PQ])
@spec_state_test
def test_trimmed_attester_slashing_accepted_and_included(spec, state):
    """
    Each attesting index has a signature of its own, so the shared indices,
    split into slashings of at most half the block's signatures each, pass
    gossip and fit a block.
    """
    indices = list(range(MAX_SIGNATURES // 2))
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, indices, signed_1=True, signed_2=True
    )

    with signature_limit(spec, MAX_SIGNATURES):
        result, reason = validate(spec, state, attester_slashing)
        assert result == "valid", reason

        block = build_empty_block_for_next_slot(spec, state)
        block.body.attester_slashings.append(attester_slashing)
        assert spec.get_attestation_signature_count(block.body) == MAX_SIGNATURES
        state_transition_and_sign_block(spec, state, block)

    for index in indices:
        assert state.validators[index].slashed


@with_phases([PQ])
@spec_state_test
def test_block_over_slashing_signature_limit_rejected_on_gossip(spec, state):
    """
    The ``beacon_block`` topic applies block processing's signature limits: a
    block whose attester slashings carry two signatures more than
    ``MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK``, though within
    ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``, is rejected on gossip and invalid.
    """
    count = int(spec.MAX_ATTESTER_SLASHINGS_PQ)
    store, _ = get_store_from_state(spec, state)
    block = build_empty_block_for_next_slot(spec, state)
    for indices in [[i] for i in range(count - 1)] + [[count - 1, count]]:
        block.body.attester_slashings.append(
            get_valid_attester_slashing_by_indices(
                spec, state, indices, signed_1=True, signed_2=True
            )
        )
    signatures = spec.get_attester_slashing_signature_count(block.body)
    assert signatures == spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK + 2
    assert spec.get_attestation_signature_count(block.body) <= (
        spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    )
    assert not spec.has_valid_signature_counts(block.body)
    signed_block = sign_block(spec, state, block, proposer_index=block.proposer_index)

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block.slot) + 500
    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        signed_beacon_block=signed_block,
        current_time_ms=current_time_ms,
    )
    assert result == "reject"
    assert reason == "too many signatures"

    state_transition_and_sign_block(spec, state.copy(), block, expect_fail=True)


@with_phases([PQ])
@spec_state_test
def test_slashing_one_over_its_own_limit_rejected(spec, state):
    """
    At the preset's limits, where ``MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK``
    is below ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``, an attester slashing with
    one signature more than the slashing limit is rejected on gossip, and one
    at the limit is accepted.
    """
    limit = int(spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK)
    assert limit < spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    half = limit // 2
    over = get_valid_attester_slashing_by_indices(
        spec, state, list(range(half)), list(range(half + 1)), signed_1=True, signed_2=True
    )
    result, reason = validate(spec, state, over)
    assert result == "reject"
    assert reason == "too many attester slashing signatures"

    at = get_valid_attester_slashing_by_indices(
        spec, state, list(range(half)), signed_1=True, signed_2=True
    )
    result, reason = validate(spec, state, at)
    assert result == "valid", reason


@with_phases([PQ])
@spec_state_test
def test_attester_slashings_over_count_limit_do_not_fit(spec, state):
    """
    A block body holds at most ``MAX_ATTESTER_SLASHINGS_PQ`` attester
    slashings: one more does not fit the list.
    """
    count = int(spec.MAX_ATTESTER_SLASHINGS_PQ)
    block = build_empty_block_for_next_slot(spec, state)
    for index in range(count):
        block.body.attester_slashings.append(
            get_valid_attester_slashing_by_indices(spec, state, [index])
        )
    extra = get_valid_attester_slashing_by_indices(spec, state, [count])
    with pytest.raises(ValueError, match="holds at most"):
        block.body.attester_slashings.append(extra)
