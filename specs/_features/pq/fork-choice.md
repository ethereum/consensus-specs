# PQ -- Fork Choice

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Handlers](#handlers)
  - [Modified `on_tick_per_slot`](#modified-on_tick_per_slot)
  - [Modified `on_block`](#modified-on_block)
  - [Modified `on_execution_payload_envelope`](#modified-on_execution_payload_envelope)
  - [Modified `on_payload_attestation_message`](#modified-on_payload_attestation_message)
- [Helpers](#helpers)
  - [Modified `Store`](#modified-store)
  - [Modified `get_forkchoice_store`](#modified-get_forkchoice_store)
  - [New `upgrade_state_for_fork_choice`](#new-upgrade_state_for_fork_choice)
  - [New `upgrade_store_states`](#new-upgrade_store_states)
  - [Modified `update_checkpoints`](#modified-update_checkpoints)
  - [Modified `store_target_checkpoint_state`](#modified-store_target_checkpoint_state)
  - [Modified `validate_on_attestation`](#modified-validate_on_attestation)
  - [Modified `payload_timeliness`](#modified-payload_timeliness)
  - [Modified `payload_data_availability`](#modified-payload_data_availability)
  - [New `has_payload_vote_margin`](#new-has_payload_vote_margin)
  - [Modified `should_extend_payload`](#modified-should_extend_payload)
  - [New `get_fork_choice_indices`](#new-get_fork_choice_indices)
  - [Modified `get_attestation_score`](#modified-get_attestation_score)
  - [Modified `calculate_committee_fraction`](#modified-calculate_committee_fraction)
  - [Modified `is_head_weak`](#modified-is_head_weak)
  - [Modified `get_slot_committee`](#modified-get_slot_committee)
  - [Modified `get_node_support_between_slots`](#modified-get_node_support_between_slots)
  - [Modified `compute_committee_weight_between_slots`](#modified-compute_committee_weight_between_slots)
  - [Modified `get_equivocation_score`](#modified-get_equivocation_score)
  - [Modified `get_current_target_score`](#modified-get_current_target_score)
  - [Modified `compute_honest_ffg_support_for_current_target`](#modified-compute_honest_ffg_support_for_current_target)
  - [Modified `will_no_conflicting_checkpoint_be_justified`](#modified-will_no_conflicting_checkpoint_be_justified)
  - [Modified `will_current_target_be_justified`](#modified-will_current_target_be_justified)

<!-- mdformat-toc end -->

## Introduction

This is the modification of the fork choice accompanying the PQ upgrade.

Blocks no longer carry payload attestations, so the votes of the payload
timeliness committee reach fork choice only from the wire. The committee has
`PTC_SIZE_PQ` members, and its thresholds are taken from the number of votes a
block can receive. A payload vote margin protects a proposer that builds on an
empty payload from members that equivocate their votes. Fast confirmation weighs
only the attesting set, as every total of active stake does, and its estimate of
whether the current target will be justified weighs only the core, as
justification does.

Fork choice and fast confirmation read states of the store: checkpoint states to
weigh votes, and block states for committees and to verify attester slashings.
Around the upgrade some of them are Heze states, which have no attesting set. So
from the first slot of the upgrade epoch on, `on_tick_per_slot` replaces every
state of the store from before the upgrade with its upgrade, see
`upgrade_store_states`, and `validate_on_attestation` rejects an attestation
whose target epoch is before `PQ_FORK_EPOCH`, since no block after the upgrade
can include it. The store keeps the Heze state of each block from before the
upgrade, so that a block from before the upgrade, or its payload envelope, that
arrives later, such as when a node syncs across the upgrade, is still processed
by Heze.

A checkpoint state of an epoch before the upgrade is the state of its block
processed to that epoch and upgraded in its own epoch, see
`store_target_checkpoint_state`, so it forms its attesting sets from the
registered validators of that epoch, and holds a non-empty attesting set for it.
So until the justified checkpoint reaches the upgrade epoch, fork choice weighs
the votes of the attesting set formed from the registrations up to the justified
epoch, not from those up to the upgrade. The two sets differ by the validators
that the registrations in between move into or out of the core, and that can be
all of them: the upgrade forms the core with no entry budget, and the
registrations of one epoch, up to 1,024 a payload, can replace the whole
attesting set. Votes of validators that join only at the upgrade then weigh
nothing, nor do most of those of the chain's orbits, which the justified state
draws from its own pool and seeds, so fork choice counts only the core, see
`get_fork_choice_indices`, and proposer boost alone can decide the head. An
upgrade that activates only once an epoch shortly before it is finalized limits
the difference to the registrations of those last epochs.

## Handlers

### Modified `on_tick_per_slot`

*[Modified in PQ]*

```python
def on_tick_per_slot(store: Store, time_ms: Uint64) -> None:
    previous_slot = get_current_slot(store)

    # Update store time
    store.time_ms = time_ms

    current_slot = get_current_slot(store)

    # If this is a new slot, reset store.proposer_boost_root
    if current_slot > previous_slot:
        store.proposer_boost_root = Root()

    # [New in PQ]
    if compute_epoch_at_slot(current_slot) >= PQ_FORK_EPOCH:
        upgrade_store_states(store)

    # If a new epoch, pull-up justification and finalization from previous epoch
    if current_slot > previous_slot and compute_slots_since_epoch_start(current_slot) == 0:
        update_checkpoints(
            store, store.unrealized_justified_checkpoint, store.unrealized_finalized_checkpoint
        )
```

### Modified `on_block`

*[Modified in PQ:EIP8530]*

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

    # [Modified in PQ]
    if block.slot < compute_start_slot_at_epoch(PQ_FORK_EPOCH):
        # A block from before the upgrade is processed by Heze and stored upgraded
        pre = store.pre_upgrade_block_states[block.parent_root].copy()
        heze_block = heze.SignedBeaconBlock.decode_bytes(signed_block.encode_bytes())
        heze.state_transition(pre, heze_block, validate_result=True)
        store.pre_upgrade_block_states[block_root] = pre
        state = upgrade_state_for_fork_choice(pre, PQ_FORK_EPOCH)
    else:
        # Make a copy of the state to avoid mutability issues
        state = store.block_states[block.parent_root].copy()

        # Check the block is valid and compute the post-state
        # [Modified in PQ]
        # The upgrade of a block state from before the upgrade is already at the
        # first slot of the upgrade epoch, where a block can follow it
        if state.slot < block.slot:
            process_slots(state, block.slot)
        assert verify_block_signature(state, signed_block)
        process_block(state, block)
        assert block.state_root == hash_tree_root(state)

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

### Modified `on_execution_payload_envelope`

*[Modified in PQ]*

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

    # [Modified in PQ]
    if envelope.beacon_block_root in store.pre_upgrade_block_states:
        # The envelope of a block from before the upgrade is verified by Heze
        heze.verify_execution_payload_envelope(
            store.pre_upgrade_block_states[envelope.beacon_block_root],
            heze.SignedExecutionPayloadEnvelope.decode_bytes(signed_envelope.encode_bytes()),
            heze.EXECUTION_ENGINE,
        )
    else:
        state = store.block_states[envelope.beacon_block_root]

        # Verify the execution payload envelope
        verify_execution_payload_envelope(state, signed_envelope, EXECUTION_ENGINE)

    # Add execution payload envelope to the store
    store.payloads[envelope.beacon_block_root] = envelope
```

### Modified `on_payload_attestation_message`

*[Modified in PQ:EIP8530]*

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

### Modified `Store`

*[Modified in PQ]*

*Note*: `pre_upgrade_block_states` is needed only while a block from before the
upgrade can still be imported or built on. Once the block of the finalized
checkpoint is from the upgrade epoch or later, a store can drop it.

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
    block_timeliness: dict[Root, list[bool]]
    checkpoint_states: dict[Checkpoint, BeaconState]
    latest_messages: dict[ValidatorIndex, LatestMessage]
    unrealized_justifications: dict[Root, Checkpoint]
    payloads: dict[Root, ExecutionPayloadEnvelope]
    payload_timeliness_vote: dict[Root, list[Boolean | None]]
    payload_data_availability_vote: dict[Root, list[Boolean | None]]
    # [New in PQ]
    pre_upgrade_block_states: dict[Root, heze.BeaconState]
```

### Modified `get_forkchoice_store`

*[Modified in PQ:EIP8530]*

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
        # [New in PQ]
        pre_upgrade_block_states={},
    )
```

### New `upgrade_state_for_fork_choice`

*[New in PQ]*

*Note*: A Heze state is processed by Heze up to the start of `epoch`, or of the
upgrade epoch if that is earlier, as a node processes slots across the upgrade,
and upgraded there.

```python
def upgrade_state_for_fork_choice(pre: heze.BeaconState, epoch: Epoch) -> BeaconState:
    """
    Return the upgrade of ``pre``, a state from before the upgrade, in ``epoch``.
    """
    state = pre.copy()
    slot = compute_start_slot_at_epoch(min(epoch, PQ_FORK_EPOCH))
    if state.slot < slot:
        heze.process_slots(state, slot)
    return upgrade_to_pq(state)
```

### New `upgrade_store_states`

*[New in PQ]*

*Note*: The store holds a state from before the upgrade, a Heze state, as it is,
so it is decoded as one. A checkpoint state of an epoch before the upgrade is
upgraded in its own epoch. A block state from before the upgrade is kept in
`pre_upgrade_block_states` and upgraded in the upgrade epoch, so a block built
on it, its committees and the attester slashings verified against it use the
attesting set of the upgrade.

```python
def upgrade_store_states(store: Store) -> None:
    """
    Replace each state of ``store`` from before the upgrade with its upgrade.
    """
    for checkpoint, state in store.checkpoint_states.items():
        if state.fork.current_version != PQ_FORK_VERSION:
            pre = heze.BeaconState.decode_bytes(state.encode_bytes())
            store.checkpoint_states[checkpoint] = upgrade_state_for_fork_choice(
                pre, checkpoint.epoch
            )
    for root, state in store.block_states.items():
        if state.fork.current_version != PQ_FORK_VERSION:
            pre = heze.BeaconState.decode_bytes(state.encode_bytes())
            store.pre_upgrade_block_states[root] = pre
            store.block_states[root] = upgrade_state_for_fork_choice(pre, PQ_FORK_EPOCH)
```

### Modified `update_checkpoints`

*[Modified in PQ]*

```python
def update_checkpoints(
    store: Store, justified_checkpoint: Checkpoint, finalized_checkpoint: Checkpoint
) -> None:
    """
    Update checkpoints in store if necessary
    """
    # Update justified checkpoint
    if justified_checkpoint.epoch > store.justified_checkpoint.epoch:
        store.justified_checkpoint = justified_checkpoint
        # [New in PQ]
        # Attestations with a target before the upgrade are rejected, so they
        # cannot store the state of a justified checkpoint before it
        store_target_checkpoint_state(store, justified_checkpoint)

    # Update finalized checkpoint
    if finalized_checkpoint.epoch > store.finalized_checkpoint.epoch:
        store.finalized_checkpoint = finalized_checkpoint
```

### Modified `store_target_checkpoint_state`

*[Modified in PQ]*

```python
def store_target_checkpoint_state(store: Store, target: Checkpoint) -> None:
    # Store target checkpoint state if not yet seen
    if target not in store.checkpoint_states:
        # [New in PQ]
        if target.epoch < PQ_FORK_EPOCH and target.root in store.pre_upgrade_block_states:
            store.checkpoint_states[target] = upgrade_state_for_fork_choice(
                store.pre_upgrade_block_states[target.root], target.epoch
            )
            return
        base_state = store.block_states[target.root].copy()
        if base_state.slot < compute_start_slot_at_epoch(target.epoch):
            process_slots(base_state, compute_start_slot_at_epoch(target.epoch))
        store.checkpoint_states[target] = base_state
```

### Modified `validate_on_attestation`

*[Modified in PQ]*

```python
def validate_on_attestation(store: Store, attestation: Attestation, is_from_block: bool) -> None:
    target = attestation.data.target

    # [New in PQ]
    # Attestations with a target before the upgrade are not considered
    assert target.epoch >= PQ_FORK_EPOCH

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

    assert attestation.data.index in [0, 1]
    if block_slot == attestation.data.slot:
        assert attestation.data.index == 0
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

### Modified `payload_timeliness`

*[Modified in PQ]*

*Note*: The threshold is taken from the number of votes the block can receive,
which is the size of its payload timeliness committee, rather than `PTC_SIZE`. A
block from before the upgrade thus keeps the threshold of its larger committee.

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
    threshold = len(store.payload_timeliness_vote[root]) // PAYLOAD_TIMELY_THRESHOLD_DENOMINATOR
    return sum(vote == timely for vote in votes) > threshold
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
    threshold = (
        len(store.payload_data_availability_vote[root]) // DATA_AVAILABILITY_THRESHOLD_DENOMINATOR
    )
    return sum(vote == available for vote in votes) > threshold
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

### New `get_fork_choice_indices`

*[New in PQ]*

*Note*: Fork choice counts the latest messages of the validators in the
attesting set of the epoch of `state` or of the next, both of which `state`
holds, when `state` is at most one epoch behind the store. A store anchored in
the current epoch has `state` in it. When `state` is further behind, as the
justified checkpoint state is when justification is delayed, the orbit attesting
now is in neither set, since it is drawn anew each epoch, so fork choice counts
only the core of the epoch of `state`. Fast confirmation's balance source of the
previous epoch is then also counted by its core only, which is sound if at least
half of the weight of the previous epoch's orbit is honest and voted. Until the
justified checkpoint reaches the upgrade epoch, fork choice counts only the
core. The justified checkpoint state is then a state from before the upgrade,
upgraded in its own epoch. Its core is the registered validators with the
largest effective balances in the justified block's state, as the chain's core
at the upgrade is, up to what the blocks after the justified block change at the
core boundary. Its orbits are drawn from its own pool and seeds: when the
justified checkpoint is the epoch before the upgrade, the orbit it holds for the
upgrade epoch is the chain's, up to those changes, and further back it holds
none for the upgrade epoch. Counting the core alone is one rule that is safe for
every justified epoch before the upgrade. Committees, rewards and the payload
timeliness committee still count the whole attesting set, and justification
counts the core only.

```python
def get_fork_choice_indices(store: Store, state: BeaconState) -> set[ValidatorIndex]:
    """
    Return the validators whose latest messages fork choice counts, by the
    attesting sets that ``state`` holds.
    """
    epoch = get_current_epoch(state)
    # Before justification reaches the upgrade, only the core is counted
    if store.justified_checkpoint.epoch < PQ_FORK_EPOCH:
        return set(get_attesting_set(state, epoch).core)
    if epoch + 1 < get_current_store_epoch(store):
        return set(get_attesting_set(state, epoch).core)
    next_epoch = Epoch(epoch + 1)
    return set(get_active_validator_indices(state, epoch)) | set(
        get_active_validator_indices(state, next_epoch)
    )
```

### Modified `get_attestation_score`

*[Modified in PQ]*

```python
def get_attestation_score(store: Store, node: ForkChoiceNode, state: BeaconState) -> Gwei:
    unslashed_and_active_indices = [
        index
        # [Modified in PQ]
        for index in get_fork_choice_indices(store, state)
        if not state.validators[index].slashed
    ]
    return Gwei(
        sum(
            state.validators[index].effective_balance
            for index in unslashed_and_active_indices
            if (
                index in store.latest_messages
                and index not in store.equivocating_indices
                and is_ancestor(
                    store, get_supported_node(store, store.latest_messages[index]), node
                )
            )
        )
    )
```

### Modified `calculate_committee_fraction`

*[Modified in PQ]*

*Note*: The proposer boost and the reorg thresholds are fractions of the stake
of the attesting set of the epoch after that of `state`. When `state` is the
justified checkpoint state of the previous epoch, that is the attesting set of
the current epoch, so a slot's committee is exactly its share.

```python
def calculate_committee_fraction(state: BeaconState, committee_percent: Uint64) -> Gwei:
    unslashed_and_active_indices: set[ValidatorIndex] = set()
    # [Modified in PQ]
    for index in get_active_validator_indices(state, Epoch(get_current_epoch(state) + 1)):
        if not state.validators[index].slashed:
            unslashed_and_active_indices.add(index)
    total_balance = get_total_balance(state, unslashed_and_active_indices)
    committee_weight = total_balance // Uint64(SLOTS_PER_EPOCH)
    return (committee_weight * committee_percent) // 100
```

### Modified `is_head_weak`

*[Modified in PQ]*

```python
def is_head_weak(store: Store, head_root: Root) -> bool:
    # Calculate weight threshold for weak head
    justified_state = store.checkpoint_states[store.justified_checkpoint]
    reorg_threshold = calculate_committee_fraction(justified_state, REORG_HEAD_WEIGHT_THRESHOLD)

    # Compute head weight including equivocations
    head_state = store.block_states[head_root]
    head_block = store.blocks[head_root]
    epoch = compute_epoch_at_slot(head_block.slot)
    head_node = ForkChoiceNode(root=head_root, payload_status=PAYLOAD_STATUS_PENDING)
    head_weight = get_attestation_score(store, head_node, justified_state)
    # [New in PQ]
    voters = get_fork_choice_indices(store, justified_state)
    for index in range(get_committee_count_per_slot(head_state, epoch)):
        committee = get_beacon_committee(head_state, head_block.slot, CommitteeIndex(index))
        head_weight += Gwei(
            sum(
                justified_state.validators[index].effective_balance
                for index in committee
                # [Modified in PQ]
                if index in store.equivocating_indices and index in voters
            )
        )

    return head_weight < reorg_threshold
```

### Modified `get_slot_committee`

*[Modified in PQ]*

*Note*: A state holds the attesting sets of the previous, current and next
epochs only, so no single state holds the committees of every slot fast
confirmation reads, which can be several epochs old after empty slots. The
committees of a slot are read from the state of its epoch on the head's chain:
the state of the head's ancestor at the slot, processed to the start of the
slot's epoch if it is from an earlier one. The attesting set of an epoch is the
same in every state that holds it, so this gives the committees the head state
would. The committees of a slot before the upgrade are read from an upgraded
state, in which they are empty, so fast confirmation should not confirm a block
across the upgrade until the justified checkpoint is at or after the upgrade
epoch, see [the upgrade](./fork.md).

```python
def get_slot_committee(store: Store, slot: Slot) -> set[ValidatorIndex]:
    """
    Return participants of all committees in ``slot``.
    """
    # [Modified in PQ]
    epoch = compute_epoch_at_slot(slot)
    ancestor = get_ancestor(store, get_head(store), slot)
    shuffling_source = store.block_states[ancestor.root]
    if get_current_epoch(shuffling_source) < epoch:
        shuffling_source = shuffling_source.copy()
        process_slots(shuffling_source, compute_start_slot_at_epoch(epoch))
    committees_count = get_committee_count_per_slot(shuffling_source, epoch)
    participants: set[ValidatorIndex] = set()
    for i in range(committees_count):
        participants.update(get_beacon_committee(shuffling_source, slot, CommitteeIndex(i)))
    return participants
```

### Modified `get_node_support_between_slots`

*[Modified in PQ]*

*Note*: A participant is kept only if fork choice counts its vote, see
`get_fork_choice_indices`, so that the support and the committee weight it is
compared with count the same validators.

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
    # Keep validators whose votes fork choice counts, also filter out slashed validators
    voters = get_fork_choice_indices(store, balance_source)
    unslashed_and_active_indices = [
        index
        for index in participants
        if not balance_source.validators[index].slashed and index in voters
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

*Note*: The shortcut for a range that covers a whole epoch is removed: the total
of an epoch's attesting set is not the weight of the validators whose votes fork
choice counts, which can include the next epoch's orbit or exclude the orbit.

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

    # [Modified in PQ]
    # Removed the shortcut for a range that covers an entire epoch

    # Get indices of validators assigned to committees between the slots
    participants: set[ValidatorIndex] = set()
    for slot in range(start_slot, end_slot + 1):
        participants.update(get_slot_committee(store, Slot(slot)))

    # [Modified in PQ]
    # Keep the validators whose votes fork choice counts
    voters = get_fork_choice_indices(store, balance_source)
    active_participants = participants & voters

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
    # Keep equivocating validators whose votes fork choice counts
    voters = get_fork_choice_indices(store, balance_source)
    active_equivocating_indices = [
        index
        for index in committee_indices.intersection(store.equivocating_indices)
        if index in voters
    ]

    return Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in active_equivocating_indices
        )
    )
```

### Modified `get_current_target_score`

*[Modified in PQ]*

*Note*: Fast confirmation estimates whether the current target will be
justified, and justification counts the target votes of the core only, so its
FFG estimate counts the core only: here, in
`compute_honest_ffg_support_for_current_target`, and in the stake that
`will_no_conflicting_checkpoint_be_justified` and
`will_current_target_be_justified` compare it with.

```python
def get_current_target_score(store: Store) -> Gwei:
    """
    Return the estimate of FFG support of the current epoch target by using LMD-GHOST votes.
    """
    target = get_current_target(store)
    state = get_pulled_up_head_state(store)
    unslashed_and_active_indices = [
        index
        # [Modified in PQ]
        for index in get_attesting_set(state, get_current_epoch(state)).core
        if not state.validators[index].slashed
    ]
    return Gwei(
        sum(
            state.validators[index].effective_balance
            for index in unslashed_and_active_indices
            if (
                index in store.latest_messages
                and index not in store.equivocating_indices
                and target
                == get_checkpoint_for_block(
                    store,
                    store.latest_messages[index].root,
                    get_latest_message_epoch(store.latest_messages[index]),
                )
            )
        )
    )
```

### Modified `compute_honest_ffg_support_for_current_target`

*[Modified in PQ]*

*Note*: The weight of the committees so far, and the adversarial weight in them,
count the core only, as the support and the total do.

```python
def compute_honest_ffg_support_for_current_target(store: Store) -> Gwei:
    """
    Compute honest FFG support of the current epoch target.
    """
    current_slot = get_current_slot(store)
    current_epoch = compute_epoch_at_slot(current_slot)
    balance_source = get_pulled_up_head_state(store)
    # [Modified in PQ]
    total_core_balance = get_total_core_balance(balance_source)

    # Compute FFG support for the target
    ffg_support_for_checkpoint = get_current_target_score(store)

    # [Modified in PQ]
    # The core validators of the committees up to, but excluding, the current slot
    participants: set[ValidatorIndex] = set()
    for slot in range(compute_start_slot_at_epoch(current_epoch), current_slot):
        participants.update(get_slot_committee(store, Slot(slot)))
    core_participants = participants & set(get_attesting_set(balance_source, current_epoch).core)

    # Compute the total FFG weight up to, but excluding, the current slot
    ffg_weight_till_now = Gwei(
        sum(balance_source.validators[index].effective_balance for index in core_participants)
    )

    # Compute remaining honest FFG weight
    remaining_ffg_weight = total_core_balance - ffg_weight_till_now
    remaining_honest_ffg_weight = (
        remaining_ffg_weight // 100 * (100 - CONFIRMATION_BYZANTINE_THRESHOLD)
    )

    # [Modified in PQ]
    # Compute potential adversarial weight, discounting equivocating validators
    equivocation_score = Gwei(
        sum(
            balance_source.validators[index].effective_balance
            for index in core_participants & store.equivocating_indices
        )
    )
    adversarial_weight = saturating_sub(
        ffg_weight_till_now // 100 * CONFIRMATION_BYZANTINE_THRESHOLD, equivocation_score
    )

    # Compute min honest FFG support
    min_honest_ffg_support = saturating_sub(ffg_support_for_checkpoint, adversarial_weight)

    return min_honest_ffg_support + remaining_honest_ffg_weight
```

### Modified `will_no_conflicting_checkpoint_be_justified`

*[Modified in PQ]*

```python
def will_no_conflicting_checkpoint_be_justified(store: Store) -> bool:
    """
    Return ``True`` if and only if no checkpoint conflicting with the current target can ever be justified.
    """

    # If the target is unrealized justified then no conflicting checkpoint can be justified
    if get_current_target(store) == store.unrealized_justified_checkpoint:
        return True

    state = get_pulled_up_head_state(store)
    # [Modified in PQ]
    total_core_balance = get_total_core_balance(state)
    honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
    return 3 * honest_ffg_support > 1 * total_core_balance
```

### Modified `will_current_target_be_justified`

*[Modified in PQ]*

```python
def will_current_target_be_justified(store: Store) -> bool:
    """
    Return ``True`` if and only if the current target will eventually be justified.
    """
    state = get_pulled_up_head_state(store)
    # [Modified in PQ]
    total_core_balance = get_total_core_balance(state)
    honest_ffg_support = compute_honest_ffg_support_for_current_target(store)
    return 3 * honest_ffg_support >= 2 * total_core_balance
```
