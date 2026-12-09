from eth_consensus_specs.test.context import always_bls, spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.reserve import move_to_reserve
from eth_consensus_specs.test.helpers.proposer_slashings import (
    get_valid_proposer_slashing,
    run_proposer_slashing_processing,
)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_slash_registered_reserve_proposer(spec, state):
    """
    A registered validator of the reserve proposes, so it can be slashed for
    two headers it signed. It stays in the reserve until its exit epoch, so
    the stake of the reserve does not change within the epoch, and it is no
    longer drawn as a proposer.
    """
    index = 1
    move_to_reserve(spec, state, index)
    epoch = spec.get_current_epoch(state)
    assert not spec.is_attesting_validator(state, index, epoch)
    pre_reserve_balance = spec.get_total_reserve_balance(state)
    slashing = get_valid_proposer_slashing(
        spec, state, slashed_index=index, signed_1=True, signed_2=True
    )

    yield from run_proposer_slashing_processing(spec, state, slashing)

    validator = state.validators[index]
    assert validator.slashed
    assert epoch < validator.exit_epoch < spec.FAR_FUTURE_EPOCH
    assert spec.is_reserve_validator(state, index, epoch)
    assert spec.get_total_reserve_balance(state) == pre_reserve_balance
    assert state.slashings[epoch % spec.EPOCHS_PER_SLASHINGS_VECTOR] >= validator.effective_balance
    assert index not in spec.get_beacon_proposer_indices(state, epoch + 1)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_invalid_reserve_proposer_unsigned_header(spec, state):
    """
    Slashing evidence against a validator of the reserve needs both headers
    signed with its XMSS key.
    """
    index = 1
    move_to_reserve(spec, state, index)
    slashing = get_valid_proposer_slashing(
        spec, state, slashed_index=index, signed_1=True, signed_2=False
    )

    yield from run_proposer_slashing_processing(spec, state, slashing, valid=False)
