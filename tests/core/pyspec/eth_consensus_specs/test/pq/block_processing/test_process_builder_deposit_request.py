from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys

ADDRESS = b"\x44" * 20
OTHER_ADDRESS = b"\x55" * 20


def builder_credentials(spec, address=ADDRESS):
    return spec.BUILDER_WITHDRAWAL_PREFIX + b"\x00" * 11 + address


def prepare_xmss_builder_deposit_request(spec, pubkey, address=ADDRESS):
    return spec.BuilderDepositRequest(
        pubkey=spec.XMSS_DEPOSIT_PREFIX + pubkey,
        withdrawal_credentials=builder_credentials(spec, address),
        amount=spec.MIN_DEPOSIT_AMOUNT,
        signature=spec.BLSSignature(),
    )


def fresh_key(state, offset=0):
    return xmss_pubkeys[len(state.validators) + len(state.builders) + offset]


def builder_index_of(state, request):
    return [builder.pubkey for builder in state.builders].index(request.pubkey)


def run_builder_deposit_request(spec, state, request):
    yield "pre", state
    yield "builder_deposit_request", request
    spec.process_builder_deposit_request(state, request)
    yield "post", state


@with_phases([PQ])
@spec_state_test
def test_new_builder_gets_the_key_its_deposit_names(spec, state):
    pubkey = fresh_key(state)
    assert not spec.is_registered_xmss_pubkey(state, pubkey)
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = builder_index_of(state, request)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == pubkey
    assert state.builders[builder_index].withdrawable_epoch == spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_state_test
def test_new_builder_with_a_validator_key_is_exited(spec, state):
    pubkey = spec.get_validator_xmss_pubkey(state, 0)
    assert pubkey != spec.XMSSPubkey()
    request = prepare_xmss_builder_deposit_request(spec, pubkey)
    pre_registrations = list(state.builder_pq_registrations)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = builder_index_of(state, request)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == spec.XMSSPubkey()
    assert state.builders[builder_index].withdrawable_epoch < spec.FAR_FUTURE_EPOCH
    assert list(state.builder_pq_registrations) == pre_registrations


@with_phases([PQ])
@spec_state_test
def test_new_validator_with_a_builder_key_is_exited(spec, state):
    pubkey = spec.get_builder_xmss_pubkey(state, 0)
    assert pubkey != spec.XMSSPubkey()
    assert not any(
        registration.pq_data[:36] == pubkey for registration in state.validator_pq_registrations
    )
    deposit = spec.PendingDeposit(
        pubkey=spec.XMSS_DEPOSIT_PREFIX + pubkey,
        withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
        amount=spec.MIN_ACTIVATION_BALANCE,
        signature=b"\x00" * 96,
        slot=state.slot,
    )
    index = spec.get_index_for_new_validator(state)

    yield "pre", state
    spec.apply_pending_deposit(state, deposit)
    yield "post", state

    assert spec.get_validator_xmss_pubkey(state, index) == spec.XMSSPubkey()
    assert state.validators[index].exit_epoch < spec.FAR_FUTURE_EPOCH


def preregister_and_deposit_validator(spec, state, key_index):
    pubkey = xmss_pubkeys[key_index]
    credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x22" * 20
    vrf_root = bytes(get_vrf_root(key_index))
    spec.process_validator_preregistration_request(
        state,
        spec.ValidatorPreregistrationRequest(
            pubkey=pubkey, withdrawal_credentials=credentials, vrf_root=vrf_root
        ),
    )
    spec.process_deposit_request(
        state,
        spec.DepositRequest(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + pubkey,
            withdrawal_credentials=credentials,
            amount=spec.MIN_ACTIVATION_BALANCE,
            signature=vrf_root + b"\x00" * 60,
            index=0,
        ),
    )
    # The matching deposit consumed the binding and waits in the queue
    assert spec.get_validator_preregistration(state, pubkey) is None
    return pubkey


@with_phases([PQ])
@spec_state_test
def test_builder_deposit_cannot_take_the_key_of_a_pending_validator(spec, state):
    """
    A builder deposit that copies the key of a validator whose deposit waits in
    the queue is exited, and the validator still gets its key.
    """
    pubkey = preregister_and_deposit_validator(
        spec, state, len(state.validators) + len(state.builders)
    )
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = builder_index_of(state, request)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == spec.XMSSPubkey()
    assert state.builders[builder_index].withdrawable_epoch < spec.FAR_FUTURE_EPOCH
    index = spec.get_index_for_new_validator(state)
    spec.apply_pending_deposit(state, state.pending_deposits[-1])
    assert spec.get_validator_xmss_pubkey(state, index) == pubkey


@with_phases([PQ])
@spec_state_test
def test_builder_deposit_cannot_take_a_validator_preregistered_key(spec, state):
    key_index = len(state.validators) + len(state.builders)
    pubkey = xmss_pubkeys[key_index]
    spec.process_validator_preregistration_request(
        state,
        spec.ValidatorPreregistrationRequest(
            pubkey=pubkey,
            withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
            vrf_root=bytes(get_vrf_root(key_index)),
        ),
    )
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = builder_index_of(state, request)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == spec.XMSSPubkey()
    assert spec.get_validator_preregistration(state, pubkey) is not None


