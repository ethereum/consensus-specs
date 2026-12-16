from eth_consensus_specs.test.context import (
    config_fork_epoch_overrides,
    ForkMeta,
    get_copy_of_spec,
    never_bls,
    spec_with_config_overrides,
    with_fork_metas,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    state_transition_with_full_block,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.execution_payload import (
    build_signed_execution_payload_envelope,
    commit_bid_to_execution_payload,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attestation,
    add_execution_payload,
    add_payload_attestation_message,
    add_payload_vote_checks,
    check_head_against_root,
    get_block_file_name,
    get_genesis_forkchoice_store_and_block,
    on_tick_and_append_step,
    output_store_checks,
    tick_and_add_block,
)
from eth_consensus_specs.test.helpers.fork_transition import (
    _state_transition_and_sign_block_at_slot,
)
from eth_consensus_specs.test.helpers.gossip import get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.keys import privkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.attestations import state_transition_with_attestations
from eth_consensus_specs.test.helpers.pq.attesting_set import NO_ORBIT
from eth_consensus_specs.test.helpers.pq.fork import (
    enable_cross_fork_dispatch,
)
from eth_consensus_specs.test.helpers.pq.registrations import (
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.pq.upgrade import upgrade_to_pq
from eth_consensus_specs.test.helpers.signatures import get_payload_attestation_message_signature
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

FORK_EPOCH = 3


def setup(spec, post_spec, state, fork_epoch, config_overrides=None):
    """
    Both specs run with the fork schedule of the chain, Heze from genesis and
    PQ from ``fork_epoch``, and with ``config_overrides``, which the test case
    carries as ``config.yaml``.
    """
    overrides = {
        **config_fork_epoch_overrides(spec, state),
        "IZAR_FORK_EPOCH": fork_epoch,
        "PQ_FORK_EPOCH": fork_epoch,
        **(config_overrides or {}),
    }
    spec, _ = spec_with_config_overrides(get_copy_of_spec(spec), overrides)
    post_spec, config = spec_with_config_overrides(get_copy_of_spec(post_spec), overrides)
    enable_cross_fork_dispatch(spec, post_spec)
    register_xmss_pubkeys(spec, state)
    _, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    # The store of a node that runs the upgrade
    store = pre_upgrade_store(spec, post_spec, state, anchor_block)
    return spec, post_spec, store, anchor_block, config


def pre_upgrade_store(spec, post_spec, state, anchor_block):
    """
    A store started before the upgrade: Heze's, with its payload vote lists
    sized for Heze's committee, held in PQ's store type.
    """
    heze_store = spec.get_forkchoice_store(state, anchor_block)
    for votes in heze_store.payload_timeliness_vote.values():
        assert len(votes) == spec.PTC_SIZE
    fields = {name: getattr(heze_store, name) for name in heze_store.__dataclass_fields__}
    return post_spec.Store(**fields)


def tick_to_slot(spec, store, slot, test_steps):
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, slot)
    on_tick_and_append_step(spec, store, time_ms, test_steps)


def upgrade_chain_state(spec, post_spec, state, fork_epoch):
    """
    The chain's state at the first slot of the upgrade epoch.
    """
    spec.process_slots(state, spec.compute_start_slot_at_epoch(fork_epoch))
    return upgrade_to_pq(post_spec, state)


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fork_choice_across_upgrade(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    """
    Heze blocks with full participation up to the last Heze slot, then PQ
    blocks for three epochs. At the first tick of the upgrade epoch pre-upgrade
    states stay Heze states and ``get_checkpoint_state`` lazily advances the
    pre-upgrade justified checkpoint to the upgrade epoch; a late attestation
    with a target before the upgrade is rejected; the first PQ block builds on
    the last Heze block and carries votes whose target checkpoint state crosses
    the upgrade; and justification and finality cross the upgrade.
    """
    spec, post_spec, store, anchor_block, config = setup(spec, post_spec, state, fork_epoch)
    yield "config", "cfg", config
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    test_steps = []
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)

    # Heze blocks up to the last Heze slot
    while state.slot < fork_slot - 1:
        signed = state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        yield from tick_and_add_block(spec, store, pre_tag(signed), test_steps)
    last_heze_root = signed.message.hash_tree_root()
    late_vote = get_valid_attestation(spec, state, slot=state.slot, signed=False)
    assert late_vote.data.target.epoch == fork_epoch - 1

    # Pre-upgrade states remain Heze states; fork choice lazily caches the
    # upgraded justified checkpoint state at the upgrade epoch
    tick_to_slot(post_spec, store, fork_slot, test_steps)
    for block_state in store.block_states.values():
        assert isinstance(block_state, spec.BeaconState)
    check_head_against_root(post_spec, store, last_heze_root)
    upgraded_justified_key = post_spec.Checkpoint(
        epoch=fork_epoch, root=store.justified_checkpoint.root
    )
    assert isinstance(store.checkpoint_states[upgraded_justified_key], post_spec.BeaconState)

    # A late vote with a target before the upgrade is not considered
    committee = spec.get_beacon_committee(state, late_vote.data.slot, 0)
    assert len(committee) > 0
    late_attestation = post_spec.Attestation(
        aggregation_bits=[True] * len(committee),
        data=late_vote.data,
        committee_bits=late_vote.committee_bits,
        signature=post_spec.XMSSSignatures(data=[post_spec.XMSSSignature()] * len(committee)),
    )
    yield from add_attestation(post_spec, store, late_attestation, test_steps, valid=False)

    # The fork slot is empty; the first PQ block, at fork_slot + 1, carries the
    # votes of the fork slot, whose target is the last Heze block in the
    # upgrade epoch
    state = upgrade_chain_state(spec, post_spec, state, fork_epoch)
    fork_state_root = state.hash_tree_root()
    block = build_empty_block(post_spec, state, slot=fork_slot + 1)
    signed = state_transition_with_attestations(
        post_spec, state, fill_cur_epoch=True, fill_prev_epoch=False, block=block
    )
    yield from tick_and_add_block(post_spec, store, post_tag(signed), test_steps)
    check_head_against_root(post_spec, store, signed.message.hash_tree_root())
    target = post_spec.Checkpoint(epoch=fork_epoch, root=last_heze_root)
    assert store.checkpoint_states[target].hash_tree_root() == fork_state_root

    # Three epochs of PQ blocks with full participation
    for _ in range(3 * spec.SLOTS_PER_EPOCH - 2):
        signed = state_transition_with_attestations(
            post_spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        yield from tick_and_add_block(post_spec, store, post_tag(signed), test_steps)
        check_head_against_root(post_spec, store, signed.message.hash_tree_root())

    output_store_checks(post_spec, store, test_steps, with_viable_for_head_weights=True)
    assert store.justified_checkpoint.epoch >= fork_epoch + 1
    assert store.finalized_checkpoint.epoch >= fork_epoch

    yield "steps", test_steps


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fork_choice_first_tick_after_upgrade(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    A store anchored before the upgrade whose first tick is after it: the
    anchor stays a Heze state, ``get_checkpoint_state`` lazily advances it to
    the upgrade epoch, and the first PQ block builds on the anchor.
    """
    spec, post_spec, store, anchor_block, config = setup(spec, post_spec, state, fork_epoch)
    yield "config", "cfg", config
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    test_steps = []
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    anchor_root = anchor_block.hash_tree_root()

    tick_to_slot(post_spec, store, fork_slot + 1, test_steps)
    assert isinstance(store.block_states[anchor_root], spec.BeaconState)
    upgraded_anchor = post_spec.get_checkpoint_state(store, store.justified_checkpoint)
    assert isinstance(upgraded_anchor, post_spec.BeaconState)
    assert upgraded_anchor.slot == fork_slot

    state = upgrade_chain_state(spec, post_spec, state, fork_epoch)
    block = build_empty_block(post_spec, state, slot=fork_slot + 1)
    signed = state_transition_with_attestations(
        post_spec, state, fill_cur_epoch=True, fill_prev_epoch=False, block=block
    )
    yield from tick_and_add_block(post_spec, store, post_tag(signed), test_steps)
    check_head_against_root(post_spec, store, signed.message.hash_tree_root())

    yield "steps", test_steps


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fork_choice_late_pre_upgrade_blocks(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    """
    The last two Heze blocks, and the payload envelope of the last, arrive
    after the first tick of the upgrade epoch, as when a node syncs across the
    upgrade. They are processed by Heze against the Heze states the store kept,
    and the first PQ block, at the second slot of the upgrade epoch, builds on
    the full payload of the last.
    """
    spec, post_spec, store, anchor_block, config = setup(spec, post_spec, state, fork_epoch)
    yield "config", "cfg", config
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    test_steps = []
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)

    while state.slot < fork_slot - 3:
        signed = state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        yield from tick_and_add_block(spec, store, pre_tag(signed), test_steps)
    late_blocks = [
        pre_tag(
            state_transition_with_full_block(spec, state, fill_cur_epoch=True, fill_prev_epoch=True)
        )
    ]
    block = build_empty_block_for_next_slot(spec, state)
    commit_bid_to_execution_payload(spec, state, block)
    late_blocks.append(pre_tag(state_transition_and_sign_block(spec, state, block)))
    last_root = late_blocks[-1].message.hash_tree_root()
    envelope = build_signed_execution_payload_envelope(spec, state, last_root, late_blocks[-1])

    tick_to_slot(post_spec, store, fork_slot, test_steps)
    for signed in late_blocks:
        yield get_block_file_name(signed), signed
        post_spec.on_block(store, signed)
        test_steps.append({"block": get_block_file_name(signed), "valid": True})
        root = signed.message.hash_tree_root()
        assert isinstance(store.block_states[root], spec.BeaconState)
        assert store.block_states[root].hash_tree_root() == signed.message.state_root
    yield from add_execution_payload(post_spec, store, envelope, test_steps)

    state = upgrade_chain_state(spec, post_spec, state, fork_epoch)
    block = build_empty_block(post_spec, state, slot=fork_slot + 1)
    block.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    signed = state_transition_with_attestations(
        post_spec, state, fill_cur_epoch=False, fill_prev_epoch=False, block=block
    )
    yield from tick_and_add_block(post_spec, store, post_tag(signed), test_steps)
    assert post_spec.is_parent_node_full(store, signed.message)
    check_head_against_root(post_spec, store, signed.message.hash_tree_root())

    yield "steps", test_steps


def get_store_view(spec, store):
    return (
        store.justified_checkpoint,
        store.finalized_checkpoint,
        store.unrealized_justified_checkpoint,
        store.unrealized_finalized_checkpoint,
        spec.get_head(store).root,
    )


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fork_choice_last_pre_upgrade_epoch_after_upgrade_tick(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    The whole last Heze epoch arrives after the first tick of the upgrade
    epoch, as when a node syncs or restarts across the upgrade. Its blocks
    justify the epoch before the upgrade, whose checkpoint state is built from
    the Heze states the store kept. The store agrees with one that received
    the same blocks on time on the checkpoints and the head, at the upgrade,
    after an empty upgrade epoch and after the first PQ block.
    """
    spec, post_spec, store, anchor_block, config = setup(spec, post_spec, state, fork_epoch)
    yield "config", "cfg", config
    on_time_store = pre_upgrade_store(spec, post_spec, state, anchor_block)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    test_steps = []
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    last_epoch_slot = spec.compute_start_slot_at_epoch(fork_epoch - 1)

    late_blocks = []
    while state.slot < fork_slot - 1:
        signed = pre_tag(
            state_transition_with_full_block(spec, state, fill_cur_epoch=True, fill_prev_epoch=True)
        )
        for _ in tick_and_add_block(spec, on_time_store, signed, []):
            pass
        if signed.message.slot < last_epoch_slot:
            yield from tick_and_add_block(spec, store, signed, test_steps)
        else:
            late_blocks.append(signed)
    tick_to_slot(post_spec, on_time_store, fork_slot, [])

    # The whole last Heze epoch arrives after the first tick of the upgrade epoch
    tick_to_slot(post_spec, store, fork_slot, test_steps)
    for signed in late_blocks:
        yield get_block_file_name(signed), signed
        post_spec.on_block(store, signed)
        test_steps.append({"block": get_block_file_name(signed), "valid": True})
    assert store.justified_checkpoint.epoch == fork_epoch - 1
    upgraded_justified = post_spec.get_checkpoint_state(store, store.justified_checkpoint)
    assert isinstance(upgraded_justified, post_spec.BeaconState)
    assert upgraded_justified == post_spec.get_checkpoint_state(
        on_time_store, on_time_store.justified_checkpoint
    )
    assert get_store_view(post_spec, store) == get_store_view(post_spec, on_time_store)
    output_store_checks(post_spec, store, test_steps)

    # The upgrade epoch is empty
    next_epoch_slot = spec.compute_start_slot_at_epoch(fork_epoch + 1)
    tick_to_slot(post_spec, on_time_store, next_epoch_slot, [])
    tick_to_slot(post_spec, store, next_epoch_slot, test_steps)
    assert get_store_view(post_spec, store) == get_store_view(post_spec, on_time_store)

    # The first PQ block
    state = upgrade_chain_state(spec, post_spec, state, fork_epoch)
    block = build_empty_block(post_spec, state, slot=next_epoch_slot)
    signed = post_tag(
        state_transition_with_attestations(
            post_spec, state, fill_cur_epoch=False, fill_prev_epoch=False, block=block
        )
    )
    for _ in tick_and_add_block(post_spec, on_time_store, signed, []):
        pass
    yield from tick_and_add_block(post_spec, store, signed, test_steps)
    check_head_against_root(post_spec, store, signed.message.hash_tree_root())
    assert get_store_view(post_spec, store) == get_store_view(post_spec, on_time_store)

    yield "steps", test_steps


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fork_choice_block_at_upgrade_slot(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    """
    The first PQ block is at the first slot of the upgrade epoch, on the last
    Heze block, whose state the store has upgraded to that slot. The block
    passes gossip validation and becomes the head, and the next block carries
    the votes of its slot. Proposer preferences for the upgrade epoch are
    ignored, and those for the next epoch accepted.
    """
    spec, post_spec, store, anchor_block, config = setup(spec, post_spec, state, fork_epoch)
    yield "config", "cfg", config
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    test_steps = []
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)

    while state.slot < fork_slot - 1:
        signed = state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        yield from tick_and_add_block(spec, store, pre_tag(signed), test_steps)
    tick_to_slot(post_spec, store, fork_slot, test_steps)
    parent_root = signed.message.hash_tree_root()

    spec.process_slots(state, fork_slot)
    state = upgrade_to_pq(post_spec, state)

    # Proposer preferences are ignored for the upgrade epoch, whose proposers
    # the upgrade draws again, and accepted for the next epoch
    for proposal_slot, expected in (
        (fork_slot + 1, "ignore"),
        (fork_slot + spec.SLOTS_PER_EPOCH, "valid"),
    ):
        epoch = post_spec.compute_epoch_at_slot(proposal_slot)
        preferences = post_spec.ProposerPreferences(
            dependent_root=post_spec.get_shuffling_dependent_root(store, parent_root, epoch),
            proposal_slot=proposal_slot,
            validator_index=state.proposer_lookahead[proposal_slot - fork_slot],
            fee_recipient=post_spec.ExecutionAddress(b"\x11" * 20),
            target_gas_limit=post_spec.Uint64(30_000_000),
        )
        result, reason = run_validate_gossip(
            post_spec,
            seen=get_seen(post_spec),
            store=store,
            signed_proposer_preferences=post_spec.SignedProposerPreferences(message=preferences),
            current_time_ms=store.time_ms,
        )
        assert result == expected, reason

    signed = post_tag(_state_transition_and_sign_block_at_slot(post_spec, state))
    assert signed.message.slot == fork_slot
    result, reason = run_validate_gossip(
        post_spec,
        seen=get_seen(post_spec),
        store=store,
        signed_beacon_block=signed,
        current_time_ms=store.time_ms,
    )
    assert result == "valid", reason
    yield from tick_and_add_block(post_spec, store, signed, test_steps)
    check_head_against_root(post_spec, store, signed.message.hash_tree_root())

    signed = post_tag(
        state_transition_with_attestations(
            post_spec, state, fill_cur_epoch=True, fill_prev_epoch=False
        )
    )
    assert len(signed.message.body.attestations) > 0
    yield from tick_and_add_block(post_spec, store, signed, test_steps)
    check_head_against_root(post_spec, store, signed.message.hash_tree_root())

    yield "steps", test_steps


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fork_choice_pre_upgrade_payload_vote_margin(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    The last Heze block's payload is revealed and a majority of its Heze
    payload timeliness committee votes for it, by a margin above
    ``PROPOSER_SCORE_BOOST`` percent of ``PTC_SIZE_IZAR`` but not of its own
    ``PTC_SIZE`` votes. The first PQ block, timely at the first slot of the
    upgrade epoch, builds on the empty payload, and the margin is too small
    to overrule it: the head is that block.
    """
    spec, post_spec, store, anchor_block, config = setup(spec, post_spec, state, fork_epoch)
    yield "config", "cfg", config
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    test_steps = []
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)

    while state.slot < fork_slot - 2:
        signed = state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        yield from tick_and_add_block(spec, store, pre_tag(signed), test_steps)
    block = build_empty_block_for_next_slot(spec, state)
    commit_bid_to_execution_payload(spec, state, block)
    signed = pre_tag(state_transition_and_sign_block(spec, state, block))
    root = signed.message.hash_tree_root()
    yield from tick_and_add_block(spec, store, signed, test_steps)
    envelope = build_signed_execution_payload_envelope(spec, state, root, signed)
    yield from add_execution_payload(spec, store, envelope, test_steps)

    # Votes in favor exceed those against by more than PROPOSER_SCORE_BOOST
    # percent of PTC_SIZE_IZAR, but not of PTC_SIZE
    ptc = list(spec.get_ptc(state, state.slot))
    assert len(ptc) == spec.PTC_SIZE
    positions = {index: ptc.count(index) for index in ptc}
    in_favor, against, votes_in_favor, votes_against = [], [], 0, 0
    for index, count in positions.items():
        if votes_in_favor <= spec.PTC_SIZE // 2:
            in_favor.append(index)
            votes_in_favor += count
        elif (
            votes_in_favor - votes_against > spec.PTC_SIZE * spec.config.PROPOSER_SCORE_BOOST // 100
        ):
            against.append(index)
            votes_against += count
    margin = votes_in_favor - votes_against
    assert votes_in_favor > spec.PTC_SIZE // 2
    assert margin > post_spec.PTC_SIZE_IZAR * spec.config.PROPOSER_SCORE_BOOST // 100
    assert margin <= spec.PTC_SIZE * spec.config.PROPOSER_SCORE_BOOST // 100
    for indices, vote in ((in_favor, True), (against, False)):
        for index in indices:
            message = spec.PayloadAttestationMessage(
                validator_index=index,
                data=spec.PayloadAttestationData(
                    beacon_block_root=root,
                    slot=state.slot,
                    payload_present=vote,
                    blob_data_available=vote,
                ),
            )
            yield from add_payload_attestation_message(spec, store, message, test_steps)

    tick_to_slot(post_spec, store, fork_slot, test_steps)
    spec.process_slots(state, fork_slot)
    state = upgrade_to_pq(post_spec, state)
    signed = post_tag(_state_transition_and_sign_block_at_slot(post_spec, state))
    assert not post_spec.is_parent_node_full(store, signed.message)
    yield from tick_and_add_block(post_spec, store, signed, test_steps)
    assert store.proposer_boost_root == signed.message.hash_tree_root()
    assert not post_spec.should_extend_payload(store, root)
    check_head_against_root(post_spec, store, signed.message.hash_tree_root())

    yield "steps", test_steps


def signed_payload_attestation_message(spec, state, root, validator_index):
    """
    A payload attestation message of ``validator_index`` for the block
    ``root``, whose post-state is ``state``, at its slot.
    """
    message = spec.PayloadAttestationMessage(
        validator_index=validator_index,
        data=spec.PayloadAttestationData(
            beacon_block_root=root,
            slot=state.slot,
            payload_present=True,
            blob_data_available=True,
        ),
    )
    message.signature = get_payload_attestation_message_signature(
        spec, state, message, privkeys[validator_index]
    )
    return message


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=FORK_EPOCH)])
@with_presets([MINIMAL], reason="too slow")
@never_bls
def test_fork_choice_ptc_redrawn_at_f_and_f_plus_1(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    The upgrade redraws the PTC of the upgrade epoch F and of F + 1 from the
    committees of the attesting set, in place of Heze's draw for those epochs
    from all active validators, cut to ``PTC_SIZE_IZAR``. The core holds three
    quarters of the validators and there is no orbit, so the two draws differ.
    Heze blocks run up to the last Heze slot, then a PQ block fills every slot
    of F and F + 1. Every validator registers, so a seat holder of either draw
    could sign. At each block's slot, a payload attestation message from a
    member of the redrawn PTC outside Heze's cut is valid and counted in the
    payload votes, and one from a member of Heze's cut outside the redrawn PTC
    is invalid.
    """
    config_overrides = {**NO_ORBIT, "CORE_SIZE": len(state.validators) * 3 // 4}
    spec, post_spec, store, anchor_block, config = setup(
        spec, post_spec, state, fork_epoch, config_overrides
    )
    yield "config", "cfg", config
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    test_steps = []
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    slots_per_epoch = int(spec.SLOTS_PER_EPOCH)

    while state.slot < fork_slot - 1:
        signed = state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        yield from tick_and_add_block(spec, store, pre_tag(signed), test_steps)
    tick_to_slot(post_spec, store, fork_slot, test_steps)

    # Heze's draw for F and F + 1, which its PTC window already holds, cut to
    # the PQ committee size: what a cache filled before the upgrade would serve
    spec.process_slots(state, fork_slot)
    heze_cut = {}
    for offset in range(slots_per_epoch, 3 * slots_per_epoch):
        slot = fork_slot + offset - slots_per_epoch
        heze_cut[slot] = list(state.ptc_window[offset])[: post_spec.PTC_SIZE_IZAR]
    state = upgrade_to_pq(post_spec, state)

    epochs = (fork_epoch, fork_epoch + 1)
    differing_slots = dict.fromkeys(epochs, 0)
    valid_messages = dict.fromkeys(epochs, 0)
    invalid_messages = dict.fromkeys(epochs, 0)
    while state.slot < fork_slot + 2 * slots_per_epoch - 1:
        if state.latest_block_header.slot < fork_slot:
            signed = _state_transition_and_sign_block_at_slot(post_spec, state)
        else:
            block = build_empty_block_for_next_slot(post_spec, state)
            signed = state_transition_and_sign_block(post_spec, state, block)
        signed = post_tag(signed)
        yield from tick_and_add_block(post_spec, store, signed, test_steps)
        root = signed.message.hash_tree_root()
        check_head_against_root(post_spec, store, root)
        block_state = store.block_states[root]
        epoch = post_spec.compute_epoch_at_slot(block_state.slot)

        redrawn = list(post_spec.get_ptc(block_state, block_state.slot))
        stale = heze_cut[block_state.slot]
        if redrawn != stale:
            differing_slots[epoch] += 1
        # Every seat holder of either draw could sign, and every seat holder of
        # the redrawn PTC attests in the epoch
        attesting_set = post_spec.get_attesting_set(block_state, epoch)
        for index in set(redrawn) | set(stale):
            assert block_state.validators[index].pubkey == xmss_pubkeys[index]
        assert set(redrawn) <= set(attesting_set.core) | set(attesting_set.orbit)

        for index in sorted(set(redrawn) - set(stale)):
            message = signed_payload_attestation_message(post_spec, block_state, root, index)
            yield from add_payload_attestation_message(post_spec, store, message, test_steps)
            valid_messages[epoch] += 1
        for index in sorted(set(stale) - set(redrawn)):
            message = signed_payload_attestation_message(post_spec, block_state, root, index)
            yield from add_payload_attestation_message(
                post_spec, store, message, test_steps, valid=False
            )
            invalid_messages[epoch] += 1
        add_payload_vote_checks(store, root, test_steps)

    # In both epochs the two draws give some seats to different validators, in
    # both directions
    for epoch in epochs:
        assert differing_slots[epoch] > 0
        assert valid_messages[epoch] > 0
        assert invalid_messages[epoch] > 0

    yield "steps", test_steps
