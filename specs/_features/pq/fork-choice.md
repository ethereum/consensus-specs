# PQ -- Fork Choice

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Handlers](#handlers)
  - [Modified `on_block`](#modified-on_block)
  - [Modified `on_payload_attestation_message`](#modified-on_payload_attestation_message)
- [Helpers](#helpers)
  - [Modified `get_forkchoice_store`](#modified-get_forkchoice_store)
  - [New `upgrade_checkpoint_states`](#new-upgrade_checkpoint_states)
  - [Modified `store_target_checkpoint_state`](#modified-store_target_checkpoint_state)
  - [Modified `payload_timeliness`](#modified-payload_timeliness)
  - [Modified `payload_data_availability`](#modified-payload_data_availability)
  - [New `has_payload_vote_margin`](#new-has_payload_vote_margin)
  - [Modified `should_extend_payload`](#modified-should_extend_payload)
  - [Modified `get_node_support_between_slots`](#modified-get_node_support_between_slots)
  - [Modified `compute_committee_weight_between_slots`](#modified-compute_committee_weight_between_slots)
  - [Modified `get_equivocation_score`](#modified-get_equivocation_score)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork choice accompanying the PQ upgrade.

Blocks no longer carry payload attestations, so the votes of the payload
timeliness committee reach fork choice only from the wire. The committee has
`PTC_SIZE_PQ` members, and its thresholds are taken from the number of votes a
block can receive. A payload vote margin protects a proposer that builds on an
empty payload from members that equivocate their votes. Fast confirmation weighs
only the attesting set, as every total of active stake does.

Fork choice and fast confirmation weigh votes with the checkpoint states of the
store, which have no attesting set before the upgrade. So every checkpoint state
of an epoch before the upgrade is upgraded, and its attesting set is the one the
upgrade would form in its epoch. When the store's current epoch reaches
`PQ_FORK_EPOCH`, a node upgrades the checkpoint states it holds with
`upgrade_checkpoint_states`, and `store_target_checkpoint_state` upgrades every
later one.

## Handlers

### Modified `on_block`

*[Modified in PQ]*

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
    # [Modified in PQ]
    store.payload_timeliness_vote[block_root] = [None] * PTC_SIZE_PQ
    # [Modified in PQ]
    store.payload_data_availability_vote[block_root] = [None] * PTC_SIZE_PQ

    # [Modified in PQ]
    # Removed `notify_ptc_messages`

    record_block_timeliness(store, block_root)
    update_proposer_boost_root(store, head.root, block_root)

    # Update checkpoints in store if necessary
    update_checkpoints(store, state.current_justified_checkpoint, state.finalized_checkpoint)

    # Eagerly compute unrealized justification and finality.
    compute_pulled_up_tip(store, block_root)
```

### Modified `on_payload_attestation_message`

*[Modified in PQ]*

```python
def on_payload_attestation_message(
    store: Store,
    ptc_message: PayloadAttestationMessage,
    # [Modified in PQ]
    # Removed `is_from_block`
) -> None:
    """
    Run ``on_payload_attestation_message`` upon receiving a new payload attestation message
    directly on the wire.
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

    # [Modified in PQ]
    # Check that the attestation is for the current slot
    assert data.slot == get_current_slot(store)
    # Verify the signature
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
    signing_root = compute_signing_root(data, domain)
    pubkey = get_validator_xmss_pubkey(state, ptc_message.validator_index)
    assert xmss_verify(pubkey, signing_root, ptc_message.signature)

    # Update the votes for the block
    payload_timeliness_vote = store.payload_timeliness_vote[data.beacon_block_root]
    payload_data_availability_vote = store.payload_data_availability_vote[data.beacon_block_root]
    for ptc_index in ptc_indices:
        payload_timeliness_vote[ptc_index] = data.payload_present
        payload_data_availability_vote[ptc_index] = data.blob_data_available
```

## Helpers

### Modified `get_forkchoice_store`

*[Modified in PQ]*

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
        block_timeliness={anchor_root: [True, True]},
        checkpoint_states={justified_checkpoint: anchor_state.copy()},
        latest_messages={},
        unrealized_justifications={anchor_root: justified_checkpoint},
        payloads={},
        # [Modified in PQ]
        payload_timeliness_vote={anchor_root: [None] * PTC_SIZE_PQ},
        # [Modified in PQ]
        payload_data_availability_vote={anchor_root: [None] * PTC_SIZE_PQ},
    )
```

### New `upgrade_checkpoint_states`

*[New in PQ]*

```python
def upgrade_checkpoint_states(store: Store) -> None:
    """
    Upgrade the checkpoint states from before the upgrade.
    """
    for checkpoint, state in store.checkpoint_states.items():
        if state.fork.current_version != PQ_FORK_VERSION:
            store.checkpoint_states[checkpoint] = upgrade_to_pq(state.copy())
```

### Modified `store_target_checkpoint_state`

*[Modified in PQ]*

*Note*: A block state from before the upgrade is processed with the state
transition of Heze up to the upgrade, or to the target epoch if it is earlier,
and upgraded there, as a node processes slots across the upgrade.

```python
def store_target_checkpoint_state(store: Store, target: Checkpoint) -> None:
    # Store target checkpoint state if not yet seen
    if target not in store.checkpoint_states:
        base_state = store.block_states[target.root].copy()
        target_slot = compute_start_slot_at_epoch(target.epoch)
        # [New in PQ]
        if base_state.fork.current_version != PQ_FORK_VERSION:
            upgrade_slot = min(target_slot, compute_start_slot_at_epoch(PQ_FORK_EPOCH))
            if base_state.slot < upgrade_slot:
                heze.process_slots(base_state, upgrade_slot)
            base_state = upgrade_to_pq(base_state)
        if base_state.slot < target_slot:
            process_slots(base_state, target_slot)
        store.checkpoint_states[target] = base_state
```

### Modified `payload_timeliness`

*[Modified in PQ]*

*Note*: The threshold is half the number of votes the block can receive, which
is the size of its payload timeliness committee. A block from before the upgrade
thus keeps the threshold of its larger committee.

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
    # [Modified in PQ]
    return sum(vote == timely for vote in votes) > len(store.payload_timeliness_vote[root]) // 2
```

### Modified `payload_data_availability`

*[Modified in PQ]*

*Note*: The threshold is derived as in `payload_timeliness`.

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
    # [Modified in PQ]
    return (
        sum(vote == available for vote in votes)
        > len(store.payload_data_availability_vote[root]) // 2
    )
```

### New `has_payload_vote_margin`

*[New in PQ]*

```python
def has_payload_vote_margin(votes: Sequence[Boolean | None]) -> bool:
    """
    Return whether the votes in favor exceed those against by more than
    ``PROPOSER_SCORE_BOOST`` percent of ``votes``.
    """
    score = sum(1 if vote else -1 for vote in votes if vote is not None)
    return score > len(votes) * PROPOSER_SCORE_BOOST // 100
```

### Modified `should_extend_payload`

*[Modified in PQ]*

*Note*: Blocks no longer carry PTC votes, so a PTC member that sends "no" to the
next proposer and "yes" to others can make attesters overrule an honest proposer
that built on the empty payload. When the proposer boost block builds on the
beacon block `root` and chooses *empty*, the PTC view therefore overrules it
only if, on top of a majority, the votes in favor exceed those against by
`PROPOSER_SCORE_BOOST` percent of the vote list. An attacker needs more than
half that many equivocating members to overrule an honest proposer. In turn, a
proposer with at least `(100 - PROPOSER_SCORE_BOOST) / 2` percent of the
committee can orphan a timely payload, where it needed half before.

```python
def should_extend_payload(store: Store, root: Root) -> bool:
    assert store.blocks[root].slot + 1 == get_current_slot(store)
    if not is_payload_verified(store, root):
        return False
    proposer_root = store.proposer_boost_root
    payload_is_timely = (
        payload_timeliness(store, root, timely=True)
        # [New in PQ]
        and has_payload_vote_margin(store.payload_timeliness_vote[root])
    )
    payload_data_is_available = (
        payload_data_availability(store, root, available=True)
        # [New in PQ]
        and has_payload_vote_margin(store.payload_data_availability_vote[root])
    )
    return (
        (payload_is_timely and payload_data_is_available)
        or proposer_root == Root()
        or store.blocks[proposer_root].parent_root != root
        or is_parent_node_full(store, store.blocks[proposer_root])
    )
```

### Modified `get_node_support_between_slots`

*[Modified in PQ]*

*Note*: The committees of the slots are drawn from the attesting set, and a
validator in the reserve is active, so a participant is kept only if it attests
at the epoch of `balance_source`, as `get_total_active_balance` counts it. A
validator that joins the attesting set from the reserve after that epoch is
otherwise counted in the support but not in the total.

```python
def get_node_support_between_slots(
    store: Store,
    balance_source: BeaconState,
    nodes: set[ForkChoiceNode],
    start_slot: Slot,
    end_slot: Slot,
) -> Gwei:
    """
    Return support of any of the ``nodes`` by validators assigned to slots
    between ``start_slot`` and ``end_slot`` (inclusive of both).
    """
    participants: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        participants.update(get_slot_committee(store, Slot(slot)))

    # [Modified in PQ]
    # Keep validators that attested at the balance_source epoch to be consistent
    # with get_total_active_balance() computation, also filter out slashed validators
    unslashed_and_active_indices = [
        index
        for index in participants
        if (
            not balance_source.validators[index].slashed
            and is_attesting_validator(balance_source, index, get_current_epoch(balance_source))
        )
    ]

    return Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in unslashed_and_active_indices
            # Check that validator has voted in the support of any of the nodes
            # and has not been slashed
            if (
                index in store.latest_messages
                and get_supported_node(store, store.latest_messages[index]) in nodes
                and index not in store.equivocating_indices
            )
        )
    )
```

### Modified `compute_committee_weight_between_slots`

*[Modified in PQ]*

```python
def compute_committee_weight_between_slots(
    store: Store, balance_source: BeaconState, start_slot: Slot, end_slot: Slot
) -> Gwei:
    """
    Compute total weight of committees
    between ``start_slot`` and ``end_slot`` (inclusive of both).
    """

    # Sanity check
    if start_slot > end_slot:
        return Gwei(0)

    # If an entire epoch is covered by the range, return the total active balance
    if is_full_validator_set_covered(start_slot, end_slot):
        return get_total_active_balance(balance_source)

    # Get indices of validators assigned to committees between the slots
    participants: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        participants.update(get_slot_committee(store, Slot(slot)))

    # Sort out validators not active in the view of a balance source
    active_participants: set[ValidatorIndex] = set()
    current_epoch = get_current_epoch(balance_source)
    for index in participants:
        # [Modified in PQ]
        if is_attesting_validator(balance_source, index, current_epoch):
            active_participants.add(index)

    # Return total balance of the participants
    return get_total_balance(balance_source, active_participants)
```

### Modified `get_equivocation_score`

*[Modified in PQ]*

```python
def get_equivocation_score(
    store: Store,
    balance_source: BeaconState,
    start_slot: Slot,
    end_slot: Slot,
) -> Gwei:
    """
    Return total weight of equivocating participants of all committees
    in the slots between ``start_slot`` and ``end_slot`` (inclusive of both).
    """
    committee_indices: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        committee_indices.update(get_slot_committee(store, Slot(slot)))

    # [Modified in PQ]
    # Keep equivocating validators that attested at the balance_source epoch to be consistent
    # with get_total_active_balance() computation
    active_equivocating_indices = [
        index
        for index in committee_indices.intersection(store.equivocating_indices)
        if is_attesting_validator(balance_source, index, get_current_epoch(balance_source))
    ]

    return Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in active_equivocating_indices
        )
    )
```
