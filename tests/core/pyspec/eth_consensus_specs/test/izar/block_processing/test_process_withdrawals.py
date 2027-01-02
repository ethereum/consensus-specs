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
def test_legacy_refunds_separate_from_builder_withdrawals(spec, state):
    """
    Legacy deposit refunds are queued separately from builder withdrawals, paid
    after builder withdrawals, and capped at
    ``MAX_LEGACY_DEPOSIT_REFUNDS_PER_WITHDRAWALS_SWEEP`` per payload.
    """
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

    builder_entry = state.builder_pending_withdrawals[0]
    pending_refunds = list(state.legacy_deposit_refunds)
    refund_limit = int(spec.MAX_LEGACY_DEPOSIT_REFUNDS_PER_WITHDRAWALS_SWEEP)
    refund_validator_index = spec.convert_builder_index_to_validator_index(
        spec.BUILDER_INDEX_DEPOSIT_REFUND
    )
    start_index = state.next_withdrawal_index
    expected_builder = spec.Withdrawal(
        index=start_index,
        validator_index=spec.convert_builder_index_to_validator_index(builder_entry.builder_index),
        address=builder_entry.fee_recipient,
        amount=builder_entry.amount,
    )
    expected_refunds = [
        spec.Withdrawal(
            index=start_index + 1 + i,
            validator_index=refund_validator_index,
            address=entry.execution_address,
            amount=entry.amount,
        )
        for i, entry in enumerate(pending_refunds)
    ]
    expected_builders = state.builders.copy()
    expected_builders[0].balance -= amount
    balances = state.balances.copy()

    yield "pre", state
    spec.process_withdrawals(state)
    yield "post", state

    assert list(state.payload_expected_withdrawals) == [
        expected_builder,
        *expected_refunds[:refund_limit],
    ]
    assert len(state.builder_pending_withdrawals) == 0
    assert list(state.legacy_deposit_refunds) == pending_refunds[refund_limit:]
    assert state.builders == expected_builders
    assert state.balances == balances

    # The next full payloads drain the remaining refunds without a second debit.
    remaining = state.copy()
    for start in range(refund_limit, len(expected_refunds), refund_limit):
        spec.process_withdrawals(remaining)
        assert (
            list(remaining.payload_expected_withdrawals)
            == (expected_refunds[start : start + refund_limit])
        )
    assert len(remaining.legacy_deposit_refunds) == 0
    assert remaining.builders == expected_builders
    assert remaining.balances == balances


@with_izar_and_later
@spec_state_test
def test_legacy_refunds_leave_room_for_partial_withdrawals(spec, state):
    """
    With more refunds waiting than a payload has withdrawals, a pending partial
    withdrawal is still paid out ahead of the refunds.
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

    limit = int(spec.MAX_LEGACY_DEPOSIT_REFUNDS_PER_WITHDRAWALS_SWEEP)
    assert len(state.legacy_deposit_refunds) == 2 * spec.MAX_WITHDRAWALS_PER_PAYLOAD - limit
    assert len(state.pending_partial_withdrawals) == 0
    assert state.balances[0] == pre_balance - amount
    assert state.payload_expected_withdrawals[0].validator_index == 0


@with_izar_and_later
@spec_state_test
def test_legacy_refunds_do_not_block_builder_exit(spec, state):
    """
    A backlog of legacy deposit refunds does not delay a builder's pending
    payment or prevent the builder from initiating an exit.
    """
    amount = spec.MIN_DEPOSIT_AMOUNT
    builder_index = 0
    prepare_process_withdrawals(
        spec,
        state,
        builder_indices=[builder_index],
        builder_withdrawal_amounts={builder_index: amount},
        builder_balances={builder_index: 2 * amount},
    )
    state.finalized_checkpoint.epoch = state.builders[builder_index].deposit_epoch + 1
    credentials = spec.Bytes32(spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + bytes(11) + b"\x42" * 20)
    for _ in range(2 * spec.MAX_WITHDRAWALS_PER_PAYLOAD):
        spec.queue_legacy_deposit_refund(state, credentials, amount)

    yield "pre", state
    spec.process_withdrawals(state)
    yield "post", state

    assert len(state.builder_pending_withdrawals) == 0
    assert spec.get_pending_balance_to_withdraw_for_builder(state, builder_index) == 0
    assert len(state.legacy_deposit_refunds) == (
        2 * spec.MAX_WITHDRAWALS_PER_PAYLOAD
        - int(spec.MAX_LEGACY_DEPOSIT_REFUNDS_PER_WITHDRAWALS_SWEEP)
    )

    builder = state.builders[builder_index]
    spec.process_builder_exit_request(
        state,
        spec.BuilderExitRequest(
            source_address=builder.execution_address,
            pubkey=spec.XMSS_DEPOSIT_PREFIX + builder.pubkey,
        ),
    )
    assert state.builders[builder_index].withdrawable_epoch != spec.FAR_FUTURE_EPOCH


@with_izar_and_later
@spec_state_test
def test_legacy_refunds_yield_when_prior_withdrawals_reach_limit(spec, state):
    """
    When builder withdrawals already fill ``MAX_WITHDRAWALS_PER_PAYLOAD - 1``
    slots, legacy deposit refunds wait for a later payload so a slot remains
    reserved for validator sweep withdrawals.
    """
    amount = spec.MIN_DEPOSIT_AMOUNT
    builder_index = 0
    builder_count = int(spec.MAX_WITHDRAWALS_PER_PAYLOAD) - 1
    prepare_process_withdrawals(
        spec,
        state,
        builder_indices=[builder_index],
        builder_withdrawal_amounts={builder_index: amount},
        builder_balances={builder_index: (builder_count + 1) * amount},
    )
    for i in range(1, builder_count):
        state.builder_pending_withdrawals.append(
            spec.BuilderPendingWithdrawal(
                fee_recipient=spec.ExecutionAddress(bytes([0x10 + i]) * 20),
                amount=amount,
                builder_index=spec.BuilderIndex(builder_index),
            )
        )
    credentials = spec.Bytes32(spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + bytes(11) + b"\x42" * 20)
    for _ in range(spec.MAX_WITHDRAWALS_PER_PAYLOAD):
        spec.queue_legacy_deposit_refund(state, credentials, amount)

    yield "pre", state
    spec.process_withdrawals(state)
    yield "post", state

    assert len(state.builder_pending_withdrawals) == 0
    assert len(state.legacy_deposit_refunds) == spec.MAX_WITHDRAWALS_PER_PAYLOAD
    assert len(state.payload_expected_withdrawals) == builder_count
