from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ


@with_phases([PQ])
@spec_state_test
def test_builder_withdrawable_with_queue_longer_than_a_payload_is_not_overpaid(spec, state):
    """
    A builder withdrawable at once, as the upgrade leaves an unregistered one,
    with more pending withdrawals than one payload carries: the sweep does not
    run while the queue fills the payload, so the builder is paid exactly its
    balance, never more.
    """
    builder_index = 0
    builder = state.builders[builder_index]
    balance = int(builder.balance)
    queued = int(spec.MAX_WITHDRAWALS_PER_PAYLOAD) + 2
    amount = balance // (2 * queued)
    assert amount > 0
    builder.withdrawable_epoch = spec.get_current_epoch(state)
    for _ in range(queued):
        state.builder_pending_withdrawals.append(
            spec.BuilderPendingWithdrawal(
                fee_recipient=spec.ExecutionAddress(b"\x42" * 20),
                amount=amount,
                builder_index=builder_index,
            )
        )
    validator_index = spec.convert_builder_index_to_validator_index(builder_index)

    paid = 0
    for _ in range(2 * queued):
        state.latest_block_hash = state.latest_execution_payload_bid.block_hash
        spec.process_withdrawals(state)
        paid += sum(
            int(withdrawal.amount)
            for withdrawal in state.payload_expected_withdrawals
            if withdrawal.validator_index == validator_index
        )
        if (
            len(state.builder_pending_withdrawals) == 0
            and state.builders[builder_index].balance == 0
        ):
            break

    assert len(state.builder_pending_withdrawals) == 0
    assert state.builders[builder_index].balance == 0
    assert paid == balance
    yield "post", None
