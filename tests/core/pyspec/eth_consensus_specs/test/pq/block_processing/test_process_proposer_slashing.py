from eth_consensus_specs.test.context import always_bls, spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.attesting_set import move_outside_attesting_set
from eth_consensus_specs.test.helpers.proposer_slashings import (
    get_valid_proposer_slashing,
    run_proposer_slashing_processing,
)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_slash_proposer_outside_attesting_set(spec, state):
    """
    A validator outside the attesting set proposes, so it can be slashed for
    two headers it signed. It exits, and it is no longer drawn as a proposer.
    """
    index = 1
    move_outside_attesting_set(spec, state, index)
    epoch = spec.get_current_epoch(state)
    assert index not in spec.get_active_validator_indices(state, epoch)
    slashing = get_valid_proposer_slashing(
        spec, state, slashed_index=index, signed_1=True, signed_2=True
    )

    yield from run_proposer_slashing_processing(spec, state, slashing)

    validator = state.validators[index]
    assert validator.slashed
    assert epoch < validator.exit_epoch < spec.FAR_FUTURE_EPOCH
    assert state.slashings[epoch % spec.EPOCHS_PER_SLASHINGS_VECTOR] >= validator.effective_balance
    assert index not in spec.get_beacon_proposer_indices(state, epoch + 1)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_invalid_proposer_outside_attesting_set_unsigned_header(spec, state):
    """
    Slashing evidence against a validator outside the attesting set needs both
    headers signed with its XMSS key.
    """
    index = 1
    move_outside_attesting_set(spec, state, index)
    slashing = get_valid_proposer_slashing(
        spec, state, slashed_index=index, signed_1=True, signed_2=False
    )

    yield from run_proposer_slashing_processing(spec, state, slashing, valid=False)
