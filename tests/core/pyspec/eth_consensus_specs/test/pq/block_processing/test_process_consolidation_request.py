from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ

ADDRESS = b"\x22" * 20


@with_phases([PQ])
@spec_state_test
def test_switch_from_compounding_is_ignored(spec, state):
    """
    A switch request from a validator that already has compounding withdrawal
    credentials is ignored, as before the upgrade: its credentials and its
    default cap stay as they were.
    """
    index = 0
    state.validators[index].withdrawal_credentials = spec.Bytes32(
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    state.balances[index] = 3000 * spec.EFFECTIVE_BALANCE_INCREMENT
    pubkey = spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey
    request = spec.ConsolidationRequest(
        source_address=ADDRESS, source_pubkey=pubkey, target_pubkey=pubkey
    )

    yield "pre", state
    yield "consolidation_request", request
    spec.process_consolidation_request(state, request)
    yield "post", state

    validator = state.validators[index]
    assert spec.get_max_effective_balance(validator) == spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    assert validator.withdrawal_credentials == spec.Bytes32(
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
