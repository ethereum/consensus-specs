from eth_consensus_specs.test.context import (
    fork_epochs_at_genesis,
    spec_configured_state_test,
    with_izar_and_later,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import IZAR, MINIMAL
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    CHURN,
    fixed_churn,
    get_core,
    NO_CHURN,
    NO_ORBIT,
    outside_core,
)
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
@with_presets([MINIMAL])
@spec_configured_state_test(
    {
        **fork_epochs_at_genesis(IZAR),
        "CORE_SIZE": 8,
        "CORE_SIZE_MAX": 40,
        "CORE_SIZE_CYCLE_EPOCHS": 4,
        "CORE_SIZE_HOLD_EPOCHS": 2,
        "ORBIT_SIZE": 8,
    }
)
def test_core_size_cycle(spec, state):
    """
    Grow and wrap the core with a fixed orbit. Only even-indexed validators
    vote, and only those in the selected core contribute to the score.
    """
    targets = [8, 8, 16, 16, 24, 24, 40, 40, 8, 8]
    store, block = get_genesis_forkchoice_store_and_block(spec, state)
    root = block.hash_tree_root()
    node = spec.ForkChoiceNode(root, spec.PAYLOAD_STATUS_PENDING)
    for index in range(0, len(state.validators), 2):
        store.latest_messages[index] = spec.LatestMessage(
            slot=state.slot, root=root, payload_present=False
        )

    yield "pre", state
    yield "slots", (len(targets) - 1) * int(spec.SLOTS_PER_EPOCH)
    for epoch, target in enumerate(targets):
        if epoch > 0:
            next_epoch(spec, state)
        attesting_set = spec.get_attesting_set(state, spec.Epoch(epoch))
        assert len(attesting_set.core) == target
        assert list(attesting_set.core) == sorted(set(attesting_set.core))
        if epoch % 2 == 1:
            previous = spec.get_attesting_set(state, spec.Epoch(epoch - 1))
            assert list(attesting_set.core) == list(previous.core)
        candidates = [
            i
            for i in spec.get_attesting_candidates(state, spec.Epoch(epoch))
            if i not in attesting_set.core
        ]
        assert list(attesting_set.orbit) == spec.compute_orbit_indices(
            state, spec.Epoch(epoch), candidates
        )
        assert len(attesting_set.orbit) == 8
        assert set(attesting_set.core).isdisjoint(attesting_set.orbit)
        balance = sum(state.validators[i].effective_balance for i in attesting_set.core)
        voting_balance = sum(
            state.validators[i].effective_balance for i in attesting_set.core if i % 2 == 0
        )
        assert spec.get_attestation_score(store, node, state) == voting_balance
        assert spec.calculate_committee_fraction(state, 100) == int(balance) // int(
            spec.SLOTS_PER_EPOCH
        )
    yield "post", state
