from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.bls_to_execution_changes import get_signed_address_change
from eth_consensus_specs.test.helpers.proposer_slashings import get_valid_proposer_slashing
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block
from eth_consensus_specs.test.helpers.voluntary_exits import prepare_signed_exits
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential,
    set_compounding_withdrawal_credential_with_balance,
    set_parent_block_full,
)
from eth_consensus_specs.test.heze.block_processing.test_process_set_sweep_threshold_request import (
    prepare_set_sweep_threshold_request,
)
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    prepare_validator_pq_registration_request,
)


@with_heze_and_later
@spec_state_test
def test_voluntary_exit_after_parent_payload_pq_registration(spec, state):
    """
    Test that a voluntary exit removes a PQ registration made by the parent
    payload's requests in the same block, because the parent's execution
    requests are processed before the block's operations.
    """
    validator_index = spec.get_active_validator_indices(state, spec.get_current_epoch(state))[-1]

    # Move state forward SHARD_COMMITTEE_PERIOD epochs so the validator can exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH

    set_compounding_withdrawal_credential(spec, state, validator_index)
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_registration_request(spec, state, validator_index, b"\x33" * 72)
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
    assert len(state.validator_pq_registrations) == 0


@with_heze_and_later
@spec_state_test
def test_bls_to_execution_change_and_parent_payload_pq_registration(spec, state):
    """
    Test that a validator with BLS credentials cannot register PQ data with
    parent payload requests processed in the same block as its BLS to execution
    change, because the parent's execution requests are processed before the
    block's operations. The same requests in that block's own payload are
    processed in the next block, after the change, and succeed.
    """
    validator_index = 0
    validator = state.validators[validator_index]
    assert validator.withdrawal_credentials[:1] == spec.BLS_WITHDRAWAL_PREFIX

    address = b"\x22" * 20
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            spec.ValidatorPQRegistrationRequest(
                source_address=address,
                validator_pubkey=validator.pubkey,
                pq_data=b"\x33" * 72,
            )
        ),
    )
    set_parent_block_full(spec, state)
    state.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(requests)

    block_1 = build_empty_block_for_next_slot(spec, state)
    block_1.body.parent_execution_requests = requests
    block_1.body.bls_to_execution_changes = spec.BLSToExecutionChanges.of(
        get_signed_address_change(spec, state, validator_index, to_execution_address=address)
    )
    # The payload of this block delivers the same requests to the next block
    bid = block_1.body.signed_execution_payload_bid.message
    bid.execution_requests_root = spec.hash_tree_root(requests)
    bid.block_hash = spec.Hash32(b"\x42" * 32)

    yield "pre", state
    signed_block_1 = state_transition_and_sign_block(spec, state, block_1)

    assert spec.has_eth1_withdrawal_credential(state.validators[validator_index])
    assert len(state.validator_pq_registrations) == 0

    block_2 = build_empty_block_for_next_slot(spec, state)
    block_2.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block_2.body.parent_execution_requests = requests
    signed_block_2 = state_transition_and_sign_block(spec, state, block_2)

    yield "blocks", [signed_block_1, signed_block_2]
    yield "post", state

    assert spec.has_eth1_withdrawal_credential(state.validators[validator_index])
    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        validator_index
    ]


@with_heze_and_later
@spec_state_test
def test_proposer_slashing_and_voluntary_exits_remove_pq_registrations(spec, state):
    """
    Test that a proposer slashing and voluntary exits in one block each move the
    last PQ registration into the removed slot, including an entry moved by an
    earlier removal.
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
                spec, state, validator_index, bytes([i + 1]) * 72
            ),
        )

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
    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        indices[3],
        indices[2],
    ]


SWEEP_THRESHOLD_ADDRESS = b"\x11" * 20


def _prepare_sweep_threshold_validator(
    spec, state, validator_index, threshold, effective_balance, balance
):
    set_compounding_withdrawal_credential_with_balance(
        spec,
        state,
        validator_index,
        effective_balance=effective_balance,
        balance=balance,
        address=SWEEP_THRESHOLD_ADDRESS,
    )
    spec.set_sweep_threshold(state.validators[validator_index], threshold)


def _prepare_parent_sweep_threshold_request(spec, state, validator_index, threshold):
    requests = spec.ExecutionRequests(
        sweep_thresholds=spec.SweepThresholdRequests.of(
            prepare_set_sweep_threshold_request(
                spec, state, validator_index, threshold, source_address=SWEEP_THRESHOLD_ADDRESS
            )
        ),
    )
    set_parent_block_full(spec, state)
    state.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(requests)
    return requests


@with_heze_and_later
@spec_state_test
def test_parent_payload_sweep_threshold_request_before_withdrawals(spec, state):
    """
    Test that a set sweep threshold request from the parent payload applies
    before the block's withdrawals: raising the threshold above the effective
    balance stops the partial withdrawal the old threshold would have made.
    """
    validator_index = 0
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    _prepare_sweep_threshold_validator(
        spec, state, validator_index, 64 * increment, 64 * increment, 65 * increment
    )
    assert spec.is_partially_withdrawable_validator(
        state.validators[validator_index], state.balances[validator_index]
    )
    state.next_withdrawal_validator_index = validator_index
    requests = _prepare_parent_sweep_threshold_request(spec, state, validator_index, 65 * increment)

    block = build_empty_block_for_next_slot(spec, state)
    block.body.parent_execution_requests = requests

    yield "pre", state
    signed_block = state_transition_and_sign_block(spec, state, block)
    yield "blocks", [signed_block]
    yield "post", state

    assert spec.get_sweep_threshold(state.validators[validator_index]) == 65 * increment
    assert all(
        withdrawal.validator_index != validator_index
        for withdrawal in state.payload_expected_withdrawals
    )
    assert state.balances[validator_index] > 64 * increment


@with_heze_and_later
@spec_state_test
def test_parent_payload_sweep_threshold_request_then_effective_balance_update(spec, state):
    """
    Test that a threshold set by the parent payload's requests is the
    effective balance ceiling at the next epoch transition.
    """
    validator_index = 0
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    _prepare_sweep_threshold_validator(
        spec,
        state,
        validator_index,
        64 * increment,
        64 * increment,
        65 * increment + increment // 2,
    )
    requests = _prepare_parent_sweep_threshold_request(spec, state, validator_index, 66 * increment)

    block_1 = build_empty_block_for_next_slot(spec, state)
    block_1.body.parent_execution_requests = requests

    yield "pre", state
    signed_block_1 = state_transition_and_sign_block(spec, state, block_1)

    next_epoch_slot = spec.compute_start_slot_at_epoch(spec.get_current_epoch(state) + 1)
    block_2 = build_empty_block(spec, state, slot=next_epoch_slot)
    signed_block_2 = state_transition_and_sign_block(spec, state, block_2)

    yield "blocks", [signed_block_1, signed_block_2]
    yield "post", state

    # The previous threshold of 64 would have capped the effective balance at 64
    assert spec.get_sweep_threshold(state.validators[validator_index]) == 66 * increment
    assert state.validators[validator_index].effective_balance == 65 * increment
