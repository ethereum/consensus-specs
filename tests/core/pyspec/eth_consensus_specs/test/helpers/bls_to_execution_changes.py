from eth_consensus_specs.test.helpers.forks import is_post_izar
from eth_consensus_specs.test.helpers.keys import privkeys, pubkey_to_privkey, pubkeys
from eth_consensus_specs.utils import bls


def get_signed_address_change(
    spec,
    state,
    validator_index=None,
    withdrawal_pubkey=None,
    to_execution_address=None,
    fork_version=None,
    genesis_validators_root=None,
):
    if validator_index is None:
        validator_index = 0

    if withdrawal_pubkey is None:
        key_index = ((32 * 256) - 1 - validator_index) % len(pubkeys)
        withdrawal_pubkey = pubkeys[key_index]
        withdrawal_privkey = privkeys[key_index]
    else:
        withdrawal_privkey = pubkey_to_privkey[withdrawal_pubkey]

    if to_execution_address is None:
        to_execution_address = b"\x42" * 20

    if genesis_validators_root is None:
        genesis_validators_root = state.genesis_validators_root

    domain = spec.compute_domain(
        spec.DOMAIN_BLS_TO_EXECUTION_CHANGE,
        fork_version=fork_version,
        genesis_validators_root=genesis_validators_root,
    )

    address_change = spec.BLSToExecutionChange(
        validator_index=validator_index,
        from_bls_pubkey=withdrawal_pubkey,
        to_execution_address=to_execution_address,
    )

    signing_spec = spec.heze if is_post_izar(spec) else spec
    signing_root = signing_spec.compute_signing_root(address_change, domain)
    return spec.SignedBLSToExecutionChange(
        message=address_change,
        signature=bls.Sign(withdrawal_privkey, signing_root),
    )


def prepare_legacy_withdrawal_change(spec, state):
    validator = state.validators[0]
    validator.version = spec.BLS_VALIDATOR_VERSION
    validator.execution_address = spec.ExecutionAddress()
    validator.exit_epoch = validator.withdrawable_epoch = spec.get_current_epoch(state)
    signed = get_signed_address_change(spec, state)
    state.legacy_withdrawal_credentials.append(
        spec.LegacyWithdrawalCredential(
            validator_index=0,
            withdrawal_credentials=spec.BLS_WITHDRAWAL_PREFIX
            + spec.sha256(signed.message.from_bls_pubkey)[1:],
        )
    )
    return signed
