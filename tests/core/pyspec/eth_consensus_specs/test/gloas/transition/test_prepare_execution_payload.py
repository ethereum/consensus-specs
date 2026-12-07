from eth_consensus_specs.test.context import (
    ForkMeta,
    get_copy_of_spec,
    spec_with_config_overrides,
    with_fork_metas,
    with_presets,
)
from eth_consensus_specs.test.helpers.block import build_empty_block, sign_block
from eth_consensus_specs.test.helpers.constants import FULU, GLOAS, MINIMAL
from eth_consensus_specs.test.helpers.fork_transition import do_fork, state_transition_across_slots
from eth_consensus_specs.test.helpers.withdrawals import set_validator_partially_withdrawable


class CaptureEngine:
    def __init__(self):
        self.head_block_hash = None
        self.payload_attributes = None

    def notify_forkchoice_updated(
        self,
        head_block_hash,
        safe_block_hash,
        finalized_block_hash,
        payload_attributes,
        custody_columns,
    ):
        self.head_block_hash = head_block_hash
        self.payload_attributes = payload_attributes
        return b"\x12" * 8


@with_fork_metas([ForkMeta(pre_fork_name=FULU, post_fork_name=GLOAS, fork_epoch=2)])
@with_presets([MINIMAL], reason="too slow")
def test_transition_first_block_builds_on_pre_fork_payload(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    The first Gloas block builds on the payload of the last Fulu block, which
    ``upgrade_to_gloas`` records in ``state.latest_block_hash``. The payload
    attributes that ``prepare_execution_payload`` sends must name that payload
    as the head and carry the withdrawals that the first Gloas block computes.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"GLOAS_FORK_EPOCH": fork_epoch}
    )
    last_pre_fork_slot = spec.compute_start_slot_at_epoch(fork_epoch) - 1
    for _ in state_transition_across_slots(spec, state, last_pre_fork_slot):
        pass
    # Give the first Gloas block a withdrawal to compute
    set_validator_partially_withdrawable(spec, state, state.next_withdrawal_validator_index)
    yield "pre", state

    state, _ = do_fork(state, spec, post_spec, fork_epoch, with_block=False)
    parent_bid = state.latest_execution_payload_bid
    assert parent_bid.parent_block_hash != parent_bid.block_hash

    # The store is not read when the parent is pre-Gloas
    engine = CaptureEngine()
    post_spec.prepare_execution_payload(
        store=None,
        head=post_spec.ForkChoiceNode(
            root=state.latest_block_header.hash_tree_root(),
            payload_status=post_spec.PAYLOAD_STATUS_EMPTY,
        ),
        state=state,
        safe_block_hash=post_spec.Hash32(),
        finalized_block_hash=post_spec.Hash32(),
        suggested_fee_recipient=post_spec.ExecutionAddress(),
        target_gas_limit=post_spec.Uint64(60_000_000),
        execution_engine=engine,
    )
    assert engine.head_block_hash == state.latest_block_hash
    prepared_withdrawals = list(engine.payload_attributes.withdrawals)
    assert len(prepared_withdrawals) > 0

    block = build_empty_block(post_spec, state)
    bid = block.body.signed_execution_payload_bid.message
    bid.parent_block_hash = engine.head_block_hash
    assert bid.prev_randao == engine.payload_attributes.prev_randao
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    signed_block = sign_block(post_spec, state, block)

    # The envelope must carry the withdrawals the payload was prepared with
    assert list(state.payload_expected_withdrawals) == prepared_withdrawals

    yield "blocks", [post_tag(signed_block)]
    yield "post", state
