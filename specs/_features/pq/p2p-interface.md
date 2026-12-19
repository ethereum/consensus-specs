# PQ -- Networking

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [Modified `compute_fork_version`](#modified-compute_fork_version)
  - [Modified `compute_attestation_subnet_prefix_bits`](#modified-compute_attestation_subnet_prefix_bits)
  - [Modified `compute_subscribed_subnet`](#modified-compute_subscribed_subnet)
  - [Modified `compute_subscribed_subnets`](#modified-compute_subscribed_subnets)
  - [Modified `get_head_state`](#modified-get_head_state)
- [MetaData](#metadata)
- [The gossip domain: gossipsub](#the-gossip-domain-gossipsub)
  - [Topics and messages](#topics-and-messages)
    - [Global topics](#global-topics)
      - [Modified `beacon_block`](#modified-beacon_block)
      - [Modified `attester_slashing`](#modified-attester_slashing)
      - [Modified `proposer_preferences`](#modified-proposer_preferences)
    - [Attestation subnets](#attestation-subnets)
      - [Modified `beacon_attestation_{subnet_id}`](#modified-beacon_attestation_subnet_id)
- [The Req/Resp domain](#the-reqresp-domain)
  - [Messages](#messages)
    - [BeaconBlocksByRange v2](#beaconblocksbyrange-v2)
    - [BeaconBlocksByRoot v2](#beaconblocksbyroot-v2)
    - [BeaconBlocksByHead v1](#beaconblocksbyhead-v1)
    - [ExecutionPayloadEnvelopesByRange v1](#executionpayloadenvelopesbyrange-v1)

<!-- mdformat-toc end -->

## Introduction

This document contains the consensus-layer networking specifications for PQ.

The specification of these changes continues in the same format as the network
specifications of previous upgrades, and assumes them as pre-requisite.

A proposer builds the attestations of its block from the `SingleAttestation`
messages of the one attestation subnet, which every node subscribes to.

## Configs

*[New in PQ:EIP8558]*

| Name                          | Value       |
| ----------------------------- | ----------- |
| `ATTESTATION_SUBNET_COUNT_PQ` | `Uint64(1)` |
| `SUBNETS_PER_NODE_PQ`         | `Uint64(1)` |

*Note*: There is one attestation subnet, `beacon_attestation_0`, which every
node subscribes to (see [attestation subnets](#attestation-subnets)).

## Helpers

### Modified `compute_fork_version`

*[Modified in PQ]*

```python
def compute_fork_version(epoch: Epoch) -> Version:
    """
    Return the fork version at the given ``epoch``.
    """
    # [New in PQ]
    if epoch >= PQ_FORK_EPOCH:
        return PQ_FORK_VERSION
    if epoch >= IZAR_FORK_EPOCH:
        return IZAR_FORK_VERSION
    if epoch >= HEZE_FORK_EPOCH:
        return HEZE_FORK_VERSION
    if epoch >= GLOAS_FORK_EPOCH:
        return GLOAS_FORK_VERSION
    if epoch >= FULU_FORK_EPOCH:
        return FULU_FORK_VERSION
    if epoch >= ELECTRA_FORK_EPOCH:
        return ELECTRA_FORK_VERSION
    if epoch >= DENEB_FORK_EPOCH:
        return DENEB_FORK_VERSION
    if epoch >= CAPELLA_FORK_EPOCH:
        return CAPELLA_FORK_VERSION
    if epoch >= BELLATRIX_FORK_EPOCH:
        return BELLATRIX_FORK_VERSION
    if epoch >= ALTAIR_FORK_EPOCH:
        return ALTAIR_FORK_VERSION
    return GENESIS_FORK_VERSION
```

<details>
<summary>Diff from Izar</summary>

```diff
 def compute_fork_version(epoch: Epoch) -> Version:
     """
     Return the fork version at the given ``epoch``.
     """
+    if epoch >= PQ_FORK_EPOCH:
+        return PQ_FORK_VERSION
     if epoch >= IZAR_FORK_EPOCH:
         return IZAR_FORK_VERSION
     if epoch >= HEZE_FORK_EPOCH:
         return HEZE_FORK_VERSION
     if epoch >= GLOAS_FORK_EPOCH:
         return GLOAS_FORK_VERSION
     if epoch >= FULU_FORK_EPOCH:
         return FULU_FORK_VERSION
     if epoch >= ELECTRA_FORK_EPOCH:
         return ELECTRA_FORK_VERSION
     if epoch >= DENEB_FORK_EPOCH:
         return DENEB_FORK_VERSION
     if epoch >= CAPELLA_FORK_EPOCH:
         return CAPELLA_FORK_VERSION
     if epoch >= BELLATRIX_FORK_EPOCH:
         return BELLATRIX_FORK_VERSION
     if epoch >= ALTAIR_FORK_EPOCH:
         return ALTAIR_FORK_VERSION
     return GENESIS_FORK_VERSION
```

</details>

### Modified `compute_attestation_subnet_prefix_bits`

*[Modified in PQ:EIP8558]*

```python
def compute_attestation_subnet_prefix_bits() -> Uint64:
    """
    Return the number of NodeId bits to use when mapping to a subscribed subnet.
    """
    # [Modified in PQ:EIP8558]
    return ceillog2(ATTESTATION_SUBNET_COUNT_PQ) + ATTESTATION_SUBNET_EXTRA_BITS
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def compute_attestation_subnet_prefix_bits() -> Uint64:
     """
     Return the number of NodeId bits to use when mapping to a subscribed subnet.
     """
-    return ceillog2(ATTESTATION_SUBNET_COUNT) + ATTESTATION_SUBNET_EXTRA_BITS
+    return ceillog2(ATTESTATION_SUBNET_COUNT_PQ) + ATTESTATION_SUBNET_EXTRA_BITS
```

</details>

### Modified `compute_subscribed_subnet`

*[Modified in PQ:EIP8558]*

```python
def compute_subscribed_subnet(node_id: NodeID, epoch: Epoch, index: int) -> SubnetID:
    prefix_bits = int(compute_attestation_subnet_prefix_bits())
    node_id_prefix = node_id >> int(NODE_ID_BITS - prefix_bits)
    node_offset = Uint64(node_id % Uint256(EPOCHS_PER_SUBNET_SUBSCRIPTION))
    permutation_seed = sha256(
        uint_to_bytes(Uint64((epoch + node_offset) // EPOCHS_PER_SUBNET_SUBSCRIPTION))
    )
    permutated_prefix = compute_shuffled_index(
        Uint64(node_id_prefix),
        Uint64(1 << prefix_bits),
        permutation_seed,
    )
    # [Modified in PQ:EIP8558]
    return SubnetID((permutated_prefix + index) % ATTESTATION_SUBNET_COUNT_PQ)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def compute_subscribed_subnet(node_id: NodeID, epoch: Epoch, index: int) -> SubnetID:
     prefix_bits = int(compute_attestation_subnet_prefix_bits())
     node_id_prefix = node_id >> int(NODE_ID_BITS - prefix_bits)
     node_offset = Uint64(node_id % Uint256(EPOCHS_PER_SUBNET_SUBSCRIPTION))
     permutation_seed = sha256(
         uint_to_bytes(Uint64((epoch + node_offset) // EPOCHS_PER_SUBNET_SUBSCRIPTION))
     )
     permutated_prefix = compute_shuffled_index(
         Uint64(node_id_prefix),
         Uint64(1 << prefix_bits),
         permutation_seed,
     )
-    return SubnetID((permutated_prefix + index) % ATTESTATION_SUBNET_COUNT)
+    return SubnetID((permutated_prefix + index) % ATTESTATION_SUBNET_COUNT_PQ)
```

</details>

### Modified `compute_subscribed_subnets`

*[Modified in PQ:EIP8558]*

```python
def compute_subscribed_subnets(node_id: NodeID, epoch: Epoch) -> Sequence[SubnetID]:
    # [Modified in PQ:EIP8558]
    return [
        compute_subscribed_subnet(node_id, epoch, index) for index in range(SUBNETS_PER_NODE_PQ)
    ]
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def compute_subscribed_subnets(node_id: NodeID, epoch: Epoch) -> Sequence[SubnetID]:
-    return [compute_subscribed_subnet(node_id, epoch, index) for index in range(SUBNETS_PER_NODE)]
+    return [
+        compute_subscribed_subnet(node_id, epoch, index) for index in range(SUBNETS_PER_NODE_PQ)
+    ]
```

</details>

### Modified `get_head_state`

*[Modified in PQ:EIP8558]*

*Note*: While the head block is still from before the upgrade, its state has no
attesting sets and holds the pre-upgrade fork version. Advancing it through
`get_checkpoint_state` caches the upgraded state at `(PQ_FORK_EPOCH, head_root)`
once, until the first PQ block becomes head.

```python
def get_head_state(store: Store) -> BeaconState:
    """
    Return the state of the head, processed to ``PQ_FORK_EPOCH`` if the head is
    from before the upgrade.
    """
    head_root = get_head(store).root
    state = store.block_states[head_root]
    # [Modified in PQ:EIP8558]
    if get_current_epoch(state) < PQ_FORK_EPOCH:
        return get_checkpoint_state(
            store, Checkpoint(epoch=get_current_epoch(state), root=head_root)
        )
    return state
```

<details>
<summary>Diff from Izar</summary>

```diff
 def get_head_state(store: Store) -> BeaconState:
     """
-    Return the state of the head, processed to ``IZAR_FORK_EPOCH`` if the head
-    is from before the upgrade.
+    Return the state of the head, processed to ``PQ_FORK_EPOCH`` if the head is
+    from before the upgrade.
     """
     head_root = get_head(store).root
     state = store.block_states[head_root]
-    if get_current_epoch(state) < IZAR_FORK_EPOCH:
-        checkpoint = Checkpoint(epoch=IZAR_FORK_EPOCH, root=head_root)
-        store_target_checkpoint_state(store, checkpoint)
-        return store.checkpoint_states[checkpoint]
+    if get_current_epoch(state) < PQ_FORK_EPOCH:
+        return get_checkpoint_state(
+            store, Checkpoint(epoch=get_current_epoch(state), root=head_root)
+        )
     return state
```

</details>

## MetaData

*[Modified in PQ:EIP8558]*

`Attnets` keeps its length of `ATTESTATION_SUBNET_COUNT` bits, and a node sets
bit 0 only.

## The gossip domain: gossipsub

### Topics and messages

*Note*: A node validates PQ gossip messages once the store reaches
`PQ_FORK_EPOCH`, and MAY queue early messages until then.

#### Global topics

##### Modified `beacon_block`

*[Modified in PQ:EIP8558]*

*Note*: No SSZ type bounds the signatures of a block, so the topic checks them
after decoding with `has_valid_signature_counts`, as block processing does.

```python
def validate_beacon_block_gossip(
    seen: Seen,
    store: Store,
    signed_beacon_block: SignedBeaconBlock,
    current_time_ms: Uint64,
) -> None:
    """
    Validate a SignedBeaconBlock for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    block = signed_beacon_block.message
    bid = block.body.signed_execution_payload_bid.message

    # [IGNORE] The block is the first block with valid signature received for the slot and proposer
    proposer_slot_key = (block.slot, block.proposer_index)
    if proposer_slot_key in seen.proposer_slots:
        raise GossipIgnore("block is not the first valid block for this slot and proposer")

    # [IGNORE] The block is not from a future slot
    # (MAY be queued for processing at the appropriate slot)
    if is_future_slot(store, block.slot, current_time_ms):
        raise GossipIgnore("block is from a future slot")

    # [IGNORE] The block is from a slot greater than the latest finalized slot
    # (MAY choose to validate and store such blocks for additional purposes
    # -- e.g. slashing detection, archive nodes, etc)
    finalized_slot = compute_start_slot_at_epoch(store.finalized_checkpoint.epoch)
    if block.slot <= finalized_slot:
        raise GossipIgnore("block is not from a slot greater than the latest finalized slot")

    # [New in PQ:EIP8558]
    # [REJECT] The block's signature counts are within the limits
    if not has_valid_signature_counts(block.body):
        raise GossipReject("too many signatures")

    # [IGNORE] The block's parent has been seen (via gossip or non-gossip sources)
    # (MAY be queued until parent is retrieved)
    if block.parent_root not in store.blocks:
        raise GossipIgnore("block's parent has not been seen")

    # [REJECT] The block's parent passes validation
    if block.parent_root not in store.block_states:
        raise GossipReject("block's parent is invalid")

    # A rotation may be present only on the parent branch.
    state = store.block_states[block.parent_root]
    if get_current_epoch(state) < PQ_FORK_EPOCH:
        state = get_checkpoint_state(
            store, Checkpoint(epoch=get_current_epoch(state), root=block.parent_root)
        )

    # [REJECT] The proposer index is a valid validator index
    if block.proposer_index >= len(state.validators):
        raise GossipReject("proposer index out of range")

    # [REJECT] The proposer signature is valid
    pubkey = get_validator_signing_pubkey(
        state, block.proposer_index, compute_epoch_at_slot(block.slot)
    )
    domain = get_domain(state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(block.slot))
    signing_root = compute_signing_root(block, domain)
    if not xmss_verify(pubkey, signing_root, signed_beacon_block.signature):
        raise GossipReject("invalid proposer signature")

    # [IGNORE] If the parent block is full, the parent payload is valid
    # (MAY be queued until the parent payload is verified)
    if is_parent_node_full(store, block):
        if not is_payload_verified(store, block.parent_root):
            raise GossipIgnore("parent payload is not verified")

    # [REJECT] The block is from a higher slot than its parent
    if block.slot <= store.blocks[block.parent_root].slot:
        raise GossipReject("block is not from a higher slot than its parent")

    # [REJECT] The current finalized checkpoint is an ancestor of the block
    finalized_epoch = store.finalized_checkpoint.epoch
    finalized_checkpoint_block = get_checkpoint_block(store, block.parent_root, finalized_epoch)
    if finalized_checkpoint_block != store.finalized_checkpoint.root:
        raise GossipReject("finalized checkpoint is not an ancestor of block")

    # [REJECT] The bid's blob KZG commitment count is within the per-epoch limit
    max_blobs = get_blob_parameters(compute_epoch_at_slot(block.slot)).max_blobs_per_block
    if len(bid.blob_kzg_commitments) > max_blobs:
        raise GossipReject("too many blob kzg commitments")

    # [REJECT] The bid's parent equals the block's parent
    if bid.parent_block_root != block.parent_root:
        raise GossipReject("bid's parent does not equal block's parent")

    # [REJECT] The block is proposed by the expected proposer for the slot
    parent_state = store.block_states[block.parent_root].copy()
    process_slots(parent_state, block.slot)
    expected_proposer = get_beacon_proposer_index(parent_state)
    if block.proposer_index != expected_proposer:
        raise GossipReject("block proposer_index does not match expected proposer")

    # [REJECT] If the parent is not full, the bid builds on the parent's execution head
    if not is_parent_node_full(store, block):
        if bid.parent_block_hash != parent_state.latest_block_hash:
            raise GossipReject("bid does not build on the parent's execution head")

    # Mark this block as seen
    seen.proposer_slots.add(proposer_slot_key)
```

<details>
<summary>Diff from Izar</summary>

```diff
 def validate_beacon_block_gossip(
     seen: Seen,
     store: Store,
     signed_beacon_block: SignedBeaconBlock,
     current_time_ms: Uint64,
 ) -> None:
     """
     Validate a SignedBeaconBlock for gossip propagation.
     Raises GossipIgnore or GossipReject on validation failure.
     """
     block = signed_beacon_block.message
     bid = block.body.signed_execution_payload_bid.message

     proposer_slot_key = (block.slot, block.proposer_index)
     if proposer_slot_key in seen.proposer_slots:
         raise GossipIgnore("block is not the first valid block for this slot and proposer")

     if is_future_slot(store, block.slot, current_time_ms):
         raise GossipIgnore("block is from a future slot")

     finalized_slot = compute_start_slot_at_epoch(store.finalized_checkpoint.epoch)
     if block.slot <= finalized_slot:
         raise GossipIgnore("block is not from a slot greater than the latest finalized slot")

+    if not has_valid_signature_counts(block.body):
+        raise GossipReject("too many signatures")
+
     if block.parent_root not in store.blocks:
         raise GossipIgnore("block's parent has not been seen")

     if block.parent_root not in store.block_states:
         raise GossipReject("block's parent is invalid")

-    state = get_head_state(store)
+    state = store.block_states[block.parent_root]
+    if get_current_epoch(state) < PQ_FORK_EPOCH:
+        state = get_checkpoint_state(
+            store, Checkpoint(epoch=get_current_epoch(state), root=block.parent_root)
+        )

     if block.proposer_index >= len(state.validators):
         raise GossipReject("proposer index out of range")

-    proposer = state.validators[block.proposer_index]
+    pubkey = get_validator_signing_pubkey(
+        state, block.proposer_index, compute_epoch_at_slot(block.slot)
+    )
     domain = get_domain(state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(block.slot))
     signing_root = compute_signing_root(block, domain)
-    if not xmss_verify(proposer.pubkey, signing_root, signed_beacon_block.signature):
+    if not xmss_verify(pubkey, signing_root, signed_beacon_block.signature):
         raise GossipReject("invalid proposer signature")

     if is_parent_node_full(store, block):
         if not is_payload_verified(store, block.parent_root):
             raise GossipIgnore("parent payload is not verified")

     if block.slot <= store.blocks[block.parent_root].slot:
         raise GossipReject("block is not from a higher slot than its parent")

     finalized_epoch = store.finalized_checkpoint.epoch
     finalized_checkpoint_block = get_checkpoint_block(store, block.parent_root, finalized_epoch)
     if finalized_checkpoint_block != store.finalized_checkpoint.root:
         raise GossipReject("finalized checkpoint is not an ancestor of block")

     max_blobs = get_blob_parameters(compute_epoch_at_slot(block.slot)).max_blobs_per_block
     if len(bid.blob_kzg_commitments) > max_blobs:
         raise GossipReject("too many blob kzg commitments")

     if bid.parent_block_root != block.parent_root:
         raise GossipReject("bid's parent does not equal block's parent")

     parent_state = store.block_states[block.parent_root].copy()
     process_slots(parent_state, block.slot)
     expected_proposer = get_beacon_proposer_index(parent_state)
     if block.proposer_index != expected_proposer:
         raise GossipReject("block proposer_index does not match expected proposer")

     if not is_parent_node_full(store, block):
         if bid.parent_block_hash != parent_state.latest_block_hash:
             raise GossipReject("bid does not build on the parent's execution head")

     seen.proposer_slots.add(proposer_slot_key)
```

</details>

##### Modified `attester_slashing`

*[Modified in PQ:EIP8558]*

*Note*: The topic rejects an attester slashing with more than
`MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` signatures, which no block could
include, see [Attester slashings](./validator.md#attester-slashings).

```python
def validate_attester_slashing_gossip(
    seen: Seen,
    store: Store,
    attester_slashing: AttesterSlashing,
) -> None:
    """
    Validate an AttesterSlashing for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    attestation_1 = attester_slashing.attestation_1
    attestation_2 = attester_slashing.attestation_2

    attesting_indices_1 = set(attestation_1.attesting_indices)
    attesting_indices_2 = set(attestation_2.attesting_indices)
    slashable_indices = attesting_indices_1.intersection(attesting_indices_2)

    # [New in PQ:EIP8558]
    # [REJECT] The attester slashing carries no more signatures than a block can
    if (
        len(attestation_1.attesting_indices) + len(attestation_2.attesting_indices)
        > MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK
    ):
        raise GossipReject("too many attester slashing signatures")

    # [IGNORE] At least one index in the intersection has not yet been seen
    new_indices = slashable_indices.difference(seen.attester_slashing_indices)
    if len(new_indices) == 0:
        raise GossipIgnore("all attester slashing indices already seen")

    # [REJECT] The attestation data is slashable (double vote or surround vote)
    if not is_slashable_attestation_data(attestation_1.data, attestation_2.data):
        raise GossipReject("attestation data is not slashable")

    # [Modified in PQ:EIP8558]
    state = get_head_state(store)

    # [REJECT] All validator indices in the first indexed attestation are valid
    if any(index >= len(state.validators) for index in attestation_1.attesting_indices):
        raise GossipReject("validator index out of range in indexed attestation 1")

    # [REJECT] All validator indices in the second indexed attestation are valid
    if any(index >= len(state.validators) for index in attestation_2.attesting_indices):
        raise GossipReject("validator index out of range in indexed attestation 2")

    for number, indexed_attestation in enumerate((attestation_1, attestation_2), start=1):
        indices = indexed_attestation.attesting_indices

        # [New in PQ:EIP8558]
        # [REJECT] The indexed attestation has at least one index
        if len(indices) == 0:
            raise GossipReject(f"indexed attestation {number} has no indices")

        # [New in PQ:EIP8558]
        # [REJECT] The indexed attestation indices are sorted and unique
        if list(indices) != sorted(set(indices)):
            raise GossipReject(f"indexed attestation {number} indices are not sorted and unique")

        # [New in PQ:EIP8558]
        # [REJECT] The indexed attestation has one signature for each index
        if len(indexed_attestation.signature) != len(indices):
            raise GossipReject(f"indexed attestation {number} has the wrong number of signatures")

    # [REJECT] At least one validator in the intersection is slashable
    slashable_any = False
    current_epoch = get_current_epoch(state)
    for index in slashable_indices:
        if is_slashable_validator(state.validators[index], current_epoch):
            slashable_any = True
            break
    if not slashable_any:
        raise GossipReject("no slashable validators in intersection")

    # [Modified in PQ:EIP8558]
    # [REJECT] Both indexed attestations have valid signatures
    if not is_valid_slashing_attestation(state, attestation_1):
        raise GossipReject("invalid indexed attestation 1")
    if not is_valid_slashing_attestation(state, attestation_2):
        raise GossipReject("invalid indexed attestation 2")

    # Mark these indices as seen
    seen.attester_slashing_indices.update(slashable_indices)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def validate_attester_slashing_gossip(
     seen: Seen,
     store: Store,
     attester_slashing: AttesterSlashing,
 ) -> None:
     """
     Validate an AttesterSlashing for gossip propagation.
     Raises GossipIgnore or GossipReject on validation failure.
     """
     attestation_1 = attester_slashing.attestation_1
     attestation_2 = attester_slashing.attestation_2

     attesting_indices_1 = set(attestation_1.attesting_indices)
     attesting_indices_2 = set(attestation_2.attesting_indices)
     slashable_indices = attesting_indices_1.intersection(attesting_indices_2)

+    if (
+        len(attestation_1.attesting_indices) + len(attestation_2.attesting_indices)
+        > MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK
+    ):
+        raise GossipReject("too many attester slashing signatures")
+
     new_indices = slashable_indices.difference(seen.attester_slashing_indices)
     if len(new_indices) == 0:
         raise GossipIgnore("all attester slashing indices already seen")

     if not is_slashable_attestation_data(attestation_1.data, attestation_2.data):
         raise GossipReject("attestation data is not slashable")

-    state = store.block_states[get_head(store).root]
+    state = get_head_state(store)

     if any(index >= len(state.validators) for index in attestation_1.attesting_indices):
         raise GossipReject("validator index out of range in indexed attestation 1")

-    if not is_valid_indexed_attestation(state, attestation_1):
-        raise GossipReject("invalid indexed attestation 1")
-
     if any(index >= len(state.validators) for index in attestation_2.attesting_indices):
         raise GossipReject("validator index out of range in indexed attestation 2")

-    if not is_valid_indexed_attestation(state, attestation_2):
-        raise GossipReject("invalid indexed attestation 2")
+    for number, indexed_attestation in enumerate((attestation_1, attestation_2), start=1):
+        indices = indexed_attestation.attesting_indices
+
+        if len(indices) == 0:
+            raise GossipReject(f"indexed attestation {number} has no indices")
+
+        if list(indices) != sorted(set(indices)):
+            raise GossipReject(f"indexed attestation {number} indices are not sorted and unique")
+
+        if len(indexed_attestation.signature) != len(indices):
+            raise GossipReject(f"indexed attestation {number} has the wrong number of signatures")

     slashable_any = False
     current_epoch = get_current_epoch(state)
     for index in slashable_indices:
         if is_slashable_validator(state.validators[index], current_epoch):
             slashable_any = True
             break
     if not slashable_any:
         raise GossipReject("no slashable validators in intersection")

+    if not is_valid_slashing_attestation(state, attestation_1):
+        raise GossipReject("invalid indexed attestation 1")
+    if not is_valid_slashing_attestation(state, attestation_2):
+        raise GossipReject("invalid indexed attestation 2")
+
     seen.attester_slashing_indices.update(slashable_indices)
```

</details>

##### Modified `proposer_preferences`

*[Modified in PQ:EIP8558]*

```python
def validate_proposer_preferences_gossip(
    seen: Seen,
    store: Store,
    signed_proposer_preferences: SignedProposerPreferences,
    current_time_ms: Uint64,
) -> None:
    """
    Validate a SignedProposerPreferences for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    preferences = signed_proposer_preferences.message

    # [IGNORE] These are the first valid preferences seen for this dependent root and slot
    prefs_key = (preferences.proposal_slot, preferences.dependent_root)
    if prefs_key in seen.proposer_preferences:
        raise GossipIgnore("already seen preferences for this dependent root and proposal slot")

    # [IGNORE] The proposal epoch is after the Gloas upgrade
    proposal_epoch = compute_epoch_at_slot(preferences.proposal_slot)
    if proposal_epoch < GLOAS_FORK_EPOCH:
        raise GossipIgnore("proposal epoch is pre-gloas")

    # [Modified in PQ:EIP8558]
    # [IGNORE] The proposal epoch is not the upgrade epoch
    if proposal_epoch == PQ_FORK_EPOCH and PQ_FORK_EPOCH != GENESIS_EPOCH:
        raise GossipIgnore("proposal epoch is the upgrade epoch")

    # [IGNORE] The proposal slot has not started yet
    if is_past_slot(store, preferences.proposal_slot, current_time_ms):
        raise GossipIgnore("proposal slot has already started")

    # [IGNORE] The proposer for the proposal slot is known
    lookahead_start_slot = compute_shuffling_lookahead_start_slot(proposal_epoch)
    if is_future_slot(store, lookahead_start_slot, current_time_ms):
        raise GossipIgnore("proposer for the proposal slot is not yet known")

    # [IGNORE] The dependent block has been seen (via gossip or non-gossip sources)
    # (MAY be queued until block is retrieved)
    if preferences.dependent_root not in store.blocks:
        raise GossipIgnore("dependent block has not been seen")

    # [IGNORE] The dependent block passes validation
    if preferences.dependent_root not in store.block_states:
        raise GossipIgnore("dependent block failed validation")

    # [REJECT] The dependent block's slot is not after the shuffling dependent slot
    dependent_slot = compute_shuffling_dependent_slot(proposal_epoch)
    if store.blocks[preferences.dependent_root].slot > dependent_slot:
        raise GossipReject("dependent block is after the shuffling dependent slot")

    # [IGNORE] The dependent block is a possible dependent block for the proposer lookahead
    if not is_valid_dependent_root(store, preferences.dependent_root, dependent_slot):
        raise GossipIgnore("dependent block is not a possible dependent block")

    state = store.block_states[preferences.dependent_root].copy()
    if state.slot < lookahead_start_slot:
        process_slots(state, lookahead_start_slot)

    # [REJECT] The validator is the proposer for the given slot in the proposer lookahead
    lookahead_index = preferences.proposal_slot - lookahead_start_slot
    if state.proposer_lookahead[lookahead_index] != preferences.validator_index:
        raise GossipReject("validator is not the proposer for the given slot")

    # [REJECT] The signature is valid
    pubkey = get_validator_signing_pubkey(state, preferences.validator_index, proposal_epoch)
    domain = compute_domain(
        DOMAIN_PROPOSER_PREFERENCES,
        compute_fork_version(proposal_epoch),
        state.genesis_validators_root,
    )
    signing_root = compute_signing_root(preferences, domain)
    if not xmss_verify(pubkey, signing_root, signed_proposer_preferences.signature):
        raise GossipReject("invalid proposer preferences signature")

    # Mark these preferences as seen
    seen.proposer_preferences[prefs_key] = preferences
```

<details>
<summary>Diff from Izar</summary>

```diff
 def validate_proposer_preferences_gossip(
     seen: Seen,
     store: Store,
     signed_proposer_preferences: SignedProposerPreferences,
     current_time_ms: Uint64,
 ) -> None:
     """
     Validate a SignedProposerPreferences for gossip propagation.
     Raises GossipIgnore or GossipReject on validation failure.
     """
     preferences = signed_proposer_preferences.message

     prefs_key = (preferences.proposal_slot, preferences.dependent_root)
     if prefs_key in seen.proposer_preferences:
         raise GossipIgnore("already seen preferences for this dependent root and proposal slot")

     proposal_epoch = compute_epoch_at_slot(preferences.proposal_slot)
     if proposal_epoch < GLOAS_FORK_EPOCH:
         raise GossipIgnore("proposal epoch is pre-gloas")

-    if proposal_epoch == IZAR_FORK_EPOCH and IZAR_FORK_EPOCH != GENESIS_EPOCH:
+    if proposal_epoch == PQ_FORK_EPOCH and PQ_FORK_EPOCH != GENESIS_EPOCH:
         raise GossipIgnore("proposal epoch is the upgrade epoch")

     if is_past_slot(store, preferences.proposal_slot, current_time_ms):
         raise GossipIgnore("proposal slot has already started")

     lookahead_start_slot = compute_shuffling_lookahead_start_slot(proposal_epoch)
     if is_future_slot(store, lookahead_start_slot, current_time_ms):
         raise GossipIgnore("proposer for the proposal slot is not yet known")

     if preferences.dependent_root not in store.blocks:
         raise GossipIgnore("dependent block has not been seen")

     if preferences.dependent_root not in store.block_states:
         raise GossipIgnore("dependent block failed validation")

     dependent_slot = compute_shuffling_dependent_slot(proposal_epoch)
     if store.blocks[preferences.dependent_root].slot > dependent_slot:
         raise GossipReject("dependent block is after the shuffling dependent slot")

     if not is_valid_dependent_root(store, preferences.dependent_root, dependent_slot):
         raise GossipIgnore("dependent block is not a possible dependent block")

     state = store.block_states[preferences.dependent_root].copy()
     if state.slot < lookahead_start_slot:
         process_slots(state, lookahead_start_slot)

     lookahead_index = preferences.proposal_slot - lookahead_start_slot
     if state.proposer_lookahead[lookahead_index] != preferences.validator_index:
         raise GossipReject("validator is not the proposer for the given slot")

-    validator = state.validators[preferences.validator_index]
+    pubkey = get_validator_signing_pubkey(state, preferences.validator_index, proposal_epoch)
     domain = compute_domain(
         DOMAIN_PROPOSER_PREFERENCES,
         compute_fork_version(proposal_epoch),
         state.genesis_validators_root,
     )
     signing_root = compute_signing_root(preferences, domain)
-    if not xmss_verify(validator.pubkey, signing_root, signed_proposer_preferences.signature):
+    if not xmss_verify(pubkey, signing_root, signed_proposer_preferences.signature):
         raise GossipReject("invalid proposer preferences signature")

     seen.proposer_preferences[prefs_key] = preferences
```

</details>

#### Attestation subnets

##### Modified `beacon_attestation_{subnet_id}`

*[Modified in PQ:EIP8558]*

Committees are read from the head state processed to the target epoch, since a
state holds only three epochs of attesting sets.

```python
def validate_beacon_attestation_gossip(
    seen: Seen,
    store: Store,
    attestation: SingleAttestation,
    current_time_ms: Uint64,
    subnet_id: SubnetID,
    block_payload_statuses: dict[Root, PayloadValidationStatus],
) -> None:
    """
    Validate a SingleAttestation for gossip propagation on a subnet.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    data = attestation.data
    committee_index = attestation.committee_index
    attester_index = attestation.attester_index
    target_epoch = data.target.epoch

    # [IGNORE] No other valid attestation seen for this target epoch and validator
    attestation_epoch_key = (target_epoch, attester_index)
    if attestation_epoch_key in seen.attestation_validator_epochs:
        raise GossipIgnore("already seen attestation for this epoch and validator")

    # [REJECT] The attestation's data index is 0 or 1
    if data.index > 1:
        raise GossipReject("attestation data index must be 0 or 1")

    # [IGNORE] The block being voted for has been seen (via gossip or non-gossip sources)
    # (MAY be queued until block is retrieved)
    block_root = data.beacon_block_root
    if block_root not in store.blocks:
        raise GossipIgnore("block being voted for has not been seen")

    # [REJECT] The block being voted for passes validation
    if block_root not in store.block_states:
        raise GossipReject("block being voted for failed validation")

    # [Modified in PQ:EIP8558]
    # The epoch checks come before any committee is read
    # [IGNORE] The attestation's slot is not from a future slot
    # (MAY be queued for processing at the appropriate slot)
    if is_future_slot(store, data.slot, current_time_ms):
        raise GossipIgnore("attestation slot is from a future slot")

    # [IGNORE] The attestation's epoch is either the current or previous epoch
    attestation_epoch = compute_epoch_at_slot(data.slot)
    if not is_current_or_previous_epoch(store, attestation_epoch, current_time_ms):
        raise GossipIgnore("attestation epoch is not current or previous epoch")

    # [REJECT] The attestation's epoch matches its target
    if target_epoch != compute_epoch_at_slot(data.slot):
        raise GossipReject("attestation epoch does not match target epoch")

    # [Modified in PQ:EIP8558]
    # [IGNORE] The attestation is for the upgrade epoch or later
    if target_epoch < PQ_FORK_EPOCH:
        raise GossipIgnore("attestation epoch is before the PQ upgrade")

    # [Modified in PQ:EIP8558]
    # The committees of the target epoch, from the head state processed to it
    state = store.block_states[get_head(store).root]
    # [IGNORE] The head state holds the attesting set of the target epoch: the
    # clock disparity admits a target two epochs before the head state's
    if target_epoch + 1 < get_current_epoch(state):
        raise GossipIgnore("attestation epoch is older than the head state's previous epoch")
    if get_current_epoch(state) < target_epoch:
        state = state.copy()
        process_slots(state, compute_start_slot_at_epoch(target_epoch))

    # [REJECT] The committee index is within the expected range
    committees_per_slot = get_committee_count_per_slot(state, target_epoch)
    if committee_index >= committees_per_slot:
        raise GossipReject("committee index out of range")

    # [REJECT] The attestation is for the correct subnet
    expected_subnet = compute_subnet_for_attestation(
        committees_per_slot, data.slot, committee_index
    )
    if expected_subnet != subnet_id:
        raise GossipReject("attestation is for wrong subnet")

    # [REJECT] The attester is a member of the committee
    committee = get_beacon_committee(state, data.slot, committee_index)
    if attester_index not in committee:
        raise GossipReject("attester is not a member of the committee")

    # [REJECT] The attestation signature is valid
    # The signing key follows the voted branch, even when the head differs.
    signing_state = store.block_states[block_root]
    if get_current_epoch(signing_state) < PQ_FORK_EPOCH:
        signing_state = get_checkpoint_state(
            store, Checkpoint(epoch=get_current_epoch(signing_state), root=block_root)
        )
    if attester_index >= len(signing_state.validators):
        raise GossipReject("attester index out of range on voted branch")
    pubkey = get_validator_signing_pubkey(signing_state, attester_index, target_epoch)
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, target_epoch)
    signing_root = compute_signing_root(data, domain)
    if not xmss_verify(pubkey, signing_root, attestation.signature):
        raise GossipReject("invalid attestation signature")

    # [REJECT] The attestation's target block is an ancestor of the LMD vote block
    target_checkpoint_block = get_checkpoint_block(store, block_root, target_epoch)
    if target_checkpoint_block != data.target.root:
        raise GossipReject("target block is not an ancestor of LMD vote block")

    # [IGNORE] The current finalized checkpoint is an ancestor of the block
    finalized_epoch = store.finalized_checkpoint.epoch
    finalized_checkpoint_block = get_checkpoint_block(store, block_root, finalized_epoch)
    if finalized_checkpoint_block != store.finalized_checkpoint.root:
        raise GossipIgnore("finalized checkpoint is not an ancestor of block")

    # The attested payload status is consistent with the block's execution payload
    verify_attestation_payload_status(store, data, block_payload_statuses)

    # Mark this attestation as seen
    seen.attestation_validator_epochs.add(attestation_epoch_key)
```

<details>
<summary>Diff from Izar</summary>

```diff
 def validate_beacon_attestation_gossip(
     seen: Seen,
     store: Store,
     attestation: SingleAttestation,
     current_time_ms: Uint64,
     subnet_id: SubnetID,
     block_payload_statuses: dict[Root, PayloadValidationStatus],
 ) -> None:
     """
     Validate a SingleAttestation for gossip propagation on a subnet.
     Raises GossipIgnore or GossipReject on validation failure.
     """
     data = attestation.data
     committee_index = attestation.committee_index
     attester_index = attestation.attester_index
     target_epoch = data.target.epoch

     attestation_epoch_key = (target_epoch, attester_index)
     if attestation_epoch_key in seen.attestation_validator_epochs:
         raise GossipIgnore("already seen attestation for this epoch and validator")

     if data.index > 1:
         raise GossipReject("attestation data index must be 0 or 1")

     block_root = data.beacon_block_root
     if block_root not in store.blocks:
         raise GossipIgnore("block being voted for has not been seen")

     if block_root not in store.block_states:
         raise GossipReject("block being voted for failed validation")

-    if target_epoch < IZAR_FORK_EPOCH:
-        raise GossipIgnore("attestation epoch is before the izar upgrade")
+    if is_future_slot(store, data.slot, current_time_ms):
+        raise GossipIgnore("attestation slot is from a future slot")

-    state = get_head_state(store)
+    attestation_epoch = compute_epoch_at_slot(data.slot)
+    if not is_current_or_previous_epoch(store, attestation_epoch, current_time_ms):
+        raise GossipIgnore("attestation epoch is not current or previous epoch")
+
+    if target_epoch != compute_epoch_at_slot(data.slot):
+        raise GossipReject("attestation epoch does not match target epoch")
+
+    if target_epoch < PQ_FORK_EPOCH:
+        raise GossipIgnore("attestation epoch is before the PQ upgrade")
+
+    state = store.block_states[get_head(store).root]
+    if target_epoch + 1 < get_current_epoch(state):
+        raise GossipIgnore("attestation epoch is older than the head state's previous epoch")
+    if get_current_epoch(state) < target_epoch:
+        state = state.copy()
+        process_slots(state, compute_start_slot_at_epoch(target_epoch))

     committees_per_slot = get_committee_count_per_slot(state, target_epoch)
     if committee_index >= committees_per_slot:
         raise GossipReject("committee index out of range")

     expected_subnet = compute_subnet_for_attestation(
         committees_per_slot, data.slot, committee_index
     )
     if expected_subnet != subnet_id:
         raise GossipReject("attestation is for wrong subnet")

-    if is_future_slot(store, data.slot, current_time_ms):
-        raise GossipIgnore("attestation slot is from a future slot")
-
-    attestation_epoch = compute_epoch_at_slot(data.slot)
-    if not is_current_or_previous_epoch(store, attestation_epoch, current_time_ms):
-        raise GossipIgnore("attestation epoch is not current or previous epoch")
-
-    if target_epoch != compute_epoch_at_slot(data.slot):
-        raise GossipReject("attestation epoch does not match target epoch")
-
     committee = get_beacon_committee(state, data.slot, committee_index)
     if attester_index not in committee:
         raise GossipReject("attester is not a member of the committee")

-    attester = state.validators[attester_index]
+    signing_state = store.block_states[block_root]
+    if get_current_epoch(signing_state) < PQ_FORK_EPOCH:
+        signing_state = get_checkpoint_state(
+            store, Checkpoint(epoch=get_current_epoch(signing_state), root=block_root)
+        )
+    if attester_index >= len(signing_state.validators):
+        raise GossipReject("attester index out of range on voted branch")
+    pubkey = get_validator_signing_pubkey(signing_state, attester_index, target_epoch)
     domain = get_domain(state, DOMAIN_BEACON_ATTESTER, target_epoch)
     signing_root = compute_signing_root(data, domain)
-    if not xmss_verify(attester.pubkey, signing_root, attestation.signature):
+    if not xmss_verify(pubkey, signing_root, attestation.signature):
         raise GossipReject("invalid attestation signature")

     target_checkpoint_block = get_checkpoint_block(store, block_root, target_epoch)
     if target_checkpoint_block != data.target.root:
         raise GossipReject("target block is not an ancestor of LMD vote block")

     finalized_epoch = store.finalized_checkpoint.epoch
     finalized_checkpoint_block = get_checkpoint_block(store, block_root, finalized_epoch)
     if finalized_checkpoint_block != store.finalized_checkpoint.root:
         raise GossipIgnore("finalized checkpoint is not an ancestor of block")

     verify_attestation_payload_status(store, data, block_payload_statuses)

     seen.attestation_validator_epochs.add(attestation_epoch_key)
```

</details>

## The Req/Resp domain

### Messages

#### BeaconBlocksByRange v2

**Protocol ID:** `/eth2/beacon_chain/req/beacon_blocks_by_range/2/`

The PQ fork-digest is introduced to the `context` enum to specify PQ beacon
block type.

<!-- eth_consensus_specs: skip -->

| `fork_version`           | Chunk SSZ type                |
| ------------------------ | ----------------------------- |
| `GENESIS_FORK_VERSION`   | `phase0.SignedBeaconBlock`    |
| `ALTAIR_FORK_VERSION`    | `altair.SignedBeaconBlock`    |
| `BELLATRIX_FORK_VERSION` | `bellatrix.SignedBeaconBlock` |
| `CAPELLA_FORK_VERSION`   | `capella.SignedBeaconBlock`   |
| `DENEB_FORK_VERSION`     | `deneb.SignedBeaconBlock`     |
| `ELECTRA_FORK_VERSION`   | `electra.SignedBeaconBlock`   |
| `FULU_FORK_VERSION`      | `fulu.SignedBeaconBlock`      |
| `GLOAS_FORK_VERSION`     | `gloas.SignedBeaconBlock`     |
| `HEZE_FORK_VERSION`      | `heze.SignedBeaconBlock`      |
| `IZAR_FORK_VERSION`      | `izar.SignedBeaconBlock`      |
| `PQ_FORK_VERSION`        | `pq.SignedBeaconBlock`        |

#### BeaconBlocksByRoot v2

**Protocol ID:** `/eth2/beacon_chain/req/beacon_blocks_by_root/2/`

The PQ fork-digest is introduced to the `context` enum to specify PQ beacon
block type.

<!-- eth_consensus_specs: skip -->

| `fork_version`           | Chunk SSZ type                |
| ------------------------ | ----------------------------- |
| `GENESIS_FORK_VERSION`   | `phase0.SignedBeaconBlock`    |
| `ALTAIR_FORK_VERSION`    | `altair.SignedBeaconBlock`    |
| `BELLATRIX_FORK_VERSION` | `bellatrix.SignedBeaconBlock` |
| `CAPELLA_FORK_VERSION`   | `capella.SignedBeaconBlock`   |
| `DENEB_FORK_VERSION`     | `deneb.SignedBeaconBlock`     |
| `ELECTRA_FORK_VERSION`   | `electra.SignedBeaconBlock`   |
| `FULU_FORK_VERSION`      | `fulu.SignedBeaconBlock`      |
| `GLOAS_FORK_VERSION`     | `gloas.SignedBeaconBlock`     |
| `HEZE_FORK_VERSION`      | `heze.SignedBeaconBlock`      |
| `IZAR_FORK_VERSION`      | `izar.SignedBeaconBlock`      |
| `PQ_FORK_VERSION`        | `pq.SignedBeaconBlock`        |

#### BeaconBlocksByHead v1

**Protocol ID:** `/eth2/beacon_chain/req/beacon_blocks_by_head/1/`

The PQ fork-digest is introduced to the `context` enum to specify PQ beacon
block type.

<!-- eth_consensus_specs: skip -->

| `fork_version`           | Chunk SSZ type                |
| ------------------------ | ----------------------------- |
| `GENESIS_FORK_VERSION`   | `phase0.SignedBeaconBlock`    |
| `ALTAIR_FORK_VERSION`    | `altair.SignedBeaconBlock`    |
| `BELLATRIX_FORK_VERSION` | `bellatrix.SignedBeaconBlock` |
| `CAPELLA_FORK_VERSION`   | `capella.SignedBeaconBlock`   |
| `DENEB_FORK_VERSION`     | `deneb.SignedBeaconBlock`     |
| `ELECTRA_FORK_VERSION`   | `electra.SignedBeaconBlock`   |
| `FULU_FORK_VERSION`      | `fulu.SignedBeaconBlock`      |
| `GLOAS_FORK_VERSION`     | `gloas.SignedBeaconBlock`     |
| `HEZE_FORK_VERSION`      | `heze.SignedBeaconBlock`      |
| `IZAR_FORK_VERSION`      | `izar.SignedBeaconBlock`      |
| `PQ_FORK_VERSION`        | `pq.SignedBeaconBlock`        |

#### ExecutionPayloadEnvelopesByRange v1

**Protocol ID:**
`/eth2/beacon_chain/req/execution_payload_envelopes_by_range/1/`

Per `fork_version = compute_fork_version(epoch)`:

<!-- eth_consensus_specs: skip -->

| `fork_version`       | Chunk SSZ type                         |
| -------------------- | -------------------------------------- |
| `GLOAS_FORK_VERSION` | `gloas.SignedExecutionPayloadEnvelope` |
| `HEZE_FORK_VERSION`  | `heze.SignedExecutionPayloadEnvelope`  |
| `IZAR_FORK_VERSION`  | `izar.SignedExecutionPayloadEnvelope`  |
| `PQ_FORK_VERSION`    | `pq.SignedExecutionPayloadEnvelope`    |
