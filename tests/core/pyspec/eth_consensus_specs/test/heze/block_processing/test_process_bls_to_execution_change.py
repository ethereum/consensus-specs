from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.bls_to_execution_changes import get_signed_address_change
from eth_consensus_specs.test.helpers.deposits import mock_never_activated_validator


def run_bls_to_execution_change_processing(spec, state, signed_address_change):
    yield "pre", state
    yield "address_change", signed_address_change
    spec.process_bls_to_execution_change(state, signed_address_change)
    yield "post", state


@with_heze_and_later
@spec_state_test
def test_never_activated_validator_not_activated(spec, state):
    index = 0
    mock_never_activated_validator(spec, state, index)
    balance = state.balances[index]
    effective_balance = state.validators[index].effective_balance
    pre_pending_deposits = len(state.pending_deposits)
    signed_address_change = get_signed_address_change(spec, state, validator_index=index)

    yield from run_bls_to_execution_change_processing(spec, state, signed_address_change)

    validator = state.validators[index]
    assert validator.withdrawal_credentials[:1] == spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX
    assert state.balances[index] == balance
    assert validator.effective_balance == effective_balance
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert not spec.is_eligible_for_activation(state, validator)
    assert len(state.pending_deposits) == pre_pending_deposits
