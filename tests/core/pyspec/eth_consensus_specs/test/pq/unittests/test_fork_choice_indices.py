from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store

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
