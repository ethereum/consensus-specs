from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.reserve import move_to_reserve, set_attester_record


def advance_past_shard_committee_period(spec, state):
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH


def prepare_voluntary_exit_request(spec, validator_index):
    """
    A voluntary exit request naming the XMSS public key that the validator at
    ``validator_index`` registered at genesis.
    """
    return spec.VoluntaryExitRequest(pubkey=xmss_pubkeys[validator_index])


def remove_registration(spec, state, validator_index):
    state.validator_pq_registrations = spec.ValidatorPQRegistrations(
        data=[
            registration
            for registration in state.validator_pq_registrations
            if registration.validator_index != validator_index
        ]
    )


def run_voluntary_exit_request_processing(spec, state, voluntary_exit_request, valid=True):
    """
    Run ``process_voluntary_exit_request``, yielding:
      - pre-state ('pre')
      - voluntary_exit_request ('voluntary_exit_request')
      - post-state ('post').

    The function never raises. If valid is False, expect the request to be
    consumed without changing the state.
    """
    pre_state = state.copy()

    yield "pre", state
    yield "voluntary_exit_request", voluntary_exit_request

    spec.process_voluntary_exit_request(state, voluntary_exit_request)

    yield "post", state

    if not valid:
        assert state == pre_state


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request(spec, state):
    advance_past_shard_committee_period(spec, state)
    validator_index = 0
    voluntary_exit_request = prepare_voluntary_exit_request(spec, validator_index)

    yield from run_voluntary_exit_request_processing(spec, state, voluntary_exit_request)

    validator = state.validators[validator_index]
    assert validator.exit_epoch == spec.compute_activation_exit_epoch(spec.get_current_epoch(state))
    assert validator.withdrawable_epoch == (
        validator.exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    # The exit keeps the registration
    assert spec.get_validator_xmss_pubkey(state, validator_index) == xmss_pubkeys[validator_index]


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_registrations_out_of_index_order(spec, state):
    """
    The request exits the validator named by the registration, not the one
    at the registration's position in the list.
    """
    advance_past_shard_committee_period(spec, state)
    state.validator_pq_registrations = spec.ValidatorPQRegistrations(
        data=list(reversed(list(state.validator_pq_registrations)))
    )
    validator_index = 1
    voluntary_exit_request = prepare_voluntary_exit_request(spec, validator_index)

    yield from run_voluntary_exit_request_processing(spec, state, voluntary_exit_request)

    for index, validator in enumerate(state.validators):
        assert (validator.exit_epoch < spec.FAR_FUTURE_EPOCH) == (index == validator_index)


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_bls_withdrawal_credentials(spec, state):
    advance_past_shard_committee_period(spec, state)
    validator_index = 0
    # The validator has no withdrawal address, but its exit needs none
    state.validators[validator_index].withdrawal_credentials = (
        spec.BLS_WITHDRAWAL_PREFIX + b"\x00" * 31
    )
    voluntary_exit_request = prepare_voluntary_exit_request(spec, validator_index)

    yield from run_voluntary_exit_request_processing(spec, state, voluntary_exit_request)

    assert state.validators[validator_index].exit_epoch < spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_unknown_pubkey(spec, state):
    advance_past_shard_committee_period(spec, state)
    unknown_pubkey = xmss_pubkeys[len(state.validators)]
    voluntary_exit_request = spec.VoluntaryExitRequest(pubkey=unknown_pubkey)

    yield from run_voluntary_exit_request_processing(
        spec, state, voluntary_exit_request, valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_unregistered_validator(spec, state):
    """
    A validator whose registration is gone cannot be named by its former key.
    """
    advance_past_shard_committee_period(spec, state)
    validator_index = 0
    remove_registration(spec, state, validator_index)
    voluntary_exit_request = prepare_voluntary_exit_request(spec, validator_index)

    yield from run_voluntary_exit_request_processing(
        spec, state, voluntary_exit_request, valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_zero_pubkey(spec, state):
    """
    The zero key that a validator without a registration gets names no
    validator.
    """
    advance_past_shard_committee_period(spec, state)
    remove_registration(spec, state, 0)
    voluntary_exit_request = spec.VoluntaryExitRequest(pubkey=spec.XMSSPubkey())

    yield from run_voluntary_exit_request_processing(
        spec, state, voluntary_exit_request, valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_vrf_root_ignored(spec, state):
    """
    Only the XMSS public key of a registration names its validator, not its VRF
    root.
    """
    advance_past_shard_committee_period(spec, state)
    vrf_root = state.validator_pq_registrations[0].pq_data[32:]
    voluntary_exit_request = spec.VoluntaryExitRequest(pubkey=vrf_root)

    yield from run_voluntary_exit_request_processing(
        spec, state, voluntary_exit_request, valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_inactive_validator(spec, state):
    advance_past_shard_committee_period(spec, state)
    validator_index = 0
    state.validators[validator_index].activation_epoch = spec.get_current_epoch(state) + 1
    voluntary_exit_request = prepare_voluntary_exit_request(spec, validator_index)

    yield from run_voluntary_exit_request_processing(
        spec, state, voluntary_exit_request, valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_already_exiting(spec, state):
    advance_past_shard_committee_period(spec, state)
    validator_index = 0
    spec.initiate_validator_exit(state, validator_index)
    voluntary_exit_request = prepare_voluntary_exit_request(spec, validator_index)

    yield from run_voluntary_exit_request_processing(
        spec, state, voluntary_exit_request, valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_not_active_long_enough(spec, state):
    validator_index = 0
    voluntary_exit_request = prepare_voluntary_exit_request(spec, validator_index)

    yield from run_voluntary_exit_request_processing(
        spec, state, voluntary_exit_request, valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_pending_withdrawal(spec, state):
    advance_past_shard_committee_period(spec, state)
    validator_index = 0
    state.pending_partial_withdrawals.append(
        spec.PendingPartialWithdrawal(
            validator_index=validator_index,
            amount=spec.EFFECTIVE_BALANCE_INCREMENT,
            withdrawable_epoch=spec.get_current_epoch(state),
        )
    )
    voluntary_exit_request = prepare_voluntary_exit_request(spec, validator_index)

    yield from run_voluntary_exit_request_processing(
        spec, state, voluntary_exit_request, valid=False
    )


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_reserve_validator_with_churn(spec, state):
    """
    A registered validator in the reserve exits through exit churn, as with a
    full exit request from its withdrawal address.
    """
    advance_past_shard_committee_period(spec, state)
    validator_index = 1
    move_to_reserve(spec, state, validator_index)
    current_epoch = spec.get_current_epoch(state)
    pre_earliest_exit_epoch = state.earliest_exit_epoch
    pre_exit_balance_to_consume = state.exit_balance_to_consume
    voluntary_exit_request = prepare_voluntary_exit_request(spec, validator_index)

    yield from run_voluntary_exit_request_processing(spec, state, voluntary_exit_request)

    validator = state.validators[validator_index]
    assert validator.exit_epoch == spec.compute_activation_exit_epoch(current_epoch)
    assert validator.withdrawable_epoch == (
        validator.exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert state.earliest_exit_epoch == validator.exit_epoch
    assert (state.earliest_exit_epoch, state.exit_balance_to_consume) != (
        pre_earliest_exit_epoch,
        pre_exit_balance_to_consume,
    )


@with_phases([PQ])
@spec_state_test
def test_voluntary_exit_request_replaced_validator_with_churn(spec, state):
    """
    A replaced validator that has left the attesting set exits through exit
    churn, as the rest of the reserve does.
    """
    advance_past_shard_committee_period(spec, state)
    validator_index = 1
    current_epoch = spec.get_current_epoch(state)
    # Replaced, and left the attesting set at the current epoch
    set_attester_record(spec, state, validator_index, spec.GENESIS_EPOCH, current_epoch)
    assert spec.is_reserve_validator(state, validator_index, current_epoch)
    pre_earliest_exit_epoch = state.earliest_exit_epoch
    pre_exit_balance_to_consume = state.exit_balance_to_consume
    voluntary_exit_request = prepare_voluntary_exit_request(spec, validator_index)

    yield from run_voluntary_exit_request_processing(spec, state, voluntary_exit_request)

    validator = state.validators[validator_index]
    assert validator.exit_epoch == spec.compute_activation_exit_epoch(current_epoch)
    assert (state.earliest_exit_epoch, state.exit_balance_to_consume) != (
        pre_earliest_exit_epoch,
        pre_exit_balance_to_consume,
    )
