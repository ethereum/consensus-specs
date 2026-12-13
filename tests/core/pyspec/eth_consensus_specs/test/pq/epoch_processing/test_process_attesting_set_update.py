import hashlib

from eth_consensus_specs.test.context import (
    expect_assertion_error,
    fork_epochs_at_genesis,
    spec_configured_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    get_core,
    NO_ORBIT,
    remove_from_attesting_sets,
    set_previous_participation,
)
from eth_consensus_specs.test.helpers.state import next_epoch

ETH = 10**9
CAP = 48
# Enough churn that the core can take an entrant in one epoch
CHURN = {"CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 16}
# No churn: no entrant can displace a core validator
NO_CHURN = {"CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 2**40}


def run_attesting_set_update(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_attesting_set_update")


def set_effective_balance(spec, state, index, eth):
    state.validators[index].effective_balance = eth * ETH
    state.balances[index] = eth * ETH


def outside_core(spec, state, indices):
    """
    Make the core of every attesting set held the validators not at
    ``indices``, and leave those out of every attesting set held. The genesis
    core holds every validator, more than ``CAP``.
    """
    core = [index for index in range(len(state.validators)) if index not in indices]
    for attesting_set in state.attesting_sets:
        attesting_set.core = core
    for index in indices:
        remove_from_attesting_sets(spec, state, index)


def target_epoch(spec, state):
    return spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1


def tie_rank(spec, state, epoch, index):
    """
    The tie-break of the validator at ``index`` for the core of ``epoch``,
    lowest first: the first 8 bytes of SHA-256 of the epoch's orbit seed and
    the index, little-endian.
    """
    seed = bytes(spec.get_seed(state, epoch, spec.DOMAIN_ORBIT))
    digest = hashlib.sha256(seed + int(index).to_bytes(8, "little")).digest()
    return int.from_bytes(digest[:8], "little")


def set_seed(spec, state, epoch, seed):
    mix_index = (epoch - spec.MIN_SEED_LOOKAHEAD - 1) % spec.EPOCHS_PER_HISTORICAL_VECTOR
    state.randao_mixes[mix_index] = hashlib.sha256(seed.to_bytes(8, "little")).digest()


@with_phases([PQ])
@spec_configured_state_test({**fork_epochs_at_genesis(PQ), **NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_larger_candidate_replaces_smallest_core_validator(spec, state):
    """
    A candidate outside a full core that holds more than its smallest validator
    takes its place in the epoch after next; the smallest, at the highest
    tie-break on a tie, leaves.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    set_effective_balance(spec, state, outside[0], 40)
    epoch = target_epoch(spec, state)
    previous = get_core(spec, state, epoch - 1)
    assert len(previous) == CAP
    smallest = max(previous, key=lambda index: tie_rank(spec, state, epoch, index))

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    assert outside[0] in core
    assert smallest not in core
    assert len(core) == CAP
    # What is left can wait only for a tied 32 ETH entrant
    assert state.core_entry_balance < 32 * ETH


@with_phases([PQ])
@spec_configured_state_test(
    {**fork_epochs_at_genesis(PQ), **NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP}
)
def test_tie_without_budget_keeps_core(spec, state):
    """
    With no entry budget, candidates outside a full core that hold as much as
    its validators do not enter, whatever their tie-break.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    epoch = target_epoch(spec, state)
    previous = get_core(spec, state, epoch - 1)

    yield from run_attesting_set_update(spec, state)

    assert set(get_core(spec, state, epoch)) == set(previous)


@with_phases([PQ])
@spec_configured_state_test({**fork_epochs_at_genesis(PQ), **NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_tie_rotates_by_seed_within_budget(spec, state):
    """
    Every validator holds 32 ETH. Within the entry budget, each entrant with a
    lower tie-break than the core's highest takes that validator's seat, best
    entrant first, until the budget or the entrants run out.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    epoch = target_epoch(spec, state)
    seats = int(spec.get_core_entry_churn_limit(state)) // (32 * ETH)
    assert 0 < seats < len(outside)
    rank = {index: tie_rank(spec, state, epoch, index) for index in range(len(state.validators))}
    expected = set(get_core(spec, state, epoch - 1))
    for entrant in sorted(outside, key=rank.get)[:seats]:
        last = max(expected, key=rank.get)
        if rank[entrant] > rank[last]:
            break
        expected = expected - {last} | {entrant}

    yield from run_attesting_set_update(spec, state)

    core = set(get_core(spec, state, epoch))
    assert core == expected
    assert core != set(range(CAP))


@with_phases([PQ])
@with_presets([MINIMAL], reason="sized to the minimal preset's validator count and churn")
@spec_configured_state_test({**fork_epochs_at_genesis(PQ), **NO_ORBIT, "CORE_SIZE": CAP})
def test_entry_budget_accumulates_while_entrant_waits(spec, state):
    """
    An entrant larger than one epoch's entry churn waits while the budget
    grows by the churn at each update, enters once it is covered, and the
    budget then resets.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    # Half the consolidation churn of the attesting set's stake, computed here
    # rather than read from the function under test
    total = sum(
        int(state.validators[index].effective_balance)
        for index in spec.get_active_validator_indices(state, spec.get_current_epoch(state))
    )
    consolidation_churn = total // int(spec.config.CONSOLIDATION_CHURN_LIMIT_QUOTIENT)
    consolidation_churn -= consolidation_churn % int(spec.EFFECTIVE_BALANCE_INCREMENT)
    churn = consolidation_churn // 2
    assert churn > 0
    assert spec.get_core_entry_churn_limit(state) == churn
    # Covered by three epochs of churn, not by two
    set_effective_balance(spec, state, outside[0], 3 * churn // ETH)
    assert state.validators[outside[0]].effective_balance > 2 * churn
    epoch = target_epoch(spec, state)
    # The update overwrites the previous epoch's set, which the epoch
    # processing before the last update still reads
    previous = spec.get_previous_epoch(state) % spec.ATTESTING_SET_EPOCHS
    previous_set = state.attesting_sets[previous].copy()
    for epochs in (1, 2):
        spec.process_attesting_set_update(state)
        assert outside[0] not in get_core(spec, state, epoch)
        assert state.core_entry_balance == epochs * churn
    state.attesting_sets[previous] = previous_set

    yield from run_attesting_set_update(spec, state)

    assert outside[0] in get_core(spec, state, epoch)
    assert state.core_entry_balance == 0


@with_phases([PQ])
@spec_configured_state_test(
    {**fork_epochs_at_genesis(PQ), **CHURN, "CORE_SIZE": CAP, "ORBIT_SIZE": 4}
)
def test_orbit_drawn_uniformly_from_candidates_outside_core(spec, state):
    """
    The orbit is ``ORBIT_SIZE`` candidates outside the core, whatever their
    effective balance, and its candidate count is the number outside the core.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    epoch = target_epoch(spec, state)

    yield from run_attesting_set_update(spec, state)

    attesting_set = spec.get_attesting_set(state, epoch)
    assert attesting_set.epoch == epoch
    assert attesting_set.orbit_candidate_count == len(outside)
    assert len(attesting_set.orbit) == 4
    assert list(attesting_set.orbit) == sorted(set(attesting_set.orbit))
    assert set(attesting_set.orbit) <= set(outside)
    assert list(spec.get_active_validator_indices(state, epoch)) == sorted(
        list(attesting_set.core) + list(attesting_set.orbit)
    )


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
    yield "post", None


@with_phases([PQ])
@spec_configured_state_test({**fork_epochs_at_genesis(PQ), **NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_no_core_entry_during_inactivity_leak(spec, state):
    """
    During an inactivity leak no candidate enters the core, however large, and
    the budget gains no churn; a core validator that exits still leaves, and
    the budget keeps its effective balance.
    """
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    set_effective_balance(spec, state, outside[0], 64)
    state.core_entry_balance = spec.Gwei(ETH)
    leaver = 0
    state.validators[leaver].exit_epoch = spec.get_current_epoch(state)
    epoch = target_epoch(spec, state)

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    assert outside[0] not in core
    assert leaver not in core
    assert len(core) == CAP - 1
    assert state.core_entry_balance == ETH + state.validators[leaver].effective_balance


@with_phases([PQ])
@spec_configured_state_test({**fork_epochs_at_genesis(PQ), **NO_CHURN, "CORE_SIZE": CAP})
def test_leak_refills_emptied_core(spec, state):
    """
    A core that its last validator leaves during an inactivity leak takes
    entrants, funded by the effective balance that left, so that the orbit
    alone never justifies against an empty core.
    """
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    epoch = target_epoch(spec, state)
    leaver = 0
    previous = spec.get_attesting_set(state, epoch - 1)
    state.attesting_sets[(epoch - 1) % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
        epoch=previous.epoch,
        core=spec.AttestingSetIndices(data=[leaver]),
        orbit=previous.orbit,
        orbit_candidate_count=previous.orbit_candidate_count,
    )
    state.validators[leaver].exit_epoch = spec.get_current_epoch(state)

    yield from run_attesting_set_update(spec, state)

    attesting_set = spec.get_attesting_set(state, epoch)
    assert leaver not in attesting_set.core
    assert len(attesting_set.core) == 1
    assert len(attesting_set.orbit) > 0
    assert state.core_entry_balance == 0


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP})
def test_seat_freed_during_leak_refills_after_it(spec, state):
    """
    A seat freed during an inactivity leak stays empty while it lasts, and
    once finality resumes the effective balance that left refills it, with no
    churn.
    """
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    leaver = 0
    state.validators[leaver].exit_epoch = spec.get_current_epoch(state)
    epoch = target_epoch(spec, state)
    next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    assert len(get_core(spec, state, epoch)) == CAP - 1
    assert state.core_entry_balance == state.validators[leaver].effective_balance

    # Finality resumes before the next epoch's update
    state.finalized_checkpoint.epoch = spec.get_previous_epoch(state)
    next_epoch(spec, state)
    assert not spec.is_in_inactivity_leak(state)

    core = get_core(spec, state, epoch + 1)
    best = min(outside, key=lambda index: tie_rank(spec, state, epoch + 1, index))
    assert best in core
    assert len(core) == CAP
    assert state.core_entry_balance == 0
    yield "post", None


@with_phases([PQ])
@spec_configured_state_test(
    {**fork_epochs_at_genesis(PQ), **NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP}
)
def test_seat_freed_by_exit_refills_with_equal_balance(spec, state):
    """
    With no churn, a seat freed by an exit is filled in the next update by a
    candidate of the leaver's effective balance, funded by what left.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    leaver = 0
    epoch = target_epoch(spec, state)
    state.validators[leaver].exit_epoch = epoch
    assert spec.get_core_entry_churn_limit(state) == 0
    assert state.core_entry_balance == 0
    assert state.validators[outside[0]].effective_balance == (
        state.validators[leaver].effective_balance
    )

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    best = min(outside, key=lambda index: tie_rank(spec, state, epoch, index))
    assert leaver not in core
    assert best in core
    assert set(core) - set(range(CAP)) == {best}
    assert state.core_entry_balance == 0


@with_phases([PQ])
@spec_configured_state_test(
    {**fork_epochs_at_genesis(PQ), **NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP}
)
def test_exiting_candidate_does_not_enter_core(spec, state):
    """
    A candidate outside the core that is exiting does not enter it, even when
    it outranks every other candidate and a seat is free: the seat an exit
    frees goes to the best-ranked candidate that is not exiting.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    leaver = 0
    epoch = target_epoch(spec, state)
    state.validators[leaver].exit_epoch = epoch
    # The candidates tie at 32 ETH; the best-ranked one is exiting, but is
    # still a candidate at the epoch
    exiting, best = sorted(outside, key=lambda index: tie_rank(spec, state, epoch, index))[:2]
    state.validators[exiting].exit_epoch = epoch + 1
    assert exiting in spec.get_attesting_candidates(state, epoch)

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    assert leaver not in core
    assert exiting not in core
    assert set(core) - set(range(CAP)) == {best}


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


@with_phases([PQ])
@spec_configured_state_test(
    {**fork_epochs_at_genesis(PQ), **NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP}
)
def test_larger_entrant_waits_for_excess_over_freed_seat(spec, state):
    """
    When a 32 ETH core validator exits and the largest waiting candidate holds
    ``MAX_EFFECTIVE_BALANCE_PQ``, the freed balance does not cover it: it waits
    for the excess, the seat stays empty, and the budget keeps what left.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    big = outside[0]
    set_effective_balance(spec, state, big, spec.MAX_EFFECTIVE_BALANCE_PQ // ETH)
    leaver = 0
    assert state.validators[leaver].effective_balance == 32 * ETH
    epoch = target_epoch(spec, state)
    state.validators[leaver].exit_epoch = epoch

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    assert big not in core
    assert outside[1] not in core
    assert len(core) == CAP - 1
    assert state.core_entry_balance == 32 * ETH


def set_max_balance(spec, state, index):
    """
    Give the validator at ``index`` compounding credentials that cap its
    effective balance at ``MAX_EFFECTIVE_BALANCE_PQ``, and that balance.
    """
    max_eth = spec.MAX_EFFECTIVE_BALANCE_PQ // ETH
    validator = state.validators[index]
    validator.withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX
        + int(max_eth).to_bytes(2, "little")
        + b"\x00" * 9
        + validator.withdrawal_credentials[12:]
    )
    set_effective_balance(spec, state, index, max_eth)


@with_phases([PQ])
@spec_configured_state_test({**NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP})
def test_leak_banks_at_most_max_effective_balance(spec, state):
    """
    Two core validators of ``MAX_EFFECTIVE_BALANCE_PQ`` leave during a leak,
    but the budget banks only one ``MAX_EFFECTIVE_BALANCE_PQ``. After the
    leak, one freed seat refills at once; the other refills later, from a
    departure.
    """
    first, second, later = 0, 1, 2
    for index in (first, second, later):
        set_max_balance(spec, state, index)
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    for index in outside[:2]:
        set_max_balance(spec, state, index)

    # Both leave during the leak
    for index in (first, second):
        state.validators[index].exit_epoch = spec.get_current_epoch(state)
    epoch = target_epoch(spec, state)
    next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    assert len(get_core(spec, state, epoch)) == CAP - 2
    assert state.core_entry_balance == spec.MAX_EFFECTIVE_BALANCE_PQ

    # Finality resumes: the banked balance refills one seat
    state.finalized_checkpoint.epoch = spec.get_previous_epoch(state)
    epoch = target_epoch(spec, state)
    next_epoch(spec, state)
    assert not spec.is_in_inactivity_leak(state)
    core = get_core(spec, state, epoch)
    first_in, second_in = sorted(outside[:2], key=lambda index: tie_rank(spec, state, epoch, index))
    assert first_in in core
    assert second_in not in core
    assert len(core) == CAP - 1
    assert state.core_entry_balance == 0

    # A later departure funds the other; the leak penalties are restored
    for index in (later, second_in):
        set_max_balance(spec, state, index)
    state.finalized_checkpoint.epoch = spec.get_previous_epoch(state)
    epoch = target_epoch(spec, state)
    state.validators[later].exit_epoch = epoch
    next_epoch(spec, state)
    core = get_core(spec, state, epoch)
    assert later not in core
    assert second_in in core
    assert len(core) == CAP - 1
    yield "post", None
