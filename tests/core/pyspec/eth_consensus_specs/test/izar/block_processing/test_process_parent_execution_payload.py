from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.izar.attesting_set import move_outside_attesting_set
from eth_consensus_specs.test.helpers.keys import (
    builder_pubkeys,
    get_vrf_root,
    pubkeys,
    xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.withdrawals import set_parent_block_full

ADDRESS = b"\x22" * 20


def run_parent_execution_payload_processing(
    spec, state, requests, *, committed_requests=None, valid=True
):
    """
    Commit ``requests`` to a full parent and process them through the next
    block.
    """
    set_parent_block_full(spec, state)
    if committed_requests is None:
        committed_requests = requests
    state.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(
        committed_requests
    )

    block = build_empty_block_for_next_slot(spec, state)
    block.body.parent_execution_requests = requests
    spec.process_slots(state, block.slot)

    yield "pre", state
    yield "block", block

    if not valid:
        expect_assertion_error(lambda: spec.process_parent_execution_payload(state, block))
        yield "post", None
        return

    spec.process_parent_execution_payload(state, block)
    yield "post", state


def advance_to_last_pre_fork_slot(spec, state):
    """
    Advance to the last slot before the fork, so that the next block is the
    first of the fork and its parent is from before it. The test yields no
    state from before the fork, so each state it yields is of the fork that the
    config schedules at its slot.
    """
    fork_epoch = spec.config.IZAR_FORK_EPOCH
    state.fork = spec.Fork(
        previous_version=spec.config.HEZE_FORK_VERSION,
        current_version=spec.config.IZAR_FORK_VERSION,
        epoch=fork_epoch,
    )
    spec.process_slots(state, spec.compute_start_slot_at_epoch(fork_epoch) - 1)
    assert spec.compute_epoch_at_slot(state.latest_execution_payload_bid.slot) < fork_epoch


def prepare_new_validator_deposit_requests(spec, state):
    return spec.DepositRequests(
        data=[
            prepare_deposit_request(
                spec, len(state.validators), spec.MIN_ACTIVATION_BALANCE, signed=True
            )
        ]
    )


def prepare_validator_pq_registration_requests(spec, state, validator_index):
    state.validators[validator_index].execution_address = ADDRESS
    return spec.ValidatorPQRegistrationRequests(
        data=[
            spec.ValidatorPQRegistrationRequest(
                source_address=ADDRESS,
                validator_pubkey=pubkeys[validator_index],
                pq_data=b"\x33" * 80,
            )
        ]
    )


@with_izar_and_later
@spec_state_test
def test_parent_payload_legacy_deposits_refunded(spec, state):
    """
    Refund both legacy deposit types, including existing builder top-ups, if
    the prefix of the withdrawal credentials is for an execution address.
    """
    deposits = prepare_new_validator_deposit_requests(spec, state)
    prefixes = (spec.COMPOUNDING_WITHDRAWAL_PREFIX, spec.BLS_WITHDRAWAL_PREFIX, b"\x03")
    for i, prefix in enumerate(prefixes):
        deposits.append(
            prepare_deposit_request(
                spec,
                0,
                spec.MIN_DEPOSIT_AMOUNT + i,
                withdrawal_credentials=prefix + bytes(11) + ADDRESS,
            )
        )
    builder = state.builders[0].copy()
    legacy_builder = spec.LegacyBuilderDepositRequest(
        pubkey=spec.XMSS_DEPOSIT_PREFIX + builder.pubkey,
        withdrawal_credentials=spec.BUILDER_WITHDRAWAL_PREFIX + bytes(11) + ADDRESS,
        amount=spec.MIN_DEPOSIT_AMOUNT,
    )
    requests = spec.ExecutionRequests(
        deposits=deposits,
        legacy_builder_deposits=spec.LegacyBuilderDepositRequests.of(legacy_builder),
    )
    previous = list(state.builder_pending_withdrawals)
    pre_pending_validator_deposits = state.pending_validator_deposits.copy()

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert list(state.builder_pending_withdrawals) == previous + [
        spec.BuilderPendingWithdrawal(
            builder_index=spec.BUILDER_INDEX_DEPOSIT_REFUND,
            fee_recipient=d.withdrawal_credentials[12:],
            amount=d.amount,
        )
        for d in [*requests.deposits[:2], legacy_builder]
    ]
    assert state.pending_validator_deposits == pre_pending_validator_deposits
    assert state.builders[0] == builder


@with_izar_and_later
@spec_state_test
def test_parent_payload_registered_validator_keeps_key(spec, state):
    """
    A registration request from a payload after the fork for a validator that
    registered before it is ignored: the validator keeps its key.
    """
    validator_index = 0
    requests = spec.ExecutionRequests(
        validator_pq_registrations=prepare_validator_pq_registration_requests(
            spec, state, validator_index
        )
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.validators[validator_index].pubkey == xmss_pubkeys[validator_index]


@with_izar_and_later
@spec_state_test
def test_parent_payload_late_registration_ignored(spec, state):
    """
    A registration request from a payload after the fork is ignored, even for a
    validator that did not register: registration ends at the upgrade.
    """
    validator_index = 5
    move_outside_attesting_set(spec, state, validator_index, registered=False)
    key_index = len(state.validators)
    pq_data = xmss_pubkeys[key_index] + get_vrf_root(key_index)
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[
                spec.ValidatorPQRegistrationRequest(
                    source_address=ADDRESS,
                    validator_pubkey=pubkeys[validator_index],
                    pq_data=pq_data,
                )
            ]
        )
    )

    pre_pubkey = state.validators[validator_index].pubkey
    pre_eligibility = state.validators[validator_index].activation_eligibility_epoch

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.validators[validator_index].pubkey == pre_pubkey
    assert state.validators[validator_index].activation_eligibility_epoch == pre_eligibility