@with_phases([PQ])
@spec_state_test
def test_validator_preregistration_refuses_a_builder_key(spec, state):
    pubkey = spec.get_builder_xmss_pubkey(state, 0)
    assert pubkey != spec.XMSSPubkey()
    spec.process_validator_preregistration_request(
        state,
        spec.ValidatorPreregistrationRequest(
            pubkey=pubkey,
            withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
            vrf_root=spec.VRFRoot(),
        ),
    )
    assert spec.get_validator_preregistration(state, pubkey) is None
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_returning_builder_keeps_its_key_after_index_reuse(spec, state):
    key = fresh_key(state)
    other = fresh_key(state, 1)
    request = prepare_xmss_builder_deposit_request(spec, key)
    spec.process_builder_deposit_request(state, request)
    first = builder_index_of(state, request)
    # The builder exits and is swept, and its index goes to another builder
    spec.initiate_builder_exit(state, first)
    state.builders[first].balance = 0
    state.builders[first].withdrawable_epoch = spec.get_current_epoch(state)
    spec.process_builder_deposit_request(state, prepare_xmss_builder_deposit_request(spec, other))
    assert state.builders[first].pubkey == spec.XMSS_DEPOSIT_PREFIX + other

    # The owner of the key deposits again
    yield from run_builder_deposit_request(spec, state, request)

    again = builder_index_of(state, request)
    assert again != first
    assert spec.get_builder_xmss_pubkey(state, again) == key
    assert state.builders[again].withdrawable_epoch == spec.FAR_FUTURE_EPOCH


def preregister_builder(spec, state, pubkey, address=ADDRESS):
    spec.process_builder_preregistration_request(
        state,
        spec.BuilderPreregistrationRequest(
            pubkey=pubkey, withdrawal_credentials=builder_credentials(spec, address)
        ),
    )


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_stored(spec, state):
    pubkey = fresh_key(state)
    preregister_builder(spec, state, pubkey)

    stored = spec.get_builder_preregistration(state, pubkey)
    assert stored is not None
    assert stored.withdrawal_credentials == builder_credentials(spec)
    assert stored.expiry_epoch == spec.get_current_epoch(state) + spec.PREREGISTRATION_EXPIRY_EPOCHS
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_refuses_taken_keys(spec, state):
    """
    A builder preregistration is refused for a key that a validator or builder
    registered, that a validator preregistered, or that names a builder.
    """
    validator_key = spec.get_validator_xmss_pubkey(state, 0)
    builder_key = spec.get_builder_xmss_pubkey(state, 0)
    named_key = fresh_key(state)
    spec.process_builder_deposit_request(
        state, prepare_xmss_builder_deposit_request(spec, named_key)
    )
    bound_key = fresh_key(state, 1)
    spec.process_validator_preregistration_request(
        state,
        spec.ValidatorPreregistrationRequest(
            pubkey=bound_key,
            withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
            vrf_root=spec.VRFRoot(),
        ),
    )
    for pubkey in (validator_key, builder_key, named_key, bound_key):
        preregister_builder(spec, state, pubkey)
    assert len(state.builder_preregistrations) == 0
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_builder_deposit_matching_preregistration_consumes_it(spec, state):
    pubkey = fresh_key(state)
    preregister_builder(spec, state, pubkey)
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    assert spec.get_builder_preregistration(state, pubkey) is None
    builder_index = builder_index_of(state, request)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == pubkey


@with_phases([PQ])
@spec_state_test
def test_builder_deposit_mismatching_preregistration_discarded(spec, state):
    pubkey = fresh_key(state)
    preregister_builder(spec, state, pubkey)
    request = prepare_xmss_builder_deposit_request(spec, pubkey, OTHER_ADDRESS)
    pre_builder_count = len(state.builders)

    yield from run_builder_deposit_request(spec, state, request)

    assert len(state.builders) == pre_builder_count
    assert request.pubkey not in [builder.pubkey for builder in state.builders]
    assert spec.get_builder_preregistration(state, pubkey) is not None


@with_phases([PQ])
@spec_state_test
def test_validator_preregistration_refuses_a_builder_binding(spec, state):
    pubkey = fresh_key(state)
    preregister_builder(spec, state, pubkey)
    spec.process_validator_preregistration_request(
        state,
        spec.ValidatorPreregistrationRequest(
            pubkey=pubkey,
            withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
            vrf_root=spec.VRFRoot(),
        ),
    )
    assert spec.get_validator_preregistration(state, pubkey) is None
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_expires(spec, state):
    pubkey = fresh_key(state)
    preregister_builder(spec, state, pubkey)
    expiry_epoch = spec.get_builder_preregistration(state, pubkey).expiry_epoch
    state.latest_execution_payload_bid.slot = spec.compute_start_slot_at_epoch(expiry_epoch) - 1
    spec.process_preregistration_expiry(state)
    assert spec.get_builder_preregistration(state, pubkey) is not None
    state.latest_execution_payload_bid.slot = spec.compute_start_slot_at_epoch(expiry_epoch)
    spec.process_preregistration_expiry(state)
    assert spec.get_builder_preregistration(state, pubkey) is None
    yield "post", None


