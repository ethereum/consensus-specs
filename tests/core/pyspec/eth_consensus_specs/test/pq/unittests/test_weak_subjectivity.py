from eth_consensus_specs.test.context import spec_configured_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ

# Mainnet's churn quotients, so that the churn is small next to the stake
MAINNET_CHURN = {"CHURN_LIMIT_QUOTIENT_GLOAS": 32768, "CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 65536}


@with_phases([PQ])
@spec_configured_state_test(MAINNET_CHURN)
def test_weak_subjectivity_period_counts_core_stake(spec, state):
    """
    The weak subjectivity period takes the core's stake as its total, not that
    of the attesting set, whose orbit here holds most of the stake.
    """
    core, orbit = list(range(6)), list(range(6, 16))
    epoch = spec.get_current_epoch(state)
    state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
        epoch=epoch,
        core=spec.AttestingSetIndices(data=core),
        orbit=spec.AttestingSetIndices(data=orbit),
        orbit_candidate_count=spec.Uint64(len(orbit)),
    )
    for index in core + orbit:
        state.validators[index].effective_balance = 2048 * spec.EFFECTIVE_BALANCE_INCREMENT
    delta = (
        spec.get_exit_churn_limit(state)
        + spec.get_activation_churn_limit(state) // 3
        + spec.get_consolidation_churn_limit(state)
        + spec.get_core_entry_churn_limit(state)
    )
    core_total = int(spec.get_total_balance(state, set(core)))
    total = int(spec.get_total_balance(state, set(core + orbit)))
    delay = int(spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY)

    def period(t):
        return delay + int(spec.SAFETY_DECAY) * t // (2 * int(delta) * 100)

    assert period(core_total) < period(total)
    assert spec.compute_weak_subjectivity_period(state) == period(core_total)
    yield "post", None
