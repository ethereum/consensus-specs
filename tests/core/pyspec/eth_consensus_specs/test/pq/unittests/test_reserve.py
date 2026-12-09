from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.pq.fork import register_xmss_pubkeys, run_fork_test
from eth_consensus_specs.test.helpers.pq.reserve import (
    get_attester_activation_epoch,
    get_attester_exit_epoch,
    move_to_reserve,
    set_attester_record,
)
from eth_consensus_specs.test.helpers.state import next_epoch

ADDRESS = b"\x22" * 20


def run_seat_pass(spec, state):
    """
    The steps of the epoch processing that update the seats.
    """
    spec.prune_attester_records(state)
    spec.process_seat_updates(state)
    spec.exit_unseated_entrants(state)


def set_previous_participation(spec, state, participants):
    all_flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        all_flags = spec.add_flag(all_flags, flag_index)
    for index in range(len(state.validators)):
        state.previous_epoch_participation[index] = (
            all_flags if index in participants else spec.ParticipationFlags(0)
        )


def expected_flag_credits(spec, state, index, participants, inactive):
    """
    Each flag's reward for an active validator of ``index``'s balance that has
    it, computed from the effective balances: Altair's formula, with the base
    reward over active and inactive stake and only active voters counted.
    """
    epoch = spec.get_current_epoch(state)
    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    active = list(spec.get_active_validator_indices(state, epoch))
    total_active = sum(int(state.validators[other].effective_balance) for other in active)
    total_inactive = sum(int(state.validators[other].effective_balance) for other in inactive)
    per_increment = (
        increment
        * int(spec.BASE_REWARD_FACTOR)
        // spec.integer_squareroot(total_active + total_inactive)
    )
    base_reward = int(state.validators[index].effective_balance) // increment * per_increment
    participating = sum(
        int(state.validators[other].effective_balance) for other in participants if other in active
    )
    return [
        base_reward
        * int(weight)
        * (participating // increment)
        // (total_active // increment * int(spec.WEIGHT_DENOMINATOR))
        for weight in spec.PARTICIPATION_FLAG_WEIGHTS
    ]


def process_rewards(spec, state):
    balances = [int(balance) for balance in state.balances]
    spec.process_rewards_and_penalties(state)
    spec.process_reserve_rewards(state)
    return [int(state.balances[index]) - balances[index] for index in range(len(balances))]


@with_phases([PQ])
@spec_state_test
def test_reserve_paid_nine_tenths_of_attester_credit(spec, state):
    inactive = [1, 2]
    for index in inactive:
        move_to_reserve(spec, state, index, registered=False)
    next_epoch(spec, state)
    active = spec.get_active_validator_indices(state, spec.get_previous_epoch(state))
    # Three quarters of the active validators attested, including validator 3
    participants = set(active[: 3 * len(active) // 4])
    assert 3 in participants
    set_previous_participation(spec, state, participants)

    credits = expected_flag_credits(spec, state, 1, participants, inactive)
    reward = sum(credits)
    deltas = process_rewards(spec, state)

    quotient = int(spec.config.RESERVE_REWARD_QUOTIENT)
    for index in inactive:
        assert deltas[index] == reward - reward // quotient > 0
    # An active validator of the same balance that attested gets the full credit
    assert state.validators[3].effective_balance == state.validators[1].effective_balance
    assert deltas[3] == reward > deltas[1]


@with_phases([PQ])
@spec_state_test
def test_reserve_stake_counts_in_base_reward(spec, state):
    move_to_reserve(spec, state, 1, registered=False)
    total = int(spec.get_total_active_balance(state)) + int(state.validators[1].effective_balance)
    assert spec.get_total_reserve_balance(state) == state.validators[1].effective_balance
    assert spec.get_base_reward_per_increment(state) == (
        spec.EFFECTIVE_BALANCE_INCREMENT * spec.BASE_REWARD_FACTOR // spec.integer_squareroot(total)
    )


@with_phases([PQ])
@spec_state_test
def test_reserve_unpaid_and_unscored_in_leak(spec, state):
    inactive = [1, 2]
    for index in inactive:
        move_to_reserve(spec, state, index, registered=False)
    for _ in range(int(spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY) + 2):
        next_epoch(spec, state)
    assert spec.is_in_inactivity_leak(state)
    set_previous_participation(spec, state, set())
    spec.process_inactivity_updates(state)
    deltas = process_rewards(spec, state)

    for index in inactive:
        assert deltas[index] == 0
        assert state.inactivity_scores[index] == 0
    # Active validators that missed every flag pay penalties
    assert deltas[0] < 0


@with_phases([PQ])
@spec_state_test
def test_reserve_unpaid_in_genesis_epoch(spec, state):
    move_to_reserve(spec, state, 1, registered=False)
    assert spec.get_current_epoch(state) == spec.GENESIS_EPOCH
    set_previous_participation(spec, state, set(range(len(state.validators))))
    for index in range(len(state.validators)):
        state.current_epoch_participation[index] = state.previous_epoch_participation[index]
    pre_balance = int(state.balances[1])

    spec.process_reserve_rewards(state)

    assert int(state.balances[1]) == pre_balance


@with_phases([PQ])
@spec_state_test
def test_reserve_slashable(spec, state):
    move_to_reserve(spec, state, 1, registered=False)
    epoch = spec.get_current_epoch(state)
    assert spec.is_reserve_validator(state, 1, epoch)
    assert spec.is_slashable_validator(state.validators[1], epoch)


def withdrawal_request(spec, state, index, amount, source_address=ADDRESS):
    return spec.WithdrawalRequest(
        source_address=source_address,
        validator_pubkey=state.validators[index].pubkey,
        amount=amount,
    )


@with_phases([PQ])
@spec_state_test
def test_reserve_full_exit(spec, state):
    move_to_reserve(spec, state, 1, registered=False)
    current_epoch = spec.get_current_epoch(state)
    pre_reserve_balance = spec.get_total_reserve_balance(state)
    pre_earliest_exit_epoch = state.earliest_exit_epoch
    pre_exit_balance_to_consume = state.exit_balance_to_consume
    # Old enough to exit, as before the fork
    for _ in range(int(spec.config.SHARD_COMMITTEE_PERIOD)):
        state.slot += spec.SLOTS_PER_EPOCH
    current_epoch = spec.get_current_epoch(state)

    # A request from another address changes nothing
    spec.process_withdrawal_request(
        state,
        withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT, b"\x33" * 20),
    )
    assert state.validators[1].exit_epoch == spec.FAR_FUTURE_EPOCH

    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT)
    )

    validator = state.validators[1]
    # It exits through exit churn, as an attesting validator does, and stays
    # slashable for the usual delay, for what it proposed
    exit_epoch = spec.compute_activation_exit_epoch(current_epoch)
    assert validator.exit_epoch == exit_epoch
    assert (
        validator.withdrawable_epoch == exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert (state.earliest_exit_epoch, state.exit_balance_to_consume) != (
        pre_earliest_exit_epoch,
        pre_exit_balance_to_consume,
    )
    # In the reserve, and paid, until its exit epoch
    assert spec.get_total_reserve_balance(state) == pre_reserve_balance
    assert spec.is_reserve_validator(state, 1, exit_epoch - 1)
    assert not spec.is_reserve_validator(state, 1, exit_epoch)
    assert spec.is_slashable_validator(validator, exit_epoch)


@with_phases([PQ])
@spec_state_test
def test_attesting_validator_exit_consumes_churn(spec, state):
    for _ in range(int(spec.config.SHARD_COMMITTEE_PERIOD)):
        state.slot += spec.SLOTS_PER_EPOCH
    state.validators[1].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    pre_exit_balance_to_consume = state.exit_balance_to_consume
    pre_earliest_exit_epoch = state.earliest_exit_epoch

    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT)
    )

    assert state.validators[1].exit_epoch < spec.FAR_FUTURE_EPOCH
    assert (
        state.earliest_exit_epoch != pre_earliest_exit_epoch
        or state.exit_balance_to_consume != pre_exit_balance_to_consume
    )


