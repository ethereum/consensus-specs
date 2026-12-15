from eth_consensus_specs.test.context import (
    single_phase,
    spec_state_test,
    spec_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys


@with_phases([PQ])
@spec_test
@single_phase
def test_validator_preregistration_requests_serialization_round_trip(spec):
    request = spec.ValidatorPreregistrationRequest(
        pubkey=b"\x11" * 40, withdrawal_credentials=b"\x22" * 32, vrf_root=b"\x33" * 40
    )
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[spec.ValidatorPQRegistrationRequest()]
        ),
        builder_pq_registrations=spec.BuilderPQRegistrationRequests(
            data=[spec.BuilderPQRegistrationRequest()]
        ),
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest(pubkey=b"\x44" * 40)]
        ),
        validator_preregistrations=spec.ValidatorPreregistrationRequests(data=[request]),
    )

    serialized = spec.get_execution_requests_list(requests)

    # Requests are in the order of their types, not of the container's fields
    assert [encoded[0:1] for encoded in serialized] == [
        spec.VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
        spec.BUILDER_PQ_REGISTRATION_REQUEST_TYPE,
        spec.VALIDATOR_PREREGISTRATION_REQUEST_TYPE,
        spec.VOLUNTARY_EXIT_REQUEST_TYPE,
    ]
    assert serialized[0] == b"\x05" + bytes(148)
    assert serialized[1] == b"\x06" + bytes(108)
    assert serialized[2] == b"\x07" + b"\x11" * 40 + b"\x22" * 32 + b"\x33" * 40
    assert spec.get_execution_requests(serialized) == requests


@with_phases([PQ])
@spec_state_test
def test_validator_preregistration_request_ignored_at_limit(spec, state):
    """
    With ``PREREGISTRATIONS_LIMIT`` preregistrations, a request for a new key
    is ignored, on any preset. The preregistrations share one entry, so that
    mainnet's 2**19 of them build and hash quickly; the request is ignored
    before any lookup reads them. Not a reference test: the mainnet
    state would carry the full list.
    """
    filler = spec.ValidatorPreregistration(pubkey=b"\x01" * 40)
    state.validator_preregistrations = spec.ValidatorPreregistrations(
        data=[filler] * spec.PREREGISTRATIONS_LIMIT
    )
    pre_root = state.hash_tree_root()
    key_index = len(state.validators)

    spec.process_validator_preregistration_request(
        state,
        spec.ValidatorPreregistrationRequest(
            pubkey=xmss_pubkeys[key_index],
            withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x22" * 20,
            vrf_root=get_vrf_root(key_index),
        ),
    )

    assert len(state.validator_preregistrations) == spec.PREREGISTRATIONS_LIMIT
    assert state.hash_tree_root() == pre_root
