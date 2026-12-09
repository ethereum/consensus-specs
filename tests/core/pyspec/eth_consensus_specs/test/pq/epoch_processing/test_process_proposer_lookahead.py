from eth_consensus_specs.test.context import spec_configured_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.reserve import move_to_reserve, set_fork_in_past

# Minimal genesis has 64 validators; the cap leaves room for the reserve
CAP = 60


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
def test_proposers_exclude_slashed_unregistered_and_unfinalized(spec, state):
    """
    The proposers of the epoch the lookahead adds are drawn from the active
    validators that registered, are not slashed and whose eligibility epoch is
    finalized. Every attesting validator is slashed, so of the reserve only 1
    qualifies: 2 did not register, 3 registered after its eligibility epoch was
    finalized, as a late registration does, and 4 is slashed.
    """
    set_fork_in_past(spec, state)
    for index in (1, 2, 3, 4):
        move_to_reserve(spec, state, index, registered=index != 2)
    state.validators[3].activation_eligibility_epoch = state.finalized_checkpoint.epoch + 1
    state.validators[4].slashed = True
    reserve = (1, 2, 3, 4)
    for index in range(len(state.validators)):
        if index not in reserve:
            state.validators[index].slashed = True

    yield from run_epoch_processing_with(spec, state, "process_proposer_lookahead")

    added = state.proposer_lookahead[-spec.SLOTS_PER_EPOCH :]
    assert set(added) == {1}
