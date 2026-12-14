# Bellatrix -- Networking

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [New `PayloadValidationStatus`](#new-payloadvalidationstatus)
- [Constants](#constants)
- [Helpers](#helpers)
  - [Modified `compute_fork_version`](#modified-compute_fork_version)
- [Gossip validation](#gossip-validation)
  - [Global topics](#global-topics)
    - [Modified `beacon_block`](#modified-beacon_block)

<!-- mdformat-toc end -->

## Introduction

This document contains the consensus-layer definitions used by the networking
protocol for Bellatrix: the gossip validation functions, and the types, configs
and helpers they depend on. It is additive to the corresponding documents of
previous upgrades.

The networking protocol itself -- the transport, the gossip topics and their
encoding, the Req/Resp domain and peer discovery -- is specified in the
[consensus-layer networking specification](https://github.com/ethereum/network-specs/blob/master/consensus/archive/beacon.2.md)
of the [network-specs](https://github.com/ethereum/network-specs) repository.

## Types

### New `PayloadValidationStatus`

```python
class PayloadValidationStatus(Uint8):
    """
    The status of an execution payload's validation by the execution engine.
    """
```

## Constants

| Name                           | Value                        |
| ------------------------------ | ---------------------------- |
| `PAYLOAD_STATUS_VALID`         | `PayloadValidationStatus(0)` |
| `PAYLOAD_STATUS_INVALIDATED`   | `PayloadValidationStatus(1)` |
| `PAYLOAD_STATUS_NOT_VALIDATED` | `PayloadValidationStatus(2)` |

## Helpers

### Modified `compute_fork_version`

```python
def compute_fork_version(epoch: Epoch) -> Version:
    """
    Return the fork version at the given ``epoch``.
    """
    if epoch >= BELLATRIX_FORK_EPOCH:
        return BELLATRIX_FORK_VERSION
    if epoch >= ALTAIR_FORK_EPOCH:
        return ALTAIR_FORK_VERSION
    return GENESIS_FORK_VERSION
```

## Gossip validation

### Global topics

#### Modified `beacon_block`

Gossip validation for the
[`beacon_block`](https://github.com/ethereum/network-specs/blob/master/consensus/archive/beacon.2.md#beacon_block)
topic.

*Note*: Blocks with execution enabled will be permitted to propagate regardless
of the validity of the execution payload. This prevents network segregation
between [optimistic](./optimistic-sync.md) and non-optimistic nodes.

```python
def validate_beacon_block_gossip(
    seen: Seen,
    store: Store,
    signed_beacon_block: SignedBeaconBlock,
    current_time_ms: Uint64,
    # [New in Bellatrix]
    block_payload_statuses: dict[Root, PayloadValidationStatus],
) -> None:
    """
    Validate a SignedBeaconBlock for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    block = signed_beacon_block.message
    execution_payload = block.body.execution_payload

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

    # [IGNORE] The block's parent has been seen (via gossip or non-gossip sources)
    # (MAY be queued until parent is retrieved)
    if block.parent_root not in store.blocks:
        raise GossipIgnore("block's parent has not been seen")

    # [New in Bellatrix]
    parent_payload_status = PAYLOAD_STATUS_NOT_VALIDATED
    if block.parent_root in block_payload_statuses:
        parent_payload_status = block_payload_statuses[block.parent_root]

    # [New in Bellatrix]
    if block.parent_root not in store.block_states:
        # The parent has no post-state, so `is_execution_enabled` uses the
        # justified checkpoint (always imported). Merge-complete is monotonic.
        if is_execution_enabled(store.block_states[store.justified_checkpoint.root], block.body):
            if parent_payload_status == PAYLOAD_STATUS_NOT_VALIDATED:
                # [REJECT] The block's parent failed validation and its execution payload is optimistic
                raise GossipReject("block's parent is invalid and its payload is optimistic")

            # [IGNORE] The block's parent failed validation and its execution payload is processed
            raise GossipIgnore("block's parent is invalid and its payload is processed")

        # [Modified in Bellatrix]
        # [REJECT] The block's parent passes validation
        raise GossipReject("block's parent is invalid and execution is not enabled")

    state = store.block_states[get_head(store).root]

    # [REJECT] The proposer index is a valid validator index
    if block.proposer_index >= len(state.validators):
        raise GossipReject("proposer index out of range")

    # [REJECT] The proposer signature is valid
    proposer = state.validators[block.proposer_index]
    domain = get_domain(state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(block.slot))
    signing_root = compute_signing_root(block, domain)
    if not bls.Verify(proposer.pubkey, signing_root, signed_beacon_block.signature):
        raise GossipReject("invalid proposer signature")

    # [New in Bellatrix]
    if is_execution_enabled(state, block.body):
        # [REJECT] The block's execution payload timestamp is correct with respect to the slot
        if execution_payload.timestamp != compute_time_at_slot(state.genesis_time, block.slot):
            raise GossipReject("incorrect execution payload timestamp")

        # [IGNORE] The block's parent passed validation but its execution payload is invalid
        if parent_payload_status == PAYLOAD_STATUS_INVALIDATED:
            raise GossipIgnore("block's parent is valid and its payload is invalid")

    # [REJECT] The block is from a higher slot than its parent
    if block.slot <= store.blocks[block.parent_root].slot:
        raise GossipReject("block is not from a higher slot than its parent")

    # [REJECT] The current finalized checkpoint is an ancestor of the block
    finalized_epoch = store.finalized_checkpoint.epoch
    finalized_checkpoint_block = get_checkpoint_block(store, block.parent_root, finalized_epoch)
    if finalized_checkpoint_block != store.finalized_checkpoint.root:
        raise GossipReject("finalized checkpoint is not an ancestor of block")

    # [REJECT] The block is proposed by the expected proposer for the slot
    # (if shuffling is not available, IGNORE instead and MAY be queued for later)
    parent_state = store.block_states[block.parent_root].copy()
    process_slots(parent_state, block.slot)
    expected_proposer = get_beacon_proposer_index(parent_state)
    if block.proposer_index != expected_proposer:
        raise GossipReject("block proposer_index does not match expected proposer")

    # Mark this block as seen
    seen.proposer_slots.add(proposer_slot_key)
```
