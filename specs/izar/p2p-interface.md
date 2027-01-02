# Izar -- Networking

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Containers](#containers)
  - [Modified `SignedProposerPreferences`](#modified-signedproposerpreferences)
- [Helpers](#helpers)
  - [Modified `compute_fork_version`](#modified-compute_fork_version)
  - [Modified `compute_attestation_subnet_prefix_bits`](#modified-compute_attestation_subnet_prefix_bits)
  - [Modified `compute_subscribed_subnet`](#modified-compute_subscribed_subnet)
  - [Modified `compute_subscribed_subnets`](#modified-compute_subscribed_subnets)
  - [New `get_head_state`](#new-get_head_state)
- [MetaData](#metadata)
- [The gossip domain: gossipsub](#the-gossip-domain-gossipsub)
  - [Topics and messages](#topics-and-messages)
    - [Global topics](#global-topics)
      - [Modified `beacon_block`](#modified-beacon_block)
      - [Removed `beacon_aggregate_and_proof`](#removed-beacon_aggregate_and_proof)
      - [Removed `voluntary_exit`](#removed-voluntary_exit)
      - [Modified `proposer_slashing`](#modified-proposer_slashing)
      - [Modified `attester_slashing`](#modified-attester_slashing)
      - [Removed `sync_committee_contribution_and_proof`](#removed-sync_committee_contribution_and_proof)
      - [Removed `bls_to_execution_change`](#removed-bls_to_execution_change)
      - [Modified `payload_attestation_message`](#modified-payload_attestation_message)
      - [Modified `execution_payload_bid`](#modified-execution_payload_bid)
      - [Modified `proposer_preferences`](#modified-proposer_preferences)
    - [Attestation subnets](#attestation-subnets)
      - [Modified `beacon_attestation_{subnet_id}`](#modified-beacon_attestation_subnet_id)
    - [Sync committee subnets](#sync-committee-subnets)
- [The Req/Resp domain](#the-reqresp-domain)
  - [Messages](#messages)
    - [BeaconBlocksByRange v2](#beaconblocksbyrange-v2)
    - [BeaconBlocksByRoot v2](#beaconblocksbyroot-v2)
    - [BeaconBlocksByHead v1](#beaconblocksbyhead-v1)
    - [ExecutionPayloadEnvelopesByRange v1](#executionpayloadenvelopesbyrange-v1)
      - [Modified `verify_backfilled_execution_payload_envelope_signature`](#modified-verify_backfilled_execution_payload_envelope_signature)
    - [ExecutionPayloadEnvelopesByRoot v1](#executionpayloadenvelopesbyroot-v1)
    - [GetMetaData v4](#getmetadata-v4)
- [The discovery domain: discv5](#the-discovery-domain-discv5)
  - [ENR structure](#enr-structure)
    - [Sync committee bitfield](#sync-committee-bitfield)

<!-- mdformat-toc end -->

## Introduction

This document contains the consensus-layer networking specifications for Izar.

The specification of these changes continues in the same format as the network
specifications of previous upgrades, and assumes them as pre-requisite.

Sync committees are removed in Izar, and with them the light client protocol, so
the light client topics and request/response methods are no longer used.

A proposer builds the attestations of its block from the `SingleAttestation`
messages of the one attestation subnet, which every node subscribes to.

## Configs

*[New in Izar:EIP8558]*

| Name                            | Value       |
| ------------------------------- | ----------- |
| `ATTESTATION_SUBNET_COUNT_IZAR` | `Uint64(1)` |
| `SUBNETS_PER_NODE_IZAR`         | `Uint64(1)` |

*Note*: There is one attestation subnet, `beacon_attestation_0`, which every
node subscribes to (see [attestation subnets](#attestation-subnets)).

## Containers

### Modified `SignedProposerPreferences`

*[Modified in Izar:EIP8530]*

```python
class SignedProposerPreferences(Container):
    message: ProposerPreferences
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class SignedProposerPreferences(Container):
     message: ProposerPreferences
-    signature: BLSSignature
+    signature: XMSSSignature
```

</details>

## Helpers

### Modified `compute_fork_version`

```python
def compute_fork_version(epoch: Epoch) -> Version:
    """
    Return the fork version at the given ``epoch``.
    """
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
<summary>Diff from Heze</summary>

```diff
 def compute_fork_version(epoch: Epoch) -> Version:
     """
     Return the fork version at the given ``epoch``.
     """
+    if epoch >= IZAR_FORK_EPOCH:
+        return IZAR_FORK_VERSION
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

*[Modified in Izar:EIP8558]*

```python
def compute_attestation_subnet_prefix_bits() -> Uint64:
    """
    Return the number of NodeId bits to use when mapping to a subscribed subnet.
    """
    # [Modified in Izar:EIP8558]
    return ceillog2(ATTESTATION_SUBNET_COUNT_IZAR) + ATTESTATION_SUBNET_EXTRA_BITS
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def compute_attestation_subnet_prefix_bits() -> Uint64:
     """
     Return the number of NodeId bits to use when mapping to a subscribed subnet.
     """
-    return ceillog2(ATTESTATION_SUBNET_COUNT) + ATTESTATION_SUBNET_EXTRA_BITS
+    return ceillog2(ATTESTATION_SUBNET_COUNT_IZAR) + ATTESTATION_SUBNET_EXTRA_BITS
```

</details>

### Modified `compute_subscribed_subnet`

*[Modified in Izar:EIP8558]*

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
    # [Modified in Izar:EIP8558]
    return SubnetID((permutated_prefix + index) % ATTESTATION_SUBNET_COUNT_IZAR)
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
+    return SubnetID((permutated_prefix + index) % ATTESTATION_SUBNET_COUNT_IZAR)
```

</details>

### Modified `compute_subscribed_subnets`

*[Modified in Izar:EIP8558]*

```python
def compute_subscribed_subnets(node_id: NodeID, epoch: Epoch) -> Sequence[SubnetID]:
    # [Modified in Izar:EIP8558]
    return [
        compute_subscribed_subnet(node_id, epoch, index) for index in range(SUBNETS_PER_NODE_IZAR)
    ]
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def compute_subscribed_subnets(node_id: NodeID, epoch: Epoch) -> Sequence[SubnetID]:
-    return [compute_subscribed_subnet(node_id, epoch, index) for index in range(SUBNETS_PER_NODE)]
+    return [
+        compute_subscribed_subnet(node_id, epoch, index) for index in range(SUBNETS_PER_NODE_IZAR)
+    ]
```

</details>

### New `get_head_state`

*[New in Izar:EIP8530]*

*Note*: While the head block is from before the upgrade, its state holds BLS
public keys and the fork version before the upgrade, so gossip is validated
against that state processed across the upgrade to `IZAR_FORK_EPOCH`.
`get_checkpoint_state` computes it once and caches it at
`(IZAR_FORK_EPOCH, head_root)`, until the first Izar block becomes head.

```python
def get_head_state(store: Store) -> BeaconState:
    """
    Return the state of the head, processed to ``IZAR_FORK_EPOCH`` if the head
    is from before the upgrade.
    """
    head_root = get_head(store).root
    state = store.block_states[head_root]
    if get_current_epoch(state) < IZAR_FORK_EPOCH:
        return get_checkpoint_state(
            store, Checkpoint(epoch=get_current_epoch(state), root=head_root)
        )
    return state
```

## MetaData

*[Modified in Izar:EIP8390:EIP8558]*

The `MetaData` stored locally by clients is updated to remove the `syncnets`
field, because sync committees are removed.

```
(
  seq_number: Uint64
  attnets: Attnets
  custody_group_count: Uint64 # cgc
)
```

`Attnets` keeps its length of `ATTESTATION_SUBNET_COUNT` bits, and a node sets
bit 0 only.

## The gossip domain: gossipsub

### Topics and messages

*[Modified in Izar:EIP8390:EIP8530:EIP8558:EIP8560]*

Topics follow the same specification as in prior upgrades. Every topic whose
message holds a validator or builder signature is updated to the modified type,
which carries an XMSS signature instead.

*Note*: A node validates Izar gossip messages once the store reaches
`IZAR_FORK_EPOCH`, and MAY queue early messages until then.

#### Global topics

##### Modified `beacon_block`

*[Modified in Izar:EIP8530:EIP8558:EIP8560]*

*Note*: Attester slashings are enabled again from
`ATTESTER_SLASHINGS_ENABLED_EPOCH`. No SSZ type bounds the signatures of a
block, so the topic checks them after decoding with
`has_valid_signature_counts`, as block processing does. That function counts
attesters, not signatures, so the topic also requires one signature for each
attester.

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

    # [Modified in Izar:EIP8560]
    # [REJECT] The block contains no attester slashings while they are disabled
    epoch = compute_epoch_at_slot(block.slot)
    if ATTESTER_SLASHINGS_DISABLED_EPOCH <= epoch < ATTESTER_SLASHINGS_ENABLED_EPOCH:
        if len(block.body.attester_slashings) > 0:
            raise GossipReject("block contains attester slashings")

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

    # [New in Izar:EIP8558]
    # [REJECT] The block's signature counts are within the limits
    if not has_valid_signature_counts(block.body):
        raise GossipReject("too many signatures")

    # [New in Izar:EIP8558]
    # [REJECT] Each attestation has one signature for each set aggregation bit
    for attestation in block.body.attestations:
        if len(attestation.signature) != get_set_bit_count(attestation.aggregation_bits):
            raise GossipReject("attestation has the wrong number of signatures")

    # [New in Izar:EIP8558]
    # [REJECT] Each attester slashing has one signature for each attesting index
    for attester_slashing in block.body.attester_slashings:
        attestation_1 = attester_slashing.attestation_1
        attestation_2 = attester_slashing.attestation_2
        for number, indexed_attestation in enumerate((attestation_1, attestation_2), start=1):
            if len(indexed_attestation.signature) != len(indexed_attestation.attesting_indices):
                raise GossipReject(
                    f"attester slashing attestation {number} has the wrong number of signatures"
                )

    # [IGNORE] The block's parent has been seen (via gossip or non-gossip sources)
    # (MAY be queued until parent is retrieved)
    if block.parent_root not in store.blocks:
        raise GossipIgnore("block's parent has not been seen")

    # [REJECT] The block's parent passes validation
    if block.parent_root not in store.block_states:
        raise GossipReject("block's parent is invalid")

    # [Modified in Izar:EIP8530]
    state = get_head_state(store)

    # [REJECT] The proposer index is a valid validator index
    if block.proposer_index >= len(state.validators):
        raise GossipReject("proposer index out of range")

    # [Modified in Izar:EIP8530]
    # [REJECT] The proposer signature is valid
    proposer = state.validators[block.proposer_index]
    domain = get_domain(state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(block.slot))
    signing_root = compute_signing_root(block, domain)
    if not xmss_verify(proposer.pubkey, signing_root, signed_beacon_block.signature):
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
<summary>Diff from Gloas</summary>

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

-    if compute_epoch_at_slot(block.slot) >= ATTESTER_SLASHINGS_DISABLED_EPOCH:
+    epoch = compute_epoch_at_slot(block.slot)
+    if ATTESTER_SLASHINGS_DISABLED_EPOCH <= epoch < ATTESTER_SLASHINGS_ENABLED_EPOCH:
         if len(block.body.attester_slashings) > 0:
             raise GossipReject("block contains attester slashings")

     if is_future_slot(store, block.slot, current_time_ms):
         raise GossipIgnore("block is from a future slot")

     finalized_slot = compute_start_slot_at_epoch(store.finalized_checkpoint.epoch)
     if block.slot <= finalized_slot:
         raise GossipIgnore("block is not from a slot greater than the latest finalized slot")

+    if not has_valid_signature_counts(block.body):
+        raise GossipReject("too many signatures")
+
+    for attestation in block.body.attestations:
+        if len(attestation.signature) != get_set_bit_count(attestation.aggregation_bits):
+            raise GossipReject("attestation has the wrong number of signatures")
+
+    for attester_slashing in block.body.attester_slashings:
+        attestation_1 = attester_slashing.attestation_1
+        attestation_2 = attester_slashing.attestation_2
+        for number, indexed_attestation in enumerate((attestation_1, attestation_2), start=1):
+            if len(indexed_attestation.signature) != len(indexed_attestation.attesting_indices):
+                raise GossipReject(
+                    f"attester slashing attestation {number} has the wrong number of signatures"
+                )
+
     if block.parent_root not in store.blocks:
         raise GossipIgnore("block's parent has not been seen")

     if block.parent_root not in store.block_states:
         raise GossipReject("block's parent is invalid")

-    state = store.block_states[get_head(store).root]
+    state = get_head_state(store)

     if block.proposer_index >= len(state.validators):
         raise GossipReject("proposer index out of range")

     proposer = state.validators[block.proposer_index]
     domain = get_domain(state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(block.slot))
     signing_root = compute_signing_root(block, domain)
-    if not bls.Verify(proposer.pubkey, signing_root, signed_beacon_block.signature):
+    if not xmss_verify(proposer.pubkey, signing_root, signed_beacon_block.signature):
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

##### Removed `beacon_aggregate_and_proof`

*[Modified in Izar:EIP8530]*

XMSS signatures cannot be aggregated like BLS signatures, so this topic is no
longer used.

##### Removed `voluntary_exit`

*[Modified in Izar]*

This topic is removed for simplicity, and validators can exit with withdrawal
requests. A new voluntary exit execution request will be added later.

##### Modified `proposer_slashing`

*[Modified in Izar:EIP8530]*

```python
def validate_proposer_slashing_gossip(
    seen: Seen,
    store: Store,
    proposer_slashing: ProposerSlashing,
) -> None:
    """
    Validate a ProposerSlashing for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    header_1 = proposer_slashing.signed_header_1.message
    header_2 = proposer_slashing.signed_header_2.message
    proposer_index = header_1.proposer_index

    # [IGNORE] The proposer slashing is the first valid proposer slashing received for this proposer
    if proposer_index in seen.proposer_slashing_indices:
        raise GossipIgnore("already seen proposer slashing for this proposer")

    # [REJECT] The header slots match
    if header_1.slot != header_2.slot:
        raise GossipReject("header slots do not match")

    # [REJECT] The header proposer indices match
    if header_1.proposer_index != header_2.proposer_index:
        raise GossipReject("header proposer indices do not match")

    # [REJECT] The headers are different
    if header_1 == header_2:
        raise GossipReject("headers are not different")

    # [Modified in Izar:EIP8530]
    state = get_head_state(store)

    # [REJECT] The proposer index is a valid validator index
    if proposer_index >= len(state.validators):
        raise GossipReject("proposer index out of range")

    # [REJECT] The proposer is slashable
    proposer = state.validators[proposer_index]
    if not is_slashable_validator(proposer, get_current_epoch(state)):
        raise GossipReject("proposer is not slashable")

    # [Modified in Izar:EIP8530]
    # [REJECT] The signatures are valid
    for signed_header in (proposer_slashing.signed_header_1, proposer_slashing.signed_header_2):
        domain = get_domain(
            state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(signed_header.message.slot)
        )
        signing_root = compute_signing_root(signed_header.message, domain)
        if not xmss_verify(proposer.pubkey, signing_root, signed_header.signature):
            raise GossipReject("invalid proposer slashing signature")

    # Mark this proposer slashing as seen
    seen.proposer_slashing_indices.add(proposer_index)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def validate_proposer_slashing_gossip(
     seen: Seen,
     store: Store,
     proposer_slashing: ProposerSlashing,
 ) -> None:
     """
     Validate a ProposerSlashing for gossip propagation.
     Raises GossipIgnore or GossipReject on validation failure.
     """
     header_1 = proposer_slashing.signed_header_1.message
     header_2 = proposer_slashing.signed_header_2.message
     proposer_index = header_1.proposer_index

     if proposer_index in seen.proposer_slashing_indices:
         raise GossipIgnore("already seen proposer slashing for this proposer")

     if header_1.slot != header_2.slot:
         raise GossipReject("header slots do not match")

     if header_1.proposer_index != header_2.proposer_index:
         raise GossipReject("header proposer indices do not match")

     if header_1 == header_2:
         raise GossipReject("headers are not different")

-    state = store.block_states[get_head(store).root]
+    state = get_head_state(store)

     if proposer_index >= len(state.validators):
         raise GossipReject("proposer index out of range")

     proposer = state.validators[proposer_index]
     if not is_slashable_validator(proposer, get_current_epoch(state)):
         raise GossipReject("proposer is not slashable")

     for signed_header in (proposer_slashing.signed_header_1, proposer_slashing.signed_header_2):
         domain = get_domain(
             state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(signed_header.message.slot)
         )
         signing_root = compute_signing_root(signed_header.message, domain)
-        if not bls.Verify(proposer.pubkey, signing_root, signed_header.signature):
+        if not xmss_verify(proposer.pubkey, signing_root, signed_header.signature):
             raise GossipReject("invalid proposer slashing signature")

     seen.proposer_slashing_indices.add(proposer_index)
```

</details>

##### Modified `attester_slashing`

*[Modified in Izar:EIP8530:EIP8558:EIP8560]*

*Note*: Attester slashings are enabled again from
`ATTESTER_SLASHINGS_ENABLED_EPOCH`. The topic rejects an attester slashing with
more than `MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` signatures, which no
block could include, see
[Attester slashings](./validator.md#attester-slashings).

```python
def validate_attester_slashing_gossip(
    seen: Seen,
    store: Store,
    attester_slashing: AttesterSlashing,
    fork_schedule: dict[Version, Epoch],
    current_time_ms: Uint64,
) -> None:
    """
    Validate an AttesterSlashing for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    # [Modified in Izar:EIP8560]
    # [IGNORE] Attester slashings are not disabled in the current epoch
    if not is_future_epoch(store, ATTESTER_SLASHINGS_DISABLED_EPOCH, current_time_ms):
        if is_future_epoch(store, ATTESTER_SLASHINGS_ENABLED_EPOCH, current_time_ms):
            raise GossipIgnore("attester slashings are disabled")

    attestation_1 = attester_slashing.attestation_1
    attestation_2 = attester_slashing.attestation_2

    attesting_indices_1 = set(attestation_1.attesting_indices)
    attesting_indices_2 = set(attestation_2.attesting_indices)
    slashable_indices = attesting_indices_1.intersection(attesting_indices_2)

    # [New in Izar:EIP8558]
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

    # [IGNORE] Neither attestation targets a fork that has not yet activated
    current_epoch = get_current_store_epoch(store)
    for attestation in (attestation_1, attestation_2):
        target_epoch = attestation.data.target.epoch
        if any(current_epoch < epoch <= target_epoch for epoch in fork_schedule.values()):
            raise GossipIgnore("attester slashing targets a future fork")

    # [REJECT] The attestation data is slashable (double vote or surround vote)
    if not is_slashable_attestation_data(attestation_1.data, attestation_2.data):
        raise GossipReject("attestation data is not slashable")

    # [Modified in Izar:EIP8530]
    state = get_head_state(store)

    # [REJECT] All validator indices in the first indexed attestation are valid
    if any(index >= len(state.validators) for index in attestation_1.attesting_indices):
        raise GossipReject("validator index out of range in indexed attestation 1")

    # [REJECT] All validator indices in the second indexed attestation are valid
    if any(index >= len(state.validators) for index in attestation_2.attesting_indices):
        raise GossipReject("validator index out of range in indexed attestation 2")

    for number, indexed_attestation in enumerate((attestation_1, attestation_2), start=1):
        indices = indexed_attestation.attesting_indices

        # [New in Izar:EIP8558]
        # [REJECT] The indexed attestation has at least one index
        if len(indices) == 0:
            raise GossipReject(f"indexed attestation {number} has no indices")

        # [New in Izar:EIP8558]
        # [REJECT] The indexed attestation indices are sorted and unique
        if list(indices) != sorted(set(indices)):
            raise GossipReject(f"indexed attestation {number} indices are not sorted and unique")

        # [New in Izar:EIP8558]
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

    # [Modified in Izar:EIP8558]
    # [REJECT] Both indexed attestations have valid signatures
    if not is_valid_indexed_attestation(state, attestation_1):
        raise GossipReject("invalid indexed attestation 1")
    if not is_valid_indexed_attestation(state, attestation_2):
        raise GossipReject("invalid indexed attestation 2")

    # Mark these indices as seen
    seen.attester_slashing_indices.update(slashable_indices)
```

<details>
<summary>Diff from Fulu</summary>

```diff
 def validate_attester_slashing_gossip(
     seen: Seen,
     store: Store,
     attester_slashing: AttesterSlashing,
     fork_schedule: dict[Version, Epoch],
     current_time_ms: Uint64,
 ) -> None:
     """
     Validate an AttesterSlashing for gossip propagation.
     Raises GossipIgnore or GossipReject on validation failure.
     """
     if not is_future_epoch(store, ATTESTER_SLASHINGS_DISABLED_EPOCH, current_time_ms):
-        raise GossipIgnore("attester slashings are disabled")
+        if is_future_epoch(store, ATTESTER_SLASHINGS_ENABLED_EPOCH, current_time_ms):
+            raise GossipIgnore("attester slashings are disabled")

     attestation_1 = attester_slashing.attestation_1
     attestation_2 = attester_slashing.attestation_2

     attesting_indices_1 = set(attestation_1.attesting_indices)
     attesting_indices_2 = set(attestation_2.attesting_indices)
     slashable_indices = attesting_indices_1.intersection(attesting_indices_2)
+
+    if (
+        len(attestation_1.attesting_indices) + len(attestation_2.attesting_indices)
+        > MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK
+    ):
+        raise GossipReject("too many attester slashing signatures")

     new_indices = slashable_indices.difference(seen.attester_slashing_indices)
     if len(new_indices) == 0:
         raise GossipIgnore("all attester slashing indices already seen")

     current_epoch = get_current_store_epoch(store)
     for attestation in (attestation_1, attestation_2):
         target_epoch = attestation.data.target.epoch
         if any(current_epoch < epoch <= target_epoch for epoch in fork_schedule.values()):
             raise GossipIgnore("attester slashing targets a future fork")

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

+    if not is_valid_indexed_attestation(state, attestation_1):
+        raise GossipReject("invalid indexed attestation 1")
+    if not is_valid_indexed_attestation(state, attestation_2):
+        raise GossipReject("invalid indexed attestation 2")
+
     seen.attester_slashing_indices.update(slashable_indices)
```

</details>

##### Removed `sync_committee_contribution_and_proof`

*[Modified in Izar:EIP8390]*

Sync committees are removed in Izar, so this topic is no longer used.

##### Removed `bls_to_execution_change`

*[Modified in Izar:EIP8530]*

`BLSToExecutionChange` is disabled in Izar, so this topic is no longer used.

##### Modified `payload_attestation_message`

*[Modified in Izar:EIP8530]*

```python
def validate_payload_attestation_message_gossip(
    seen: Seen,
    store: Store,
    payload_attestation_message: PayloadAttestationMessage,
    current_time_ms: Uint64,
) -> None:
    """
    Validate a PayloadAttestationMessage for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    data = payload_attestation_message.data
    validator_index = payload_attestation_message.validator_index

    # [Modified in Izar:EIP8530]
    # [REJECT] The payload attestation's slot is at or after the Izar fork
    if compute_epoch_at_slot(data.slot) < IZAR_FORK_EPOCH:
        raise GossipReject("payload attestation's slot is pre-izar")

    # [IGNORE] This is the first valid payload attestation from this validator index
    payload_attestation_key = (data.slot, validator_index)
    if payload_attestation_key in seen.payload_attestation_validators:
        raise GossipIgnore("already seen payload attestation from this validator")

    # [IGNORE] The payload attestation's slot is for the current slot
    if not is_current_slot(store, data.slot, current_time_ms):
        raise GossipIgnore("payload attestation is not for the current slot")

    # [IGNORE] The payload attestation's block has been seen (via gossip or non-gossip sources)
    # (MAY be queued until block is retrieved)
    if data.beacon_block_root not in store.blocks:
        raise GossipIgnore("payload attestation's block has not been seen")

    # [REJECT] The payload attestation's block passes validation
    if data.beacon_block_root not in store.block_states:
        raise GossipReject("payload attestation's block failed validation")

    # [IGNORE] The payload attestation's block is at the assigned slot
    if store.blocks[data.beacon_block_root].slot != data.slot:
        raise GossipIgnore("payload attestation's block is not at the assigned slot")

    state = store.block_states[data.beacon_block_root]

    # [REJECT] The validator index is valid
    if validator_index >= len(state.validators):
        raise GossipReject("validator index out of range")

    # [REJECT] The validator is a member of the payload timeliness committee
    if validator_index not in get_ptc(state, data.slot):
        raise GossipReject("validator is not in the payload timeliness committee")

    # [Modified in Izar:EIP8530]
    # [REJECT] The signature is valid
    validator = state.validators[validator_index]
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
    signing_root = compute_signing_root(data, domain)
    if not xmss_verify(validator.pubkey, signing_root, payload_attestation_message.signature):
        raise GossipReject("invalid payload attestation signature")

    # Mark this payload_attestation as seen
    seen.payload_attestation_validators.add(payload_attestation_key)
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def validate_payload_attestation_message_gossip(
     seen: Seen,
     store: Store,
     payload_attestation_message: PayloadAttestationMessage,
     current_time_ms: Uint64,
 ) -> None:
     """
     Validate a PayloadAttestationMessage for gossip propagation.
     Raises GossipIgnore or GossipReject on validation failure.
     """
     data = payload_attestation_message.data
     validator_index = payload_attestation_message.validator_index

-    if compute_epoch_at_slot(data.slot) < GLOAS_FORK_EPOCH:
-        raise GossipReject("payload attestation's slot is pre-gloas")
+    if compute_epoch_at_slot(data.slot) < IZAR_FORK_EPOCH:
+        raise GossipReject("payload attestation's slot is pre-izar")

     payload_attestation_key = (data.slot, validator_index)
     if payload_attestation_key in seen.payload_attestation_validators:
         raise GossipIgnore("already seen payload attestation from this validator")

     if not is_current_slot(store, data.slot, current_time_ms):
         raise GossipIgnore("payload attestation is not for the current slot")

     if data.beacon_block_root not in store.blocks:
         raise GossipIgnore("payload attestation's block has not been seen")

     if data.beacon_block_root not in store.block_states:
         raise GossipReject("payload attestation's block failed validation")

     if store.blocks[data.beacon_block_root].slot != data.slot:
         raise GossipIgnore("payload attestation's block is not at the assigned slot")

     state = store.block_states[data.beacon_block_root]

     if validator_index >= len(state.validators):
         raise GossipReject("validator index out of range")

     if validator_index not in get_ptc(state, data.slot):
         raise GossipReject("validator is not in the payload timeliness committee")

     validator = state.validators[validator_index]
     domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
     signing_root = compute_signing_root(data, domain)
-    if not bls.Verify(validator.pubkey, signing_root, payload_attestation_message.signature):
+    if not xmss_verify(validator.pubkey, signing_root, payload_attestation_message.signature):
         raise GossipReject("invalid payload attestation signature")

     seen.payload_attestation_validators.add(payload_attestation_key)
```

</details>

##### Modified `execution_payload_bid`

*[Modified in Izar:EIP8530]*

```python
def validate_execution_payload_bid_gossip(
    seen: Seen,
    store: Store,
    signed_execution_payload_bid: SignedExecutionPayloadBid,
    current_time_ms: Uint64,
) -> None:
    """
    Validate a SignedExecutionPayloadBid for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    bid = signed_execution_payload_bid.message

    # [IGNORE] This is the highest value bid seen for the slot and parent
    best_bid_key = (bid.slot, bid.parent_block_hash, bid.parent_block_root)
    if best_bid_key in seen.best_execution_payload_bid:
        if bid.value <= seen.best_execution_payload_bid[best_bid_key]:
            raise GossipIgnore("bid is not the highest value bid seen for this slot and parent")

    # [IGNORE] The bid's slot is the current slot or the next slot
    if not is_current_or_next_slot(store, bid.slot, current_time_ms):
        raise GossipIgnore("bid's slot is not the current or next slot")

    # [IGNORE] The bid is received after the payload attestation deadline of the previous slot
    previous_slot_time_ms = compute_time_at_slot_ms(store.genesis_time_ms, bid.slot - 1)
    payload_attestation_due_time_ms = previous_slot_time_ms + get_payload_attestation_due_ms()
    if current_time_ms < payload_attestation_due_time_ms:
        raise GossipIgnore("bid is received before the payload attestation deadline")

    # [REJECT] The bid's execution payment is zero
    if bid.execution_payment != 0:
        raise GossipReject("bid's execution payment must be zero")

    # [REJECT] The bid's block hash is not equal to its parent block hash
    if bid.block_hash == bid.parent_block_hash:
        raise GossipReject("bid's block hash equals its parent block hash")

    # [REJECT] The bid's blob KZG commitment count is within the per-epoch limit
    proposal_epoch = compute_epoch_at_slot(bid.slot)
    max_blobs = get_blob_parameters(proposal_epoch).max_blobs_per_block
    if len(bid.blob_kzg_commitments) > max_blobs:
        raise GossipReject("too many blob kzg commitments")

    # [IGNORE] The bid's parent block root is a known beacon block
    # (MAY be queued until parent is retrieved)
    if bid.parent_block_root not in store.blocks:
        raise GossipIgnore("bid's parent block root is not a known beacon block")

    # [REJECT] The bid is for a higher slot than its parent block
    if bid.slot <= store.blocks[bid.parent_block_root].slot:
        raise GossipReject("bid's slot is not higher than its parent's slot")

    # [IGNORE] The bid's parent block has been imported
    # (MAY be queued until parent is imported)
    if bid.parent_block_root not in store.block_states:
        raise GossipIgnore("bid's parent block post-state is unavailable")

    state = store.block_states[bid.parent_block_root]

    # [IGNORE] The bid's slot is within the parent's proposer lookahead
    if proposal_epoch > get_current_epoch(state) + MIN_SEED_LOOKAHEAD:
        raise GossipIgnore("bid's slot is past the parent's proposer lookahead")

    # [IGNORE] The matching proposer preferences have been seen
    dependent_root = get_shuffling_dependent_root(store, bid.parent_block_root, proposal_epoch)
    prefs_key = (bid.slot, dependent_root)
    if prefs_key not in seen.proposer_preferences:
        raise GossipIgnore("matching proposer preferences have not been seen")

    proposer_preferences = seen.proposer_preferences[prefs_key]

    # [IGNORE] The bid's fee recipient matches the proposer's preference
    if bid.fee_recipient != proposer_preferences.fee_recipient:
        raise GossipIgnore("bid's fee recipient does not match the proposer's preference")

    payloads: dict[Hash32, ExecutionPayload] = {}
    for envelope in store.payloads.values():
        payloads[envelope.payload.block_hash] = envelope.payload

    # [IGNORE] The bid's parent block hash is the hash of a verified execution payload
    if bid.parent_block_hash not in payloads:
        raise GossipIgnore("bid's parent block hash is not a verified execution payload")

    # [IGNORE] The bid's gas limit is compatible with the proposer's target gas limit
    parent_gas_limit = payloads[bid.parent_block_hash].gas_limit
    if not is_gas_limit_target_compatible(
        parent_gas_limit, bid.gas_limit, proposer_preferences.target_gas_limit
    ):
        raise GossipIgnore("bid's gas limit is not compatible with the proposer's target")

    # [IGNORE] The bid is compatible with the current head branch
    if not is_bid_compatible_with_head(store, bid):
        raise GossipIgnore("bid is not compatible with the current head branch")

    # [REJECT] The bid's previous randao is correct
    if bid.prev_randao != get_randao_mix(state, get_current_epoch(state)):
        raise GossipReject("bid's previous randao is incorrect")

    state = state.copy()
    process_slots(state, bid.slot)

    # [REJECT] The builder index is valid
    if bid.builder_index >= len(state.builders):
        raise GossipReject("builder index out of range")

    builder = state.builders[bid.builder_index]

    # [REJECT] The builder is a payload builder
    if builder.version != PAYLOAD_BUILDER_VERSION:
        raise GossipReject("builder is not a payload builder")

    # [REJECT] The builder is active
    if not is_active_builder(state, bid.builder_index):
        raise GossipReject("builder is not active")

    # [IGNORE] The builder has not reached its bid limit for this slot and parent
    bid_key = (bid.slot, bid.parent_block_hash, bid.parent_block_root, bid.builder_index)
    bid_limit = get_builder_bid_limit(state, bid.builder_index)
    if seen.execution_payload_bid_counts[bid_key] >= bid_limit:
        raise GossipIgnore("builder has reached its bid limit for this slot and parent")

    # [IGNORE] The builder can cover the bid
    if not can_builder_cover_bid(state, bid.builder_index, bid.value):
        raise GossipIgnore("builder cannot cover bid value")

    # [IGNORE] The parent's payload does not try to exit the builder
    if bid.parent_block_hash == state.latest_execution_payload_bid.block_hash:
        envelope = store.payloads[bid.parent_block_root]
        for request in envelope.execution_requests.builder_exits:
            # [Modified in Izar:EIP8530]
            if request.pubkey == Bytes48(XMSS_DEPOSIT_PREFIX + builder.pubkey):
                if request.source_address == builder.execution_address:
                    raise GossipIgnore("builder may exit")

    # [REJECT] The bid signature is valid
    if not verify_execution_payload_bid_signature(state, signed_execution_payload_bid):
        raise GossipReject("invalid bid signature")

    # Count this bid and update the highest-value bid for this slot/parent
    seen.execution_payload_bid_counts[bid_key] += 1
    seen.best_execution_payload_bid[best_bid_key] = bid.value
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def validate_execution_payload_bid_gossip(
     seen: Seen,
     store: Store,
     signed_execution_payload_bid: SignedExecutionPayloadBid,
     current_time_ms: Uint64,
 ) -> None:
     """
     Validate a SignedExecutionPayloadBid for gossip propagation.
     Raises GossipIgnore or GossipReject on validation failure.
     """
     bid = signed_execution_payload_bid.message

     best_bid_key = (bid.slot, bid.parent_block_hash, bid.parent_block_root)
     if best_bid_key in seen.best_execution_payload_bid:
         if bid.value <= seen.best_execution_payload_bid[best_bid_key]:
             raise GossipIgnore("bid is not the highest value bid seen for this slot and parent")

     if not is_current_or_next_slot(store, bid.slot, current_time_ms):
         raise GossipIgnore("bid's slot is not the current or next slot")

     previous_slot_time_ms = compute_time_at_slot_ms(store.genesis_time_ms, bid.slot - 1)
     payload_attestation_due_time_ms = previous_slot_time_ms + get_payload_attestation_due_ms()
     if current_time_ms < payload_attestation_due_time_ms:
         raise GossipIgnore("bid is received before the payload attestation deadline")

     if bid.execution_payment != 0:
         raise GossipReject("bid's execution payment must be zero")

     if bid.block_hash == bid.parent_block_hash:
         raise GossipReject("bid's block hash equals its parent block hash")

     proposal_epoch = compute_epoch_at_slot(bid.slot)
     max_blobs = get_blob_parameters(proposal_epoch).max_blobs_per_block
     if len(bid.blob_kzg_commitments) > max_blobs:
         raise GossipReject("too many blob kzg commitments")

     if bid.parent_block_root not in store.blocks:
         raise GossipIgnore("bid's parent block root is not a known beacon block")

     if bid.slot <= store.blocks[bid.parent_block_root].slot:
         raise GossipReject("bid's slot is not higher than its parent's slot")

     if bid.parent_block_root not in store.block_states:
         raise GossipIgnore("bid's parent block post-state is unavailable")

     state = store.block_states[bid.parent_block_root]

     if proposal_epoch > get_current_epoch(state) + MIN_SEED_LOOKAHEAD:
         raise GossipIgnore("bid's slot is past the parent's proposer lookahead")

     dependent_root = get_shuffling_dependent_root(store, bid.parent_block_root, proposal_epoch)
     prefs_key = (bid.slot, dependent_root)
     if prefs_key not in seen.proposer_preferences:
         raise GossipIgnore("matching proposer preferences have not been seen")

     proposer_preferences = seen.proposer_preferences[prefs_key]

     if bid.fee_recipient != proposer_preferences.fee_recipient:
         raise GossipIgnore("bid's fee recipient does not match the proposer's preference")

     payloads: dict[Hash32, ExecutionPayload] = {}
     for envelope in store.payloads.values():
         payloads[envelope.payload.block_hash] = envelope.payload

     if bid.parent_block_hash not in payloads:
         raise GossipIgnore("bid's parent block hash is not a verified execution payload")

     parent_gas_limit = payloads[bid.parent_block_hash].gas_limit
     if not is_gas_limit_target_compatible(
         parent_gas_limit, bid.gas_limit, proposer_preferences.target_gas_limit
     ):
         raise GossipIgnore("bid's gas limit is not compatible with the proposer's target")

     if not is_bid_compatible_with_head(store, bid):
         raise GossipIgnore("bid is not compatible with the current head branch")

     if bid.prev_randao != get_randao_mix(state, get_current_epoch(state)):
         raise GossipReject("bid's previous randao is incorrect")

     state = state.copy()
     process_slots(state, bid.slot)

     if bid.builder_index >= len(state.builders):
         raise GossipReject("builder index out of range")

     builder = state.builders[bid.builder_index]

     if builder.version != PAYLOAD_BUILDER_VERSION:
         raise GossipReject("builder is not a payload builder")

     if not is_active_builder(state, bid.builder_index):
         raise GossipReject("builder is not active")

     bid_key = (bid.slot, bid.parent_block_hash, bid.parent_block_root, bid.builder_index)
     bid_limit = get_builder_bid_limit(state, bid.builder_index)
     if seen.execution_payload_bid_counts[bid_key] >= bid_limit:
         raise GossipIgnore("builder has reached its bid limit for this slot and parent")

     if not can_builder_cover_bid(state, bid.builder_index, bid.value):
         raise GossipIgnore("builder cannot cover bid value")

     if bid.parent_block_hash == state.latest_execution_payload_bid.block_hash:
         envelope = store.payloads[bid.parent_block_root]
         for request in envelope.execution_requests.builder_exits:
-            if request.pubkey == builder.pubkey:
+            if request.pubkey == Bytes48(XMSS_DEPOSIT_PREFIX + builder.pubkey):
                 if request.source_address == builder.execution_address:
                     raise GossipIgnore("builder may exit")

     if not verify_execution_payload_bid_signature(state, signed_execution_payload_bid):
         raise GossipReject("invalid bid signature")

     seen.execution_payload_bid_counts[bid_key] += 1
     seen.best_execution_payload_bid[best_bid_key] = bid.value
```

</details>

##### Modified `proposer_preferences`

*[Modified in Izar:EIP8530]*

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

    # [New in Izar:EIP8530]
    # [IGNORE] The proposal epoch is not the upgrade epoch
    if proposal_epoch == IZAR_FORK_EPOCH and IZAR_FORK_EPOCH != GENESIS_EPOCH:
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

    # [Modified in Izar:EIP8530]
    # [REJECT] The signature is valid
    validator = state.validators[preferences.validator_index]
    domain = compute_domain(
        DOMAIN_PROPOSER_PREFERENCES,
        compute_fork_version(proposal_epoch),
        state.genesis_validators_root,
    )
    signing_root = compute_signing_root(preferences, domain)
    if not xmss_verify(validator.pubkey, signing_root, signed_proposer_preferences.signature):
        raise GossipReject("invalid proposer preferences signature")

    # Mark these preferences as seen
    seen.proposer_preferences[prefs_key] = preferences
```

<details>
<summary>Diff from Gloas</summary>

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
+
+    if proposal_epoch == IZAR_FORK_EPOCH and IZAR_FORK_EPOCH != GENESIS_EPOCH:
+        raise GossipIgnore("proposal epoch is the upgrade epoch")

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

     validator = state.validators[preferences.validator_index]
     domain = compute_domain(
         DOMAIN_PROPOSER_PREFERENCES,
         compute_fork_version(proposal_epoch),
         state.genesis_validators_root,
     )
     signing_root = compute_signing_root(preferences, domain)
-    if not bls.Verify(validator.pubkey, signing_root, signed_proposer_preferences.signature):
+    if not xmss_verify(validator.pubkey, signing_root, signed_proposer_preferences.signature):
         raise GossipReject("invalid proposer preferences signature")

     seen.proposer_preferences[prefs_key] = preferences
```

</details>

#### Attestation subnets

##### Modified `beacon_attestation_{subnet_id}`

*[Modified in Izar:EIP8530:EIP8558]*

*Note*: A state holds only three epochs of attesting sets, so an attestation is
ignored if the attested block's state no longer holds the set of the target
epoch.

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

    # [New in Izar:EIP8530]
    # [IGNORE] The attestation is for the upgrade epoch or later
    if target_epoch < IZAR_FORK_EPOCH:
        raise GossipIgnore("attestation epoch is before the izar upgrade")

    state = store.block_states[block_root]

    # [New in Izar:EIP8558]
    # [IGNORE] The attested block's state holds the attesting set of the target epoch
    if target_epoch + 1 < get_current_epoch(state):
        raise GossipIgnore("attestation epoch is older than the attested block's previous epoch")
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

    # [Modified in Izar:EIP8530]
    # [REJECT] The attestation signature is valid
    attester = state.validators[attester_index]
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, target_epoch)
    signing_root = compute_signing_root(data, domain)
    if not xmss_verify(attester.pubkey, signing_root, attestation.signature):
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
<summary>Diff from Gloas</summary>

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

     if is_future_slot(store, data.slot, current_time_ms):
         raise GossipIgnore("attestation slot is from a future slot")

     attestation_epoch = compute_epoch_at_slot(data.slot)
     if not is_current_or_previous_epoch(store, attestation_epoch, current_time_ms):
         raise GossipIgnore("attestation epoch is not current or previous epoch")

     if target_epoch != compute_epoch_at_slot(data.slot):
         raise GossipReject("attestation epoch does not match target epoch")

+    if target_epoch < IZAR_FORK_EPOCH:
+        raise GossipIgnore("attestation epoch is before the izar upgrade")
+
     state = store.block_states[block_root]
+
+    if target_epoch + 1 < get_current_epoch(state):
+        raise GossipIgnore("attestation epoch is older than the attested block's previous epoch")
     if get_current_epoch(state) < target_epoch:
         state = state.copy()
         process_slots(state, compute_start_slot_at_epoch(target_epoch))

     committees_per_slot = get_committee_count_per_slot(state, target_epoch)
     if committee_index >= committees_per_slot:
         raise GossipReject("committee index out of range")

     expected_subnet = compute_subnet_for_attestation(
         committees_per_slot, data.slot, committee_index
     )
     if expected_subnet != subnet_id:
         raise GossipReject("attestation is for wrong subnet")

     committee = get_beacon_committee(state, data.slot, committee_index)
     if attester_index not in committee:
         raise GossipReject("attester is not a member of the committee")

     attester = state.validators[attester_index]
     domain = get_domain(state, DOMAIN_BEACON_ATTESTER, target_epoch)
     signing_root = compute_signing_root(data, domain)
-    if not bls.Verify(attester.pubkey, signing_root, attestation.signature):
+    if not xmss_verify(attester.pubkey, signing_root, attestation.signature):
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

#### Sync committee subnets

*[Modified in Izar:EIP8390]*

Sync committees are removed in Izar, so the `sync_committee_{subnet_id}` topics
are no longer used.

## The Req/Resp domain

### Messages

#### BeaconBlocksByRange v2

**Protocol ID:** `/eth2/beacon_chain/req/beacon_blocks_by_range/2/`

The Izar fork-digest is introduced to the `context` enum to specify Izar beacon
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

#### BeaconBlocksByRoot v2

**Protocol ID:** `/eth2/beacon_chain/req/beacon_blocks_by_root/2/`

The Izar fork-digest is introduced to the `context` enum to specify Izar beacon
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

#### BeaconBlocksByHead v1

**Protocol ID:** `/eth2/beacon_chain/req/beacon_blocks_by_head/1/`

The Izar fork-digest is introduced to the `context` enum to specify Izar beacon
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

#### ExecutionPayloadEnvelopesByRange v1

**Protocol ID:**
`/eth2/beacon_chain/req/execution_payload_envelopes_by_range/1/`

Izar changes the SSZ type of `SignedExecutionPayloadEnvelope` through the
`signature` and `execution_requests` fields. Per
`fork_version = compute_fork_version(epoch)`:

<!-- eth_consensus_specs: skip -->

| `fork_version`       | Chunk SSZ type                         |
| -------------------- | -------------------------------------- |
| `GLOAS_FORK_VERSION` | `gloas.SignedExecutionPayloadEnvelope` |
| `HEZE_FORK_VERSION`  | `heze.SignedExecutionPayloadEnvelope`  |
| `IZAR_FORK_VERSION`  | `izar.SignedExecutionPayloadEnvelope`  |

##### Modified `verify_backfilled_execution_payload_envelope_signature`

*[Modified in Izar:EIP8530]*

*Note*: The envelopes of blocks before the fork are signed with BLS keys, which
the state no longer holds, so their signatures are not verified.

```python
def verify_backfilled_execution_payload_envelope_signature(
    state: BeaconState,
    block: BeaconBlock,
    signed_envelope: SignedExecutionPayloadEnvelope,
) -> None:
    """
    Verify the signature of the backfilled ``signed_envelope`` of ``block`` when
    the signer's public key is known. ``state`` may be any state at or after
    ``block``.
    """
    # [New in Izar:EIP8530]
    if compute_epoch_at_slot(block.slot) < IZAR_FORK_EPOCH:
        return

    envelope = signed_envelope.message
    if envelope.builder_index == BUILDER_INDEX_SELF_BUILD:
        pubkey = state.validators[block.proposer_index].pubkey
    elif is_original_builder(state, envelope.builder_index, block.slot):
        pubkey = state.builders[envelope.builder_index].pubkey
    else:
        return

    fork_version = compute_fork_version(compute_epoch_at_slot(block.slot))
    domain = compute_domain(DOMAIN_BEACON_BUILDER, fork_version, state.genesis_validators_root)
    signing_root = compute_signing_root(envelope, domain)
    # [Modified in Izar:EIP8530]
    assert xmss_verify(pubkey, signing_root, signed_envelope.signature)
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def verify_backfilled_execution_payload_envelope_signature(
     state: BeaconState,
     block: BeaconBlock,
     signed_envelope: SignedExecutionPayloadEnvelope,
 ) -> None:
     """
     Verify the signature of the backfilled ``signed_envelope`` of ``block`` when
     the signer's public key is known. ``state`` may be any state at or after
     ``block``.
     """
+    if compute_epoch_at_slot(block.slot) < IZAR_FORK_EPOCH:
+        return
+
     envelope = signed_envelope.message
     if envelope.builder_index == BUILDER_INDEX_SELF_BUILD:
         pubkey = state.validators[block.proposer_index].pubkey
     elif is_original_builder(state, envelope.builder_index, block.slot):
         pubkey = state.builders[envelope.builder_index].pubkey
     else:
         return

     fork_version = compute_fork_version(compute_epoch_at_slot(block.slot))
     domain = compute_domain(DOMAIN_BEACON_BUILDER, fork_version, state.genesis_validators_root)
     signing_root = compute_signing_root(envelope, domain)
-    assert bls.Verify(pubkey, signing_root, signed_envelope.signature)
+    assert xmss_verify(pubkey, signing_root, signed_envelope.signature)
```

</details>

#### ExecutionPayloadEnvelopesByRoot v1

**Protocol ID:** `/eth2/beacon_chain/req/execution_payload_envelopes_by_root/1/`

The response context table is identical to
[ExecutionPayloadEnvelopesByRange v1](#executionpayloadenvelopesbyrange-v1).

#### GetMetaData v4

*[New in Izar:EIP8390]*

**Protocol ID:** `/eth2/beacon_chain/req/metadata/4/`

No Request Content.

Response Content:

```
(
  MetaData
)
```

Requests the MetaData of a peer, using the new `MetaData` definition given above
that removes `syncnets`. Other conditions for the `GetMetaData` protocol are
unchanged from the Altair p2p networking document.

## The discovery domain: discv5

### ENR structure

#### Sync committee bitfield

*[Modified in Izar:EIP8390]*

Sync committees are removed in Izar, so nodes no longer include the `syncnets`
field in their ENR after `IZAR_FORK_EPOCH`.
