from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import (
    run_epoch_processing_to,
    run_epoch_processing_with,
)
from eth_consensus_specs.test.helpers.pq.reserve import (
    add_entrant,
    finalize_entry,
    free_places,
    get_attester_activation_epoch,
    get_attester_exit_epoch,
    move_to_reserve,
    set_attester_record,
    set_fork_in_past,
)

# Minimal genesis has 64 validators; the cap leaves room for the reserve
CAP = 60


def run_process_seat_updates(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_seat_updates")


def setup_full_active_set(spec, state, inactive, unregistered=()):
    """
    The fork some epochs ago, ``inactive`` in the reserve since it, and
    the attesting set at the cap.
    """
    set_fork_in_past(spec, state)
    for index in inactive:
        move_to_reserve(spec, state, index, registered=index not in unregistered)
    current_epoch = spec.get_current_epoch(state)
    assert len(spec.get_active_validator_indices(state, current_epoch)) == CAP


def set_balance(spec, state, index, eth):
    state.validators[index].effective_balance = eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[index] = eth * spec.EFFECTIVE_BALANCE_INCREMENT


def promoted(spec, state, indices):
    return [
        index
        for index in indices
        if get_attester_activation_epoch(spec, state, index) < spec.FAR_FUTURE_EPOCH
    ]


def replaced(spec, state):
    return sorted(
        int(record.validator_index)
        for record in state.attester_records
        if record.attester_exit_epoch != spec.FAR_FUTURE_EPOCH
    )


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_refill_largest_balance_first(spec, state):
    """
    The seats go to the top seat candidates. The active validators hold 48 ETH
    here, so that the two freed seats are the only ones the reserve can win:
    2 is largest, and 3 and 4 tie with the active validators, which rank first,
    and then with each other, where the lower index ranks first.
    """
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    for index in spec.get_active_validator_indices(state, spec.get_current_epoch(state)):
        set_balance(spec, state, index, 48)
    for index, eth in ((1, 40), (2, 64), (3, 48), (4, 48)):
        set_balance(spec, state, index, eth)
    free_places(spec, state, [10, 11])

    yield from run_process_seat_updates(spec, state)

    assert promoted(spec, state, inactive) == [2, 3]
    assert get_attester_activation_epoch(spec, state, 2) <= get_attester_activation_epoch(
        spec, state, 3
    )
    assert get_attester_activation_epoch(spec, state, 3) > spec.get_current_epoch(state)
    assert replaced(spec, state) == []
    epoch = get_attester_activation_epoch(spec, state, 3)
    assert len(spec.get_active_validator_indices(state, epoch)) == CAP


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_refill_waits_for_exit_epoch(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    # Exiting, but not yet exited: its seat is still taken
    state.validators[10].exit_epoch = spec.get_current_epoch(state) + 1
    state.validators[10].withdrawable_epoch = spec.get_current_epoch(state) + 2

    yield from run_process_seat_updates(spec, state)

    assert promoted(spec, state, inactive) == []


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_refill_skips_unregistered_and_exited(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive, unregistered=[1])
    # 2 left the reserve by a full exit
    state.validators[2].exit_epoch = spec.get_current_epoch(state)
    state.validators[2].withdrawable_epoch = spec.get_current_epoch(state)
    free_places(spec, state, [10, 11, 12])

    yield from run_process_seat_updates(spec, state)

    assert promoted(spec, state, inactive) == [3, 4]


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_refill_waits_for_finalized_eligibility(spec, state):
    """
    A validator of the reserve whose eligibility epoch is not finalized takes
    no seat, as for an activation before the upgrade, so that every validator
    that takes a seat has an index at the finalized checkpoint.
    """
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    set_balance(spec, state, 1, 64)
    state.validators[1].activation_eligibility_epoch = state.finalized_checkpoint.epoch + 1
    free_places(spec, state, [10])

    yield from run_process_seat_updates(spec, state)

    assert not spec.is_refill_candidate(state, 1)
    assert promoted(spec, state, inactive) == [2]


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2, "CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 64},
    activate_at_genesis=True,
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_refill_stops_without_consolidation_churn(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    free_places(spec, state, [10])
    assert spec.get_consolidation_churn_limit(state) <= spec.MIN_ACTIVATION_BALANCE

    yield from run_process_seat_updates(spec, state)

    assert promoted(spec, state, inactive) == []


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_refill_charges_consolidation_churn(spec, state):
    """
    Each entry is booked on consolidation churn for its whole effective
    balance. The four validators of the reserve hold more than the active
    validators, so all four win seats: three take the freed seats, and the
    fourth replaces the smallest active validator, 63, the highest index of
    those that tie.
    """
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    # More than one epoch of consolidation churn each
    for index in inactive:
        set_balance(spec, state, index, 96)
    free_places(spec, state, [10, 11, 12])
    pre_earliest = state.earliest_consolidation_epoch

    yield from run_process_seat_updates(spec, state)

    assert promoted(spec, state, inactive) == inactive
    epochs = [get_attester_activation_epoch(spec, state, index) for index in inactive]
    assert epochs[0] < epochs[1] < epochs[2] < epochs[3]
    assert state.earliest_consolidation_epoch == epochs[3] > pre_earliest
    assert get_attester_exit_epoch(spec, state, 63) == epochs[3]
    assert replaced(spec, state) == [63]


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_refill_counts_scheduled_validators(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    free_places(spec, state, [10])
    # 1 is already scheduled into the freed seat
    set_attester_record(
        spec, state, 1, spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    )

    yield from run_process_seat_updates(spec, state)

    assert promoted(spec, state, inactive) == [1]


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_refill_skips_below_activation_balance(spec, state):
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    set_balance(spec, state, 1, 31)
    free_places(spec, state, [10])

    yield from run_process_seat_updates(spec, state)

    assert promoted(spec, state, inactive) == [2]


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_refill_returns_replaced_validator(spec, state):
    """
    A replaced validator whose record is pruned, after it hands its seat over,
    is a refill candidate.
    """
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    current_epoch = spec.get_current_epoch(state)
    # 20 was replaced and left the attesting set last epoch, and is the largest
    set_attester_record(spec, state, 20, spec.GENESIS_EPOCH, current_epoch - 1)
    set_balance(spec, state, 20, 64)
    assert spec.is_reserve_validator(state, 20, current_epoch)
    # Its seat is held by the validator that replaced it
    free_places(spec, state, [10])
    set_attester_record(spec, state, 1, current_epoch - 1)

    yield from run_process_seat_updates(spec, state)

    assert current_epoch < get_attester_activation_epoch(spec, state, 20) < spec.FAR_FUTURE_EPOCH
    assert get_attester_exit_epoch(spec, state, 20) == spec.FAR_FUTURE_EPOCH
    assert promoted(spec, state, [2, 3, 4]) == []


# Seat updates: the top seat candidates win the seats


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_larger_reserve_validator_replaces_smallest(spec, state):
    """
    With no freed seat, a registered validator of the reserve that holds more
    than the smallest active validator takes its seat, which it leaves when
    the new validator joins the active set.
    """
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    set_balance(spec, state, 2, 40)
    current_epoch = spec.get_current_epoch(state)

    yield from run_process_seat_updates(spec, state)

    assert promoted(spec, state, inactive) == [2]
    activation_epoch = get_attester_activation_epoch(spec, state, 2)
    assert current_epoch < activation_epoch < spec.FAR_FUTURE_EPOCH
    assert state.earliest_consolidation_epoch == activation_epoch
    # Every active validator holds 32 ETH: the highest index is replaced
    assert replaced(spec, state) == [63]
    assert get_attester_exit_epoch(spec, state, 63) == activation_epoch
    assert spec.is_attesting_validator(state, 63, activation_epoch - 1)
    assert not spec.is_attesting_validator(state, 63, activation_epoch)
    assert spec.is_reserve_validator(state, 63, activation_epoch)
    assert len(spec.get_active_validator_indices(state, activation_epoch)) == CAP


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_tied_holders_displaced_highest_index_first(spec, state):
    """
    Two validators of the reserve that hold more than the active validators
    replace two of them, in different epochs. The active validators all hold
    32 ETH, so 62 and 63 leave the top set, and of those that tie, the highest
    index is displaced first: 63 leaves when 1, which ranks first, joins, and
    62 when 2 joins.
    """
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    # More than one epoch of consolidation churn each
    set_balance(spec, state, 1, 96)
    set_balance(spec, state, 2, 96)

    yield from run_process_seat_updates(spec, state)

    assert promoted(spec, state, inactive) == [1, 2]
    assert replaced(spec, state) == [62, 63]
    first = get_attester_activation_epoch(spec, state, 1)
    second = get_attester_activation_epoch(spec, state, 2)
    assert first < second
    assert get_attester_exit_epoch(spec, state, 63) == first
    assert get_attester_exit_epoch(spec, state, 62) == second


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_seat_booked_for_balance_above_stored_effective_balance(spec, state):
    """
    A validator of the reserve whose balance is far above its stored effective
    balance, as after a consolidation into it, is booked on consolidation churn
    for the effective balance it has once it holds a seat, not the stored one.
    """
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    state.validators[1].effective_balance = 33 * increment
    state.balances[1] = 2048 * increment
    free_places(spec, state, [10])

    run_epoch_processing_to(spec, state, "process_seat_updates")
    assert state.validators[1].effective_balance == 33 * increment
    assert state.balances[1] >= 2048 * increment
    expected_epoch = spec.compute_consolidation_epoch_and_update_churn(
        state.copy(), 2048 * increment
    )
    assert expected_epoch > spec.compute_consolidation_epoch_and_update_churn(
        state.copy(), 33 * increment
    )
    yield "pre", state
    spec.process_seat_updates(state)
    yield "post", state

    assert promoted(spec, state, inactive) == [1]
    assert get_attester_activation_epoch(spec, state, 1) == expected_epoch


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_tie_keeps_holder(spec, state):
    """
    On a tie in effective balance, a validator that holds a seat ranks before
    one of the reserve, even one of lower index. 1 holds more than 5, the
    smallest active validator, and replaces it; 2, 3 and 4 hold as much as
    the other active validators, so they win no seat.
    """
    inactive = [1, 2, 3, 4]
    setup_full_active_set(spec, state, inactive)
    set_balance(spec, state, 5, 31)

    yield from run_process_seat_updates(spec, state)

    assert promoted(spec, state, inactive) == [1]
    assert replaced(spec, state) == [5]
    assert get_attester_exit_epoch(spec, state, 5) == get_attester_activation_epoch(spec, state, 1)


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_exiting_holder_keeps_seat(spec, state):
    """
    An exiting validator keeps its seat until its exit epoch, and the seat
    candidates compete for the other seats only. 10 is exiting, so the
    entrant and the other 59 active validators compete for 59 seats: the
    entrant wins one, and replaces the smallest active validator, 63. Were
    the exiting seat counted, both the entrant and 63 would win one of 60
    seats, none free, and the entrant would be exited.
    """
    setup_full_active_set(spec, state, [1, 2, 3, 4])
    entrant = add_entrant(spec, state, 64)
    finalize_entry(spec, state, entrant)
    current_epoch = spec.get_current_epoch(state)
    state.validators[10].exit_epoch = current_epoch + 4
    state.validators[10].withdrawable_epoch = current_epoch + 8
    assert len(spec.get_seat_holders(state)) == CAP

    yield from run_process_seat_updates(spec, state)

    activation_epoch = state.validators[entrant].activation_epoch
    assert current_epoch < activation_epoch < spec.FAR_FUTURE_EPOCH
    assert state.validators[entrant].exit_epoch == spec.FAR_FUTURE_EPOCH
    assert replaced(spec, state) == [63]
    assert get_attester_exit_epoch(spec, state, 63) == activation_epoch
    # The exiting validator keeps its seat until its exit epoch
    assert state.validators[10].exit_epoch == current_epoch + 4
    holders = spec.get_seat_holders(state)
    assert 10 in holders
    assert entrant in holders
    assert 63 not in holders
    assert len(holders) == CAP


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_entrant_replaces_smallest_active_validator(spec, state):
    """
    A validator that entered by deposit, once its entry is finalized, takes
    the seat of the smallest active validator, which leaves the active set
    when the entrant joins it.
    """
    setup_full_active_set(spec, state, [1, 2, 3, 4])
    index = add_entrant(spec, state, 64)
    finalize_entry(spec, state, index)
    set_balance(spec, state, 5, 31)
    current_epoch = spec.get_current_epoch(state)

    yield from run_process_seat_updates(spec, state)

    entrant = state.validators[index]
    activation_epoch = entrant.activation_epoch
    assert get_attester_activation_epoch(spec, state, index) == activation_epoch
    assert current_epoch < activation_epoch < spec.FAR_FUTURE_EPOCH
    # Booked on consolidation churn for its whole effective balance
    assert state.earliest_consolidation_epoch == activation_epoch
    assert entrant.exit_epoch == spec.FAR_FUTURE_EPOCH
    # The replaced validator leaves the attesting set when the entrant joins it
    assert replaced(spec, state) == [5]
    assert get_attester_exit_epoch(spec, state, 5) == activation_epoch
    for epoch in (current_epoch, activation_epoch - 1):
        assert spec.is_attesting_validator(state, 5, epoch)
        assert not spec.is_reserve_validator(state, 5, epoch)
        assert not spec.is_active_validator(entrant, epoch)
        assert not spec.is_reserve_validator(state, index, epoch)
    assert not spec.is_attesting_validator(state, 5, activation_epoch)
    assert spec.is_reserve_validator(state, 5, activation_epoch)
    assert spec.is_attesting_validator(state, index, activation_epoch)
    # The entrant holds the seat from now on, and the set stays at the cap
    assert spec.has_seat(state, index)
    assert not spec.has_seat(state, 5)
    assert len(spec.get_active_validator_indices(state, activation_epoch)) == CAP
    # The validators of the reserve hold as much as the active ones
    assert promoted(spec, state, [1, 2, 3, 4]) == []


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@with_presets([MINIMAL], reason="the cap leaves a reserve only in the minimal genesis")
def test_entrant_waits_for_finalized_entry(spec, state):
    """
    An entrant whose entry epoch is not finalized neither takes a seat nor is
    exited.
    """
    setup_full_active_set(spec, state, [1, 2, 3, 4])
    index = add_entrant(spec, state, 64)
    finalize_entry(spec, state, index)
    state.finalized_checkpoint.epoch = state.validators[index].activation_eligibility_epoch - 1
    pre_earliest = state.earliest_consolidation_epoch

    yield from run_process_seat_updates(spec, state)

    entrant = state.validators[index]
    assert entrant.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert entrant.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert state.earliest_consolidation_epoch == pre_earliest
    assert replaced(spec, state) == []
