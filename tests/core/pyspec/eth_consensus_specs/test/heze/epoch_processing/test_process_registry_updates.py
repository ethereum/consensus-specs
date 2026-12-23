from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_to,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.withdrawals import set_compounding_withdrawal_credential
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    prepare_validator_pq_consolidation_request,
    prepare_validator_pq_registration_request,
)
from eth_consensus_specs.test.phase0.epoch_processing.test_process_registry_updates import (
    run_process_registry_updates,
)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_process_registry_updates__ejections_keep_pq_registrations(spec, state):
    """
    Test that ejections preserve PQ registrations and consolidations
    both from and into ejected validators.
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

    expected_registrations = state.validator_pq_registrations.copy()

    yield from run_process_registry_updates(spec, state)

    for validator_index in ejected_indices:
        assert state.validators[validator_index].exit_epoch != spec.FAR_FUTURE_EPOCH
    assert state.validator_pq_registrations == expected_registrations
