from eth_consensus_specs.test.context import always_bls, spec_test, with_phases, with_state
from eth_consensus_specs.test.helpers.attester_slashings import get_attester_slashing_with_targets
from eth_consensus_specs.test.helpers.constants import FULU, GLOAS
from eth_consensus_specs.test.helpers.gossip import (
    get_fork_boundary_specs,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)


@with_phases([FULU], other_phases=[GLOAS])
@spec_test
@with_state
@always_bls
def test_gloas_override_future_fork_policy(spec, phases, state):
    spec, post_spec, _ = get_fork_boundary_specs(spec, phases[GLOAS], 2)
    assert state.fork.current_version == spec.config.FULU_FORK_VERSION
    _, anchor = get_store_from_state(spec, state)
    # Keep genuine Fulu state and wire types; only the in-memory store is Gloas's.
    store = post_spec.get_forkchoice_store(state, anchor.message)
    assert store.block_states[post_spec.get_head(store).root] == state
    fork_slot = spec.compute_start_slot_at_epoch(post_spec.config.GLOAS_FORK_EPOCH)
    fork_time = spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    ignored = ("ignore", "attester slashing targets a future fork")
    cases = [
        ((2, 2), store.time_ms, ignored),
        ((3, 3), store.time_ms, ignored),
        ((2, 1), store.time_ms, ignored),
        ((1, 2), store.time_ms, ignored),
        ((1, 1), store.time_ms, ("valid", None)),
    ]
    # EIP-8560 must win even with a lagging store clock, preserving its allowance.
    for time in (
        fork_time - post_spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY,
        fork_time,
        fork_time + post_spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY,
    ):
        cases.append(((2, 2), time, ("ignore", "attester slashings are disabled")))
    for targets, current_time_ms, expected in cases:
        slashing = get_attester_slashing_with_targets(spec, state, targets)
        seen = get_seen(post_spec)
        assert (
            run_validate_gossip(
                post_spec,
                seen=seen,
                store=store,
                attester_slashing=slashing,
                current_time_ms=current_time_ms,
            )
            == expected
        ), (targets, current_time_ms)
        expected_seen = (
            set(slashing.attestation_1.attesting_indices) if expected[0] == "valid" else set()
        )
        assert seen.attester_slashing_indices == expected_seen
        assert not store.equivocating_indices
