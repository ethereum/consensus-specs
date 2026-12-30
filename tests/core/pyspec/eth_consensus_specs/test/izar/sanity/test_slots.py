from eth_consensus_specs.test.context import (
    fork_epochs_at_genesis,
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.constants import IZAR
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    CHURN,
    fixed_churn,
    get_core,
    NO_CHURN,
    NO_ORBIT,
    outside_core,
    prepare_xmss_deposit,
)
from eth_consensus_specs.test.helpers.keys import pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.helpers.withdrawals import set_compounding_withdrawal_credential

ETH = 10**9
CAP = 48


@with_izar_and_later
@spec_configured_state_test(
    {
        **fork_epochs_at_genesis(IZAR),
        **NO_ORBIT,
        **CHURN,
        "CORE_SIZE": CAP,
    }
)
def test_top_up_at_epoch_end_ranks_candidate_into_core(spec, state):
    """
    The attesting set update ranks candidates by the effective balances the
    same epoch transition has just updated: a candidate below every validator
    of a full core, whose balance was topped up during the epoch, enters the
    core of the epoch after next.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    candidate = outside[0]
    set_compounding_withdrawal_credential(spec, state, candidate)
    # Below the core's 32 ETH until the effective balance update
    state.validators[candidate].effective_balance = 31 * ETH
    state.balances[candidate] = 40 * ETH
    epoch = spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1
    assert len(get_core(spec, state, epoch - 1)) == CAP
    assert all(state.validators[index].effective_balance == 32 * ETH for index in range(CAP))
    slots = spec.SLOTS_PER_EPOCH - state.slot % spec.SLOTS_PER_EPOCH

    yield "pre", state
    yield "slots", int(slots)
    spec.process_slots(state, state.slot + slots)
    yield "post", state

    assert state.validators[candidate].effective_balance > 32 * ETH
    assert candidate in get_core(spec, state, epoch)
    assert len(get_core(spec, state, epoch)) == CAP


@with_izar_and_later
@spec_configured_state_test(
    {
        **fork_epochs_at_genesis(IZAR),
        **NO_ORBIT,
        **fixed_churn(128),
        "CORE_SIZE": CAP,
    }
)
def test_consolidation_from_core_ranks_target_into_core(spec, state):
    """
    The source of a consolidation leaves the core at its exit epoch. Its
    balance moves at its withdrawable epoch and ranks the target, below every
    validator of a full core until then, into the core of the following epoch.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    source, target = 0, outside[0]
    set_compounding_withdrawal_credential(spec, state, target)
    state.validators[target].effective_balance = 31 * ETH
    state.balances[target] = 31 * ETH
    # The first epoch whose attesting set is not fixed yet
    exit_epoch = spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1
    withdrawable_epoch = exit_epoch + 1
    state.validators[source].exit_epoch = exit_epoch
    state.validators[source].withdrawable_epoch = withdrawable_epoch
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=source, target_index=target)
    )
    slots = spec.compute_start_slot_at_epoch(withdrawable_epoch) - state.slot

    yield "pre", state
    yield "slots", int(slots)
    cores = {}
    for _ in range(exit_epoch - spec.get_current_epoch(state) + 1):
        next_epoch(spec, state)
        for epoch in (spec.get_current_epoch(state), spec.get_current_epoch(state) + 1):
            cores[epoch] = get_core(spec, state, epoch)
    yield "post", state

    assert spec.get_current_epoch(state) == withdrawable_epoch
    assert len(state.pending_consolidations) == 0
    assert state.balances[source] == 0
    assert state.validators[target].effective_balance > 32 * ETH
    assert source in cores[exit_epoch - 1]
    assert source not in cores[exit_epoch]
    assert target not in cores[withdrawable_epoch]
    assert target in cores[withdrawable_epoch + 1]


