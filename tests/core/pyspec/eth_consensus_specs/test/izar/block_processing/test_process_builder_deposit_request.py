from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.keys import builder_pubkeys, xmss_pubkeys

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
    return [builder.pubkey for builder in state.builders].index(request.pubkey[8:])


def run_builder_deposit_request(spec, state, request):
    yield "pre", state
    yield "builder_deposit_request", request
    spec.process_builder_deposit_request(state, request)
    yield "post", state


@with_izar_and_later
@spec_state_test
def test_new_builder_gets_the_key_its_deposit_names(spec, state):
    pubkey = fresh_key(state)
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = builder_index_of(state, request)
    assert state.builders[builder_index].pubkey == pubkey
    assert state.builders[builder_index].withdrawable_epoch == spec.FAR_FUTURE_EPOCH


@with_izar_and_later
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
    assert state.builders[first].pubkey == other

    # The owner of the key deposits again
    yield from run_builder_deposit_request(spec, state, request)

    again = builder_index_of(state, request)
    assert again != first
    assert state.builders[again].pubkey == key
    assert state.builders[again].withdrawable_epoch == spec.FAR_FUTURE_EPOCH


@with_izar_and_later
@spec_state_test
def test_new_builder_with_all_zero_key(spec, state):
    """
    A new builder whose deposit names the all-zero key gets that key, as for
    any other key.
    """
    pubkey = spec.XMSSPubkey()
    request = prepare_xmss_builder_deposit_request(spec, pubkey)

    yield from run_builder_deposit_request(spec, state, request)

    builder_index = builder_index_of(state, request)
    assert state.builders[builder_index].pubkey == pubkey
    assert state.builders[builder_index].withdrawable_epoch == spec.FAR_FUTURE_EPOCH


def prepare_bls_builder_deposit_request(spec, bls_pubkey, address=ADDRESS):
    return spec.BuilderDepositRequest(
        pubkey=bls_pubkey,
        withdrawal_credentials=builder_credentials(spec, address),
        amount=spec.MIN_DEPOSIT_AMOUNT,
        signature=spec.BLSSignature(),
    )


def fresh_bls_key(state, offset=0):
    return builder_pubkeys[len(state.builders) + offset]


@with_izar_and_later
@spec_state_test
def test_new_builder_deposit_ignores_signature(spec, state):
    """
    A deposit for a new builder is not checked for a signature, so one that
    does not verify still adds the builder.
    """
    pubkey = fresh_key(state)
    request = prepare_xmss_builder_deposit_request(spec, pubkey)
    request.signature = spec.BLSSignature(b"\x11" * 96)
    count = len(state.builders)

    yield from run_builder_deposit_request(spec, state, request)

    assert len(state.builders) == count + 1
    builder = state.builders[builder_index_of(state, request)]
    assert builder.pubkey == pubkey
    assert builder.balance == spec.MIN_DEPOSIT_AMOUNT
    assert builder.withdrawable_epoch == spec.FAR_FUTURE_EPOCH


@with_izar_and_later
@spec_state_test
def test_bls_named_deposit_creates_exited_builder(spec, state):
    """
    A deposit for a new builder named by a BLS public key adds a builder with
    the key derived from it and the withdrawal credentials, and exits it, as
    nobody can sign with that key.
    """
    bls_pubkey = fresh_bls_key(state)
    request = prepare_bls_builder_deposit_request(spec, bls_pubkey)
    pubkey = spec.compute_builder_deposit_pubkey(request.pubkey, request.withdrawal_credentials)
    count = len(state.builders)

    yield from run_builder_deposit_request(spec, state, request)

    assert len(state.builders) == count + 1
    builder = state.builders[count]
    assert builder.pubkey == pubkey
    assert builder.execution_address == ADDRESS
    assert builder.balance == spec.MIN_DEPOSIT_AMOUNT
    assert builder.withdrawable_epoch == (
        spec.get_current_epoch(state) + spec.config.MIN_BUILDER_WITHDRAWABILITY_DELAY
    )


@with_izar_and_later
@spec_state_test
def test_bls_named_deposit_tops_up_its_builder(spec, state):
    """
    A second deposit named by the same BLS public key, with the same withdrawal
    credentials, tops up the builder the first one added.
    """
    request = prepare_bls_builder_deposit_request(spec, fresh_bls_key(state))
    spec.process_builder_deposit_request(state, request)
    builder_index = len(state.builders) - 1
    pre_builder = state.builders[builder_index].copy()
    count = len(state.builders)

    yield from run_builder_deposit_request(spec, state, request)

    assert len(state.builders) == count
    builder = state.builders[builder_index]
    assert builder.balance == pre_builder.balance + spec.MIN_DEPOSIT_AMOUNT
    assert builder.withdrawable_epoch == pre_builder.withdrawable_epoch


@with_izar_and_later
@spec_state_test
def test_bls_named_deposit_with_other_credentials_adds_another_builder(spec, state):
    """
    A deposit named by the same BLS public key with other withdrawal
    credentials is for another key, so it adds another builder rather than
    topping up the first.
    """
    bls_pubkey = fresh_bls_key(state)
    spec.process_builder_deposit_request(
        state, prepare_bls_builder_deposit_request(spec, bls_pubkey)
    )
    first = state.builders[len(state.builders) - 1].copy()
    request = prepare_bls_builder_deposit_request(spec, bls_pubkey, address=OTHER_ADDRESS)
    count = len(state.builders)

    yield from run_builder_deposit_request(spec, state, request)

    assert len(state.builders) == count + 1
    assert state.builders[count - 1] == first
    assert state.builders[count].pubkey != first.pubkey
    assert state.builders[count].execution_address == OTHER_ADDRESS


@with_izar_and_later
@spec_state_test
def test_bls_named_deposit_for_key_taken_by_xmss_deposit_ignored(spec, state):
    """
    A deposit named by an XMSS public key, from another address, can take the
    key that a deposit named by a BLS public key and some withdrawal
    credentials derives. A later deposit named by that BLS public key, with
    those credentials, does not top up that builder, whose address is not its
    own, and is ignored.
    """
    request = prepare_bls_builder_deposit_request(spec, fresh_bls_key(state))
    pubkey = spec.compute_builder_deposit_pubkey(request.pubkey, request.withdrawal_credentials)
    spec.process_builder_deposit_request(
        state, prepare_xmss_builder_deposit_request(spec, pubkey, address=OTHER_ADDRESS)
    )
    builder_index = len(state.builders) - 1
    assert state.builders[builder_index].pubkey == pubkey
    assert state.builders[builder_index].execution_address == OTHER_ADDRESS
    pre_state = state.copy()

    yield from run_builder_deposit_request(spec, state, request)

    assert state == pre_state
