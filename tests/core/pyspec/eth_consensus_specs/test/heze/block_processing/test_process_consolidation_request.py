from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.deposits import (
    make_withdrawal_credentials,
    mock_never_activated_validator,
)


def run_consolidation_request_processing(spec, state, consolidation_request):
    yield "pre", state
    yield "consolidation_request", consolidation_request
    spec.process_consolidation_request(state, consolidation_request)
    yield "post", state


def prepare_switch_to_compounding_request(spec, state, index, source_address=b"\x22" * 20):
    mock_never_activated_validator(
        spec,
        state,
        index,
        make_withdrawal_credentials(spec, spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX, b"\x22"),
    )
    return spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=state.validators[index].pubkey,
        target_pubkey=state.validators[index].pubkey,
    )


@with_heze_and_later
@spec_state_test
def test_switch_to_compounding_never_activated_source(spec, state):
    index = 0
    consolidation_request = prepare_switch_to_compounding_request(spec, state, index)
    state.balances[index] = spec.MIN_ACTIVATION_BALANCE + spec.EFFECTIVE_BALANCE_INCREMENT
    balance = state.balances[index]
    pre_pending_deposits = len(state.pending_deposits)

    yield from run_consolidation_request_processing(spec, state, consolidation_request)

    validator = state.validators[index]
    assert validator.withdrawal_credentials[:1] == spec.COMPOUNDING_WITHDRAWAL_PREFIX
    assert validator.withdrawal_credentials[12:] == consolidation_request.source_address
    assert state.balances[index] == 0
    assert validator.effective_balance == 0
    assert validator.activation_eligibility_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert len(state.pending_deposits) == pre_pending_deposits + 1
    assert state.pending_deposits[-1] == spec.PendingDeposit(
        pubkey=validator.pubkey,
        withdrawal_credentials=validator.withdrawal_credentials,
        amount=balance,
        signature=spec.bls.G2_POINT_AT_INFINITY,
        slot=spec.GENESIS_SLOT,
    )


@with_heze_and_later
@spec_state_test
def test_switch_to_compounding_never_activated_source_not_authorized(spec, state):
    index = 0
    consolidation_request = prepare_switch_to_compounding_request(
        spec, state, index, source_address=b"\x33" * 20
    )
    pre_state = state.copy()

    yield from run_consolidation_request_processing(spec, state, consolidation_request)

    assert state == pre_state


@with_heze_and_later
@spec_state_test
def test_switch_to_compounding_exited_never_activated_source(spec, state):
    index = 0
    consolidation_request = prepare_switch_to_compounding_request(spec, state, index)
    spec.exit_gated_validator(state, index)
    pre_state = state.copy()

    yield from run_consolidation_request_processing(spec, state, consolidation_request)

    assert state == pre_state
    assert not spec.is_eligible_for_activation(state, state.validators[index])
