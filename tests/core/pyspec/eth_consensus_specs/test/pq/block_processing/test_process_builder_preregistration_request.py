from eth_consensus_specs.test.context import (
    MINIMAL,
    spec_state_test,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.state import next_epoch, next_slot
from eth_consensus_specs.test.pq.block_processing.test_process_builder_deposit_request import (
    ADDRESS,
    builder_credentials,
    builder_index_of,
    fresh_key,
    OTHER_ADDRESS,
    prepare_xmss_builder_deposit_request,
)
from eth_consensus_specs.test.pq.block_processing.test_process_validator_preregistration_request import (
    prepare_validator_preregistration_request,
)


def prepare_builder_preregistration_request(spec, pubkey, address=ADDRESS):
    """
    A preregistration of the XMSS public key ``pubkey`` with builder
    credentials for ``address``.
    """
    return spec.BuilderPreregistrationRequest(
        pubkey=pubkey, withdrawal_credentials=builder_credentials(spec, address)
    )


def run_builder_preregistration_request_processing(spec, state, request, valid=True):
    """
    Run ``process_builder_preregistration_request``, yielding:
      - pre-state ('pre')
      - builder_preregistration_request ('builder_preregistration_request')
      - post-state ('post').

    The function never raises. If valid is True, expect the request to be
    stored after the builder preregistrations of the pre-state, expiring
    ``PREREGISTRATION_EXPIRY_EPOCHS`` after the current epoch, and nothing else
    to change. If valid is False, expect the request to be consumed without
    changing the state.
    """
    expected_state = state.copy()
    if valid:
        expected_state.builder_preregistrations.append(
            spec.BuilderPreregistration(
                pubkey=request.pubkey,
                withdrawal_credentials=request.withdrawal_credentials,
                expiry_epoch=spec.get_current_epoch(state) + spec.PREREGISTRATION_EXPIRY_EPOCHS,
            )
        )

    yield "pre", state
    yield "builder_preregistration_request", request

    spec.process_builder_preregistration_request(state, request)

    yield "post", state

    assert state == expected_state


def fill_builder_preregistrations(spec, state, count):
    """
    Store ``count`` builder preregistrations as blocks can: each slot stores the
    requests of one payload, and none expires before the last is stored. Their
    keys are those after ``fresh_key(state)``, which is left free.
    """
    requests_per_payload = spec.MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD
    for index in range(count):
        if index % requests_per_payload == 0:
            next_slot(spec, state)
        spec.process_builder_preregistration_request(
            state, prepare_builder_preregistration_request(spec, fresh_key(state, 1 + index))
        )
    assert len(state.builder_preregistrations) == count
    next_slot(spec, state)


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_stored(spec, state):
    pubkey = fresh_key(state)
    request = prepare_builder_preregistration_request(spec, pubkey)

    yield from run_builder_preregistration_request_processing(spec, state, request)

    stored = spec.get_builder_preregistration(state, pubkey)
    assert stored is not None
    assert stored.withdrawal_credentials == builder_credentials(spec)
    assert stored.expiry_epoch == spec.get_current_epoch(state) + spec.PREREGISTRATION_EXPIRY_EPOCHS
    assert len(state.builder_preregistrations) == 1


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_refuses_builder_key(spec, state):
    """
    A builder preregistration is refused for the key of a builder in the
    registry.
    """
    request = prepare_builder_preregistration_request(spec, state.builders[0].pubkey)

    yield from run_builder_preregistration_request_processing(spec, state, request, valid=False)

    assert len(state.builder_preregistrations) == 0


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_refuses_deposited_key(spec, state):
    """
    A builder preregistration is refused for the key that a builder deposit
    named, which is the new builder's key from then on.
    """
    pubkey = fresh_key(state)
    deposit = prepare_xmss_builder_deposit_request(spec, pubkey)
    spec.process_builder_deposit_request(state, deposit)
    assert state.builders[builder_index_of(state, deposit)].pubkey == pubkey
    request = prepare_builder_preregistration_request(spec, pubkey)

    yield from run_builder_preregistration_request_processing(spec, state, request, valid=False)

    assert len(state.builder_preregistrations) == 0


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_refuses_exited_builder_key(spec, state):
    """
    A builder that initiated its exit is still in the registry, so a builder
    preregistration is refused for its key.
    """
    spec.initiate_builder_exit(state, 0)
    assert state.builders[0].withdrawable_epoch != spec.FAR_FUTURE_EPOCH
    request = prepare_builder_preregistration_request(spec, state.builders[0].pubkey)

    yield from run_builder_preregistration_request_processing(spec, state, request, valid=False)

    assert len(state.builder_preregistrations) == 0


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_expires(spec, state):
    """
    A preregistration is stored after the earlier ones and expires
    ``PREREGISTRATION_EXPIRY_EPOCHS`` after the epoch of the block that applies
    its request, which can be epochs after the payload that carried the
    request. Each preregistration is kept while the latest payload is from
    before its own expiry epoch.
    """
    earlier_pubkey = fresh_key(state, 1)
    spec.process_builder_preregistration_request(
        state, prepare_builder_preregistration_request(spec, earlier_pubkey)
    )
    earlier = spec.get_builder_preregistration(state, earlier_pubkey).copy()
    next_epoch(spec, state)
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    assert spec.compute_epoch_at_slot(state.latest_execution_payload_bid.slot) < current_epoch
    pubkey = fresh_key(state)
    request = prepare_builder_preregistration_request(spec, pubkey)

    yield from run_builder_preregistration_request_processing(spec, state, request)

    stored = spec.get_builder_preregistration(state, pubkey).copy()
    assert stored.expiry_epoch == current_epoch + spec.PREREGISTRATION_EXPIRY_EPOCHS
    assert earlier.expiry_epoch < stored.expiry_epoch
    assert list(state.builder_preregistrations) == [earlier, stored]
    # The latest payload is from the last slot before the earlier one expires
    state.latest_execution_payload_bid.slot = (
        spec.compute_start_slot_at_epoch(earlier.expiry_epoch) - 1
    )
    spec.process_preregistration_expiry(state)
    assert list(state.builder_preregistrations) == [earlier, stored]
    # The earlier one expires with its epoch, and the later one is kept until its own
    state.latest_execution_payload_bid.slot = (
        spec.compute_start_slot_at_epoch(stored.expiry_epoch) - 1
    )
    spec.process_preregistration_expiry(state)
    assert list(state.builder_preregistrations) == [stored]
    state.latest_execution_payload_bid.slot = spec.compute_start_slot_at_epoch(stored.expiry_epoch)
    spec.process_preregistration_expiry(state)
    assert list(state.builder_preregistrations) == []


@with_phases([PQ])
@with_presets([MINIMAL], reason="takes too many slots to fill the preregistrations")
@spec_state_test
def test_builder_preregistration_full(spec, state):
    """
    A builder preregistration is refused while the state holds
    ``PREREGISTRATIONS_LIMIT`` of them. The list is filled as blocks can fill
    it: each slot stores the requests of one payload, and none expires before
    the list is full.
    """
    fill_builder_preregistrations(spec, state, spec.PREREGISTRATIONS_LIMIT)
    request = prepare_builder_preregistration_request(spec, fresh_key(state))

    yield from run_builder_preregistration_request_processing(spec, state, request, valid=False)

    assert spec.get_builder_preregistration(state, request.pubkey) is None


@with_phases([PQ])
@with_presets([MINIMAL], reason="takes too many slots to fill the preregistrations")
@spec_state_test
def test_builder_preregistration_takes_last_place(spec, state):
    """
    A builder preregistration is stored while the state holds one fewer than
    ``PREREGISTRATIONS_LIMIT`` of them, and takes the last place.
    """
    fill_builder_preregistrations(spec, state, spec.PREREGISTRATIONS_LIMIT - 1)
    request = prepare_builder_preregistration_request(spec, fresh_key(state))

    yield from run_builder_preregistration_request_processing(spec, state, request)

    assert spec.get_builder_preregistration(state, request.pubkey) is not None
    assert len(state.builder_preregistrations) == spec.PREREGISTRATIONS_LIMIT


@with_phases([PQ])
@with_presets([MINIMAL], reason="fills the validator preregistrations")
@spec_state_test
def test_builder_preregistration_validator_preregistrations_full(spec, state):
    """
    ``PREREGISTRATIONS_LIMIT`` bounds the builder preregistrations and the
    validator preregistrations each on their own, so a builder preregistration
    is stored while the validator preregistrations are full. One payload can
    carry the requests that fill them.
    """
    assert spec.MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD >= spec.PREREGISTRATIONS_LIMIT
    first_key_index = len(state.validators) + len(state.builders) + 1
    for key_index in range(first_key_index, first_key_index + spec.PREREGISTRATIONS_LIMIT):
        spec.process_validator_preregistration_request(
            state, prepare_validator_preregistration_request(spec, key_index)
        )
    assert len(state.validator_preregistrations) == spec.PREREGISTRATIONS_LIMIT
    pubkey = fresh_key(state)
    assert spec.get_validator_preregistration(state, pubkey) is None
    request = prepare_builder_preregistration_request(spec, pubkey)

    yield from run_builder_preregistration_request_processing(spec, state, request)

    assert spec.get_builder_preregistration(state, pubkey) is not None
    assert len(state.validator_preregistrations) == spec.PREREGISTRATIONS_LIMIT


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_already_preregistered(spec, state):
    """
    A second preregistration of a key, an epoch later and with other
    credentials, changes neither the credentials nor the expiry of the first.
    """
    pubkey = fresh_key(state)
    spec.process_builder_preregistration_request(
        state, prepare_builder_preregistration_request(spec, pubkey)
    )
    first = spec.get_builder_preregistration(state, pubkey).copy()
    next_epoch(spec, state)
    request = prepare_builder_preregistration_request(spec, pubkey, OTHER_ADDRESS)

    yield from run_builder_preregistration_request_processing(spec, state, request, valid=False)

    assert list(state.builder_preregistrations) == [first]


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_returning_builder(spec, state):
    """
    A builder whose index was reused after it exited is no longer in the
    registry, so its key can be preregistered again. The state is that of
    ``test_returning_builder_preregisters_against_front_run``.
    """
    pubkey = fresh_key(state)
    other = fresh_key(state, 1)
    deposit = prepare_xmss_builder_deposit_request(spec, pubkey)
    spec.process_builder_deposit_request(state, deposit)
    first = builder_index_of(state, deposit)
    # The builder exits and is swept, and its index goes to another builder
    spec.initiate_builder_exit(state, first)
    state.builders[first].balance = 0
    state.builders[first].withdrawable_epoch = spec.get_current_epoch(state)
    spec.process_builder_deposit_request(state, prepare_xmss_builder_deposit_request(spec, other))
    assert state.builders[first].pubkey == other
    assert pubkey not in [builder.pubkey for builder in state.builders]
    request = prepare_builder_preregistration_request(spec, pubkey)

    yield from run_builder_preregistration_request_processing(spec, state, request)

    assert spec.get_builder_preregistration(state, pubkey) is not None


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_validator_key(spec, state):
    """
    Builder keys are checked against builders only, so the key of a validator
    can be preregistered for a builder.
    """
    pubkey = state.validators[0].pubkey
    assert pubkey not in [builder.pubkey for builder in state.builders]
    request = prepare_builder_preregistration_request(spec, pubkey)

    yield from run_builder_preregistration_request_processing(spec, state, request)

    assert spec.get_builder_preregistration(state, pubkey) is not None


@with_phases([PQ])
@spec_state_test
def test_builder_preregistration_validator_preregistered_key(spec, state):
    """
    Builder keys are checked against builders only, so a key that is
    preregistered for a validator can be preregistered for a builder.
    """
    key_index = len(state.validators) + len(state.builders)
    spec.process_validator_preregistration_request(
        state, prepare_validator_preregistration_request(spec, key_index)
    )
    pubkey = fresh_key(state)
    assert spec.get_validator_preregistration(state, pubkey) is not None
    request = prepare_builder_preregistration_request(spec, pubkey)

    yield from run_builder_preregistration_request_processing(spec, state, request)

    assert spec.get_builder_preregistration(state, pubkey) is not None
    assert spec.get_validator_preregistration(state, pubkey) is not None
