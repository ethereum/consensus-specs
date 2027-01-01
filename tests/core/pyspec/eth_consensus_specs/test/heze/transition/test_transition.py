from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    ForkMeta,
    get_copy_of_spec,
    spec_with_config_overrides,
    with_fork_metas,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.constants import GLOAS, HEZE
from eth_consensus_specs.test.helpers.deposits import (
    make_withdrawal_credentials,
    prepare_deposit_request,
    prepare_pending_deposit,
)
from eth_consensus_specs.test.helpers.fork_transition import (
    do_fork,
    state_transition_across_slots,
    transition_to_next_epoch_and_append_blocks,
)
from eth_consensus_specs.test.helpers.keys import pubkeys
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block
from eth_consensus_specs.test.heze.block_processing.test_process_builder_pq_registration_request import (
    prepare_builder_pq_registration_request,
)
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    prepare_validator_pq_registration_request,
)


def _transition_to_heze_after_full_payload(spec, post_spec, state, fork_epoch, pre_tag):
    """
    Build blocks up to the last pre-fork slot, whose bid commits to a deposit
    request, then upgrade the state at the fork slot. Return the pre-fork
    blocks, the post-fork state, and the pre-fork execution requests.
    """
    last_pre_fork_slot = spec.Uint64(fork_epoch) * spec.SLOTS_PER_EPOCH - 1
    blocks = [
        pre_tag(block)
        for block in state_transition_across_slots(spec, state, last_pre_fork_slot - 1)
    ]

    requests = spec.ExecutionRequests(
        deposits=spec.DepositRequests.of(
            prepare_deposit_request(
                spec, len(state.validators), spec.MIN_ACTIVATION_BALANCE, signed=True
            )
        ),
    )
    block = build_empty_block_for_next_slot(spec, state)
    bid = block.body.signed_execution_payload_bid.message
    bid.execution_requests_root = spec.hash_tree_root(requests)
    bid.block_hash = spec.Hash32(b"\x42" * 32)
    blocks.append(pre_tag(state_transition_and_sign_block(spec, state, block)))
    assert state.slot == last_pre_fork_slot

    spec.process_slots(state, state.slot + 1)
    state = post_spec.upgrade_to_heze(state)

    return blocks, state, requests


def _build_block_on_full_parent(post_spec, state, requests):
    block = build_empty_block(post_spec, state, slot=state.slot)
    block.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = requests
    return block


def _set_lenient_state_root(post_spec, state, block):
    """
    Give ``block`` the state root it has for a client that applies the requests
    of its parent without checking them.
    """
    lenient_spec = get_copy_of_spec(post_spec)
    lenient_spec.process_parent_execution_payload = lambda state, block: (
        lenient_spec.apply_parent_execution_payload(state, block.body.parent_execution_requests)
    )
    lenient_state = state.copy()
    lenient_spec.process_block(lenient_state, block)
    block.state_root = lenient_state.hash_tree_root()


