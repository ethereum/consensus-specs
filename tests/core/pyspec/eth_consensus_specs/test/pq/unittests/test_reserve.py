from eth_consensus_specs.test.context import (
    expect_assertion_error,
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
from eth_consensus_specs.test.helpers.proposer_slashings import get_valid_proposer_slashing
from eth_consensus_specs.test.helpers.state import next_epoch

ADDRESS = b"\x22" * 20


def move_to_reserve(spec, state, index):
    """
    Leave the validator at ``index`` as the fork leaves a validator that stays
    but does not sign: an execution withdrawal address, and not yet active and
    not exiting.
    """
    validator = state.validators[index]
    validator.withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    validator.activation_epoch = spec.FAR_FUTURE_EPOCH
    validator.exit_epoch = spec.FAR_FUTURE_EPOCH
    validator.withdrawable_epoch = spec.FAR_FUTURE_EPOCH
    # Not marked to fill freed seats, as a validator that did not register;
    # ``after_fork_with_reserve`` marks registered ones
    validator.activation_eligibility_epoch = spec.FAR_FUTURE_EPOCH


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
    active = [
        index
        for index, validator in enumerate(state.validators)
        if validator.activation_epoch <= epoch < validator.exit_epoch
    ]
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
        move_to_reserve(spec, state, index)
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
    move_to_reserve(spec, state, 1)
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
        move_to_reserve(spec, state, index)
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
    move_to_reserve(spec, state, 1)
    assert spec.get_current_epoch(state) == spec.GENESIS_EPOCH
    set_previous_participation(spec, state, set(range(len(state.validators))))
    for index in range(len(state.validators)):
        state.current_epoch_participation[index] = state.previous_epoch_participation[index]
    pre_balance = int(state.balances[1])

    spec.process_reserve_rewards(state)

    assert int(state.balances[1]) == pre_balance


@with_phases([PQ])
@spec_state_test
def test_reserve_not_slashable_for_attestations(spec, state):
    epoch = spec.get_current_epoch(state)
    assert spec.is_slashable_validator(state.validators[1], epoch)
    move_to_reserve(spec, state, 1)
    assert not spec.is_slashable_validator(state.validators[1], epoch)
    assert not spec.is_slashable_validator(state.validators[1], epoch + 1000)


def withdrawal_request(spec, state, index, amount, source_address=ADDRESS):
    return spec.WithdrawalRequest(
        source_address=source_address,
        validator_pubkey=state.validators[index].pubkey,
        amount=amount,
    )


@with_phases([PQ])
@spec_state_test
def test_reserve_full_exit(spec, state):
    move_to_reserve(spec, state, 1)
    current_epoch = spec.get_current_epoch(state)
    pre_reserve_balance = spec.get_total_reserve_balance(state)
    pre_earliest_exit_epoch = state.earliest_exit_epoch
    pre_exit_balance_to_consume = state.exit_balance_to_consume

    # A partial request and a request from another address change nothing
    spec.process_withdrawal_request(state, withdrawal_request(spec, state, 1, 1))
    spec.process_withdrawal_request(
        state,
        withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT, b"\x33" * 20),
    )
    assert spec.is_reserve_validator(state.validators[1], current_epoch)
    assert len(state.pending_partial_withdrawals) == 0

    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT)
    )

    validator = state.validators[1]
    # It may have proposed, so it stays in the reserve, slashable, for the
    # withdrawability delay, and leaves it when it becomes withdrawable
    exit_epoch = current_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    assert validator.exit_epoch == exit_epoch
    assert validator.withdrawable_epoch == exit_epoch
    assert spec.get_total_reserve_balance(state) == pre_reserve_balance
    assert spec.is_reserve_validator(validator, exit_epoch - 1)
    assert not spec.is_fully_withdrawable_validator(validator, state.balances[1], exit_epoch - 1)
    assert not spec.is_reserve_validator(validator, exit_epoch)
    assert not spec.is_active_validator(validator, exit_epoch)
    assert spec.is_fully_withdrawable_validator(validator, state.balances[1], exit_epoch)
    # No exit churn was consumed
    assert state.earliest_exit_epoch == pre_earliest_exit_epoch
    assert state.exit_balance_to_consume == pre_exit_balance_to_consume
    # A second request changes nothing
    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT)
    )
    assert state.validators[1].exit_epoch == exit_epoch
    # It is still paid while in the reserve
    next_epoch(spec, state)
    set_previous_participation(spec, state, set(range(len(state.validators))))
    assert process_rewards(spec, state)[1] > 0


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
    # Created by a deposit after the fork: exited at once
    index = len(state.validators)
    spec.apply_pending_deposit(
        state,
        prepare_pending_deposit(
            spec,
            index,
            spec.MIN_ACTIVATION_BALANCE,
            withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
            signed=True,
            slot=state.slot,
        ),
    )
    for validator in (state.validators[1], state.validators[index]):
        assert validator.exit_epoch == current_epoch
        for epoch in (current_epoch - 1, current_epoch, current_epoch + 1):
            assert not spec.is_reserve_validator(validator, epoch)

    # Neither is paid for the epoch before its exit
    set_previous_participation(spec, state, set(range(len(state.validators))))
    pre_balances = [int(balance) for balance in state.balances]
    spec.process_reserve_rewards(state)
    for i in (1, index):
        assert int(state.balances[i]) == pre_balances[i]


