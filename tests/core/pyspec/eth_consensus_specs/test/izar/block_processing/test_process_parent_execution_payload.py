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


def prepare_bls_named_deposit_requests(spec, state):
    return spec.DepositRequests(
        data=[
            spec.DepositRequest(
                pubkey=pubkeys[len(state.validators)],
                withdrawal_credentials=spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + bytes(11) + ADDRESS,
                amount=spec.MIN_ACTIVATION_BALANCE,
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
def test_parent_payload_legacy_deposits_ignored(spec, state):
    """
    Both legacy deposit types are ignored, including existing builder top-ups.
    """
    deposits = prepare_new_validator_deposit_requests(spec, state)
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
    pre_pending_deposits = state.pending_deposits.copy()
    pre_pending_validator_deposits = state.pending_validator_deposits.copy()

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.pending_deposits == pre_pending_deposits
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
    Legacy deposit requests of a full Heze parent are refunded, since they were
    sent before the fork. Its registration requests are ignored.
    """
    advance_to_last_pre_fork_slot(spec, state)
    validator_index = 0
    legacy_builder = spec.LegacyBuilderDepositRequest(
        pubkey=builder_pubkeys[0],
        withdrawal_credentials=spec.BUILDER_WITHDRAWAL_PREFIX + bytes(11) + ADDRESS,
        amount=spec.MIN_DEPOSIT_AMOUNT,
    )
    legacy_builders = spec.LegacyBuilderDepositRequests.of(legacy_builder)
    builders = state.builders.copy()
    requests = spec.ExecutionRequests(
        legacy_builder_deposits=legacy_builders,
        deposits=prepare_bls_named_deposit_requests(spec, state),
        validator_pq_registrations=prepare_validator_pq_registration_requests(
            spec, state, validator_index
        ),
    )
    pre_pending_deposits = state.pending_deposits.copy()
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

    assert state.pending_validator_deposits == pre_pending_validator_deposits
    assert state.validators[validator_index].pubkey != b"\x33" * 40

    # The builder deposit does not top up the builder that had its BLS public
    # key. It creates a builder that is exited at once.
    epoch = spec.get_current_epoch(state)
    assert len(state.builders) == len(builders) + 1
    assert list(state.builders)[: len(builders)] == list(builders)
    refund_builder = state.builders[len(builders)]
    assert refund_builder.pubkey == spec.compute_deposit_pubkey(
        legacy_builder.pubkey, legacy_builder.withdrawal_credentials
    )
    assert refund_builder.execution_address == ADDRESS
    assert refund_builder.balance == legacy_builder.amount
    assert (
        refund_builder.withdrawable_epoch == epoch + spec.config.MIN_BUILDER_WITHDRAWABILITY_DELAY
    )

    # The validator deposit joins the legacy queue with its BLS public key
    deposit = requests.deposits[0]
    assert len(state.pending_deposits) == len(pre_pending_deposits) + 1
    pending = state.pending_deposits[-1]
    assert pending.pubkey == deposit.pubkey
    assert pending.withdrawal_credentials == deposit.withdrawal_credentials
    assert pending.amount == deposit.amount
    assert pending.slot == state.slot
    # Check the refund through the same path used at epoch processing.
    copy = state.copy()
    spec.apply_pending_deposit(copy, pending)
    assert len(copy.validators) == len(state.validators) + 1
    refund_validator = copy.validators[len(state.validators)]
    assert refund_validator.pubkey == spec.compute_deposit_pubkey(
        deposit.pubkey, deposit.withdrawal_credentials
    )
    assert refund_validator.execution_address == deposit.withdrawal_credentials[12:]
    assert refund_validator.exit_epoch == epoch
    assert copy.balances[len(state.validators)] == deposit.amount


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_pre_fork_parent_xmss_named_legacy_deposits_ignored(spec, state):
    """
    Legacy deposit requests of a full Heze parent that name an XMSS public key
    are invalid before the fork and are ignored.
    """
    advance_to_last_pre_fork_slot(spec, state)
    deposits = prepare_new_validator_deposit_requests(spec, state)
    assert not spec.is_legacy_pubkey(deposits[0].pubkey)
    legacy_builders = spec.LegacyBuilderDepositRequests.of(
        spec.LegacyBuilderDepositRequest(
            pubkey=spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[len(state.validators) + 1],
            withdrawal_credentials=spec.BUILDER_WITHDRAWAL_PREFIX + bytes(11) + ADDRESS,
            amount=spec.MIN_DEPOSIT_AMOUNT,
        )
    )
    requests = spec.ExecutionRequests(deposits=deposits, legacy_builder_deposits=legacy_builders)
    builders = state.builders.copy()
    pre_pending_deposits = state.pending_deposits.copy()

    committed_requests = spec.heze.ExecutionRequests(
        builder_deposits=spec.ssz_deserialize(
            spec.heze.BuilderDepositRequests, spec.ssz_serialize(legacy_builders)
        ),
        deposits=spec.ssz_deserialize(spec.heze.DepositRequests, spec.ssz_serialize(deposits)),
    )
    yield from run_parent_execution_payload_processing(
        spec, state, requests, committed_requests=committed_requests
    )

    assert state.builders == builders
    assert state.pending_deposits == pre_pending_deposits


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
    assert len(state.pending_deposits) == 0
    # Check the queue representation through the same path used at epoch processing.
    copy = state.copy()
    spec.apply_pending_validator_deposit(copy, pending)
    created = next(v for v in copy.validators if v.pubkey == validator.pubkey)
    assert created.vrf_root == validator.vrf_root
    assert created.execution_address == validator.execution_address
    assert created.max_effective_balance == validator.max_effective_balance
    assert created.effective_balance == validator.amount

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
        validator_deposits=spec.ValidatorDepositRequests.of(
            spec.ValidatorDepositRequest(pubkey=validator.pubkey, amount=amount)
        ),
        builder_deposits=spec.BuilderDepositRequests.of(
            spec.BuilderDepositRequest(pubkey=builder.pubkey, amount=amount)
        ),
    )
    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.builders[0].balance == builder.balance + amount
    assert state.builders[0].execution_address == builder.execution_address
    assert state.balances[0] == balance
    copy = state.copy()
    spec.apply_pending_validator_deposit(copy, state.pending_validator_deposits[-1])
    assert copy.balances[0] == balance + amount
    assert copy.validators[0] == validator
