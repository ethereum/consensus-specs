from eth_consensus_specs.test.context import (
    spec_state_test,
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store
from eth_consensus_specs.test.helpers.gossip import get_store_from_state
from eth_consensus_specs.test.helpers.state import next_epoch

# The attesting sets the state holds for its epoch J = 0 and for J + 1
CORE_J = list(range(8))
ORBIT_J = [8, 9]
CORE_NEXT = list(range(7)) + [10]
ORBIT_NEXT = [11, 12]


def set_attesting_sets(spec, state):
    for epoch, core, orbit in ((0, CORE_J, ORBIT_J), (1, CORE_NEXT, ORBIT_NEXT)):
        state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
            epoch=epoch,
            core=spec.AttestingSetIndices(data=core),
            orbit=spec.AttestingSetIndices(data=orbit),
            orbit_candidate_count=spec.Uint64(len(orbit)),
        )


def store_at_slot(spec, state, slot):
    store = get_genesis_forkchoice_store(spec, state)
    store.time_ms = store.genesis_time_ms + slot * spec.config.SLOT_DURATION_MS
    return store


def union():
    return set(CORE_J + ORBIT_J + CORE_NEXT + ORBIT_NEXT)


@with_phases([PQ])
@spec_state_test
def test_on_time_counts_sets_of_epoch_and_next(spec, state):
    """
    With the state one epoch behind the store, fork choice counts the attesting
    sets of the state's epoch and the next, orbits included.
    """
    set_attesting_sets(spec, state)
    store = store_at_slot(spec, state, spec.SLOTS_PER_EPOCH)
    assert spec.get_fork_choice_indices(store, state) == union()
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_anchor_epoch_counts_sets_of_epoch_and_next(spec, state):
    """
    A store in the state's own epoch, as an anchor store can be, is on time.
    """
    set_attesting_sets(spec, state)
    store = store_at_slot(spec, state, 0)
    assert spec.get_fork_choice_indices(store, state) == union()
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_delay_counts_core_of_epoch_only(spec, state):
    """
    With the state two epochs behind the store, fork choice counts only the
    core of the state's epoch: no orbit, and not the next epoch's entrant.
    """
    set_attesting_sets(spec, state)
    store = store_at_slot(spec, state, 2 * spec.SLOTS_PER_EPOCH)
    assert spec.get_fork_choice_indices(store, state) == set(CORE_J)
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_epoch_boundary_switches_at_first_slot(spec, state):
    """
    The rule depends on the store's epoch only: the last slot of J + 1 counts
    both sets, and the first slot of J + 2 counts the core of J.
    """
    set_attesting_sets(spec, state)
    last = store_at_slot(spec, state, 2 * spec.SLOTS_PER_EPOCH - 1)
    first = store_at_slot(spec, state, 2 * spec.SLOTS_PER_EPOCH)
    assert spec.get_fork_choice_indices(last, state) == union()
    assert spec.get_fork_choice_indices(first, state) == set(CORE_J)
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_attestation_score_drops_orbit_vote_on_delay(spec, state):
    """
    A vote from the next epoch's orbit weighs in fork choice on time and weighs
    nothing once justification is delayed; a core vote weighs in both.
    """
    set_attesting_sets(spec, state)
    orbit_voter, core_voter = ORBIT_NEXT[0], CORE_J[0]
    for slot, expected in (
        (spec.SLOTS_PER_EPOCH, {orbit_voter, core_voter}),
        (2 * spec.SLOTS_PER_EPOCH, {core_voter}),
    ):
        store = store_at_slot(spec, state, slot)
        root = store.justified_checkpoint.root
        node = spec.ForkChoiceNode(root=root, payload_status=spec.PAYLOAD_STATUS_PENDING)
        for voter in (orbit_voter, core_voter):
            store.latest_messages[voter] = spec.LatestMessage(
                slot=0, root=root, payload_present=False
            )
        expected_score = sum(state.validators[index].effective_balance for index in expected)
        assert spec.get_attestation_score(store, node, state) == expected_score
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_committee_fraction_counts_next_epoch_set(spec, state):
    """
    Proposer boost and the reorg thresholds are fractions of the stake of the
    attesting set of the epoch after the state's, whatever the store's epoch.
    """
    set_attesting_sets(spec, state)
    total = sum(int(state.validators[index].effective_balance) for index in CORE_NEXT + ORBIT_NEXT)
    expected = total // int(spec.SLOTS_PER_EPOCH) * 40 // 100
    assert spec.calculate_committee_fraction(state, 40) == expected
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_ffg_support_counts_core_only(spec, state):
    """
    Fast confirmation's estimate of support for the current target counts the
    core of the current epoch only: an orbit vote for the target adds nothing,
    and the orbit is neither in the committee weight so far nor in the total.
    """
    set_attesting_sets(spec, state)
    slot = spec.SLOTS_PER_EPOCH // 2
    store = store_at_slot(spec, state, slot)
    target = spec.get_current_target(store)
    orbit_voter, core_voter = ORBIT_J[0], CORE_J[0]
    for voter in (orbit_voter, core_voter):
        store.latest_messages[voter] = spec.LatestMessage(
            slot=0, root=target.root, payload_present=False
        )
    score = int(state.validators[core_voter].effective_balance)
    assert spec.get_current_target_score(store) == score

    seen = set()
    for committee_slot in range(slot):
        for index in range(spec.get_committee_count_per_slot(state, 0)):
            seen.update(
                spec.get_beacon_committee(state, committee_slot, spec.CommitteeIndex(index))
            )
    assert seen & set(ORBIT_J)
    weight_so_far = sum(
        int(state.validators[index].effective_balance) for index in seen & set(CORE_J)
    )
    total = sum(int(state.validators[index].effective_balance) for index in CORE_J)
    threshold = spec.config.CONFIRMATION_BYZANTINE_THRESHOLD
    expected = max(0, score - weight_so_far // 100 * threshold) + (
        (total - weight_so_far) // 100 * (100 - threshold)
    )
    assert spec.compute_honest_ffg_support_for_current_target(store) == expected
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_ffg_justification_checks_count_core_only(spec, state):
    """
    With no votes yet, the honest support for the current target is three
    quarters of the core. That predicts justification against the core, but not
    against an attesting set whose orbit outweighs the core's spare quarter.
    """
    core, orbit = list(range(6)), list(range(6, 16))
    for epoch in (0, 1):
        state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
            epoch=epoch,
            core=spec.AttestingSetIndices(data=core),
            orbit=spec.AttestingSetIndices(data=orbit),
            orbit_candidate_count=spec.Uint64(len(orbit)),
        )
    store = store_at_slot(spec, state, 0)
    # The current target is not yet justified
    store.unrealized_justified_checkpoint = spec.Checkpoint()
    support = int(spec.compute_honest_ffg_support_for_current_target(store))
    core_total = sum(int(state.validators[index].effective_balance) for index in core)
    total = core_total + sum(int(state.validators[index].effective_balance) for index in orbit)
    assert 2 * core_total <= 3 * support < 2 * total
    assert spec.will_current_target_be_justified(store)
    assert core_total < 3 * support <= total
    assert spec.will_no_conflicting_checkpoint_be_justified(store)
    yield "post", None