@with_izar_and_later
@spec_configured_state_test(
    {
        **fork_epochs_at_genesis(IZAR),
        **NO_ORBIT,
        **NO_CHURN,
        "CORE_SIZE": CAP,
    }
)
def test_consolidation_into_core_validator_without_entry_budget(spec, state):
    """
    A consolidation from outside the core into a core validator raises the
    core's balance in the next epoch, without any entry budget.
    """
    next_epoch(spec, state)
    outside = list(range(CAP, len(state.validators)))
    outside_core(spec, state, outside)
    source, target = outside[0], 0
    set_compounding_withdrawal_credential(spec, state, target)
    epoch = spec.get_current_epoch(state)
    state.validators[source].exit_epoch = epoch
    state.validators[source].withdrawable_epoch = epoch + 1
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=source, target_index=target)
    )
    pre_core = get_core(spec, state, epoch + 1)
    pre_core_balance = spec.get_total_core_balance(state)
    slots = spec.SLOTS_PER_EPOCH - state.slot % spec.SLOTS_PER_EPOCH

    yield "pre", state
    yield "slots", int(slots)
    spec.process_slots(state, state.slot + slots)
    yield "post", state

    assert len(state.pending_consolidations) == 0
    assert state.balances[source] == 0
    assert state.validators[target].effective_balance > 32 * ETH
    assert get_core(spec, state, epoch + 1) == pre_core
    assert spec.get_total_core_balance(state) > pre_core_balance
    assert state.core_entry_balance == 0


@with_izar_and_later
@spec_state_test
def test_native_deposits_start_epoch_after_legacy_queue_drains(spec, state):
    index = len(state.validators)
    churn = spec.get_activation_churn_limit(state)
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    legacy = spec.PendingDeposit(
        pubkey=pubkeys[index],
        withdrawal_credentials=b"\x01" + bytes(11) + b"\x55" * 20,
        amount=unit,
    )
    # A top-up, as new validators consume no churn in this queue
    native = prepare_xmss_deposit(spec, 0, 1)
    native.amount = churn + unit
    state.pending_deposits.append(legacy)
    state.pending_validator_deposits.append(native)
    state.deposit_balance_to_consume = churn

    yield "pre", state
    yield "slots", 3 * int(spec.SLOTS_PER_EPOCH)
    next_epoch(spec, state)
    assert len(state.pending_deposits) == 0
    assert list(state.pending_validator_deposits) == [native]
    assert state.deposit_balance_to_consume == 0
    assert state.balances[index] == legacy.amount

    next_epoch(spec, state)
    assert list(state.pending_validator_deposits) == [native]
    assert state.deposit_balance_to_consume == churn
    pre_balance = state.balances[0]

    next_epoch(spec, state)
    assert len(state.pending_validator_deposits) == 0
    assert state.deposit_balance_to_consume == 0
    assert len(state.validators) == index + 1
    assert state.balances[0] > pre_balance
    yield "post", state


@with_izar_and_later
@spec_state_test
def test_postponed_legacy_top_up_does_not_block_native_queue(spec, state):
    """
    A legacy top-up for an exited validator moves to the native queue. Native
    deposits are processed while it waits, and it is applied once the validator
    is withdrawable.
    """
    index = len(state.validators)
    validator = state.validators[0]
    validator.exit_epoch = spec.get_current_epoch(state)
    validator.withdrawable_epoch = validator.exit_epoch + 2
    legacy = spec.PendingDeposit(
        pubkey=spec.XMSS_DEPOSIT_PREFIX + validator.pubkey,
        amount=spec.EFFECTIVE_BALANCE_INCREMENT,
    )
    native = prepare_xmss_deposit(spec, index, 1)
    state.pending_deposits.append(legacy)
    state.pending_validator_deposits.append(native)
    postponed = spec.PendingValidatorDeposit(pubkey=validator.pubkey, amount=legacy.amount)

    yield "pre", state
    yield "slots", 3 * int(spec.SLOTS_PER_EPOCH)
    next_epoch(spec, state)
    assert len(state.pending_deposits) == 0
    assert list(state.pending_validator_deposits) == [native, postponed]

    next_epoch(spec, state)
    assert list(state.pending_validator_deposits) == [postponed]
    assert state.balances[index] == native.amount
    pre_balance = state.balances[0]

    next_epoch(spec, state)
    assert len(state.pending_validator_deposits) == 0
    assert state.balances[0] > pre_balance
    yield "post", state
