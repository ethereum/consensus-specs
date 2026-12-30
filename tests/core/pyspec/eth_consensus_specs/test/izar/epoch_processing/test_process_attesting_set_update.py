import hashlib

from eth_consensus_specs.test.context import (
    fork_epochs_at_genesis,
    spec_configured_state_test,
    with_izar_and_later,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import IZAR, MINIMAL
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    CHURN,
    fixed_churn,
    get_core,
    NO_CHURN,
    NO_ORBIT,
    outside_core,
    SEAT_CHURN,
    target_epoch,
)
from eth_consensus_specs.test.helpers.state import next_epoch

ETH = 10**9
CAP = 48


def run_attesting_set_update(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_attesting_set_update")


def set_effective_balance(spec, state, index, eth):
    state.validators[index].effective_balance = eth * ETH
    state.balances[index] = eth * ETH


def tie_rank(spec, state, epoch, index):
    """
    The tie-break of the validator at ``index`` for the core of ``epoch``,
    lowest first: the first 8 bytes of SHA-256 of the epoch's orbit seed and
    the index, little-endian.
    """
    seed = bytes(spec.get_seed(state, epoch, spec.DOMAIN_ORBIT))
    digest = hashlib.sha256(seed + int(index).to_bytes(8, "little")).digest()
    return int.from_bytes(digest[:8], "little")


@with_izar_and_later
@spec_configured_state_test({**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_larger_candidate_replaces_smallest_core_validator(spec, state):
    """
    A candidate outside a full core that holds more than its smallest validator
    takes its place in the epoch after next; the smallest, at the highest
    tie-break on a tie, leaves. The displacement costs the entrant's balance
    plus twice the displaced one's, 40 + 2 * 32 ETH, the whole churn.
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
    assert spec.get_core_entry_churn_limit(state) == 104 * ETH
    assert state.core_entry_balance == 0


@with_izar_and_later
@spec_configured_state_test({**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_core_sorted_by_validator_index(spec, state):
    """
    The update stores the core sorted by validator index, not in rank order:
    an entrant that tops the ranking, at a higher index than every validator
    that stays, comes last.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    set_effective_balance(spec, state, outside[0], 40)
    epoch = target_epoch(spec, state)

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    ranked = sorted(core, key=lambda index: spec.get_core_rank(state, epoch, index))
    assert ranked[0] == outside[0]
    assert core[-1] == outside[0]
    assert core == sorted(set(core))


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **fixed_churn(103), "CORE_SIZE": CAP}
)
def test_displacement_short_of_twice_displaced_balance_waits(spec, state):
    """
    One ETH short of 40 + 2 * 32, a 40 ETH candidate does not displace a 32 ETH
    validator of a full core; it waits and the budget carries the churn.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    set_effective_balance(spec, state, outside[0], 40)
    epoch = target_epoch(spec, state)
    previous = get_core(spec, state, epoch - 1)

    yield from run_attesting_set_update(spec, state)

    assert set(get_core(spec, state, epoch)) == set(previous)
    assert state.core_entry_balance == 103 * ETH


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP}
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


@with_izar_and_later
@spec_configured_state_test(
    {
        **fork_epochs_at_genesis(IZAR),
        **NO_ORBIT,
        **fixed_churn(200),
        "CORE_SIZE": CAP,
        # Only the first core of the upgrade uses the seed of this epoch
        "INITIAL_CORE_SEED_EPOCH": 1,
    }
)
def test_tie_rotates_by_seed_within_budget(spec, state):
    """
    Every validator holds 32 ETH. Within the entry budget, each entrant with a
    lower tie-break than the core's highest takes that validator's seat, best
    entrant first, until the budget or the entrants run out. Each displacement
    costs 32 + 2 * 32 ETH, so 200 ETH pays for two.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    epoch = target_epoch(spec, state)
    seats = 200 // (3 * 32)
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


def run_entry_budget_accumulates(spec, state, core_size):
    """
    Let an entrant wait until the entry budget of three epochs covers it.
    """
    next_epoch(spec, state)
    outside = list(range(core_size, len(state.validators)))
    outside_core(spec, state, outside)
    # The core entry churn, computed here rather than read from the function under
    # test
    total = sum(
        int(state.validators[index].effective_balance)
        for index in get_core(spec, state, spec.get_current_epoch(state))
    )
    churn = max(
        int(spec.config.MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA),
        total // int(spec.config.CORE_ENTRY_CHURN_LIMIT_QUOTIENT),
    )
    churn -= churn % int(spec.EFFECTIVE_BALANCE_INCREMENT)
    assert spec.get_core_entry_churn_limit(state) == churn
    # The entrant displaces a 32 ETH validator: covered by three epochs of
    # churn, not by two
    set_effective_balance(spec, state, outside[0], (3 * churn - 2 * 32 * ETH) // ETH)
    assert state.validators[outside[0]].effective_balance + 2 * 32 * ETH > 2 * churn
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


@with_izar_and_later
@with_presets([MINIMAL], reason="sized to the minimal preset's validator count and churn")
@spec_configured_state_test({**fork_epochs_at_genesis(IZAR), **NO_ORBIT, "CORE_SIZE": CAP})
def test_entry_budget_accumulates_while_entrant_waits(spec, state):
    """
    An entrant whose displacement costs more than one epoch's entry churn waits
    while the budget grows by the churn at each update, enters once it is
    covered, and the budget then resets.
    """
    yield from run_entry_budget_accumulates(spec, state, core_size=CAP)


@with_izar_and_later
@with_presets([MINIMAL], reason="sized to the minimal preset's validator count and churn")
@spec_configured_state_test(
    {
        **fork_epochs_at_genesis(IZAR),
        **NO_ORBIT,
        "CORE_SIZE": CAP // 2,
        "CORE_ENTRY_CHURN_LIMIT_QUOTIENT": 8,
    }
)
def test_entry_budget_with_exit_churn_at_minimum(spec, state):
    """
    As above, with a core so small that the exit churn is at its minimum, while
    the core entry churn is above it and less than twice the exit churn.
    """
    yield from run_entry_budget_accumulates(spec, state, core_size=CAP // 2)
    exit_churn = spec.config.MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA
    assert spec.get_exit_churn_limit(state) == exit_churn
    assert exit_churn < spec.get_core_entry_churn_limit(state) < 2 * exit_churn


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(IZAR), **CHURN, "CORE_SIZE": CAP, "ORBIT_SIZE": 4}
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


@with_izar_and_later
@spec_configured_state_test({**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_no_core_entry_during_inactivity_leak(spec, state):
    """
    During an inactivity leak no candidate enters the core, however large, and
    the budget is unchanged; a core validator that exits still leaves.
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
    assert state.core_entry_balance == ETH


@with_izar_and_later
@spec_configured_state_test({**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_leak_keeps_core_sorted_by_validator_index(spec, state):
    """
    During an inactivity leak the core takes no entrant, and the update stores
    the validators that stay sorted by validator index, whatever the order of
    the previous core.
    """
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    set_effective_balance(spec, state, outside[0], 40)
    epoch = target_epoch(spec, state)
    previous = spec.get_attesting_set(state, epoch - 1)
    previous_core = list(previous.core)
    leaver = previous_core[0]
    state.validators[leaver].exit_epoch = spec.get_current_epoch(state)
    state.attesting_sets[(epoch - 1) % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
        epoch=previous.epoch,
        core=spec.AttestingSetIndices(data=list(reversed(previous_core))),
        orbit=previous.orbit,
        orbit_candidate_count=previous.orbit_candidate_count,
    )

    yield from run_attesting_set_update(spec, state)

    core = get_core(spec, state, epoch)
    assert core == sorted(index for index in previous_core if index != leaver)


@with_izar_and_later
@spec_configured_state_test({**fork_epochs_at_genesis(IZAR), **SEAT_CHURN, "CORE_SIZE": CAP})
def test_leak_refills_emptied_core(spec, state):
    """
    A core that its last validator leaves during an inactivity leak takes
    entrants within the churn, so that the orbit alone never justifies against
    an empty core.
    """
    for _ in range(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    epoch = target_epoch(spec, state)
    previous = spec.get_attesting_set(state, epoch - 1)
    # A member of the previous core, so that it is not also in the orbit that is kept
    leaver = min(previous.core)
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


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **SEAT_CHURN, "CORE_SIZE": CAP}
)
def test_seat_freed_during_leak_refills_after_it(spec, state):
    """
    A seat freed during an inactivity leak stays empty while it lasts, and
    once finality resumes the churn refills it: a free seat costs only the
    entrant's balance.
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
    assert state.core_entry_balance == 0

    # Finality resumes before the next epoch's update
    state.finalized_checkpoint.epoch = spec.get_previous_epoch(state)
    yield from run_attesting_set_update(spec, state)
    assert not spec.is_in_inactivity_leak(state)

    core = get_core(spec, state, epoch + 1)
    best = min(outside, key=lambda index: tie_rank(spec, state, epoch + 1, index))
    assert best in core
    assert len(core) == CAP
    assert state.core_entry_balance == 0


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP}
)
def test_seat_freed_by_exit_adds_no_entry_budget(spec, state):
    """
    With no churn, a seat freed by an exit stays empty, though a candidate of
    the leaver's effective balance waits: a departure funds no entry.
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
    assert leaver not in core
    assert set(core) == set(range(CAP)) - {leaver}
    assert state.core_entry_balance == 0


@with_izar_and_later
@spec_configured_state_test({**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_budget_resets_once_every_entrant_enters(spec, state):
    """
    A seat freed by an exit takes the one 32 ETH candidate, the only entrant,
    since every other candidate holds 31 ETH; the 72 ETH of churn left over is
    not carried.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    for index in outside[1:]:
        set_effective_balance(spec, state, index, 31)
    leaver = 0
    epoch = target_epoch(spec, state)
    state.validators[leaver].exit_epoch = epoch

    yield from run_attesting_set_update(spec, state)

    assert set(get_core(spec, state, epoch)) == set(range(1, CAP)) | {outside[0]}
    assert state.core_entry_balance == 0


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP}
)
def test_slashed_core_validator_stays_until_exit_epoch(spec, state):
    """
    A slashed core validator is no longer a candidate, but stays in the core
    until its exit epoch, and its seat is not refilled before then.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    slashed = 0
    epoch = target_epoch(spec, state)
    state.validators[slashed].slashed = True
    state.validators[slashed].exit_epoch = epoch + 1
    assert slashed not in spec.get_attesting_candidates(state, epoch)
    previous = get_core(spec, state, epoch - 1)

    yield from run_attesting_set_update(spec, state)

    assert set(get_core(spec, state, epoch)) == set(previous)
    assert state.core_entry_balance == 0


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **SEAT_CHURN, "CORE_SIZE": CAP}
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


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **SEAT_CHURN, "CORE_SIZE": CAP}
)
def test_larger_entrant_waits_for_churn_over_freed_seat(spec, state):
    """
    When a 32 ETH core validator exits and the best waiting candidate holds
    ``MAX_EFFECTIVE_BALANCE_ELECTRA``, one epoch's churn does not cover it: it
    waits, the 32 ETH candidates behind it wait too, the seat stays empty, and
    the budget keeps the churn.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    big = outside[0]
    set_effective_balance(spec, state, big, spec.MAX_EFFECTIVE_BALANCE_ELECTRA // ETH)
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


@with_izar_and_later
@spec_configured_state_test({**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_core_root_commits_to_core_members(spec, state):
    """
    The set fixed for the epoch after next commits to its core members: the
    hash tree root of the ``CoreMembers`` of the core, in the core's order, with
    the keys, effective balances and slashed status of the state that fixed it.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    set_effective_balance(spec, state, outside[0], 40)
    epoch = target_epoch(spec, state)

    yield from run_attesting_set_update(spec, state)

    attesting_set = spec.get_attesting_set(state, epoch)
    core = list(attesting_set.core)
    members = spec.compute_core_members(state, core)
    assert attesting_set.core_root == spec.hash_tree_root(members)
    assert len(members) == len(core) == CAP
    assert [member.validator_index for member in members] == core
    for member in members:
        validator = state.validators[member.validator_index]
        assert member.pubkey == validator.pubkey
        assert member.effective_balance == validator.effective_balance
        assert not member.slashed
    assert any(member.effective_balance == 40 * ETH for member in members)


@with_izar_and_later
@spec_configured_state_test(
    {**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **NO_CHURN, "CORE_SIZE": CAP}
)
def test_core_root_follows_effective_balances(spec, state):
    """
    With the same core, the committed root changes when a core member's
    effective balance changes before the update, and stays the same when only
    the balance of a validator outside the core changes.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    epoch = target_epoch(spec, state)
    previous = get_core(spec, state, epoch - 1)

    yield from run_attesting_set_update(spec, state)

    assert set(get_core(spec, state, epoch)) == set(previous)
    root = spec.get_attesting_set(state, epoch).core_root
    changed = state.copy()
    set_effective_balance(spec, changed, previous[0], 40)
    assert spec.hash_tree_root(spec.compute_core_members(changed, previous)) != root
    unchanged = state.copy()
    set_effective_balance(spec, unchanged, outside[0], 40)
    assert spec.hash_tree_root(spec.compute_core_members(unchanged, previous)) == root


@with_izar_and_later
@spec_configured_state_test({**fork_epochs_at_genesis(IZAR), **NO_ORBIT, **CHURN, "CORE_SIZE": CAP})
def test_core_root_marks_slashed_members(spec, state):
    """
    A slashed validator stays in the core until its exit epoch. The set fixed at
    the end of the epoch of the slashing marks it as slashed and keeps its
    effective balance, while the sets fixed before do not mark it.
    """
    next_epoch(spec, state)
    outside_core(spec, state, list(range(CAP, len(state.validators))))
    epoch = target_epoch(spec, state)
    slashed = get_core(spec, state, epoch - 1)[0]
    balance = state.validators[slashed].effective_balance
    earlier_root = spec.get_attesting_set(state, epoch - 1).core_root
    spec.slash_validator(state, slashed)
    assert state.validators[slashed].exit_epoch > epoch

    yield from run_attesting_set_update(spec, state)

    assert spec.get_attesting_set(state, epoch - 1).core_root == earlier_root
    attesting_set = spec.get_attesting_set(state, epoch)
    members = spec.compute_core_members(state, list(attesting_set.core))
    assert attesting_set.core_root == spec.hash_tree_root(members)
    assert [member.validator_index for member in members if member.slashed] == [slashed]
    assert next(m for m in members if m.slashed).effective_balance == balance
