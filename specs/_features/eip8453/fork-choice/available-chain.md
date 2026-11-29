# EIP8453 -- Available Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Constants](#constants)
  - [Time](#time)
- [Configs](#configs)
  - [Misc](#misc)
- [Helpers](#helpers)
  - [New `ACLock`](#new-aclock)
  - [New `get_head_vote_due_ms`](#new-get_head_vote_due_ms)
  - [New `get_support_cutoff_ms`](#new-get_support_cutoff_ms)
  - [New `get_view_freeze_ms`](#new-get_view_freeze_ms)
  - [Head votes and locks](#head-votes-and-locks)
    - [New `ACVote`](#new-acvote)
    - [New `get_ac_vote`](#new-get_ac_vote)
    - [New `get_ac_tally_state`](#new-get_ac_tally_state)
    - [New `get_ac_vote_validator_index`](#new-get_ac_vote_validator_index)
    - [New `compute_ac_opening_weight`](#new-compute_ac_opening_weight)
    - [New `compute_ac_vote_weight`](#new-compute_ac_vote_weight)
    - [New `has_ac_admission_ticket`](#new-has_ac_admission_ticket)
    - [New `sum_head_vote_weights`](#new-sum_head_vote_weights)
    - [New `get_block_and_payload_receipt_time`](#new-get_block_and_payload_receipt_time)
    - [New `get_vote_resolution_time`](#new-get_vote_resolution_time)
    - [New `get_head_vote_messages_by_cutoff`](#new-get_head_vote_messages_by_cutoff)
    - [New `get_declared_votes_and_readiness`](#new-get_declared_votes_and_readiness)
    - [New `compute_merged_view`](#new-compute_merged_view)
    - [New `get_head_votes_by_cutoff`](#new-get_head_votes_by_cutoff)
    - [New `get_equivocating_pubkeys`](#new-get_equivocating_pubkeys)
    - [New `get_viable_ancestor`](#new-get_viable_ancestor)
    - [New `get_live_locks`](#new-get_live_locks)
    - [New `get_highest_live_lock_node`](#new-get_highest_live_lock_node)
    - [New `conflicts_with_lock`](#new-conflicts_with_lock)
    - [New `compute_fast_lock_expiry`](#new-compute_fast_lock_expiry)
    - [New `compute_ghost_head`](#new-compute_ghost_head)
    - [New `compute_head_walk_score`](#new-compute_head_walk_score)
    - [New `is_eligible_for_head_walk`](#new-is_eligible_for_head_walk)
    - [New `get_head_walk_anchor`](#new-get_head_walk_anchor)
    - [New `get_head_in_tree`](#new-get_head_in_tree)
    - [New `get_voter_subtree`](#new-get_voter_subtree)
    - [New `compute_non_equivocating_support_weight`](#new-compute_non_equivocating_support_weight)
    - [New `get_confirmed_head`](#new-get_confirmed_head)
    - [New `compute_confirmed_lock`](#new-compute_confirmed_lock)
    - [New `compute_fast_lock`](#new-compute_fast_lock)
    - [New `compute_slow_lock`](#new-compute_slow_lock)
  - [Store mutators](#store-mutators)
    - [New `add_locks`](#new-add_locks)
    - [New `update_locks_and_confirmation`](#new-update_locks_and_confirmation)
    - [New `record_head_vote_message`](#new-record_head_vote_message)
  - [`on_tick` helpers](#on_tick-helpers)
    - [New `update_confirmation`](#new-update_confirmation)
    - [New `unlock`](#new-unlock)
  - [`on_head_vote_message` helpers](#on_head_vote_message-helpers)
    - [New `is_valid_head_vote_opening`](#new-is_valid_head_vote_opening)
    - [New `is_valid_head_vote_signature`](#new-is_valid_head_vote_signature)

<!-- mdformat-toc end -->

## Introduction

The available chain uses the shared
[fork-choice store](./local-store.md#modified-store) and the
[FG frame](./finality-gadget.md#new-get_fg_frame). Its live locks anchor the
[FG source](../fork-choice.md#new-get_ac_frame).

## Constants

### Time

| Name               | Value        |
| ------------------ | ------------ |
| `INFINITE_TIME_MS` | `UINT64_MAX` |

## Configs

Slot timing uses the
[fork-choice time parameters](./local-store.md#time-parameters).

### Misc

| Name                  | Value        | Description                                              |
| --------------------- | ------------ | -------------------------------------------------------- |
| `SLOW_LOCK_WINDOW`    | `Slot(2**5)` | Slow-confirmation window and max lock duration, in slots |
| `FAST_LOCK_EXTENSION` | `Slot(2)`    | Slots added to the latest live fast expiry               |

Both `SLOW_LOCK_WINDOW` and `FAST_LOCK_EXTENSION` must be at least two.

## Helpers

### New `ACLock`

*Note*: A lock records its node, vote slot, whether it is fast, and its last
live slot. It expires at the start of `expiry_slot + 1`. Moving the lock to an
ancestor preserves its other fields. Fast and slow locks remain separate, even
when they lock the same node or have the same expiry.

```python
@dataclass(eq=True, frozen=True)
class ACLock:
    node: ForkChoiceNode
    vote_slot: Slot
    fast: bool
    expiry_slot: Slot
```

### New `get_head_vote_due_ms`

```python
def get_head_vote_due_ms() -> Uint64:
    return get_slot_component_duration_ms(HEAD_VOTE_DUE_BPS)
```

### New `get_support_cutoff_ms`

```python
def get_support_cutoff_ms() -> Uint64:
    return get_slot_component_duration_ms(SUPPORT_CUTOFF_BPS)
```

### New `get_view_freeze_ms`

```python
def get_view_freeze_ms() -> Uint64:
    return get_slot_component_duration_ms(VIEW_FREEZE_BPS)
```

### Head votes and locks

#### New `ACVote`

*Note*: The slot, signing key and head identify the logical vote. Ticket
openings are evidence from authenticated pool messages, separate from that
identity.

```python
@dataclass(eq=True, frozen=True)
class ACVote:
    slot: Slot
    pubkey: XMSSPubkey
    supported_node: ForkChoiceNode
    ticket_openings: frozenset[tuple[Root, Bytes32]] = field(compare=False)
```

#### New `get_ac_vote`

```python
def get_ac_vote(state: BeaconState, message: HeadVoteMessage) -> ACVote:
    data = message.data
    validator = state.validators[message.validator_index]
    supported_node = ForkChoiceNode(
        root=data.beacon_block_root,
        payload_status=data.payload_status,
    )
    return ACVote(
        slot=data.slot,
        pubkey=validator.pubkey,
        supported_node=supported_node,
        ticket_openings=frozenset({(validator.vrf_root, message.proof[0])}),
    )
```

#### New `get_ac_tally_state`

Use the accepted EIP8453 post-state with the highest dynasty, breaking ties by
block root. This high-water mark includes accepted blocks that later fail the FG
height filter; the filter still controls which heads receive support. Before the
first EIP8453 block, use the upgraded finalized state for dynasty zero. The
state is not pinned to a slot. Importing a block can change the next tally,
without revisiting locks or votes already prepared at their scheduled times.

```python
def get_ac_tally_state(store: Store) -> BeaconState:
    root = store.ac_tally_root
    return get_block_state(store, store.finalized_checkpoint.root if root is None else root)
```

#### New `get_ac_vote_validator_index`

The voted head authenticated the key and opening; the tally state's registry
supplies the index for the lottery when both the key and commitment match.

```python
def get_ac_vote_validator_index(
    state: BeaconState, pubkey: XMSSPubkey, vrf_root: Root
) -> ValidatorIndex | None:
    for index, validator in enumerate(state.validators):
        if validator.pubkey == pubkey:
            return ValidatorIndex(index) if validator.vrf_root == vrf_root else None
    return None
```

#### New `compute_ac_opening_weight`

```python
def compute_ac_opening_weight(
    state: BeaconState, pubkey: XMSSPubkey, slot: Slot, vrf_root: Root, secret: Bytes32
) -> Uint64:
    index = get_ac_vote_validator_index(state, pubkey, vrf_root)
    if index is None:
        return Uint64(0)
    return compute_ac_ticket_weight(state.ac_snapshots, state.dynasty, slot, index, secret)
```

#### New `compute_ac_vote_weight`

The tally uses its current dynasty, even for a vote from the preceding slot.
With the same snapshot history, adjacent dynasties replace the draws for
`HEAD_VOTE_SEATS_PER_DYNASTY` seat indices. Each version of each lane has one
ticket in expectation. A pair-backed declaration takes the maximum weight of its
backing openings, as when a tally counts an equivocator once.

```python
def compute_ac_vote_weight(state: BeaconState, vote: ACVote) -> Uint64:
    return max(
        compute_ac_opening_weight(state, vote.pubkey, vote.slot, vrf_root, secret)
        for vrf_root, secret in vote.ticket_openings
    )
```

#### New `has_ac_admission_ticket`

Check the local tally state's current and previous lotteries for a vote from a
signed message, which has one opening. A previous-only winner can propagate
without contributing to a current tally.

```python
def has_ac_admission_ticket(state: BeaconState, vote: ACVote) -> bool:
    ((vrf_root, secret),) = vote.ticket_openings
    index = get_ac_vote_validator_index(state, vote.pubkey, vrf_root)
    if index is None:
        return False
    return compute_ac_ticket_weight(
        state.ac_snapshots, state.dynasty, vote.slot, index, secret
    ) > 0 or (
        state.dynasty > 0
        and compute_ac_ticket_weight(
            state.ac_snapshots, state.dynasty - 1, vote.slot, index, secret
        )
        > 0
    )
```

#### New `sum_head_vote_weights`

Each vote names one head. When an equivocation rule counts a voter once in a
tally, use the maximum weight of that voter's applicable votes.

```python
def sum_head_vote_weights(
    store: Store, votes: Sequence[ACVote] | set[ACVote], slot: Slot
) -> Uint64:
    state = get_ac_tally_state(store)
    weights: dict[XMSSPubkey, Uint64] = {}
    for vote in votes:
        if vote.slot == slot:
            weights[vote.pubkey] = max(
                weights.get(vote.pubkey, Uint64(0)), compute_ac_vote_weight(state, vote)
            )
    return Uint64(sum(weights.values()))
```

#### New `get_block_and_payload_receipt_time`

*Note*: An *empty* or *pending* node uses the beacon block’s receipt time. A
*full* node uses the later of the beacon block and payload receipt times.

```python
def get_block_and_payload_receipt_time(store: Store, node: ForkChoiceNode) -> Uint64:
    """
    Return ``node`` receipt time.
    """
    if node.payload_status == PAYLOAD_STATUS_FULL:
        return max(store.block_receipt_times[node.root], store.payload_receipt_times[node.root])
    else:
        return store.block_receipt_times[node.root]
```

#### New `get_vote_resolution_time`

*Note*: For unresolved votes `INFINITE_TIME_MS` is returned.

```python
def get_vote_resolution_time(
    store: Store, supported_node: ForkChoiceNode, vote_receipt_time: Uint64
) -> Uint64:
    """
    Return the resolution time of the vote.
    """
    block_root = supported_node.root
    payload_status = supported_node.payload_status

    # Votes must be for a known block
    if block_root not in store.blocks:
        return INFINITE_TIME_MS

    # on_head_vote_message admits only heads at or before the vote slot, with
    # PENDING exactly for the vote's own-slot block.

    # Full votes require a verified payload
    if payload_status == PAYLOAD_STATUS_FULL and not is_payload_verified(store, block_root):
        return INFINITE_TIME_MS

    # Votes must support blocks belonging to the FG frame
    if not is_ancestor_root(store, supported_node.root, store.finalized_checkpoint.root):
        return INFINITE_TIME_MS

    return max(vote_receipt_time, get_block_and_payload_receipt_time(store, supported_node))
```

#### New `get_head_vote_messages_by_cutoff`

*Note*: Builds an AC view from P2P messages using locally observed receipt and
resolution times.

```python
def get_head_vote_messages_by_cutoff(
    store: Store, vote_slot: Slot, receipt_threshold_ms: Uint64, resolution_threshold_ms: Uint64
) -> tuple[list[HeadVoteMessage], list[int]]:
    """
    Return messages for ``vote_slot`` received before ``receipt_threshold_ms``,
    and indices of those votes that are resolved before ``resolution_threshold_ms``.
    """
    vote_messages: list[HeadVoteMessage] = []
    support_indices: list[int] = []

    for message in store.head_vote_messages.get(vote_slot, []):
        data = message.data
        message_root = hash_tree_root(message)
        message_receipt_ms = store.head_vote_message_receipt_times[message_root]
        # Include messages received before the receipt threshold
        if message_receipt_ms < receipt_threshold_ms:
            vote_messages.append(message)
            supported_node = ForkChoiceNode(
                root=data.beacon_block_root, payload_status=data.payload_status
            )
            # Record the indices of included messages whose votes resolve before the support threshold
            if (
                get_vote_resolution_time(store, supported_node, message_receipt_ms)
                < resolution_threshold_ms
            ):
                support_indices.append(len(vote_messages) - 1)

    return vote_messages, support_indices
```

#### New `get_declared_votes_and_readiness`

*Note*: An exact authenticated vote or two distinct authenticated votes by the
declared key back the declaration, regardless of current ticket counts. The
declaration enters the view under its own head, with support if marked and
usable. Its ticket evidence comes from the pool votes that back it.

An exact match inherits the block-slot and payload-status checks from pool
admission. A declaration backed by two other votes checks those conditions on
its own head. Both paths require the supported node in the current frame.

Early readiness requires backing for every declaration across current-slot
proposals and usable heads for all marked declarations of at least one proposal.
A timely vote held by the proposer can fall outside the receiver's admission
window. In that case the receiver can wait until the head-vote deadline even if
it received the declared message.

```python
def get_declared_votes_and_readiness(
    store: Store, tree: Sequence[ForkChoiceNode], slot: Slot
) -> tuple[set[ACVote], set[ACVote], bool]:
    votes: set[ACVote] = set()
    support: set[ACVote] = set()
    all_held = True
    ready_proposal = False
    if slot == GENESIS_SLOT:
        return votes, support, False
    vote_slot = Slot(slot - 1)
    signed: dict[tuple[ValidatorIndex, Root], ACVote] = {}
    by_pubkey: dict[XMSSPubkey, set[ACVote]] = {}
    for message in store.head_vote_messages.get(vote_slot, []):
        vote = store.validated_head_votes[hash_tree_root(message)]
        signed[(message.validator_index, hash_tree_root(message.data))] = vote
        if vote.pubkey not in by_pubkey:
            by_pubkey[vote.pubkey] = set()
        by_pubkey[vote.pubkey].add(vote)
    for root in {node.root for node in tree}:
        block = store.blocks[root]
        if block.slot != slot:
            continue
        block = cast("BeaconBlock", block)
        ready = True
        for declaration, marked in zip(
            block.body.head_vote_declarations, block.body.head_vote_support_bits, strict=True
        ):
            index = declaration.validator_index
            data = HeadVoteData(
                slot=vote_slot,
                beacon_block_root=declaration.beacon_block_root,
                payload_status=declaration.payload_status,
            )
            vote = signed.get((index, hash_tree_root(data)))
            matched = vote is not None
            if vote is None:
                if data.beacon_block_root not in store.block_states:
                    all_held = False
                    continue
                state = get_block_state(store, data.beacon_block_root)
                if index >= len(state.validators):
                    all_held = False
                    continue
                pubkey = state.validators[index].pubkey
                evidence = by_pubkey.get(pubkey, set())
                if len(evidence) != 2:
                    all_held = False
                    continue
                vote = ACVote(
                    slot=vote_slot,
                    pubkey=pubkey,
                    supported_node=ForkChoiceNode(
                        root=data.beacon_block_root, payload_status=data.payload_status
                    ),
                    ticket_openings=frozenset(
                        opening for witness in evidence for opening in witness.ticket_openings
                    ),
                )
            votes.add(vote)
            if marked:
                usable = vote.supported_node in tree
                if usable and not matched:
                    block_slot = store.blocks[data.beacon_block_root].slot
                    usable = block_slot <= vote_slot and (
                        (block_slot == vote_slot) == (data.payload_status == PAYLOAD_STATUS_PENDING)
                    )
                if usable:
                    support.add(vote)
                else:
                    ready = False
        ready_proposal |= ready
    return votes, support, all_held and ready_proposal
```

#### New `compute_merged_view`

*Note*: Merges votes by their logical identity and combines their support. An
exact pool match supplies the same ticket evidence in both views. Pair backing
uses the declaration only when the exact vote is absent from the pool.

```python
def compute_merged_view(
    store: Store,
    votes_from_messages: tuple[list[HeadVoteMessage], list[int]],
    votes_from_blocks: tuple[set[ACVote], set[ACVote]],
) -> tuple[set[ACVote], set[ACVote]]:
    """
    Return the merged vote set and its supporting subset.
    """
    votes: set[ACVote] = set()
    support_votes: set[ACVote] = set()

    # Process p2p message votes
    for index, message_vote in enumerate(votes_from_messages[0]):
        vote = store.validated_head_votes[hash_tree_root(message_vote)]
        votes.add(vote)
        if index in votes_from_messages[1]:
            support_votes.add(vote)

    return votes | votes_from_blocks[0], support_votes | votes_from_blocks[1]
```

#### New `get_head_votes_by_cutoff`

```python
def get_head_votes_by_cutoff(
    store: Store, slot: Slot, resolution_threshold_ms: Uint64
) -> tuple[set[ACVote], set[ACVote]]:
    """
    Return all signed pool votes for ``slot`` and the subset resolved before the
    resolution threshold.
    """
    votes_from_messages = get_head_vote_messages_by_cutoff(
        store, slot, INFINITE_TIME_MS, resolution_threshold_ms
    )
    return compute_merged_view(store, votes_from_messages, (set(), set()))
```

#### New `get_equivocating_pubkeys`

```python
def get_equivocating_pubkeys(votes: set[ACVote]) -> set[XMSSPubkey]:
    """
    Return public keys of validators with multiple distinct votes.
    """
    seen: set[XMSSPubkey] = set()
    equivocating: set[XMSSPubkey] = set()
    for vote in votes:
        if vote.pubkey in seen:
            equivocating.add(vote.pubkey)
        seen.add(vote.pubkey)
    return equivocating
```

#### New `get_viable_ancestor`

```python
def get_viable_ancestor(
    store: Store,
    fg_frame: FGFrame,
    viable_tree: Sequence[ForkChoiceNode],
    node: ForkChoiceNode,
) -> ForkChoiceNode:
    """
    Return the deepest ancestor in the viable subtree, or the finalized node.
    """
    ancestors = {ancestor for ancestor in viable_tree if is_ancestor(store, node, ancestor)}
    return get_deepest_node(store, ancestors) if ancestors else fg_frame.finalized_node
```

#### New `get_live_locks`

*Note*: Every lock read uses its viable ancestor. Lock updates store this
ancestor so that a later change to the FG frame cannot restore the old node.

```python
def get_live_locks(store: Store, fg_frame: FGFrame) -> set[ACLock]:
    """
    Return unexpired locks in the frame, each moved to its viable ancestor.
    """
    viable_tree = get_viable_subtree(store, fg_frame, fg_frame.tree)
    return {
        ACLock(
            node=get_viable_ancestor(store, fg_frame, viable_tree, lock.node),
            vote_slot=lock.vote_slot,
            fast=lock.fast,
            expiry_slot=lock.expiry_slot,
        )
        for lock in store.locks
        if lock.node in fg_frame.tree
        and store.time_ms < compute_time_at_slot_ms(store.genesis_time_ms, lock.expiry_slot + 1)
    }
```

#### New `get_highest_live_lock_node`

*Note*: Live lock nodes form a chain. Compatibility with the highest node
therefore implies compatibility with every live lock.

```python
def get_highest_live_lock_node(store: Store, live_locks: set[ACLock]) -> ForkChoiceNode | None:
    if not live_locks:
        return None
    return get_deepest_node(store, {lock.node for lock in live_locks})
```

#### New `conflicts_with_lock`

```python
def conflicts_with_lock(
    store: Store, highest_lock_node: ForkChoiceNode | None, node: ForkChoiceNode
) -> bool:
    return highest_lock_node is not None and not is_compatible(store, highest_lock_node, node)
```

#### New `compute_fast_lock_expiry`

*Note*: At the update for vote slot `slot`, the store clock is in `slot + 1`, so
each live lock expires in `slot + 1` or later. A lock moved to the finalized
node still contributes.

```python
def compute_fast_lock_expiry(live_locks: set[ACLock], slot: Slot) -> Slot:
    expiries = {lock.expiry_slot for lock in live_locks if lock.fast}
    if len(expiries) == 0:
        return slot + 2
    return min(slot + SLOW_LOCK_WINDOW, max(expiries) + FAST_LOCK_EXTENSION)
```

#### New `compute_ghost_head`

```python
def compute_ghost_head(
    store: Store,
    anchor: ForkChoiceNode,
    tree: Sequence[ForkChoiceNode],
    get_score: Callable[[ForkChoiceNode], Uint64],
    is_eligible: Callable[[ForkChoiceNode], bool],
) -> ForkChoiceNode:
    """
    Return the head reached by a GHOST walk from ``anchor``,
    using the supplied scoring and eligibility functions.
    """
    head = anchor
    while True:
        eligible_children = [
            child
            for child in get_node_children(store, head)
            if child in tree and is_eligible(child)
        ]
        if len(eligible_children) == 0:
            return head
        head = max(
            eligible_children,
            key=lambda child: (
                get_score(child),
                child.root,
                get_payload_status_tiebreaker(store, child),
            ),
        )
```

#### New `compute_head_walk_score`

*Note*: Equivocating validators contribute their support to every node. The
node’s supporting score counts the committee seats of non-equivocating
validators whose support vote is for the node or one of its descendants.

```python
def compute_head_walk_score(
    store: Store,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    node: ForkChoiceNode,
) -> Uint64:
    """
    Return equivocator weight plus the node's non-equivocating support weight.
    """
    equivocating_pubkeys = get_equivocating_pubkeys(votes)
    equivocating_votes = {vote for vote in votes if vote.pubkey in equivocating_pubkeys}
    equivocating_weight = sum_head_vote_weights(store, equivocating_votes, slot)
    support_weight = compute_non_equivocating_support_weight(
        store, votes, support_votes, slot, node
    )
    return equivocating_weight + support_weight
```

#### New `is_eligible_for_head_walk`

*Note*: A node is eligible for the head walk if it is a full or empty node from
the previous slot, its parent block is not yet a viable head, its block is from
the current slot, or its head-walk score exceeds half the participating tickets.

```python
def is_eligible_for_head_walk(
    store: Store,
    fg_frame: FGFrame,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    node: ForkChoiceNode,
) -> bool:
    """
    Return ``True`` if the head walk may advance into ``node``.
    """
    block = store.blocks[node.root]

    # Full or empty nodes from the previous slot are always eligible
    if is_previous_slot_payload_decision(store, node):
        return True

    parent = ForkChoiceNode(root=block.parent_root, payload_status=PAYLOAD_STATUS_PENDING)
    if parent not in fg_frame.viable_heads:
        return True

    if block.slot == get_current_slot(store):
        return True

    voting_seats_count = sum_head_vote_weights(store, votes, slot)
    score = compute_head_walk_score(store, votes, support_votes, slot, node)

    # Require a strict majority of participating tickets
    return 2 * score > voting_seats_count
```

#### New `get_head_walk_anchor`

*Note*: Use the full FG frame even when the caller selects votes and blocks from
a restricted view.

```python
def get_head_walk_anchor(store: Store, fg_frame: FGFrame) -> ForkChoiceNode:
    """
    Return the highest live lock node, or the finalized node if there is no lock.
    """
    highest_lock_node = get_highest_live_lock_node(store, get_live_locks(store, fg_frame))
    if highest_lock_node is None:
        return fg_frame.finalized_node
    return highest_lock_node
```

#### New `get_head_in_tree`

*Note*: The anchor always uses the full FG frame, even when the walk is
restricted to a smaller viable subtree.

```python
def get_head_in_tree(
    store: Store,
    fg_frame: FGFrame,
    viable_tree: Sequence[ForkChoiceNode],
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
) -> ForkChoiceNode:
    """
    Return the head reached in the supplied viable subtree.
    """
    anchor = get_head_walk_anchor(store, fg_frame)
    return compute_ghost_head(
        store=store,
        anchor=anchor,
        tree=viable_tree,
        get_score=lambda node: compute_head_walk_score(store, votes, support_votes, slot, node),
        is_eligible=lambda node: is_eligible_for_head_walk(
            store, fg_frame, votes, support_votes, slot, node
        ),
    )
```

#### New `get_voter_subtree`

*Note*: Return a subtree of nodes received before the previous slot's
view-freeze deadline, together with ancestors of proposals from the voting slot,
including the proposals themselves.

```python
def get_voter_subtree(
    store: Store, tree: Sequence[ForkChoiceNode], slot: Slot
) -> Sequence[ForkChoiceNode]:
    """
    Return the subtree available to the voter in ``slot``.
    """
    view_freeze_ms = compute_time_at_slot_ms(store.genesis_time_ms, slot - 1) + get_view_freeze_ms()
    slot_proposals = {node for node in tree if store.blocks[node.root].slot == slot}
    return [
        node
        for node in tree
        if get_block_and_payload_receipt_time(store, node) < view_freeze_ms
        or any(is_ancestor(store, proposal, node) for proposal in slot_proposals)
    ]
```

#### New `compute_non_equivocating_support_weight`

*Note*: Counts the ticket weight of non-equivocating validators whose support
votes name the node or one of its descendants.

```python
def compute_non_equivocating_support_weight(
    store: Store,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    node: ForkChoiceNode,
) -> Uint64:
    """
    Return the non-equivocating support weight of ``node``.
    """
    equivocating_pubkeys = get_equivocating_pubkeys(votes)
    return sum_head_vote_weights(
        store,
        [
            vote
            for vote in support_votes
            if vote.pubkey not in equivocating_pubkeys
            and is_ancestor(store, vote.supported_node, node)
        ],
        slot,
    )
```

#### New `get_confirmed_head`

*Note*: Nodes with a strict majority of participating tickets form a single
chain: non-equivocating support cannot extend two conflicting nodes.

```python
def get_confirmed_head(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
) -> ForkChoiceNode | None:
    """
    Return the deepest node with a strict majority of participating tickets,
    or ``None`` if no node has sufficient support.
    """
    voting_seats_count = sum_head_vote_weights(store, votes, slot)
    candidates = {
        node
        for node in tree
        if 2 * compute_non_equivocating_support_weight(store, votes, support_votes, slot, node)
        > voting_seats_count
    }
    return get_deepest_node(store, candidates) if candidates else None
```

#### New `compute_confirmed_lock`

*Note*: Computes the confirmed path and the lock as the deepest node in the
confirmed path. Candidate nodes are selected from the FG frame, excluding
genesis and nodes that conflict with the highest live lock.

```python
def compute_confirmed_lock(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    highest_lock_node: ForkChoiceNode | None,
    confirmed: ForkChoiceNode,
    test_predicate: Callable[[ForkChoiceNode], bool],
) -> ForkChoiceNode | None:
    """
    Return the deepest selected path node, or ``None``.
    """
    path = {
        node
        for node in tree
        if is_ancestor(store, confirmed, node)
        and store.blocks[node.root].slot > GENESIS_SLOT
        and not conflicts_with_lock(store, highest_lock_node, node)
        and test_predicate(node)
    }

    return get_deepest_node(store, path) if len(path) > 0 else None
```

#### New `compute_fast_lock`

*Note*: Selects non-genesis nodes on the path to `confirmed` within the FG frame
whose confirmation support reaches the fast-lock ticket threshold. The deepest
selected node is the fast lock.

```python
def compute_fast_lock(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    highest_lock_node: ForkChoiceNode | None,
    votes: set[ACVote],
    support_votes: set[ACVote],
    slot: Slot,
    confirmed: ForkChoiceNode,
) -> ForkChoiceNode | None:
    """
    Return the fast lock, or ``None``.
    """
    return compute_confirmed_lock(
        store=store,
        tree=tree,
        highest_lock_node=highest_lock_node,
        confirmed=confirmed,
        test_predicate=lambda node: (
            compute_non_equivocating_support_weight(store, votes, support_votes, slot, node)
            >= HEAD_VOTE_FAST_LOCK_THRESHOLD
        ),
    )
```

#### New `compute_slow_lock`

*Note*: The slow lock requires:

- Saved confirmations in the FG frame for each of the previous
  `SLOW_LOCK_WINDOW - 1` slots.
- A non-genesis node in the FG frame that is an ancestor of or equal to both the
  current candidate and every saved confirmation in that window.

The deepest such node is the slow lock.

```python
def compute_slow_lock(
    store: Store,
    tree: Sequence[ForkChoiceNode],
    highest_lock_node: ForkChoiceNode | None,
    slot: Slot,
    confirmed: ForkChoiceNode,
) -> ForkChoiceNode | None:
    """
    Return the slow lock, or ``None`` if the window or common ancestor is missing.
    """
    if slot + 1 < SLOW_LOCK_WINDOW:
        return None

    previous_slots = range(slot + 1 - SLOW_LOCK_WINDOW, slot)
    if not all(
        Slot(j) in store.saved_confirmations and store.saved_confirmations[Slot(j)] in tree
        for j in previous_slots
    ):
        return None

    slow_lock = compute_confirmed_lock(
        store=store,
        tree=tree,
        highest_lock_node=highest_lock_node,
        confirmed=confirmed,
        test_predicate=lambda node: all(
            is_ancestor(store, store.saved_confirmations[Slot(j)], node) for j in previous_slots
        ),
    )
    return slow_lock
```

### Store mutators

#### New `add_locks`

```python
def add_locks(store: Store, fg_frame: FGFrame, locks: set[ACLock]) -> None:
    """
    Add locks, remove expired or out-of-frame locks, and store their viable ancestors.
    """
    store.locks |= locks
    store.locks = get_live_locks(store, fg_frame)
```

#### New `update_locks_and_confirmation`

```python
def update_locks_and_confirmation(
    store: Store,
    slot: Slot,
    fg_frame: FGFrame,
    live_locks: set[ACLock],
    highest_lock_node: ForkChoiceNode | None,
    confirmed: ForkChoiceNode,
    fast_lock: ForkChoiceNode | None,
    slow_lock: ForkChoiceNode | None,
) -> None:
    """
    Record the candidate and separate fast and slow locks, even when confirmation is vetoed.
    """
    store.saved_confirmations[slot] = confirmed
    vetoed = conflicts_with_lock(store, highest_lock_node, confirmed)

    locks = set()
    if fast_lock is not None:
        locks.add(
            ACLock(
                node=fast_lock,
                vote_slot=slot,
                fast=True,
                expiry_slot=compute_fast_lock_expiry(live_locks, slot),
            )
        )
    if slow_lock is not None:
        locks.add(
            ACLock(node=slow_lock, vote_slot=slot, fast=False, expiry_slot=slot + SLOW_LOCK_WINDOW)
        )

    # A veto stops the confirmation record, not locks on compatible ancestors.
    if not vetoed and not (
        store.latest_confirmed in fg_frame.tree
        and is_ancestor(store, store.latest_confirmed, confirmed)
    ):
        store.latest_confirmed = confirmed

    # Store viable ancestors even when neither test creates a new lock.
    add_locks(store, fg_frame, locks)
```

#### New `record_head_vote_message`

```python
def record_head_vote_message(store: Store, message: HeadVoteMessage, vote: ACVote) -> None:
    """
    Store the vote with its receipt time, authenticated key and opening.
    """
    slot_pool = store.head_vote_messages.get(message.data.slot, [])
    slot_pool.append(message)
    store.head_vote_messages[message.data.slot] = slot_pool

    # Add receipt time
    message_root = hash_tree_root(message)
    store.head_vote_message_receipt_times[message_root] = store.time_ms
    store.validated_head_votes[message_root] = vote
```

### `on_tick` helpers

#### New `update_confirmation`

*Notes*: This function:

- Computes and records a confirmation candidate using all locally known votes
  for the slot and support resolved before the cutoff.
- Updates the confirmed head only when the highest live lock does not veto the
  candidate.
- Adds separate fast and slow locks on qualifying ancestors not vetoed by the
  highest live lock, even when the candidate itself is vetoed.

```python
def update_confirmation(store: Store, slot: Slot) -> None:
    fg_frame = get_fg_frame(store)
    support_cutoff_ms = (
        compute_time_at_slot_ms(store.genesis_time_ms, slot) + get_support_cutoff_ms()
    )
    votes, support_votes = get_head_votes_by_cutoff(store, slot, support_cutoff_ms)
    confirmed = get_confirmed_head(store, fg_frame.tree, votes, support_votes, slot)

    # Return if there is no confirmation
    if confirmed is None:
        store.saved_confirmations.pop(slot, None)
        return

    live_locks = get_live_locks(store, fg_frame)
    highest_lock_node = get_highest_live_lock_node(store, live_locks)
    fast_lock = compute_fast_lock(
        store=store,
        tree=fg_frame.tree,
        highest_lock_node=highest_lock_node,
        votes=votes,
        support_votes=support_votes,
        slot=slot,
        confirmed=confirmed,
    )
    slow_lock = compute_slow_lock(store, fg_frame.tree, highest_lock_node, slot, confirmed)

    # Write updates to store
    update_locks_and_confirmation(
        store,
        slot,
        fg_frame,
        live_locks,
        highest_lock_node,
        confirmed,
        fast_lock,
        slow_lock,
    )
```

#### New `unlock`

*Note*: Equivocators count as opposition to every node. Other validators count
when their resolved vote supports a conflicting node. Count each validator's
maximum applicable ticket weight.

```python
def unlock(
    store: Store,
    fg_frame: FGFrame,
    slot: Slot,
    votes: set[ACVote],
    support_votes: set[ACVote],
) -> None:
    """
    Move live locks using the supplied vote and support view.
    """
    equivocating_pubkeys = get_equivocating_pubkeys(votes)

    def reaches_unlock_threshold(node: ForkChoiceNode) -> bool:
        opposing_votes = {vote for vote in votes if vote.pubkey in equivocating_pubkeys}
        opposing_votes |= {
            vote
            for vote in support_votes
            if vote.slot == slot
            and vote.supported_node in fg_frame.tree
            and not is_compatible(store, vote.supported_node, node)
        }
        return sum_head_vote_weights(store, opposing_votes, slot) >= HEAD_VOTE_UNLOCK_THRESHOLD

    locks = set()
    for lock in get_live_locks(store, fg_frame):
        fallback_path = {
            ancestor
            for ancestor in fg_frame.tree
            if is_ancestor(store, lock.node, ancestor) and not reaches_unlock_threshold(ancestor)
        }
        node = (
            get_deepest_node(store, fallback_path)
            if len(fallback_path) > 0
            else fg_frame.finalized_node
        )
        locks.add(
            ACLock(
                node=node, vote_slot=lock.vote_slot, fast=lock.fast, expiry_slot=lock.expiry_slot
            )
        )
    store.locks = locks
```

### `on_head_vote_message` helpers

#### New `is_valid_head_vote_opening`

```python
def is_valid_head_vote_opening(state: BeaconState, message: HeadVoteMessage) -> bool:
    if not is_head_vote_payload_status_valid(state, message.data):
        return False
    if compute_epoch_at_slot(message.data.slot) < EIP8453_FORK_EPOCH:
        return False
    if message.validator_index >= len(state.validators):
        return False
    return is_valid_vrf_proof(state, message.validator_index, message.data.slot, message.proof)
```

#### New `is_valid_head_vote_signature`

```python
def is_valid_head_vote_signature(state: BeaconState, message: HeadVoteMessage) -> bool:
    domain = get_domain(state, DOMAIN_HEAD_VOTE, compute_epoch_at_slot(message.data.slot))
    signing_root = compute_signing_root(message.data, domain)
    leaf_index = compute_xmss_leaf_index(message.data.slot, LEAF_OFFSET_HEAD_VOTE)
    pubkey = state.validators[message.validator_index].pubkey
    return xmss_verify(pubkey, leaf_index, signing_root, message.signature)
```
