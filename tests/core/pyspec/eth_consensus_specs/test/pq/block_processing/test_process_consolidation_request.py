from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ

ADDRESS = b"\x22" * 20


@with_phases([PQ])
@spec_state_test
def test_self_consolidation_is_ignored(spec, state):
    """
    A consolidation request whose source is its target is ignored: it neither
    changes the validator's sweep threshold nor exits it.
    """
    index = 0
    state.validators[index].execution_address = ADDRESS
    state.balances[index] = 3000 * spec.EFFECTIVE_BALANCE_INCREMENT
    pubkey = spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey
    request = spec.ConsolidationRequest(
        source_address=ADDRESS, source_pubkey=pubkey, target_pubkey=pubkey
    )
    pre_state = state.copy()

    yield "pre", state
    yield "consolidation_request", request
    spec.process_consolidation_request(state, request)
    yield "post", state

    assert state == pre_state
