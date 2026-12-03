# Fulu Partial Columns -- Networking

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [New `CellsBitList`](#new-cellsbitlist)
  - [New `OptionalPartialDataColumnHeader`](#new-optionalpartialdatacolumnheader)
- [Containers](#containers)
  - [New `PartialDataColumnSidecar`](#new-partialdatacolumnsidecar)
  - [New `PartialDataColumnPartsMetadata`](#new-partialdatacolumnpartsmetadata)
  - [New `PartialDataColumnHeader`](#new-partialdatacolumnheader)
  - [New `PartialDataColumnGroupID`](#new-partialdatacolumngroupid)
- [Helpers](#helpers)
  - [New `verify_partial_data_column_header_inclusion_proof`](#new-verify_partial_data_column_header_inclusion_proof)
  - [New `verify_partial_data_column_sidecar_kzg_proofs`](#new-verify_partial_data_column_sidecar_kzg_proofs)
- [The gossip domain: gossipsub](#the-gossip-domain-gossipsub)
  - [Blob subnets](#blob-subnets)
    - [New `data_column_sidecar_{subnet_id}` (partial messages)](#new-data_column_sidecar_subnet_id-partial-messages)
  - [Partial columns for Cell Dissemination](#partial-columns-for-cell-dissemination)
    - [Partial message group ID](#partial-message-group-id)
    - [Parts metadata](#parts-metadata)
    - [Encoding and decoding responses](#encoding-and-decoding-responses)
    - [Eager pushing](#eager-pushing)
    - [Interaction with standard gossipsub](#interaction-with-standard-gossipsub)
      - [Requesting partial messages](#requesting-partial-messages)
      - [Mesh](#mesh)
      - [Fanout](#fanout)
      - [Scoring](#scoring)
      - [Forwarding](#forwarding)

<!-- mdformat-toc end -->

## Introduction

This document specifies how data columns are disseminated as partial columns in
Fulu, using gossipsub's
[Partial Message Extension](https://github.com/libp2p/specs/blob/master/pubsub/gossipsub/partial-messages.md)
to exchange individual cells and their proofs.

The specification of these changes continues in the same format as the network
specifications of previous upgrades, and assumes them as pre-requisite. In
particular, this document builds on the
[Fulu networking specification](../p2p-interface.md).

## Types

### New `CellsBitList`

```python
class CellsBitList(BitList):
    """
    A bitfield over the cells of a column, one bit per blob.
    """

    LIMIT = MAX_BLOB_COMMITMENTS_PER_BLOCK
```

### New `OptionalPartialDataColumnHeader`

```python
class OptionalPartialDataColumnHeader(List[PartialDataColumnHeader]):
    """
    A header that may or may not be present, encoded as a list of length zero
    or one.
    """

    LIMIT = 1
```

## Containers

### New `PartialDataColumnSidecar`

The `PartialDataColumnSidecar` is similar to the `DataColumnSidecar` container,
except that only the cells and proofs identified by the bitmap are present.

*Note*: The column index is inferred from the gossipsub topic subnet.

```python
class PartialDataColumnSidecar(Container):
    cells_present_bitmap: CellsBitList
    partial_column: DataColumn
    kzg_proofs: KZGProofs
    # Optional header, only sent on eager pushes
    header: OptionalPartialDataColumnHeader
```

### New `PartialDataColumnPartsMetadata`

Peers communicate the cells available with a bitmap. A set bit (`1`) at index
`i` means that the peer has the cell at index `i`. Peers explicitly request
cells with a second request bitmap of the same length that is set to `1` if the
peer would like to receive or provide this cell.

If a cell is available, its corresponding proof MUST be available.

This is encoded as the following SSZ container:

```python
class PartialDataColumnPartsMetadata(Container):
    available: CellsBitList
    requests: CellsBitList
```

This means that for each cell there are two bits of state. Where the first bit
represents the bit from the available bitlist, and the second bit represents the
bit from the requests bit.

| Bits | Description                                          |
| ---- | ---------------------------------------------------- |
| 00   | The peer does not have the cell and does not want it |
| 01   | The peer does not have the cell and does want it     |
| 1X   | The peer has the cell and is willing to provide it   |

Having a cell but not willing to provide it is functionally the same as not
having the cell and not wanting it, so it does not need a separate state.

### New `PartialDataColumnHeader`

The `PartialDataColumnHeader` is the header that is common to all columns for a
given block. It lets a peer identify which blobs are included in a block, as
well as validating cells and proofs. This header is only sent on eager pushes
because a peer can only make a request after having the data in this header.
This header can be derived from a beacon block or a `DataColumnSidecar`.

```python
class PartialDataColumnHeader(Container):
    kzg_commitments: BlobKZGCommitments
    signed_block_header: SignedBeaconBlockHeader
    kzg_commitments_inclusion_proof: KZGCommitmentsInclusionProof
```

### New `PartialDataColumnGroupID`

```python
class PartialDataColumnGroupID(Container):
    beacon_block_root: Root
```

## Helpers

### New `verify_partial_data_column_header_inclusion_proof`

```python
def verify_partial_data_column_header_inclusion_proof(header: PartialDataColumnHeader) -> bool:
    """
    Verify if the given KZG commitments are included in the given beacon block.
    """
    return is_valid_merkle_branch(
        leaf=hash_tree_root(header.kzg_commitments),
        branch=header.kzg_commitments_inclusion_proof,
        depth=KZG_COMMITMENTS_INCLUSION_PROOF_DEPTH,
        index=get_subtree_index(get_generalized_index(BeaconBlockBody, "blob_kzg_commitments")),
        root=header.signed_block_header.message.body_root,
    )
```

### New `verify_partial_data_column_sidecar_kzg_proofs`

```python
def verify_partial_data_column_sidecar_kzg_proofs(
    sidecar: PartialDataColumnSidecar,
    all_commitments: BlobKZGCommitments,
    column_index: ColumnIndex,
) -> bool:
    """
    Verify the KZG proofs.
    """
    # Get the blob indices from the bitmap
    blob_indices = [index for index, bit in enumerate(sidecar.cells_present_bitmap) if bit]

    # The cell index is the column index for all cells in this column
    cell_indices = [CellIndex(column_index)] * len(blob_indices)

    # Batch verify that the cells match the corresponding commitments and proofs
    try:
        return kzg.verify_cell_kzg_proof_batch(
            commitments_bytes=[all_commitments[index] for index in blob_indices],
            cell_indices=cell_indices,
            cells=sidecar.partial_column,
            proofs_bytes=sidecar.kzg_proofs,
        )
    except Exception:
        return False
```

*Note*: The function `kzg.verify_cell_kzg_proof_batch` is defined in
[cryptography-specs](https://github.com/ethereum/cryptography-specs) with the
following signature:

<!-- eth_consensus_specs: skip -->

```python
def verify_cell_kzg_proof_batch(
    commitments_bytes: Sequence[Bytes48],
    cell_indices: Sequence[CellIndex],
    cells: Sequence[Cell],
    proofs_bytes: Sequence[Bytes48],
) -> bool:
    """
    Return ``True`` if and only if all cells and their proofs match the
    commitments.
    """
```

## The gossip domain: gossipsub

Partial columns rely on gossipsub's
[Partial Message Extension](https://github.com/libp2p/specs/blob/master/pubsub/gossipsub/partial-messages.md),
which peers negotiate with the Extensions control message of
[gossipsub v1.3](https://github.com/libp2p/specs/blob/master/pubsub/gossipsub/gossipsub-v1.3.md).
Nodes that support partial columns MUST support gossipsub v1.3, protocol ID
`/meshsub/1.3.0`, and MAY fall back to the `/meshsub/1.1.0` protocol ID of the
[Phase 0 networking specification](../../phase0/p2p-interface.md) with peers
that do not.

### Blob subnets

#### New `data_column_sidecar_{subnet_id}` (partial messages)

*Note*: Validating partial messages happens in two parts. First, the
`PartialDataColumnHeader` needs to be validated, then the cell and proof data.
Once a `PartialDataColumnHeader` is validated for a corresponding block on any
subnet (gossipsub topic), it can be used for all subnets. Due to the nature of
partial messages, it is possible to get the `PartialDataColumnHeader` with no
cells, and get cells in a future response.

*Note*: The Partial Message Group ID is the SSZ encoded
`PartialDataColumnGroupID` prefixed with the version byte `0x00`.
Implementations MUST ignore unknown versions.

*Note*: The optional check "for cells the receiver already has, the sidecar's
cell and proof data are equal to the local copy" is not encoded below. The
sender MUST always send valid cell and proof data; receivers MAY perform this
equality check against their local copy as an additional safeguard.

```python
def validate_partial_data_column_sidecar_gossip(
    seen: Seen,
    store: Store,
    sidecar: PartialDataColumnSidecar,
    current_time_ms: Uint64,
    group_id: PartialDataColumnGroupID,
    column_index: ColumnIndex,
    block_payload_statuses: dict[Root, PayloadValidationStatus],
) -> None:
    """
    Validate a PartialDataColumnSidecar for gossip propagation on a subnet.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    has_header = len(sidecar.header) == 1
    num_cells_present = get_set_bit_count(sidecar.cells_present_bitmap)
    has_cells = num_cells_present > 0

    # [REJECT] A header and/or cells are present in the message
    if not (has_header or has_cells):
        raise GossipReject("partial message is semantically empty")

    # [REJECT] The cell count equals the number of set bits in the bitmap
    if len(sidecar.partial_column) != num_cells_present:
        raise GossipReject("number of cells does not match number of set bits")

    # [REJECT] The proof count equals the number of set bits in the bitmap
    if len(sidecar.kzg_proofs) != num_cells_present:
        raise GossipReject("number of proofs does not match number of set bits")

    if has_header:
        header = sidecar.header[0]
        block_header = header.signed_block_header.message
        epoch = compute_epoch_at_slot(block_header.slot)

        # [REJECT] The received header MUST equal any previously validated header for this block
        prior_header = seen.partial_data_column_headers.get(group_id.beacon_block_root)
        if prior_header is not None and prior_header != header:
            raise GossipReject("header differs from previously validated header")

        # [REJECT] The signed_block_header hash matches the partial message's group id
        if hash_tree_root(block_header) != group_id.beacon_block_root:
            raise GossipReject("header's block root does not match group id's block root")

        # [REJECT] The header's kzg_commitments list is non-empty
        if len(header.kzg_commitments) == 0:
            raise GossipReject("header's kzg_commitments is empty")

        # [REJECT] The header's kzg_commitments list respects the blob limit
        if len(header.kzg_commitments) > get_blob_parameters(epoch).max_blobs_per_block:
            raise GossipReject("header's kzg_commitments is too long")

        # [IGNORE] The header is not from a future slot
        # (MAY be queued for processing at the appropriate slot)
        if is_future_slot(store, block_header.slot, current_time_ms):
            raise GossipIgnore("header is from a future slot")

        # [IGNORE] The header is from a slot greater than the latest finalized slot
        finalized_slot = compute_start_slot_at_epoch(store.finalized_checkpoint.epoch)
        if block_header.slot <= finalized_slot:
            raise GossipIgnore("header is not from a slot greater than the latest finalized slot")

        # [IGNORE] The header's block's parent has been seen
        # (MAY be queued for processing once the parent block is retrieved)
        parent_root = block_header.parent_root
        if parent_root not in store.blocks:
            raise GossipIgnore("header's parent has not been seen")

        parent_payload_status = PAYLOAD_STATUS_NOT_VALIDATED
        if parent_root in block_payload_statuses:
            parent_payload_status = block_payload_statuses[parent_root]

        if parent_root not in store.block_states:
            if parent_payload_status == PAYLOAD_STATUS_NOT_VALIDATED:
                # [REJECT] The header's block's parent failed validation and its execution payload is optimistic
                raise GossipReject("header's parent is invalid and its payload is optimistic")

            # [IGNORE] The header's block's parent failed validation and its execution payload is processed
            raise GossipIgnore("header's parent is invalid and its payload is processed")

        # [IGNORE] The header's block's parent passed validation but its execution payload is invalid
        if parent_payload_status == PAYLOAD_STATUS_INVALIDATED:
            raise GossipIgnore("header's parent is valid and its payload is invalid")

        state = store.block_states[get_head(store).root]

        # [REJECT] The proposer index is a valid validator index
        if block_header.proposer_index >= len(state.validators):
            raise GossipReject("proposer index out of range")

        # [REJECT] The proposer signature of signed_block_header is valid
        proposer = state.validators[block_header.proposer_index]
        domain = get_domain(state, DOMAIN_BEACON_PROPOSER, epoch)
        signing_root = compute_signing_root(block_header, domain)
        if not bls.Verify(proposer.pubkey, signing_root, header.signed_block_header.signature):
            raise GossipReject("invalid proposer signature on header")

        # [REJECT] The header is from a higher slot than the header's block's parent
        if block_header.slot <= store.blocks[parent_root].slot:
            raise GossipReject("header is not from a higher slot than its parent")

        # [REJECT] The current finalized_checkpoint is an ancestor of the header's block
        finalized_epoch = store.finalized_checkpoint.epoch
        finalized_checkpoint_block = get_checkpoint_block(store, parent_root, finalized_epoch)
        if finalized_checkpoint_block != store.finalized_checkpoint.root:
            raise GossipReject("finalized checkpoint is not an ancestor of header's block")

        # [REJECT] The header's kzg_commitments inclusion proof is valid
        if not verify_partial_data_column_header_inclusion_proof(header):
            raise GossipReject("invalid header inclusion proof")

        # [REJECT] The header is proposed by the expected proposer_index
        # (if shuffling is not available, IGNORE instead and MAY be queued for later)
        parent_state = store.block_states[parent_root].copy()
        process_slots(parent_state, block_header.slot)
        expected_proposer = get_beacon_proposer_index(parent_state)
        if block_header.proposer_index != expected_proposer:
            raise GossipReject("header proposer_index does not match expected proposer")

        # Mark this header as seen
        seen.partial_data_column_headers[group_id.beacon_block_root] = header

    if has_cells:
        # [IGNORE] A valid corresponding PartialDataColumnHeader has been seen
        header = seen.partial_data_column_headers.get(group_id.beacon_block_root)
        if header is None:
            raise GossipIgnore("valid corresponding header has not been seen")

        block_header = header.signed_block_header.message

        # [IGNORE] The corresponding header is not from a future slot
        # (MAY be queued for processing at the appropriate slot)
        if is_future_slot(store, block_header.slot, current_time_ms):
            raise GossipIgnore("corresponding header is from a future slot")

        # [IGNORE] The corresponding header is from a slot greater than the latest finalized slot
        finalized_slot = compute_start_slot_at_epoch(store.finalized_checkpoint.epoch)
        if block_header.slot <= finalized_slot:
            raise GossipIgnore(
                "corresponding header is not from a slot greater than the latest finalized slot"
            )

        # [REJECT] The cells present bitmap length equals the number of header commitments
        if len(sidecar.cells_present_bitmap) != len(header.kzg_commitments):
            raise GossipReject("bitmap length does not match commitments length")

        # [REJECT] The sidecar's cell and proof data passes KZG verification
        if not verify_partial_data_column_sidecar_kzg_proofs(
            sidecar, header.kzg_commitments, column_index
        ):
            raise GossipReject("invalid sidecar kzg proofs")
```

### Partial columns for Cell Dissemination

Gossipsub's
[Partial Message Extension](https://github.com/libp2p/specs/blob/master/pubsub/gossipsub/partial-messages.md)
enables exchanging selective parts of a message rather than the whole. The
specification here describes how consensus-layer clients use Partial Messages to
disseminate cells along with their proofs.

#### Partial message group ID

When sending a partial message, the gossipsub group ID MUST be the SSZ encoded
`PartialDataColumnGroupID` prefixed with a single version byte. The version byte
MUST be `0x00`. Implementations MUST ignore unknown versions. Other versions may
be defined later.

#### Parts metadata

The parts metadata is encoded with the `PartialDataColumnPartsMetadata`
container.

#### Encoding and decoding responses

All responses MUST be encoded and decoded with the `PartialDataColumnSidecar`
container.

#### Eager pushing

In contrast to standard gossipsub, a client explicitly requests missing parts
from a peer. A client can send its request before receiving a peer's parts
metadata. This registers interest in certain parts, even if the peer does not
have these parts yet.

This request can introduce extra latency compared to a peer unconditionally
pushing messages, especially in the first hop of dissemination.

To address this tradeoff, a client MAY choose to eagerly push some (or all) of
the cells it has. Clients SHOULD only do this when they are reasonably confident
that a peer does not have the provided cells. For example, a proposer including
private blobs SHOULD eagerly push the cells corresponding to the private blobs.

Clients, by default, SHOULD NOT eagerly push cells when proposing a block.
Clients SHOULD expose a flag to opt-in to eagerly pushing all cells when
proposing a block.

Clients SHOULD eagerly push the `PartialDataColumnHeader` to inform peers as to
which blobs are included in this block, and therefore which cells they are
missing. Clients SHOULD NOT send a `PartialDataColumnHeader` to a peer that has
already sent the client a message, as that peer already has the header (it is a
prerequisite to sending a message).

Clients MAY choose to not eagerly push the `PartialDataColumnHeader` if it has
previously sent the header to the peer on another topic.

Clients SHOULD request cells from peers after validating a
`PartialDataColumnHeader`, even if the corresponding block has not been seen
yet.

#### Interaction with standard gossipsub

##### Requesting partial messages

A peer requests partial messages for a topic by setting the `requestsPartial`
field in gossipsub's `SubOpts` RPC message to `true`.

##### Mesh

The Partial Message Extension uses the same mesh peers for a given topic as the
standard gossipsub topics for `DataColumnSidecar`s.

##### Fanout

The Partial Message Extension uses the same fanout peers for a given topic as
the standard gossipsub topics for `DataColumnSidecar`s.

##### Scoring

On receiving useful novel data from a peer, the client should report to
gossipsub a positive first message delivery.

Clients SHOULD limit the rate at which a peer gets the first message delivery
reward to prevent a peer from scoring better by providing cells one at a time
rather than many cells at once.

On receiving invalid data, the client should report to gossipsub an invalid
message delivery.

##### Forwarding

Once clients can construct the full `DataColumnSidecar` after receiving missing
cells, they should forward the full `DataColumnSidecar` over standard gossipsub
to peers that do not support partial messages. This provides backwards
compatibility with nodes that do not yet support partial messages.

Avoid forwarding the full `DataColumnSidecar` message to peers that requested
partial messages for that given topic. It is purely redundant information.
