from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.keys import builder_pubkeys, xmss_pubkeys

OTHER_ADDRESS = b"\x55" * 20


def prepare_top_up_request(spec, pubkey):
    """
    A deposit request for ``pubkey``, with an address that belongs to no builder.
    """
    return spec.BuilderDepositRequest(
        pubkey=pubkey,
        withdrawal_credentials=spec.BUILDER_WITHDRAWAL_PREFIX + b"\x00" * 11 + OTHER_ADDRESS,
        amount=spec.MIN_DEPOSIT_AMOUNT,
        signature=spec.BLSSignature(),
    )


def run_builder_deposit_request(spec, state, request):
    yield "pre", state
    yield "builder_deposit_request", request
    spec.process_builder_deposit_request(state, request)
    yield "post", state


@with_izar_and_later
@spec_state_test
def test_xmss_named_deposit_tops_up_builder(spec, state):
    """
    A deposit that names the XMSS public key of a builder is credited to that
    builder, whatever address the deposit names.
    """
    request = prepare_top_up_request(spec, spec.XMSS_DEPOSIT_PREFIX + state.builders[1].pubkey)
    expected = state.copy()
    expected.builders[1].balance += request.amount

    yield from run_builder_deposit_request(spec, state, request)

    assert state == expected


@with_izar_and_later
@spec_state_test
def test_new_xmss_named_deposit_ignored(spec, state):
    """
    A deposit that names an XMSS public key that no builder holds adds no
    builder, even if a builder index could be reused.
    """
    state.builders[0].balance = 0
    state.builders[0].withdrawable_epoch = spec.get_current_epoch(state)
    pubkey = xmss_pubkeys[len(state.validators) + len(state.builders)]
    request = prepare_top_up_request(spec, spec.XMSS_DEPOSIT_PREFIX + pubkey)
    pre_state = state.copy()

    yield from run_builder_deposit_request(spec, state, request)

    assert state == pre_state


@with_izar_and_later
@spec_state_test
def test_new_bls_named_deposit_ignored(spec, state):
    """
    A deposit that names a BLS public key adds no builder.
    """
    request = prepare_top_up_request(spec, builder_pubkeys[len(state.builders)])
    pre_state = state.copy()

    yield from run_builder_deposit_request(spec, state, request)

    assert state == pre_state


@with_izar_and_later
@spec_state_test
def test_unregistered_builder_topped_up_under_derived_key(spec, state):
    """
    A builder that did not register an XMSS public key is topped up under the
    key that the upgrade derived for it, and not under its BLS public key.
    """
    bls_pubkey = builder_pubkeys[len(state.builders)]
    builder = state.builders[0]
    builder.pubkey = spec.compute_legacy_xmss_pubkey(bls_pubkey)
    builder.balance = 0
    builder.withdrawable_epoch = spec.get_current_epoch(state)
    pre_state = state.copy()
    spec.process_builder_deposit_request(state, prepare_top_up_request(spec, bls_pubkey))
    assert state == pre_state

    request = prepare_top_up_request(spec, spec.XMSS_DEPOSIT_PREFIX + builder.pubkey)
    yield from run_builder_deposit_request(spec, state, request)

    assert len(state.builders) == len(pre_state.builders)
    assert state.builders[0].execution_address == pre_state.builders[0].execution_address
    assert state.builders[0].balance == request.amount
    assert state.builders[0].withdrawable_epoch == (
        spec.get_current_epoch(state) + spec.config.MIN_BUILDER_WITHDRAWABILITY_DELAY
    )
