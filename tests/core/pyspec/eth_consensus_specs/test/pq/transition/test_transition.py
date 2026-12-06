from eth_consensus_specs.test.context import (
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
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.fork_transition import state_transition_across_slots
from eth_consensus_specs.test.helpers.pq.fork import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block
from eth_consensus_specs.test.heze.block_processing.test_process_validator_pq_registration_request import (
    prepare_validator_pq_registration_request,
)


def _transition_to_pq_after_full_payload(spec, post_spec, state, fork_epoch, pre_tag, requests):
    """
    Build blocks up to the last pre-fork slot, whose bid commits to
    ``requests``, then upgrade the state at the fork slot. Return the pre-fork
    blocks and the post-fork state.
    """
    register_xmss_pubkeys(spec, state)
    last_pre_fork_slot = spec.Uint64(fork_epoch) * spec.SLOTS_PER_EPOCH - 1
    blocks = [
        pre_tag(block)
        for block in state_transition_across_slots(spec, state, last_pre_fork_slot - 1)
    ]

    block = build_empty_block_for_next_slot(spec, state)
    bid = block.body.signed_execution_payload_bid.message
    bid.execution_requests_root = spec.hash_tree_root(requests)
    bid.block_hash = spec.Hash32(b"\x42" * 32)
    blocks.append(pre_tag(state_transition_and_sign_block(spec, state, block)))
    assert state.slot == last_pre_fork_slot

    spec.process_slots(state, state.slot + 1)
    state = post_spec.upgrade_to_pq(state)

    return blocks, state


def _prepare_pre_fork_deposit_requests(spec, state):
    return spec.DepositRequests.of(
        prepare_deposit_request(
            spec, len(state.validators), spec.MIN_ACTIVATION_BALANCE, signed=True
        )
    )


def _to_post_fork_deposit_requests(post_spec, deposits):
    return post_spec.ssz_deserialize(post_spec.DepositRequests, post_spec.ssz_serialize(deposits))


def _build_block_on_full_parent(post_spec, state, requests):
    block = build_empty_block(post_spec, state, slot=state.slot)
    block.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = requests
    return block


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first PQ block can build on the full payload of the last
    Heze block, whose bid commits to the Heze ``ExecutionRequests``
    type.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec),
        {"HEZE_FORK_EPOCH": spec.GENESIS_EPOCH, "PQ_FORK_EPOCH": fork_epoch},
    )
    yield "pre", state

    deposits = _prepare_pre_fork_deposit_requests(spec, state)
    blocks, state = _transition_to_pq_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, spec.ExecutionRequests(deposits=deposits)
    )
    requests = post_spec.ExecutionRequests(
        deposits=_to_post_fork_deposit_requests(post_spec, deposits)
    )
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


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_with_pq_registration(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first PQ block can build on the full payload of the last
    Heze block when that payload has PQ registration requests, which it
    carries but does not process.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec),
        {"HEZE_FORK_EPOCH": spec.GENESIS_EPOCH, "PQ_FORK_EPOCH": fork_epoch},
    )
    yield "pre", state

    deposits = _prepare_pre_fork_deposit_requests(spec, state)
    registrations = spec.ValidatorPQRegistrationRequests.of(
        prepare_validator_pq_registration_request(spec, state, 0, b"\x33" * 64)
    )
    pre_fork_requests = spec.ExecutionRequests(
        deposits=deposits, validator_pq_registrations=registrations
    )
    blocks, state = _transition_to_pq_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, pre_fork_requests
    )
    requests = post_spec.ExecutionRequests(
        deposits=_to_post_fork_deposit_requests(post_spec, deposits),
        validator_pq_registrations=registrations,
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


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_with_voluntary_exit(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first PQ block cannot add voluntary exit requests to the
    requests of a full pre-fork parent, since its bid does not commit to them.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec),
        {"HEZE_FORK_EPOCH": spec.GENESIS_EPOCH, "PQ_FORK_EPOCH": fork_epoch},
    )
    yield "pre", state

    deposits = _prepare_pre_fork_deposit_requests(spec, state)
    blocks, state = _transition_to_pq_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, spec.ExecutionRequests(deposits=deposits)
    )
    requests = post_spec.ExecutionRequests(
        deposits=_to_post_fork_deposit_requests(post_spec, deposits),
        voluntary_exits=post_spec.VoluntaryExitRequests.of(
            post_spec.VoluntaryExitRequest(pubkey=state.validators[0].pubkey)
        ),
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    expect_assertion_error(lambda: post_spec.process_block(state, block))
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    yield "blocks", blocks
    yield "post", None
