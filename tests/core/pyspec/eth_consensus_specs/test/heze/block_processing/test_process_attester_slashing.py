from eth_consensus_specs.test.context import spec_state_test, with_heze_and_later
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.withdrawals import set_compounding_withdrawal_credential
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    get_validator_pq_registrations,
    prepare_validator_pq_consolidation_request,
    prepare_validator_pq_registration_request,
)
from eth_consensus_specs.test.phase0.block_processing.test_process_attester_slashing import (
    run_attester_slashing_processing,
)


@with_heze_and_later
@spec_state_test
def test_process_attester_slashing__removes_pq_registrations_in_index_order(spec, state):
    """
    Test that an attester slashing removes the PQ registrations of the slashed
    validators in validator index order, each moving the last registration into
    the removed slot, and keeps a PQ consolidation into a slashed validator.
    """
    proposer_index = spec.get_beacon_proposer_index(state)
    a, b, c, d = [
        index
        for index in spec.get_active_validator_indices(state, spec.get_current_epoch(state))
        if index != proposer_index
    ][:4]
    for validator_index in (a, b, c, d):
        set_compounding_withdrawal_credential(spec, state, validator_index)
    for request in (
        prepare_validator_pq_registration_request(spec, state, b, b"\x02" * 80),
        prepare_validator_pq_registration_request(spec, state, d, b"\x04" * 80),
        prepare_validator_pq_registration_request(spec, state, c, b"\x03" * 80),
        prepare_validator_pq_consolidation_request(spec, state, a, d),
    ):
        spec.process_validator_pq_registration_request(state, request)
    assert [registration.validator_index for registration in state.validator_pq_registrations] == [
        b,
        d,
        c,
        a,
    ]

    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, [b, d], signed_1=True, signed_2=True
    )

    yield from run_attester_slashing_processing(spec, state, attester_slashing)

    assert get_validator_pq_registrations(state) == [
        (a, d, b"\x00" * 80, 0),
        (c, c, b"\x03" * 80, 32),
    ]
