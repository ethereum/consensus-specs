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
- [Gossip validation](#gossip-validation)
  - [New `data_column_sidecar_{subnet_id}` (partial messages)](#new-data_column_sidecar_subnet_id-partial-messages)

<!-- mdformat-toc end -->

## Introduction

This document contains the consensus-layer definitions used for disseminating
data columns as partial columns in Fulu: the partial column types and
containers, and the gossip validation function for partial messages.

The partial column protocol itself is specified in the
[consensus-layer networking specification](https://github.com/ethereum/network-specs/blob/master/consensus/archive/beacon.5.md#partial-columns)
of the [network-specs](https://github.com/ethereum/network-specs) repository.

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

## Gossip validation

### New `data_column_sidecar_{subnet_id}` (partial messages)

Gossip validation for the
[`data_column_sidecar_{subnet_id}`](https://github.com/ethereum/network-specs/blob/master/consensus/archive/beacon.5.md#data_column_sidecar_subnet_id-partial-messages)
topic.

*Note*: Validating partial messages happens in two parts. First, the
`PartialDataColumnHeader` needs to be validated, then the cell and proof data.
Once a `PartialDataColumnHeader` is validated for a corresponding block on any
subnet (gossipsub topic), it can be used for all subnets. Due to the nature of
partial messages, it is possible to get the `PartialDataColumnHeader` with no
cells, and get cells in a future response.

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

        # [REJECT] The header's block's parent passes validation
        if parent_root not in store.block_states:
            raise GossipReject("header's parent failed validation")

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
