from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.withdrawals import prepare_process_withdrawals


@with_izar_and_later
@spec_state_test
def test_legacy_refunds_share_builder_withdrawal_limit(spec, state):
    amount = spec.MIN_DEPOSIT_AMOUNT
    prepare_process_withdrawals(
        spec,
        state,
        builder_indices=[0],
        builder_withdrawal_amounts={0: amount},
        builder_balances={0: 2 * amount},
    )
    for i in range(spec.MAX_WITHDRAWALS_PER_PAYLOAD):
        address = i.to_bytes(20, "big")
        credentials = spec.Bytes32(spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + bytes(11) + address)
        spec.queue_legacy_deposit_refund(state, credentials, amount + i)

    pending = list(state.builder_pending_withdrawals)
    first_batch = spec.MAX_WITHDRAWALS_PER_PAYLOAD - 1
    start_index = state.next_withdrawal_index
    expected = [
        spec.Withdrawal(
            index=start_index + i,
            validator_index=spec.convert_builder_index_to_validator_index(entry.builder_index),
            address=entry.fee_recipient,
            amount=entry.amount,
        )
        for i, entry in enumerate(pending)
    ]
    expected_builders = state.builders.copy()
    expected_builders[0].balance -= amount
    balances = state.balances.copy()

    yield "pre", state
    spec.process_withdrawals(state)
    yield "post", state

    assert list(state.payload_expected_withdrawals) == expected[:first_batch]
    assert list(state.builder_pending_withdrawals) == pending[first_batch:]
    assert state.builders == expected_builders
    assert state.balances == balances

    # The next full payload drains the remaining refunds without a second debit.
    remaining = state.copy()
    spec.process_withdrawals(remaining)
    assert list(remaining.payload_expected_withdrawals) == expected[first_batch:]
    assert len(remaining.builder_pending_withdrawals) == 0
    assert remaining.builders == expected_builders
    assert remaining.balances == balances
