from eth_consensus_specs.test.context import single_phase, spec_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ


@with_phases([PQ])
@spec_test
@single_phase
def test_validator_preregistration_requests_serialization_round_trip(spec):
    request = spec.ValidatorPreregistrationRequest(
        pubkey=b"\x11" * 32, withdrawal_credentials=b"\x22" * 32, vrf_root=b"\x33" * 32
    )
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[spec.ValidatorPQRegistrationRequest()]
        ),
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest(pubkey=b"\x44" * 32)]
        ),
        validator_preregistrations=spec.ValidatorPreregistrationRequests(data=[request]),
    )

    serialized = spec.get_execution_requests_list(requests)

    # Requests are in the order of their types, not of the container's fields
    assert [encoded[0:1] for encoded in serialized] == [
        spec.VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
        spec.VALIDATOR_PREREGISTRATION_REQUEST_TYPE,
        spec.VOLUNTARY_EXIT_REQUEST_TYPE,
    ]
    assert serialized[1] == b"\x07" + b"\x11" * 32 + b"\x22" * 32 + b"\x33" * 32
    assert spec.get_execution_requests(serialized) == requests
