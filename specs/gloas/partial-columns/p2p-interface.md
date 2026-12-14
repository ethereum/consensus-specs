# Gloas Partial Columns -- Networking

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [Modified `CellsBitList`](#modified-cellsbitlist)
- [Containers](#containers)
  - [Modified `PartialDataColumnSidecar`](#modified-partialdatacolumnsidecar)
  - [Modified `PartialDataColumnPartsMetadata`](#modified-partialdatacolumnpartsmetadata)
  - [Modified `PartialDataColumnGroupID`](#modified-partialdatacolumngroupid)
- [Gossip validation](#gossip-validation)
  - [Modified `data_column_sidecar_{subnet_id}` (partial messages)](#modified-data_column_sidecar_subnet_id-partial-messages)

<!-- mdformat-toc end -->

## Introduction

This document contains the Gloas modifications to the consensus-layer
definitions used for disseminating data columns as partial columns. It builds on
the
[Fulu partial columns document](../../fulu/partial-columns/p2p-interface.md).

The partial column protocol itself is specified in the
[consensus-layer networking specification](https://github.com/ethereum/network-specs/blob/master/consensus/beacon.md#partial-columns)
of the [network-specs](https://github.com/ethereum/network-specs) repository.

## Types

### Modified `CellsBitList`

```python
# [Modified in Gloas:EIP7688]
class CellsBitList(ProgressiveBitList):
    """
    A bitfield over the cells of a column, one bit per blob.
    """

    LIMIT = MAX_BLOB_COMMITMENTS_PER_BLOCK
```

## Containers

### Modified `PartialDataColumnSidecar`

```python
class PartialDataColumnSidecar(Container):
    cells_present_bitmap: CellsBitList
    partial_column: DataColumn
    kzg_proofs: KZGProofs
    # [Modified in Gloas:EIP7732]
    # Removed `header`
```

### Modified `PartialDataColumnPartsMetadata`

```python
class PartialDataColumnPartsMetadata(Container):
    # [Modified in Gloas:EIP7688]
    available: CellsBitList
    # [Modified in Gloas:EIP7688]
    requests: CellsBitList
```

### Modified `PartialDataColumnGroupID`

```python
class PartialDataColumnGroupID(Container):
    beacon_block_root: Root
    # [New in Gloas:EIP7732]
    slot: Slot
```

## Gossip validation

### Modified `data_column_sidecar_{subnet_id}` (partial messages)

Gossip validation for the
[`data_column_sidecar_{subnet_id}`](https://github.com/ethereum/network-specs/blob/master/consensus/beacon.md#data_column_sidecar_subnet_id-partial-messages)
topic.

*Note*: The KZG commitments needed to verify a partial sidecar are now carried
by the bid at
`block.body.signed_execution_payload_bid.message.blob_kzg_commitments`, where
`block` is the `BeaconBlock` with root `group_id.beacon_block_root`. All
header-related validations from Fulu are removed; their role is taken over by
the bid commitments and the corresponding block validation.

*Note*: The optional check "for cells the receiver already has, the sidecar's
cell and proof data are equal to the local copy" is not encoded below. The
sender MUST always send valid cell and proof data; receivers MAY perform this
equality check against their local copy as an additional safeguard.

```python
def validate_partial_data_column_sidecar_gossip(
    # [Modified in Gloas:EIP7732]
    # Removed `seen`
    store: Store,
    sidecar: PartialDataColumnSidecar,
    # [Modified in Gloas:EIP7732]
    # Removed `current_time_ms`
    group_id: PartialDataColumnGroupID,
    column_index: ColumnIndex,
) -> None:
    """
    Validate a PartialDataColumnSidecar for gossip propagation on a subnet.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    num_cells_present = get_set_bit_count(sidecar.cells_present_bitmap)

    # [Modified in Gloas:EIP7732]
    # [REJECT] The message contains at least one cell
    if num_cells_present == 0:
        raise GossipReject("partial message is semantically empty")

    # [REJECT] The cell count equals the number of set bits in the bitmap
    if len(sidecar.partial_column) != num_cells_present:
        raise GossipReject("number of cells does not match number of set bits")

    # [REJECT] The proof count equals the number of set bits in the bitmap
    if len(sidecar.kzg_proofs) != num_cells_present:
        raise GossipReject("number of proofs does not match number of set bits")

    # [New in Gloas:EIP7732]
    # [IGNORE] The group ID's block has been seen (via gossip or non-gossip sources)
    # (MAY be queued until block is retrieved)
    # (SHOULD queue at least one sidecar per peer per subnet)
    if group_id.beacon_block_root not in store.blocks:
        raise GossipIgnore("group id's block has not been seen")

    # [New in Gloas:EIP7732]
    # [REJECT] The group ID's block passes validation
    if group_id.beacon_block_root not in store.block_states:
        raise GossipReject("group id's block failed validation")

    block = store.blocks[group_id.beacon_block_root]

    # [New in Gloas:EIP7732]
    # [REJECT] The group ID's slot matches the slot of the block
    if group_id.slot != block.slot:
        raise GossipReject("group id's slot does not match the block's slot")

    bid = block.body.signed_execution_payload_bid.message

    # [Modified in Gloas:EIP7732]
    # [REJECT] The cells present bitmap length equals the number of bid commitments
    if len(sidecar.cells_present_bitmap) != len(bid.blob_kzg_commitments):
        raise GossipReject("bitmap length does not match commitments length")

    # [Modified in Gloas:EIP7732]
    # [REJECT] The sidecar's cell and proof data passes KZG verification
    if not verify_partial_data_column_sidecar_kzg_proofs(
        sidecar, bid.blob_kzg_commitments, column_index
    ):
        raise GossipReject("invalid sidecar kzg proofs")
```
