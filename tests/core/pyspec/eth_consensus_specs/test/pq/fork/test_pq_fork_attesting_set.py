from eth_consensus_specs.test.context import (
    _with_config_overrides_emit,
    spec_test,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    get_core,
    get_outside_core,
    is_outside_core,
)
from eth_consensus_specs.test.helpers.pq.fork import (
    core_tie_rank,
    PQ_FORK_TEST_META_TAGS,
    register_xmss_pubkeys,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.utils import with_meta_tags

# Minimal genesis has 64 validators, so a cap of 32 cuts the ranking
CAP = 32
ADDRESS = b"\x22" * 20


def set_credentials(spec, state, indices, prefix):
    for index in indices:
        state.validators[index].withdrawal_credentials = prefix + b"\x00" * 11 + ADDRESS


def set_balance(spec, state, index, eth):
    state.validators[index].effective_balance = eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[index] = eth * spec.EFFECTIVE_BALANCE_INCREMENT


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_rank_cut_with_ties(spec, phases, state):
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    # Larger balances at higher indices, and a tie across the cut at 48 ETH
    for index in range(count - 8, count):
        set_balance(spec, state, index, 64)
    for index in range(20, 48):
        set_balance(spec, state, index, 48)
    register_xmss_pubkeys(spec, state)

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_state.fork.epoch
    active = get_core(post_spec, post_state, epoch)
    assert len(active) == CAP
    # The 8 at 64 ETH, then the 24 of the 28 tied at 48 ETH with the lowest
    # tie-break
    tied = sorted(range(20, 48), key=lambda i: core_tie_rank(post_spec, post_state, epoch, i))
    assert set(active) == set(range(count - 8, count)) | set(tied[:24])
    inactive = get_outside_core(post_spec, post_state, epoch)
    assert len(inactive) == count - CAP


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_proposers_are_registered(spec, phases, state):
    """
    The upgrade draws the proposers of the upgrade epoch and the next from the
    registered validators again, in the attesting set or not, so no slot goes to a
    validator that did not register and is exited at the upgrade.
    """
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    # Three quarters register, so the cap leaves 16 of them outside the core
    registered = [index for index in range(count) if index % 4 != 0]
    register_xmss_pubkeys(spec, state, registered)
    epoch = spec.get_current_epoch(state)
    # The Heze lookahead names validators that did not register
    assert any(index not in registered for index in state.proposer_lookahead)

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    ranked = sorted(registered, key=lambda i: core_tie_rank(post_spec, post_state, epoch, i))
    assert set(get_core(post_spec, post_state, epoch)) == set(ranked[:CAP])
    assert set(post_state.proposer_lookahead) <= set(registered)
    assert list(post_state.proposer_lookahead[: spec.SLOTS_PER_EPOCH]) == list(
        post_spec.get_beacon_proposer_indices(post_state, epoch)
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_registered_outside_core_and_unregistered_exited(spec, phases, state):
    # A fork after genesis
    next_epoch(spec, state)
    next_epoch(spec, state)
    count = len(state.validators)
    registered = list(range(40))
    # Unregistered: 40-47 with an execution address, 48-55 with BLS
    # credentials and 56 exiting with an address are all exited, as in EIP-8530
    set_credentials(spec, state, range(48), spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX)
    set_credentials(spec, state, [56], spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX)
    spec.initiate_validator_exit(state, 56)
    register_xmss_pubkeys(spec, state, registered)

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_state.fork.epoch
    active = set(get_core(post_spec, post_state, epoch))
    inactive = set(get_outside_core(post_spec, post_state, epoch))
    # The 32 of the equal-balance registered ones with the lowest tie-break
    ranked = sorted(registered, key=lambda i: core_tie_rank(post_spec, post_state, epoch, i))
    assert active == set(ranked[:CAP])
    assert inactive == set(ranked[CAP:])
    for index in range(40, count):
        assert post_state.validators[index].exit_epoch == epoch
        assert index not in inactive
        assert index not in active
    for index in inactive:
        assert post_state.validators[index].pubkey != post_spec.XMSSPubkey()


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_unregistered_scheduled_validator_not_in_core(spec, phases, state):
    """
    A validator that did not register and was scheduled to be activated is
    exited by the upgrade but keeps its activation epoch; it is not in the core.
    """
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    epoch = spec.get_current_epoch(state)
    activation_epoch = spec.compute_activation_exit_epoch(epoch)
    state.validators[0].activation_epoch = activation_epoch

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_state.fork.epoch
    validator = post_state.validators[0]
    assert epoch < validator.activation_epoch == activation_epoch
    assert validator.exit_epoch == epoch
    assert 0 not in get_core(post_spec, post_state, post_state.fork.epoch)
    assert not is_outside_core(post_spec, post_state, 0, epoch)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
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

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_state.fork.epoch
    for index in (0, 1):
        waiting = post_state.validators[index]
        assert waiting.activation_epoch == post_spec.FAR_FUTURE_EPOCH
        assert waiting.exit_epoch == post_spec.FAR_FUTURE_EPOCH
        assert not post_spec.is_active_validator(waiting, epoch)
        assert index not in get_core(post_spec, post_state, epoch)
        assert not is_outside_core(post_spec, post_state, index, epoch)
        assert index not in post_state.proposer_lookahead


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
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

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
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


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="sized to the minimal preset's churn")
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_restarts_exit_queue_carries_consolidation_queue(spec, phases, state):
    """
    Heze's exit queue reaches far into the future, but the upgrade exits every
    validator that was exiting, so it starts again: an exit right after the
    upgrade is not held behind it. The consolidation queue is carried, so a
    consolidation requested after the upgrade is not withdrawable before one
    still pending from before it.
    """
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    register_xmss_pubkeys(spec, state)
    far = spec.get_current_epoch(state) + 1000
    state.earliest_exit_epoch = far
    state.exit_balance_to_consume = 0
    state.earliest_consolidation_epoch = far
    state.consolidation_balance_to_consume = 0

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_spec.get_current_epoch(post_state)
    expected = post_spec.compute_activation_exit_epoch(epoch)
    increment = post_spec.EFFECTIVE_BALANCE_INCREMENT
    assert post_spec.compute_exit_epoch_and_update_churn(post_state.copy(), increment) == expected
    assert post_state.earliest_consolidation_epoch == far
    assert (
        post_spec.compute_consolidation_epoch_and_update_churn(post_state.copy(), increment) >= far
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="sized to the minimal preset's churn")
@spec_test
@_with_config_overrides_emit(
    {"CORE_SIZE": CAP, "SHARD_COMMITTEE_PERIOD": 0, "MIN_VALIDATOR_WITHDRAWABILITY_DELAY": 2},
    emitted_fork=PQ,
)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_post_upgrade_consolidation_not_swept_while_queued(spec, phases, state):
    """
    A consolidation pending from before the upgrade, whose source did not
    register, stays at the head of the carried queue. A consolidation requested
    after the upgrade becomes withdrawable no earlier, so it applies in queue
    order and moves its source's balance, rather than being swept while it
    waits.
    """
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    early_source, early_target, source, target = 10, 20, 11, 21
    register_xmss_pubkeys(spec, state, [index for index in range(count) if index != early_source])
    epoch = spec.get_current_epoch(state)
    consolidation_epoch = epoch + 8
    state.validators[early_source].exit_epoch = consolidation_epoch
    state.validators[early_source].withdrawable_epoch = (
        consolidation_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=early_source, target_index=early_target)
    )
    state.earliest_consolidation_epoch = consolidation_epoch
    state.consolidation_balance_to_consume = 0

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    state = post_state
    validator = state.validators[source]
    request = post_spec.ConsolidationRequest(
        source_address=validator.withdrawal_credentials[12:],
        source_pubkey=post_spec.XMSS_DEPOSIT_PREFIX + validator.pubkey,
        target_pubkey=post_spec.XMSS_DEPOSIT_PREFIX + state.validators[target].pubkey,
    )
    post_spec.process_consolidation_request(state, request)
    assert [int(p.source_index) for p in state.pending_consolidations] == [early_source, source]
    early_withdrawable = state.validators[early_source].withdrawable_epoch
    assert state.validators[source].withdrawable_epoch >= early_withdrawable
    source_balance = int(state.validators[source].effective_balance)
    pre_target = int(state.balances[target])
    while len(state.pending_consolidations) > 0:
        next_epoch(post_spec, state)
    # The target gained the source's balance, less the epochs' penalties
    assert int(state.balances[target]) - pre_target > 9 * source_balance // 10


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_next_epoch_keeps_core_against_tied_activation(spec, phases, state):
    """
    Every validator ties, and the one that ranks first under the
    upgrade epoch's seed activates only at the next epoch. The next epoch keeps
    the upgrade epoch's core, so it does not take a seat there without the
    entry budget.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    post_spec = phases[PQ]
    late = min(
        range(len(state.validators)), key=lambda i: core_tie_rank(post_spec, state, epoch, i)
    )
    state.validators[late].activation_epoch = epoch + 1
    register_xmss_pubkeys(spec, state)

    post_state = yield from run_fork_test(post_spec, state)

    core = get_core(post_spec, post_state, epoch)
    assert late not in core
    assert get_core(post_spec, post_state, epoch + 1) == core
    assert late in post_spec.get_attesting_candidates(post_state, epoch + 1)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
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

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    core = get_core(post_spec, post_state, epoch)
    assert late not in core
    assert get_core(post_spec, post_state, epoch + 1) == core
    assert late in post_spec.get_attesting_candidates(post_state, epoch + 1)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_unregistered_exited_validator_keeps_exit(spec, phases, state):
    """
    An unregistered validator that exited before the upgrade keeps its exit
    and withdrawable epochs. One that exits after it is exited at the upgrade
    epoch, withdrawable after UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY at
    the latest.
    """
    next_epoch(spec, state)
    next_epoch(spec, state)
    epoch = spec.get_current_epoch(state)
    count = len(state.validators)
    exited, exiting = count - 1, count - 2
    state.validators[exited].exit_epoch = epoch - 1
    state.validators[exited].withdrawable_epoch = epoch - 1 + 256
    state.validators[exiting].exit_epoch = epoch + 4
    state.validators[exiting].withdrawable_epoch = epoch + 4 + 2**15
    register_xmss_pubkeys(spec, state, range(count - 2))

    post_state = yield from run_fork_test(phases[PQ], state)

    delay = int(phases[PQ].config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY)
    assert delay < 4 + 2**15
    assert post_state.validators[exited].exit_epoch == epoch - 1
    assert post_state.validators[exited].withdrawable_epoch == epoch - 1 + 256
    assert post_state.validators[exiting].exit_epoch == epoch
    assert post_state.validators[exiting].withdrawable_epoch == epoch + delay


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"CORE_SIZE": CAP, "ORBIT_SIZE": 4}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_orbits_drawn_per_epoch(spec, phases, state):
    """
    With more candidates outside the core than the orbit holds, the upgrade
    draws the orbit of the upgrade epoch and of the next each with its own
    epoch's seed.
    """
    next_epoch(spec, state)
    register_xmss_pubkeys(spec, state)

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_state.fork.epoch
    orbits = []
    for orbit_epoch in (epoch, epoch + 1):
        attesting_set = post_spec.get_attesting_set(post_state, orbit_epoch)
        core = set(attesting_set.core)
        candidates = post_spec.get_attesting_candidates(post_state, orbit_epoch)
        pool = [index for index in candidates if index not in core]
        assert len(pool) > 4
        expected = post_spec.compute_orbit(post_state, orbit_epoch, pool)
        assert list(attesting_set.orbit) == list(expected)
        orbits.append(list(attesting_set.orbit))
    assert orbits[0] != orbits[1]
