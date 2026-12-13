from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    get_attester_slot,
    set_block_at_slot,
    set_previous_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch

# The flag weights of PQ, which take the sync committee's 2 of 64
FLAG_WEIGHTS = (15, 26, 15)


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


@with_phases([PQ])
@spec_state_test
def test_flag_rewards_weigh_previous_attesting_set(spec, state):
    """
    The orbit is drawn anew: the previous epoch's orbit holds an 8,192 ETH
    validator, the current epoch's a 32 ETH one, so the previous epoch's
    participants hold more stake than the current attesting set. Every
    validator of the previous set attested, so each earns exactly its flag
    share of its base reward; weighed against the current set, it would earn
    more.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    previous_epoch, current_epoch = spec.get_previous_epoch(state), spec.get_current_epoch(state)
    count = len(state.validators)
    core = list(range(count - 2))
    heavy, light = count - 2, count - 1
    state.validators[heavy].effective_balance = spec.MAX_EFFECTIVE_BALANCE_PQ
    for epoch, orbit in ((previous_epoch, [heavy]), (current_epoch, [light])):
        state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
            epoch=epoch,
            core=spec.AttestingSetIndices(data=core),
            orbit=spec.AttestingSetIndices(data=orbit),
            orbit_candidate_count=spec.Uint64(2),
        )
    previous_set = set(core + [heavy])
    set_previous_participation(spec, state, previous_set)
    previous_total = spec.get_total_balance(state, previous_set)
    assert previous_total > spec.get_total_active_balance(state)
    base = int(spec.get_base_reward(state, core[0]))
    pre = int(state.balances[core[0]])
    deltas = [spec.get_flag_index_deltas(state, flag) for flag in range(len(FLAG_WEIGHTS))]

    yield from run_epoch_processing_with(spec, state, "process_rewards_and_penalties")

    expected = sum(base * weight // 64 for weight in FLAG_WEIGHTS)
    assert sum(int(rewards[core[0]]) for rewards, _ in deltas) == expected
    assert int(state.balances[core[0]]) - pre == expected


@with_phases([PQ])
@spec_state_test
def test_orbit_inactivity_penalty_not_scaled_in_leak(spec, state):
    """
    In an inactivity leak, an orbit member that missed its target pays its
    flag penalties at the orbit's scale, 8/3 here, and its inactivity penalty
    unscaled: its effective balance times its inactivity score over the bias
    and the quotient.
    """
    assert spec.config.INACTIVITY_SCORE_BIAS == 4
    assert spec.INACTIVITY_PENALTY_QUOTIENT_BELLATRIX == 2**24
    for _ in range(6):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    count = len(state.validators)
    core, orbit = list(range(count - 8)), list(range(count - 8, count - 5))
    for epoch in (spec.get_previous_epoch(state), spec.get_current_epoch(state)):
        state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
            epoch=epoch,
            core=spec.AttestingSetIndices(data=core),
            orbit=spec.AttestingSetIndices(data=orbit),
            orbit_candidate_count=spec.Uint64(8),
        )
    miss = orbit[0]
    # A block in the slot after the miss's, so that it could have been included
    miss_slot = get_attester_slot(spec, state, miss, spec.get_previous_epoch(state))
    set_block_at_slot(spec, state, miss_slot + spec.MIN_ATTESTATION_INCLUSION_DELAY)
    score = 2**12
    state.inactivity_scores[miss] = score
    set_previous_participation(spec, state, set(core + orbit) - {miss})
    # Missed source and target flags, each at the orbit's scale
    base = int(spec.get_base_reward(state, miss))
    flag_penalty = sum(base * weight // 64 * 8 // 3 for weight in FLAG_WEIGHTS[:2])
    # The inactivity update before the rewards adds the bias of 4 for the miss
    inactivity_penalty = int(state.validators[miss].effective_balance) * (score + 4) // (4 * 2**24)
    assert inactivity_penalty > 0
    pre = int(state.balances[miss])

    yield from run_epoch_processing_with(spec, state, "process_rewards_and_penalties")

    assert pre - int(state.balances[miss]) == flag_penalty + inactivity_penalty


def prepare_orbit_and_core_misses(spec, state, candidates):
    """
    Two epochs without blocks, and two attesters of the first slot of the
    previous epoch that miss every flag: the first is moved from the core to
    the orbit, which leaves the committees as they are, and the second stays in
    the core. Every other validator attests.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    previous_epoch = spec.get_previous_epoch(state)
    slot = spec.compute_start_slot_at_epoch(previous_epoch)
    committee = spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0))
    orbit_miss, core_miss = committee[0], committee[1]
    attesting_set = spec.get_attesting_set(state, previous_epoch)
    state.attesting_sets[previous_epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
        epoch=previous_epoch,
        core=spec.AttestingSetIndices(
            data=[index for index in attesting_set.core if index != orbit_miss]
        ),
        orbit=spec.AttestingSetIndices(data=[orbit_miss]),
        orbit_candidate_count=spec.Uint64(candidates),
    )
    assert spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0)) == committee
    attesters = set(spec.get_active_validator_indices(state, previous_epoch))
    set_previous_participation(spec, state, attesters - {orbit_miss, core_miss})
    assert not spec.is_in_inactivity_leak(state)
    return slot, orbit_miss, core_miss


