from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys

ADDRESS = b"\x22" * 20


# Tests of the core that assume no registered validator outside it attests
NO_ORBIT = {"ORBIT_SIZE": 0}


def advance_past_shard_committee_period(spec, state):
    """
    Move ``state`` ``SHARD_COMMITTEE_PERIOD`` epochs ahead without epoch
    processing, as tests of exits do, and keep its attesting set: the state
    holds the set it held for its epoch for the previous, current and next
    epochs of the new one.
    """
    attesting_set = spec.get_attesting_set(state, spec.get_current_epoch(state))
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    epoch = spec.get_current_epoch(state)
    for held_epoch in (epoch - 1, epoch, epoch + 1):
        state.attesting_sets[held_epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
            epoch=held_epoch,
            core=attesting_set.core,
            orbit=attesting_set.orbit,
            orbit_candidate_count=attesting_set.orbit_candidate_count,
        )


def get_core(spec, state, epoch):
    """
    The core of the attesting set of ``epoch``.
    """
    return list(spec.get_attesting_set(state, epoch).core)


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


def move_outside_attesting_set(spec, state, index, registered=True):
    """
    Leave the validator at ``index`` as the fork leaves one that stays outside
    the core: active, with an execution withdrawal address, and in no attesting
    set the state holds. One that did not register has no registration, so it
    never attests.
    """
    validator = state.validators[index]
    validator.withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    remove_from_attesting_sets(spec, state, index)
    if not registered:
        state.validator_pq_registrations = spec.ValidatorPQRegistrations(
            data=[
                registration
                for registration in state.validator_pq_registrations
                if registration.validator_index != index
            ]
        )
    epoch = spec.get_current_epoch(state)
    assert spec.is_active_validator(validator, epoch)
    assert index not in spec.get_active_validator_indices(state, epoch)


def set_fork_in_past(spec, state, epochs=3):
    """
    Advance ``epochs`` epochs and make the fork the epoch before the current
    one, finalized.
    """
    for _ in range(epochs):
        spec.process_slots(state, state.slot + spec.SLOTS_PER_EPOCH)
    state.fork.epoch = spec.get_current_epoch(state) - 1
    assert state.fork.epoch == spec.config.PQ_FORK_EPOCH
    state.finalized_checkpoint.epoch = state.fork.epoch


def set_previous_participation(spec, state, participants):
    all_flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        all_flags = spec.add_flag(all_flags, flag_index)
    for index in range(len(state.validators)):
        state.previous_epoch_participation[index] = (
            all_flags if index in participants else spec.ParticipationFlags(0)
        )


def prepare_xmss_deposit(spec, key_index, eth, compounding=True):
    """
    A pending deposit for a new validator named by ``XMSS_DEPOSIT_PREFIX`` and
    the XMSS public key at ``key_index``, with its VRF root in the first 32
    bytes of the signature field.
    """
    prefix = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX if compounding else spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX
    )
    return spec.PendingDeposit(
        pubkey=spec.BLSPubkey(spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[key_index]),
        withdrawal_credentials=prefix + b"\x00" * 11 + ADDRESS,
        amount=eth * spec.EFFECTIVE_BALANCE_INCREMENT,
        signature=spec.BLSSignature(get_vrf_root(key_index) + b"\x00" * 60),
        slot=spec.GENESIS_SLOT,
    )
