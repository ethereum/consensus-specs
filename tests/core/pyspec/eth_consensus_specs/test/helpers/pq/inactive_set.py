ADDRESS = b"\x22" * 20


def move_to_inactive_set(spec, state, index, registered=True):
    """
    Leave the validator at ``index`` as the fork leaves one that stays but does
    not sign: an execution withdrawal address, not yet active and not exiting.
    A registered one is marked to fill freed places, with its eligibility epoch
    at the fork epoch; one that did not register keeps an earlier epoch, or
    none at PQ genesis, so it is never promoted.
    """
    validator = state.validators[index]
    validator.withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    validator.activation_epoch = spec.FAR_FUTURE_EPOCH
    validator.exit_epoch = spec.FAR_FUTURE_EPOCH
    validator.withdrawable_epoch = spec.FAR_FUTURE_EPOCH
    if registered:
        validator.activation_eligibility_epoch = state.fork.epoch
    elif state.fork.epoch > spec.GENESIS_EPOCH:
        validator.activation_eligibility_epoch = state.fork.epoch - 1
    else:
        validator.activation_eligibility_epoch = spec.FAR_FUTURE_EPOCH


def set_fork_in_past(spec, state, epochs=3):
    """
    Advance ``epochs`` epochs and make the fork the epoch before the current
    one, finalized, so that validators marked at the fork can fill places.
    """
    for _ in range(epochs):
        spec.process_slots(state, state.slot + spec.SLOTS_PER_EPOCH)
    state.fork.epoch = spec.get_current_epoch(state) - 1
    assert state.fork.epoch == spec.config.PQ_FORK_EPOCH
    state.finalized_checkpoint.epoch = state.fork.epoch


def free_places(spec, state, indices):
    """
    Exit the validators at ``indices`` at the current epoch, so that their
    places in the active set are free.
    """
    current_epoch = spec.get_current_epoch(state)
    for index in indices:
        state.validators[index].exit_epoch = current_epoch
        state.validators[index].withdrawable_epoch = current_epoch + 1


def set_previous_participation(spec, state, participants):
    all_flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        all_flags = spec.add_flag(all_flags, flag_index)
    for index in range(len(state.validators)):
        state.previous_epoch_participation[index] = (
            all_flags if index in participants else spec.ParticipationFlags(0)
        )