@with_phases([PQ])
@spec_state_test
def test_reserve_deposit_applied_with_churn(spec, state):
    move_to_reserve(spec, state, 1)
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
    The fork makes the reserve not active in the epoch before the fork, so
    their votes in it count neither for justification nor for rewards, and the
    staying validators' votes are weighed against the staying set.
    """
    for _ in range(3):
        next_epoch(spec, state)
    size = len(state.validators)
    inactive = list(range(size // 2))
    staying = list(range(size // 2, size))
    for index in inactive:
        move_to_reserve(spec, state, index)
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
        validator = post_state.validators[index]
        assert post_spec.is_reserve_validator(validator, epoch) == (index in inactive)
        assert post_spec.is_active_validator(validator, epoch) == (index in signers)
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
        state.validators[index].activation_eligibility_epoch = state.fork.epoch
    current_epoch = spec.get_current_epoch(state)
    assert len(spec.get_active_validator_indices(state, current_epoch)) == int(
        spec.config.MAX_ACTIVE_VALIDATORS
    )


def finalize_current_epoch(spec, state):
    state.finalized_checkpoint.epoch = spec.get_current_epoch(state)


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
    total = sum(
        int(validator.effective_balance)
        for validator in state.validators
        if spec.is_active_validator(validator, spec.get_current_epoch(state))
    )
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
    # 1 did not register: the fork left its eligibility from before the fork
    state.validators[1].activation_eligibility_epoch = state.fork.epoch - 1
    finalize_current_epoch(spec, state)
    free_places(spec, state, [10])

    spec.process_registry_updates(state)

    # The seat goes to the next registered validator
    assert state.validators[1].activation_epoch == spec.FAR_FUTURE_EPOCH
    assert spec.is_reserve_validator(state.validators[1], spec.get_current_epoch(state))
    assert state.validators[2].activation_epoch < spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 59, "PQ_FORK_EPOCH": 2})
def test_freed_places_go_to_largest_balance_first(spec, state):
    inactive = [1, 2, 3, 4, 5]
    after_fork_with_reserve(spec, state, inactive)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    for index, balance in ((1, 64), (2, 40), (3, 48), (5, 48)):
        state.validators[index].effective_balance = balance * increment
        state.balances[index] = balance * increment
    finalize_current_epoch(spec, state)
    free_places(spec, state, [10, 11])
    # 1 has the largest balance; 3 and 5 tie at 48 ETH and the lower index goes
    epochs = expected_consolidation_epochs(spec, state, [64 * increment, 48 * increment])

    spec.process_registry_updates(state)

    assert state.validators[1].activation_epoch == epochs[0]
    assert state.validators[3].activation_epoch == epochs[1]
    for index in (2, 4, 5):
        assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH
    # Each stays in the reserve, and is paid as such, until it is active
    current_epoch = spec.get_current_epoch(state)
    assert spec.is_reserve_validator(state.validators[3], current_epoch)
    assert not spec.is_reserve_validator(state.validators[3], epochs[0])
    assert spec.is_active_validator(state.validators[3], epochs[0])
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
    finalize_current_epoch(spec, state)
    free_places(spec, state, [10])

    spec.process_registry_updates(state)

    assert state.validators[1].activation_epoch == spec.FAR_FUTURE_EPOCH
    assert state.validators[2].activation_epoch < spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_scheduled_validator_takes_place(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    finalize_current_epoch(spec, state)
    free_places(spec, state, [10])

    spec.process_registry_updates(state)
    assert state.validators[1].activation_epoch < spec.FAR_FUTURE_EPOCH
    # Scheduled but not yet active, it already takes the freed seat
    spec.process_registry_updates(state)
    for index in inactive[1:]:
        assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_scheduled_validator_full_exit_ignored(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    finalize_current_epoch(spec, state)
    free_places(spec, state, [10])
    spec.process_registry_updates(state)
    activation_epoch = state.validators[1].activation_epoch
    assert activation_epoch < spec.FAR_FUTURE_EPOCH
    state.finalized_checkpoint.epoch = spec.get_previous_epoch(state)
    # In the epoch before its activation, whose shuffling already includes it
    while spec.get_current_epoch(state) < activation_epoch - 1:
        next_epoch(spec, state)
    assert spec.is_reserve_validator(state.validators[1], spec.get_current_epoch(state))
    pre_validator = state.validators[1].copy()

    spec.process_withdrawal_request(
        state, withdrawal_request(spec, state, 1, spec.FULL_EXIT_REQUEST_AMOUNT)
    )

    assert state.validators[1] == pre_validator
    next_epoch(spec, state)
    assert spec.is_active_validator(state.validators[1], spec.get_current_epoch(state))
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_place_taken_until_exit_epoch(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    finalize_current_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    # Exiting, but not yet exited: its seat is still taken
    state.validators[10].exit_epoch = current_epoch + 1
    state.validators[10].withdrawable_epoch = current_epoch + 2

    spec.process_registry_updates(state)
    for index in inactive:
        assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH

    state.finalized_checkpoint.epoch = spec.get_previous_epoch(state)
    next_epoch(spec, state)
    state.finalized_checkpoint.epoch = spec.get_previous_epoch(state)
    spec.process_registry_updates(state)
    assert state.validators[1].activation_epoch < spec.FAR_FUTURE_EPOCH
    for index in inactive[1:]:
        assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_freed_places_wait_for_finalized_fork_epoch(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    # 2 exited from the reserve
    state.validators[2].exit_epoch = spec.get_current_epoch(state)
    state.validators[2].withdrawable_epoch = spec.get_current_epoch(state)
    free_places(spec, state, [10, 11, 12])
    # The fork epoch is not finalized yet
    state.finalized_checkpoint.epoch = state.fork.epoch - 1

    spec.process_registry_updates(state)
    for index in inactive:
        assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH

    state.finalized_checkpoint.epoch = state.fork.epoch
    spec.process_registry_updates(state)
    for index in (1, 3, 4):
        assert state.validators[index].activation_epoch < spec.FAR_FUTURE_EPOCH
    assert state.validators[2].activation_epoch == spec.FAR_FUTURE_EPOCH
    yield "post", state


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2, "CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 64}
)
def test_freed_place_not_filled_without_consolidation_churn(spec, state):
    after_fork_with_reserve(spec, state, [1, 2, 3, 4])
    finalize_current_epoch(spec, state)
    free_places(spec, state, [10])
    assert spec.get_consolidation_churn_limit(state) <= spec.MIN_ACTIVATION_BALANCE

    spec.process_registry_updates(state)

    assert state.validators[1].activation_epoch == spec.FAR_FUTURE_EPOCH
    yield "post", state


def remove_registration(spec, state, index):
    state.validator_pq_registrations = spec.ValidatorPQRegistrations(
        data=[
            registration
            for registration in state.validator_pq_registrations
            if registration.validator_index != index
        ]
    )


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_proposers_drawn_from_registered_reserve_not_exiting(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    # 2 did not register, 3 asked to exit and 4 was slashed as a replaced
    # validator would be
    remove_registration(spec, state, 2)
    assert spec.initiate_reserve_exit(state, 3)
    state.validators[4].slashed = True
    # Every active validator is slashed, so only 1 can propose
    for index in range(len(state.validators)):
        if index not in inactive:
            state.validators[index].slashed = True
    epoch = spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1

    assert set(spec.get_beacon_proposer_indices(state, epoch)) == {1}


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_proposers_unchanged_by_refill_and_replacement(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    epoch = spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1
    pre_proposers = spec.get_beacon_proposer_indices(state, epoch)

    # 1 is scheduled to fill a seat and 10 is replaced by it, both at ``epoch``
    state.validators[1].activation_epoch = epoch
    state.validators[10].activation_eligibility_epoch = epoch
    assert spec.is_active_validator(state.validators[1], epoch)
    assert spec.is_reserve_validator(state.validators[10], epoch)

    assert spec.get_beacon_proposer_indices(state, epoch) == pre_proposers


def signed_proposer_slashing(spec, state, index):
    return get_valid_proposer_slashing(
        spec, state, slashed_index=index, signed_1=True, signed_2=True
    )


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_reserve_proposer_slashing(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    current_epoch = spec.get_current_epoch(state)
    # 2 asked to exit: it is given no slot, but stays slashable
    assert spec.initiate_reserve_exit(state, 2)
    pre_total = spec.get_total_reserve_balance(state)

    for index in (1, 2):
        spec.process_proposer_slashing(state, signed_proposer_slashing(spec, state, index))

    for index in (1, 2):
        validator = state.validators[index]
        assert validator.slashed
        assert validator.withdrawable_epoch >= current_epoch + spec.EPOCHS_PER_SLASHINGS_VECTOR
        # It leaves the reserve at its exit epoch, so the reserve total, and
        # the base reward, do not change within the epoch
        assert current_epoch < validator.exit_epoch
        assert spec.is_reserve_validator(validator, validator.exit_epoch - 1)
        assert not spec.is_reserve_validator(validator, validator.exit_epoch)
        # It cannot be slashed again
        slashing = signed_proposer_slashing(spec, state, index)
        expect_assertion_error(lambda: spec.process_proposer_slashing(state, slashing))  # noqa: B023
    assert spec.get_total_reserve_balance(state) == pre_total
    # 2 keeps the exit epoch of its request
    assert state.validators[2].exit_epoch == (
        current_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )


@with_phases([PQ])
@spec_configured_state_test({"MAX_ACTIVE_VALIDATORS": 60, "PQ_FORK_EPOCH": 2})
def test_reserve_not_slashable_once_exited(spec, state):
    inactive = [1, 2, 3, 4]
    after_fork_with_reserve(spec, state, inactive)
    slashing = signed_proposer_slashing(spec, state, 1)
    validator = state.validators[1]
    # Exited from the reserve: no longer slashable
    validator.exit_epoch = spec.get_current_epoch(state)
    validator.withdrawable_epoch = validator.exit_epoch
    expect_assertion_error(lambda: spec.process_proposer_slashing(state, slashing))
