from eth_consensus_specs.test.context import (
    default_activation_threshold,
    default_balances_electra,
    spec_test,
    with_custom_state,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.izar.fork import IZAR_FORK_TEST_META_TAGS, run_fork_test
from eth_consensus_specs.test.helpers.izar.registrations import register_xmss_pubkeys
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    prepare_validator_pq_consolidation_request,
)
from eth_consensus_specs.test.utils import with_meta_tags


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_consolidations_follow_pq_target_in_queue_order(spec, phases, state):
    first, second, third, intermediate, target = 2, 0, 1, 3, 4
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 5120
    for source in (first, second, third):
        spec.initiate_validator_consolidation(state, source, intermediate)
    request = prepare_validator_pq_consolidation_request(spec, state, intermediate, target)
    spec.process_validator_pq_registration_request(state, request)

    post = yield from run_fork_test(phases[IZAR], state)

    # The pending transfers consume all 3072 ETH of capacity before the PQ transfer.
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    assert post.balances[intermediate] == state.balances[intermediate]
    assert post.balances[first] == 0
    assert post.balances[second] == 1024 * unit
    assert post.balances[third] == state.balances[third]
    assert post.balances[target] == post.validators[target].effective_balance == 5120 * unit
    assert post.validators[second].withdrawable_epoch == state.validators[second].withdrawable_epoch
    assert sum(post.balances) == sum(state.balances)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_consolidation_ignores_unfinalized_pq_consolidation(spec, phases, state):
    source, intermediate, target = 0, 1, 2
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    spec.initiate_validator_consolidation(state, source, intermediate)
    state.slot += 1
    request = prepare_validator_pq_consolidation_request(spec, state, intermediate, target)
    spec.process_validator_pq_registration_request(state, request)
    state.slot = spec.SLOTS_PER_EPOCH

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances == state.balances
