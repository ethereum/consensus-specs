from eth_consensus_specs.test.context import spec_configured_state_test, with_phases, with_presets
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ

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
        2 * spec.get_exit_churn_limit(state) // 3
        + spec.get_activation_churn_limit(state) // 3
        + spec.get_consolidation_churn_limit(state)
        + spec.get_core_entry_churn_limit(state) // 3
    )
    core_total = int(spec.get_total_balance(state, set(core)))
    total = int(spec.get_total_balance(state, set(core + orbit)))
    delay = int(spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY)

    def period(t):
        return delay + int(spec.SAFETY_DECAY) * t // (2 * int(delta) * 100)

    assert period(core_total) < period(total)
    assert spec.compute_weak_subjectivity_period(state) == period(core_total)
    yield "post", None


@with_phases([PQ])
@with_presets([MINIMAL], reason="churn terms computed for the minimal preset's limits")
@spec_configured_state_test(MAINNET_CHURN)
def test_weak_subjectivity_period_counts_core_entry(spec, state):
    """
    Exit churn counts at weight 2/3 and core entry churn, equal to it, at weight
    1/3, since it already counts a displaced validator's balance twice. Every
    churn term is computed here from the balances: the attesting set holds
    263,168 ETH, so exits, activations and core entry take the 64 ETH minimum
    and consolidation 4 ETH.
    """
    eth = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    core, orbit = list(range(32)), list(range(32, 64))
    epoch = spec.get_current_epoch(state)
    state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
        epoch=epoch,
        core=spec.AttestingSetIndices(data=core),
        orbit=spec.AttestingSetIndices(data=orbit),
        orbit_candidate_count=spec.Uint64(len(orbit)),
    )
    for index in core:
        state.validators[index].effective_balance = 8192 * eth
    for index in orbit:
        state.validators[index].effective_balance = 32 * eth
    core_total = 32 * 8192 * eth
    exit_churn = 64 * eth
    activation_churn = 64 * eth
    consolidation_churn = 4 * eth
    core_entry_churn = 64 * eth
    delay = int(spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY)

    def period(delta):
        return delay + 10 * core_total // (2 * delta * 100)

    delta = 2 * exit_churn // 3 + activation_churn // 3 + consolidation_churn
    assert period(delta + core_entry_churn // 3) != period(delta)
    assert period(delta + core_entry_churn // 3) != period(delta + core_entry_churn)
    assert spec.compute_weak_subjectivity_period(state) == period(delta + core_entry_churn // 3)
    yield "post", None