@with_phases([PQ])
@spec_state_test
def test_orbit_miss_rewarded_after_empty_inclusion_slot(spec, state):
    """
    No slot of the previous epoch has a block, so an orbit validator that
    missed every flag could not have been included: it earns the reward of
    every flag at the orbit's scale, weighed by the stake that did attest. A
    core validator of the same slot could have been included later, so it pays
    its flag penalties.
    """
    candidates = 3
    _, orbit_miss, core_miss = prepare_orbit_and_core_misses(spec, state, candidates)
    previous_epoch = spec.get_previous_epoch(state)
    assert spec.get_excused_orbit_indices(state, previous_epoch) == {orbit_miss}
    attesters = set(spec.get_active_validator_indices(state, previous_epoch))
    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    active = int(spec.get_total_balance(state, attesters)) // increment
    participating = (
        int(spec.get_total_balance(state, attesters - {orbit_miss, core_miss})) // increment
    )
    base_orbit = int(spec.get_base_reward(state, orbit_miss))
    base_core = int(spec.get_base_reward(state, core_miss))
    pre_orbit, pre_core = int(state.balances[orbit_miss]), int(state.balances[core_miss])

    yield from run_epoch_processing_with(spec, state, "process_rewards_and_penalties")

    reward = sum(
        base_orbit * weight * participating // (active * 64) * candidates for weight in FLAG_WEIGHTS
    )
    assert int(state.balances[orbit_miss]) - pre_orbit == reward
    penalty = sum(base_core * weight // 64 for weight in FLAG_WEIGHTS[:2])
    assert pre_core - int(state.balances[core_miss]) == penalty


@with_phases([PQ])
@spec_state_test
def test_orbit_miss_not_rewarded_without_participation(spec, state):
    """
    No validator attested in the previous epoch, so an orbit validator that
    could not have been included earns nothing, and pays no flag penalty.
    """
    _, orbit_miss, _ = prepare_orbit_and_core_misses(spec, state, 3)
    set_previous_participation(spec, state, set())
    assert spec.get_excused_orbit_indices(state, spec.get_previous_epoch(state)) == {orbit_miss}
    pre = int(state.balances[orbit_miss])

    yield from run_epoch_processing_with(spec, state, "process_rewards_and_penalties")

    assert int(state.balances[orbit_miss]) == pre


@with_phases([PQ])
@spec_state_test
def test_orbit_miss_penalized_after_inclusion_slot_with_block(spec, state):
    """
    With a block in the slot after its own, an orbit validator that missed
    every flag could have been included, so it pays its flag penalties, at the
    orbit's scale.
    """
    candidates = 3
    slot, orbit_miss, _ = prepare_orbit_and_core_misses(spec, state, candidates)
    set_block_at_slot(spec, state, slot + spec.MIN_ATTESTATION_INCLUSION_DELAY)
    assert spec.get_excused_orbit_indices(state, spec.get_previous_epoch(state)) == set()
    base = int(spec.get_base_reward(state, orbit_miss))
    pre = int(state.balances[orbit_miss])

    yield from run_epoch_processing_with(spec, state, "process_rewards_and_penalties")

    expected = sum(base * weight // 64 * candidates for weight in FLAG_WEIGHTS[:2])
    assert pre - int(state.balances[orbit_miss]) == expected
