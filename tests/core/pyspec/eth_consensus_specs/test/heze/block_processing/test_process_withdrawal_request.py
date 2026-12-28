from eth_consensus_specs.test.context import spec_state_test, with_all_phases_from_to
from eth_consensus_specs.test.electra.block_processing.test_process_withdrawal_request import (
    run_withdrawal_request_processing,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.withdrawals import set_compounding_withdrawal_credential
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    get_validator_pq_registrations,
    prepare_validator_pq_consolidation_request,
    prepare_validator_pq_registration_request,
)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_withdrawal_request__full_exit_keeps_pq_registration(spec, state):
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    address = b"\x22" * 20
    set_compounding_withdrawal_credential(spec, state, 0, address=address)
    set_compounding_withdrawal_credential(spec, state, 1, address=address)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
    )
    state.slot += 1
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x44" * 80)
    )
    state.slot += 1
    withdrawal_request = spec.WithdrawalRequest(
        source_address=address,
        validator_pubkey=state.validators[0].pubkey,
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    registrations = state.validator_pq_registrations.copy()
    assert [registration.validator_index for registration in registrations] == [0, 1]

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert state.validator_pq_registrations == registrations


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_withdrawal_request__full_exit_keeps_pq_consolidations_into_validator(spec, state):
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    address = b"\x22" * 20
    set_compounding_withdrawal_credential(spec, state, 0, address=address)
    set_compounding_withdrawal_credential(spec, state, 1, address=address)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
    )
    spec.process_validator_pq_registration_request(
        state,
        prepare_validator_pq_consolidation_request(spec, state, 1, 0),
    )
    withdrawal_request = spec.WithdrawalRequest(
        source_address=address,
        validator_pubkey=state.validators[0].pubkey,
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert get_validator_pq_registrations(state) == [
        (0, 0, b"\x33" * 80, 32),
        (1, 0, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_withdrawal_request__partial_withdrawal_keeps_pq_registration(spec, state):
    """
    Test that an accepted partial withdrawal request preserves the validator's
    PQ registration.
    """
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for withdrawal requests
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    address = b"\x22" * 20
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[0] += amount
    set_compounding_withdrawal_credential(spec, state, 0, address=address)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
    )
    withdrawal_request = spec.WithdrawalRequest(
        source_address=address,
        validator_pubkey=state.validators[0].pubkey,
        amount=amount,
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert len(state.pending_partial_withdrawals) == 1
    assert state.validators[0].exit_epoch == spec.FAR_FUTURE_EPOCH
    assert get_validator_pq_registrations(state) == [(0, 0, b"\x33" * 80, 32)]
