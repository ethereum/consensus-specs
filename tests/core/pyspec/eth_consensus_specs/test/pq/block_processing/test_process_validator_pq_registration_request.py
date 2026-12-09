from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.reserve import ADDRESS, move_to_reserve

# The validator that did not register, in the reserve
INDEX = 5


def unused_pq_data(spec, state):
    """
    PQ data with an XMSS public key that no validator registered.
    """
    key_index = len(state.validators)
    assert key_index < 512
    return xmss_pubkeys[key_index] + get_vrf_root(key_index)


def prepare_request(spec, state, index, pq_data):
    return spec.ValidatorPQRegistrationRequest(
        source_address=ADDRESS,
        validator_pubkey=state.validators[index].pubkey,
        pq_data=pq_data,
    )


def run_registration(spec, state, request, valid=True):
    """
    Run ``process_validator_pq_registration_request``, yielding the pre-state,
    the request and the post-state. If ``valid`` is False, expect the request to
    be ignored.
    """
    pre_state = state.copy()
    yield "pre", state
    yield "validator_pq_registration_request", request
    spec.process_validator_pq_registration_request(state, request)
    yield "post", state
    if not valid:
        assert state == pre_state


@with_phases([PQ])
@spec_state_test
def test_late_registration(spec, state):
    move_to_reserve(spec, state, INDEX, registered=False)
    pq_data = unused_pq_data(spec, state)
    epoch = spec.get_current_epoch(state)

    yield from run_registration(spec, state, prepare_request(spec, state, INDEX, pq_data))

    validator = state.validators[INDEX]
    assert spec.get_validator_xmss_pubkey(state, INDEX) == pq_data[:32]
    assert spec.get_validator_vrf_root(state, INDEX) == pq_data[32:]
    assert validator.activation_eligibility_epoch == epoch + 1
    # Still in the reserve, and neither a seat nor a proposal until finalized
    assert spec.is_reserve_validator(state, INDEX, epoch)
    assert state.finalized_checkpoint.epoch < validator.activation_eligibility_epoch
    assert not spec.is_refill_candidate(state, INDEX)
    assert not spec.is_seat_candidate(state, INDEX)
    # The shifted eligibility epoch does not make an active validator eligible
    # for activation, finalized or not
    assert not spec.is_eligible_for_activation(state, validator)
    state.finalized_checkpoint.epoch = validator.activation_eligibility_epoch
    assert not spec.is_eligible_for_activation(state, validator)
    assert spec.is_refill_candidate(state, INDEX)
    assert spec.is_seat_candidate(state, INDEX)
    # It is not exited as an entrant that won no seat
    spec.exit_unseated_entrants(state)
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_state_test
def test_late_registration_proposes_once_finalized(spec, state):
    move_to_reserve(spec, state, INDEX, registered=False)
    # The late registration is the only validator that can propose
    for index in range(len(state.validators)):
        if index != INDEX:
            state.validators[index].slashed = True
    spec.process_validator_pq_registration_request(
        state, prepare_request(spec, state, INDEX, unused_pq_data(spec, state))
    )
    epoch = spec.get_current_epoch(state)

    expect_assertion_error(lambda: spec.get_beacon_proposer_indices(state, epoch))
    state.finalized_checkpoint.epoch = state.validators[INDEX].activation_eligibility_epoch
    assert set(spec.get_beacon_proposer_indices(state, epoch)) == {INDEX}


@with_phases([PQ])
@spec_state_test
def test_late_registration_registered_validator(spec, state):
    # A registered validator cannot change its key
    yield from run_registration(
        spec, state, prepare_request(spec, state, 0, unused_pq_data(spec, state)), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_late_registration_key_held(spec, state):
    move_to_reserve(spec, state, INDEX, registered=False)
    move_to_reserve(spec, state, INDEX + 1)
    # The key of a registered validator with the same withdrawal address
    pq_data = xmss_pubkeys[INDEX + 1] + get_vrf_root(INDEX)
    yield from run_registration(
        spec, state, prepare_request(spec, state, INDEX, pq_data), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_late_registration_key_in_pending_deposit(spec, state):
    """
    A key that a pending deposit for a new validator names cannot be
    registered, so the deposit's owner cannot be squatted on.
    """
    move_to_reserve(spec, state, INDEX, registered=False)
    pq_data = unused_pq_data(spec, state)
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + pq_data[:32],
            withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x33" * 20,
            amount=spec.MIN_ACTIVATION_BALANCE,
            signature=pq_data[32:] + b"\x00" * 64,
            slot=state.slot,
        )
    )
    yield from run_registration(
        spec, state, prepare_request(spec, state, INDEX, pq_data), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_late_registration_exiting_validator(spec, state):
    move_to_reserve(spec, state, INDEX, registered=False)
    state.validators[INDEX].exit_epoch = spec.get_current_epoch(state) + 1
    yield from run_registration(
        spec, state, prepare_request(spec, state, INDEX, unused_pq_data(spec, state)), valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_late_registration_eth1_credentials(spec, state):
    move_to_reserve(spec, state, INDEX, registered=False)
    state.validators[INDEX].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    pq_data = unused_pq_data(spec, state)

    yield from run_registration(spec, state, prepare_request(spec, state, INDEX, pq_data))

    assert spec.get_validator_xmss_pubkey(state, INDEX) == pq_data[:32]
