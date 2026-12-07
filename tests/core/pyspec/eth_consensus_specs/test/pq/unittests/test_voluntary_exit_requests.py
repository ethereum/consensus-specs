from eth_consensus_specs.test.context import single_phase, spec_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ


@with_phases([PQ])
@spec_test
@single_phase
def test_voluntary_exit_requests_serialization_round_trip(spec):
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[spec.ValidatorPQRegistrationRequest()]
        ),
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest(pubkey=b"\x11" * 32)]
        ),
    )

    serialized = spec.get_execution_requests_list(requests)

    assert [request[0:1] for request in serialized] == [
        spec.VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
        spec.VOLUNTARY_EXIT_REQUEST_TYPE,
    ]
    assert serialized[-1] == b"\x09" + b"\x11" * 32
    assert spec.get_execution_requests(serialized) == requests
