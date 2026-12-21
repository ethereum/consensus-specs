from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.electra.block_processing.test_process_withdrawal_request import (
    run_withdrawal_request_processing,
)
from eth_consensus_specs.test.helpers.withdrawals import set_compounding_withdrawal_credential
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    get_validator_pq_registrations,
    prepare_validator_pq_consolidation_request,
    prepare_validator_pq_registration_request,
)


@with_heze_and_later
@spec_state_test
def test_process_withdrawal_request__full_exit_removes_pq_registration(spec, state):
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    address = b"\x22" * 20
    set_compounding_withdrawal_credential(spec, state, 0, address=address)
    set_compounding_withdrawal_credential(spec, state, 1, address=address)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x44" * 80)
    )
    withdrawal_request = spec.WithdrawalRequest(
        source_address=address,
        validator_pubkey=state.validators[0].pubkey,
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        1
    ]


@with_heze_and_later
@spec_state_test
def test_process_withdrawal_request__full_exit_swaps_last_pq_registration(spec, state):
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    address = b"\x22" * 20
    for validator_index in (0, 1, 2):
        set_compounding_withdrawal_credential(spec, state, validator_index, address=address)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x44" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x55" * 80)
    )
    withdrawal_request = spec.WithdrawalRequest(
        source_address=address,
        validator_pubkey=state.validators[0].pubkey,
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        2,
        1,
    ]


@with_heze_and_later
@spec_state_test
def test_process_withdrawal_request__full_exit_keeps_slot_of_moved_pq_registration(spec, state):
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    address = b"\x22" * 20
    for validator_index in (0, 1, 2):
        set_compounding_withdrawal_credential(spec, state, validator_index, address=address)
    for validator_index, pq_byte in ((0, b"\x33"), (1, b"\x44"), (2, b"\x55")):
        spec.process_validator_pq_registration_request(
            state,
            prepare_validator_pq_registration_request(spec, state, validator_index, pq_byte * 80),
        )
        state.slot += 1
    moved_slot = state.validator_pq_registrations[2].slot
    withdrawal_request = spec.WithdrawalRequest(
        source_address=address,
        validator_pubkey=state.validators[0].pubkey,
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert [
        (registration.validator_index, registration.slot)
        for registration in state.validator_pq_registrations
    ] == [(2, moved_slot), (1, moved_slot - 1)]


@with_heze_and_later
@spec_state_test
def test_process_withdrawal_request__full_exit_removes_last_pq_registration(spec, state):
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    address = b"\x22" * 20
    for validator_index in (0, 1, 2):
        set_compounding_withdrawal_credential(spec, state, validator_index, address=address)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x44" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x55" * 80)
    )
    withdrawal_request = spec.WithdrawalRequest(
        source_address=address,
        validator_pubkey=state.validators[2].pubkey,
        amount=spec.FULL_EXIT_REQUEST_AMOUNT,
    )

    yield from run_withdrawal_request_processing(spec, state, withdrawal_request)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        0,
        1,
    ]


@with_heze_and_later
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

    assert get_validator_pq_registrations(state) == [(1, 0, b"\x00" * 80, 0)]


@with_heze_and_later
@spec_state_test
def test_process_withdrawal_request__partial_withdrawal_keeps_pq_registration(spec, state):
    """
    Test that an accepted partial withdrawal request does not initiate an exit,
    so the PQ registration of the validator is kept.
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
