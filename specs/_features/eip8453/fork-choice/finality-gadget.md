# EIP8453 -- Finality Gadget

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Helpers](#helpers)
  - [New `FGFrame`](#new-fgframe)
  - [New `get_fg_frame`](#new-get_fg_frame)
  - [New `get_viable_subtree`](#new-get_viable_subtree)
  - [New `is_fg_viable_block`](#new-is_fg_viable_block)
  - [New `has_viable_descendant`](#new-has_viable_descendant)
- [Store updates](#store-updates)
  - [New `update_finality`](#new-update_finality)

<!-- mdformat-toc end -->

## Introduction

The finality gadget supplies the viable frame for the
[available chain](./available-chain.md) and reads
[AC locks](./available-chain.md#new-get_live_locks) for the
[FG source](../fork-choice.md#new-get_ac_frame). Both use the shared
[fork-choice store](./local-store.md#modified-store).

The frame is rooted at the finalized block. For the root and viability rule, see
[verified-consensus](https://github.com/ethlabs-org/verified-consensus/commit/fa7e37a25f573eaf054776d85380a9998f024d9e).

## Helpers

### New `FGFrame`

*Note*: Available Chain uses the Finality Gadget frame to constrain its decision
walks.

```python
@dataclass
class FGFrame:
    finalized_node: ForkChoiceNode
    tree: Sequence[ForkChoiceNode]
    viable_heads: set[ForkChoiceNode]
```

### New `get_fg_frame`

```python
def get_fg_frame(store: Store) -> FGFrame:
    finalized_node = ForkChoiceNode(
        root=store.finalized_checkpoint.root,
        payload_status=PAYLOAD_STATUS_PENDING,
    )
    # Share the finalized subtree across all readers of this frame.
    tree = get_subtree(store, finalized_node)
    return FGFrame(
        finalized_node=finalized_node,
        tree=tree,
        viable_heads={node for node in tree if is_fg_viable_block(store, node.root)},
    )
```

### New `get_viable_subtree`

```python
def get_viable_subtree(
    store: Store, fg_frame: FGFrame, tree: Sequence[ForkChoiceNode]
) -> Sequence[ForkChoiceNode]:
    """
    Return the nodes in ``tree`` with a viable head in that same domain.
    """
    viable_heads_in_tree = set(tree) & fg_frame.viable_heads
    return [
        node
        for node in tree
        if any(is_ancestor(store, viable_head, node) for viable_head in viable_heads_in_tree)
    ]
```

### New `is_fg_viable_block`

```python
def is_fg_viable_block(store: Store, block_root: Root) -> bool:
    """
    A block is viable if its height is at least the maximum known height, or
    one below it when the justified checkpoint is at a lower height than the
    block or the block descends from or equals the justified checkpoint's block.
    """
    height = get_block_state(store, block_root).target_checkpoint.height
    if height >= store.max_height:
        return True
    return height + 1 == store.max_height and (
        store.justified_checkpoint.height < height
        or is_ancestor_root(store, block_root, store.justified_checkpoint.root)
    )
```

### New `has_viable_descendant`

```python
def has_viable_descendant(store: Store, block_root: Root) -> bool:
    """
    Return ``True`` if the block or any of its descendants passes the FG viability check.
    """
    return any(
        is_fg_viable_block(store, root)
        for root in store.blocks
        if is_ancestor_root(store, root, block_root)
    )
```

## Store updates

### New `update_finality`

*Notes*: First, update the store's maximum known height using the state's target
height.

Replace the store's justified checkpoint with the state's justified checkpoint
when both conditions hold:

- Its `(height, root)` tuple is lexicographically greater than the store's
  justified tuple.
- Its block descends from or equals the store's finalized block.

Then replace the store's finalized checkpoint with the state's finalized
checkpoint when all conditions hold:

- Its height is greater than the store's finalized height.
- Its block descends from or equals the store's finalized block.
- Its block is an ancestor of or equal to the store's justified block, including
  any justification update made above.
- Its block or one of its descendants passes the FG viability check.

```python
def update_finality(store: Store, state: BeaconState) -> None:
    """
    Update finality gadget information in store
    """
    # Update max_height
    store.max_height = max(store.max_height, state.target_checkpoint.height)

    # Update justification
    store_justification = (store.justified_checkpoint.height, store.justified_checkpoint.root)
    state_justification = (state.justified_checkpoint.height, state.justified_checkpoint.root)
    if state_justification > store_justification and is_ancestor_root(
        store, state.justified_checkpoint.root, store.finalized_checkpoint.root
    ):
        store.justified_checkpoint = state.justified_checkpoint

    # Update finality
    if (
        state.finalized_checkpoint.height > store.finalized_checkpoint.height
        and is_ancestor_root(
            store, state.finalized_checkpoint.root, store.finalized_checkpoint.root
        )
        and is_ancestor_root(
            store, store.justified_checkpoint.root, state.finalized_checkpoint.root
        )
        and has_viable_descendant(store, state.finalized_checkpoint.root)
    ):
        store.finalized_checkpoint = state.finalized_checkpoint
```
