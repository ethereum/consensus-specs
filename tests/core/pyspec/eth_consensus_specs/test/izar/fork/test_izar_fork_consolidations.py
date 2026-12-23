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
from eth_consensus_specs.test.helpers.keys import xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential_with_balance,
)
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


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_long_pending_chain_ending_in_pq_consolidation(spec, phases, state):
    # Forty pending transfers followed by one PQ transfer. All 42 balances fit.
    pq_source, target = 40, 41
    balance = 64 * spec.EFFECTIVE_BALANCE_INCREMENT
    for index in range(target + 1):
        set_compounding_withdrawal_credential_with_balance(spec, state, index, balance=balance)
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 4096
    for source in range(pq_source):
        spec.initiate_validator_consolidation(state, source, source + 1)
    request = prepare_validator_pq_consolidation_request(spec, state, pq_source, target)
    spec.process_validator_pq_registration_request(state, request)

    post = yield from run_fork_test(phases[IZAR], state)

    assert all(post.balances[index] == 0 for index in range(target))
    assert post.balances[target] == post.validators[target].effective_balance == 42 * balance
    assert sum(post.balances) == sum(state.balances)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_chain_to_self_registered_target_preserves_queue_order(spec, phases, state):
    first, second, third, target = 2, 0, 1, 3
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 7168
    spec.initiate_validator_consolidation(state, first, second)
    spec.initiate_validator_consolidation(state, second, third)
    spec.initiate_validator_consolidation(state, third, target)

    post = yield from run_fork_test(phases[IZAR], state)

    # The first two transfers consume 4096 ETH, leaving 1024 ETH for the last.
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    assert post.balances[first] == post.balances[second] == 0
    assert post.balances[third] == post.validators[third].effective_balance == 1024 * unit
    assert post.balances[target] == post.validators[target].effective_balance == 7168 * unit
    assert sum(post.balances) == sum(state.balances)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_chain_stops_at_slashed_source(spec, phases, state):
    first, slashed, third, target = 0, 1, 2, 3
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    spec.initiate_validator_consolidation(state, first, slashed)
    spec.initiate_validator_consolidation(state, slashed, third)
    spec.initiate_validator_consolidation(state, third, target)
    spec.slash_validator(state, slashed)

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances[first] == state.balances[first]
    assert post.balances[slashed] == state.balances[slashed]
    assert post.balances[third] == 0
    assert post.balances[target] == state.balances[third] + state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_chain_does_not_follow_two_pq_consolidations(spec, phases, state):
    first, second, third, target = 0, 1, 2, 3
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    spec.initiate_validator_consolidation(state, first, second)
    for source, destination in ((second, third), (third, target)):
        request = prepare_validator_pq_consolidation_request(spec, state, source, destination)
        spec.process_validator_pq_registration_request(state, request)

    post = yield from run_fork_test(phases[IZAR], state)

    # The third validator no longer holds a registration for itself.
    assert post.balances[first] == state.balances[first]
    assert post.balances[second] == state.balances[second]
    assert post.balances[third] == 0
    assert post.balances[target] == state.balances[third] + state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_chain_ignores_pq_registration_of_exiting_source(spec, phases, state):
    first, second, target, old_target = 0, 1, 2, 3
    register_xmss_pubkeys(spec, state)
    for index in (target, old_target):
        state.validator_pq_registrations[index].sweep_threshold = 8192
    request = prepare_validator_pq_consolidation_request(spec, state, second, old_target)
    spec.process_validator_pq_registration_request(state, request)
    spec.initiate_validator_consolidation(state, first, second)
    spec.initiate_validator_consolidation(state, second, target)
    # Heze retains the earlier PQ request even though the source is now exiting.
    assert state.validator_pq_registrations[second].target_index == old_target

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances[first] == post.balances[second] == 0
    assert post.balances[target] == sum(state.balances[:3])
    assert post.balances[old_target] == state.balances[old_target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_chain_preserves_locked_pq_source_balance(spec, phases, state):
    first, intermediate, target = 0, 1, 2
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    locked = 512 * spec.EFFECTIVE_BALANCE_INCREMENT
    state.pending_partial_withdrawals.append(
        spec.PendingPartialWithdrawal(
            validator_index=intermediate,
            amount=locked,
            withdrawable_epoch=spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY,
        )
    )
    spec.initiate_validator_consolidation(state, first, intermediate)
    request = prepare_validator_pq_consolidation_request(spec, state, intermediate, target)
    spec.process_validator_pq_registration_request(state, request)

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances[first] == 0
    assert post.balances[intermediate] == locked
    assert post.balances[target] == sum(state.balances[:3]) - locked


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_requires_activated_source(spec, phases, state):
    activating, waiting, target = 0, 1, 2
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    for source in (activating, waiting):
        request = prepare_validator_pq_consolidation_request(spec, state, source, target)
        spec.process_validator_pq_registration_request(state, request)
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    state.validators[activating].activation_epoch = epoch
    state.validators[waiting].activation_epoch = epoch + 1

    post = yield from run_fork_test(phases[IZAR], state)

    assert post.balances[activating] == 0
    assert post.balances[waiting] == state.balances[waiting]
    assert post.balances[target] == state.balances[activating] + state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidation_ignores_exiting_target(spec, phases, state):
    source, target = 0, 1
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    request = prepare_validator_pq_consolidation_request(spec, state, source, target)
    spec.process_validator_pq_registration_request(state, request)
    spec.initiate_validator_exit(state, target)

    post = yield from run_fork_test(phases[IZAR], state)

    # The target keeps its registration for itself, but it is exiting.
    assert post.validators[target].pubkey == xmss_pubkeys[target]
    assert post.balances[source] == state.balances[source]
    assert post.balances[target] == state.balances[target]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pq_consolidations_fill_target_in_registration_order(spec, phases, state):
    target, first, second, third = 0, 3, 1, 2
    sources = (first, second, third)
    others = [index for index in range(len(state.validators)) if index not in sources]
    register_xmss_pubkeys(spec, state, others)
    state.validator_pq_registrations[target].sweep_threshold = 5120
    # Each source registers for the first time, so its registration is appended.
    for source in sources:
        request = prepare_validator_pq_consolidation_request(spec, state, source, target)
        spec.process_validator_pq_registration_request(state, request)

    post = yield from run_fork_test(phases[IZAR], state)

    # The first two transfers consume all 3072 ETH of capacity.
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    assert post.balances[first] == 0
    assert post.balances[second] == 1024 * unit
    assert post.balances[third] == state.balances[third]
    assert post.balances[target] == post.validators[target].effective_balance == 5120 * unit
    assert sum(post.balances) == sum(state.balances)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_consolidations_fill_target_to_max_effective_balance(spec, phases, state):
    first, second, third, fourth, fifth, target = 3, 4, 0, 1, 2, 5
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    set_compounding_withdrawal_credential_with_balance(spec, state, target, balance=1024 * unit)
    for source in (first, second):
        spec.initiate_validator_consolidation(state, source, target)
    for source in (third, fourth, fifth):
        request = prepare_validator_pq_consolidation_request(spec, state, source, target)
        spec.process_validator_pq_registration_request(state, request)

    post = yield from run_fork_test(phases[IZAR], state)

    # The sources offer 10240 ETH, but the target has only 7168 ETH of capacity.
    max_effective_balance = phases[IZAR].MAX_EFFECTIVE_BALANCE_IZAR
    assert post.balances[first] == post.balances[second] == post.balances[third] == 0
    assert post.balances[fourth] == 1024 * unit
    assert post.balances[fifth] == state.balances[fifth]
    assert post.balances[target] == post.validators[target].effective_balance
    assert post.balances[target] == max_effective_balance
    assert sum(post.balances) == sum(state.balances)
