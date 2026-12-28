from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_to,
    with_heze_and_later,
)
from eth_consensus_specs.test.gloas.networking.test_gossip_execution_payload_envelope import (
    _assert_envelope_requests,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.heze.block_processing.test_process_builder_pq_registration_request import (
    prepare_builder_pq_registration_request,
)
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    prepare_validator_pq_consolidation_request,
    prepare_validator_pq_registration_request,
)


@with_all_phases_from_to(HEZE, IZAR)
@spec_state_test
def test_gossip_execution_payload_envelope__valid_pq_registration_requests(spec, state):
    """
    An envelope with PQ registration requests is valid when its payload's block
    hash commits to them after the older request types, as 150-byte validator
    and 108-byte builder records.
    """
    requests = spec.ExecutionRequests(
        withdrawals=spec.WithdrawalRequests(
            data=[
                spec.WithdrawalRequest(
                    source_address=spec.ExecutionAddress(b"\x11" * 20),
                    validator_pubkey=state.validators[0].pubkey,
                    amount=spec.Gwei(1),
                )
            ]
        ),
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[
                # A byte-asymmetric sweep threshold so its encoding is pinned
                prepare_validator_pq_registration_request(
                    spec, state, 1, bytes(range(1, 81)), sweep_threshold=0x0102
                ),
                prepare_validator_pq_consolidation_request(spec, state, 2, 1),
            ]
        ),
        builder_pq_registrations=spec.BuilderPQRegistrationRequests(
            data=[prepare_builder_pq_registration_request(spec, state, 0, bytes(range(101, 141)))]
        ),
    )

    requests_list = spec.get_execution_requests_list(requests)
    assert [request[:1] for request in requests_list] == [
        spec.WITHDRAWAL_REQUEST_TYPE,
        spec.VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
        spec.BUILDER_PQ_REGISTRATION_REQUEST_TYPE,
    ]
    assert [len(request) for request in requests_list] == [1 + 76, 1 + 2 * 150, 1 + 108]

    yield from _assert_envelope_requests(spec, state, requests, "valid")


@with_heze_and_later
@spec_state_test
def test_gossip_execution_payload_envelope__valid_max_validator_pq_registration_requests(
    spec, state
):
    """An envelope with the maximum number of validator PQ registration requests is valid."""
    count = spec.MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=([spec.ValidatorPQRegistrationRequest()] * count)
        )
    )
    yield from _assert_envelope_requests(spec, state, requests, "valid")


@with_heze_and_later
@spec_state_test
def test_gossip_execution_payload_envelope__valid_max_builder_pq_registration_requests(spec, state):
    """An envelope with the maximum number of builder PQ registration requests is valid."""
    count = spec.MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
    requests = spec.ExecutionRequests(
        builder_pq_registrations=spec.BuilderPQRegistrationRequests(
            data=([spec.BuilderPQRegistrationRequest()] * count)
        )
    )
    yield from _assert_envelope_requests(spec, state, requests, "valid")