@with_izar_and_later
@spec_state_test
def test_parent_payload_builder_pq_registration_ignored(spec, state):
    builder_index = 0
    builder = state.builders[builder_index]
    requests = spec.ExecutionRequests(
        builder_pq_registrations=spec.BuilderPQRegistrationRequests(
            data=[
                spec.BuilderPQRegistrationRequest(
                    source_address=builder.execution_address,
                    builder_pubkey=builder_pubkeys[builder_index],
                    pq_data=b"\x33" * 40,
                )
            ]
        )
    )
    pre_pubkey = state.builders[builder_index].pubkey

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.builders[builder_index].pubkey == pre_pubkey


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_pre_fork_parent_requests(spec, state):
    """
    Refund the deposits in a full Heze parent and ignore its late registration.
    """
    advance_to_last_pre_fork_slot(spec, state)
    validator_index = 0
    legacy_builders = spec.LegacyBuilderDepositRequests.of(
        spec.LegacyBuilderDepositRequest(
            pubkey=builder_pubkeys[0],
            withdrawal_credentials=spec.BUILDER_WITHDRAWAL_PREFIX + bytes(11) + ADDRESS,
            amount=spec.MIN_DEPOSIT_AMOUNT,
        )
    )
    builders = state.builders.copy()
    requests = spec.ExecutionRequests(
        legacy_builder_deposits=legacy_builders,
        deposits=prepare_new_validator_deposit_requests(spec, state),
        validator_pq_registrations=prepare_validator_pq_registration_requests(
            spec, state, validator_index
        ),
    )
    previous = list(state.builder_pending_withdrawals)
    pre_pending_validator_deposits = state.pending_validator_deposits.copy()

    committed_requests = spec.heze.ExecutionRequests(
        builder_deposits=spec.ssz_deserialize(
            spec.heze.BuilderDepositRequests, spec.ssz_serialize(legacy_builders)
        ),
        deposits=spec.ssz_deserialize(
            spec.heze.DepositRequests, spec.ssz_serialize(requests.deposits)
        ),
        validator_pq_registrations=spec.ssz_deserialize(
            spec.heze.ValidatorPQRegistrationRequests,
            spec.ssz_serialize(requests.validator_pq_registrations),
        ),
    )
    yield from run_parent_execution_payload_processing(
        spec, state, requests, committed_requests=committed_requests
    )

    assert state.builders == builders
    assert list(state.builder_pending_withdrawals) == previous + [
        spec.BuilderPendingWithdrawal(
            builder_index=spec.BUILDER_INDEX_DEPOSIT_REFUND,
            fee_recipient=d.withdrawal_credentials[12:],
            amount=d.amount,
        )
        for d in [*requests.deposits, *requests.legacy_builder_deposits]
        if d.withdrawal_credentials[:1] != spec.BLS_WITHDRAWAL_PREFIX
    ]
    assert state.pending_validator_deposits == pre_pending_validator_deposits
    assert state.validators[validator_index].pubkey != b"\x33" * 40


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_pre_fork_parent_cannot_include_xmss_deposit(spec, state):
    advance_to_last_pre_fork_slot(spec, state)
    requests = spec.ExecutionRequests(
        validator_deposits=spec.ValidatorDepositRequests.of(
            spec.ValidatorDepositRequest(amount=spec.MIN_DEPOSIT_AMOUNT)
        )
    )
    yield from run_parent_execution_payload_processing(
        spec, state, requests, committed_requests=spec.heze.ExecutionRequests(), valid=False
    )


