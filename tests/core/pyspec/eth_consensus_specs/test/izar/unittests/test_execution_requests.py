import pytest
from ssz.exceptions import SSZValueError

from eth_consensus_specs.test.context import (
    expect_assertion_error,
    single_phase,
    spec_test,
    with_izar_and_later,
)


@with_izar_and_later
@spec_test
@single_phase
def test_xmss_deposit_request_encoding(spec):
    key = b"\x11" * 40
    root = b"\x22" * 40
    address = b"\x33" * 20
    maximum = 512_000_000_000
    amount = 32_000_000_000
    validator = spec.ValidatorDepositRequest(
        pubkey=key,
        vrf_root=root,
        execution_address=address,
        max_effective_balance=maximum,
        amount=amount,
    )
    builder = spec.BuilderDepositRequest(pubkey=key, execution_address=address, amount=amount)
    requests = spec.ExecutionRequests(
        validator_deposits=spec.ValidatorDepositRequests.of(validator, validator),
        builder_deposits=spec.BuilderDepositRequests.of(builder),
        validator_top_ups=spec.ValidatorTopUpRequests.of(
            spec.ValidatorTopUpRequest(pubkey=key, amount=amount)
        ),
        builder_top_ups=spec.BuilderTopUpRequests.of(
            spec.BuilderTopUpRequest(pubkey=key, amount=amount)
        ),
    )
    value = amount.to_bytes(8, "little")
    validator_record = key + root + address + maximum.to_bytes(8, "little") + value
    encoded = [
        b"\x07" + validator_record * 2,
        b"\x08" + key + address + value,
        b"\x09" + key + value,
        b"\x0a" + key + value,
    ]
    assert spec.get_execution_requests_list(requests) == encoded
    assert spec.get_execution_requests(encoded) == requests
    expect_assertion_error(lambda: spec.get_execution_requests(encoded[::-1]))
    expect_assertion_error(lambda: spec.get_execution_requests(encoded[:1] * 2))

    # The two builder requests have their own fields and request types.
    legacy = spec.LegacyBuilderDepositRequest(amount=amount)
    requests.legacy_builder_deposits = spec.LegacyBuilderDepositRequests.of(legacy)
    mixed = [b"\x03" + spec.ssz_serialize(legacy), *encoded]
    assert spec.get_execution_requests_list(requests) == mixed
    assert spec.get_execution_requests(mixed) == requests


@with_izar_and_later
@spec_test
@single_phase
def test_deposit_request_bounds(spec):
    for prefix, size, limit in (
        (b"\x03", 184, spec.MAX_LEGACY_BUILDER_DEPOSIT_REQUESTS_PER_PAYLOAD),
        (b"\x07", 116, spec.MAX_VALIDATOR_DEPOSIT_REQUESTS_PER_PAYLOAD),
        (b"\x08", 68, spec.MAX_BUILDER_DEPOSIT_REQUESTS_PER_PAYLOAD),
        (b"\x09", 48, spec.MAX_VALIDATOR_DEPOSIT_REQUESTS_PER_PAYLOAD),
        (b"\x0a", 48, spec.MAX_BUILDER_DEPOSIT_REQUESTS_PER_PAYLOAD),
    ):
        record = bytes(size)
        encoded = [prefix + record * limit]
        assert spec.get_execution_requests_list(spec.get_execution_requests(encoded)) == encoded
        with pytest.raises(SSZValueError):
            spec.get_execution_requests([prefix + record[:-1]])
        with pytest.raises(SSZValueError):
            spec.get_execution_requests([prefix + record * (limit + 1)])


@with_izar_and_later
@spec_test
@single_phase
def test_xmss_deposit_max_effective_balance(spec):
    unit = spec.EFFECTIVE_BALANCE_INCREMENT
    maximum = spec.MAX_EFFECTIVE_BALANCE_IZAR
    state = spec.BeaconState()
    for requested, expected in (
        (spec.MIN_ACTIVATION_BALANCE, spec.MIN_ACTIVATION_BALANCE),
        (512 * unit + 1, 512 * unit),
        (0, maximum),
        (spec.MIN_ACTIVATION_BALANCE - 1, maximum),
        (maximum, maximum),
        (2**64 - 1, maximum),
    ):
        request = spec.ValidatorDepositRequest(max_effective_balance=requested)
        spec.process_validator_deposit_request(state, request)
        pending = state.pending_validator_deposits[-1]
        assert pending.max_effective_balance == requested
        validator = spec.get_validator_from_deposit(pending)
        assert validator.max_effective_balance == expected


@with_izar_and_later
@spec_test
@single_phase
def test_unknown_builder_top_up_does_not_create_builder(spec):
    state = spec.BeaconState()
    spec.process_builder_top_up_request(
        state, spec.BuilderTopUpRequest(amount=spec.MIN_DEPOSIT_AMOUNT)
    )
    assert len(state.builders) == 0


@with_izar_and_later
@spec_test
@single_phase
def test_pending_validator_deposits_ssz_round_trip(spec):
    state = spec.BeaconState(slot=spec.Slot(42))
    key = b"\x11" * 40
    amount = 32_000_000_000
    deposit = spec.ValidatorDepositRequest(
        pubkey=key,
        vrf_root=b"\x22" * 40,
        execution_address=b"\x33" * 20,
        max_effective_balance=spec.MIN_ACTIVATION_BALANCE,
        amount=amount,
    )
    top_up = spec.ValidatorTopUpRequest(pubkey=key, amount=amount)
    wire = [b"\x07" + spec.ssz_serialize(deposit), b"\x09" + spec.ssz_serialize(top_up)]
    decoded = spec.get_execution_requests(wire)
    spec.process_validator_deposit_request(state, decoded.validator_deposits[0])
    spec.process_validator_top_up_request(state, decoded.validator_top_ups[0])

    queue = state.pending_validator_deposits
    assert spec.ssz_deserialize(spec.PendingValidatorDeposits, spec.ssz_serialize(queue)) == queue
    assert len(queue) == 2
    for pending in queue:
        assert pending.pubkey == key
        assert pending.amount == amount
        assert pending.slot == state.slot

    spec.apply_pending_deposit(state, queue[0])
    spec.apply_pending_deposit(state, queue[1])
    assert len(state.validators) == 1
    assert state.balances[0] == 2 * amount
    assert state.validators[0].vrf_root == deposit.vrf_root
    assert state.validators[0].execution_address == deposit.execution_address
    assert state.validators[0].max_effective_balance == deposit.max_effective_balance
    assert spec.get_execution_requests_list(decoded) == wire
