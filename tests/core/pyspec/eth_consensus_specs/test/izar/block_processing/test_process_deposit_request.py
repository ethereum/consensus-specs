from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.deposit_requests import (
    assert_process_deposit_request,
    run_deposit_request_processing,
)
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys

WITHDRAWAL_CREDENTIALS = b"\x02" + b"\x00" * 11 + b"\x22" * 20


def prepare_xmss_deposit_request(spec, key_index, withdrawal_credentials=None, vrf_root=None):
    """
    A deposit request for a new validator named by ``XMSS_DEPOSIT_PREFIX`` and
    the XMSS public key at ``key_index``, with its VRF root in the first 32
    bytes of the signature field.
    """
    if withdrawal_credentials is None:
        withdrawal_credentials = WITHDRAWAL_CREDENTIALS
    if vrf_root is None:
        vrf_root = get_vrf_root(key_index)
    return spec.DepositRequest(
        pubkey=spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[key_index],
        withdrawal_credentials=withdrawal_credentials,
        amount=spec.MIN_ACTIVATION_BALANCE,
        signature=vrf_root + b"\x00" * 56,
        index=0,
    )


@with_izar_and_later
@spec_state_test
def test_xmss_deposit_request(spec, state):
    deposit_request = prepare_xmss_deposit_request(spec, len(state.validators))

    pre_state = state.copy()
    yield from run_deposit_request_processing(spec, state, deposit_request)
    assert_process_deposit_request(spec, state, pre_state, deposit_request=deposit_request)


@with_izar_and_later
@spec_state_test
def test_bls_deposit_request_is_ignored(spec, state):
    """
    A deposit request named by a BLS public key is ignored after the upgrade,
    even with execution withdrawal credentials.
    """
    validator_index = len(state.validators)
    deposit_request = prepare_deposit_request(
        spec,
        validator_index,
        spec.MIN_ACTIVATION_BALANCE,
        withdrawal_credentials=WITHDRAWAL_CREDENTIALS,
    )
    deposit_request.pubkey = pubkeys[validator_index]

    pre_state = state.copy()
    yield from run_deposit_request_processing(spec, state, deposit_request)

    assert state.pending_deposits == pre_state.pending_deposits
