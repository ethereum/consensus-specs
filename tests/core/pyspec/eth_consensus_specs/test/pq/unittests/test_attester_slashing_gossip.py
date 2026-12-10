from contextlib import contextmanager

from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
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
    Lower the per-block signature limit, which the gossip rule and block
    processing both read.
    """
    saved = spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK = max_signatures
    try:
        yield
    finally:
        spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK = saved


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
