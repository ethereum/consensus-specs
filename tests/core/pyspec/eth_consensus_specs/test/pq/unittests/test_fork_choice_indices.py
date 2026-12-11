from eth_consensus_specs.test.context import (
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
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


@with_phases([PQ])
@spec_state_test
def test_counts_core_of_epoch_only(spec, state):
    """
    Fork choice counts only the core of the state's epoch: no orbit, and not
    the next epoch's entrant.
    """
    set_attesting_sets(spec, state)
    assert spec.get_fork_choice_indices(state) == set(CORE_J)
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_attestation_score_counts_core_votes_only(spec, state):
    """
    A vote from the orbit weighs nothing, whether justification is on time or
    delayed; a core vote weighs in both.
    """
    set_attesting_sets(spec, state)
    orbit_voter, core_voter = ORBIT_J[0], CORE_J[0]
    expected_score = state.validators[core_voter].effective_balance
    for slot in (spec.SLOTS_PER_EPOCH, 2 * spec.SLOTS_PER_EPOCH):
        store = store_at_slot(spec, state, slot)
        root = store.justified_checkpoint.root
        node = spec.ForkChoiceNode(root=root, payload_status=spec.PAYLOAD_STATUS_PENDING)
        for voter in (orbit_voter, core_voter):
            store.latest_messages[voter] = spec.LatestMessage(
                slot=0, root=root, payload_present=False
            )
        assert spec.get_attestation_score(store, node, state) == expected_score
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_committee_fraction_counts_core(spec, state):
    """
    Proposer boost and the reorg thresholds are fractions of the stake of the
    core of the state's epoch.
    """
    set_attesting_sets(spec, state)
    total = sum(int(state.validators[index].effective_balance) for index in CORE_J)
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
    # The first slot of an epoch, so that no committee of the epoch has voted
    store = store_at_slot(spec, state, spec.SLOTS_PER_EPOCH)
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


# A core and a larger orbit for the epoch of the state and the next, so that
# each slot's committees hold orbit members
CORE = list(range(8))
ORBIT = list(range(8, 24))


def set_core_and_orbit(spec, state):
    for epoch in (0, 1):
        state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
            epoch=epoch,
            core=spec.AttestingSetIndices(data=CORE),
            orbit=spec.AttestingSetIndices(data=ORBIT),
            orbit_candidate_count=spec.Uint64(len(ORBIT)),
        )


def slot_committee(spec, state, slot):
    members = set()
    for index in range(spec.get_committee_count_per_slot(state, 0)):
        members.update(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index)))
    return members


def balance(state, indices):
    return sum(int(state.validators[index].effective_balance) for index in indices)


@with_phases([PQ])
@with_presets([MINIMAL], reason="needs orbit members in the first slot's committees")
@spec_state_test
def test_head_weakness_ignores_orbit_equivocators(spec, state):
    """
    An equivocating orbit member in the head's slot adds nothing to the head's
    weight: with no votes the head stays below the reorg threshold, though the
    equivocator's balance alone would lift it above.
    """
    set_core_and_orbit(spec, state)
    store = store_at_slot(spec, state, 1)
    head_root = store.justified_checkpoint.root
    assert store.blocks[head_root].slot == 0
    equivocator = min(slot_committee(spec, state, 0) & set(ORBIT))
    store.equivocating_indices.add(equivocator)
    threshold = balance(state, CORE) // int(spec.SLOTS_PER_EPOCH) * 20 // 100
    assert threshold == spec.calculate_committee_fraction(
        state, spec.config.REORG_HEAD_WEIGHT_THRESHOLD
    )
    assert balance(state, [equivocator]) >= threshold

    assert spec.is_head_weak(store, head_root)
    yield "post", None


def vote(spec, store, index, root):
    store.latest_messages[index] = spec.LatestMessage(slot=0, root=root, payload_present=False)


@with_phases([PQ])
@spec_state_test
def test_node_support_counts_core_votes_only(spec, state):
    """
    Support between slots counts the votes of core members of those slots'
    committees; an orbit member's vote for the same node adds nothing.
    """
    set_core_and_orbit(spec, state)
    store = store_at_slot(spec, state, spec.SLOTS_PER_EPOCH)
    root = store.justified_checkpoint.root
    core_voter, orbit_voter = CORE[1], ORBIT[1]
    for index in (core_voter, orbit_voter):
        vote(spec, store, index, root)
    nodes = {spec.get_supported_node(store, store.latest_messages[core_voter])}

    support = spec.get_node_support_between_slots(
        store, state, nodes, spec.Slot(0), spec.Slot(spec.SLOTS_PER_EPOCH - 1)
    )
    assert support == balance(state, [core_voter])
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_committee_weight_over_full_epoch_counts_core_only(spec, state):
    """
    The committee weight of a range covering a whole epoch is the core's stake,
    not the attesting set's: the orbit sits in the epoch's committees but its
    votes count for nothing. The core's balances differ, so its weight per slot
    does too.
    """
    set_core_and_orbit(spec, state)
    for index in CORE:
        state.validators[index].effective_balance = (
            33 + 7 * index
        ) * spec.EFFECTIVE_BALANCE_INCREMENT
    store = store_at_slot(spec, state, spec.SLOTS_PER_EPOCH)
    end = spec.Slot(spec.SLOTS_PER_EPOCH - 1)
    assert spec.is_full_validator_set_covered(spec.Slot(0), end)

    weight = spec.compute_committee_weight_between_slots(store, state, spec.Slot(0), end)
    assert weight == balance(state, CORE)
    assert weight < balance(state, CORE + ORBIT)
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_equivocation_score_counts_core_only(spec, state):
    """
    An equivocating orbit member adds nothing to the equivocation score; an
    equivocating core member adds its balance.
    """
    set_core_and_orbit(spec, state)
    store = store_at_slot(spec, state, spec.SLOTS_PER_EPOCH)
    core_equivocator, orbit_equivocator = CORE[2], ORBIT[2]
    store.equivocating_indices.update({core_equivocator, orbit_equivocator})

    score = spec.get_equivocation_score(
        store, state, spec.Slot(0), spec.Slot(spec.SLOTS_PER_EPOCH - 1)
    )
    assert score == balance(state, [core_equivocator])
    yield "post", None
