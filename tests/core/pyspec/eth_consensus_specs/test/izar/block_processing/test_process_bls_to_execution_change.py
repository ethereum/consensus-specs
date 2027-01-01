from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.bls_to_execution_changes import (
    get_signed_address_change,
    prepare_legacy_withdrawal_change,
)
from eth_consensus_specs.test.helpers.keys import pubkeys


def run_invalid(spec, state, signed):
    yield "pre", state
    yield "address_change", signed
    expect_assertion_error(lambda: spec.process_bls_to_execution_change(state, signed))
    yield "post", None


@with_izar_and_later
@spec_state_test
@always_bls
def test_sweep_recovered_balance(spec, state):
    signed = prepare_legacy_withdrawal_change(spec, state)
    yield "pre", state
    yield "address_change", signed
    spec.process_bls_to_execution_change(state, signed)
    yield "post", state
    withdrawals, _, _ = spec.get_validators_sweep_withdrawals(
        state, state.next_withdrawal_index, []
    )
    assert withdrawals[0].validator_index == 0
    assert withdrawals[0].address == signed.message.to_execution_address
    assert withdrawals[0].amount == state.balances[0]


@with_izar_and_later
@spec_state_test
@always_bls
def test_invalid_second_destination(spec, state):
    spec.process_bls_to_execution_change(state, prepare_legacy_withdrawal_change(spec, state))
    second = get_signed_address_change(spec, state, to_execution_address=b"\x34" * 20)
    yield from run_invalid(spec, state, second)


@with_izar_and_later
@spec_state_test
@always_bls
def test_invalid_wrong_withdrawal_key(spec, state):
    prepare_legacy_withdrawal_change(spec, state)
    yield from run_invalid(
        spec, state, get_signed_address_change(spec, state, withdrawal_pubkey=pubkeys[1])
    )


@with_izar_and_later
@spec_state_test
@always_bls
def test_invalid_wrong_genesis_root(spec, state):
    prepare_legacy_withdrawal_change(spec, state)
    signed = get_signed_address_change(spec, state, genesis_validators_root=b"\x73" * 32)
    yield from run_invalid(spec, state, signed)


@with_izar_and_later
@spec_state_test
@always_bls
def test_invalid_zero_address(spec, state):
    prepare_legacy_withdrawal_change(spec, state)
    signed = get_signed_address_change(spec, state, to_execution_address=spec.ExecutionAddress())
    yield from run_invalid(spec, state, signed)


@with_izar_and_later
@spec_state_test
@always_bls
def test_invalid_missing_credential(spec, state):
    signed = prepare_legacy_withdrawal_change(spec, state)
    state.legacy_withdrawal_credentials[0].validator_index = 1
    yield from run_invalid(spec, state, signed)
