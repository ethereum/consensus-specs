from eth_consensus_specs.test.context import (
    default_activation_threshold,
    scaled_churn_balances_exceed_activation_exit_churn_limit,
    single_phase,
    spec_configured_state_test,
    spec_state_test,
    spec_test,
    with_custom_state,
    with_gloas_and_later,
    with_izar_and_later,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL
from eth_consensus_specs.test.helpers.forks import is_post_izar
from eth_consensus_specs.test.helpers.izar.attesting_set import get_core, move_half_of_core_to_orbit
from eth_consensus_specs.test.helpers.state import next_epoch

# Exit churn at its floor of 1 ETH whatever the stake, so that on the minimal
# preset the epochs term of the weak subjectivity period is above 0
WS_CHURN = {"CHURN_LIMIT_QUOTIENT_GLOAS": 2**40, "MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA": 10**9}


@with_gloas_and_later
@spec_state_test
def test_get_consolidation_churn_limit_independent(spec, state):
    """Consolidation churn uses its own quotient, independent of exit/activation."""
    churn = spec.get_consolidation_churn_limit(state)
    if is_post_izar(spec):
        total = spec.get_total_core_balance(state)
    else:
        total = spec.get_total_active_balance(state)
    expected = total // spec.config.CONSOLIDATION_CHURN_LIMIT_QUOTIENT
    expected = expected - expected % spec.EFFECTIVE_BALANCE_INCREMENT
    assert churn == expected


@with_gloas_and_later
@spec_state_test
def test_get_consolidation_churn_limit_rounded(spec, state):
    """Consolidation churn must be a multiple of EFFECTIVE_BALANCE_INCREMENT."""
    assert spec.get_consolidation_churn_limit(state) % spec.EFFECTIVE_BALANCE_INCREMENT == 0


@with_gloas_and_later
@with_presets(
    [MINIMAL],
    reason="mainnet config leads to larger validator set than limit of public/private keys pre-generated",
)
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_get_consolidation_churn_limit_slower_than_exit(spec, state):
    """Consolidation quotient is 2x exit quotient, so consolidation churn <= exit churn."""
    assert spec.get_consolidation_churn_limit(state) <= spec.get_exit_churn_limit(state)


@with_gloas_and_later
@with_presets(
    [MINIMAL],
    reason="mainnet config leads to larger validator set than limit of public/private keys pre-generated",
)
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_exit_churn_approximately_double_consolidation(spec, state):
    """Since CONSOLIDATION_CHURN_LIMIT_QUOTIENT == 2 * CHURN_LIMIT_QUOTIENT_GLOAS,
    exit churn should be approximately 2x consolidation churn (before rounding)."""
    exit_churn = spec.get_exit_churn_limit(state)
    consolidation_churn = spec.get_consolidation_churn_limit(state)
    assert abs(exit_churn - 2 * consolidation_churn) <= 2 * spec.EFFECTIVE_BALANCE_INCREMENT


@with_gloas_and_later
@spec_state_test
def test_compute_weak_subjectivity_period_weighted_delta(spec, state):
    """WSP uses the EIP-8061 weighted formula: delta = 2*E//3 + A//3 + C.
    From Izar the total is the core's stake, and core entry churn adds at weight 1/3."""
    exit_churn = spec.get_exit_churn_limit(state)
    activation_churn = spec.get_activation_churn_limit(state)
    consolidation_churn = spec.get_consolidation_churn_limit(state)

    if is_post_izar(spec):
        t = spec.get_total_core_balance(state)
        expected_delta = (
            2 * exit_churn // 3
            + activation_churn // 3
            + consolidation_churn
            + spec.get_core_entry_churn_limit(state) // 3
        )
    else:
        t = spec.get_total_active_balance(state)
        expected_delta = 2 * exit_churn // 3 + activation_churn // 3 + consolidation_churn

    expected_epochs = spec.Epoch(spec.SAFETY_DECAY * t // (2 * expected_delta * 100))
    expected_wsp = spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY + expected_epochs

    actual_wsp = spec.compute_weak_subjectivity_period(state)
    assert actual_wsp == expected_wsp


@with_gloas_and_later
@with_presets(
    [MINIMAL],
    reason="mainnet config leads to larger validator set than limit of public/private keys pre-generated",
)
@spec_test
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@single_phase
def test_compute_weak_subjectivity_period_scaled(spec, state):
    """WSP with scaled validators — exit churn exceeds activation cap, affecting delta."""
    exit_churn = spec.get_exit_churn_limit(state)
    activation_churn = spec.get_activation_churn_limit(state)
    assert exit_churn > activation_churn

    consolidation_churn = spec.get_consolidation_churn_limit(state)
    expected_delta = 2 * exit_churn // 3 + activation_churn // 3 + consolidation_churn
    if is_post_izar(spec):
        # From Izar the total is the core's stake, and core entry churn adds at
        # weight 1/3
        t = spec.get_total_core_balance(state)
        expected_delta += spec.get_core_entry_churn_limit(state) // 3
    else:
        t = spec.get_total_active_balance(state)
    expected_epochs = spec.Epoch(spec.SAFETY_DECAY * t // (2 * expected_delta * 100))
    expected_wsp = spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY + expected_epochs

    actual_wsp = spec.compute_weak_subjectivity_period(state)
    assert actual_wsp == expected_wsp


@with_izar_and_later
@spec_configured_state_test({**WS_CHURN, "CORE_ENTRY_CHURN_LIMIT_QUOTIENT": 2**40})
def test_compute_weak_subjectivity_period_ignores_orbit_stake(spec, state):
    """
    The weak subjectivity period depends on the core's stake alone: with half of
    the core moved to the orbit, it is the one of the remaining core, and stake
    added to the orbit leaves it unchanged. The churns are at their floor, so
    only the total differs from the Gloas formula's, and the epochs term is
    above 0.
    """
    next_epoch(spec, state)
    core_stake = move_half_of_core_to_orbit(spec, state)
    epoch = spec.get_current_epoch(state)
    orbit = list(spec.get_attesting_set(state, epoch).orbit)
    floor = int(spec.config.MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA)
    consolidation = core_stake // int(spec.config.CONSOLIDATION_CHURN_LIMIT_QUOTIENT)
    consolidation -= consolidation % int(spec.EFFECTIVE_BALANCE_INCREMENT)
    # Exit, activation and core entry churn are all at the floor
    delta = 2 * floor // 3 + floor // 3 + consolidation + floor // 3
    epochs = int(spec.SAFETY_DECAY) * core_stake // (2 * delta * 100)
    assert epochs > 0
    expected = int(spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY) + epochs
    assert spec.compute_weak_subjectivity_period(state) == expected

    # More stake in the orbit
    for index in orbit:
        state.validators[index].effective_balance += 32 * 10**9
        state.balances[index] += 32 * 10**9
    assert (
        sum(
            int(state.validators[index].effective_balance) for index in get_core(spec, state, epoch)
        )
        == core_stake
    )
    assert spec.get_total_active_balance(state) > 2 * core_stake

    assert spec.compute_weak_subjectivity_period(state) == expected


@with_izar_and_later
@spec_configured_state_test(
    {"CORE_ENTRY_CHURN_LIMIT_QUOTIENT": 8, "MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA": 10**9}
)
def test_get_core_entry_churn_limit_is_share_of_core_stake(spec, state):
    """
    Core entry churn is a share of the core's stake alone, also when the orbit
    holds stake: with half of the core moved to the orbit, it is half of the
    attesting set's share.
    """
    next_epoch(spec, state)
    core_stake = move_half_of_core_to_orbit(spec, state)
    assert len(spec.get_attesting_set(state, spec.get_current_epoch(state)).orbit) > 0
    churn = core_stake // 8
    churn -= churn % int(spec.EFFECTIVE_BALANCE_INCREMENT)
    attesting_set_churn = 2 * core_stake // 8
    attesting_set_churn -= attesting_set_churn % int(spec.EFFECTIVE_BALANCE_INCREMENT)
    assert churn > int(spec.config.MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA)
    assert churn != attesting_set_churn

    assert spec.get_core_entry_churn_limit(state) == churn
    assert spec.get_core_entry_churn_limit(state) != spec.get_exit_churn_limit(state)


@with_izar_and_later
@spec_configured_state_test(
    {
        "CORE_ENTRY_CHURN_LIMIT_QUOTIENT": 2**14,
        "CHURN_LIMIT_QUOTIENT_GLOAS": 2**15,
        "MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA": 128 * 10**9,
    }
)
def test_get_core_entry_churn_limit_with_mainnet_values(spec, state):
    """
    The limit is at least the minimum, and grows with the core's stake from half
    of the stake at which the exit churn starts to grow.
    """
    core = get_core(spec, state, spec.get_current_epoch(state))
    others = sum(int(state.validators[index].effective_balance) for index in core[1:])
    for core_eth, entry_eth, exit_eth in (
        (2_000_000, 128, 128),
        (3_000_000, 183, 128),
        (4_194_304, 256, 128),
        (14_240_000, 869, 434),
    ):
        # One validator holds the rest, so that few of them make a large core
        state.validators[core[0]].effective_balance = core_eth * 10**9 - others
        assert spec.get_core_entry_churn_limit(state) == entry_eth * 10**9
        assert spec.get_exit_churn_limit(state) == exit_eth * 10**9


@with_gloas_and_later
@with_presets(
    [MINIMAL],
    reason="mainnet config leads to larger validator set than limit of public/private keys pre-generated",
)
@spec_test
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@single_phase
def test_compute_consolidation_epoch_uses_new_quotient(spec, state):
    """compute_consolidation_epoch_and_update_churn should pick up the redefined
    get_consolidation_churn_limit with CONSOLIDATION_CHURN_LIMIT_QUOTIENT."""
    consolidation_churn = spec.get_consolidation_churn_limit(state)
    current_epoch = spec.get_current_epoch(state)
    earliest_consolidation_epoch = spec.compute_activation_exit_epoch(current_epoch)

    epoch = spec.compute_consolidation_epoch_and_update_churn(state, consolidation_churn)
    assert epoch == earliest_consolidation_epoch
    assert state.consolidation_balance_to_consume == 0

    state.earliest_consolidation_epoch = spec.Epoch(0)
    state.consolidation_balance_to_consume = spec.Gwei(0)

    epoch = spec.compute_consolidation_epoch_and_update_churn(state, consolidation_churn + 1)
    assert epoch == earliest_consolidation_epoch + 1
    assert state.consolidation_balance_to_consume == consolidation_churn - 1
