from eth_consensus_specs.test.context import (
    MINIMAL,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys

WITHDRAWAL_CREDENTIALS = b"\x02" + b"\x00" * 11 + b"\x22" * 20


def prepare_validator_preregistration_request(spec, key_index):
    """
    A preregistration of the XMSS public key at ``key_index``, which no
    validator registered.
    """
    return spec.ValidatorPreregistrationRequest(
        pubkey=xmss_pubkeys[key_index],
        withdrawal_credentials=WITHDRAWAL_CREDENTIALS,
        vrf_root=get_vrf_root(key_index),
    )


def run_validator_preregistration_request_processing(spec, state, request, valid=True):
    """
    Run ``process_validator_preregistration_request``, yielding:
      - pre-state ('pre')
      - validator_preregistration_request ('validator_preregistration_request')
      - post-state ('post').

    The function never raises. If valid is False, expect the request to be
    consumed without changing the state.
    """
    pre_state = state.copy()

    yield "pre", state
    yield "validator_preregistration_request", request

    spec.process_validator_preregistration_request(state, request)

    yield "post", state

    if not valid:
        assert state == pre_state


@with_phases([PQ])
@spec_state_test
def test_validator_preregistration_request(spec, state):
    request = prepare_validator_preregistration_request(spec, len(state.validators))

    yield from run_validator_preregistration_request_processing(spec, state, request)

    assert list(state.validator_preregistrations) == [
        spec.ValidatorPreregistration(
            pubkey=request.pubkey,
            withdrawal_credentials=request.withdrawal_credentials,
            vrf_root=request.vrf_root,
            expiry_epoch=spec.get_current_epoch(state) + spec.PREREGISTRATION_EXPIRY_EPOCHS,
        )
    ]


@with_phases([PQ])
@with_presets([MINIMAL], reason="fills the preregistrations")
@spec_state_test
def test_validator_preregistration_request_full(spec, state):
    for index in range(spec.VALIDATOR_PREREGISTRATIONS_LIMIT):
        state.validator_preregistrations.append(
            spec.ValidatorPreregistration(pubkey=index.to_bytes(32, "little"))
        )
    request = prepare_validator_preregistration_request(spec, len(state.validators))

    yield from run_validator_preregistration_request_processing(spec, state, request, valid=False)


@with_phases([PQ])
@spec_state_test
def test_validator_preregistration_request_already_preregistered(spec, state):
    """
    A second preregistration of a key does not replace the first.
    """
    key_index = len(state.validators)
    spec.process_validator_preregistration_request(
        state, prepare_validator_preregistration_request(spec, key_index)
    )
    request = prepare_validator_preregistration_request(spec, key_index)
    request.withdrawal_credentials = b"\x02" + b"\x00" * 11 + b"\x33" * 20

    yield from run_validator_preregistration_request_processing(spec, state, request, valid=False)


@with_phases([PQ])
@spec_state_test
def test_validator_preregistration_request_registered_key(spec, state):
    request = prepare_validator_preregistration_request(spec, 0)
    assert spec.get_validator_xmss_pubkey(state, 0) == request.pubkey

    yield from run_validator_preregistration_request_processing(spec, state, request, valid=False)


@with_phases([PQ])
@spec_state_test
def test_validator_preregistration_request_existing_validator_name(spec, state):
    """
    A validator named by the key exists, without a registration, as a new
    validator that was exited at once.
    """
    key_index = len(state.validators)
    validator_index = len(state.validators) - 1
    state.validators[validator_index].pubkey = spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[key_index]
    request = prepare_validator_preregistration_request(spec, key_index)

    yield from run_validator_preregistration_request_processing(spec, state, request, valid=False)


@with_phases([PQ])
@spec_state_test
def test_validator_preregistration_request_pending_deposit(spec, state):
    key_index = len(state.validators)
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[key_index],
            withdrawal_credentials=WITHDRAWAL_CREDENTIALS,
            amount=spec.MIN_ACTIVATION_BALANCE,
            signature=get_vrf_root(key_index) + b"\x00" * 64,
            slot=state.slot,
        )
    )
    request = prepare_validator_preregistration_request(spec, key_index)

    yield from run_validator_preregistration_request_processing(spec, state, request, valid=False)
