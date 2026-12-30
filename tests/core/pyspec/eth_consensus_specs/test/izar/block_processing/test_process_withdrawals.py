from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.withdrawals import prepare_process_withdrawals


@with_izar_and_later
@spec_state_test
def test_builder_sweep_leaves_pending_payments(spec, state):
    """
    The sweep pays an exited builder only the balance that neither its queued
    withdrawal nor a payment that is not queued yet needs.
    """
    builder_index = 0
    unit = spec.MIN_DEPOSIT_AMOUNT
    balance, queued, payment = 1000 * unit, 1 * unit, 900 * unit
    prepare_process_withdrawals(
        spec,
        state,
        builder_indices=[builder_index],
        builder_sweep_indices=[builder_index],
        builder_withdrawal_amounts={builder_index: queued},
        builder_balances={builder_index: balance},
        next_withdrawal_builder_index=builder_index,
    )
    state.builder_pending_payments[spec.SLOTS_PER_EPOCH] = spec.BuilderPendingPayment(
        weight=0,
        withdrawal=spec.BuilderPendingWithdrawal(
            fee_recipient=b"\x42" * 20, amount=payment, builder_index=builder_index
        ),
        proposer_index=0,
    )

    yield "pre", state
    spec.process_withdrawals(state)
    yield "post", state

    validator_index = spec.convert_builder_index_to_validator_index(builder_index)
    assert [
        withdrawal.amount
        for withdrawal in state.payload_expected_withdrawals
        if withdrawal.validator_index == validator_index
    ] == [queued, balance - queued - payment]
    assert state.builders[builder_index].balance == payment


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
    first_batch = spec.MAX_WITHDRAWALS_PER_PAYLOAD // 2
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

    # The next full payloads drain the remaining refunds without a second debit.
    remaining = state.copy()
    for start in range(first_batch, len(expected), first_batch):
        spec.process_withdrawals(remaining)
        assert (
            list(remaining.payload_expected_withdrawals) == (expected[start : start + first_batch])
        )
    assert len(remaining.builder_pending_withdrawals) == 0
    assert remaining.builders == expected_builders
    assert remaining.balances == balances


@with_izar_and_later
@spec_state_test
def test_legacy_refunds_leave_room_for_partial_withdrawals(spec, state):
    """
    With more refunds waiting than a payload has withdrawals, a pending partial
    withdrawal is still paid out.
    """
    prepare_process_withdrawals(spec, state, pending_partial_indices=[0])
    credentials = spec.Bytes32(spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + bytes(11) + b"\x42" * 20)
    for _ in range(2 * spec.MAX_WITHDRAWALS_PER_PAYLOAD):
        spec.queue_legacy_deposit_refund(state, credentials, spec.MIN_DEPOSIT_AMOUNT)
    pre_balance = state.balances[0]
    amount = state.pending_partial_withdrawals[0].amount

    yield "pre", state
    spec.process_withdrawals(state)
    yield "post", state

    limit = spec.MAX_WITHDRAWALS_PER_PAYLOAD // 2
    assert len(state.builder_pending_withdrawals) == 2 * spec.MAX_WITHDRAWALS_PER_PAYLOAD - limit
    assert len(state.pending_partial_withdrawals) == 0
    assert state.balances[0] == pre_balance - amount