FORK_EPOCH = 2


def upgrade_epoch_store(spec, state, justified_epoch, store_epoch):
    """
    A store with the justified checkpoint of ``justified_epoch`` and the clock
    in ``store_epoch``, and a state holding the attesting sets of the upgrade
    epoch and the next. The rule reads only the justified epoch, so the state
    stands in for the justified checkpoint state.
    """
    for _ in range(FORK_EPOCH):
        next_epoch(spec, state)
    assert spec.get_current_epoch(state) == FORK_EPOCH
    for epoch, core, orbit in (
        (FORK_EPOCH, CORE_J, ORBIT_J),
        (FORK_EPOCH + 1, CORE_NEXT, ORBIT_NEXT),
    ):
        state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
            epoch=epoch,
            core=spec.AttestingSetIndices(data=core),
            orbit=spec.AttestingSetIndices(data=orbit),
            orbit_candidate_count=spec.Uint64(len(orbit)),
        )
    store, _ = get_store_from_state(spec, state)
    store.justified_checkpoint = spec.Checkpoint(
        epoch=justified_epoch, root=store.justified_checkpoint.root
    )
    store.time_ms = store.genesis_time_ms + (
        spec.compute_start_slot_at_epoch(store_epoch) * spec.config.SLOT_DURATION_MS
    )
    return store


@with_phases([PQ])
@spec_test
@with_config_overrides({"PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_pre_upgrade_justified_two_epochs_back_counts_core(spec, phases, state):
    """
    With the justified checkpoint two epochs before the upgrade, the justified
    state holds no orbit of the chain; fork choice counts its core only.
    """
    store = upgrade_epoch_store(spec, state, FORK_EPOCH - 2, FORK_EPOCH)
    assert spec.get_fork_choice_indices(store, state) == set(CORE_J)
    yield "post", None


@with_phases([PQ])
@spec_test
@with_config_overrides({"PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_pre_upgrade_justified_previous_epoch_counts_core(spec, phases, state):
    """
    With the justified checkpoint at the epoch before the upgrade, fork choice
    still counts the core only, though justification is on time: one rule for
    every justified epoch before the upgrade is safe. Once justification reaches
    the upgrade epoch it counts both sets.
    """
    store = upgrade_epoch_store(spec, state, FORK_EPOCH - 1, FORK_EPOCH)
    assert spec.get_fork_choice_indices(store, state) == set(CORE_J)
    store.justified_checkpoint = spec.Checkpoint(
        epoch=FORK_EPOCH, root=store.justified_checkpoint.root
    )
    assert spec.get_fork_choice_indices(store, state) == union()
    yield "post", None
