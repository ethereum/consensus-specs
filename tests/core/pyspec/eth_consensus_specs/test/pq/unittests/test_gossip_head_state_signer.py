"""
Gossip validation reads the head state, not a checkpoint state. In the store
built here, the late validators registered their XMSS keys in a block whose
slot the head chain finalizes by the upgrade, but the justified and finalized
checkpoint blocks, upgraded on their own, have not finalized it yet. So the
head state holds the late validators' registered keys, while the checkpoint
states hold their derived keys and exit them. A message signed with a late
validator's registered key is valid only when validation reads the head state.
"""

from eth_consensus_specs.test.context import (
    get_copy_of_spec,
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import state_transition_with_full_block
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.execution_payload import (
    commit_bid_to_execution_payload,
    sign_execution_payload_envelope,
)
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.fork_transition import (
    _state_transition_and_sign_block_at_slot,
)
from eth_consensus_specs.test.helpers.gossip import get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.keys import get_vrf_root, privkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.fork import (
    enable_cross_fork_dispatch,
)
from eth_consensus_specs.test.helpers.pq.registrations import (
    get_registration_pq_data,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.signatures import sign

# With full participation, a chain finalizes epoch F - 2 at the start of F.
# The late registrations land in the last slot of epoch F - 3, so the head
# chain counts them. The justified and finalized checkpoint blocks, advanced
# to F on their own, have finalized at most F - 3, whose first slot is earlier.
FORK_EPOCH = 6
ADDRESS = b"\x55" * 20


def is_late(index):
    return index % 2 == 1


def import_block(spec, store, signed):
    """
    Tick to the block's slot and import it. The chain has one branch, so the
    head is its last block whatever the votes, and the store's checkpoints
    come from the block states. The block's attestations are not imported as
    votes, which on the mainnet preset would make each import weigh every
    latest message down the whole chain. Instead the state of each epoch's
    checkpoint is stored, as importing a vote for it would. Heze ``get_weight``
    also reads the justified checkpoint's state from the store, which no
    imported vote stores here.
    """
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, signed.message.slot)
    if store.time_ms < time_ms:
        spec.on_tick(store, time_ms)
    spec.on_block(store, signed)
    slot = signed.message.slot
    if slot == spec.compute_start_slot_at_epoch(spec.compute_epoch_at_slot(slot)):
        checkpoint = spec.Checkpoint(
            epoch=spec.compute_epoch_at_slot(slot), root=signed.message.hash_tree_root()
        )
        spec.store_target_checkpoint_state(store, checkpoint)


def build_heze_store(spec, phases, state):
    """
    Build a store from genesis through the last Heze slot with full
    participation, importing every block and the registration payload through
    fork choice. The late validators register in the payload of the block
    before the last slot of epoch F - 3, which the next block processes.
    Return the PQ spec, the store, the chain state and the late validators.
    """
    post_spec = get_copy_of_spec(phases[PQ])
    enable_cross_fork_dispatch(spec, post_spec)
    late = [index for index in range(len(state.validators)) if is_late(index)]
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if not is_late(i)])
    for index in late:
        state.validators[index].withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )

    heze_store, _ = get_genesis_forkchoice_store_and_block(spec, state)
    fields = {name: getattr(heze_store, name) for name in heze_store.__dataclass_fields__}
    store = post_spec.Store(**fields)

    registration_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH - 2) - 1
    fork_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH)
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[
                spec.ValidatorPQRegistrationRequest(
                    source_address=ADDRESS,
                    validator_pubkey=state.validators[index].pubkey,
                    pq_data=get_registration_pq_data(xmss_pubkeys[index], get_vrf_root(index)),
                )
                for index in late
            ]
        )
    )
    parent_bid = None
    while state.slot < fork_slot - 1:
        block = build_empty_block_for_next_slot(spec, state)
        if block.slot == registration_slot - 1:
            # This block's payload carries the registration requests
            block.body.signed_execution_payload_bid.message.execution_requests_root = (
                spec.hash_tree_root(requests)
            )
            envelope = commit_bid_to_execution_payload(spec, state, block, requests)
            parent_bid = block.body.signed_execution_payload_bid.message.copy()
        elif block.slot == registration_slot:
            # This block builds on its parent's full payload and processes its requests
            block.body.signed_execution_payload_bid.message.parent_block_hash = (
                parent_bid.block_hash
            )
            block.body.parent_execution_requests = requests
        signed = state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True, block=block
        )
        import_block(spec, store, signed)
        if signed.message.slot == registration_slot - 1:
            envelope.beacon_block_root = signed.message.hash_tree_root()
            spec.on_execution_payload_envelope(
                store, sign_execution_payload_envelope(spec, state, signed, envelope)
            )
    stamps = {r.validator_index: r.slot for r in state.validator_pq_registrations}
    assert all(stamps[index] == registration_slot for index in late)
    return post_spec, store, state, late


def assert_late_keys_only_in_head_state(post_spec, store, late):
    """
    The head state holds every late validator's registered key. The justified
    and finalized checkpoint states, from blocks before the upgrade, hold its
    derived key and exit it at the upgrade.
    """
    head_root = post_spec.get_head(store).root
    head_state = post_spec.get_head_state(store)
    for index in late:
        assert head_state.validators[index].pubkey == xmss_pubkeys[index]
        assert head_state.validators[index].exit_epoch == post_spec.FAR_FUTURE_EPOCH
    for checkpoint in (store.justified_checkpoint, store.finalized_checkpoint):
        assert checkpoint.epoch < FORK_EPOCH
        assert checkpoint.root != head_root
        checkpoint_state = post_spec.get_checkpoint_state(store, checkpoint)
        for index in late:
            validator = checkpoint_state.validators[index]
            bls_pubkey = store.block_states[checkpoint.root].validators[index].pubkey
            assert validator.pubkey == post_spec.compute_legacy_xmss_pubkey(bls_pubkey)
            assert validator.exit_epoch == FORK_EPOCH


