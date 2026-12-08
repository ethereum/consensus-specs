from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.reserve import move_to_reserve
from eth_consensus_specs.test.helpers.state import transition_to


@with_phases([PQ])
@spec_state_test
def test_consolidation_into_reserve_target_below_effective_balance(spec, state):
    """
    A target in the reserve whose balance is below its effective balance, within
    the hysteresis band, receives a consolidation. Its effective balance is
    raised by the stake it receives before the effective balance updates, which
    then compare the balance with the raised effective balance, not with the one
    the epoch started with, and keep it. The validators did not register, so
    neither takes a seat in the epoch's seat update.
    """
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    source, target = 1, 2
    for index in (source, target):
        move_to_reserve(spec, state, index, registered=False)
    # Transition to the last slot of the epoch
    slot = state.slot + spec.SLOTS_PER_EPOCH - (state.slot % spec.SLOTS_PER_EPOCH) - 1
    transition_to(spec, state, slot)
    current_epoch = spec.get_current_epoch(state)
    state.validators[source].exit_epoch = current_epoch
    state.validators[source].withdrawable_epoch = current_epoch
    state.balances[target] = 32 * increment - increment // 5
    state.pending_consolidations = spec.PendingConsolidations(
        data=[spec.PendingConsolidation(source_index=source, target_index=target)]
    )

    yield "pre", state
    yield "slots", 1
    spec.process_slots(state, state.slot + 1)
    yield "post", state

    assert len(state.pending_consolidations) == 0
    # The balance stays below 64 ETH, within the hysteresis band of 64 ETH
    assert 63 * increment < state.balances[target] < 64 * increment
    assert state.validators[target].effective_balance == 64 * increment
