from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_attestation_subnet_count,
    get_max_committees_per_slot,
    get_min_attestation_inclusion_delay,
    get_subnets_per_node,
)
from eth_consensus_specs.test.helpers.constants import UINT64_MAX
from eth_consensus_specs.test.helpers.forks import (
    is_post_altair,
    is_post_bellatrix,
    is_post_electra,
    is_post_gloas,
    is_post_pq,
)


def check_bound(value, lower_bound, upper_bound):
    assert value >= lower_bound
    assert value <= upper_bound


@with_all_phases
@spec_state_test
def test_validators(spec, state):
    check_bound(spec.VALIDATOR_REGISTRY_LIMIT, 1, UINT64_MAX)
    check_bound(get_max_committees_per_slot(spec), 1, UINT64_MAX)
    check_bound(spec.TARGET_COMMITTEE_SIZE, 1, UINT64_MAX)

    # Note: can be less if you assume stricters bounds on validator set based on total ETH supply
    maximum_validators_per_committee = (
        spec.VALIDATOR_REGISTRY_LIMIT // spec.SLOTS_PER_EPOCH // get_max_committees_per_slot(spec)
    )
    check_bound(spec.MAX_VALIDATORS_PER_COMMITTEE, 1, maximum_validators_per_committee)
    check_bound(spec.config.MIN_PER_EPOCH_CHURN_LIMIT, 1, spec.VALIDATOR_REGISTRY_LIMIT)
    check_bound(spec.config.CHURN_LIMIT_QUOTIENT, 1, spec.VALIDATOR_REGISTRY_LIMIT)

    check_bound(
        spec.config.MIN_GENESIS_ACTIVE_VALIDATOR_COUNT, spec.TARGET_COMMITTEE_SIZE, UINT64_MAX
    )
    if is_post_pq(spec):
        # The fork cuts each committee of the PTC window to its first `PTC_SIZE_PQ` members
        check_bound(spec.PTC_SIZE_PQ, 1, spec.PTC_SIZE)


@with_all_phases
@spec_state_test
def test_balances(spec, state):
    assert spec.MAX_EFFECTIVE_BALANCE % spec.EFFECTIVE_BALANCE_INCREMENT == 0
    check_bound(spec.MIN_DEPOSIT_AMOUNT, 1, UINT64_MAX)
    check_bound(spec.MAX_EFFECTIVE_BALANCE, spec.MIN_DEPOSIT_AMOUNT, UINT64_MAX)
    check_bound(spec.MAX_EFFECTIVE_BALANCE, spec.EFFECTIVE_BALANCE_INCREMENT, UINT64_MAX)


@with_all_phases
@spec_state_test
def test_hysteresis_quotient(spec, state):
    check_bound(spec.HYSTERESIS_QUOTIENT, 1, UINT64_MAX)
    check_bound(spec.HYSTERESIS_DOWNWARD_MULTIPLIER, 1, spec.HYSTERESIS_QUOTIENT)
    check_bound(spec.HYSTERESIS_UPWARD_MULTIPLIER, spec.HYSTERESIS_QUOTIENT, UINT64_MAX)


@with_all_phases
@spec_state_test
def test_incentives(spec, state):
    # Ensure no ETH is minted in slash_validator
    if is_post_electra(spec):
        assert (
            spec.MIN_SLASHING_PENALTY_QUOTIENT_ELECTRA <= spec.WHISTLEBLOWER_REWARD_QUOTIENT_ELECTRA
        )
    elif is_post_bellatrix(spec):
        assert spec.MIN_SLASHING_PENALTY_QUOTIENT_BELLATRIX <= spec.WHISTLEBLOWER_REWARD_QUOTIENT
    elif is_post_altair(spec):
        assert spec.MIN_SLASHING_PENALTY_QUOTIENT_ALTAIR <= spec.WHISTLEBLOWER_REWARD_QUOTIENT
    else:
        assert spec.MIN_SLASHING_PENALTY_QUOTIENT <= spec.WHISTLEBLOWER_REWARD_QUOTIENT


@with_all_phases
@spec_state_test
def test_time(spec, state):
    assert spec.SLOTS_PER_EPOCH <= spec.SLOTS_PER_HISTORICAL_ROOT
    assert spec.MIN_SEED_LOOKAHEAD < spec.MAX_SEED_LOOKAHEAD
    assert spec.SLOTS_PER_HISTORICAL_ROOT % spec.SLOTS_PER_EPOCH == 0
    check_bound(spec.SLOTS_PER_HISTORICAL_ROOT, spec.SLOTS_PER_EPOCH, UINT64_MAX)
    check_bound(get_min_attestation_inclusion_delay(spec), 1, spec.SLOTS_PER_EPOCH)
    if is_post_pq(spec):
        assert spec.config.ATTESTATION_DUE_BPS_GLOAS <= spec.BASIS_POINTS
        assert spec.config.AGGREGATION_CUTOFF_BPS < spec.config.AGGREGATE_DUE_BPS_PQ
        last_delay_bps = (spec.AGGREGATORS_PER_COMMITTEE - 1) * spec.config.AGGREGATOR_DELAY_BPS
        assert spec.config.AGGREGATE_DUE_BPS_PQ + last_delay_bps <= spec.BASIS_POINTS
    elif is_post_gloas(spec):
        assert spec.config.ATTESTATION_DUE_BPS_GLOAS <= spec.BASIS_POINTS
        assert spec.config.AGGREGATE_DUE_BPS_GLOAS <= spec.BASIS_POINTS
    else:
        assert spec.config.ATTESTATION_DUE_BPS <= spec.BASIS_POINTS
        assert spec.config.AGGREGATE_DUE_BPS <= spec.BASIS_POINTS


@with_all_phases
@spec_state_test
def test_networking(spec, state):
    assert get_subnets_per_node(spec) <= get_attestation_subnet_count(spec)
    node_id_length = spec.NodeID(1).get_byte_length()  # in bytes
    assert node_id_length * 8 == spec.NODE_ID_BITS  # in bits


@with_all_phases
@spec_state_test
def test_fork_choice(spec, state):
    assert spec.config.PROPOSER_SCORE_BOOST <= 100
    assert spec.config.PROPOSER_REORG_CUTOFF_BPS <= spec.BASIS_POINTS
