from eth_consensus_specs.test.helpers.forks import is_post_izar
from eth_consensus_specs.test.helpers.keys import get_request_pubkey
from eth_consensus_specs.test.helpers.registry import get_validators
from eth_consensus_specs.test.helpers.withdrawals import (
    get_execution_address,
    set_eth1_withdrawal_credential_with_balance,
)


def prepare_switch_to_compounding_request(spec, state, validator_index, address=None):
    validator = get_validators(spec, state)[validator_index]
    if not is_post_izar(spec) and not spec.has_execution_withdrawal_credential(validator):
        set_eth1_withdrawal_credential_with_balance(spec, state, validator_index, address=address)

    return spec.ConsolidationRequest(
        source_address=get_execution_address(spec, get_validators(spec, state)[validator_index]),
        source_pubkey=get_request_pubkey(spec, state.validators[validator_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[validator_index].pubkey),
    )
