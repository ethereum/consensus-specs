from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.state import advance_past_shard_committee_period  # noqa: F401

ADDRESS = b"\x22" * 20


# Tests of the core that assume no registered validator outside it attests
NO_ORBIT = {"ORBIT_SIZE": 0, "CORE_SIZE_CYCLE_EPOCHS": 1}


def fixed_churn(eth):
    """
    Config for a core entry churn of ``eth`` ETH per epoch, whatever the stake:
    the churn floor, with a quotient that makes the stake's share zero.
    """
    return {
        "CORE_ENTRY_CHURN_LIMIT_QUOTIENT": 2**40,
        "MIN_PER_EPOCH_CHURN_LIMIT_ELECTRA": eth * 10**9,
    }


# A 40 ETH entrant displacing a 32 ETH validator: 40 + 2 * 32
CHURN = fixed_churn(104)
# One 32 ETH entrant into a free seat, and no displacement
SEAT_CHURN = fixed_churn(32)
# No entrant
NO_CHURN = fixed_churn(0)


def get_core(spec, state, epoch):
    """
    The core of the attesting set of ``epoch``.
    """
    return list(spec.get_attesting_set(state, epoch).core)


def outside_core(spec, state, indices):
    """
    Make the core of every attesting set held the validators not at
    ``indices``, with no orbit, and clear the entry budget. The genesis core
    holds ``CORE_SIZE`` validators picked by rank, and the tied candidates that
    have waited outside it since leave a budget behind.
    """
    core = [index for index in range(len(state.validators)) if index not in indices]
    for i, attesting_set in enumerate(state.attesting_sets):
        state.attesting_sets[i] = spec.AttestingSet(epoch=attesting_set.epoch, core=core)
    state.core_entry_balance = spec.Gwei(0)


def target_epoch(spec, state):
    return spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1


def is_outside_core(spec, state, index, epoch):
    """
    Whether the validator at ``index`` is active at ``epoch`` but not in its core.
    """
    validator = state.validators[index]
    return spec.is_active_validator(validator, epoch) and index not in get_core(spec, state, epoch)


def get_outside_core(spec, state, epoch):
    return [
        index
        for index in range(len(state.validators))
        if is_outside_core(spec, state, index, epoch)
    ]


def remove_from_attesting_sets(spec, state, index):
    """
    Take the validator at ``index`` out of every attesting set the state holds.
    """
    for i, attesting_set in enumerate(state.attesting_sets):
        state.attesting_sets[i] = spec.AttestingSet(
            epoch=attesting_set.epoch,
            core=[member for member in attesting_set.core if member != index],
            orbit=[member for member in attesting_set.orbit if member != index],
            orbit_candidate_count=attesting_set.orbit_candidate_count,
        )


def move_core_to_orbit(spec, state, indices, epoch=None):
    """
    Move ``indices`` from the core of ``epoch``, by default the current one, to
    its orbit, each of them a candidate of its own. The committees are drawn
    from the whole attesting set, so they stay as they are.
    """
    if epoch is None:
        epoch = spec.get_current_epoch(state)
    attesting_set = spec.get_attesting_set(state, epoch)
    assert set(indices) <= set(attesting_set.core)
    orbit = sorted({*attesting_set.orbit, *indices})
    state.attesting_sets[epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
        epoch=epoch,
        core=[member for member in attesting_set.core if member not in indices],
        orbit=orbit,
        orbit_candidate_count=len(orbit),
    )


def move_half_of_core_to_orbit(spec, state):
    """
    Move every other validator of the core of the current epoch to its orbit,
    and return the stake of the core, which is then half of the stake of the
    attesting set. Leave a quarter of the core of the previous epoch and three
    quarters of the core of the next one, so that the three differ in stake.
    """
    epoch = spec.get_current_epoch(state)
    assert epoch > spec.GENESIS_EPOCH
    previous_core = get_core(spec, state, epoch - 1)
    core = get_core(spec, state, epoch)
    next_core = get_core(spec, state, epoch + 1)
    assert len(core) % 4 == 0
    assert previous_core == core == next_core
    move_core_to_orbit(spec, state, set(core) - set(core[::4]), epoch - 1)
    move_core_to_orbit(spec, state, core[1::2])
    move_core_to_orbit(spec, state, core[3::4], epoch + 1)
    core_stake = sum(int(state.validators[index].effective_balance) for index in core[::2])
    assert 2 * core_stake == int(spec.get_total_active_balance(state))
    return core_stake


def move_outside_attesting_set(spec, state, index, registered=True):
    """
    Leave the validator at ``index`` as the fork leaves one that stays outside
    the core: active, with an execution withdrawal address, and in no attesting
    set the state holds. One that did not register holds a legacy key, so it
    never attests.
    """
    validator = state.validators[index]
    validator.execution_address = ADDRESS
    remove_from_attesting_sets(spec, state, index)
    if not registered:
        validator.version = spec.ETH1_VALIDATOR_VERSION
        validator.pubkey = spec.compute_legacy_xmss_pubkey(pubkeys[index])
        validator.vrf_root = spec.VRFRoot()
    epoch = spec.get_current_epoch(state)
    assert spec.is_active_validator(validator, epoch)
    assert index not in spec.get_active_validator_indices(state, epoch)


def set_fork_in_past(spec, state, epochs=3):
    """
    From genesis, advance ``epochs`` epochs and make the fork the epoch before
    the current one, finalized.
    """
    # Redraw the attesting sets from the test's config and the balances it has
    # set
    assert state.slot == spec.GENESIS_SLOT
    spec.initialize_attesting_sets(state)
    for _ in range(epochs):
        spec.process_slots(state, state.slot + spec.SLOTS_PER_EPOCH)
    state.fork.epoch = spec.get_current_epoch(state) - 1
    assert state.fork.epoch == spec.config.IZAR_FORK_EPOCH
    state.finalized_checkpoint.epoch = state.fork.epoch


def set_previous_participation(spec, state, participants):
    all_flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        all_flags = spec.add_flag(all_flags, flag_index)
    for index in range(len(state.validators)):
        state.previous_epoch_participation[index] = (
            all_flags if index in participants else spec.ParticipationFlags(0)
        )


def prepare_xmss_deposit(spec, key_index, eth):
    """Build a native Izar pending deposit for the given test key."""
    return spec.PendingValidatorDeposit(
        pubkey=xmss_pubkeys[key_index],
        vrf_root=get_vrf_root(key_index),
        execution_address=ADDRESS,
        max_effective_balance=spec.MAX_EFFECTIVE_BALANCE_IZAR,
        amount=eth * spec.EFFECTIVE_BALANCE_INCREMENT,
        slot=spec.GENESIS_SLOT,
    )
