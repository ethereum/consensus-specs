from eth_consensus_specs.test.context import (
    _with_config_overrides_emit,
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.pq.fork import (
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
@_with_config_overrides_emit({"MAX_ACTIVE_VALIDATORS": CAP}, emitted_fork=PQ)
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
    active = post_spec.get_active_validator_indices(post_state, epoch)
    assert len(active) == CAP
    # The 8 at 64 ETH, then the lowest 24 of the 28 tied at 48 ETH
    assert set(active) == set(range(count - 8, count)) | set(range(20, 44))
    inactive = post_spec.get_reserve_validator_indices(post_state, epoch)
    assert len(inactive) == count - CAP


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"MAX_ACTIVE_VALIDATORS": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_proposers_are_registered(spec, phases, state):
    """
    The upgrade draws the proposers of the upgrade epoch and the next from the
    registered validators again, active or in the reserve, so no slot goes to a
    validator that did not register and is exited at the upgrade.
    """
    count = len(state.validators)
    set_credentials(spec, state, range(count), spec.COMPOUNDING_WITHDRAWAL_PREFIX)
    # Three quarters register, so the cap leaves 16 of them in the reserve
    registered = [index for index in range(count) if index % 4 != 0]
    register_xmss_pubkeys(spec, state, registered)
    epoch = spec.get_current_epoch(state)
    # The Heze lookahead names validators that did not register
    assert any(index not in registered for index in state.proposer_lookahead)

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    assert set(post_spec.get_active_validator_indices(post_state, epoch)) == set(registered[:CAP])
    assert set(post_state.proposer_lookahead) <= set(registered)
    assert list(post_state.proposer_lookahead[: spec.SLOTS_PER_EPOCH]) == list(
        post_spec.get_beacon_proposer_indices(post_state, epoch)
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"MAX_ACTIVE_VALIDATORS": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_reserve_registered_and_unregistered(spec, phases, state):
    # A fork after genesis
    next_epoch(spec, state)
    next_epoch(spec, state)
    count = len(state.validators)
    registered = list(range(40))
    # Unregistered: 40-47 with an execution address join the reserve,
    # 48-55 with BLS credentials and 56 exiting with an address are exited
    set_credentials(spec, state, range(48), spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX)
    set_credentials(spec, state, [56], spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX)
    spec.initiate_validator_exit(state, 56)
    register_xmss_pubkeys(spec, state, registered)

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_state.fork.epoch
    active = set(post_spec.get_active_validator_indices(post_state, epoch))
    inactive = set(post_spec.get_reserve_validator_indices(post_state, epoch))
    # The lowest 32 of the equal-balance registered ones
    assert active == set(range(CAP))
    assert inactive == set(range(CAP, 48))
    for index in range(48, count):
        assert post_state.validators[index].exit_epoch == epoch
        assert index not in inactive
        assert index not in active
    # Only registered ones can fill freed seats
    for index in inactive:
        assert post_spec.is_registered_validator(post_state, index) == (index in registered)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_unregistered_scheduled_validator_has_no_seat(spec, phases, state):
    """
    A validator that did not register and was scheduled to be activated is
    exited by the upgrade but keeps its activation epoch; it holds no seat.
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
    assert not post_spec.has_seat(post_state, 0)
    assert not post_spec.is_reserve_validator(post_state, 0, epoch)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_activates_waiting_registered_validator_only_if_finalized(spec, phases, state):
    """
    A registered validator that was waiting for activation is activated by the
    upgrade only if its eligibility epoch is finalized, as an activation before
    the upgrade needs. Otherwise it keeps waiting, as an entrant does: it is not
    active, not in the reserve and draws no proposals.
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
    assert post_state.validators[0].activation_epoch == epoch
    assert post_spec.is_reserve_validator(post_state, 0, epoch)
    waiting = post_state.validators[1]
    assert waiting.activation_epoch == post_spec.FAR_FUTURE_EPOCH
    assert waiting.exit_epoch == post_spec.FAR_FUTURE_EPOCH
    assert not post_spec.is_active_validator(waiting, epoch)
    assert not post_spec.is_reserve_validator(post_state, 1, epoch)
    assert 1 not in post_state.proposer_lookahead


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"MAX_ACTIVE_VALIDATORS": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_epoch_before_not_rewarded_for_attesting(spec, phases, state):
    """
    The attesting set starts at the upgrade epoch, so in the upgraded state no
    validator attests in the epoch before it. Its Heze participation earns no
    attestation reward and no penalty, and does not change inactivity scores.
    The reserve reward for it, weighed by an empty attesting set, takes
    nothing from anyone.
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
    post_spec.process_reserve_rewards(state)
    for index in range(count):
        assert state.balances[index] >= pre_balances[index]


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"MAX_ACTIVE_VALIDATORS": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_restarts_exit_and_consolidation_queues(spec, phases, state):
    """
    Heze's exit and consolidation queues reach far into the future, but the
    upgrade exits every validator that was exiting, so the queues start again:
    an exit and a seat entry right after the upgrade are not held behind them.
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
    # The consolidation churn can be zero on the mainnet preset with few
    # validators, so the queue is checked directly
    assert post_state.earliest_consolidation_epoch == expected
    assert post_state.consolidation_balance_to_consume == (
        post_spec.get_consolidation_churn_limit(post_state)
    )
