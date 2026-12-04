from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.state import transition_to


@with_phases([PQ])
@spec_state_test
def test_committee_count_without_rotation_is_static(spec, state):
    assert spec.config.X_COMMITTEE_COUNTS == ()
    counts = {spec.get_committee_count_per_slot(state, spec.Epoch(epoch)) for epoch in range(48)}
    assert len(counts) == 1


@with_phases([PQ])
@with_presets([MINIMAL], reason="committee counts fit the minimal validator set")
@spec_configured_state_test({"X_COMMITTEE_COUNTS": (2, 1)}, activate_at_genesis=True)
def test_committee_count_holds_each_stage_for_eight_epochs_then_wraps(spec, state):
    epochs = [0, 7, 8, 15, 16, 23, 24, 40]
    counts = [spec.get_committee_count_per_slot(state, spec.Epoch(epoch)) for epoch in epochs]
    assert counts == [2, 2, 1, 1, 2, 2, 1, 1]


@with_phases([PQ])
@with_presets([MINIMAL], reason="committee counts fit the minimal validator set")
@spec_configured_state_test({"X_COMMITTEE_COUNTS": (2, 1)}, activate_at_genesis=True)
def test_committee_count_uses_queried_epoch_not_current_epoch(spec, state):
    transition_to(spec, state, spec.compute_start_slot_at_epoch(8))
    assert spec.get_committee_count_per_slot(state, spec.Epoch(7)) == 2
    assert spec.get_committee_count_per_slot(state, spec.Epoch(8)) == 1


@with_phases([PQ])
@with_presets([MINIMAL], reason="committee counts fit the minimal validator set")
@spec_configured_state_test({"X_COMMITTEE_COUNTS": (2, 1)}, activate_at_genesis=True)
def test_committee_assignment_across_stage_boundary(spec, state):
    transition_to(spec, state, spec.compute_start_slot_at_epoch(7))
    active_indices = spec.get_active_validator_indices(state, spec.get_current_epoch(state))
    for epoch, count in ((spec.Epoch(7), 2), (spec.Epoch(8), 1)):
        # Each active validator has exactly one duty per epoch, in a committee
        # of the epoch's count
        duties = [
            validator_index
            for slot in range(
                spec.compute_start_slot_at_epoch(epoch),
                spec.compute_start_slot_at_epoch(epoch + 1),
            )
            for index in range(spec.get_committee_count_per_slot(state, epoch))
            for validator_index in spec.get_beacon_committee(
                state, spec.Slot(slot), spec.CommitteeIndex(index)
            )
        ]
        assert sorted(duties) == sorted(active_indices)
        for validator_index in active_indices:
            committee, index, slot = spec.get_committee_assignment(state, epoch, validator_index)
            assert index < count
            assert len(committee) == len(active_indices) // (spec.SLOTS_PER_EPOCH * count)
            assert spec.compute_epoch_at_slot(slot) == epoch
