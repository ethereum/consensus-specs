from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential_with_balance,
    set_eth1_withdrawal_credential_with_balance,
)

ADDRESS = b"\x11" * 20


def _eth(spec, amount):
    return spec.Gwei(amount * spec.EFFECTIVE_BALANCE_INCREMENT)


def _threshold_bytes(validator):
    return bytes(validator.withdrawal_credentials[1:3])


def _prepare_compounding(spec, state, index=0, balance_eth=32):
    set_compounding_withdrawal_credential_with_balance(
        spec, state, index, balance=_eth(spec, balance_eth), address=ADDRESS
    )
    spec.set_sweep_threshold(state.validators[index], spec.MAX_EFFECTIVE_BALANCE_ELECTRA)
    return state.validators[index]


def prepare_set_sweep_threshold_request(spec, state, index, threshold, source_address=ADDRESS):
    return spec.SetSweepThresholdRequest(
        source_address=spec.ExecutionAddress(source_address),
        validator_pubkey=state.validators[index].pubkey,
        threshold=threshold,
    )


def run_set_sweep_threshold_request_processing(spec, state, request, valid=True):
    """
    Run ``process_set_sweep_threshold_request``, yielding:
      - pre-state ('pre')
      - set_sweep_threshold_request ('set_sweep_threshold_request')
      - post-state ('post').

    The function never raises. If ``valid`` is False, expect the request to be
    ignored without changing the state.
    """
    pre_state = state.copy()

    yield "pre", state
    yield "set_sweep_threshold_request", request

    spec.process_set_sweep_threshold_request(state, request)

    yield "post", state

    if not valid:
        assert state == pre_state


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__success(spec, state):
    validator = _prepare_compounding(spec, state)
    request = prepare_set_sweep_threshold_request(spec, state, 0, _eth(spec, 64))

    yield from run_set_sweep_threshold_request_processing(spec, state, request)

    assert _threshold_bytes(validator) == (64).to_bytes(2, "little")
    assert spec.get_sweep_threshold(validator) == _eth(spec, 64)
    assert bytes(validator.withdrawal_credentials[12:]) == ADDRESS


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__threshold_equal_to_balance(spec, state):
    validator = _prepare_compounding(spec, state, balance_eth=64)
    request = prepare_set_sweep_threshold_request(spec, state, 0, _eth(spec, 64))

    yield from run_set_sweep_threshold_request_processing(spec, state, request)

    assert spec.get_sweep_threshold(validator) == _eth(spec, 64)


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__min_activation_balance(spec, state):
    validator = _prepare_compounding(spec, state)
    request = prepare_set_sweep_threshold_request(spec, state, 0, spec.MIN_ACTIVATION_BALANCE)

    yield from run_set_sweep_threshold_request_processing(spec, state, request)

    assert spec.get_sweep_threshold(validator) == spec.MIN_ACTIVATION_BALANCE


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__max_is_stored_explicitly(spec, state):
    validator = _prepare_compounding(spec, state)
    spec.set_sweep_threshold(validator, _eth(spec, 64))
    request = prepare_set_sweep_threshold_request(
        spec, state, 0, spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    )

    yield from run_set_sweep_threshold_request_processing(spec, state, request)

    assert _threshold_bytes(validator) == (2048).to_bytes(2, "little")
    assert spec.get_sweep_threshold(validator) == spec.MAX_EFFECTIVE_BALANCE_ELECTRA


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__unchanged(spec, state):
    _prepare_compounding(spec, state)
    request = prepare_set_sweep_threshold_request(
        spec, state, 0, spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    )

    yield from run_set_sweep_threshold_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__unknown_pubkey(spec, state):
    _prepare_compounding(spec, state)
    request = prepare_set_sweep_threshold_request(spec, state, 0, _eth(spec, 64))
    request.validator_pubkey = spec.BLSPubkey(b"\x33" * 48)

    yield from run_set_sweep_threshold_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__not_compounding(spec, state):
    set_eth1_withdrawal_credential_with_balance(spec, state, 0, address=ADDRESS)
    request = prepare_set_sweep_threshold_request(spec, state, 0, _eth(spec, 64))

    yield from run_set_sweep_threshold_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__wrong_source_address(spec, state):
    _prepare_compounding(spec, state)
    request = prepare_set_sweep_threshold_request(
        spec, state, 0, _eth(spec, 64), source_address=b"\x44" * 20
    )

    yield from run_set_sweep_threshold_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__exiting(spec, state):
    validator = _prepare_compounding(spec, state)
    validator.exit_epoch = spec.get_current_epoch(state) + 1
    request = prepare_set_sweep_threshold_request(spec, state, 0, _eth(spec, 64))

    yield from run_set_sweep_threshold_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__below_balance(spec, state):
    _prepare_compounding(spec, state, balance_eth=100)
    request = prepare_set_sweep_threshold_request(spec, state, 0, _eth(spec, 64))

    yield from run_set_sweep_threshold_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__not_increment_multiple(spec, state):
    _prepare_compounding(spec, state)
    request = prepare_set_sweep_threshold_request(spec, state, 0, _eth(spec, 64) + spec.Gwei(1))

    yield from run_set_sweep_threshold_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__below_min_activation_balance(spec, state):
    _prepare_compounding(spec, state, balance_eth=16)
    request = prepare_set_sweep_threshold_request(spec, state, 0, _eth(spec, 31))

    yield from run_set_sweep_threshold_request_processing(spec, state, request, valid=False)


@with_heze_and_later
@spec_state_test
def test_process_set_sweep_threshold_request__above_max_effective_balance(spec, state):
    _prepare_compounding(spec, state)
    request = prepare_set_sweep_threshold_request(spec, state, 0, _eth(spec, 2049))

    yield from run_set_sweep_threshold_request_processing(spec, state, request, valid=False)
