from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.state import transition_to


@with_phases([PQ])
@spec_state_test
def test_process_aggregation_committee_window__shifts_all_epochs(spec, state):
    spec.process_slots(state, state.slot + 2 * spec.SLOTS_PER_EPOCH - 1)

    slots_per_epoch = spec.SLOTS_PER_EPOCH
    current_epoch_committees = list(
        state.aggregation_committee_window[slots_per_epoch : 2 * slots_per_epoch]
    )
    next_epoch_committees = list(state.aggregation_committee_window[2 * slots_per_epoch :])

    yield from run_epoch_processing_with(spec, state, "process_aggregation_committee_window")

    assert list(state.aggregation_committee_window[:slots_per_epoch]) == current_epoch_committees
    assert (
        list(state.aggregation_committee_window[slots_per_epoch : 2 * slots_per_epoch])
        == next_epoch_committees
    )
    lookahead_start_slot = spec.compute_start_slot_at_epoch(
        spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1
    )
    for offset in range(slots_per_epoch):
        slot = spec.Slot(lookahead_start_slot + offset)
        assert state.aggregation_committee_window[2 * slots_per_epoch + offset] == (
            spec.compute_aggregation_committees(state, slot)
        )


@with_phases([PQ])
@spec_state_test
def test_process_aggregation_committee_window__keeps_aggregators_after_balance_change(spec, state):
    spec.process_slots(state, state.slot + spec.SLOTS_PER_EPOCH - 1)

    lookahead_epoch = spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD
    slot = spec.compute_start_slot_at_epoch(lookahead_epoch)
    aggregators = spec.get_aggregation_committee(state, slot, spec.CommitteeIndex(0))

    # A change in effective balance does not change aggregators already in the window
    for validator in state.validators:
        validator.effective_balance = spec.MAX_EFFECTIVE_BALANCE_ELECTRA

    yield from run_epoch_processing_with(spec, state, "process_aggregation_committee_window")

    state.slot += 1
    assert spec.get_aggregation_committee(state, slot, spec.CommitteeIndex(0)) == aggregators


def run_window_across_stage_boundary(spec, state, boundary_epoch):
    """
    Run the window update at the end of the epoch two before
    ``boundary_epoch``, where ``X_COMMITTEE_COUNTS`` moves to its next stage,
    and check that the lookahead epoch is filled with the new count while the
    current epoch keeps the old one.
    """
    transition_to(spec, state, spec.compute_start_slot_at_epoch(boundary_epoch - 1) - 1)
    old_count = spec.get_committee_count_per_slot(state, spec.Epoch(boundary_epoch - 1))
    new_count = spec.get_committee_count_per_slot(state, spec.Epoch(boundary_epoch))
    assert old_count != new_count

    yield from run_epoch_processing_with(spec, state, "process_aggregation_committee_window")

    slots_per_epoch = spec.SLOTS_PER_EPOCH
    window = state.aggregation_committee_window
    assert all(len(window[i]) == old_count for i in range(2 * slots_per_epoch))
    lookahead_start_slot = spec.compute_start_slot_at_epoch(boundary_epoch)
    for offset in range(slots_per_epoch):
        slot = spec.Slot(lookahead_start_slot + offset)
        assert len(window[2 * slots_per_epoch + offset]) == new_count
        assert window[2 * slots_per_epoch + offset] == spec.compute_aggregation_committees(
            state, slot
        )


@with_phases([PQ])
@with_presets([MINIMAL], reason="committee counts fit the minimal validator set")
@spec_configured_state_test({"X_COMMITTEE_COUNTS": (2, 1)}, activate_at_genesis=True)
def test_process_aggregation_committee_window__fills_next_stage(spec, state):
    """
    Test that the window update at the end of epoch 6 fills epoch 8 with the
    committee count of the second stage.
    """
    yield from run_window_across_stage_boundary(spec, state, 8)


@with_phases([PQ])
@with_presets([MINIMAL], reason="committee counts fit the minimal validator set")
@spec_configured_state_test({"X_COMMITTEE_COUNTS": (2, 1)}, activate_at_genesis=True)
def test_process_aggregation_committee_window__fills_wrapped_stage(spec, state):
    """
    Test that the window update at the end of epoch 14 fills epoch 16 with the
    committee count of the first stage, after the last stage wraps.
    """
    yield from run_window_across_stage_boundary(spec, state, 16)
