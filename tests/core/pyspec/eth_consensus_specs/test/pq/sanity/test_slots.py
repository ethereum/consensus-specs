from eth_consensus_specs.test.context import spec_configured_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    get_core,
    NO_ORBIT,
    remove_from_attesting_sets,
)
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.helpers.withdrawals import set_compounding_withdrawal_credential

ETH = 10**9
CAP = 48


@with_phases([PQ])
@spec_configured_state_test(
    {**NO_ORBIT, "CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 16, "CORE_SIZE": CAP},
    activate_at_genesis=True,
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
    core = [index for index in range(len(state.validators)) if index not in outside]
    for attesting_set in state.attesting_sets:
        attesting_set.core = core
    for index in outside:
        remove_from_attesting_sets(spec, state, index)
    candidate = outside[0]
    set_compounding_withdrawal_credential(spec, state, candidate)
    # Below the core's 32 ETH until the effective balance update
    state.validators[candidate].effective_balance = 31 * ETH
    state.balances[candidate] = 40 * ETH
    epoch = spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1
    assert len(get_core(spec, state, epoch - 1)) == CAP
    assert all(state.validators[index].effective_balance == 32 * ETH for index in core)
    slots = spec.SLOTS_PER_EPOCH - state.slot % spec.SLOTS_PER_EPOCH

    yield "pre", state
    yield "slots", int(slots)
    spec.process_slots(state, state.slot + slots)
    yield "post", state

    assert state.validators[candidate].effective_balance > 32 * ETH
    assert candidate in get_core(spec, state, epoch)
    assert len(get_core(spec, state, epoch)) == CAP
