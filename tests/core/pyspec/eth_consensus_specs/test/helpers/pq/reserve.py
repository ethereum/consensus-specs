from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys

ADDRESS = b"\x22" * 20


def get_attester_activation_epoch(spec, state, index):
    """
    The attester activation epoch of the validator at ``index``, or
    ``FAR_FUTURE_EPOCH`` if it has no attester record.
    """
    if index not in spec.get_attester_indices(state):
        return spec.FAR_FUTURE_EPOCH
    return spec.get_attester_record(state, index).attester_activation_epoch


def get_attester_exit_epoch(spec, state, index):
    """
    The attester exit epoch of the validator at ``index``, or
    ``FAR_FUTURE_EPOCH`` if it has no attester record.
    """
    if index not in spec.get_attester_indices(state):
        return spec.FAR_FUTURE_EPOCH
    return spec.get_attester_record(state, index).attester_exit_epoch


def remove_attester_record(spec, state, index):
    state.attester_records = spec.AttesterRecords(
        data=[record for record in state.attester_records if record.validator_index != index]
    )


def set_attester_record(spec, state, index, activation_epoch, exit_epoch=None):
    """
    Give the validator at ``index`` an attester record with these epochs, in
    place of any it has.
    """
    remove_attester_record(spec, state, index)
    state.attester_records.append(
        spec.AttesterRecord(
            validator_index=index,
            attester_activation_epoch=activation_epoch,
            attester_exit_epoch=spec.FAR_FUTURE_EPOCH if exit_epoch is None else exit_epoch,
        )
    )


def move_to_reserve(spec, state, index, registered=True):
    """
    Leave the validator at ``index`` as the fork leaves one that stays but does
    not sign: active, with an execution withdrawal address, and without an
    attester record. One that did not register has no registration, so it never
    takes a seat.
    """
    validator = state.validators[index]
    validator.withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    remove_attester_record(spec, state, index)
    if not registered:
        state.validator_pq_registrations = spec.ValidatorPQRegistrations(
            data=[
                registration
                for registration in state.validator_pq_registrations
                if registration.validator_index != index
            ]
        )
    assert spec.is_reserve_validator(state, index, spec.get_current_epoch(state))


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


def free_places(spec, state, indices):
    """
    Exit the validators at ``indices`` at the current epoch, so that their
    seats in the attesting set are free.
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
        signature=spec.BLSSignature(get_vrf_root(key_index) + b"\x00" * 64),
        slot=spec.GENESIS_SLOT,
    )


def add_entrant(spec, state, eth, compounding=True):
    """
    Apply a deposit for a new validator named by an unregistered XMSS public
    key, which registers it as an entrant, and return its index.
    """
    index = len(state.validators)
    spec.apply_pending_deposit(state, prepare_xmss_deposit(spec, index, eth, compounding))
    validator = state.validators[index]
    assert validator.activation_eligibility_epoch == spec.FAR_FUTURE_EPOCH
    # As `process_registry_updates` sets it at the end of this epoch
    validator.activation_eligibility_epoch = spec.get_current_epoch(state) + 1
    assert validator.activation_epoch == spec.FAR_FUTURE_EPOCH
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH
    return index


def finalize_entry(spec, state, index):
    """
    Advance to the epoch after the entry epoch of the entrant at ``index``,
    and finalize its entry epoch, so that it is a seat candidate.
    """
    epoch = state.validators[index].activation_eligibility_epoch
    spec.process_slots(state, spec.compute_start_slot_at_epoch(epoch + 1))
    # Its entry was not finalized in the epochs it waited
    assert state.validators[index].activation_epoch == spec.FAR_FUTURE_EPOCH
    assert state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH
    state.finalized_checkpoint.epoch = epoch
