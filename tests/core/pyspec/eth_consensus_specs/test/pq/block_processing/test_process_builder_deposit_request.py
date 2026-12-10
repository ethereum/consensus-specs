from eth_consensus_specs.test.context import spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import xmss_pubkeys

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
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = builder_index_of(state, request)
    assert spec.get_builder_xmss_pubkey(state, builder_index) == pubkey
    assert state.builders[builder_index].withdrawable_epoch == spec.FAR_FUTURE_EPOCH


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


@with_phases([PQ])
@spec_state_test
def test_new_builder_with_all_zero_key_is_registered(spec, state):
    """
    A new builder whose deposit names the all-zero key has no registration to
    keep, so its deposit registers that key, as for any other key.
    """
    pubkey = spec.XMSSPubkey()
    request = prepare_xmss_builder_deposit_request(spec, pubkey)
    count = len(state.builder_pq_registrations)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = builder_index_of(state, request)
    assert len(state.builder_pq_registrations) == count + 1
    assert state.builder_pq_registrations[-1] == spec.BuilderPQRegistration(
        builder_pubkey=request.pubkey, pq_data=pubkey
    )
    assert state.builders[builder_index].withdrawable_epoch == spec.FAR_FUTURE_EPOCH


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
    A builder preregistration is refused for a key that a builder registered or
    that names a builder.
    """
    builder_key = spec.get_builder_xmss_pubkey(state, 0)
    named_key = fresh_key(state)
    spec.process_builder_deposit_request(
        state, prepare_xmss_builder_deposit_request(spec, named_key)
    )
    for pubkey in (builder_key, named_key):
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
