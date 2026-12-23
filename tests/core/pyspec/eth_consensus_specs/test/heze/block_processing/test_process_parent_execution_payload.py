from eth_consensus_specs.test.context import (
    default_activation_threshold,
    scaled_churn_balances_exceed_activation_exit_churn_limit,
    single_phase,
    spec_state_test,
    spec_test,
    with_all_phases_from_to,
    with_custom_state,
    with_matching_spec_config,
    with_presets,
)
from eth_consensus_specs.test.gloas.block_processing.test_process_parent_execution_payload import (
    run_parent_execution_payload_processing,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.builder_deposit_requests import (
    prepare_process_builder_deposit_request,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.keys import pubkeys
from eth_consensus_specs.test.helpers.state import transition_to_slot_via_block
from eth_consensus_specs.test.helpers.withdrawals import (
    prepare_withdrawal_request,
    set_compounding_withdrawal_credential,
    set_parent_block_full,
)
from eth_consensus_specs.test.heze.block_processing.test_process_builder_pq_registration_request import (
    prepare_builder_pq_registration_request,
)
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    get_validator_pq_registrations,
    prepare_validator_pq_consolidation_request,
    prepare_validator_pq_registration_request,
)


def run_parent_execution_requests_processing(
    spec, state, requests, committed_requests=None, valid=True
):
    """
    Mark the parent block as full with a bid that commits to
    ``committed_requests``, which default to ``requests``, then run
    ``process_parent_execution_payload`` for a child block that carries
    ``requests``.
    """
    if committed_requests is None:
        committed_requests = requests
    set_parent_block_full(spec, state)
    state.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(
        committed_requests
    )

    block = build_empty_block_for_next_slot(spec, state)
    block.body.parent_execution_requests = requests

    spec.process_slots(state, block.slot)
    yield from run_parent_execution_payload_processing(spec, state, block, valid=valid)


def get_validator_pq_registrations_with_slots(state):
    return [
        (
            registration.validator_index,
            registration.target_index,
            registration.pq_data,
            registration.sweep_threshold,
            registration.slot,
        )
        for registration in state.validator_pq_registrations
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__full_exit_and_pq_registration(spec, state):
    """
    Test that a validator cannot register PQ data in the same payload as its
    full exit, because withdrawal requests are processed before validator PQ
    registration requests. Another validator can then register the same PQ
    data later in the payload.
    """
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    set_compounding_withdrawal_credential(spec, state, 0)
    set_compounding_withdrawal_credential(spec, state, 1)
    requests = spec.ExecutionRequests(
        withdrawals=spec.WithdrawalRequests.of(prepare_withdrawal_request(spec, state, 0)),
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80),
            prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 80),
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert state.validators[0].exit_epoch != spec.FAR_FUTURE_EPOCH
    assert get_validator_pq_registrations(state) == [(1, 1, b"\x33" * 80, 32)]


@with_all_phases_from_to(HEZE, IZAR)
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
def test_process_parent_execution_payload__consolidation_and_source_pq_registration(spec, state):
    """
    Test that a consolidation source cannot register PQ data in the same
    payload as its consolidation, because consolidation requests are processed
    before validator PQ registration requests. Another validator can then
    register the same PQ data later in the payload.
    """
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    current_epoch = spec.get_current_epoch(state)
    source_index, target_index, other_index = spec.get_active_validator_indices(
        state, current_epoch
    )[:3]
    source_address = b"\x22" * 20
    set_compounding_withdrawal_credential(spec, state, source_index, address=source_address)
    set_compounding_withdrawal_credential(spec, state, target_index)
    set_compounding_withdrawal_credential(spec, state, other_index)
    requests = spec.ExecutionRequests(
        consolidations=spec.ConsolidationRequests.of(
            spec.ConsolidationRequest(
                source_address=source_address,
                source_pubkey=state.validators[source_index].pubkey,
                target_pubkey=state.validators[target_index].pubkey,
            )
        ),
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_registration_request(spec, state, source_index, b"\x33" * 80),
            prepare_validator_pq_registration_request(spec, state, other_index, b"\x33" * 80),
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert state.validators[source_index].exit_epoch != spec.FAR_FUTURE_EPOCH
    assert get_validator_pq_registrations(state) == [(other_index, other_index, b"\x33" * 80, 32)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__deposit_and_pq_registration(spec, state):
    """
    Test that a new validator cannot register PQ data in the same payload as
    its deposit, because a deposit request only queues a pending deposit and
    the validator is added to the registry later, during epoch processing.
    """
    validator_index = len(state.validators)
    address = b"\x22" * 20
    requests = spec.ExecutionRequests(
        deposits=spec.DepositRequests.of(
            prepare_deposit_request(
                spec,
                validator_index,
                spec.MIN_ACTIVATION_BALANCE,
                withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address,
                signed=True,
            )
        ),
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            spec.ValidatorPQRegistrationRequest(
                source_address=address,
                validator_pubkey=pubkeys[validator_index],
                pq_data=b"\x33" * 80,
                sweep_threshold=32,
            )
        ),
    )
    pre_pending_deposits_len = len(state.pending_deposits)

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert len(state.pending_deposits) == pre_pending_deposits_len + 1
    assert len(state.validators) == validator_index
    assert len(state.validator_pq_registrations) == 0


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__pq_registrations_with_same_pq_data(spec, state):
    """
    Test that when two validators register the same PQ data in one payload,
    the earlier request is accepted and the later one is ignored.
    """
    set_compounding_withdrawal_credential(spec, state, 0)
    set_compounding_withdrawal_credential(spec, state, 1)
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 80),
            prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80),
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        1
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__builder_deposit_and_pq_registration(spec, state):
    """
    Test that a new builder can register PQ data in the same payload as its
    deposit, because a builder deposit request adds the builder to the registry
    immediately and builder deposit requests are processed before builder PQ
    registration requests.
    """
    deposit_request = prepare_process_builder_deposit_request(spec, state, signed=True)
    requests = spec.ExecutionRequests(
        builder_deposits=spec.BuilderDepositRequests.of(deposit_request),
        builder_pq_registrations=spec.BuilderPQRegistrationRequests.of(
            spec.BuilderPQRegistrationRequest(
                source_address=deposit_request.withdrawal_credentials[12:],
                builder_pubkey=deposit_request.pubkey,
                pq_data=b"\x33" * 40,
            )
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert deposit_request.pubkey in [builder.pubkey for builder in state.builders]
    assert [registration.builder_pubkey for registration in state.builder_pq_registrations] == [
        deposit_request.pubkey
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__builder_exit_and_pq_registration(spec, state):
    """
    Test that a builder cannot register PQ data in the same payload as its
    exit, because builder exit requests are processed before builder PQ
    registration requests. Another builder can then register the same PQ data
    later in the payload.
    """
    # Finalize the builder's deposit epoch so that it is active
    state.finalized_checkpoint.epoch = state.builders[0].deposit_epoch + 1
    builder = state.builders[0]
    requests = spec.ExecutionRequests(
        builder_exits=spec.BuilderExitRequests.of(
            spec.BuilderExitRequest(
                source_address=builder.execution_address,
                pubkey=builder.pubkey,
            )
        ),
        builder_pq_registrations=spec.BuilderPQRegistrationRequests.of(
            prepare_builder_pq_registration_request(spec, state, 0, b"\x33" * 40),
            prepare_builder_pq_registration_request(spec, state, 1, b"\x33" * 40),
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert state.builders[0].withdrawable_epoch != spec.FAR_FUTURE_EPOCH
    assert [
        (registration.builder_pubkey, registration.pq_data)
        for registration in state.builder_pq_registrations
    ] == [(state.builders[1].pubkey, b"\x33" * 40)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__full_exits_keep_pq_registrations(spec, state):
    """
    Test that multiple full exits preserve existing PQ registrations and
    a new registration is appended in the same payload.
    """
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    for validator_index in range(7):
        set_compounding_withdrawal_credential(spec, state, validator_index)
    for validator_index in range(5):
        spec.process_validator_pq_registration_request(
            state,
            prepare_validator_pq_registration_request(
                spec, state, validator_index, bytes([validator_index + 1]) * 80
            ),
        )
    requests = spec.ExecutionRequests(
        withdrawals=spec.WithdrawalRequests.of(
            prepare_withdrawal_request(spec, state, 0),
            prepare_withdrawal_request(spec, state, 5),
            prepare_withdrawal_request(spec, state, 4),
            prepare_withdrawal_request(spec, state, 2),
        ),
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_registration_request(spec, state, 6, b"\x33" * 80)
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    for validator_index in (0, 2, 4, 5):
        assert state.validators[validator_index].exit_epoch != spec.FAR_FUTURE_EPOCH
    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        0,
        1,
        2,
        3,
        4,
        6,
    ]


@with_all_phases_from_to(HEZE, IZAR)
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
def test_process_parent_execution_payload__exit_and_consolidation_keep_pq_registrations(
    spec, state
):
    """
    Test that a full exit and a consolidation in the same payload preserve
    the PQ registrations of both the exiting validator and the consolidation source.
    """
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit and consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    indices = spec.get_active_validator_indices(state, spec.get_current_epoch(state))[:5]
    for validator_index in indices:
        set_compounding_withdrawal_credential(spec, state, validator_index)
    for i, validator_index in enumerate(indices[:4]):
        spec.process_validator_pq_registration_request(
            state,
            prepare_validator_pq_registration_request(
                spec, state, validator_index, bytes([i + 1]) * 80
            ),
        )
    source_index = indices[3]
    target_index = indices[4]
    requests = spec.ExecutionRequests(
        withdrawals=spec.WithdrawalRequests.of(prepare_withdrawal_request(spec, state, indices[0])),
        consolidations=spec.ConsolidationRequests.of(
            spec.ConsolidationRequest(
                source_address=state.validators[source_index].withdrawal_credentials[12:],
                source_pubkey=state.validators[source_index].pubkey,
                target_pubkey=state.validators[target_index].pubkey,
            )
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert state.validators[indices[0]].exit_epoch != spec.FAR_FUTURE_EPOCH
    assert state.validators[source_index].exit_epoch != spec.FAR_FUTURE_EPOCH
    assert [
        registration.validator_index for registration in state.validator_pq_registrations
    ] == indices[:4]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__builder_exits_keep_pq_registrations(spec, state):
    """
    Test that multiple builder exits in one payload preserve all PQ registrations.
    """
    # Finalize the builders' deposit epochs so that they are active
    state.finalized_checkpoint.epoch = max(state.builders[i].deposit_epoch for i in range(4)) + 1
    for builder_index in range(4):
        spec.process_builder_pq_registration_request(
            state,
            prepare_builder_pq_registration_request(
                spec, state, builder_index, bytes([builder_index + 1]) * 40
            ),
        )
    requests = spec.ExecutionRequests(
        builder_exits=spec.BuilderExitRequests.of(
            *[
                spec.BuilderExitRequest(
                    source_address=state.builders[builder_index].execution_address,
                    pubkey=state.builders[builder_index].pubkey,
                )
                for builder_index in (0, 3)
            ]
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    for builder_index in (0, 3):
        assert state.builders[builder_index].withdrawable_epoch != spec.FAR_FUTURE_EPOCH
    assert [registration.builder_pubkey for registration in state.builder_pq_registrations] == [
        state.builders[i].pubkey for i in range(4)
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__pq_registration_and_consolidation(spec, state):
    """
    Test that a validator can register a PQ consolidation into a validator
    whose PQ registration is earlier in the same payload.
    """
    set_compounding_withdrawal_credential(spec, state, 0)
    set_compounding_withdrawal_credential(spec, state, 1)
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 80),
            prepare_validator_pq_consolidation_request(spec, state, 0, 1),
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x33" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__pq_consolidation_and_registration(spec, state):
    """
    Test that a validator cannot register a PQ consolidation into a validator
    whose PQ registration is later in the same payload, because the requests
    are processed in order.
    """
    set_compounding_withdrawal_credential(spec, state, 0)
    set_compounding_withdrawal_credential(spec, state, 1)
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_consolidation_request(spec, state, 0, 1),
            prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 80),
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert get_validator_pq_registrations(state) == [(1, 1, b"\x33" * 80, 32)]


@with_all_phases_from_to(HEZE, IZAR)
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
def test_process_parent_execution_payload__consolidation_and_target_pq_consolidation(spec, state):
    """
    Test that the target of a consolidation can register a PQ consolidation in
    the same payload.
    """
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    indices = spec.get_active_validator_indices(state, spec.get_current_epoch(state))[:3]
    source_index, target_index, pq_target_index = indices
    for validator_index in indices:
        set_compounding_withdrawal_credential(spec, state, validator_index)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, pq_target_index, b"\x33" * 80)
    )
    requests = spec.ExecutionRequests(
        consolidations=spec.ConsolidationRequests.of(
            spec.ConsolidationRequest(
                source_address=state.validators[source_index].withdrawal_credentials[12:],
                source_pubkey=state.validators[source_index].pubkey,
                target_pubkey=state.validators[target_index].pubkey,
            )
        ),
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_consolidation_request(spec, state, target_index, pq_target_index)
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert [
        (pending_consolidation.source_index, pending_consolidation.target_index)
        for pending_consolidation in state.pending_consolidations
    ] == [(source_index, target_index)]
    assert get_validator_pq_registrations(state) == [
        (pq_target_index, pq_target_index, b"\x33" * 80, 32),
        (target_index, pq_target_index, b"\x00" * 80, 0),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
@with_matching_spec_config()
def test_process_parent_execution_payload__consolidation_and_pq_consolidation_into_source(
    spec, state
):
    """
    Test that a consolidation request initiates its source's exit before PQ
    requests in the same payload are processed. The source keeps its PQ
    registration but can no longer be the target of a new PQ consolidation.
    """
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    indices = spec.get_active_validator_indices(state, spec.get_current_epoch(state))[:3]
    source_index, target_index, pq_source_index = indices
    for validator_index in indices:
        set_compounding_withdrawal_credential(spec, state, validator_index)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, source_index, b"\x33" * 80)
    )
    requests = spec.ExecutionRequests(
        consolidations=spec.ConsolidationRequests.of(
            spec.ConsolidationRequest(
                source_address=state.validators[source_index].withdrawal_credentials[12:],
                source_pubkey=state.validators[source_index].pubkey,
                target_pubkey=state.validators[target_index].pubkey,
            )
        ),
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_consolidation_request(spec, state, pq_source_index, source_index)
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert state.validators[source_index].exit_epoch != spec.FAR_FUTURE_EPOCH
    assert get_validator_pq_registrations(state) == [(source_index, source_index, b"\x33" * 80, 32)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__pq_registrations_after_full_exit(spec, state):
    """
    Test that a full exit preserves the validator's registration and reserves
    its PQ key. Another validator can still update its own registration in
    place in the same payload.
    """
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    for validator_index in range(4):
        set_compounding_withdrawal_credential(spec, state, validator_index)
    for validator_index in range(3):
        spec.process_validator_pq_registration_request(
            state,
            prepare_validator_pq_registration_request(
                spec, state, validator_index, bytes([0x31 + validator_index]) * 80
            ),
        )
    pre_slot = state.slot
    requests = spec.ExecutionRequests(
        withdrawals=spec.WithdrawalRequests.of(prepare_withdrawal_request(spec, state, 0)),
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            # Validator 2 updates its registration in place
            prepare_validator_pq_registration_request(spec, state, 2, b"\x77" * 80),
            # Ignored because validator 0 still holds this PQ key
            prepare_validator_pq_registration_request(spec, state, 3, b"\x31" * 80),
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert state.validators[0].exit_epoch != spec.FAR_FUTURE_EPOCH
    assert get_validator_pq_registrations_with_slots(state) == [
        (0, 0, b"\x31" * 80, 32, pre_slot),
        (1, 1, b"\x32" * 80, 32, pre_slot),
        (2, 2, b"\x77" * 80, 32, state.slot),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__pq_data_reused_after_overwrite(spec, state):
    """
    Test that PQ data released by an overwrite earlier in the same payload can
    be registered by another validator, while PQ data still held by a
    registration keeps blocking later requests. An ignored request leaves the
    registration of its validator unchanged.
    """
    for validator_index in range(6):
        set_compounding_withdrawal_credential(spec, state, validator_index)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x44" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 0, b"\x55" * 80)
    )
    pre_slot = state.slot
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            # Appended, then overwritten, which releases 0x33
            prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 80),
            prepare_validator_pq_registration_request(spec, state, 1, b"\x66" * 80),
            # Ignored, because 0x66 is held by validator 1
            prepare_validator_pq_registration_request(
                spec, state, 2, b"\x66" * 80, sweep_threshold=64
            ),
            # Overwrites the middle entry with a consolidation, which releases 0x55
            prepare_validator_pq_consolidation_request(spec, state, 0, 2),
            prepare_validator_pq_registration_request(spec, state, 3, b"\x33" * 80),
            prepare_validator_pq_registration_request(spec, state, 4, b"\x55" * 80),
            # Ignored, because 0x44 is still held by validator 2
            prepare_validator_pq_registration_request(spec, state, 5, b"\x44" * 80),
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert get_validator_pq_registrations_with_slots(state) == [
        (2, 2, b"\x44" * 80, 32, pre_slot),
        (0, 2, b"\x00" * 80, 0, state.slot),
        (1, 1, b"\x66" * 80, 32, state.slot),
        (3, 3, b"\x33" * 80, 32, state.slot),
        (4, 4, b"\x55" * 80, 32, state.slot),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__pq_consolidation_target_status_changes_in_same_payload(
    spec, state
):
    """
    Test that a PQ consolidation checks whether its target is registered for
    itself after the earlier requests in the same payload. A validator that
    switches to a consolidation stops being a valid target and releases its PQ
    data, and a validator that switches from a consolidation becomes a valid
    target.
    """
    for validator_index in range(6):
        set_compounding_withdrawal_credential(spec, state, validator_index)
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x22" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 2, b"\x33" * 80)
    )
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_consolidation_request(spec, state, 3, 2)
    )
    pre_slot = state.slot
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_consolidation_request(spec, state, 1, 2),
            # Ignored, because validator 1 is no longer registered for itself
            prepare_validator_pq_consolidation_request(spec, state, 0, 1),
            prepare_validator_pq_registration_request(spec, state, 3, b"\x44" * 80),
            prepare_validator_pq_consolidation_request(spec, state, 4, 3),
            prepare_validator_pq_registration_request(spec, state, 5, b"\x22" * 80),
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert get_validator_pq_registrations_with_slots(state) == [
        (1, 2, b"\x00" * 80, 0, state.slot),
        (2, 2, b"\x33" * 80, 32, pre_slot),
        (3, 3, b"\x44" * 80, 32, state.slot),
        (4, 3, b"\x00" * 80, 0, state.slot),
        (5, 5, b"\x22" * 80, 32, state.slot),
    ]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__builder_exit_keeps_pq_data_reserved(spec, state):
    """
    Test that a builder's exit keeps its PQ data reserved, so another builder
    cannot register the same data later in the payload.
    """
    # Finalize the builders' deposit epochs so that they are active
    state.finalized_checkpoint.epoch = 1
    spec.process_builder_pq_registration_request(
        state, prepare_builder_pq_registration_request(spec, state, 1, b"\x33" * 40)
    )
    expected_registrations = state.builder_pq_registrations.copy()
    builder = state.builders[1]
    requests = spec.ExecutionRequests(
        builder_exits=spec.BuilderExitRequests.of(
            spec.BuilderExitRequest(
                source_address=builder.execution_address,
                pubkey=builder.pubkey,
            )
        ),
        builder_pq_registrations=spec.BuilderPQRegistrationRequests.of(
            prepare_builder_pq_registration_request(spec, state, 0, b"\x33" * 40)
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert state.builders[1].withdrawable_epoch != spec.FAR_FUTURE_EPOCH
    assert state.builder_pq_registrations == expected_registrations


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__builder_deposit_reusing_index_and_pq_registrations(
    spec, state
):
    """
    Test that after a new builder reuses the index of a swept builder earlier in
    the same payload, a PQ registration request for the old public key is
    ignored and one for the new public key is accepted.
    """
    reused_index = 0
    state.builders[reused_index].withdrawable_epoch = spec.get_current_epoch(state)
    state.builders[reused_index].balance = spec.Gwei(0)
    old_pubkey = state.builders[reused_index].pubkey
    deposit_request = prepare_process_builder_deposit_request(spec, state, signed=True)
    new_pubkey = deposit_request.pubkey
    address = deposit_request.withdrawal_credentials[12:]
    requests = spec.ExecutionRequests(
        builder_deposits=spec.BuilderDepositRequests.of(deposit_request),
        builder_pq_registrations=spec.BuilderPQRegistrationRequests.of(
            *[
                spec.BuilderPQRegistrationRequest(
                    source_address=address,
                    builder_pubkey=pubkey,
                    pq_data=b"\x33" * 40,
                )
                for pubkey in (old_pubkey, new_pubkey)
            ]
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert state.builders[reused_index].pubkey == new_pubkey
    assert old_pubkey not in [builder.pubkey for builder in state.builders]
    assert [
        (registration.builder_pubkey, registration.pq_data, registration.slot)
        for registration in state.builder_pq_registrations
    ] == [(new_pubkey, b"\x33" * 40, state.slot)]


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__empty_parent_with_validator_pq_registration_requests(
    spec, state
):
    """
    Test that when the parent block was empty, the parent execution requests
    cannot carry validator PQ registration requests.
    """
    set_compounding_withdrawal_credential(spec, state, 0)
    block = build_empty_block_for_next_slot(spec, state)
    assert (
        block.body.signed_execution_payload_bid.message.parent_block_hash
        != state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
        ),
    )

    spec.process_slots(state, block.slot)
    yield from run_parent_execution_payload_processing(spec, state, block, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__empty_parent_with_builder_pq_registration_requests(
    spec, state
):
    """
    Test that when the parent block was empty, the parent execution requests
    cannot carry builder PQ registration requests.
    """
    block = build_empty_block_for_next_slot(spec, state)
    assert (
        block.body.signed_execution_payload_bid.message.parent_block_hash
        != state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = spec.ExecutionRequests(
        builder_pq_registrations=spec.BuilderPQRegistrationRequests.of(
            prepare_builder_pq_registration_request(spec, state, 0, b"\x33" * 40)
        ),
    )

    spec.process_slots(state, block.slot)
    yield from run_parent_execution_payload_processing(spec, state, block, valid=False)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__requests_root_missing_pq_registration(spec, state):
    """
    Test that a block is rejected if it omits a validator PQ registration
    request that the parent bid commits to.
    """
    set_compounding_withdrawal_credential(spec, state, 0)
    committed_requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 80)
        ),
    )

    yield from run_parent_execution_requests_processing(
        spec,
        state,
        spec.ExecutionRequests(),
        committed_requests=committed_requests,
        valid=False,
    )


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__requests_root_extra_pq_registration(spec, state):
    """
    Test that a block is rejected if it adds a builder PQ registration request
    that the parent bid does not commit to.
    """
    requests = spec.ExecutionRequests(
        builder_pq_registrations=spec.BuilderPQRegistrationRequests.of(
            prepare_builder_pq_registration_request(spec, state, 0, b"\x33" * 40)
        ),
    )

    yield from run_parent_execution_requests_processing(
        spec,
        state,
        requests,
        committed_requests=spec.ExecutionRequests(),
        valid=False,
    )


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_parent_execution_payload__pq_consolidation_into_target_activating_at_child_epoch(
    spec, state
):
    """
    Test that a validator can register a PQ consolidation into a target that
    becomes active in the epoch of the child block, because the parent's
    execution requests are processed at the child's slot.
    """
    transition_to_slot_via_block(spec, state, spec.SLOTS_PER_EPOCH - 1)
    child_epoch = spec.get_current_epoch(state) + 1
    set_compounding_withdrawal_credential(spec, state, 0)
    set_compounding_withdrawal_credential(spec, state, 1)
    state.validators[1].activation_epoch = child_epoch
    spec.process_validator_pq_registration_request(
        state, prepare_validator_pq_registration_request(spec, state, 1, b"\x33" * 80)
    )
    assert not spec.is_active_validator(state.validators[1], spec.get_current_epoch(state))
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_consolidation_request(spec, state, 0, 1)
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)

    assert spec.get_current_epoch(state) == child_epoch
    assert get_validator_pq_registrations(state) == [
        (1, 1, b"\x33" * 80, 32),
        (0, 1, b"\x00" * 80, 0),
    ]
    assert state.validator_pq_registrations[1].slot == state.slot


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_max_validator_pq_registration_requests(spec, state):
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[spec.ValidatorPQRegistrationRequest()]
            * spec.MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_max_builder_pq_registration_requests(spec, state):
    requests = spec.ExecutionRequests(
        builder_pq_registrations=spec.BuilderPQRegistrationRequests(
            data=[spec.BuilderPQRegistrationRequest()]
            * spec.MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
        ),
    )

    yield from run_parent_execution_requests_processing(spec, state, requests)