@with_phases([PQ])
@spec_state_test
def test_validator_deposit_cannot_take_a_builder_preregistered_key(spec, state):
    """
    A validator deposit for a key that a builder preregistered, which only the
    key's holder can do, is not registered and is exited, and the builder's
    binding stays.
    """
    pubkey = fresh_key(state)
    preregister_builder(spec, state, pubkey)
    deposit = spec.PendingDeposit(
        pubkey=spec.XMSS_DEPOSIT_PREFIX + pubkey,
        withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + OTHER_ADDRESS,
        amount=spec.MIN_ACTIVATION_BALANCE,
        signature=b"\x00" * 96,
        slot=state.slot,
    )
    index = spec.get_index_for_new_validator(state)

    yield "pre", state
    spec.apply_pending_deposit(state, deposit)
    yield "post", state

    assert spec.get_validator_xmss_pubkey(state, index) == spec.XMSSPubkey()
    assert state.validators[index].exit_epoch < spec.FAR_FUTURE_EPOCH
    assert spec.get_builder_preregistration(state, pubkey) is not None


def queue_validator_deposit(spec, state, pubkey, credentials):
    spec.process_deposit_request(
        state,
        spec.DepositRequest(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + pubkey,
            withdrawal_credentials=credentials,
            amount=spec.MIN_DEPOSIT_AMOUNT,
            signature=b"\x00" * 96,
            index=0,
        ),
    )
    return state.pending_deposits[-1]


@with_phases([PQ])
@spec_state_test
def test_pending_validator_deposit_cannot_defeat_builder_binding(spec, state):
    """
    An unsigned validator deposit for a key that a builder preregistered, pending
    when the holder's matching builder deposit arrives (in the same payload, for
    example), does not stop the builder from registering the key, and its
    validator is exited without the key when it is applied.
    """
    pubkey = fresh_key(state)
    preregister_builder(spec, state, pubkey)
    deposit = queue_validator_deposit(
        spec,
        state,
        pubkey,
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + OTHER_ADDRESS,
    )
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = builder_index_of(state, request)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == pubkey
    assert state.builders[builder_index].withdrawable_epoch == spec.FAR_FUTURE_EPOCH
    assert spec.get_builder_preregistration(state, pubkey) is None
    index = spec.get_index_for_new_validator(state)
    spec.apply_pending_deposit(state, deposit)
    assert spec.get_validator_xmss_pubkey(state, index) == spec.XMSSPubkey()
    assert state.validators[index].exit_epoch < spec.FAR_FUTURE_EPOCH


@with_phases([PQ])
@spec_state_test
def test_pending_burned_validator_deposit_cannot_defeat_builder_binding(spec, state):
    """
    As above with a pending validator deposit that has 0x00 credentials, which
    is dropped when applied: the builder still registers the key.
    """
    pubkey = fresh_key(state)
    preregister_builder(spec, state, pubkey)
    deposit = queue_validator_deposit(
        spec, state, pubkey, spec.BLS_WITHDRAWAL_PREFIX + b"\x00" * 11 + OTHER_ADDRESS
    )
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = builder_index_of(state, request)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == pubkey
    assert state.builders[builder_index].withdrawable_epoch == spec.FAR_FUTURE_EPOCH
    validator_count = len(state.validators)
    spec.apply_pending_deposit(state, deposit)
    assert len(state.validators) == validator_count


@with_phases([PQ])
@spec_state_test
def test_returning_builder_preregisters_against_front_run(spec, state):
    """
    A builder whose index was reused after it exited can preregister its key
    again, so a deposit under its name from anyone else is discarded, and its
    own deposit gets the key and its address.
    """
    key = fresh_key(state)
    other = fresh_key(state, 1)
    request = prepare_xmss_builder_deposit_request(spec, key)
    spec.process_builder_deposit_request(state, request)
    first = builder_index_of(state, request)
    # The builder exits and is swept, and its index goes to another builder
    spec.initiate_builder_exit(state, first)
    state.builders[first].balance = 0
    state.builders[first].withdrawable_epoch = spec.get_current_epoch(state)
    spec.process_builder_deposit_request(state, prepare_xmss_builder_deposit_request(spec, other))
    assert request.pubkey not in [builder.pubkey for builder in state.builders]

    preregister_builder(spec, state, key)
    assert spec.get_builder_preregistration(state, key) is not None
    # Someone else deposits under the name first
    front_run = prepare_xmss_builder_deposit_request(spec, key, OTHER_ADDRESS)
    spec.process_builder_deposit_request(state, front_run)
    assert request.pubkey not in [builder.pubkey for builder in state.builders]

    yield from run_builder_deposit_request(spec, state, request)

    again = builder_index_of(state, request)
    assert spec.get_builder_xmss_pubkey(state, again) == key
    assert state.builders[again].execution_address == ADDRESS
    assert state.builders[again].withdrawable_epoch == spec.FAR_FUTURE_EPOCH
