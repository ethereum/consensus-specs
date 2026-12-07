from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_except,
    with_altair_and_later,
)
from eth_consensus_specs.test.helpers.constants import (
    ALTAIR,
    PQ,
)
from eth_consensus_specs.test.helpers.forks import is_post_gloas


@with_all_phases_from_except(ALTAIR, [PQ])
@spec_state_test
def test_time(spec, state):
    if is_post_gloas(spec):
        assert spec.config.SYNC_MESSAGE_DUE_BPS_GLOAS <= spec.BASIS_POINTS
        assert spec.config.CONTRIBUTION_DUE_BPS_GLOAS <= spec.BASIS_POINTS
    else:
        assert spec.config.SYNC_MESSAGE_DUE_BPS <= spec.BASIS_POINTS
        assert spec.config.CONTRIBUTION_DUE_BPS <= spec.BASIS_POINTS


@with_altair_and_later
@spec_state_test
def test_weight_denominator(spec, state):
    assert (
        spec.TIMELY_HEAD_WEIGHT
        + spec.TIMELY_SOURCE_WEIGHT
        + spec.TIMELY_TARGET_WEIGHT
        + spec.SYNC_REWARD_WEIGHT
        + spec.PROPOSER_WEIGHT
    ) == spec.WEIGHT_DENOMINATOR


@with_altair_and_later
@spec_state_test
def test_inactivity_score(spec, state):
    assert spec.config.INACTIVITY_SCORE_BIAS <= spec.config.INACTIVITY_SCORE_RECOVERY_RATE
