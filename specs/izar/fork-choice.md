# Izar -- Fork Choice

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Handlers](#handlers)
  - [Modified `on_block`](#modified-on_block)
  - [Modified `on_payload_attestation_message`](#modified-on_payload_attestation_message)
- [Helpers](#helpers)
  - [Modified `get_forkchoice_store`](#modified-get_forkchoice_store)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork-choice accompanying the Izar upgrade.

Blocks no longer carry payload attestations, so the votes of the payload
timeliness committee reach fork choice only from the wire.

## Handlers

### Modified `on_block`

*[Modified in Izar:EIP8530]*

```python
def on_block(store: Store, signed_block: SignedBeaconBlock) -> None:
    """
    Run ``on_block`` upon receiving a new block.
    """
    block = signed_block.message
    block_root = hash_tree_root(block)

    # Return early if the block is already known
    if block_root in store.blocks:
        return

    # Parent block must be known
    assert block.parent_root in store.block_states

    # If this block builds on the parent's full payload, that payload must
    # have been verified by on_execution_payload_envelope
    if is_parent_node_full(store, block):
        assert is_payload_verified(store, block.parent_root)

    # Blocks cannot be in the future. If they are, their consideration must be delayed until they are in the past.
    current_slot = get_current_slot(store)
    assert current_slot >= block.slot

    # Check that block is later than the finalized epoch slot (optimization to reduce calls to get_ancestor)
    finalized_slot = compute_start_slot_at_epoch(store.finalized_checkpoint.epoch)
    assert block.slot > finalized_slot
    # Check block is a descendant of the finalized block at the checkpoint finalized slot
    finalized_checkpoint_block = get_checkpoint_block(
        store,
        block.parent_root,
        store.finalized_checkpoint.epoch,
    )
    assert store.finalized_checkpoint.root == finalized_checkpoint_block

    # Make a copy of the state to avoid mutability issues
    state = store.block_states[block.parent_root].copy()

    # Check the block is valid and compute the post-state
    state_transition(state, signed_block, validate_result=True)

    # Compute head before applying the block
    head = get_head(store)
    # Add new block to the store
    store.blocks[block_root] = block
    # Add new state for this block to the store
    store.block_states[block_root] = state
    # Add a new PTC voting for this block to the store
    # [Modified in Izar]
    store.payload_timeliness_vote[block_root] = [None] * PTC_SIZE_IZAR
    # [Modified in Izar]
    store.payload_data_availability_vote[block_root] = [None] * PTC_SIZE_IZAR

    # [Modified in Izar:EIP8530]
    # Removed `notify_ptc_messages`

    record_block_timeliness(store, block_root)
    update_proposer_boost_root(store, head.root, block_root)

    # Update checkpoints in store if necessary
    update_checkpoints(store, state.current_justified_checkpoint, state.finalized_checkpoint)

    # Eagerly compute unrealized justification and finality.
    compute_pulled_up_tip(store, block_root)
```

<details>
<summary>Diff from Gloas</summary>

```diff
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
-    store.payload_timeliness_vote[block_root] = [None] * PTC_SIZE
-    store.payload_data_availability_vote[block_root] = [None] * PTC_SIZE
+    store.payload_timeliness_vote[block_root] = [None] * PTC_SIZE_IZAR
+    store.payload_data_availability_vote[block_root] = [None] * PTC_SIZE_IZAR

-    notify_ptc_messages(store, state, block.body.payload_attestations)

     record_block_timeliness(store, block_root)
     update_proposer_boost_root(store, head.root, block_root)

     update_checkpoints(store, state.current_justified_checkpoint, state.finalized_checkpoint)

     compute_pulled_up_tip(store, block_root)
```

</details>

### Modified `on_payload_attestation_message`

*[Modified in Izar:EIP8530]*

*Note*: The signature is checked with `xmss_verify`, since
`IndexedPayloadAttestation` is deprecated.

```python
def on_payload_attestation_message(
    store: Store,
    ptc_message: PayloadAttestationMessage,
    # [Modified in Izar:EIP8530]
    # Removed `is_from_block`
) -> None:
    """
    Run ``on_payload_attestation_message`` upon receiving a new payload
    attestation message directly on the wire.
    """
    data = ptc_message.data

    # PTC attestation must be for a known block. If block is unknown, delay consideration until the block is found
    assert data.beacon_block_root in store.block_states
    state = store.block_states[data.beacon_block_root]

    # PTC votes can only change the vote for their assigned beacon block, return early otherwise
    if data.slot != state.slot:
        return

    # Get all positions of the attester in the PTC
    ptc_indices = []
    ptc = get_ptc(state, data.slot)
    for ptc_index, validator_index in enumerate(ptc):
        if validator_index == ptc_message.validator_index:
            ptc_indices.append(ptc_index)

    # Check that the attester is from the PTC
    assert len(ptc_indices) > 0

    # Check that the attestation is for the current slot
    assert data.slot == get_current_slot(store)
    # Verify the signature
    # [Modified in Izar:EIP8530]
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
    signing_root = compute_signing_root(data, domain)
    pubkey = get_validator_signing_pubkey(
        state, ptc_message.validator_index, compute_epoch_at_slot(data.slot)
    )
    assert xmss_verify(pubkey, signing_root, ptc_message.signature)

    # Update the votes for the block
    payload_timeliness_vote = store.payload_timeliness_vote[data.beacon_block_root]
    payload_data_availability_vote = store.payload_data_availability_vote[data.beacon_block_root]
    for ptc_index in ptc_indices:
        payload_timeliness_vote[ptc_index] = data.payload_present
        payload_data_availability_vote[ptc_index] = data.blob_data_available
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def on_payload_attestation_message(
-    store: Store, ptc_message: PayloadAttestationMessage, is_from_block: bool = False
+    store: Store,
+    ptc_message: PayloadAttestationMessage,
 ) -> None:
     """
-    Run ``on_payload_attestation_message`` upon receiving a new payload attestation message
-    from either within a block or directly on the wire.
+    Run ``on_payload_attestation_message`` upon receiving a new payload
+    attestation message directly on the wire.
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

-    if not is_from_block:
-        assert data.slot == get_current_slot(store)
-        assert is_valid_indexed_payload_attestation(
-            state,
-            IndexedPayloadAttestation(
-                attesting_indices=PayloadTimelinessCommitteeIndices(
-                    data=[ptc_message.validator_index]
-                ),
-                data=data,
-                signature=ptc_message.signature,
-            ),
-        )
+    assert data.slot == get_current_slot(store)
+    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
+    signing_root = compute_signing_root(data, domain)
+    pubkey = get_validator_signing_pubkey(
+        state, ptc_message.validator_index, compute_epoch_at_slot(data.slot)
+    )
+    assert xmss_verify(pubkey, signing_root, ptc_message.signature)

     payload_timeliness_vote = store.payload_timeliness_vote[data.beacon_block_root]
     payload_data_availability_vote = store.payload_data_availability_vote[data.beacon_block_root]
     for ptc_index in ptc_indices:
         payload_timeliness_vote[ptc_index] = data.payload_present
         payload_data_availability_vote[ptc_index] = data.blob_data_available
```

</details>

## Helpers

### Modified `get_forkchoice_store`

*[Modified in Izar]*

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
        # [Modified in Izar]
        payload_timeliness_vote={anchor_root: [None] * PTC_SIZE_IZAR},
        # [Modified in Izar]
        payload_data_availability_vote={anchor_root: [None] * PTC_SIZE_IZAR},
    )
```

<details>
<summary>Diff from Gloas</summary>

```diff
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
-        payload_timeliness_vote={anchor_root: [None] * PTC_SIZE},
-        payload_data_availability_vote={anchor_root: [None] * PTC_SIZE},
+        payload_timeliness_vote={anchor_root: [None] * PTC_SIZE_IZAR},
+        payload_data_availability_vote={anchor_root: [None] * PTC_SIZE_IZAR},
     )
```

</details>