@with_phases([PQ])
@spec_state_test
def test_validators_exited_without_being_active_not_in_reserve(spec, state):
    # Two epochs in, so that an epoch before the exits exists
    next_epoch(spec, state)
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    # Pending at the fork without a registration: the fork exits it with the
    # unregistered delay
    pending = state.validators[1]
    pending.activation_epoch = spec.FAR_FUTURE_EPOCH
    pending.exit_epoch = current_epoch
    pending.withdrawable_epoch = (
        current_epoch + spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    # Created by a deposit after the fork: exited at the next registry update
    index = len(state.validators)
    state.pending_deposits.append(
        prepare_pending_deposit(
            spec,
            index,
            spec.MIN_ACTIVATION_BALANCE,
            withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
            signed=True,
        )
    )
    spec.process_pending_deposits(state)
    run_seat_pass(spec, state)
    for validator in (state.validators[1], state.validators[index]):
        assert validator.exit_epoch == current_epoch
    for i in (1, index):
        for epoch in (current_epoch - 1, current_epoch, current_epoch + 1):
            assert not spec.is_reserve_validator(state, i, epoch)

    # Neither is paid for the epoch before its exit
    set_previous_participation(spec, state, set(range(len(state.validators))))
    pre_balances = [int(balance) for balance in state.balances]
    spec.process_reserve_rewards(state)
    for i in (1, index):
        assert int(state.balances[i]) == pre_balances[i]


@with_phases([PQ])
@spec_state_test
def test_reserve_deposit_applied_with_churn(spec, state):
    move_to_reserve(spec, state, 1, registered=False)
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=state.validators[1].pubkey,
            withdrawal_credentials=state.validators[1].withdrawal_credentials,
            amount=amount,
            signature=spec.Bytes96(),
            slot=spec.GENESIS_SLOT,
        )
    )
    pre_balance = state.balances[1]
    pre_available = state.deposit_balance_to_consume + spec.get_activation_churn_limit(state)

    spec.process_pending_deposits(state)

    assert state.balances[1] == pre_balance + amount
    assert len(state.pending_deposits) == 0
    assert state.deposit_balance_to_consume == 0
    assert pre_available >= amount


