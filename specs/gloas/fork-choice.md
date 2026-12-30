# Gloas -- Fork Choice

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [New `PayloadStatus`](#new-payloadstatus)
  - [New `CustodyColumnBits`](#new-custodycolumnbits)
- [Constants](#constants)
- [Protocols](#protocols)
  - [`ExecutionEngine`](#executionengine)
    - [Modified `notify_forkchoice_updated`](#modified-notify_forkchoice_updated)
- [Helpers](#helpers)
  - [Modified `ForkChoiceNode`](#modified-forkchoicenode)
  - [Modified `PayloadAttributes`](#modified-payloadattributes)
  - [Modified `LatestMessage`](#modified-latestmessage)
  - [New `EquivocatingProposal`](#new-equivocatingproposal)
  - [Modified `Store`](#modified-store)
  - [Modified `get_forkchoice_store`](#modified-get_forkchoice_store)
  - [New `get_custody_column_bits`](#new-get_custody_column_bits)
  - [New `notify_ptc_messages`](#new-notify_ptc_messages)
  - [Modified `is_data_available`](#modified-is_data_available)
  - [New `is_payload_verified`](#new-is_payload_verified)
  - [New `payload_timeliness`](#new-payload_timeliness)
  - [New `payload_data_availability`](#new-payload_data_availability)
  - [New `get_parent_payload_status`](#new-get_parent_payload_status)
  - [New `is_parent_node_full`](#new-is_parent_node_full)
  - [Modified `get_ancestor`](#modified-get_ancestor)
  - [Modified `is_ancestor`](#modified-is_ancestor)
  - [Modified `get_checkpoint_block`](#modified-get_checkpoint_block)
  - [Modified `get_supported_node`](#modified-get_supported_node)
  - [New `is_previous_slot_payload_decision`](#new-is_previous_slot_payload_decision)
  - [New `should_build_on_full`](#new-should_build_on_full)
  - [New `should_extend_payload`](#new-should_extend_payload)
  - [New `get_payload_status_tiebreaker`](#new-get_payload_status_tiebreaker)
  - [New `get_proposal_roots`](#new-get_proposal_roots)
  - [New `should_apply_proposer_boost`](#new-should_apply_proposer_boost)
  - [Modified `get_weight`](#modified-get_weight)
  - [Modified `get_filtered_node_tree`](#modified-get_filtered_node_tree)
  - [Modified `get_node_children`](#modified-get_node_children)
  - [Modified `get_head`](#modified-get_head)
  - [Modified `get_latest_message_epoch`](#modified-get_latest_message_epoch)
  - [New `execution_payload_envelope_matches_block`](#new-execution_payload_envelope_matches_block)
  - [New `verify_execution_payload_envelope`](#new-verify_execution_payload_envelope)
  - [New `is_valid_dependent_root`](#new-is_valid_dependent_root)
  - [Modified `get_attestation_due_ms`](#modified-get_attestation_due_ms)
  - [Modified `get_aggregate_due_ms`](#modified-get_aggregate_due_ms)
  - [Modified `get_sync_message_due_ms`](#modified-get_sync_message_due_ms)
  - [Modified `get_contribution_due_ms`](#modified-get_contribution_due_ms)
  - [New `get_payload_due_ms`](#new-get_payload_due_ms)
  - [New `get_payload_attestation_due_ms`](#new-get_payload_attestation_due_ms)
  - [New `compute_timeliness`](#new-compute_timeliness)
  - [Proposer head and reorg helpers](#proposer-head-and-reorg-helpers)
    - [Modified `is_head_late`](#modified-is_head_late)
    - [Modified `is_head_weak`](#modified-is_head_weak)
    - [Modified `is_parent_strong`](#modified-is_parent_strong)
    - [Modified `is_proposer_equivocation`](#modified-is_proposer_equivocation)
    - [Modified `get_proposer_head`](#modified-get_proposer_head)
  - [`on_attestation` helpers](#on_attestation-helpers)
    - [Modified `validate_on_attestation`](#modified-validate_on_attestation)
    - [Modified `update_latest_messages`](#modified-update_latest_messages)
  - [`on_block` helpers](#on_block-helpers)
    - [Modified `record_block_timeliness`](#modified-record_block_timeliness)
    - [Modified `get_shuffling_dependent_root`](#modified-get_shuffling_dependent_root)
    - [Modified `update_proposer_boost_root`](#modified-update_proposer_boost_root)
- [Handlers](#handlers)
  - [Modified `on_block`](#modified-on_block)
  - [New `on_execution_payload_envelope`](#new-on_execution_payload_envelope)
  - [New `on_payload_attestation_message`](#new-on_payload_attestation_message)
  - [New `on_proposer_slashing`](#new-on_proposer_slashing)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork-choice accompanying the Gloas upgrade.

## Types

### New `PayloadStatus`

```python
class PayloadStatus(Uint8):
    """
    The fork-choice status of an execution payload, one of the
    ``PAYLOAD_STATUS_*`` values.
    """
```

### New `CustodyColumnBits`

```python
class CustodyColumnBits(BitVector):
    """
    Bits marking the data columns custodied by a node, one bit per column.
    """

    LENGTH = NUMBER_OF_COLUMNS
```

## Constants

| Name                                      | Value              |
| ----------------------------------------- | ------------------ |
| `PAYLOAD_TIMELY_THRESHOLD_DENOMINATOR`    | `Uint64(2)`        |
| `DATA_AVAILABILITY_THRESHOLD_DENOMINATOR` | `Uint64(2)`        |
| `PAYLOAD_STATUS_EMPTY`                    | `PayloadStatus(0)` |
| `PAYLOAD_STATUS_FULL`                     | `PayloadStatus(1)` |
| `PAYLOAD_STATUS_PENDING`                  | `PayloadStatus(2)` |
| `ATTESTATION_TIMELINESS_INDEX`            | `Uint64(0)`        |
| `PTC_TIMELINESS_INDEX`                    | `Uint64(1)`        |
| `NUM_BLOCK_TIMELINESS_DEADLINES`          | `Uint64(2)`        |

## Protocols

### `ExecutionEngine`

#### Modified `notify_forkchoice_updated`

In Gloas, `finalized_block_hash` and `safe_block_hash` values **MUST** be
computed as the following. All other semantics of `notify_forkchoice_updated`
and its invocation are inherited from prior forks.

- `finalized_block_hash = finalized_block_bid.parent_block_hash`,
- `safe_block_hash = get_safe_execution_block_hash(fcr_store)`.

Where:

- `finalized_block = store.blocks[store.finalized_checkpoint.root]`,
- `finalized_block_bid = finalized_block.body.signed_execution_payload_bid.message`.

*Note*: `get_safe_execution_block_hash` is modified in Gloas, see
[Fast Confirmation](./fast-confirmation.md#modified-get_safe_execution_block_hash).

*Note*: The execution engine uses `custody_columns` as its sampling set for blob
transactions in the transaction pool. This SHOULD be
`get_custody_column_bits(node_id, custody_group_count)` using the node's
advertised custody group count.

```python
def notify_forkchoice_updated(
    self: ExecutionEngine,
    head_block_hash: Hash32,
    safe_block_hash: Hash32,
    finalized_block_hash: Hash32,
    payload_attributes: PayloadAttributes | None,
    # [New in Gloas:EIP8070]
    custody_columns: CustodyColumnBits | None,
) -> PayloadId | None: ...
```

## Helpers

### Modified `ForkChoiceNode`

```python
@dataclass(eq=True, frozen=True)
class ForkChoiceNode:
    root: Root
    # [New in Gloas:EIP7732]
    payload_status: PayloadStatus  # One of PAYLOAD_STATUS_* values
```

### Modified `PayloadAttributes`

```python
@dataclass
class PayloadAttributes:
    timestamp: Uint64
    prev_randao: Bytes32
    suggested_fee_recipient: ExecutionAddress
    withdrawals: Sequence[Withdrawal]
    parent_beacon_block_root: Root
    # [New in Gloas:EIP7843]
    slot_number: Uint64
    # [New in Gloas]
    target_gas_limit: Uint64
```

### Modified `LatestMessage`

*Note*: The class is modified to keep track of the slot instead of the epoch.

```python
@dataclass(eq=True, frozen=True)
class LatestMessage:
    slot: Slot
    root: Root
    payload_present: bool
```

### New `EquivocatingProposal`

*Note*: This class records the fork-choice relevant data of a beacon block that
is known to have been equivocated, even when that block was never imported into
the store. The flag `is_timely` records whether the equivocation became known to
this node before the payload attestation deadline of `slot`.

```python
@dataclass(eq=True, frozen=True)
class EquivocatingProposal:
    slot: Slot
    proposer_index: ValidatorIndex
    is_timely: bool
```

### Modified `Store`

```python
@dataclass
class Store:
    time_ms: Uint64
    genesis_time_ms: Uint64
    justified_checkpoint: Checkpoint
    finalized_checkpoint: Checkpoint
    unrealized_justified_checkpoint: Checkpoint
    unrealized_finalized_checkpoint: Checkpoint
    proposer_boost_root: Root
    equivocating_indices: set[ValidatorIndex]
    blocks: dict[Root, BeaconBlock]
    block_states: dict[Root, BeaconState]
    # [Modified in Gloas:EIP7732]
    block_timeliness: dict[Root, list[bool]]
    checkpoint_states: dict[Checkpoint, BeaconState]
    latest_messages: dict[ValidatorIndex, LatestMessage]
    unrealized_justifications: dict[Root, Checkpoint]
    # [New in Gloas:EIP7732]
    payloads: dict[Root, ExecutionPayloadEnvelope]
    # [New in Gloas:EIP7732]
    payload_timeliness_vote: dict[Root, list[Boolean | None]]
    # [New in Gloas:EIP7732]
    payload_data_availability_vote: dict[Root, list[Boolean | None]]
    # [New in Gloas]
    equivocating_proposals: dict[Root, EquivocatingProposal]
```

### Modified `get_forkchoice_store`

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
        # [New in Gloas:EIP7732]
        block_timeliness={anchor_root: [True, True]},
        checkpoint_states={justified_checkpoint: anchor_state.copy()},
        latest_messages={},
        unrealized_justifications={anchor_root: justified_checkpoint},
        # [New in Gloas:EIP7732]
        payloads={},
        # [New in Gloas:EIP7732]
        payload_timeliness_vote={anchor_root: [None] * PTC_SIZE},
        # [New in Gloas:EIP7732]
        payload_data_availability_vote={anchor_root: [None] * PTC_SIZE},
        # [New in Gloas]
        equivocating_proposals={},
    )
```

### New `get_custody_column_bits`

```python
def get_custody_column_bits(node_id: NodeID, custody_group_count: Uint64) -> CustodyColumnBits:
    """
    Compute the bitvector of column indices custodied by ``node_id``.
    """
    bits = CustodyColumnBits()
    for custody_group in get_custody_groups(node_id, custody_group_count):
        for column in compute_columns_for_custody_group(custody_group):
            bits[column] = Boolean(True)
    return bits
```

### New `notify_ptc_messages`

```python
def notify_ptc_messages(
    store: Store, state: BeaconState, payload_attestations: Sequence[PayloadAttestation]
) -> None:
    """
    Extracts a list of ``PayloadAttestationMessage`` from ``payload_attestations`` and updates the store with them
    These Payload attestations are assumed to be in the beacon block hence signature verification is not needed
    """
    for payload_attestation in payload_attestations:
        indexed_payload_attestation = get_indexed_payload_attestation(state, payload_attestation)
        for idx in indexed_payload_attestation.attesting_indices:
            on_payload_attestation_message(
                store,
                PayloadAttestationMessage(
                    validator_index=idx,
                    data=payload_attestation.data,
                    signature=BLSSignature(),
                ),
                is_from_block=True,
            )
```

### Modified `is_data_available`

```python
def is_data_available(beacon_block_root: Root) -> bool:
    # `retrieve_column_sidecars_and_kzg_commitments` is implementation and
    # context dependent, replacing `retrieve_column_sidecars`. For the given
    # block root, it returns all column sidecars to sample, or raises an
    # exception if they are not available, in addition it returns all the
    # corresponding kzg commitments. The p2p network does not guarantee sidecar
    # retrieval outside of `MIN_EPOCHS_FOR_DATA_COLUMN_SIDECARS_REQUESTS` epochs.
    column_sidecars, kzg_commitments = retrieve_column_sidecars_and_kzg_commitments(
        beacon_block_root
    )
    return all(
        verify_data_column_sidecar(column_sidecar, kzg_commitments)
        and verify_data_column_sidecar_kzg_proofs(column_sidecar, kzg_commitments)
        for column_sidecar in column_sidecars
    )
```

### New `is_payload_verified`

```python
def is_payload_verified(store: Store, root: Root) -> bool:
    """
    Return whether the execution payload envelope for the beacon block with
    root ``root`` has been locally delivered and verified via
    ``on_execution_payload_envelope``.
    """
    return root in store.payloads
```

### New `payload_timeliness`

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
    ptc_size = len(store.payload_timeliness_vote[root])
    threshold = ptc_size // PAYLOAD_TIMELY_THRESHOLD_DENOMINATOR
    return sum(vote == timely for vote in votes) > threshold
```

### New `payload_data_availability`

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
    ptc_size = len(store.payload_data_availability_vote[root])
    threshold = ptc_size // DATA_AVAILABILITY_THRESHOLD_DENOMINATOR
    return sum(vote == available for vote in votes) > threshold
```

### New `get_parent_payload_status`

```python
def get_parent_payload_status(store: Store, block: BeaconBlock) -> PayloadStatus:
    parent = store.blocks[block.parent_root]
    parent_block_hash = block.body.signed_execution_payload_bid.message.parent_block_hash
    message_block_hash = parent.body.signed_execution_payload_bid.message.block_hash
    return PAYLOAD_STATUS_FULL if parent_block_hash == message_block_hash else PAYLOAD_STATUS_EMPTY
```

### New `is_parent_node_full`

```python
def is_parent_node_full(store: Store, block: BeaconBlock) -> bool:
    return get_parent_payload_status(store, block) == PAYLOAD_STATUS_FULL
```

### Modified `get_ancestor`

*Note*: `get_ancestor` is modified to return whether the chain is based on an
*empty* or *full* block.

```python
def get_ancestor(store: Store, node: ForkChoiceNode, slot: Slot) -> ForkChoiceNode:
    block = store.blocks[node.root]
    if block.slot > slot:
        # [Modified in Gloas:EIP7732]
        parent = ForkChoiceNode(
            root=block.parent_root,
            payload_status=get_parent_payload_status(store, block),
        )
        return get_ancestor(store, parent, slot)
    return node
```

### Modified `is_ancestor`

*Note*: This function is modified to handle relation between *pending*, *empty*
and *full* fork choice nodes.

```python
def is_ancestor(store: Store, node: ForkChoiceNode, ancestor: ForkChoiceNode) -> bool:
    node_ancestor = get_ancestor(store, node, store.blocks[ancestor.root].slot)
    if node_ancestor.root != ancestor.root:
        return False

    # [New in Gloas:EIP7732]
    return (
        node_ancestor.payload_status == ancestor.payload_status
        or ancestor.payload_status == PAYLOAD_STATUS_PENDING
    )
```

### Modified `get_checkpoint_block`

```python
def get_checkpoint_block(store: Store, root: Root, epoch: Epoch) -> Root:
    """
    Compute the checkpoint block for epoch ``epoch`` in the chain of block ``root``
    """
    epoch_first_slot = compute_start_slot_at_epoch(epoch)
    # [Modified in Gloas:EIP7732]
    node = ForkChoiceNode(root=root, payload_status=PAYLOAD_STATUS_PENDING)
    return get_ancestor(store, node, epoch_first_slot).root
```

### Modified `get_supported_node`

*Note*: `get_supported_node` is modified to set the `payload_status`.

```python
def get_supported_node(store: Store, message: LatestMessage) -> ForkChoiceNode:
    """
    Return a node supported by the ``message``.
    """
    # [New in Gloas:EIP7732]
    block = store.blocks[message.root]
    if block.slot < message.slot:
        if message.payload_present:
            payload_status = PAYLOAD_STATUS_FULL
        else:
            payload_status = PAYLOAD_STATUS_EMPTY
    else:
        payload_status = PAYLOAD_STATUS_PENDING

    # [Modified in Gloas:EIP7732]
    return ForkChoiceNode(root=message.root, payload_status=payload_status)
```

### New `is_previous_slot_payload_decision`

*Note*: This predicate identifies the case where a block from the previous slot
has not yet received the attestations that resolve its payload as *empty* or
*full*, so the choice cannot be made by weight.

```python
def is_previous_slot_payload_decision(store: Store, node: ForkChoiceNode) -> bool:
    is_previous_slot = store.blocks[node.root].slot + 1 == get_current_slot(store)
    is_payload_decision = node.payload_status in [PAYLOAD_STATUS_EMPTY, PAYLOAD_STATUS_FULL]
    return is_previous_slot and is_payload_decision
```

### New `should_build_on_full`

*Note*: This function is called by the proposer to decide whether to build on
top of the *empty* or *full* parent node. For a node from an earlier slot, it
follows the node's payload status. For a *full* node from the previous slot, it
considers the PTC view on both payload timeliness and data availability.

```python
def should_build_on_full(store: Store, head: ForkChoiceNode, slot: Slot) -> bool:
    assert head.payload_status != PAYLOAD_STATUS_PENDING
    if store.blocks[head.root].slot + 1 != slot:
        return head.payload_status == PAYLOAD_STATUS_FULL
    if head.payload_status == PAYLOAD_STATUS_EMPTY:
        return False
    if payload_timeliness(store, head.root, timely=False):
        return False
    if payload_data_availability(store, head.root, available=False):
        return False
    return True
```

### New `should_extend_payload`

*Note*: This function decides whether to extend an available payload
corresponding to the beacon block `root` from the previous slot. It extends the
payload when the PTC view supports both payload timeliness and data
availability. Otherwise, it still extends unless the proposer boost block builds
on the beacon block `root` and chooses *empty*.

```python
def should_extend_payload(store: Store, root: Root) -> bool:
    assert store.blocks[root].slot + 1 == get_current_slot(store)
    if not is_payload_verified(store, root):
        return False
    proposer_root = store.proposer_boost_root
    payload_is_timely = payload_timeliness(store, root, timely=True)
    payload_data_is_available = payload_data_availability(store, root, available=True)
    return (
        (payload_is_timely and payload_data_is_available)
        or proposer_root == Root()
        or store.blocks[proposer_root].parent_root != root
        or is_parent_node_full(store, store.blocks[proposer_root])
    )
```

### New `get_payload_status_tiebreaker`

```python
def get_payload_status_tiebreaker(store: Store, node: ForkChoiceNode) -> Uint8:
    if is_previous_slot_payload_decision(store, node):
        # To decide on a payload from the previous slot, choose
        # between FULL and EMPTY based on `should_extend_payload`
        if node.payload_status == PAYLOAD_STATUS_EMPTY:
            return Uint8(1)
        if should_extend_payload(store, node.root):
            return Uint8(2)
        return Uint8(0)
    else:
        return node.payload_status
```

### New `get_proposal_roots`

```python
def get_proposal_roots(
    store: Store, slot: Slot, proposer_index: ValidatorIndex, timely: bool = False
) -> set[Root]:
    """
    Return the roots of the beacon blocks known to have been proposed by
    ``proposer_index`` at ``slot``, taking into consideration both the imported
    blocks and the equivocations recorded by ``on_proposer_slashing``. If
    ``timely`` is set, only return the roots that became known to this node
    before the payload attestation deadline of ``slot``.
    """
    roots = {
        root
        for root, block in store.blocks.items()
        if (
            block.slot == slot
            and block.proposer_index == proposer_index
            and (not timely or store.block_timeliness[root][PTC_TIMELINESS_INDEX])
        )
    }
    return roots | {
        root
        for root, proposal in store.equivocating_proposals.items()
        if (
            proposal.slot == slot
            and proposal.proposer_index == proposer_index
            and (not timely or proposal.is_timely)
        )
    }
```

### New `should_apply_proposer_boost`

```python
def should_apply_proposer_boost(store: Store) -> bool:
    if store.proposer_boost_root == Root():
        return False

    block = store.blocks[store.proposer_boost_root]
    parent_root = block.parent_root
    parent = store.blocks[parent_root]
    slot = block.slot

    # Apply proposer boost if `parent` is not from the previous slot
    if parent.slot + 1 < slot:
        return True

    # Apply proposer boost if `parent` is not weak
    if not is_head_weak(store, parent_root):
        return True

    # If `parent` is weak and from the previous slot, apply
    # proposer boost if there are no early equivocations
    equivocations = get_proposal_roots(store, parent.slot, parent.proposer_index, timely=True)

    return len(equivocations - {parent_root}) == 0
```

### Modified `get_weight`

```python
def get_weight(store: Store, node: ForkChoiceNode) -> Gwei:
    # [New in Gloas:EIP7732]
    if is_previous_slot_payload_decision(store, node):
        return Gwei(0)

    state = get_checkpoint_state(store, store.justified_checkpoint)
    attestation_score = get_attestation_score(store, node, state)
    # [Modified in Gloas:EIP7732]
    if not should_apply_proposer_boost(store):
        # Return only attestation score if proposer boost should not apply
        return attestation_score

    # Calculate proposer score if proposer boost should apply
    proposer_score = Gwei(0)
    # [Modified in Gloas:EIP7732]
    proposer_boost_node = ForkChoiceNode(
        root=store.proposer_boost_root, payload_status=PAYLOAD_STATUS_PENDING
    )
    # Boost is applied if ``node`` is an ancestor of ``proposer_boost_node``
    if is_ancestor(store, proposer_boost_node, node):
        proposer_score = get_proposer_score(store)

    return attestation_score + proposer_score
```

### Modified `get_filtered_node_tree`

```python
def get_filtered_node_tree(store: Store) -> Sequence[ForkChoiceNode]:
    """
    Retrieve a filtered node tree from ``store``, only returning branches
    whose leaf state's justified/finalized info agrees with that in ``store``.
    """
    # [Modified in Gloas:EIP7732]
    base = ForkChoiceNode(
        root=store.justified_checkpoint.root,
        payload_status=PAYLOAD_STATUS_PENDING,
    )
    return filter_node_tree(store, base)
```

### Modified `get_node_children`

*Note*: This function is modified to introduce new type of children nodes
representing *full* and *empty* blocks.

```python
def get_node_children(store: Store, node: ForkChoiceNode) -> Sequence[ForkChoiceNode]:
    if node.payload_status == PAYLOAD_STATUS_PENDING:
        children = [ForkChoiceNode(root=node.root, payload_status=PAYLOAD_STATUS_EMPTY)]
        if is_payload_verified(store, node.root):
            children.append(ForkChoiceNode(root=node.root, payload_status=PAYLOAD_STATUS_FULL))
        return children
    else:
        return [
            ForkChoiceNode(root=root, payload_status=PAYLOAD_STATUS_PENDING)
            for root in store.blocks
            if (
                store.blocks[root].parent_root == node.root
                and node.payload_status == get_parent_payload_status(store, store.blocks[root])
            )
        ]
```

### Modified `get_head`

*Note*: Modified to use `get_payload_status_tiebreaker` to break the ties
between *full* and *empty* nodes including a guard that ensures that *pending*
node is never returned.

```python
def get_head(store: Store) -> ForkChoiceNode:
    # Get filtered node tree that only includes viable branches
    nodes = get_filtered_node_tree(store)

    # [New in Gloas:EIP7732]
    # Return empty node if there are no viable nodes
    if not any(nodes):
        return ForkChoiceNode(
            root=store.justified_checkpoint.root,
            payload_status=PAYLOAD_STATUS_EMPTY,
        )

    # Execute the LMD-GHOST fork-choice
    head = ForkChoiceNode(
        root=store.justified_checkpoint.root,
        # [New in Gloas:EIP7732]
        payload_status=PAYLOAD_STATUS_PENDING,
    )

    while True:
        children = [child for child in get_node_children(store, head) if child in nodes]
        if len(children) == 0:
            return head
        # Sort by latest attesting balance with ties broken lexicographically
        head = max(
            children,
            key=lambda child: (
                get_weight(store, child),
                child.root,
                # [New in Gloas:EIP7732]
                get_payload_status_tiebreaker(store, child),
            ),
        )
```

### Modified `get_latest_message_epoch`

```python
def get_latest_message_epoch(latest_message: LatestMessage) -> Epoch:
    return compute_epoch_at_slot(latest_message.slot)
```

### New `execution_payload_envelope_matches_block`

```python
def execution_payload_envelope_matches_block(
    envelope: ExecutionPayloadEnvelope,
    beacon_block_root: Root,
    slot: Slot,
    parent_beacon_block_root: Root,
    parent_block_hash: Hash32,
    bid: ExecutionPayloadBid,
) -> bool:
    if envelope.builder_index != bid.builder_index:
        return False
    if envelope.payload.gas_limit != bid.gas_limit:
        return False
    if envelope.payload.slot_number != slot:
        return False
    if envelope.beacon_block_root != beacon_block_root:
        return False
    if envelope.parent_beacon_block_root != parent_beacon_block_root:
        return False
    if envelope.payload.prev_randao != bid.prev_randao:
        return False
    if envelope.payload.block_hash != bid.block_hash:
        return False
    if envelope.payload.parent_hash != parent_block_hash:
        return False
    if hash_tree_root(envelope.execution_requests) != bid.execution_requests_root:
        return False

    return True
```

### New `verify_execution_payload_envelope`

```python
def verify_execution_payload_envelope(
    state: BeaconState,
    signed_envelope: SignedExecutionPayloadEnvelope,
    execution_engine: ExecutionEngine,
) -> None:
    envelope = signed_envelope.message
    payload = envelope.payload

    header = state.latest_block_header.copy()
    header.state_root = hash_tree_root(state)
    block_root = hash_tree_root(header)

    assert execution_payload_envelope_matches_block(
        envelope,
        block_root,
        state.slot,
        state.latest_block_header.parent_root,
        state.latest_block_hash,
        state.latest_execution_payload_bid,
    )

    assert payload.timestamp == compute_time_at_slot(state.genesis_time, state.slot)
    assert hash_tree_root(payload.withdrawals) == hash_tree_root(state.payload_expected_withdrawals)
    assert verify_execution_payload_envelope_signature(state, signed_envelope)

    versioned_hashes = VersionedHashes()
    for commitment in state.latest_execution_payload_bid.blob_kzg_commitments:
        versioned_hashes.append(kzg_commitment_to_versioned_hash(commitment))

    assert execution_engine.verify_and_notify_new_payload(
        NewPayloadRequest(
            execution_payload=payload,
            versioned_hashes=versioned_hashes,
            parent_beacon_block_root=envelope.parent_beacon_block_root,
            execution_requests=envelope.execution_requests,
        )
    )
```

### New `is_valid_dependent_root`

```python
def is_valid_dependent_root(store: Store, root: Root, dependent_slot: Slot) -> bool:
    """
    Check if the block with the given ``root`` is a possible dependent block
    for the given ``dependent_slot``, meaning that on some branch it is, or
    could become, the latest block at or before ``dependent_slot``.
    """
    if root == get_head(store).root:
        return True
    for block in store.blocks.values():
        if block.parent_root == root:
            if block.slot > dependent_slot:
                return True
    return False
```

### Modified `get_attestation_due_ms`

```python
def get_attestation_due_ms() -> Uint64:
    # [Modified in Gloas]
    return get_slot_component_duration_ms(ATTESTATION_DUE_BPS_GLOAS)
```

### Modified `get_aggregate_due_ms`

```python
def get_aggregate_due_ms() -> Uint64:
    # [Modified in Gloas]
    return get_slot_component_duration_ms(AGGREGATE_DUE_BPS_GLOAS)
```

### Modified `get_sync_message_due_ms`

```python
def get_sync_message_due_ms() -> Uint64:
    # [Modified in Gloas]
    return get_slot_component_duration_ms(SYNC_MESSAGE_DUE_BPS_GLOAS)
```

### Modified `get_contribution_due_ms`

```python
def get_contribution_due_ms() -> Uint64:
    # [Modified in Gloas]
    return get_slot_component_duration_ms(CONTRIBUTION_DUE_BPS_GLOAS)
```

### New `get_payload_due_ms`

```python
def get_payload_due_ms() -> Uint64:
    return get_slot_component_duration_ms(PAYLOAD_DUE_BPS)
```

### New `get_payload_attestation_due_ms`

```python
def get_payload_attestation_due_ms() -> Uint64:
    return get_slot_component_duration_ms(PAYLOAD_ATTESTATION_DUE_BPS)
```

### New `compute_timeliness`

```python
def compute_timeliness(store: Store, slot: Slot) -> list[bool]:
    """
    Return, for each block timeliness deadline, whether the current store time
    is before that deadline of ``slot``.
    """
    time_into_slot_ms = get_time_into_slot_ms(store)
    is_current_slot = get_current_slot(store) == slot
    return [
        is_current_slot and time_into_slot_ms < threshold
        for threshold in [get_attestation_due_ms(), get_payload_attestation_due_ms()]
    ]
```

### Proposer head and reorg helpers

#### Modified `is_head_late`

*Note*: The only change is that `store.block_timeliness[root]` now records
timeliness with respect to two different deadlines. `is_head_late` takes into
account timeliness with respect to the attestation deadline, which is retrieved
at `ATTESTATION_TIMELINESS_INDEX`.

```python
def is_head_late(store: Store, head_root: Root) -> bool:
    return not store.block_timeliness[head_root][ATTESTATION_TIMELINESS_INDEX]
```

#### Modified `is_head_weak`

```python
def is_head_weak(store: Store, head_root: Root) -> bool:
    # Calculate weight threshold for weak head
    justified_state = get_checkpoint_state(store, store.justified_checkpoint)
    reorg_threshold = calculate_committee_fraction(justified_state, REORG_HEAD_WEIGHT_THRESHOLD)

    # Compute head weight including equivocations
    head_state = store.block_states[head_root]
    head_block = store.blocks[head_root]
    epoch = compute_epoch_at_slot(head_block.slot)
    # [Modified in Gloas:EIP7732]
    head_node = ForkChoiceNode(root=head_root, payload_status=PAYLOAD_STATUS_PENDING)
    head_weight = get_attestation_score(store, head_node, justified_state)
    for index in range(get_committee_count_per_slot(head_state, epoch)):
        committee = get_beacon_committee(head_state, head_block.slot, CommitteeIndex(index))
        head_weight += Gwei(
            sum(
                justified_state.validators[index].effective_balance
                for index in committee
                if index in store.equivocating_indices
            )
        )

    return head_weight < reorg_threshold
```

#### Modified `is_parent_strong`

*Note*: This function is modified to measure support for the parent beacon block
root regardless of its payload status.

```python
def is_parent_strong(store: Store, root: Root) -> bool:
    justified_state = get_checkpoint_state(store, store.justified_checkpoint)
    parent_threshold = calculate_committee_fraction(justified_state, REORG_PARENT_WEIGHT_THRESHOLD)
    parent_root = store.blocks[root].parent_root
    # [Modified in Gloas:EIP7732]
    parent_node = ForkChoiceNode(root=parent_root, payload_status=PAYLOAD_STATUS_PENDING)
    parent_weight = get_attestation_score(store, parent_node, justified_state)
    return parent_weight > parent_threshold
```

#### Modified `is_proposer_equivocation`

*Note*: `is_proposer_equivocation` is modified to check against the
equivocations recorded by `on_proposer_slashing`.

```python
def is_proposer_equivocation(store: Store, root: Root) -> bool:
    block = store.blocks[root]
    # [Modified in Gloas]
    matching_roots = get_proposal_roots(store, block.slot, block.proposer_index)
    return len(matching_roots) > 1
```

#### Modified `get_proposer_head`

*Note*: This function is modified to preserve the payload status of the parent
node when a proposer re-org is selected.

```python
def get_proposer_head(store: Store, head_node: ForkChoiceNode, slot: Slot) -> ForkChoiceNode:
    head_block = store.blocks[head_node.root]
    parent_root = head_block.parent_root
    parent_block = store.blocks[parent_root]
    # [Modified in Gloas:EIP7732]
    parent_payload_status = get_parent_payload_status(store, head_block)
    parent_node = ForkChoiceNode(root=parent_root, payload_status=parent_payload_status)

    # Only re-org the head block if it arrived later than the attestation deadline.
    head_late = is_head_late(store, head_node.root)

    # Ensure that the FFG information of the new head will be competitive with the current head.
    ffg_competitive = is_ffg_competitive(store, head_node.root, parent_root)

    # Do not re-org if the chain is not finalizing with acceptable frequency.
    finalization_ok = is_finalization_ok(store, slot)

    # Only re-org if we are proposing on-time.
    proposing_on_time = is_proposing_on_time(store)

    # Only re-org a single slot at most.
    parent_slot_ok = parent_block.slot + 1 == head_block.slot
    current_time_ok = head_block.slot + 1 == slot
    single_slot_reorg = parent_slot_ok and current_time_ok

    # Check that the head has few enough votes to be overpowered by our proposer boost.
    assert store.proposer_boost_root != head_node.root  # ensure boost has worn off
    head_weak = is_head_weak(store, head_node.root)

    # Check that the missing votes are assigned to the parent and not being hoarded.
    parent_strong = is_parent_strong(store, head_node.root)

    # Re-org more aggressively if there is a proposer equivocation in the previous slot.
    proposer_equivocation = is_proposer_equivocation(store, head_node.root)

    if all([
        head_late,
        ffg_competitive,
        finalization_ok,
        proposing_on_time,
        single_slot_reorg,
        head_weak,
        parent_strong,
    ]):
        # We can re-org the current head by building upon its parent node.
        return parent_node
    elif all([head_weak, current_time_ok, proposer_equivocation]):
        return parent_node
    else:
        return head_node
```

### `on_attestation` helpers

#### Modified `validate_on_attestation`

```python
def validate_on_attestation(store: Store, attestation: Attestation, is_from_block: bool) -> None:
    target = attestation.data.target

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

    # [New in Gloas:EIP7732]
    assert attestation.data.index in [0, 1]
    if block_slot == attestation.data.slot:
        assert attestation.data.index == 0
    # [New in Gloas:EIP7732]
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

#### Modified `update_latest_messages`

*Note*: The function `update_latest_messages` is updated to use the attestation
slot instead of target. Notice that this function is only called on validated
attestations and validators cannot attest twice in the same epoch without
equivocating. Notice also that target epoch number and slot number are validated
on `validate_on_attestation`.

```python
def update_latest_messages(
    store: Store, attesting_indices: Sequence[ValidatorIndex], attestation: Attestation
) -> None:
    slot = attestation.data.slot
    beacon_block_root = attestation.data.beacon_block_root
    payload_present = attestation.data.index == 1
    non_equivocating_attesting_indices = [
        index for index in attesting_indices if index not in store.equivocating_indices
    ]
    for i in non_equivocating_attesting_indices:
        if i not in store.latest_messages or slot > store.latest_messages[i].slot:
            # [Modified in Gloas:EIP7732]
            store.latest_messages[i] = LatestMessage(
                slot=slot,
                root=beacon_block_root,
                payload_present=payload_present,
            )
```

### `on_block` helpers

#### Modified `record_block_timeliness`

```python
def record_block_timeliness(store: Store, root: Root) -> None:
    # [Modified in Gloas:EIP7732]
    store.block_timeliness[root] = compute_timeliness(store, store.blocks[root].slot)
```

#### Modified `get_shuffling_dependent_root`

```python
def get_shuffling_dependent_root(store: Store, root: Root, epoch: Epoch) -> Root:
    # [Modified in Gloas:EIP7732]
    node = ForkChoiceNode(
        root=root,
        payload_status=PAYLOAD_STATUS_PENDING,
    )
    dependent_slot = compute_shuffling_dependent_slot(epoch)
    return get_ancestor(store, node, dependent_slot).root
```

#### Modified `update_proposer_boost_root`

```python
def update_proposer_boost_root(store: Store, head: Root, root: Root) -> None:
    is_first_block = store.proposer_boost_root == Root()
    # [Modified in Gloas:EIP7732]
    is_timely = store.block_timeliness[root][ATTESTATION_TIMELINESS_INDEX]
    epoch = get_current_store_epoch(store)
    head_dependent_root = get_shuffling_dependent_root(store, head, epoch)
    block_dependent_root = get_shuffling_dependent_root(store, root, epoch)
    is_same_dependent_root = head_dependent_root == block_dependent_root

    # Add proposer score boost if the block is timely, not conflicting with an
    # existing block, with the same dependent root as the canonical chain head.
    if is_timely and is_first_block and is_same_dependent_root:
        store.proposer_boost_root = root
```

## Handlers

### Modified `on_block`

*Note*: The handler `on_block` is modified to assert that the parent payload has
been verified (`is_payload_verified`) when the block builds on a full parent. In
addition we delay the checking of blob data availability until the processing of
the execution payload.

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

    # Attester slashings are disabled
    if compute_epoch_at_slot(block.slot) >= ATTESTER_SLASHINGS_DISABLED_EPOCH:
        assert len(block.body.attester_slashings) == 0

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
    store.payload_timeliness_vote[block_root] = [None] * PTC_SIZE
    store.payload_data_availability_vote[block_root] = [None] * PTC_SIZE

    # Notify the store about the payload_attestations in the block
    notify_ptc_messages(store, state, block.body.payload_attestations)

    record_block_timeliness(store, block_root)
    update_proposer_boost_root(store, head.root, block_root)

    # Update checkpoints in store if necessary
    update_checkpoints(store, state.current_justified_checkpoint, state.finalized_checkpoint)

    # Eagerly compute unrealized justification and finality.
    compute_pulled_up_tip(store, block_root)
```

### New `on_execution_payload_envelope`

The handler `on_execution_payload_envelope` is called when the node receives a
`SignedExecutionPayloadEnvelope` to sync.

```python
def on_execution_payload_envelope(
    store: Store, signed_envelope: SignedExecutionPayloadEnvelope
) -> None:
    """
    Run ``on_execution_payload_envelope`` upon receiving a new execution payload envelope.
    """
    envelope = signed_envelope.message
    # The corresponding beacon block root needs to be known
    assert envelope.beacon_block_root in store.block_states

    # Check if blob data is available
    # If not, this payload MAY be queued and subsequently considered when blob data becomes available
    assert is_data_available(envelope.beacon_block_root)

    state = store.block_states[envelope.beacon_block_root]

    # Verify the execution payload envelope
    verify_execution_payload_envelope(state, signed_envelope, EXECUTION_ENGINE)

    # Add execution payload envelope to the store
    store.payloads[envelope.beacon_block_root] = envelope
```

### New `on_payload_attestation_message`

```python
def on_payload_attestation_message(
    store: Store, ptc_message: PayloadAttestationMessage, is_from_block: bool = False
) -> None:
    """
    Run ``on_payload_attestation_message`` upon receiving a new payload attestation message
    from either within a block or directly on the wire.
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

    # Verify the signature and check that its for the current slot if it is coming from the wire
    if not is_from_block:
        # Check that the attestation is for the current slot
        assert data.slot == get_current_slot(store)
        # Verify the signature
        assert is_valid_indexed_payload_attestation(
            state,
            IndexedPayloadAttestation(
                attesting_indices=PayloadTimelinessCommitteeIndices(
                    data=[ptc_message.validator_index]
                ),
                data=data,
                signature=ptc_message.signature,
            ),
        )

    # Update the votes for the block
    payload_timeliness_vote = store.payload_timeliness_vote[data.beacon_block_root]
    payload_data_availability_vote = store.payload_data_availability_vote[data.beacon_block_root]
    for ptc_index in ptc_indices:
        payload_timeliness_vote[ptc_index] = data.payload_present
        payload_data_availability_vote[ptc_index] = data.blob_data_available
```

### New `on_proposer_slashing`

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

    state = store.block_states[store.justified_checkpoint.root]
    assert header_1.proposer_index < len(state.validators)

    proposer = state.validators[header_1.proposer_index]
    for signed_header in (proposer_slashing.signed_header_1, proposer_slashing.signed_header_2):
        domain = get_domain(
            state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(signed_header.message.slot)
        )
        signing_root = compute_signing_root(signed_header.message, domain)
        assert bls.Verify(proposer.pubkey, signing_root, signed_header.signature)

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
