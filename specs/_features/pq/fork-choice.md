# PQ -- Fork Choice

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Handlers](#handlers)
  - [Modified `on_block`](#modified-on_block)
  - [Modified `on_attestation`](#modified-on_attestation)
  - [Modified `on_payload_attestation_message`](#modified-on_payload_attestation_message)
- [Helpers](#helpers)
  - [Modified `get_forkchoice_store`](#modified-get_forkchoice_store)
  - [Modified `payload_timeliness`](#modified-payload_timeliness)
  - [Modified `payload_data_availability`](#modified-payload_data_availability)
  - [Modified `get_aggregate_due_ms`](#modified-get_aggregate_due_ms)
  - [New `get_aggregation_cutoff_ms`](#new-get_aggregation_cutoff_ms)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork-choice accompanying the PQ upgrade.

Blocks no longer carry payload attestations, so the votes of the payload
timeliness committee reach fork choice only from the wire. Attestations no
longer carry a signature, so `on_attestation` no longer checks one.

## Handlers

### Modified `on_block`

*[Modified in PQ:EIP8530]*

```python
def on_block(store: Store, signed_block: SignedBeaconBlock) -> None:
    """
    Run ``on_block`` upon receiving a new block.
    """
    block = signed_block.message
    block_root = hash_tree_root(block)

    if block_root in store.blocks:
        return

    assert block.parent_root in store.block_states

    if is_parent_node_full(store, block):
        assert is_payload_verified(store, block.parent_root)

    current_slot = get_current_slot(store)
    assert current_slot >= block.slot

    finalized_slot = compute_start_slot_at_epoch(store.finalized_checkpoint.epoch)
    assert block.slot > finalized_slot
    finalized_checkpoint_block = get_checkpoint_block(
        store,
        block.parent_root,
        store.finalized_checkpoint.epoch,
    )
    assert store.finalized_checkpoint.root == finalized_checkpoint_block

    state = store.block_states[block.parent_root].copy()

    state_transition(state, signed_block, validate_result=True)

    head = get_head(store)
    store.blocks[block_root] = block
    store.block_states[block_root] = state
    # [Modified in PQ:EIP8530]
    store.payload_timeliness_vote[block_root] = [None] * PTC_SIZE_PQ
    # [Modified in PQ:EIP8530]
    store.payload_data_availability_vote[block_root] = [None] * PTC_SIZE_PQ

    # [Modified in PQ:EIP8530]
    # Removed `notify_ptc_messages`

    record_block_timeliness(store, block_root)
    update_proposer_boost_root(store, head.root, block_root)

    update_checkpoints(store, state.current_justified_checkpoint, state.finalized_checkpoint)

    compute_pulled_up_tip(store, block_root)
```

### Modified `on_attestation`

*[Modified in PQ:EIP8530]*

*Note*: An attestation carries no signature, so `on_attestation` does not check
one. Gossip validation checks the signature or `proof` of an attestation from
the wire against the committees of the block it votes for, which are those of
its target. `process_stark` proves the signatures of the attestations in a block
against the committees of that block, so an attestation from a block, whose root
is given as `block_root`, only counts if that block and the target have the same
shuffling for the target epoch. Otherwise, its votes would go to the target's
committee members, who did not sign it.

```python
def on_attestation(
    store: Store,
    attestation: Attestation,
    # [Modified in PQ:EIP8530]
    # Removed `is_from_block`
    # [New in PQ:EIP8530]
    block_root: Root | None = None,
) -> None:
    """
    Run ``on_attestation`` upon receiving a new attestation from either within
    a block or directly on the wire. ``block_root`` is the root of the block
    that includes the attestation, if any.

    An ``attestation`` that is asserted as invalid may be valid at a later time,
    consider scheduling it for later processing in such case.
    """
    # [Modified in PQ:EIP8530]
    validate_on_attestation(store, attestation, block_root is not None)

    # [New in PQ:EIP8530]
    if block_root is not None:
        target = attestation.data.target
        block_dependent_root = get_shuffling_dependent_root(store, block_root, target.epoch)
        target_dependent_root = get_shuffling_dependent_root(store, target.root, target.epoch)
        assert block_dependent_root == target_dependent_root

    store_target_checkpoint_state(store, attestation.data.target)

    target_state = store.checkpoint_states[attestation.data.target]
    # [Modified in PQ:EIP8530]
    attesting_indices = sorted(get_attesting_indices(target_state, attestation))
    assert len(attesting_indices) > 0

    # [Modified in PQ:EIP8530]
    update_latest_messages(store, attesting_indices, attestation)
```

### Modified `on_payload_attestation_message`

*[Modified in PQ:EIP8530]*

*Note*: A payload attestation message now always comes from the wire, so its
slot and signature are always checked. The signature is checked with
`xmss_verify`, since `IndexedPayloadAttestation` is deprecated.

```python
def on_payload_attestation_message(
    store: Store,
    ptc_message: PayloadAttestationMessage,
    # [Modified in PQ:EIP8530]
    # Removed `is_from_block`
) -> None:
    """
    Run ``on_payload_attestation_message`` upon receiving a new payload
    attestation message.
    """
    data = ptc_message.data

    assert data.beacon_block_root in store.block_states
    state = store.block_states[data.beacon_block_root]

    if data.slot != state.slot:
        return

    ptc_indices = []
    ptc = get_ptc(state, data.slot)
    for ptc_index, validator_index in enumerate(ptc):
        if validator_index == ptc_message.validator_index:
            ptc_indices.append(ptc_index)

    assert len(ptc_indices) > 0

    # [Modified in PQ:EIP8530]
    assert data.slot == get_current_slot(store)
    # [New in PQ:EIP8530]
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
    signing_root = compute_signing_root(data, domain)
    pubkey = state.validators[ptc_message.validator_index].pubkey
    # [Modified in PQ:EIP8530]
    assert xmss_verify(pubkey, signing_root, ptc_message.signature)

    payload_timeliness_vote = store.payload_timeliness_vote[data.beacon_block_root]
    payload_data_availability_vote = store.payload_data_availability_vote[data.beacon_block_root]
    for ptc_index in ptc_indices:
        payload_timeliness_vote[ptc_index] = data.payload_present
        payload_data_availability_vote[ptc_index] = data.blob_data_available
```

## Helpers

### Modified `get_forkchoice_store`

*[Modified in PQ:EIP8530]*

```python
def get_forkchoice_store(anchor_state: BeaconState, anchor_block: BeaconBlock) -> Store:
    assert anchor_block.state_root == hash_tree_root(anchor_state)
    anchor_root = hash_tree_root(anchor_block)
    anchor_epoch = get_current_epoch(anchor_state)
    justified_checkpoint = Checkpoint(epoch=anchor_epoch, root=anchor_root)
    finalized_checkpoint = Checkpoint(epoch=anchor_epoch, root=anchor_root)
    genesis_time_ms = seconds_to_milliseconds(anchor_state.genesis_time)
    return Store(
        time_ms=compute_time_at_slot_ms(genesis_time_ms, anchor_state.slot),
        genesis_time_ms=genesis_time_ms,
        justified_checkpoint=justified_checkpoint,
        finalized_checkpoint=finalized_checkpoint,
        unrealized_justified_checkpoint=justified_checkpoint,
        unrealized_finalized_checkpoint=finalized_checkpoint,
        proposer_boost_root=Root(),
        equivocating_indices=set(),
        blocks={anchor_root: anchor_block.copy()},
        block_states={anchor_root: anchor_state.copy()},
        block_timeliness={anchor_root: [True, True]},
        checkpoint_states={justified_checkpoint: anchor_state.copy()},
        latest_messages={},
        unrealized_justifications={anchor_root: justified_checkpoint},
        payloads={},
        # [Modified in PQ:EIP8530]
        payload_timeliness_vote={anchor_root: [None] * PTC_SIZE_PQ},
        # [Modified in PQ:EIP8530]
        payload_data_availability_vote={anchor_root: [None] * PTC_SIZE_PQ},
    )
```

### Modified `payload_timeliness`

*[Modified in PQ:EIP8530]*

*Note*: The threshold is derived from the number of votes the block can receive,
which is the size of its payload timeliness committee. A block from before the
upgrade thus keeps the threshold of its larger committee.

```python
def payload_timeliness(store: Store, root: Root, timely: bool) -> bool:
    """
    Return whether the execution payload for the beacon block with root ``root``
    is considered ``timely`` (or not, when ``timely`` is ``False``), taking into
    consideration local availability and PTC votes.
    """
    # The beacon block root must be known
    assert root in store.payload_timeliness_vote

    # If the payload is not locally available, the payload
    # is not considered available regardless of the PTC vote
    if not is_payload_verified(store, root):
        return not timely

    votes = [bool(vote) for vote in store.payload_timeliness_vote[root] if vote is not None]
    # [Modified in PQ:EIP8530]
    threshold = len(store.payload_timeliness_vote[root]) // PAYLOAD_TIMELY_THRESHOLD_DENOMINATOR
    return sum(vote == timely for vote in votes) > threshold
```

### Modified `payload_data_availability`

*[Modified in PQ:EIP8530]*

*Note*: The threshold is derived as in `payload_timeliness`.

```python
def payload_data_availability(store: Store, root: Root, available: bool) -> bool:
    """
    Return whether the blob data for the beacon block with root ``root`` is
    considered ``available`` (or not, when ``available`` is ``False``), taking into
    consideration local availability and PTC votes.
    """
    # The beacon block root must be known
    assert root in store.payload_data_availability_vote

    # If the payload is not locally available, the blob data
    # is not considered available regardless of the PTC vote
    if not is_payload_verified(store, root):
        return not available

    votes = [bool(vote) for vote in store.payload_data_availability_vote[root] if vote is not None]
    # [Modified in PQ:EIP8530]
    threshold = (
        len(store.payload_data_availability_vote[root]) // DATA_AVAILABILITY_THRESHOLD_DENOMINATOR
    )
    return sum(vote == available for vote in votes) > threshold
```

### Modified `get_aggregate_due_ms`

*[Modified in PQ:EIP8530]*

```python
def get_aggregate_due_ms(
    # [New in PQ:EIP8530]
    position: Uint64,
) -> Uint64:
    """
    Return how many milliseconds into the slot the aggregator at ``position``
    in its aggregation committee broadcasts its aggregate.
    """
    # [New in PQ:EIP8530]
    delay_ms = position * get_slot_component_duration_ms(AGGREGATOR_DELAY_BPS)
    # [Modified in PQ:EIP8530]
    return get_slot_component_duration_ms(AGGREGATE_DUE_BPS_PQ) + delay_ms
```

### New `get_aggregation_cutoff_ms`

*[New in PQ:EIP8530]*

```python
def get_aggregation_cutoff_ms(position: Uint64) -> Uint64:
    """
    Return how many milliseconds into the slot the aggregator at ``position``
    in its aggregation committee stops collecting attestations.
    """
    delay_ms = position * get_slot_component_duration_ms(AGGREGATOR_DELAY_BPS)
    return get_slot_component_duration_ms(AGGREGATION_CUTOFF_BPS) + delay_ms
```
