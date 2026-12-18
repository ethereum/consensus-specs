from eth_consensus_specs.test.context import (
    default_activation_threshold,
    default_balances_electra,
    spec_test,
    with_custom_state,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    prepare_validator_pq_consolidation_request,
)
from eth_consensus_specs.test.utils import with_meta_tags


def register_validators(spec, state, sweep_threshold):
    for index, validator in enumerate(state.validators):
        state.validator_pq_registrations.append(
            spec.ValidatorPQRegistration(
                validator_index=index,
                target_index=index,
                pq_data=validator.pubkey + spec.Bytes32(),
                sweep_threshold=sweep_threshold,
            )
        )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags({"fork": IZAR})
def test_fork_pending_consolidations_follow_pq_target_in_queue_order(spec, phases, state):
    first, second, third, intermediate, target = 2, 0, 1, 3, 4
    register_validators(spec, state, sweep_threshold=7168)
    for source in (first, second, third):
        spec.initiate_validator_consolidation(state, source, intermediate)
    request = prepare_validator_pq_consolidation_request(spec, state, intermediate, target)
    spec.process_validator_pq_registration_request(state, request)

    yield "pre", state
    post = phases[IZAR].upgrade_to_izar(state.copy())
    yield "post", post

    # The PQ transfer leaves 3072 ETH of capacity for the three 2048 ETH transfers.
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    assert post.balances[intermediate] == 0
    assert post.balances[first] == 0
    assert post.balances[second] == 1024 * unit
    assert post.balances[third] == state.balances[third]
    assert post.balances[target] == post.validators[target].effective_balance == 7168 * unit
    assert post.validators[second].withdrawable_epoch == state.validators[second].withdrawable_epoch
    assert len(post.pending_consolidations) == 0
    assert sum(post.balances) == sum(state.balances)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags({"fork": IZAR})
def test_fork_pending_consolidation_ignores_unfinalized_pq_consolidation(spec, phases, state):
    source, intermediate, target = 0, 1, 2
    register_validators(spec, state, sweep_threshold=8192)
    spec.initiate_validator_consolidation(state, source, intermediate)
    state.slot += 1
    request = prepare_validator_pq_consolidation_request(spec, state, intermediate, target)
    spec.process_validator_pq_registration_request(state, request)
    state.slot = spec.SLOTS_PER_EPOCH

    yield "pre", state
    post = phases[IZAR].upgrade_to_izar(state.copy())
    yield "post", post

    assert post.pending_consolidations == state.pending_consolidations
    assert post.balances == state.balances
