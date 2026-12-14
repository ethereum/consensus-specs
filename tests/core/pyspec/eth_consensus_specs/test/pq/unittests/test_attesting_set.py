import hashlib

from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_configured_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    get_core,
    NO_ORBIT,
    set_previous_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.pq.epoch_processing.test_process_attesting_set_update import (
    CAP,
    CHURN,
    ETH,
    NO_CHURN,
    outside_core,
    target_epoch,
)


def set_seed(spec, state, epoch, seed):
    mix_index = (epoch - spec.MIN_SEED_LOOKAHEAD - 1) % spec.EPOCHS_PER_HISTORICAL_VECTOR
    state.randao_mixes[mix_index] = hashlib.sha256(seed.to_bytes(8, "little")).digest()


@with_phases([PQ])
@with_presets([MINIMAL], reason="sized to the minimal preset's validator count")
@spec_configured_state_test({**CHURN, "CORE_SIZE": CAP, "ORBIT_SIZE": 2})
def test_orbit_draw_ignores_effective_balance(spec, state):
    """
    Over many seeds every candidate is drawn about equally often, whether it
    holds 32 ETH or 64 times that.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    large = outside[: len(outside) // 2]
    for index in large:
        state.validators[index].effective_balance = 2048 * ETH
    epoch = target_epoch(spec, state)
    draws = 300
    counts = dict.fromkeys(outside, 0)
    for seed in range(draws):
        mix = hashlib.sha256(seed.to_bytes(8, "little")).digest()
        mix_index = (epoch - spec.MIN_SEED_LOOKAHEAD - 1) % spec.EPOCHS_PER_HISTORICAL_VECTOR
        state.randao_mixes[mix_index] = mix
        orbit_candidates = list(outside)
        for index in spec.compute_orbit_indices(state, epoch, orbit_candidates):
            counts[index] += 1
    expected = draws * 2 / len(outside)
    for index in outside:
        assert 0.5 * expected < counts[index] < 1.5 * expected
    large_share = sum(counts[index] for index in large) / sum(counts.values())
    assert 0.35 < large_share < 0.65


@with_phases([PQ])
@spec_configured_state_test({**CHURN, "CORE_SIZE": CAP, "ORBIT_SIZE": 3})
def test_orbit_flag_deltas_scaled_inactivity_not(spec, state):
    """
    The flag rewards and penalties of an orbit validator are multiplied by its
    candidate count, then divided by the orbit size, which does not divide the
    count; its inactivity penalty is not scaled.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    # Fill the attesting sets of the previous and current epochs with an orbit
    for epoch in (spec.get_previous_epoch(state), spec.get_current_epoch(state)):
        core = get_core(spec, state, epoch)
        candidates = spec.get_attesting_candidates(state, epoch)
        orbit_candidates = [index for index in candidates if index not in core]
        state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
            epoch=epoch,
            core=core,
            orbit=spec.compute_orbit_indices(state, epoch, orbit_candidates),
            orbit_candidate_count=len(orbit_candidates),
        )
    previous_epoch = spec.get_previous_epoch(state)
    attesting_set = spec.get_attesting_set(state, previous_epoch)
    hit, miss = attesting_set.orbit[0], attesting_set.orbit[1]
    core = attesting_set.core[0]
    participants = set(spec.get_active_validator_indices(state, previous_epoch)) - {miss}
    set_previous_participation(spec, state, participants)
    scale = (int(attesting_set.orbit_candidate_count), len(attesting_set.orbit))
    # Flooring the ratio first would give different deltas
    assert scale[0] % scale[1] != 0
    # Unscaled flag deltas, from the base reward and the participating stake
    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    attesting = spec.get_active_validator_indices(state, previous_epoch)
    active_increments = sum(int(state.validators[i].effective_balance) for i in attesting)
    active_increments //= increment
    participating_increments = sum(
        int(state.validators[i].effective_balance) for i in attesting if i in participants
    )
    participating_increments //= increment
    denominator = int(spec.WEIGHT_DENOMINATOR)

    def flag_reward(index, weight):
        base = int(spec.get_base_reward(state, index))
        return base * weight * participating_increments // (active_increments * denominator)

    def flag_penalty(index, weight):
        return int(spec.get_base_reward(state, index)) * weight // denominator

    weights = [int(weight) for weight in spec.PARTICIPATION_FLAG_WEIGHTS]
    head = spec.TIMELY_HEAD_FLAG_INDEX
    _, inactivity = spec.get_inactivity_penalty_deltas(state)
    expected_hit = sum(flag_reward(hit, w) * scale[0] // scale[1] for w in weights)
    expected_miss = sum(
        flag_penalty(miss, w) * scale[0] // scale[1]
        for flag, w in enumerate(weights)
        if flag != head
    )
    expected_miss += inactivity[miss]
    expected_core = sum(flag_reward(core, w) for w in weights)
    assert expected_hit > 0
    assert expected_miss > 0
    pre = [int(balance) for balance in state.balances]

    spec.process_rewards_and_penalties(state)

    assert int(state.balances[hit]) - pre[hit] == expected_hit - inactivity[hit]
    assert pre[miss] - int(state.balances[miss]) == expected_miss
    assert int(state.balances[core]) - pre[core] == expected_core
    # A candidate outside the orbit earns nothing
    idle = next(index for index in outside if index not in attesting_set.orbit)
    assert int(state.balances[idle]) == pre[idle]


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, "CORE_SIZE": CAP})
def test_read_outside_held_epochs_fails(spec, state):
    """
    A read of an epoch whose attesting set the state does not hold fails, rather
    than returning the set of an epoch three apart.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    for epoch in (current_epoch - 1, current_epoch, current_epoch + 1):
        spec.get_attesting_set(state, epoch)
    expect_assertion_error(lambda: spec.get_attesting_set(state, current_epoch - 2))
    expect_assertion_error(lambda: spec.get_attesting_set(state, current_epoch + 2))


@with_phases([PQ])
@with_presets([MINIMAL], reason="sized to the minimal preset's validator count")
@spec_configured_state_test({**NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP})
def test_freed_seat_goes_to_any_tied_candidate(spec, state):
    """
    Over many seeds a seat freed by an exit goes to every tied candidate about
    equally often, not to the lowest index.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    epoch = target_epoch(spec, state)
    state.validators[0].exit_epoch = epoch
    draws = 200
    counts = dict.fromkeys(outside, 0)
    for seed in range(draws):
        set_seed(spec, state, epoch, seed)
        trial = state.copy()
        core = spec.compute_core_indices_and_update_churn(trial, epoch)
        (entrant,) = set(core) - set(range(CAP))
        counts[entrant] += 1
    expected = draws / len(outside)
    for index in outside:
        assert 0.3 * expected < counts[index] < 2 * expected
