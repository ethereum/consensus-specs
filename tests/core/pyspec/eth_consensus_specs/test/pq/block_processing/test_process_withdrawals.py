from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.withdrawals import set_parent_block_full

ADDRESS = b"\x22" * 20


@with_phases([PQ])
@spec_state_test
def test_merged_target_swept_to_stored_cap(spec, state):
    """
    A target that the upgrade merged above ``MAX_EFFECTIVE_BALANCE_ELECTRA``
    stores ``MAX_EFFECTIVE_BALANCE_PQ`` in its credentials, so the sweep
    withdraws only its balance above that, while a compounding validator with
    the default cap is swept down to ``MAX_EFFECTIVE_BALANCE_ELECTRA``.
    """
    eth = spec.EFFECTIVE_BALANCE_INCREMENT
    merged, default = 0, 1
    for index in (merged, default):
        state.validators[index].withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    # As the merge leaves a target above the default cap
    spec.set_max_effective_balance(state.validators[merged], spec.MAX_EFFECTIVE_BALANCE_PQ)
    state.validators[merged].effective_balance = spec.MAX_EFFECTIVE_BALANCE_PQ
    state.balances[merged] = 12000 * eth
    state.validators[default].effective_balance = spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    state.balances[default] = 2100 * eth
    epoch = spec.get_current_epoch(state)
    for index in (merged, default):
        assert spec.has_seat(state, index)
        assert spec.is_attesting_validator(state, index, epoch)
    state.next_withdrawal_validator_index = merged
    set_parent_block_full(spec, state)

    yield "pre", state
    spec.process_withdrawals(state)
    yield "post", state

    assert state.balances[merged] == spec.MAX_EFFECTIVE_BALANCE_PQ
    assert state.balances[default] == spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    amounts = {
        int(withdrawal.validator_index): int(withdrawal.amount)
        for withdrawal in state.payload_expected_withdrawals
    }
    assert amounts[merged] == (12000 - 8192) * eth
    assert amounts[default] == (2100 - 2048) * eth
