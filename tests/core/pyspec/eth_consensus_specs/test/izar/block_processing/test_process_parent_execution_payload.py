from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.izar.attesting_set import exit_unregistered_validator
from eth_consensus_specs.test.helpers.keys import (
    builder_pubkeys,
    get_vrf_root,
    pubkeys,
    xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.withdrawals import set_parent_block_full

ADDRESS = b"\x22" * 20


def run_parent_execution_payload_processing(spec, state, requests):
    """
    Commit ``requests`` to a full parent and process them through the next
    block.
    """
    set_parent_block_full(spec, state)
    state.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(requests)

    block = build_empty_block_for_next_slot(spec, state)
    block.body.parent_execution_requests = requests
    spec.process_slots(state, block.slot)

    yield "pre", state
    yield "block", block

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


def prepare_builder_deposit_requests(spec, state, pubkey):
    execution_address = state.builders[0].execution_address
    prefix = spec.heze.BUILDER_WITHDRAWAL_PREFIX
    return spec.BuilderDepositRequests(
        data=[
            spec.BuilderDepositRequest(
                pubkey=pubkey,
                withdrawal_credentials=prefix + b"\x00" * 11 + execution_address,
                amount=spec.MIN_DEPOSIT_AMOUNT,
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
def test_parent_payload_deposits_ignored(spec, state):
    """
    The deposit and builder deposit requests of a payload after the fork are
    ignored: no deposit is queued, and no builder is created or topped up.
    """
    builder_pubkey = spec.XMSS_DEPOSIT_PREFIX + state.builders[0].pubkey
    requests = spec.ExecutionRequests(
        deposits=prepare_new_validator_deposit_requests(spec, state),
        builder_deposits=prepare_builder_deposit_requests(spec, state, builder_pubkey),
    )
    pre_pending_deposits = state.pending_deposits.copy()
    pre_builders = state.builders.copy()

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.pending_deposits == pre_pending_deposits
    assert state.builders == pre_builders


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
def test_parent_payload_registration_stored(spec, state):
    """
    A registration request from a payload after the fork, for a validator that
    the upgrade exited for having no registration, is stored until it is
    finalized.
    """
    validator_index = 5
    exit_unregistered_validator(spec, state, validator_index)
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

    pre_validator = state.validators[validator_index].copy()

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert len(state.pending_validator_pq_registrations) == 1
    registration = state.pending_validator_pq_registrations[0]
    assert registration.validator_index == validator_index
    assert registration.pubkey == xmss_pubkeys[key_index]
    assert registration.vrf_root == get_vrf_root(key_index)
    assert state.validators[validator_index] == pre_validator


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
    Neither the deposit nor the registration requests of a full parent from
    before the fork are processed: no deposit is queued, no builder is created,
    and the keys are those of the upgraded state.
    """
    advance_to_last_pre_fork_slot(spec, state)
    validator_index = 0
    requests = spec.ExecutionRequests(
        deposits=prepare_new_validator_deposit_requests(spec, state),
        builder_deposits=prepare_builder_deposit_requests(spec, state, builder_pubkeys[0]),
        validator_pq_registrations=prepare_validator_pq_registration_requests(
            spec, state, validator_index
        ),
    )
    pre_pending_deposits = state.pending_deposits.copy()
    pre_builders = state.builders.copy()

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.pending_deposits == pre_pending_deposits
    assert state.builders == pre_builders
    assert state.validators[validator_index].pubkey != b"\x33" * 40
