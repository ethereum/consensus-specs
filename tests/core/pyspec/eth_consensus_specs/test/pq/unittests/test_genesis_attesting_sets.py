from eth_consensus_specs.test.context import (
    single_phase,
    spec_configured_state_test,
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    get_core,
    NO_CHURN,
    set_fork_in_past,
)

# Fewer than the validators of the test genesis on both presets
CAP = 48


@with_phases([PQ])
@spec_test
@with_config_overrides({"CORE_SIZE": CAP, "ORBIT_SIZE": 4})
@with_state
@single_phase
def test_genesis_core_holds_at_most_core_size(spec, state):
    """
    With more validators active at genesis than ``CORE_SIZE``, the test
    genesis holds the attesting sets of an upgrade at genesis: a core of
    ``CORE_SIZE`` validators and an orbit drawn from the others.
    """
    upgraded = state.copy()
    spec.initialize_attesting_sets(upgraded)
    for epoch in (spec.GENESIS_EPOCH, spec.GENESIS_EPOCH + 1):
        candidates = spec.get_attesting_candidates(state, epoch)
        assert len(candidates) > spec.config.CORE_SIZE
        attesting_set = spec.get_attesting_set(state, epoch)
        assert len(attesting_set.core) == spec.config.CORE_SIZE
        assert len(set(attesting_set.core)) == spec.config.CORE_SIZE
        assert set(attesting_set.core) <= set(candidates)
        assert len(attesting_set.orbit) == spec.config.ORBIT_SIZE
        assert not set(attesting_set.orbit) & set(attesting_set.core)
        assert attesting_set.orbit_candidate_count == len(candidates) - spec.config.CORE_SIZE
        assert attesting_set == spec.get_attesting_set(upgraded, epoch)


@with_phases([PQ])
@spec_configured_state_test(
    # No entry churn, so the core does not change after genesis
    {
        "CORE_SIZE": CAP,
        "ORBIT_SIZE": 0,
        "IZAR_FORK_EPOCH": 2,
        "PQ_FORK_EPOCH": 2,
        **NO_CHURN,
    },
    activate_at_genesis=True,
)
def test_fork_in_past_starts_from_core_of_config(spec, state):
    """
    A test that activates the fork at genesis gets a state prepared before its
    config applies, with every validator in the core. ``set_fork_in_past``
    starts from the attesting sets of the test's config instead: with no entry
    churn, the core it leaves is the core of an upgrade at genesis.
    """
    assert len(get_core(spec, state, spec.GENESIS_EPOCH)) > spec.config.CORE_SIZE
    upgraded = state.copy()
    spec.initialize_attesting_sets(upgraded)
    genesis_core = get_core(spec, upgraded, spec.GENESIS_EPOCH)
    assert len(genesis_core) == spec.config.CORE_SIZE

    set_fork_in_past(spec, state)

    current_epoch = spec.get_current_epoch(state)
    for epoch in (current_epoch - 1, current_epoch, current_epoch + 1):
        assert set(get_core(spec, state, epoch)) == set(genesis_core)
