# EIP8453 -- Fork Choice

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Internal API](#internal-api)
  - [New `get_ac_frame`](#new-get_ac_frame)
  - [New `get_ac_proposal`](#new-get_ac_proposal)
  - [New `get_ac_vote_head`](#new-get_ac_vote_head)
  - [New `get_confirmed_execution_block_hash`](#new-get_confirmed_execution_block_hash)
- [External API](#external-api)
  - [New `get_confirmed_node`](#new-get_confirmed_node)
  - [Modified `get_head`](#modified-get_head)

<!-- mdformat-toc end -->

The fork-choice APIs use the [local store](./fork-choice/local-store.md), the
[available chain](./fork-choice/available-chain.md), and the
[finality gadget](./fork-choice/finality-gadget.md).

## Internal API

### New `get_ac_frame`

*Notes*: At or after the support cutoff, returns the FG confirmation node. It is
the deepest viable effective live fast-lock node whose vote slot is at least the
current slot minus two. Otherwise it is the deepest viable non-genesis ancestor
of the highest effective live lock (including that lock itself) accepted locally
by the start of the slot `DEEP_FG_SOURCE_SLOTS` ago. Time before joining,
restart, or fork activation does not count. With no such node, return `None`.

The AC frame is used by validators at scheduled FG duties. Each duty reads the
currently eligible source; publication is deduplicated by each validator's
persistent signing record rather than a node-level source watermark. A later
duty may therefore read a source equal to or ancestral to an earlier source.

```python
def get_ac_frame(store: Store) -> ForkChoiceNode | None:
    assert get_time_into_slot_ms(store) >= get_support_cutoff_ms()

    current_slot = get_current_slot(store)
    fg_frame = get_fg_frame(store)
    viable_subtree = get_viable_subtree(store, fg_frame, fg_frame.tree)
    live_locks = get_live_locks(store, fg_frame)
    candidates = {
        lock.node
        for lock in live_locks
        if lock.fast and current_slot <= lock.vote_slot + 2 and lock.node in viable_subtree
    }
    if candidates:
        return get_deepest_node(store, candidates)

    anchor = get_highest_live_lock_node(store, live_locks)
    if anchor is None or current_slot < DEEP_FG_SOURCE_SLOTS:
        return None
    cutoff = compute_time_at_slot_ms(store.genesis_time_ms, current_slot - DEEP_FG_SOURCE_SLOTS)
    if store.deep_since_ms > cutoff:
        return None
    deep = {
        node
        for node in viable_subtree
        if store.blocks[node.root].slot > GENESIS_SLOT
        and is_ancestor(store, anchor, node)
        and get_block_and_payload_receipt_time(store, node) <= cutoff
    }
    return get_deepest_node(store, deep) if deep else None
```

### New `get_ac_proposal`

*Note*: At the start of a slot, selects the proposal head using received and
resolved P2P votes from the previous slot. Returns the head, declarations and
support bits. The proposal walk and its anchor use a temporary unlocked view;
the node retains its original locks for voting. The receipt and resolution
thresholds are infinite, so whether a vote is support depends only on its data
and the store, not on when the vote or its block was received. If the
declaration cap is exceeded, votes by pubkeys with tickets in the current tally
state, including their equivocation evidence, take priority. Within each
priority group, declarations keep pool order.

See
[the Lean proposal construction](https://github.com/ethlabs-org/verified-consensus/commit/43a5db7af687087aad91520567199df476404743)
for the corresponding read-only proposal step.

```python
def get_ac_proposal(
    store: Store,
) -> tuple[ForkChoiceNode, HeadVoteDeclarations, HeadVoteSupportBits]:
    assert get_time_into_slot_ms(store) == Uint64(0)

    current_slot = get_current_slot(store)
    assert current_slot > GENESIS_SLOT

    fg_frame = get_fg_frame(store)
    vote_messages, support_indices = get_head_vote_messages_by_cutoff(
        store,
        current_slot - 1,
        receipt_threshold_ms=INFINITE_TIME_MS,
        resolution_threshold_ms=INFINITE_TIME_MS,
    )

    # Build the view from P2P messages only
    votes, support_votes = compute_merged_view(
        store, (vote_messages, support_indices), (set(), set())
    )
    proposal_store = replace(store)
    unlock(proposal_store, fg_frame, current_slot - 1, votes, support_votes)
    head = get_head_in_tree(
        store=proposal_store,
        fg_frame=fg_frame,
        viable_tree=get_viable_subtree(store, fg_frame, fg_frame.tree),
        votes=votes,
        support_votes=support_votes,
        slot=current_slot - 1,
    )

    # Convert a pending head to empty for proposal construction
    if head.payload_status == PAYLOAD_STATUS_PENDING:
        head = ForkChoiceNode(root=head.root, payload_status=PAYLOAD_STATUS_EMPTY)

    positions = list(range(len(vote_messages)))
    limit = 4 * HEAD_VOTE_COMMITTEE_SIZE
    if len(positions) > limit:
        tally_state = get_ac_tally_state(store)
        pool_votes = [
            store.validated_head_votes[hash_tree_root(message)] for message in vote_messages
        ]
        weighted_pubkeys = {
            vote.pubkey for vote in votes if compute_ac_vote_weight(tally_state, vote) > 0
        }
        positions.sort(key=lambda position: pool_votes[position].pubkey not in weighted_pubkeys)

    declarations = HeadVoteDeclarations()
    bits = HeadVoteSupportBits()
    for position in positions[:limit]:
        message = vote_messages[position]
        declarations.append(
            HeadVoteDeclaration(
                validator_index=message.validator_index,
                beacon_block_root=message.data.beacon_block_root,
                payload_status=message.data.payload_status,
            )
        )
        bits.append(Boolean(position in support_indices))
    return head, declarations, bits
```

### New `get_ac_vote_head`

*Note*: Prepares the head once
[`get_declared_votes_and_readiness`](./fork-choice/available-chain.md#new-get_declared_votes_and_readiness)
reports ready, or at the head-vote deadline without requiring readiness. Returns
`None` before readiness or after a missed deadline. The prepared result remains
stable for the slot. Merges the frozen local P2P view with views from current
slot proposals, then walks the voter's viable subtree, falling back to the full
FG tree if that subtree is empty.

```python
def get_ac_vote_head(store: Store) -> ForkChoiceNode | None:
    current_slot = get_current_slot(store)
    if store.prepared_head_vote is not None and store.prepared_head_vote[0] == current_slot:
        return store.prepared_head_vote[1]
    elapsed = get_time_into_slot_ms(store)
    if elapsed > get_head_vote_due_ms():
        return None
    fg_frame = get_fg_frame(store)
    declared_votes, declared_support, ready = get_declared_votes_and_readiness(
        store, fg_frame.tree, current_slot
    )
    if elapsed < get_head_vote_due_ms() and not ready:
        return None

    if current_slot == GENESIS_SLOT:
        store.prepared_head_vote = (current_slot, fg_frame.finalized_node)
        return fg_frame.finalized_node
    view_freeze_ms = (
        compute_time_at_slot_ms(store.genesis_time_ms, current_slot - 1) + get_view_freeze_ms()
    )
    # Local view
    local_view = get_head_vote_messages_by_cutoff(
        store,
        current_slot - 1,
        receipt_threshold_ms=view_freeze_ms,
        resolution_threshold_ms=view_freeze_ms,
    )
    # Proposer view
    proposer_view = (declared_votes, declared_support)
    # Merge views
    votes, support_votes = compute_merged_view(store, local_view, proposer_view)
    unlock(store, fg_frame, current_slot - 1, votes, support_votes)

    voter_tree = get_voter_subtree(store, fg_frame.tree, current_slot)
    viable_tree = get_viable_subtree(store, fg_frame, voter_tree)
    if not viable_tree:
        viable_tree = get_viable_subtree(store, fg_frame, fg_frame.tree)
    head = get_head_in_tree(
        store=store,
        fg_frame=fg_frame,
        viable_tree=viable_tree,
        votes=votes,
        support_votes=support_votes,
        slot=current_slot - 1,
    )

    # Current-slot votes name the block without deciding its payload.
    if store.blocks[head.root].slot == current_slot:
        head = ForkChoiceNode(root=head.root, payload_status=PAYLOAD_STATUS_PENDING)
    elif head.payload_status == PAYLOAD_STATUS_PENDING:
        head = ForkChoiceNode(root=head.root, payload_status=PAYLOAD_STATUS_EMPTY)
    store.prepared_head_vote = (current_slot, head)
    return head
```

### New `get_confirmed_execution_block_hash`

*Note*: Returns the confirmed execution block hash for the Engine API. In the
case of an empty slot a payload from a past slot can still be confirmed.

```python
def get_confirmed_execution_block_hash(store: Store) -> Hash32:
    confirmed_node = get_confirmed_node(store)
    confirmed_block = store.blocks[confirmed_node.root]
    bid = confirmed_block.body.signed_execution_payload_bid.message
    if confirmed_node.payload_status == PAYLOAD_STATUS_FULL:
        return bid.block_hash
    else:
        return bid.parent_block_hash
```

## External API

### New `get_confirmed_node`

*Note*: Returns the deepest common ancestor of the current head and the latest
confirmed node, using the finalized node when the latter is outside the FG
frame. Ancestry includes payload status, so the result can be pending.

```python
def get_confirmed_node(store: Store) -> ForkChoiceNode:
    fg_frame = get_fg_frame(store)
    confirmed = (
        store.latest_confirmed
        if store.latest_confirmed in fg_frame.tree
        else fg_frame.finalized_node
    )
    head = get_head(store)
    return get_deepest_node(
        store,
        {
            node
            for node in fg_frame.tree
            if is_ancestor(store, confirmed, node) and is_ancestor(store, head, node)
        },
    )
```

### Modified `get_head`

*Note*: This function is modified to use the new fork-choice algorithm. It uses
current slot votes at or after the support cutoff, and previous slot votes
otherwise.

```python
def get_head(store: Store) -> ForkChoiceNode:
    current_slot = get_current_slot(store)
    if current_slot == GENESIS_SLOT:
        return ForkChoiceNode(
            root=store.finalized_checkpoint.root,
            payload_status=PAYLOAD_STATUS_EMPTY,
        )

    if get_time_into_slot_ms(store) >= get_support_cutoff_ms():
        slot = current_slot
    else:
        slot = current_slot - 1

    fg_frame = get_fg_frame(store)
    votes, support_votes = get_head_votes_by_cutoff(store, slot, INFINITE_TIME_MS)
    head = get_head_in_tree(
        store=store,
        fg_frame=fg_frame,
        viable_tree=get_viable_subtree(store, fg_frame, fg_frame.tree),
        votes=votes,
        support_votes=support_votes,
        slot=slot,
    )

    # Never return pending
    if head.payload_status == PAYLOAD_STATUS_PENDING:
        return ForkChoiceNode(root=head.root, payload_status=PAYLOAD_STATUS_EMPTY)
    else:
        return head
```
