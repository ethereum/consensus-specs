from eth_consensus_specs.test.context import (
    _with_config_overrides_emit,
    fork_epochs_at_genesis,
    spec_test,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    get_core,
    is_outside_core,
)
from eth_consensus_specs.test.helpers.izar.fork import (
    IZAR_FORK_TEST_META_TAGS,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.izar.registrations import (
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.utils import with_meta_tags

ADDRESS = b"\x22" * 20


def set_credentials(spec, state, indices, prefix):
    for index in indices:
        state.validators[index].withdrawal_credentials = prefix + b"\x00" * 11 + ADDRESS


def set_balance(spec, state, index, eth):
    state.validators[index].effective_balance = eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[index] = eth * spec.EFFECTIVE_BALANCE_INCREMENT


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_proposers_are_registered(spec, phases, state):
    """
    The upgrade draws the proposers of the upgrade epoch and the next from the
    registered validators again, so no slot goes to a validator that did not
    register and is exited at the upgrade.
    """
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    registered = [index for index in range(count) if index % 4 != 0]
    register_xmss_pubkeys(spec, state, registered)
    epoch = spec.get_current_epoch(state)
    # The Heze lookahead names validators that did not register
    assert any(index not in registered for index in state.proposer_lookahead)

    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    assert set(get_core(post_spec, post_state, epoch)) == set(registered)
    assert set(post_state.proposer_lookahead) <= set(registered)
    assert list(post_state.proposer_lookahead[: spec.SLOTS_PER_EPOCH]) == list(
        post_spec.get_beacon_proposer_indices(post_state, epoch)
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_core_sorted_by_validator_index(spec, phases, state):
    """
    The upgrade stores the core of the upgrade epoch and the next sorted by
    validator index, not in rank order. The larger validator at the highest
    index tops the ranking but comes last in the core.
    """
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    largest = count - 1
    set_balance(spec, state, largest, 64)
    register_xmss_pubkeys(spec, state)
    epoch = spec.get_current_epoch(state)

    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    core = get_core(post_spec, post_state, epoch)
    ranked = sorted(core, key=lambda index: post_spec.get_core_rank(post_state, epoch, index))
    assert ranked[0] == largest
    assert core[-1] == largest
    assert core == sorted(set(core))
    assert get_core(post_spec, post_state, epoch + 1) == core


FIRST_CORE_CONFIG = {
    **fork_epochs_at_genesis(HEZE),
    "CORE_SIZE": 32,
    "ORBIT_SIZE": 8,
    "IZAR_FORK_EPOCH": 4,
}


def run_first_core_test(spec, phases, state, mix_epoch):
    """
    Upgrade with two seats of the first core drawn from ten validators with the
    same balance, and check that the RANDAO mix of ``mix_epoch`` alone decides
    the draw.
    """
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    for _ in range(4):
        next_epoch(spec, state)
    post_spec = phases[IZAR]
    epoch = spec.get_current_epoch(state)
    assert epoch == post_spec.config.IZAR_FORK_EPOCH
    larger = range(30)
    tied = range(30, 40)
    for index in range(count):
        if index in larger:
            eth = 2048
        elif index in tied:
            eth = 1968
        else:
            eth = 1967
        set_balance(spec, state, index, eth)
    register_xmss_pubkeys(spec, state)
    # Give each epoch its own mix
    for mix_index in range(epoch + 1):
        state.randao_mixes[mix_index] = bytes([mix_index + 1]) * 32
    pre_state = state.copy()

    post_state = yield from run_fork_test(post_spec, state)

    core = get_core(post_spec, post_state, epoch)
    assert len(core) == 32
    assert set(larger) < set(core) < set(larger) | set(tied)
    for other_epoch in range(epoch + 1):
        other = pre_state.copy()
        other.randao_mixes[other_epoch] = b"\x99" * 32
        other_core = get_core(post_spec, post_spec.upgrade_to_izar(other), epoch)
        assert (other_core != core) == (other_epoch == mix_epoch)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@_with_config_overrides_emit({**FIRST_CORE_CONFIG, "INITIAL_CORE_SEED_EPOCH": 2}, emitted_fork=IZAR)
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_first_core_seed_of_earlier_epoch(spec, phases, state):
    """
    Ties are broken with the seed of ``INITIAL_CORE_SEED_EPOCH``, from the mix
    two epochs before.
    """
    yield from run_first_core_test(spec, phases, state, mix_epoch=0)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@_with_config_overrides_emit({**FIRST_CORE_CONFIG, "INITIAL_CORE_SEED_EPOCH": 5}, emitted_fork=IZAR)
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_first_core_seed_with_later_epoch(spec, phases, state):
    """
    ``INITIAL_CORE_SEED_EPOCH`` is after the upgrade, so ties are broken with
    the seed of the upgrade epoch.
    """
    yield from run_first_core_test(spec, phases, state, mix_epoch=2)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@_with_config_overrides_emit(FIRST_CORE_CONFIG, emitted_fork=IZAR)
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_first_core_seed_with_unset_epoch(spec, phases, state):
    """
    Without ``INITIAL_CORE_SEED_EPOCH``, ties are broken with the seed of the upgrade epoch.
    """
    post_spec = phases[IZAR]
    assert post_spec.config.INITIAL_CORE_SEED_EPOCH == post_spec.FAR_FUTURE_EPOCH
    yield from run_first_core_test(spec, phases, state, mix_epoch=2)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_unregistered_scheduled_validator_not_in_core(spec, phases, state):
    """
    A validator that did not register and was scheduled to be activated is
    exited by the upgrade but keeps its activation epoch; it is not in the core.
    """
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    epoch = spec.get_current_epoch(state)
    activation_epoch = spec.compute_activation_exit_epoch(epoch)
    state.validators[0].activation_epoch = activation_epoch

    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    epoch = post_state.fork.epoch
    validator = post_state.validators[0]
    assert epoch < validator.activation_epoch == activation_epoch
    assert validator.exit_epoch == epoch
    assert 0 not in get_core(post_spec, post_state, post_state.fork.epoch)
    assert not is_outside_core(post_spec, post_state, 0, epoch)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_waiting_registered_validator_keeps_waiting(spec, phases, state):
    """
    A registered validator that was waiting for activation keeps waiting, as in
    EIP-8530, whether or not its eligibility epoch is finalized: it is not
    active, not in the attesting set and draws no proposals.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    register_xmss_pubkeys(spec, state, range(len(state.validators)))
    finalized_epoch = state.finalized_checkpoint.epoch
    # A registered validator has compounding withdrawal credentials
    set_credentials(spec, state, [0, 1], spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    for index, eligibility_epoch in ((0, finalized_epoch), (1, finalized_epoch + 1)):
        state.validators[index].activation_eligibility_epoch = eligibility_epoch
        state.validators[index].activation_epoch = spec.FAR_FUTURE_EPOCH

    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    epoch = post_state.fork.epoch
    for index in (0, 1):
        waiting = post_state.validators[index]
        assert waiting.activation_epoch == post_spec.FAR_FUTURE_EPOCH
        assert waiting.exit_epoch == post_spec.FAR_FUTURE_EPOCH
        assert not post_spec.is_active_validator(waiting, epoch)
        assert index not in get_core(post_spec, post_state, epoch)
        assert not is_outside_core(post_spec, post_state, index, epoch)
        assert index not in post_state.proposer_lookahead


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_epoch_before_not_rewarded_for_attesting(spec, phases, state):
    """
    The attesting set starts at the upgrade epoch, so in the upgraded state no
    validator attests in the epoch before it. Its Heze participation earns no
    attestation reward and no penalty, and does not change inactivity scores.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    register_xmss_pubkeys(spec, state, [index for index in range(count) if index % 2 == 0])
    # Full participation in the epoch before the upgrade, the previous epoch
    # at the upgrade
    all_flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        all_flags = spec.add_flag(all_flags, flag_index)
    for index in range(count):
        state.previous_epoch_participation[index] = all_flags

    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    epoch = post_state.fork.epoch
    assert len(post_spec.get_active_validator_indices(post_state, epoch - 1)) == 0
    # The rewards of the epoch before the upgrade, processed at its end
    state = post_state.copy()
    pre_balances = list(state.balances)
    pre_scores = list(state.inactivity_scores)
    post_spec.process_inactivity_updates(state)
    post_spec.process_rewards_and_penalties(state)
    assert list(state.balances) == pre_balances
    assert list(state.inactivity_scores) == pre_scores


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="sized to the minimal preset's churn")
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_carries_exit_and_consolidation_queues(spec, phases, state):
    """
    Both queues are carried: an exit or consolidation requested after the
    upgrade waits behind those still pending from before it.
    """
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    register_xmss_pubkeys(spec, state)
    far = spec.get_current_epoch(state) + 1000
    state.earliest_exit_epoch = far
    state.exit_balance_to_consume = 0
    state.earliest_consolidation_epoch = far
    state.consolidation_balance_to_consume = 0

    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    increment = post_spec.EFFECTIVE_BALANCE_INCREMENT
    assert post_state.earliest_exit_epoch == far
    assert post_spec.compute_exit_epoch_and_update_churn(post_state.copy(), increment) >= far
    assert post_state.earliest_consolidation_epoch == far
    assert (
        post_spec.compute_consolidation_epoch_and_update_churn(post_state.copy(), increment) >= far
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_consolidation_not_registered(spec, phases, state):
    """
    A consolidation pending from before the upgrade, whose source and target
    did not register, is not applied by the upgrade and does not survive it.
    """
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    source, target = 10, 20
    register_xmss_pubkeys(
        spec, state, [index for index in range(count) if index not in (source, target)]
    )
    consolidation_epoch = spec.get_current_epoch(state) + 8
    state.validators[source].exit_epoch = consolidation_epoch
    state.validators[source].withdrawable_epoch = (
        consolidation_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=source, target_index=target)
    )
    state.earliest_consolidation_epoch = consolidation_epoch
    state.consolidation_balance_to_consume = 0
    pre_balances = (state.balances[source], state.balances[target])

    post_state = yield from run_fork_test(phases[IZAR], state)

    assert len(post_state.pending_consolidations) == 0
    assert (post_state.balances[source], post_state.balances[target]) == pre_balances


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_next_epoch_keeps_core_against_larger_activation(spec, phases, state):
    """
    A validator larger than every other, which activates only at the
    next epoch, would top the next epoch's ranking. The next epoch keeps the
    upgrade epoch's core, so it enters only through the entry budget later.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    late = count - 1
    set_balance(spec, state, late, 64)
    state.validators[late].activation_epoch = epoch + 1
    register_xmss_pubkeys(spec, state)

    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    core = get_core(post_spec, post_state, epoch)
    assert late not in core
    assert get_core(post_spec, post_state, epoch + 1) == core
    assert late in post_spec.get_attesting_candidates(post_state, epoch + 1)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_unregistered_exited_validator_keeps_exit(spec, phases, state):
    """
    An unregistered validator that was withdrawable before the upgrade keeps
    its exit and withdrawable epochs. One that exited before the upgrade but is
    not yet withdrawable keeps its exit epoch, and becomes withdrawable after
    UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY. One that exits after the
    upgrade is exited at the upgrade epoch, and becomes withdrawable after the
    same delay, even if its withdrawable epoch was later.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    count = len(state.validators)
    withdrawable, exited, exiting = count - 1, count - 2, count - 3
    state.validators[withdrawable].exit_epoch = epoch - 2
    state.validators[withdrawable].withdrawable_epoch = epoch - 1
    state.validators[exited].exit_epoch = epoch - 1
    state.validators[exited].withdrawable_epoch = epoch - 1 + 256
    state.validators[exiting].exit_epoch = epoch + 4
    state.validators[exiting].withdrawable_epoch = epoch + 4 + 2**15
    register_xmss_pubkeys(spec, state, range(count - 3))

    post_state = yield from run_fork_test(phases[IZAR], state)

    delay = int(phases[IZAR].config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY)
    assert 256 < delay < 4 + 2**15
    assert post_state.validators[withdrawable].exit_epoch == epoch - 2
    assert post_state.validators[withdrawable].withdrawable_epoch == epoch - 1
    assert post_state.validators[exited].exit_epoch == epoch - 1
    assert post_state.validators[exited].withdrawable_epoch == epoch + delay
    assert post_state.validators[exiting].exit_epoch == epoch
    assert post_state.validators[exiting].withdrawable_epoch == epoch + delay


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_core_root_commits_to_core_members(spec, phases, state):
    """
    The upgrade commits the sets of the upgrade epoch and the next to their
    core members, with the registered keys and the effective balances of the
    upgraded state. The empty set of the epoch before commits to no members.
    """
    next_epoch(spec, state)
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    register_xmss_pubkeys(spec, state, range(count))
    set_balance(spec, state, 0, 40)
    epoch = spec.get_current_epoch(state)

    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    previous = post_spec.get_attesting_set(post_state, epoch - 1)
    assert len(previous.core) == 0
    assert previous.core_root == post_spec.hash_tree_root(post_spec.CoreMembers())
    for set_epoch in (epoch, epoch + 1):
        attesting_set = post_spec.get_attesting_set(post_state, set_epoch)
        members = post_spec.compute_core_members(post_state, list(attesting_set.core))
        assert attesting_set.core_root == post_spec.hash_tree_root(members)
        assert [member.validator_index for member in members] == list(attesting_set.core)
        assert members[0].effective_balance == 40 * spec.EFFECTIVE_BALANCE_INCREMENT
        for member in members:
            validator = post_state.validators[member.validator_index]
            assert member.pubkey == validator.pubkey
            assert member.slashed == validator.slashed
