from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.withdrawals import set_compounding_withdrawal_credential
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    get_validator_pq_registrations,
    prepare_validator_pq_consolidation_request,
    prepare_validator_pq_registration_request,
)
from eth_consensus_specs.test.phase0.epoch_processing.test_process_registry_updates import (
    run_process_registry_updates,
)


@with_heze_and_later
@spec_state_test
def test_process_registry_updates__ejections_remove_pq_registrations(spec, state):
    """
    Test that ejections in one epoch remove PQ registrations in validator index
    order, each moving the last registration into the removed slot. An ejected
    validator's PQ consolidation is removed after an earlier ejection moved it,
    a PQ consolidation into an ejected validator is kept, and ejecting a
    validator without a PQ registration changes nothing.
    """
    for validator_index in range(6):
        set_compounding_withdrawal_credential(spec, state, validator_index)
    for request in (
        prepare_validator_pq_registration_request(spec, state, 0, b"\x01" * 80),
        prepare_validator_pq_registration_request(spec, state, 1, b"\x02" * 80),
        prepare_validator_pq_consolidation_request(spec, state, 2, 0),
        prepare_validator_pq_registration_request(spec, state, 3, b"\x04" * 80),
        prepare_validator_pq_consolidation_request(spec, state, 4, 1),
        prepare_validator_pq_registration_request(spec, state, 5, b"\x06" * 80),
    ):
        spec.process_validator_pq_registration_request(state, request)
    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        0,
        1,
        2,
        3,
        4,
        5,
    ]

    ejected_indices = (0, 1, 4, 6)
    for validator_index in ejected_indices:
        state.validators[validator_index].effective_balance = spec.config.EJECTION_BALANCE

    yield from run_process_registry_updates(spec, state)

    for validator_index in ejected_indices:
        assert state.validators[validator_index].exit_epoch != spec.FAR_FUTURE_EPOCH
    assert get_validator_pq_registrations(state) == [
        (5, 5, b"\x06" * 80, 32),
        (3, 3, b"\x04" * 80, 32),
        (2, 0, b"\x00" * 80, 0),
    ]
