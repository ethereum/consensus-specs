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
  - [Modified `get_slot_committee`](#modified-get_slot_committee)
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

An upgraded checkpoint state of an epoch before the upgrade forms its attesting
sets from the registered validators of that epoch. So until the justified
checkpoint reaches the upgrade epoch, fork choice weighs the votes of the
attesting set formed from the registrations up to the justified epoch, not from
those up to the upgrade. The two sets differ by the validators that the
registrations in between move into or out of the core, and that can be all of
them: the upgrade forms the core with no entry budget, and the registrations of
one epoch, up to 1,024 a payload, can replace the whole attesting set. Votes of
validators that join only at the upgrade then weigh nothing, and proposer boost
alone can decide the head. An upgrade that activates only once an epoch shortly
before it is finalized limits the difference to the registrations of those last
epochs.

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

### Modified `get_slot_committee`

*[Modified in PQ]*

*Note*: A state holds the attesting sets of the epochs from two before its own
to the next, so no single state holds the committees of every slot fast
confirmation reads, which can be several epochs old after empty slots. The
committees of a slot are read from the state of its epoch on the head's chain:
the state of the head's ancestor at the slot, processed to the start of the
slot's epoch if it is from an earlier one. The attesting set of an epoch is the
same in every state that holds it, so this gives the committees the head state
would.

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

*Note*: The committees of the slots are drawn from the attesting set, and a
validator outside it is active, so a participant is kept only if it attests at
the epoch of `balance_source`, as `get_total_active_balance` counts it. A
validator that joins the attesting set after that epoch is otherwise counted in
the support but not in the total.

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
