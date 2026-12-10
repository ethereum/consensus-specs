from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.attesting_set import set_previous_participation
from eth_consensus_specs.test.helpers.state import next_epoch

# The flag weights of PQ, which take the sync committee's 2 of 64
FLAG_WEIGHTS = (15, 27, 14)


@with_phases([PQ])
@spec_state_test
def test_full_participation_pays_flag_share_of_base_reward(spec, state):
    """
    In an epoch in which every validator of the core attests timely, each earns
    56/64 of its base reward from the flags; the proposers that include its
    attestation earn the other 8/64, so the epoch issues the full base reward.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    attesters = set(spec.get_active_validator_indices(state, previous_epoch))
    assert attesters == set(range(len(state.validators)))
    set_previous_participation(spec, state, attesters)
    assert not spec.is_in_inactivity_leak(state)
    base = {index: int(spec.get_base_reward(state, index)) for index in attesters}
    pre = [int(balance) for balance in state.balances]

    yield from run_epoch_processing_with(spec, state, "process_rewards_and_penalties")

    for index in attesters:
        expected = sum(base[index] * weight // 64 for weight in FLAG_WEIGHTS)
        assert int(state.balances[index]) - pre[index] == expected