@with_phases([PQ])
@spec_state_test
def test_previous_epoch_votes_of_reserve_do_not_count(spec, state):
    """
    Votes of the reserve in the previous epoch count neither for justification
    nor for rewards, and the attesting validators' votes are weighed against
    the attesting set.
    """
    for _ in range(3):
        next_epoch(spec, state)
    size = len(state.validators)
    inactive = list(range(size // 2))
    staying = list(range(size // 2, size))
    for index in inactive:
        move_to_reserve(spec, state, index, registered=False)
    # The whole reserve voted, but only half of the staying set: more than
    # two thirds of the set before the fork, less than two thirds of the one
    # after it
    voters = set(inactive + staying[: len(staying) // 2])
    set_previous_participation(spec, state, voters)
    for index in range(size):
        state.current_epoch_participation[index] = spec.ParticipationFlags(0)
    pre_justified = state.current_justified_checkpoint.copy()

    spec.process_justification_and_finalization(state)

    assert state.current_justified_checkpoint == pre_justified
    assert not state.justification_bits[1]

    # The staying voters are paid half of each flag's reward: their share of
    # the staying set
    index = staying[0]
    base_reward = int(spec.get_base_reward(state, index))
    expected = sum(
        base_reward * int(weight) // 2 // int(spec.WEIGHT_DENOMINATOR)
        for weight in spec.PARTICIPATION_FLAG_WEIGHTS
    )
    deltas = process_rewards(spec, state)
    assert abs(deltas[index] - expected) <= len(spec.PARTICIPATION_FLAG_WEIGHTS)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({"MAX_ACTIVE_VALIDATORS": 6})
@with_state
def test_fork_moves_validators_beyond_cap_to_reserve(spec, phases, state):
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    registered = list(range(12))
    for index in list(range(14)):
        state.validators[index].withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    # Larger balances at higher indices, and ties at the cut
    state.validators[9].effective_balance = 64 * increment
    state.validators[7].effective_balance = 48 * increment
    state.validators[3].effective_balance = 48 * increment
    state.validators[5].effective_balance = 40 * increment
    # One scheduled to activate after the fork is not ranked
    state.validators[11].activation_epoch = spec.get_current_epoch(state) + 2
    # Validators 12 and 13 did not register: 12 has an execution withdrawal
    # address, 13 is exiting
    spec.initiate_validator_exit(state, 13)
    register_xmss_pubkeys(spec, state, registered)

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_state.fork.epoch
    # By balance, then the lowest indices of the 32 ETH ones
    signers = [9, 3, 7, 5, 0, 1]
    inactive = [2, 4, 6, 8, 10, 11, 12]
    for index in range(14):
        assert post_spec.is_reserve_validator(post_state, index, epoch) == (index in inactive)
        assert post_spec.is_attesting_validator(post_state, index, epoch) == (index in signers)
    assert post_state.validators[13].exit_epoch == epoch
    for later in range(8):
        assert set(post_spec.get_active_validator_indices(post_state, epoch + later)) <= set(
            signers
        )


def after_fork_with_reserve(spec, state, inactive):
    """
    Leave the state as some epochs after the fork, with ``inactive`` in the
    reserve since the fork, registered, and the active set full.
    """
    for _ in range(3):
        next_epoch(spec, state)
    state.fork.epoch = spec.get_current_epoch(state) - 1
    assert state.fork.epoch == spec.config.PQ_FORK_EPOCH
    for index in inactive:
        move_to_reserve(spec, state, index)
    current_epoch = spec.get_current_epoch(state)
    assert len(spec.get_active_validator_indices(state, current_epoch)) == int(
        spec.config.MAX_ACTIVE_VALIDATORS
    )


def free_places(spec, state, indices):
    current_epoch = spec.get_current_epoch(state)
    for index in indices:
        state.validators[index].exit_epoch = current_epoch
        state.validators[index].withdrawable_epoch = current_epoch + 1


def expected_consolidation_epochs(spec, state, balances):
    """
    The epochs at which consolidations of ``balances``, in order, complete,
    from the per-epoch consolidation churn of the current active set.
    """
    total = int(spec.get_total_active_balance(state))
    increment = int(spec.EFFECTIVE_BALANCE_INCREMENT)
    churn = total // int(spec.config.CONSOLIDATION_CHURN_LIMIT_QUOTIENT)
    churn -= churn % increment
    epoch = int(spec.compute_activation_exit_epoch(spec.get_current_epoch(state)))
    available = churn
    epochs = []
    for balance in balances:
        while int(balance) > available:
            epoch += 1
            available += churn
        available -= int(balance)
        epochs.append(epoch)
    return epochs


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_unregistered_inactive_validator_never_promoted(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    # 1 did not register
    move_to_reserve(spec, state, 1, registered=False)
    free_places(spec, state, [10])

    run_seat_pass(spec, state)

    # The seat goes to the next registered validator
    assert get_attester_activation_epoch(spec, state, 1) == spec.FAR_FUTURE_EPOCH
    assert spec.is_reserve_validator(state, 1, spec.get_current_epoch(state))
    assert get_attester_activation_epoch(spec, state, 2) < spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 59, "PQ_FORK_EPOCH": 2})
def test_freed_places_go_to_largest_balance_first(spec, state):
    inactive = [1, 2, 3, 4, 5]
    after_fork_with_reserve(spec, state, inactive)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    # The attesting validators hold 48 ETH, so that the two freed seats are the
    # only ones the reserve can win
    for index in spec.get_active_validator_indices(state, spec.get_current_epoch(state)):
        state.validators[index].effective_balance = 48 * increment
        state.balances[index] = 48 * increment
    for index, balance in ((1, 64), (2, 40), (3, 48), (5, 48)):
        state.validators[index].effective_balance = balance * increment
        state.balances[index] = balance * increment
        free_places(spec, state, [10, 11])
    # 1 has the largest balance; 3 and 5 tie at 48 ETH and the lower index goes
    epochs = expected_consolidation_epochs(spec, state, [64 * increment, 48 * increment])

    run_seat_pass(spec, state)

    assert get_attester_activation_epoch(spec, state, 1) == epochs[0]
    assert get_attester_activation_epoch(spec, state, 3) == epochs[1]
    for index in (2, 4, 5):
        assert get_attester_activation_epoch(spec, state, index) == spec.FAR_FUTURE_EPOCH
    # Each stays in the reserve, and is paid as such, until it attests
    current_epoch = spec.get_current_epoch(state)
    assert spec.is_reserve_validator(state, 3, current_epoch)
    assert not spec.is_reserve_validator(state, 3, epochs[1])
    assert spec.is_attesting_validator(state, 3, epochs[1])
    assert len(spec.get_active_validator_indices(state, epochs[1])) == 59
    assert state.earliest_consolidation_epoch == epochs[1]
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_freed_place_not_filled_below_activation_balance(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    # 1 fell below the activation balance
    below = spec.MIN_ACTIVATION_BALANCE - spec.EFFECTIVE_BALANCE_INCREMENT
    state.validators[1].effective_balance = below
    state.balances[1] = below
    free_places(spec, state, [10])

    run_seat_pass(spec, state)

    assert get_attester_activation_epoch(spec, state, 1) == spec.FAR_FUTURE_EPOCH
    assert get_attester_activation_epoch(spec, state, 2) < spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_scheduled_validator_takes_place(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    free_places(spec, state, [10])

    run_seat_pass(spec, state)
    assert get_attester_activation_epoch(spec, state, 1) < spec.FAR_FUTURE_EPOCH
    # Scheduled but not yet attesting, it already takes the freed seat
    run_seat_pass(spec, state)
    for index in inactive[1:]:
        assert get_attester_activation_epoch(spec, state, index) == spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_scheduled_validator_exit_consumes_churn(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    free_places(spec, state, [10])
    run_seat_pass(spec, state)
    assert spec.has_seat(state, 1)
    assert spec.is_reserve_validator(state, 1, spec.get_current_epoch(state))
    pre_exit_balance_to_consume = state.exit_balance_to_consume
    pre_earliest_exit_epoch = state.earliest_exit_epoch

    # It holds a seat, so it may attest before its exit: it exits on churn
    spec.initiate_validator_exit(state, 1)

    assert state.validators[1].exit_epoch < spec.FAR_FUTURE_EPOCH
    assert (
        state.earliest_exit_epoch != pre_earliest_exit_epoch
        or state.exit_balance_to_consume != pre_exit_balance_to_consume
    )
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_place_taken_until_exit_epoch(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    current_epoch = spec.get_current_epoch(state)
    # Exiting, but not yet exited: its seat is still taken
    state.validators[10].exit_epoch = current_epoch + 1
    state.validators[10].withdrawable_epoch = current_epoch + 2

    run_seat_pass(spec, state)
    for index in inactive:
        assert get_attester_activation_epoch(spec, state, index) == spec.FAR_FUTURE_EPOCH

    next_epoch(spec, state)
    run_seat_pass(spec, state)
    assert get_attester_activation_epoch(spec, state, 1) < spec.FAR_FUTURE_EPOCH
    for index in inactive[1:]:
        assert get_attester_activation_epoch(spec, state, index) == spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_replaced_validator_competes_again_once_its_record_is_pruned(spec, state):
    after_fork_with_reserve(spec, state, [1, 2, 3, 4])
    # 20 was replaced and hands its seat over at the next epoch, and holds the
    # most of the validators without a seat
    current_epoch = spec.get_current_epoch(state)
    set_attester_record(spec, state, 20, spec.GENESIS_EPOCH, current_epoch + 1)
    state.validators[20].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    state.balances[20] += 2 * spec.EFFECTIVE_BALANCE_INCREMENT
    assert spec.is_attesting_validator(state, 20, current_epoch)
    free_places(spec, state, [10, 11])

    run_seat_pass(spec, state)

    # Its record still attests, so it keeps it and is not a seat candidate
    assert get_attester_exit_epoch(spec, state, 20) == current_epoch + 1
    assert not spec.is_seat_candidate(state, 20)
    assert get_attester_activation_epoch(spec, state, 1) < spec.FAR_FUTURE_EPOCH

    # In the epoch after the handover its record is still kept, for the
    # committees of the epoch before the previous one
    next_epoch(spec, state)
    run_seat_pass(spec, state)
    assert get_attester_exit_epoch(spec, state, 20) == current_epoch + 1
    assert not spec.is_seat_candidate(state, 20)

    next_epoch(spec, state)
    free_places(spec, state, [12])
    run_seat_pass(spec, state)
    # Its record was pruned, and it took a seat with a new one
    indices = spec.get_attester_indices(state)
    assert len(indices) == len(set(indices))
    assert get_attester_exit_epoch(spec, state, 20) == spec.FAR_FUTURE_EPOCH
    assert get_attester_activation_epoch(spec, state, 20) > spec.get_current_epoch(state)
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2, "CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 64}
)
def test_freed_place_not_filled_without_consolidation_churn(spec, state):
    after_fork_with_reserve(spec, state, [1, 2, 3, 4])
    free_places(spec, state, [10])
    assert spec.get_consolidation_churn_limit(state) <= spec.MIN_ACTIVATION_BALANCE

    run_seat_pass(spec, state)

    assert get_attester_activation_epoch(spec, state, 1) == spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_proposers_drawn_from_registered_active_validators(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    # 2 did not register, 3 is exiting by the proposer epoch and 4 is slashed
    move_to_reserve(spec, state, 2, registered=False)
    epoch = spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1
    state.validators[3].exit_epoch = epoch
    state.validators[3].withdrawable_epoch = epoch + 1
    state.validators[4].slashed = True
    # Every attesting validator is slashed, so only 1 can propose
    for index in range(len(state.validators)):
        if index not in inactive:
            state.validators[index].slashed = True

    assert set(spec.get_beacon_proposer_indices(state, epoch)) == {1}


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_proposers_unchanged_by_seat_changes(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    epoch = spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1
    pre_proposers = spec.get_beacon_proposer_indices(state, epoch)

    # 1 is scheduled to take a seat and 10 hands it over, both at ``epoch``
    set_attester_record(spec, state, 1, epoch)
    set_attester_record(spec, state, 10, spec.GENESIS_EPOCH, epoch)
    assert spec.is_attesting_validator(state, 1, epoch)
    assert spec.is_reserve_validator(state, 10, epoch)

    assert spec.get_beacon_proposer_indices(state, epoch) == pre_proposers


@with_phases([PQ])
@spec_state_test
def test_reserve_balance_above_effective_balance_swept(spec, state):
    """
    The sweep withdraws the balance of a validator in the reserve above its
    effective balance, which does not rise, but not that of an attesting
    validator with compounding credentials below the maximum effective balance.
    """
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    move_to_reserve(spec, state, 1)
    state.validators[2].withdrawal_credentials = state.validators[1].withdrawal_credentials
    for index in (1, 2):
        state.balances[index] = state.validators[index].effective_balance + 3 * increment // 2
    spec.process_effective_balance_updates(state)
    assert state.validators[1].effective_balance == 32 * increment
    assert state.validators[2].effective_balance == 33 * increment
    state.next_withdrawal_validator_index = 1

    withdrawals, _, _ = spec.get_validators_sweep_withdrawals(state, spec.WithdrawalIndex(0), [])

    assert [(int(w.validator_index), int(w.amount)) for w in withdrawals] == [
        (1, 3 * increment // 2)
    ]


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_seat_booked_for_balance_above_frozen_effective_balance(spec, state):
    """
    A validator of the reserve whose balance is far above its frozen effective
    balance, as after a consolidation into it, is booked on consolidation churn
    for the effective balance it has once it holds a seat, not the frozen one.
    """
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    state.validators[1].effective_balance = 33 * increment
    state.balances[1] = 2048 * increment
    free_places(spec, state, [10])
    epochs = expected_consolidation_epochs(spec, state, [2048 * increment])

    run_seat_pass(spec, state)

    assert get_attester_activation_epoch(spec, state, 1) == epochs[0]
    assert state.earliest_consolidation_epoch == epochs[0]
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_prune_keeps_committees_of_previous_epoch(spec, state):
    """
    Pruning keeps the records that attested at the previous epoch, so that a
    state of the next epoch still computes the committees of the epoch before
    its previous one, which fast confirmation reads.
    """
    after_fork_with_reserve(spec, state, [1, 2, 3, 4])
    current_epoch = spec.get_current_epoch(state)
    # 20 handed its seat over at the current epoch: it attested at the previous
    set_attester_record(spec, state, 20, spec.GENESIS_EPOCH, current_epoch)
    previous_epoch = spec.get_previous_epoch(state)
    pre_indices = list(spec.get_active_validator_indices(state, previous_epoch))
    assert 20 in pre_indices

    spec.prune_attester_records(state)

    assert list(spec.get_active_validator_indices(state, previous_epoch)) == pre_indices
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_consolidation_within_reserve_raises_target_effective_balance(spec, state):
    """
    A consolidation between two validators of the reserve raises the frozen
    effective balance of the target by the stake it receives, so the sweep does
    not withdraw it again.
    """
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    for index in (1, 2):
        move_to_reserve(spec, state, index)
    current_epoch = spec.get_current_epoch(state)
    state.validators[1].exit_epoch = current_epoch
    state.validators[1].withdrawable_epoch = current_epoch
    state.pending_consolidations.append(spec.PendingConsolidation(source_index=1, target_index=2))

    spec.process_pending_consolidations(state)
    spec.process_effective_balance_updates(state)

    assert state.validators[2].effective_balance == 64 * increment
    assert state.balances[2] == 64 * increment
    state.next_withdrawal_validator_index = 2
    withdrawals, _, _ = spec.get_validators_sweep_withdrawals(state, spec.WithdrawalIndex(0), [])
    assert all(withdrawal.validator_index != 2 for withdrawal in withdrawals)


@with_phases([PQ])
@spec_state_test
def test_consolidation_into_handing_over_target_is_swept(spec, state):
    """
    A consolidation into a validator that is handing its seat over, and still
    attests, does not raise its effective balance, so the attesting stake does
    not change before the effective balance updates, and the sweep withdraws
    the stake it received.
    """
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    for index in (1, 2):
        move_to_reserve(spec, state, index)
    current_epoch = spec.get_current_epoch(state)
    set_attester_record(spec, state, 2, spec.GENESIS_EPOCH, current_epoch + 1)
    assert spec.is_attesting_validator(state, 2, current_epoch)
    assert not spec.has_seat(state, 2)
    state.validators[1].exit_epoch = current_epoch
    state.validators[1].withdrawable_epoch = current_epoch
    state.pending_consolidations.append(spec.PendingConsolidation(source_index=1, target_index=2))
    total_active_balance = spec.get_total_active_balance(state)

    spec.process_pending_consolidations(state)

    assert state.validators[2].effective_balance == 32 * increment
    assert spec.get_total_active_balance(state) == total_active_balance
    spec.process_effective_balance_updates(state)
    assert state.validators[2].effective_balance == 32 * increment
    assert state.balances[2] == 64 * increment
    state.next_withdrawal_validator_index = 2
    withdrawals, _, _ = spec.get_validators_sweep_withdrawals(state, spec.WithdrawalIndex(0), [])
    assert [withdrawal.amount for withdrawal in withdrawals if withdrawal.validator_index == 2] == [
        32 * increment
    ]
