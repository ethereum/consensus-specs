from eth_consensus_specs.test.context import ForkMeta, with_fork_metas
from eth_consensus_specs.test.helpers.attestations import next_slots_with_attestations
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.fork_transition import (
    do_fork,
    transition_to_next_epoch_and_append_blocks,
)
from eth_consensus_specs.test.helpers.proposer_slashings import get_valid_proposer_slashing
from eth_consensus_specs.test.helpers.state import (
    state_transition_and_sign_block,
    transition_to,
)
from eth_consensus_specs.test.helpers.withdrawals import prepare_pending_withdrawal


def _get_last_pre_fork_epoch_voter(spec, state, fork_epoch):
    """
    Return an attester of the first slot of the last pre-fork epoch, whose vote
    is included before the fork.
    """
    slot = spec.compute_start_slot_at_epoch(fork_epoch - 1)
    return spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0))[0]


def _transition_to_izar_with_votes(
    spec, post_spec, state, fork_epoch, pre_tag, post_tag, voter, execution_requests=None
):
    """
    Build blocks with the attestations of every slot but the last of the last
    pre-fork epoch, then the first post-fork block. Return the blocks and the
    post-fork state, in which ``voter`` still has the target flag of the epoch
    before the upgrade, although the attesting set of that epoch is empty.
    """
    transition_to(spec, state, spec.compute_start_slot_at_epoch(fork_epoch - 1))
    _, pre_fork_blocks, state = next_slots_with_attestations(
        spec, state, spec.SLOTS_PER_EPOCH - 1, fill_cur_epoch=True, fill_prev_epoch=False
    )
    blocks = [pre_tag(block) for block in pre_fork_blocks]

    state, block = do_fork(
        state, spec, post_spec, fork_epoch, execution_requests=execution_requests
    )
    blocks.append(post_tag(block))

    assert len(post_spec.get_active_validator_indices(state, fork_epoch - 1)) == 0
    assert post_spec.has_flag(
        state.previous_epoch_participation[voter], post_spec.TIMELY_TARGET_FLAG_INDEX
    )

    return blocks, state


@with_fork_metas(
    [ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=2)],
    earlier_forks_at_genesis=True,
)
def test_transition_slashing_of_pre_fork_voter(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that a validator that voted in the last Heze epoch can be slashed in
    the first Izar epoch, and that the votes of the last Heze epoch do not
    justify it at the end of the first Izar epoch.
    """
    voter = _get_last_pre_fork_epoch_voter(spec, state, fork_epoch)
    yield "pre", state

    blocks, state = _transition_to_izar_with_votes(
        spec, post_spec, state, fork_epoch, pre_tag, post_tag, voter
    )

    proposer_slashing = get_valid_proposer_slashing(
        post_spec, state, slashed_index=voter, signed_1=True, signed_2=True
    )
    block = build_empty_block_for_next_slot(post_spec, state)
    assert block.proposer_index != voter
    block.body.proposer_slashings.append(proposer_slashing)
    blocks.append(post_tag(state_transition_and_sign_block(post_spec, state, block)))
    assert post_spec.get_current_epoch(state) == fork_epoch
    assert state.validators[voter].slashed

    transition_to_next_epoch_and_append_blocks(
        post_spec, state, post_tag, blocks, only_last_block=True, ignoring_proposers=[voter]
    )
    assert post_spec.get_current_epoch(state) == fork_epoch + 1
    assert state.current_justified_checkpoint.epoch == post_spec.GENESIS_EPOCH

    yield "blocks", blocks
    yield "post", state


@with_fork_metas(
    [ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=2)],
    earlier_forks_at_genesis=True,
)
def test_transition_partial_withdrawal_of_pre_fork_voter(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that a partial withdrawal from a validator that voted in the last Heze
    epoch lowers its effective balance at the end of the first Izar epoch.
    """
    voter = _get_last_pre_fork_epoch_voter(spec, state, fork_epoch)
    amount = 5 * spec.EFFECTIVE_BALANCE_INCREMENT
    prepare_pending_withdrawal(
        spec,
        state,
        voter,
        effective_balance=2 * spec.MIN_ACTIVATION_BALANCE,
        amount=amount,
        withdrawable_epoch=fork_epoch,
    )
    yield "pre", state

    requests = post_spec.ExecutionRequests()
    blocks, state = _transition_to_izar_with_votes(
        spec, post_spec, state, fork_epoch, pre_tag, post_tag, voter, requests
    )
    pre_balance = state.balances[voter]
    pre_effective_balance = state.validators[voter].effective_balance

    # Withdrawals are only processed on top of a full parent
    block = build_empty_block_for_next_slot(post_spec, state)
    block.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = requests
    blocks.append(post_tag(state_transition_and_sign_block(post_spec, state, block)))
    assert len(state.pending_partial_withdrawals) == 0
    assert state.balances[voter] == pre_balance - amount
    assert state.validators[voter].effective_balance == pre_effective_balance

    transition_to_next_epoch_and_append_blocks(
        post_spec, state, post_tag, blocks, only_last_block=True
    )
    assert post_spec.get_current_epoch(state) == fork_epoch + 1
    assert state.validators[voter].effective_balance < pre_effective_balance

    yield "blocks", blocks
    yield "post", state
