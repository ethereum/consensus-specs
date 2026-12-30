# Izar -- Fork Choice

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Handlers](#handlers)
  - [Modified `on_block`](#modified-on_block)
  - [Modified `on_payload_attestation_message`](#modified-on_payload_attestation_message)
  - [Modified `on_attester_slashing`](#modified-on_attester_slashing)
  - [Modified `on_proposer_slashing`](#modified-on_proposer_slashing)
- [Helpers](#helpers)
  - [Modified `get_forkchoice_store`](#modified-get_forkchoice_store)
  - [Modified `get_checkpoint_state`](#modified-get_checkpoint_state)
  - [Modified `validate_on_attestation`](#modified-validate_on_attestation)
  - [New `has_payload_vote_margin`](#new-has_payload_vote_margin)
  - [Modified `should_extend_payload`](#modified-should_extend_payload)
  - [New `get_fork_choice_indices`](#new-get_fork_choice_indices)
  - [Modified `get_attestation_score`](#modified-get_attestation_score)
  - [Modified `calculate_committee_fraction`](#modified-calculate_committee_fraction)
  - [Modified `is_head_weak`](#modified-is_head_weak)
  - [Modified `get_slot_committee`](#modified-get_slot_committee)
  - [Modified `get_node_support_between_slots`](#modified-get_node_support_between_slots)
  - [Modified `compute_committee_weight_between_slots`](#modified-compute_committee_weight_between_slots)
  - [Modified `get_equivocation_score`](#modified-get_equivocation_score)
  - [Modified `get_current_target_score`](#modified-get_current_target_score)
  - [Modified `compute_honest_ffg_support_for_current_target`](#modified-compute_honest_ffg_support_for_current_target)
  - [Modified `will_no_conflicting_checkpoint_be_justified`](#modified-will_no_conflicting_checkpoint_be_justified)
  - [Modified `will_current_target_be_justified`](#modified-will_current_target_be_justified)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork-choice accompanying the Izar upgrade.

Blocks no longer carry payload attestations, so the votes of the payload
timeliness committee reach fork choice only from the wire.

Fork choice and fast confirmation count the votes of the core only. Pre-upgrade
blocks and checkpoints keep their pre-upgrade states; for a checkpoint from
before the upgrade, `get_checkpoint_state` advances its block state to the
upgrade epoch and caches it there.

## Handlers

### Modified `on_block`

*[Modified in Izar:EIP8530:EIP8560]*

*Note*: Attester slashings are enabled again.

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

-    if compute_epoch_at_slot(block.slot) >= ATTESTER_SLASHINGS_DISABLED_EPOCH:
-        assert len(block.body.attester_slashings) == 0
-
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
    pubkey = state.validators[ptc_message.validator_index].pubkey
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
+    pubkey = state.validators[ptc_message.validator_index].pubkey
+    assert xmss_verify(pubkey, signing_root, ptc_message.signature)

     payload_timeliness_vote = store.payload_timeliness_vote[data.beacon_block_root]
     payload_data_availability_vote = store.payload_data_availability_vote[data.beacon_block_root]
     for ptc_index in ptc_indices:
         payload_timeliness_vote[ptc_index] = data.payload_present
         payload_data_availability_vote[ptc_index] = data.blob_data_available
```

</details>

### Modified `on_attester_slashing`

*[Modified in Izar:EIP8558]*

*Note*: The signatures are verified against the justified checkpoint state,
since the block state of a justified checkpoint from before the upgrade holds
BLS public keys.

```python
def on_attester_slashing(store: Store, attester_slashing: AttesterSlashing) -> None:
    """
    Run ``on_attester_slashing`` immediately upon receiving a new attester slashing
    from either within a block or directly on the wire.
    """
    attestation_1 = attester_slashing.attestation_1
    attestation_2 = attester_slashing.attestation_2
    assert is_slashable_attestation_data(attestation_1.data, attestation_2.data)
    # [Modified in Izar:EIP8558]
    state = get_checkpoint_state(store, store.justified_checkpoint)
    assert is_valid_indexed_attestation(state, attestation_1)
    assert is_valid_indexed_attestation(state, attestation_2)

    indices = set(attestation_1.attesting_indices).intersection(attestation_2.attesting_indices)
    for index in indices:
        store.equivocating_indices.add(index)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def on_attester_slashing(store: Store, attester_slashing: AttesterSlashing) -> None:
     """
     Run ``on_attester_slashing`` immediately upon receiving a new attester slashing
     from either within a block or directly on the wire.
     """
     attestation_1 = attester_slashing.attestation_1
     attestation_2 = attester_slashing.attestation_2
     assert is_slashable_attestation_data(attestation_1.data, attestation_2.data)
-    state = store.block_states[store.justified_checkpoint.root]
+    state = get_checkpoint_state(store, store.justified_checkpoint)
     assert is_valid_indexed_attestation(state, attestation_1)
     assert is_valid_indexed_attestation(state, attestation_2)

     indices = set(attestation_1.attesting_indices).intersection(attestation_2.attesting_indices)
     for index in indices:
         store.equivocating_indices.add(index)
```

</details>

### Modified `on_proposer_slashing`

*[Modified in Izar:EIP8530:EIP8558]*

*Note*: The signatures are verified against the justified checkpoint state,
since the block state of a justified checkpoint from before the upgrade holds
BLS public keys.

```python
def on_proposer_slashing(store: Store, proposer_slashing: ProposerSlashing) -> None:
    """
    Run ``on_proposer_slashing`` immediately upon receiving a new proposer slashing
    from either within a block or directly on the wire.
    """
    header_1 = proposer_slashing.signed_header_1.message
    header_2 = proposer_slashing.signed_header_2.message

    assert header_1.slot == header_2.slot
    assert header_1.proposer_index == header_2.proposer_index
    assert header_1 != header_2

    # [Modified in Izar:EIP8558]
    state = get_checkpoint_state(store, store.justified_checkpoint)
    assert header_1.proposer_index < len(state.validators)

    proposer = state.validators[header_1.proposer_index]
    for signed_header in (proposer_slashing.signed_header_1, proposer_slashing.signed_header_2):
        domain = get_domain(
            state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(signed_header.message.slot)
        )
        signing_root = compute_signing_root(signed_header.message, domain)
        # [Modified in Izar:EIP8530]
        assert xmss_verify(proposer.pubkey, signing_root, signed_header.signature)

    is_timely = compute_timeliness(store, header_1.slot)[PTC_TIMELINESS_INDEX]
    for header in (header_1, header_2):
        # The root of a beacon block header is the beacon block root
        root = hash_tree_root(header)
        if root not in store.equivocating_proposals:
            store.equivocating_proposals[root] = EquivocatingProposal(
                slot=header.slot,
                proposer_index=header.proposer_index,
                is_timely=is_timely,
            )
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def on_proposer_slashing(store: Store, proposer_slashing: ProposerSlashing) -> None:
     """
     Run ``on_proposer_slashing`` immediately upon receiving a new proposer slashing
     from either within a block or directly on the wire.
     """
     header_1 = proposer_slashing.signed_header_1.message
     header_2 = proposer_slashing.signed_header_2.message

     assert header_1.slot == header_2.slot
     assert header_1.proposer_index == header_2.proposer_index
     assert header_1 != header_2

-    state = store.block_states[store.justified_checkpoint.root]
+    state = get_checkpoint_state(store, store.justified_checkpoint)
     assert header_1.proposer_index < len(state.validators)

     proposer = state.validators[header_1.proposer_index]
     for signed_header in (proposer_slashing.signed_header_1, proposer_slashing.signed_header_2):
         domain = get_domain(
             state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(signed_header.message.slot)
         )
         signing_root = compute_signing_root(signed_header.message, domain)
-        assert bls.Verify(proposer.pubkey, signing_root, signed_header.signature)
+        assert xmss_verify(proposer.pubkey, signing_root, signed_header.signature)

     is_timely = compute_timeliness(store, header_1.slot)[PTC_TIMELINESS_INDEX]
     for header in (header_1, header_2):
         root = hash_tree_root(header)
         if root not in store.equivocating_proposals:
             store.equivocating_proposals[root] = EquivocatingProposal(
                 slot=header.slot,
                 proposer_index=header.proposer_index,
                 is_timely=is_timely,
             )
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
        equivocating_proposals={},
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
         equivocating_proposals={},
     )
```

</details>

### Modified `get_checkpoint_state`

*[Modified in Izar:EIP8558]*

*Note*: If `checkpoint` is from before the upgrade, its state is obtained by
advancing `checkpoint.root` to `IZAR_FORK_EPOCH` (crossing the upgrade inside
`process_slots`) and cached under `(IZAR_FORK_EPOCH, checkpoint.root)`.

```python
def get_checkpoint_state(store: Store, checkpoint: Checkpoint) -> BeaconState:
    # [New in Izar:EIP8558]
    if checkpoint.epoch < IZAR_FORK_EPOCH:
        checkpoint = Checkpoint(epoch=IZAR_FORK_EPOCH, root=checkpoint.root)
        store_target_checkpoint_state(store, checkpoint)
    return store.checkpoint_states[checkpoint]
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_checkpoint_state(store: Store, checkpoint: Checkpoint) -> BeaconState:
+    if checkpoint.epoch < IZAR_FORK_EPOCH:
+        checkpoint = Checkpoint(epoch=IZAR_FORK_EPOCH, root=checkpoint.root)
+        store_target_checkpoint_state(store, checkpoint)
     return store.checkpoint_states[checkpoint]
```

</details>

### Modified `validate_on_attestation`

*[Modified in Izar:EIP8558]*

```python
def validate_on_attestation(store: Store, attestation: Attestation, is_from_block: bool) -> None:
    target = attestation.data.target

    # [New in Izar:EIP8558]
    # Attestations with a target before the upgrade are not considered
    assert target.epoch >= IZAR_FORK_EPOCH

    # If the given attestation is not from a beacon block message,
    # we have to check the target epoch scope.
    if not is_from_block:
        validate_target_epoch_against_current_time(store, attestation)

    # Check that the epoch number and slot number are matching.
    assert target.epoch == compute_epoch_at_slot(attestation.data.slot)

    # Attestation target must be for a known block. If target block
    # is unknown, delay consideration until block is found.
    assert target.root in store.blocks

    # Attestations must be for a known block. If block
    # is unknown, delay consideration until the block is found.
    assert attestation.data.beacon_block_root in store.blocks
    # Attestations must not be for blocks in the future.
    # If not, the attestation should not be considered.
    block_slot = store.blocks[attestation.data.beacon_block_root].slot
    assert block_slot <= attestation.data.slot

    assert attestation.data.index in [0, 1]
    if block_slot == attestation.data.slot:
        assert attestation.data.index == 0
    # If attesting for a full node, the payload must be known
    if attestation.data.index == 1:
        assert is_payload_verified(store, attestation.data.beacon_block_root)

    # LMD vote must be consistent with FFG vote target
    assert target.root == get_checkpoint_block(
        store, attestation.data.beacon_block_root, target.epoch
    )

    # Attestations can only affect the fork-choice of subsequent slots.
    # Delay consideration in the fork-choice until their slot is in the past.
    assert get_current_slot(store) >= attestation.data.slot + 1
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def validate_on_attestation(store: Store, attestation: Attestation, is_from_block: bool) -> None:
     target = attestation.data.target
+
+    assert target.epoch >= IZAR_FORK_EPOCH

     if not is_from_block:
         validate_target_epoch_against_current_time(store, attestation)

     assert target.epoch == compute_epoch_at_slot(attestation.data.slot)

     assert target.root in store.blocks

     assert attestation.data.beacon_block_root in store.blocks
     block_slot = store.blocks[attestation.data.beacon_block_root].slot
     assert block_slot <= attestation.data.slot

     assert attestation.data.index in [0, 1]
     if block_slot == attestation.data.slot:
         assert attestation.data.index == 0
     if attestation.data.index == 1:
         assert is_payload_verified(store, attestation.data.beacon_block_root)

     assert target.root == get_checkpoint_block(
         store, attestation.data.beacon_block_root, target.epoch
     )

     assert get_current_slot(store) >= attestation.data.slot + 1
```

</details>

### New `has_payload_vote_margin`

*[New in Izar:EIP8558]*

```python
def has_payload_vote_margin(votes: Sequence[Boolean | None]) -> bool:
    """
    Return whether the votes in favor exceed those against by more than
    ``PROPOSER_SCORE_BOOST`` percent of ``votes``.
    """
    score = 0
    for vote in votes:
        if vote is None:
            continue
        if vote:
            score += 1
        else:
            score -= 1
    return score > len(votes) * PROPOSER_SCORE_BOOST // 100
```

### Modified `should_extend_payload`

*[Modified in Izar:EIP8558]*

*Note*: Blocks no longer carry PTC votes, so a PTC member can equivocate to
overrule a proposer that built on the empty payload. The PTC view therefore
overrules the proposer only with a margin, see `has_payload_vote_margin`.

```python
def should_extend_payload(store: Store, root: Root) -> bool:
    assert store.blocks[root].slot + 1 == get_current_slot(store)
    if not is_payload_verified(store, root):
        return False
    proposer_root = store.proposer_boost_root
    payload_is_timely = (
        payload_timeliness(store, root, timely=True)
        # [New in Izar:EIP8558]
        and has_payload_vote_margin(store.payload_timeliness_vote[root])
    )
    payload_data_is_available = (
        payload_data_availability(store, root, available=True)
        # [New in Izar:EIP8558]
        and has_payload_vote_margin(store.payload_data_availability_vote[root])
    )
    return (
        (payload_is_timely and payload_data_is_available)
        or proposer_root == Root()
        or store.blocks[proposer_root].parent_root != root
        or is_parent_node_full(store, store.blocks[proposer_root])
    )
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def should_extend_payload(store: Store, root: Root) -> bool:
     assert store.blocks[root].slot + 1 == get_current_slot(store)
     if not is_payload_verified(store, root):
         return False
     proposer_root = store.proposer_boost_root
-    payload_is_timely = payload_timeliness(store, root, timely=True)
-    payload_data_is_available = payload_data_availability(store, root, available=True)
+    payload_is_timely = (
+        payload_timeliness(store, root, timely=True)
+        and has_payload_vote_margin(store.payload_timeliness_vote[root])
+    )
+    payload_data_is_available = (
+        payload_data_availability(store, root, available=True)
+        and has_payload_vote_margin(store.payload_data_availability_vote[root])
+    )
     return (
         (payload_is_timely and payload_data_is_available)
         or proposer_root == Root()
         or store.blocks[proposer_root].parent_root != root
         or is_parent_node_full(store, store.blocks[proposer_root])
     )
```

</details>

### New `get_fork_choice_indices`

*[New in Izar:EIP8558]*

*Note*: Fork choice counts the latest messages of the core only.

```python
def get_fork_choice_indices(state: BeaconState) -> set[ValidatorIndex]:
    """
    Return the validators whose latest messages fork choice counts: the core of
    the epoch of ``state``.
    """
    return set(get_attesting_set(state, get_current_epoch(state)).core)
```

### Modified `get_attestation_score`

*[Modified in Izar:EIP8558]*

```python
def get_attestation_score(store: Store, node: ForkChoiceNode, state: BeaconState) -> Gwei:
    unslashed_and_active_indices = [
        index
        # [Modified in Izar:EIP8558]
        for index in get_fork_choice_indices(state)
        if not state.validators[index].slashed
    ]
    return Gwei(
        sum(
            state.validators[index].effective_balance
            for index in unslashed_and_active_indices
            if (
                index in store.latest_messages
                and index not in store.equivocating_indices
                and is_ancestor(
                    store, get_supported_node(store, store.latest_messages[index]), node
                )
            )
        )
    )
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_attestation_score(store: Store, node: ForkChoiceNode, state: BeaconState) -> Gwei:
     unslashed_and_active_indices = [
         index
-        for index in get_active_validator_indices(state, get_current_epoch(state))
+        for index in get_fork_choice_indices(state)
         if not state.validators[index].slashed
     ]
     return Gwei(
         sum(
             state.validators[index].effective_balance
             for index in unslashed_and_active_indices
             if (
                 index in store.latest_messages
                 and index not in store.equivocating_indices
                 and is_ancestor(
                     store, get_supported_node(store, store.latest_messages[index]), node
                 )
             )
         )
     )
```

</details>

### Modified `calculate_committee_fraction`

*[Modified in Izar:EIP8558]*

*Note*: The fraction is of the stake of the core, whose votes fork choice
counts.

```python
def calculate_committee_fraction(state: BeaconState, committee_percent: Uint64) -> Gwei:
    unslashed_and_active_indices: set[ValidatorIndex] = set()
    # [Modified in Izar:EIP8558]
    for index in get_fork_choice_indices(state):
        if not state.validators[index].slashed:
            unslashed_and_active_indices.add(index)
    total_balance = get_total_balance(state, unslashed_and_active_indices)
    committee_weight = total_balance // Uint64(SLOTS_PER_EPOCH)
    return (committee_weight * committee_percent) // 100
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def calculate_committee_fraction(state: BeaconState, committee_percent: Uint64) -> Gwei:
     unslashed_and_active_indices: set[ValidatorIndex] = set()
-    for index in get_active_validator_indices(state, get_current_epoch(state)):
+    for index in get_fork_choice_indices(state):
         if not state.validators[index].slashed:
             unslashed_and_active_indices.add(index)
     total_balance = get_total_balance(state, unslashed_and_active_indices)
     committee_weight = total_balance // Uint64(SLOTS_PER_EPOCH)
     return (committee_weight * committee_percent) // 100
```

</details>

### Modified `is_head_weak`

*[Modified in Izar:EIP8558]*

```python
def is_head_weak(store: Store, head_root: Root) -> bool:
    # Calculate weight threshold for weak head
    justified_state = get_checkpoint_state(store, store.justified_checkpoint)
    reorg_threshold = calculate_committee_fraction(justified_state, REORG_HEAD_WEIGHT_THRESHOLD)

    # Compute head weight including equivocations
    head_state = store.block_states[head_root]
    head_block = store.blocks[head_root]
    epoch = compute_epoch_at_slot(head_block.slot)
    head_node = ForkChoiceNode(root=head_root, payload_status=PAYLOAD_STATUS_PENDING)
    head_weight = get_attestation_score(store, head_node, justified_state)
    # [New in Izar:EIP8558]
    voters = get_fork_choice_indices(justified_state)
    for index in range(get_committee_count_per_slot(head_state, epoch)):
        committee = get_beacon_committee(head_state, head_block.slot, CommitteeIndex(index))
        head_weight += Gwei(
            sum(
                justified_state.validators[index].effective_balance
                for index in committee
                # [Modified in Izar:EIP8558]
                if index in store.equivocating_indices and index in voters
            )
        )

    return head_weight < reorg_threshold
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def is_head_weak(store: Store, head_root: Root) -> bool:
     justified_state = get_checkpoint_state(store, store.justified_checkpoint)
     reorg_threshold = calculate_committee_fraction(justified_state, REORG_HEAD_WEIGHT_THRESHOLD)

     head_state = store.block_states[head_root]
     head_block = store.blocks[head_root]
     epoch = compute_epoch_at_slot(head_block.slot)
     head_node = ForkChoiceNode(root=head_root, payload_status=PAYLOAD_STATUS_PENDING)
     head_weight = get_attestation_score(store, head_node, justified_state)
+    voters = get_fork_choice_indices(justified_state)
     for index in range(get_committee_count_per_slot(head_state, epoch)):
         committee = get_beacon_committee(head_state, head_block.slot, CommitteeIndex(index))
         head_weight += Gwei(
             sum(
                 justified_state.validators[index].effective_balance
                 for index in committee
-                if index in store.equivocating_indices
+                if index in store.equivocating_indices and index in voters
             )
         )

     return head_weight < reorg_threshold
```

</details>

### Modified `get_slot_committee`

*[Modified in Izar:EIP8558]*

*Note*: A state holds only three epochs of attesting sets, so the committees of
a slot are read from the head's ancestor at that slot, processed to the slot's
epoch if needed.

```python
def get_slot_committee(store: Store, slot: Slot) -> set[ValidatorIndex]:
    """
    Return participants of all committees in ``slot``.
    """
    # [Modified in Izar:EIP8558]
    epoch = compute_epoch_at_slot(slot)
    ancestor = get_ancestor(store, get_head(store), slot)
    shuffling_source = store.block_states[ancestor.root]
    if get_current_epoch(shuffling_source) < epoch:
        shuffling_source = shuffling_source.copy()
        process_slots(shuffling_source, compute_start_slot_at_epoch(epoch))
    committees_count = get_committee_count_per_slot(shuffling_source, epoch)
    participants: set[ValidatorIndex] = set()
    for i in range(committees_count):
        participants.update(get_beacon_committee(shuffling_source, slot, CommitteeIndex(i)))
    return participants
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_slot_committee(store: Store, slot: Slot) -> set[ValidatorIndex]:
     """
     Return participants of all committees in ``slot``.
     """
-    head = get_head(store).root
-    shuffling_source = store.block_states[head]
-    committees_count = get_committee_count_per_slot(shuffling_source, compute_epoch_at_slot(slot))
+    epoch = compute_epoch_at_slot(slot)
+    ancestor = get_ancestor(store, get_head(store), slot)
+    shuffling_source = store.block_states[ancestor.root]
+    if get_current_epoch(shuffling_source) < epoch:
+        shuffling_source = shuffling_source.copy()
+        process_slots(shuffling_source, compute_start_slot_at_epoch(epoch))
+    committees_count = get_committee_count_per_slot(shuffling_source, epoch)
     participants: set[ValidatorIndex] = set()
     for i in range(committees_count):
         participants.update(get_beacon_committee(shuffling_source, slot, CommitteeIndex(i)))
     return participants
```

</details>

### Modified `get_node_support_between_slots`

*[Modified in Izar:EIP8558]*

*Note*: Only validators whose votes fork choice counts are included.

```python
def get_node_support_between_slots(
    store: Store,
    balance_source: BeaconState,
    nodes: set[ForkChoiceNode],
    start_slot: Slot,
    end_slot: Slot,
) -> Gwei:
    """
    Return support of any of the ``nodes`` by validators assigned to slots
    between ``start_slot`` and ``end_slot`` (inclusive of both).
    """
    participants: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        participants.update(get_slot_committee(store, Slot(slot)))

    # [Modified in Izar:EIP8558]
    # Keep validators whose votes fork choice counts, also filter out slashed validators
    voters = get_fork_choice_indices(balance_source)
    unslashed_and_active_indices = [
        index
        for index in participants
        if not balance_source.validators[index].slashed and index in voters
    ]

    return Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in unslashed_and_active_indices
            # Check that validator has voted in the support of any of the nodes
            # and has not been slashed
            if (
                index in store.latest_messages
                and get_supported_node(store, store.latest_messages[index]) in nodes
                and index not in store.equivocating_indices
            )
        )
    )
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_node_support_between_slots(
     store: Store,
     balance_source: BeaconState,
     nodes: set[ForkChoiceNode],
     start_slot: Slot,
     end_slot: Slot,
 ) -> Gwei:
     """
     Return support of any of the ``nodes`` by validators assigned to slots
     between ``start_slot`` and ``end_slot`` (inclusive of both).
     """
     participants: set[ValidatorIndex] = set()
     for slot in range(start_slot, end_slot + 1):
         participants.update(get_slot_committee(store, Slot(slot)))

+    voters = get_fork_choice_indices(balance_source)
     unslashed_and_active_indices = [
         index
         for index in participants
-        if (
-            not balance_source.validators[index].slashed
-            and is_active_validator(
-                balance_source.validators[index], get_current_epoch(balance_source)
-            )
-        )
+        if not balance_source.validators[index].slashed and index in voters
     ]

     return Gwei(
         sum(
             balance_source.validators[index].effective_balance
             for index in unslashed_and_active_indices
             if (
                 index in store.latest_messages
                 and get_supported_node(store, store.latest_messages[index]) in nodes
                 and index not in store.equivocating_indices
             )
         )
     )
```

</details>

### Modified `compute_committee_weight_between_slots`

*[Modified in Izar:EIP8558]*

*Note*: The shortcut for a whole epoch is removed, since the epoch's total
includes the orbit.

```python
def compute_committee_weight_between_slots(
    store: Store,
    balance_source: BeaconState,
    start_slot: Slot,
    end_slot: Slot,
) -> Gwei:
    """
    Compute total weight of committees
    between ``start_slot`` and ``end_slot`` (inclusive of both).
    """

    # Sanity check
    if start_slot > end_slot:
        return Gwei(0)

    # [Modified in Izar:EIP8558]
    # Removed the shortcut for a range that covers an entire epoch

    # Get indices of validators assigned to committees between the slots
    participants: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        participants.update(get_slot_committee(store, Slot(slot)))

    # [Modified in Izar:EIP8558]
    # Keep the validators whose votes fork choice counts
    voters = get_fork_choice_indices(balance_source)
    active_participants = participants.intersection(voters)

    # Return total balance of the participants
    return get_total_balance(balance_source, active_participants)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def compute_committee_weight_between_slots(
-    store: Store, balance_source: BeaconState, start_slot: Slot, end_slot: Slot
+    store: Store,
+    balance_source: BeaconState,
+    start_slot: Slot,
+    end_slot: Slot,
 ) -> Gwei:
     """
     Compute total weight of committees
     between ``start_slot`` and ``end_slot`` (inclusive of both).
     """

     if start_slot > end_slot:
         return Gwei(0)

-    if is_full_validator_set_covered(start_slot, end_slot):
-        return get_total_active_balance(balance_source)

     participants: set[ValidatorIndex] = set()
     for slot in range(start_slot, end_slot + 1):
         participants.update(get_slot_committee(store, Slot(slot)))

-    active_participants: set[ValidatorIndex] = set()
-    current_epoch = get_current_epoch(balance_source)
-    for index in participants:
-        if is_active_validator(balance_source.validators[index], current_epoch):
-            active_participants.add(index)
+    voters = get_fork_choice_indices(balance_source)
+    active_participants = participants.intersection(voters)

     return get_total_balance(balance_source, active_participants)
```

</details>

### Modified `get_equivocation_score`

*[Modified in Izar:EIP8558]*

```python
def get_equivocation_score(
    store: Store,
    balance_source: BeaconState,
    start_slot: Slot,
    end_slot: Slot,
) -> Gwei:
    """
    Return total weight of equivocating participants of all committees
    in the slots between ``start_slot`` and ``end_slot`` (inclusive of both).
    """
    committee_indices: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        committee_indices.update(get_slot_committee(store, Slot(slot)))

    # [Modified in Izar:EIP8558]
    # Keep equivocating validators whose votes fork choice counts
    voters = get_fork_choice_indices(balance_source)
    active_equivocating_indices = [
        index
        for index in committee_indices.intersection(store.equivocating_indices)
        if index in voters
    ]

    return Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in active_equivocating_indices
        )
    )
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_equivocation_score(
     store: Store,
     balance_source: BeaconState,
     start_slot: Slot,
     end_slot: Slot,
 ) -> Gwei:
     """
     Return total weight of equivocating participants of all committees
     in the slots between ``start_slot`` and ``end_slot`` (inclusive of both).
     """
     committee_indices: set[ValidatorIndex] = set()
     for slot in range(start_slot, end_slot + 1):
         committee_indices.update(get_slot_committee(store, Slot(slot)))

+    voters = get_fork_choice_indices(balance_source)
     active_equivocating_indices = [
         index
         for index in committee_indices.intersection(store.equivocating_indices)
-        if is_active_validator(balance_source.validators[index], get_current_epoch(balance_source))
+        if index in voters
     ]

     return Gwei(
         sum(
             balance_source.validators[index].effective_balance
             for index in active_equivocating_indices
         )
     )
```

</details>

### Modified `get_current_target_score`

*[Modified in Izar:EIP8558]*

*Note*: Justification counts the core only, so fast confirmation's FFG estimates
count the core only.

```python
def get_current_target_score(store: Store) -> Gwei:
    """
    Return the estimate of FFG support of the current epoch target by using
    LMD-GHOST votes.
    """
    target = get_current_target(store)
    state = get_pulled_up_head_state(store)
    unslashed_and_active_indices = [
        index
        # [Modified in Izar:EIP8558]
        for index in get_fork_choice_indices(state)
        if not state.validators[index].slashed
    ]
    return Gwei(
        sum(
            state.validators[index].effective_balance
            for index in unslashed_and_active_indices
            if (
                index in store.latest_messages
                and index not in store.equivocating_indices
                and target
                == get_checkpoint_for_block(
                    store,
                    store.latest_messages[index].root,
                    get_latest_message_epoch(store.latest_messages[index]),
                )
            )
        )
    )
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_current_target_score(store: Store) -> Gwei:
     """
-    Return the estimate of FFG support of the current epoch target by using LMD-GHOST votes.
+    Return the estimate of FFG support of the current epoch target by using
+    LMD-GHOST votes.
     """
     target = get_current_target(store)
     state = get_pulled_up_head_state(store)
     unslashed_and_active_indices = [
         index
-        for index in get_active_validator_indices(state, get_current_epoch(state))
+        for index in get_fork_choice_indices(state)
         if not state.validators[index].slashed
     ]
     return Gwei(
         sum(
             state.validators[index].effective_balance
             for index in unslashed_and_active_indices
             if (
                 index in store.latest_messages
                 and index not in store.equivocating_indices
                 and target
                 == get_checkpoint_for_block(
                     store,
                     store.latest_messages[index].root,
                     get_latest_message_epoch(store.latest_messages[index]),
                 )
             )
         )
     )
```

</details>

### Modified `compute_honest_ffg_support_for_current_target`

*[Modified in Izar:EIP8558]*

```python
def compute_honest_ffg_support_for_current_target(store: Store) -> Gwei:
    """
    Compute honest FFG support of the current epoch target.
    """
    current_slot = get_current_slot(store)
    current_epoch = compute_epoch_at_slot(current_slot)
    balance_source = get_pulled_up_head_state(store)
    # [Modified in Izar:EIP8558]
    total_active_balance = get_total_core_balance(balance_source)

    # Compute FFG support for the target
    ffg_support_for_checkpoint = get_current_target_score(store)

    # Compute the total FFG weight up to, but excluding, the current slot
    ffg_weight_till_now = compute_committee_weight_between_slots(
        store, balance_source, compute_start_slot_at_epoch(current_epoch), current_slot - 1
    )

    # Compute remaining honest FFG weight
    remaining_ffg_weight = total_active_balance - ffg_weight_till_now
    remaining_honest_ffg_weight = (
        remaining_ffg_weight // 100 * (100 - CONFIRMATION_BYZANTINE_THRESHOLD)
    )

    # Compute potential adversarial weight
    adversarial_weight = compute_adversarial_weight(
        store, balance_source, compute_start_slot_at_epoch(current_epoch), current_slot - 1
    )

    # Compute min honest FFG support
    min_honest_ffg_support = saturating_sub(ffg_support_for_checkpoint, adversarial_weight)

    return min_honest_ffg_support + remaining_honest_ffg_weight
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def compute_honest_ffg_support_for_current_target(store: Store) -> Gwei:
     """
     Compute honest FFG support of the current epoch target.
     """
     current_slot = get_current_slot(store)
     current_epoch = compute_epoch_at_slot(current_slot)
     balance_source = get_pulled_up_head_state(store)
-    total_active_balance = get_total_active_balance(balance_source)
+    total_active_balance = get_total_core_balance(balance_source)

     ffg_support_for_checkpoint = get_current_target_score(store)

     ffg_weight_till_now = compute_committee_weight_between_slots(
         store, balance_source, compute_start_slot_at_epoch(current_epoch), current_slot - 1
     )

     remaining_ffg_weight = total_active_balance - ffg_weight_till_now
     remaining_honest_ffg_weight = (
         remaining_ffg_weight // 100 * (100 - CONFIRMATION_BYZANTINE_THRESHOLD)
     )

     adversarial_weight = compute_adversarial_weight(
         store, balance_source, compute_start_slot_at_epoch(current_epoch), current_slot - 1
     )

     min_honest_ffg_support = saturating_sub(ffg_support_for_checkpoint, adversarial_weight)

     return min_honest_ffg_support + remaining_honest_ffg_weight
```

</details>

### Modified `will_no_conflicting_checkpoint_be_justified`

*[Modified in Izar:EIP8558]*

```python
def will_no_conflicting_checkpoint_be_justified(store: Store) -> bool:
    """
    Return ``True`` if and only if no checkpoint conflicting with the current
    target can ever be justified.
    """

    # If the target is unrealized justified then no conflicting checkpoint can be justified
    if get_current_target(store) == store.unrealized_justified_checkpoint:
        return True

    state = get_pulled_up_head_state(store)
    # [Modified in Izar:EIP8558]
    total_core_balance = get_total_core_balance(state)
    honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
    return 3 * honest_ffg_support > 1 * total_core_balance
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def will_no_conflicting_checkpoint_be_justified(store: Store) -> bool:
     """
-    Return ``True`` if and only if no checkpoint conflicting with the current target can ever be justified.
+    Return ``True`` if and only if no checkpoint conflicting with the current
+    target can ever be justified.
     """

     if get_current_target(store) == store.unrealized_justified_checkpoint:
         return True

     state = get_pulled_up_head_state(store)
-    total_active_balance = get_total_active_balance(state)
+    total_core_balance = get_total_core_balance(state)
     honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
-    return 3 * honest_ffg_support > 1 * total_active_balance
+    return 3 * honest_ffg_support > 1 * total_core_balance
```

</details>

### Modified `will_current_target_be_justified`

*[Modified in Izar:EIP8558]*

```python
def will_current_target_be_justified(store: Store) -> bool:
    """
    Return ``True`` if and only if the current target will eventually be
    justified.
    """
    state = get_pulled_up_head_state(store)
    # [Modified in Izar:EIP8558]
    total_core_balance = get_total_core_balance(state)
    honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
    return 3 * honest_ffg_support >= 2 * total_core_balance
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def will_current_target_be_justified(store: Store) -> bool:
     """
-    Return ``True`` if and only if the current target will eventually be justified.
+    Return ``True`` if and only if the current target will eventually be
+    justified.
     """
     state = get_pulled_up_head_state(store)
-    total_active_balance = get_total_active_balance(state)
+    total_core_balance = get_total_core_balance(state)
     honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
-    return 3 * honest_ffg_support >= 2 * total_active_balance
+    return 3 * honest_ffg_support >= 2 * total_core_balance
```

</details>
