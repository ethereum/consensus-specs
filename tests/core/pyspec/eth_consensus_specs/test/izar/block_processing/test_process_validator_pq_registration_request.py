from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    ADDRESS,
    exit_unregistered_validator,
)
from eth_consensus_specs.test.helpers.izar.registrations import get_registration_pq_data
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys

VALIDATOR_INDEX = 3
OTHER_INDEX = 5


def prepare_validator_pq_registration_request(spec, state, validator_index, **kwargs):
    """
    A request to register an unused XMSS public key for the validator at
    ``validator_index``, with the fields in ``kwargs`` replaced.
    """
    key_index = len(state.validators)
    fields = {
        "source_address": ADDRESS,
        "validator_pubkey": pubkeys[validator_index],
        "pq_data": get_registration_pq_data(xmss_pubkeys[key_index], get_vrf_root(key_index)),
        "sweep_threshold": 32,
        **kwargs,
    }
    return spec.ValidatorPQRegistrationRequest(**fields)


def run_validator_pq_registration_request_processing(spec, state, request, valid=True):
    """
    Run ``process_validator_pq_registration_request``, yielding:
      - pre-state ('pre')
      - validator_pq_registration_request ('validator_pq_registration_request')
      - post-state ('post').

    If ``valid`` is False, expect the state to be unchanged.
    """
    expected = state.copy()

    yield "pre", state
    yield "validator_pq_registration_request", request

    spec.process_validator_pq_registration_request(state, request)

    yield "post", state

    if valid:
        sweep_threshold = int(request.sweep_threshold).to_bytes(2, "little")
        expected.pending_deposits.append(
            spec.PendingDeposit(
                pubkey=spec.XMSS_DEPOSIT_PREFIX + request.pq_data[:40],
                withdrawal_credentials=b"\x02" + sweep_threshold + b"\x00" * 9 + ADDRESS,
                amount=expected.balances[VALIDATOR_INDEX],
                signature=request.pq_data[40:] + b"\x00" * 56,
                slot=state.slot,
            )
        )
        expected.balances[VALIDATOR_INDEX] = 0
    assert state == expected


@with_izar_and_later
@spec_state_test
def test_registration_with_minimum_balance(spec, state):
    exit_unregistered_validator(spec, state, VALIDATOR_INDEX)
    state.balances[VALIDATOR_INDEX] = spec.MIN_ACTIVATION_BALANCE
    request = prepare_validator_pq_registration_request(spec, state, VALIDATOR_INDEX)

    yield from run_validator_pq_registration_request_processing(spec, state, request)


@with_izar_and_later
@spec_state_test
def test_registration_with_sweep_threshold_at_effective_balance(spec, state):
    exit_unregistered_validator(spec, state, VALIDATOR_INDEX)
    state.validators[VALIDATOR_INDEX].effective_balance = 1000 * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[VALIDATOR_INDEX] = 1001 * spec.EFFECTIVE_BALANCE_INCREMENT
    request = prepare_validator_pq_registration_request(
        spec, state, VALIDATOR_INDEX, sweep_threshold=1000
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request)


@with_izar_and_later
@spec_state_test
def test_registration_of_withdrawable_validator(spec, state):
    exit_unregistered_validator(spec, state, VALIDATOR_INDEX)
    state.validators[VALIDATOR_INDEX].withdrawable_epoch = spec.get_current_epoch(state)
    request = prepare_validator_pq_registration_request(spec, state, VALIDATOR_INDEX)

    yield from run_validator_pq_registration_request_processing(spec, state, request)


@with_izar_and_later
@spec_state_test
def test_registration_below_minimum_balance_ignored(spec, state):
    exit_unregistered_validator(spec, state, VALIDATOR_INDEX)
    state.balances[VALIDATOR_INDEX] = spec.MIN_ACTIVATION_BALANCE - 1
    request = prepare_validator_pq_registration_request(spec, state, VALIDATOR_INDEX)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_with_sweep_threshold_below_effective_balance_ignored(spec, state):
    exit_unregistered_validator(spec, state, VALIDATOR_INDEX)
    request = prepare_validator_pq_registration_request(
        spec, state, VALIDATOR_INDEX, sweep_threshold=31
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_registered_validator_ignored(spec, state):
    validator = state.validators[VALIDATOR_INDEX]
    validator.execution_address = ADDRESS
    validator.exit_epoch = spec.get_current_epoch(state)
    request = prepare_validator_pq_registration_request(spec, state, VALIDATOR_INDEX)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_of_slashed_validator_ignored(spec, state):
    exit_unregistered_validator(spec, state, VALIDATOR_INDEX)
    state.validators[VALIDATOR_INDEX].slashed = True
    request = prepare_validator_pq_registration_request(spec, state, VALIDATOR_INDEX)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_from_other_address_ignored(spec, state):
    exit_unregistered_validator(spec, state, VALIDATOR_INDEX)
    request = prepare_validator_pq_registration_request(
        spec, state, VALIDATOR_INDEX, source_address=b"\x23" * 20
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_consolidation_ignored(spec, state):
    exit_unregistered_validator(spec, state, VALIDATOR_INDEX)
    request = prepare_validator_pq_registration_request(
        spec, state, VALIDATOR_INDEX, pq_data=b"\x00" * 32 + pubkeys[OTHER_INDEX]
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_with_pubkey_of_other_validator_ignored(spec, state):
    exit_unregistered_validator(spec, state, VALIDATOR_INDEX)
    pq_data = get_registration_pq_data(xmss_pubkeys[OTHER_INDEX], get_vrf_root(OTHER_INDEX))
    request = prepare_validator_pq_registration_request(
        spec, state, VALIDATOR_INDEX, pq_data=pq_data
    )

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_state_test
def test_registration_with_pubkey_of_pending_deposit_ignored(spec, state):
    exit_unregistered_validator(spec, state, VALIDATOR_INDEX)
    exit_unregistered_validator(spec, state, OTHER_INDEX)
    other_request = prepare_validator_pq_registration_request(spec, state, OTHER_INDEX)
    spec.process_validator_pq_registration_request(state, other_request)
    assert len(state.pending_deposits) == 1
    request = prepare_validator_pq_registration_request(spec, state, VALIDATOR_INDEX)

    yield from run_validator_pq_registration_request_processing(spec, state, request, valid=False)