@with_izar_and_later
@spec_state_test
def test_parent_payload_xmss_deposits(spec, state):
    index = len(state.validators) + len(state.builders)
    validator = spec.ValidatorDepositRequest(
        pubkey=xmss_pubkeys[index],
        vrf_root=get_vrf_root(index),
        execution_address=ADDRESS,
        max_effective_balance=512 * spec.EFFECTIVE_BALANCE_INCREMENT,
        amount=spec.MIN_ACTIVATION_BALANCE,
    )
    builder = spec.BuilderDepositRequest(
        pubkey=xmss_pubkeys[index + 1],
        execution_address=ADDRESS,
        amount=spec.MIN_DEPOSIT_AMOUNT,
    )
    requests = spec.ExecutionRequests(
        deposits=prepare_new_validator_deposit_requests(spec, state),
        validator_deposits=spec.ValidatorDepositRequests.of(validator),
        builder_deposits=spec.BuilderDepositRequests.of(builder),
    )
    pending_count = len(state.pending_validator_deposits)
    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert len(state.pending_validator_deposits) == pending_count + 1
    pending = state.pending_validator_deposits[-1]
    assert pending.slot == state.slot
    assert pending.pubkey == validator.pubkey
    assert pending.vrf_root == validator.vrf_root
    assert pending.execution_address == validator.execution_address
    assert pending.max_effective_balance == validator.max_effective_balance
    assert pending.amount == validator.amount
    assert len(state.builder_pending_withdrawals) == 1
    # Check the queue representation through the same path used at epoch processing.
    copy = state.copy()
    spec.apply_pending_deposit(copy, pending)
    created = next(v for v in copy.validators if v.pubkey == validator.pubkey)
    assert created.vrf_root == validator.vrf_root
    assert created.execution_address == validator.execution_address
    assert created.max_effective_balance == validator.max_effective_balance
    assert created.effective_balance == validator.amount

    refund = state.builder_pending_withdrawals[-1]
    assert refund.builder_index == spec.BUILDER_INDEX_DEPOSIT_REFUND
    assert refund.amount == requests.deposits[0].amount
    assert refund.fee_recipient == requests.deposits[0].withdrawal_credentials[12:]

    created_builder = next(b for b in state.builders if b.pubkey == builder.pubkey)
    assert created_builder.execution_address == builder.execution_address
    assert created_builder.balance == builder.amount


@with_izar_and_later
@spec_state_test
def test_parent_payload_xmss_top_ups_preserve_registration(spec, state):
    validator = state.validators[0].copy()
    builder = state.builders[0].copy()
    balance = state.balances[0]
    amount = spec.MIN_DEPOSIT_AMOUNT
    requests = spec.ExecutionRequests(
        validator_top_ups=spec.ValidatorTopUpRequests.of(
            spec.ValidatorTopUpRequest(pubkey=validator.pubkey, amount=amount)
        ),
        builder_top_ups=spec.BuilderTopUpRequests.of(
            spec.BuilderTopUpRequest(pubkey=builder.pubkey, amount=amount)
        ),
    )
    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.builders[0].balance == builder.balance + amount
    assert state.builders[0].execution_address == builder.execution_address
    assert state.balances[0] == balance
    pending = state.pending_validator_deposits[-1]
    copy = state.copy()
    spec.apply_pending_deposit(copy, pending)
    assert copy.balances[0] == balance + amount
    assert copy.validators[0] == validator


@with_izar_and_later
@spec_state_test
def test_parent_payload_validator_deposit_and_top_up_limit(spec, state):
    requests = spec.ExecutionRequests(
        validator_deposits=spec.ValidatorDepositRequests(
            data=[spec.ValidatorDepositRequest()] * spec.MAX_VALIDATOR_DEPOSIT_REQUESTS_PER_PAYLOAD
        ),
        validator_top_ups=spec.ValidatorTopUpRequests.of(spec.ValidatorTopUpRequest()),
    )
    yield from run_parent_execution_payload_processing(spec, state, requests, valid=False)


@with_izar_and_later
@spec_state_test
def test_parent_payload_builder_deposit_and_top_up_limit(spec, state):
    requests = spec.ExecutionRequests(
        builder_deposits=spec.BuilderDepositRequests(
            data=[spec.BuilderDepositRequest()] * spec.MAX_BUILDER_DEPOSIT_REQUESTS_PER_PAYLOAD
        ),
        builder_top_ups=spec.BuilderTopUpRequests.of(spec.BuilderTopUpRequest()),
    )
    yield from run_parent_execution_payload_processing(spec, state, requests, valid=False)