@with_fork_metas([ForkMeta(pre_fork_name=GLOAS, post_fork_name=HEZE, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first Heze block can build on the full payload of the last
    Gloas block, whose bid commits to the Gloas ``ExecutionRequests`` type.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"HEZE_FORK_EPOCH": fork_epoch}
    )
    yield "pre", state

    blocks, state, pre_fork_requests = _transition_to_heze_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag
    )
    requests = post_spec.ExecutionRequests(deposits=pre_fork_requests.deposits)
    assert (
        post_spec.hash_tree_root(requests)
        != state.latest_execution_payload_bid.execution_requests_root
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    pre_pending_deposits_len = len(state.pending_deposits)
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    assert state.latest_block_hash == post_spec.Hash32(b"\x42" * 32)
    assert len(state.pending_deposits) == pre_pending_deposits_len + 1

    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=GLOAS, post_fork_name=HEZE, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_with_pq_registration(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first Heze block cannot add PQ registration requests to
    the requests of a full pre-fork parent, since its bid does not commit to
    them. The block's state root assumes the registration is allowed, so the
    registration is the only reason to reject the block.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"HEZE_FORK_EPOCH": fork_epoch}
    )
    yield "pre", state

    blocks, state, pre_fork_requests = _transition_to_heze_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag
    )
    requests = post_spec.ExecutionRequests(
        deposits=pre_fork_requests.deposits,
        validator_pq_registrations=post_spec.ValidatorPQRegistrationRequests.of(
            prepare_validator_pq_registration_request(post_spec, state, 0, b"\x33" * 80)
        ),
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    _set_lenient_state_root(post_spec, state, block)
    expect_assertion_error(lambda: post_spec.process_block(state, block))
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    yield "blocks", blocks
    yield "post", None


@with_fork_metas([ForkMeta(pre_fork_name=GLOAS, post_fork_name=HEZE, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_with_builder_pq_registration(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first Heze block cannot add builder PQ registration requests
    to the requests of a full pre-fork parent, since its bid does not commit to
    them. The block's state root assumes the registration is allowed, so the
    registration is the only reason to reject the block.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"HEZE_FORK_EPOCH": fork_epoch}
    )
    yield "pre", state

    blocks, state, pre_fork_requests = _transition_to_heze_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag
    )
    requests = post_spec.ExecutionRequests(
        deposits=pre_fork_requests.deposits,
        builder_pq_registrations=post_spec.BuilderPQRegistrationRequests.of(
            prepare_builder_pq_registration_request(post_spec, state, 0, b"\x33" * 40)
        ),
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    _set_lenient_state_root(post_spec, state, block)
    expect_assertion_error(lambda: post_spec.process_block(state, block))
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    yield "blocks", blocks
    yield "post", None


@with_fork_metas([ForkMeta(pre_fork_name=GLOAS, post_fork_name=HEZE, fork_epoch=2)])
@always_bls
def test_transition_bls_deposit_queued_before_fork_is_applied(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that a deposit queued before the fork for a new validator with BLS
    withdrawal credentials still creates the validator when it is applied after
    the fork, so the validator behind it gets the same index as on a branch
    that applied the deposit before the fork.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"HEZE_FORK_EPOCH": fork_epoch}
    )
    validator_index = len(state.validators)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT
    churn_limit = spec.get_activation_churn_limit(state)
    assert churn_limit > spec.MIN_ACTIVATION_BALANCE + increment

    # The BLS deposit is larger than the churn of the pre-fork epochs, so the
    # queue is first processed after the fork
    bls_deposit = prepare_pending_deposit(
        spec,
        validator_index,
        fork_epoch * churn_limit + increment,
        withdrawal_credentials=(
            spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(pubkeys[validator_index])[1:]
        ),
        signed=True,
    )
    eth1_credentials = make_withdrawal_credentials(
        spec, spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX, b"\x42"
    )
    eth1_deposit = prepare_pending_deposit(
        spec,
        validator_index + 1,
        spec.MIN_ACTIVATION_BALANCE,
        withdrawal_credentials=eth1_credentials,
        signed=True,
    )
    # The top-up fits in the churn only if the BLS deposit does not consume it
    top_up = prepare_pending_deposit(spec, 0, churn_limit - spec.MIN_ACTIVATION_BALANCE)
    state.pending_deposits = spec.PendingDeposits.of(bls_deposit, eth1_deposit, top_up)

    yield "pre", state

    to_slot = spec.Uint64(fork_epoch) * spec.SLOTS_PER_EPOCH - 1
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, to_slot)]
    assert len(state.pending_deposits) == 3
    assert len(state.validators) == validator_index

    state, block = do_fork(state, spec, post_spec, fork_epoch)
    blocks.append(post_tag(block))
    transition_to_next_epoch_and_append_blocks(post_spec, state, post_tag, blocks)

    yield "blocks", blocks
    yield "post", state

    assert post_spec.get_activation_churn_limit(state) == churn_limit
    assert len(state.validators) == validator_index + 2
    assert state.validators[validator_index].pubkey == bls_deposit.pubkey
    assert (
        state.validators[validator_index].withdrawal_credentials
        == bls_deposit.withdrawal_credentials
    )
    assert state.balances[validator_index] == bls_deposit.amount
    assert state.validators[validator_index + 1].pubkey == eth1_deposit.pubkey
    assert state.validators[validator_index + 1].withdrawal_credentials == eth1_credentials
    assert state.balances[validator_index + 1] == spec.MIN_ACTIVATION_BALANCE
    assert state.deposit_balance_to_consume == (
        churn_limit - spec.MIN_ACTIVATION_BALANCE - increment
    )
    assert len(state.pending_deposits) == 1
    assert state.pending_deposits[0].hash_tree_root() == top_up.hash_tree_root()