def assert_valid(post_spec, store, **message):
    result, reason = run_validate_gossip(
        post_spec, seen=get_seen(post_spec), store=store, **message
    )
    assert result == "valid", reason


def validate_late_signer_messages(post_spec, store, chain_state, late):
    """
    A block of the upgrade epoch proposed by a late validator, and an attester
    and a proposer slashing of a late validator, all signed with its
    registered key, pass gossip validation. ``chain_state`` is the state of
    the head block, at or after the upgrade.
    """
    head_root = post_spec.get_head(store).root
    head_state = post_spec.get_head_state(store)
    culprit = late[0]
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)

    # A block of the upgrade epoch whose proposer is a late validator
    block_state = chain_state.copy()
    for slot in range(int(block_state.slot) + 1, fork_slot + post_spec.SLOTS_PER_EPOCH):
        post_spec.process_slots(block_state, post_spec.Slot(slot))
        if post_spec.get_beacon_proposer_index(block_state) in late:
            break
    else:
        raise AssertionError("no late proposer in the upgrade epoch")
    signed = _state_transition_and_sign_block_at_slot(post_spec, block_state)
    assert signed.message.proposer_index in late
    time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, signed.message.slot)
    assert_valid(post_spec, store, signed_beacon_block=signed, current_time_ms=time_ms)

    # An attester slashing of a late validator, for the upgrade epoch
    attester_domain = post_spec.get_domain(head_state, post_spec.DOMAIN_BEACON_ATTESTER, FORK_EPOCH)

    def indexed(block_root):
        data = post_spec.AttestationData(
            slot=fork_slot,
            index=0,
            beacon_block_root=block_root,
            source=store.justified_checkpoint,
            target=post_spec.Checkpoint(epoch=FORK_EPOCH, root=head_root),
        )
        signing_root = post_spec.compute_signing_root(data, attester_domain)
        return post_spec.IndexedAttestation(
            attesting_indices=[culprit],
            data=data,
            signature=post_spec.XMSSSignatures(
                data=[sign(post_spec, privkeys[culprit], signing_root)]
            ),
        )

    attester_slashing = post_spec.AttesterSlashing(
        attestation_1=indexed(head_root), attestation_2=indexed(post_spec.Root(b"\x11" * 32))
    )
    assert_valid(post_spec, store, attester_slashing=attester_slashing)

    # A proposer slashing of a late validator, for a slot of the upgrade epoch
    proposer_domain = post_spec.get_domain(head_state, post_spec.DOMAIN_BEACON_PROPOSER, FORK_EPOCH)

    def signed_header(body_root):
        header = post_spec.BeaconBlockHeader(
            slot=fork_slot,
            proposer_index=culprit,
            parent_root=head_root,
            state_root=post_spec.Root(b"\x22" * 32),
            body_root=body_root,
        )
        signing_root = post_spec.compute_signing_root(header, proposer_domain)
        return post_spec.SignedBeaconBlockHeader(
            message=header, signature=sign(post_spec, privkeys[culprit], signing_root)
        )

    proposer_slashing = post_spec.ProposerSlashing(
        signed_header_1=signed_header(post_spec.Root(b"\x01" * 32)),
        signed_header_2=signed_header(post_spec.Root(b"\x02" * 32)),
    )
    assert_valid(post_spec, store, proposer_slashing=proposer_slashing)


OVERRIDES = {
    **{
        f"{fork}_FORK_EPOCH": 0
        for fork in ("ALTAIR", "BELLATRIX", "CAPELLA", "DENEB", "ELECTRA", "FULU", "GLOAS", "HEZE")
    },
    "PQ_FORK_EPOCH": FORK_EPOCH,
}


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
def test_gossip_reads_head_state_with_heze_head(spec, phases, state):
    """
    With the head still the last Heze block, a block, an attester slashing
    and a proposer slashing signed with a late validator's registered key
    pass gossip validation, which reads the head state upgraded by
    ``get_head_state``.
    """
    post_spec, store, chain_state, late = build_heze_store(spec, phases, state)
    assert isinstance(store.block_states[post_spec.get_head(store).root], spec.BeaconState)
    assert_late_keys_only_in_head_state(post_spec, store, late)

    upgraded = chain_state.copy()
    spec.process_slots(upgraded, spec.compute_start_slot_at_epoch(FORK_EPOCH))
    upgraded = post_spec.upgrade_to_pq(upgraded)
    validate_late_signer_messages(post_spec, store, upgraded, late)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
def test_gossip_reads_head_state_with_pq_head(spec, phases, state):
    """
    With the first PQ block as head, while the justified and finalized
    checkpoints are still Heze blocks, a block, an attester slashing and a
    proposer slashing signed with a late validator's registered key pass
    gossip validation, which reads the head block's state.
    """
    post_spec, store, chain_state, late = build_heze_store(spec, phases, state)
    fork_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH)
    spec.process_slots(chain_state, fork_slot)
    chain_state = post_spec.upgrade_to_pq(chain_state)
    signed = _state_transition_and_sign_block_at_slot(post_spec, chain_state)
    import_block(post_spec, store, signed)
    head_root = signed.message.hash_tree_root()
    assert post_spec.get_head(store).root == head_root
    assert isinstance(store.block_states[head_root], post_spec.BeaconState)
    assert_late_keys_only_in_head_state(post_spec, store, late)

    validate_late_signer_messages(post_spec, store, chain_state, late)
