from eth_consensus_specs.test.context import (
    spec_state_test,
    with_all_phases_from_except,
    with_presets,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.constants import (
    GLOAS,
    MINIMAL,
    PQ,
)
from eth_consensus_specs.test.helpers.deposits import (
    prepare_deposit_request,
)
from eth_consensus_specs.test.helpers.execution_payload import (
    build_signed_execution_payload_envelope,
    commit_bid_to_execution_payload,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    add_execution_payload,
    apply_next_slots_with_attestations,
    get_genesis_forkchoice_store_and_block,
    tick_and_add_block,
)
from eth_consensus_specs.test.helpers.forks import is_post_heze
from eth_consensus_specs.test.helpers.keys import get_deposit_pubkey
from eth_consensus_specs.test.helpers.registry import get_validators
from eth_consensus_specs.test.helpers.state import (
    next_slot,
    state_transition_and_sign_block,
)


@with_all_phases_from_except(GLOAS, [PQ])
@spec_state_test
@with_presets([MINIMAL], reason="too slow")
def test_new_validator_deposit_with_multiple_epoch_transitions(spec, state):
    """
    Test deposit processing across epochs.
    """
    # signify the eth1 bridge deprecation
    if not is_post_heze(spec):
        state.deposit_requests_start_index = state.eth1_deposit_index

    # yield anchor state and block
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block

    test_steps = []

    # (1) create deposit request for a new validator
    deposit_request = prepare_deposit_request(
        spec, len(state.validators), spec.MIN_ACTIVATION_BALANCE, signed=True
    )
    execution_requests = spec.ExecutionRequests(
        deposits=spec.DepositRequests.of(deposit_request),
    )

    # Build the deposit block
    deposit_block = build_empty_block_for_next_slot(spec, state)
    deposit_bid = deposit_block.body.signed_execution_payload_bid.message
    deposit_bid.execution_requests_root = spec.hash_tree_root(execution_requests)
    commit_bid_to_execution_payload(spec, state, deposit_block, execution_requests)
    signed_deposit_block = state_transition_and_sign_block(spec, state, deposit_block)
    deposit_block_root = signed_deposit_block.message.hash_tree_root()

    yield from tick_and_add_block(spec, store, signed_deposit_block, test_steps)

    # Reveal the execution payload envelope carrying the deposit request
    deposit_envelope = build_signed_execution_payload_envelope(
        spec,
        state,
        deposit_block_root,
        signed_deposit_block,
        execution_requests=execution_requests,
    )
    yield from add_execution_payload(spec, store, deposit_envelope, test_steps, valid=True)

    # Pre-check that the deposit is not yet in state.pending_deposits
    assert state.pending_deposits == spec.PendingDeposits()

    # Build the child block that carries parent_execution_requests
    child_block = build_empty_block_for_next_slot(spec, state)
    child_block.body.signed_execution_payload_bid.message.parent_block_hash = deposit_bid.block_hash
    child_block.body.parent_execution_requests = execution_requests
    signed_child_block = state_transition_and_sign_block(spec, state, child_block)

    yield from tick_and_add_block(spec, store, signed_child_block, test_steps)

    # Build the expected pending deposit
    pending_deposit = spec.PendingDeposit(
        pubkey=deposit_request.pubkey,
        withdrawal_credentials=deposit_request.withdrawal_credentials,
        amount=deposit_request.amount,
        signature=deposit_request.signature,
        slot=child_block.slot,
    )
    assert list(state.pending_deposits) == [pending_deposit]

    # (2) finalize and process pending deposit on one fork
    slots = 4 * spec.SLOTS_PER_EPOCH - state.slot
    post_state, _, latest_block = yield from apply_next_slots_with_attestations(
        spec, state, store, slots, fill_cur_epoch=True, fill_prev_epoch=True, test_steps=test_steps
    )

    # check new validator has been created
    assert post_state.pending_deposits == spec.PendingDeposits()
    new_validator = get_validators(spec, post_state)[len(post_state.validators) - 1]
    assert post_state.validators[len(post_state.validators) - 1].pubkey == get_deposit_pubkey(
        spec, pending_deposit.pubkey, pending_deposit.withdrawal_credentials
    )
    assert new_validator.withdrawal_credentials == pending_deposit.withdrawal_credentials

    # (3) create a conflicting block that triggers deposit processing on another fork
    prev_epoch_ancestor = store.blocks[latest_block.message.parent_root]
    # important to skip last block of the epoch to make client do the epoch processing
    # otherwise, client can read the post-epoch from cache
    prev_epoch_ancestor = store.blocks[prev_epoch_ancestor.parent_root]
    another_fork_state = store.block_states[prev_epoch_ancestor.hash_tree_root()].copy()

    assert list(another_fork_state.pending_deposits) == [pending_deposit]

    # skip a slot to create and process a fork block
    next_slot(spec, another_fork_state)
    post_state, _, _ = yield from apply_next_slots_with_attestations(
        spec,
        another_fork_state,
        store,
        1,
        fill_cur_epoch=True,
        fill_prev_epoch=True,
        test_steps=test_steps,
    )

    # check new validator has been created on another fork
    assert post_state.pending_deposits == spec.PendingDeposits()
    new_validator = get_validators(spec, post_state)[len(post_state.validators) - 1]
    assert post_state.validators[len(post_state.validators) - 1].pubkey == get_deposit_pubkey(
        spec, pending_deposit.pubkey, pending_deposit.withdrawal_credentials
    )
    assert new_validator.withdrawal_credentials == pending_deposit.withdrawal_credentials

    yield "steps", test_steps
