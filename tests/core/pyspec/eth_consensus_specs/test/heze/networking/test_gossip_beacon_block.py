from eth_consensus_specs.test.context import (
    spec_state_test,
    with_heze_and_later,
)
from eth_consensus_specs.test.gloas.networking.test_gossip_beacon_block import (
    _assert_beacon_block_gossip,
)


@with_heze_and_later
@spec_state_test
def test_gossip_beacon_block__valid_max_parent_validator_pq_registration_requests(spec, state):
    """A block with the maximum number of parent validator PQ registration requests is valid."""

    def mutate(spec, block):
        count = spec.MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
        block.body.parent_execution_requests = spec.ExecutionRequests(
            validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
                data=([spec.ValidatorPQRegistrationRequest()] * count)
            )
        )

    yield from _assert_beacon_block_gossip(spec, state, mutate, "valid")


@with_heze_and_later
@spec_state_test
def test_gossip_beacon_block__valid_max_parent_builder_pq_registration_requests(spec, state):
    """A block with the maximum number of parent builder PQ registration requests is valid."""

    def mutate(spec, block):
        count = spec.MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
        block.body.parent_execution_requests = spec.ExecutionRequests(
            builder_pq_registrations=spec.BuilderPQRegistrationRequests(
                data=([spec.BuilderPQRegistrationRequest()] * count)
            )
        )

    yield from _assert_beacon_block_gossip(spec, state, mutate, "valid")
