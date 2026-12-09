from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ

ADDRESS = b"\x22" * 20
ETH = 10**9


def compounding_credentials(spec, cap_eth=0):
    return spec.Bytes32(
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + cap_eth.to_bytes(2, "little") + b"\x00" * 9 + ADDRESS
    )


def switch_request(spec, state, index):
    pubkey = state.validators[index].pubkey
    return spec.ConsolidationRequest(
        source_address=ADDRESS, source_pubkey=pubkey, target_pubkey=pubkey
    )


@with_phases([PQ])
@spec_state_test
def test_max_effective_balance_from_credentials(spec, state):
    validator = state.validators[0]
    for cap_eth, expected_eth in [
        # Zero is the default
        (0, 2048),
        (32, 32),
        (4096, 4096),
        (8192, 8192),
        # Out of range is the default
        (31, 2048),
        (8193, 2048),
    ]:
        validator.withdrawal_credentials = compounding_credentials(spec, cap_eth)
        assert spec.get_max_effective_balance(validator) == expected_eth * ETH
    validator.withdrawal_credentials = spec.Bytes32(
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + (8192).to_bytes(2, "little") + b"\x00" * 9 + ADDRESS
    )
    assert spec.get_max_effective_balance(validator) == spec.MIN_ACTIVATION_BALANCE


@with_phases([PQ])
@spec_state_test
def test_switch_request_raises_compounding_cap(spec, state):
    index = 0
    state.validators[index].withdrawal_credentials = compounding_credentials(spec)
    state.balances[index] = 3000 * ETH
    request = switch_request(spec, state, index)
    assert spec.is_valid_switch_to_compounding_request(state, request)

    spec.process_consolidation_request(state, request)

    validator = state.validators[index]
    assert spec.get_max_effective_balance(validator) == 8192 * ETH
    assert validator.withdrawal_credentials[12:] == ADDRESS
    # Nothing is queued, and the effective balance waits for the epoch update
    assert len(state.pending_deposits) == 0
    assert validator.effective_balance < 3000 * ETH
    # A second switch has nothing to raise
    assert not spec.is_valid_switch_to_compounding_request(state, request)


@with_phases([PQ])
@spec_state_test
def test_switch_request_from_eth1_credentials_keeps_default_cap(spec, state):
    index = 0
    state.validators[index].withdrawal_credentials = spec.Bytes32(
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    spec.process_consolidation_request(state, switch_request(spec, state, index))

    validator = state.validators[index]
    assert spec.has_compounding_withdrawal_credential(validator)
    assert spec.get_max_effective_balance(validator) == 2048 * ETH


@with_phases([PQ])
@spec_state_test
def test_deposit_chooses_cap(spec, state):
    validator = spec.get_validator_from_deposit(
        state.validators[0].pubkey, compounding_credentials(spec, 4096), 5000 * ETH
    )
    assert validator.effective_balance == 4096 * ETH
    validator = spec.get_validator_from_deposit(
        state.validators[0].pubkey, compounding_credentials(spec), 5000 * ETH
    )
    assert validator.effective_balance == 2048 * ETH
