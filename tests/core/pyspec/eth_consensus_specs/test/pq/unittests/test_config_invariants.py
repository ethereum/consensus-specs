from eth_consensus_specs.test.context import single_phase, spec_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ


@with_phases([PQ])
@spec_test
@single_phase
def test_attesting_set_fits_limit(spec):
    assert spec.config.CORE_SIZE + spec.config.ORBIT_SIZE <= spec.ATTESTING_SET_LIMIT
    assert spec.AttestingSetIndices.LIMIT == spec.ATTESTING_SET_LIMIT


@with_phases([PQ])
@spec_test
@single_phase
def test_weights_sum_to_denominator_without_sync(spec):
    assert spec.SYNC_REWARD_WEIGHT == 0
    flags = sum(int(weight) for weight in spec.PARTICIPATION_FLAG_WEIGHTS)
    assert flags + int(spec.PROPOSER_WEIGHT) == int(spec.WEIGHT_DENOMINATOR) == 64
    # The proposer's denominator for including attestations is unchanged
    denominator = (
        (int(spec.WEIGHT_DENOMINATOR) - int(spec.PROPOSER_WEIGHT))
        * int(spec.WEIGHT_DENOMINATOR)
        // int(spec.PROPOSER_WEIGHT)
    )
    assert denominator == 448
