from eth_consensus_specs.test.context import spec_state_test, with_all_phases_from_to
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.bls_to_execution_changes import get_signed_address_change
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.proposer_slashings import get_valid_proposer_slashing
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block
from eth_consensus_specs.test.helpers.voluntary_exits import prepare_signed_exits
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential,
    set_parent_block_full,
)
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    get_validator_pq_registrations,
    prepare_validator_pq_registration_request,
)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_voluntary_exit_after_parent_payload_pq_registration(spec, state):
    """
    Test that the parent payload's PQ registration is processed before
    the validator's voluntary exit in the same block and survives the exit.
    A later request in the same payload from another validator for the
    same PQ data is ignored.
    """
    active_indices = spec.get_active_validator_indices(state, spec.get_current_epoch(state))
    registered_index, competing_index = active_indices[:2]
    validator_index = active_indices[-1]

    # Move state forward SHARD_COMMITTEE_PERIOD epochs so the validator can exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH

    for index in (registered_index, competing_index, validator_index):
        set_compounding_withdrawal_credential(spec, state, index)
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_registration_request(spec, state, registered_index, b"\x22" * 80),
            prepare_validator_pq_registration_request(spec, state, validator_index, b"\x33" * 80),
            prepare_validator_pq_registration_request(spec, state, competing_index, b"\x33" * 80),
        ),
    )
    set_parent_block_full(spec, state)
    state.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(requests)

    block = build_empty_block_for_next_slot(spec, state)
    block.body.parent_execution_requests = requests
    block.body.voluntary_exits = spec.VoluntaryExits(
        data=prepare_signed_exits(spec, state, [validator_index])
    )

    yield "pre", state
    signed_block = state_transition_and_sign_block(spec, state, block)
    yield "blocks", [signed_block]
    yield "post", state

    assert state.validators[validator_index].exit_epoch != spec.FAR_FUTURE_EPOCH
    expected_registrations = [
        spec.ValidatorPQRegistration(
            validator_index=index,
            pq_data=pq_data,
            target_index=index,
            sweep_threshold=32,
            slot=block.slot,
        )
        for index, pq_data in [
            (registered_index, b"\x22" * 80),
            (validator_index, b"\x33" * 80),
        ]
    ]
    assert list(state.validator_pq_registrations) == expected_registrations


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_bls_to_execution_change_and_parent_payload_pq_registration(spec, state):
    """
    Test that a validator with BLS credentials cannot register PQ data with
    parent payload requests processed in the same block as its BLS to execution
    change, because the parent's execution requests are processed before the
    block's operations. A later request in the payload from another validator
    for the same PQ data is therefore accepted. A request from the validator in
    that block's own payload is processed in the next block, after the change,
    and succeeds.
    """
    validator_index = 0
    competing_index = 1
    validator = state.validators[validator_index]
    assert validator.withdrawal_credentials[:1] == spec.BLS_WITHDRAWAL_PREFIX

    address = b"\x22" * 20
    set_compounding_withdrawal_credential(spec, state, competing_index)
    requests_1 = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            spec.ValidatorPQRegistrationRequest(
                source_address=address,
                validator_pubkey=validator.pubkey,
                pq_data=b"\x33" * 80,
                sweep_threshold=32,
            ),
            prepare_validator_pq_registration_request(spec, state, competing_index, b"\x33" * 80),
        ),
    )
    requests_2 = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            spec.ValidatorPQRegistrationRequest(
                source_address=address,
                validator_pubkey=validator.pubkey,
                pq_data=b"\x44" * 80,
                sweep_threshold=32,
            )
        ),
    )
    set_parent_block_full(spec, state)
    state.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(requests_1)

    block_1 = build_empty_block_for_next_slot(spec, state)
    block_1.body.parent_execution_requests = requests_1
    block_1.body.bls_to_execution_changes = spec.BLSToExecutionChanges.of(
        get_signed_address_change(spec, state, validator_index, to_execution_address=address)
    )
    # The payload of this block delivers the validator's request to the next block
    bid = block_1.body.signed_execution_payload_bid.message
    bid.execution_requests_root = spec.hash_tree_root(requests_2)
    bid.block_hash = spec.Hash32(b"\x42" * 32)

    yield "pre", state
    signed_block_1 = state_transition_and_sign_block(spec, state, block_1)

    assert spec.has_eth1_withdrawal_credential(state.validators[validator_index])
    assert get_validator_pq_registrations(state) == [
        (competing_index, competing_index, b"\x33" * 80, 32)
    ]

    block_2 = build_empty_block_for_next_slot(spec, state)
    block_2.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block_2.body.parent_execution_requests = requests_2
    signed_block_2 = state_transition_and_sign_block(spec, state, block_2)

    yield "blocks", [signed_block_1, signed_block_2]
    yield "post", state

    assert spec.has_eth1_withdrawal_credential(state.validators[validator_index])
    assert get_validator_pq_registrations(state) == [
        (competing_index, competing_index, b"\x33" * 80, 32),
        (validator_index, validator_index, b"\x44" * 80, 32),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_proposer_slashing_and_voluntary_exits_keep_pq_registrations(spec, state):
    """
    Test that a proposer slashing and voluntary exits in the same block
    preserve all validator PQ registrations.
    """
    # Move state forward SHARD_COMMITTEE_PERIOD epochs so the validators can exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH

    proposer_index = build_empty_block_for_next_slot(spec, state).proposer_index
    indices = [
        index
        for index in spec.get_active_validator_indices(state, spec.get_current_epoch(state))
        if index != proposer_index
    ][:5]
    for i, validator_index in enumerate(indices):
        set_compounding_withdrawal_credential(spec, state, validator_index)
        spec.process_validator_pq_registration_request(
            state,
            prepare_validator_pq_registration_request(
                spec, state, validator_index, bytes([i + 1]) * 80
            ),
        )

    expected_registrations = state.validator_pq_registrations.copy()
    assert [registration.validator_index for registration in expected_registrations] == indices

    block = build_empty_block_for_next_slot(spec, state)
    block.body.proposer_slashings = spec.ProposerSlashings.of(
        get_valid_proposer_slashing(
            spec, state, slashed_index=indices[1], signed_1=True, signed_2=True
        )
    )
    block.body.voluntary_exits = spec.VoluntaryExits(
        data=prepare_signed_exits(spec, state, [indices[0], indices[4]])
    )

    yield "pre", state
    signed_block = state_transition_and_sign_block(spec, state, block)
    yield "blocks", [signed_block]
    yield "post", state

    assert state.validators[indices[1]].slashed
    for validator_index in (indices[0], indices[4]):
        assert state.validators[validator_index].exit_epoch != spec.FAR_FUTURE_EPOCH
    assert state.validator_pq_registrations == expected_registrations
