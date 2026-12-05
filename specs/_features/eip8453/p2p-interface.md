# EIP8453 -- Networking

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Presets](#presets)
  - [Type-specific SSZ bounds](#type-specific-ssz-bounds)
- [Helpers](#helpers)
  - [Modified `Seen`](#modified-seen)
  - [Modified `compute_fork_version`](#modified-compute_fork_version)
  - [Modified `is_bid_compatible_with_head`](#modified-is_bid_compatible_with_head)
  - [Modified `get_max_payload_gas_limit`](#modified-get_max_payload_gas_limit)
  - [Modified `verify_block_body_operation_limits`](#modified-verify_block_body_operation_limits)
  - [New `is_finalized_ancestor`](#new-is_finalized_ancestor)
  - [New `get_latest_attestation_committee_slot`](#new-get_latest_attestation_committee_slot)
  - [New `verify_head_vote_payload_status`](#new-verify_head_vote_payload_status)
- [The gossip domain: gossipsub](#the-gossip-domain-gossipsub)
  - [Topics and messages](#topics-and-messages)
    - [Global topics](#global-topics)
      - [Modified `beacon_block`](#modified-beacon_block)
      - [Deprecated `beacon_aggregate_and_proof`](#deprecated-beacon_aggregate_and_proof)
      - [Modified `attester_slashing`](#modified-attester_slashing)
      - [New `head_vote`](#new-head_vote)
      - [New `head_vote_aggregate`](#new-head_vote_aggregate)
      - [New `attestation_aggregate`](#new-attestation_aggregate)
      - [Modified `proposer_slashing`](#modified-proposer_slashing)
      - [Modified `payload_attestation_message`](#modified-payload_attestation_message)
      - [Modified `execution_payload_bid`](#modified-execution_payload_bid)
      - [Modified `proposer_preferences`](#modified-proposer_preferences)
    - [Attestation subnets](#attestation-subnets)
      - [Deprecated `beacon_attestation_{subnet_id}`](#deprecated-beacon_attestation_subnet_id)
      - [New `attestation_{subnet_id}`](#new-attestation_subnet_id)
- [The Req/Resp domain](#the-reqresp-domain)
  - [Messages](#messages)
    - [Status v3](#status-v3)
    - [BeaconBlocksByRange v2](#beaconblocksbyrange-v2)
    - [BeaconBlocksByRoot v2](#beaconblocksbyroot-v2)
    - [BeaconBlocksByHead v1](#beaconblocksbyhead-v1)

<!-- mdformat-toc end -->

## Introduction

This document contains the consensus-layer networking specifications for
EIP8453.

The specification of these changes continues in the same format as the network
specifications of previous upgrades, and assumes them as pre-requisite.

Sync committees are removed in PQ, and with them the light client protocol, so
the light client topics and request/response methods are no longer used.

FG attestations replace beacon attestations on new attestation subnets, head
votes are propagated on a new global topic, and the `Status` message carries the
finalized slot instead of the finalized epoch.

## Presets

### Type-specific SSZ bounds

EIP8453 changes the bound for slashing evidence to account for finality gadget
attestations. Execution payload bids retain the bound specified in
[PQ](../pq/p2p-interface.md#type-specific-ssz-bounds).

| Name                                 | Value                        |
| ------------------------------------ | ---------------------------- |
| `MAX_ATTESTER_SLASHING_SIZE_EIP8453` | `Uint64(4194506)` (= ~4 MiB) |

## Helpers

### Modified `Seen`

```python
@dataclass
class Seen:
    proposer_slots: set[tuple[Slot, ValidatorIndex]]
    # [Modified in EIP8453]
    # Removed `aggregator_epochs`, `aggregate_data_roots`, and
    # `voluntary_exit_indices`
    proposer_slashing_indices: set[ValidatorIndex]
    attester_slashing_indices: set[ValidatorIndex]
    # [Modified in EIP8453]
    # Removed `attestation_validator_epochs`
    # [Modified in EIP8453]
    # Removed `sync_contribution_aggregator_slots`, `sync_contribution_data`,
    # `sync_message_validator_slots`, and `bls_to_execution_change_indices`
    data_column_sidecar_tuples: set[tuple[Root, ColumnIndex]]
    execution_payloads: dict[Hash32, ExecutionPayload]
    execution_payload_envelopes: set[tuple[Root, BuilderIndex]]
    payload_attestation_validators: set[tuple[Slot, ValidatorIndex]]
    execution_payload_bid_counts: Counter[tuple[Slot, Hash32, Root, BuilderIndex]]
    best_execution_payload_bid: dict[tuple[Slot, Hash32, Root], Gwei]
    proposer_preferences: dict[tuple[Slot, Root], ProposerPreferences]
    # [New in EIP8453]
    attestation_validator_rounds: set[tuple[Round, ValidatorIndex]]
    # [New in EIP8453]
    attestation_validator_previous_targets: set[tuple[ValidatorIndex, Root]]
    # [New in EIP8453]
    head_vote_validator_slots: dict[tuple[Slot, XMSSPubkey], set[Root]]
```

### Modified `compute_fork_version`

```python
def compute_fork_version(epoch: Epoch) -> Version:
    """
    Return the fork version at the given ``epoch``.
    """
    if epoch >= EIP8453_FORK_EPOCH:
        return EIP8453_FORK_VERSION
    if epoch >= PQ_FORK_EPOCH:
        return PQ_FORK_VERSION
    if epoch >= EIP8483_FORK_EPOCH:
        return EIP8483_FORK_VERSION
    if epoch >= HEZE_FORK_EPOCH:
        return HEZE_FORK_VERSION
    if epoch >= GLOAS_FORK_EPOCH:
        return GLOAS_FORK_VERSION
    if epoch >= FULU_FORK_EPOCH:
        return FULU_FORK_VERSION
    if epoch >= ELECTRA_FORK_EPOCH:
        return ELECTRA_FORK_VERSION
    if epoch >= DENEB_FORK_EPOCH:
        return DENEB_FORK_VERSION
    if epoch >= CAPELLA_FORK_EPOCH:
        return CAPELLA_FORK_VERSION
    if epoch >= BELLATRIX_FORK_EPOCH:
        return BELLATRIX_FORK_VERSION
    if epoch >= ALTAIR_FORK_EPOCH:
        return ALTAIR_FORK_VERSION
    return GENESIS_FORK_VERSION
```

### Modified `is_bid_compatible_with_head`

```python
def is_bid_compatible_with_head(store: Store, bid: ExecutionPayloadBid) -> bool:
    """
    Check if ``bid`` is compatible with the head branch.
    """
    head_node = get_head(store)
    head_block = store.blocks[head_node.root]
    head_bid = head_block.body.signed_execution_payload_bid.message

    builds_on_parent_block = bid.parent_block_root == head_block.parent_root
    builds_on_parent_payload = bid.parent_block_hash == head_bid.parent_block_hash

    if builds_on_parent_block and builds_on_parent_payload:
        return True

    if bid.parent_block_root != head_node.root:
        return False

    builds_on_head_payload = bid.parent_block_hash == head_bid.block_hash

    if should_build_on_full(store, head_node, bid.slot):
        return builds_on_head_payload

    return builds_on_parent_payload
```

### Modified `get_max_payload_gas_limit`

```python
def get_max_payload_gas_limit(store: Store, block: BeaconBlock | pq.BeaconBlock) -> Uint64:
    """
    Return the highest gas limit the EIP-1559 transition rule allows for the
    execution payload of ``block``, given the gas limit of the parent payload,
    i.e. the payload of the closest full ancestor. If no ancestor in the store
    is full, the parent payload is unknown and the bid's gas limit is the bound.
    """
    bid = block.body.signed_execution_payload_bid.message
    while block.parent_root in store.blocks:
        if is_parent_node_full(store, block):
            parent_gas_limit = store.payloads[block.parent_root].payload.gas_limit
            return parent_gas_limit + saturating_sub(parent_gas_limit // 1024, 1)
        block = store.blocks[block.parent_root]
    return bid.gas_limit
```

### Modified `verify_block_body_operation_limits`

*Note*: These checks MAY be performed when deserializing `BeaconBlockBody`.

```python
def verify_block_body_operation_limits(body: BeaconBlockBody) -> None:
    """
    Verify that each block body operation count is within its limit.
    Raises GossipReject on validation failure.
    """
    # [REJECT] The proposer slashing count is within the limit
    if len(body.proposer_slashings) > MAX_PROPOSER_SLASHINGS:
        raise GossipReject("too many proposer slashings")

    # [REJECT] The attester slashing count is within the limit
    if len(body.attester_slashings) > MAX_ATTESTER_SLASHINGS_ELECTRA:
        raise GossipReject("too many attester slashings")

    # [REJECT] The attestation count is within the limit
    if len(body.attestations) > MAX_ATTESTATIONS_PQ:
        raise GossipReject("too many attestations")

    # [New in EIP8453]
    # [REJECT] The head vote count is within the limit
    if len(body.head_votes) > MAX_HEAD_VOTES:
        raise GossipReject("too many head votes")
    if sum(len(vote.credentials) for vote in body.head_votes) > 2 * HEAD_VOTE_COMMITTEE_SIZE:
        raise GossipReject("too many head vote credentials")
```

### New `is_finalized_ancestor`

```python
def is_finalized_ancestor(store: Store, state: BeaconState, root: Root) -> bool:
    """
    Check if the finalized block of ``state`` is an ancestor of ``root``.
    """
    # [New in EIP8453]
    # Until the first Casper FFG finalization, the finalized root is the zero
    # root, which stands for the genesis block, an ancestor of every block
    if state.finalized_checkpoint.root == Root():
        return True
    node = ForkChoiceNode(root=root, payload_status=PAYLOAD_STATUS_PENDING)
    return get_ancestor(store, node, state.finalized_slot).root == state.finalized_checkpoint.root
```

### New `get_latest_attestation_committee_slot`

*Note*: FG attestations carry no slot. On gossip, an attestation belongs to the
latest slot of its committee that has started, which fixes its round.

```python
def get_latest_attestation_committee_slot(
    store: Store, committee_index: CommitteeIndex, current_time_ms: Uint64
) -> Slot | None:
    """
    Return the latest slot of the attestation committee at ``committee_index``
    that has started, allowing for ``MAXIMUM_GOSSIP_CLOCK_DISPARITY``, or
    ``None`` if no slot of the committee at or after the EIP8453 fork has
    started.
    """
    current_time_with_disparity_ms = current_time_ms + MAXIMUM_GOSSIP_CLOCK_DISPARITY
    current_slot = compute_slot_at_time_ms(store.genesis_time_ms, current_time_with_disparity_ms)
    round = compute_round_at_slot(current_slot)
    slot = compute_attestation_committee_slot(round, committee_index)
    if slot > current_slot:
        if round == GENESIS_ROUND:
            return None
        slot = compute_attestation_committee_slot(round - 1, committee_index)
    if compute_epoch_at_slot(slot) < EIP8453_FORK_EPOCH:
        return None
    return slot
```

### New `verify_head_vote_payload_status`

```python
def verify_head_vote_payload_status(
    store: Store,
    data: HeadVoteData,
    block_payload_statuses: dict[Root, PayloadValidationStatus],
) -> None:
    """
    Verify that the payload status of ``data`` is consistent with its block.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    block_root = data.beacon_block_root
    block = store.blocks[block_root]

    # [REJECT] A vote for the block of its own slot has a pending payload status
    if block.slot == data.slot and data.payload_status != PAYLOAD_STATUS_PENDING:
        raise GossipReject("same-slot head vote must have a pending payload status")

    # [REJECT] A vote for an earlier block has an empty or full payload status
    is_payload_decision = data.payload_status in (PAYLOAD_STATUS_EMPTY, PAYLOAD_STATUS_FULL)
    if block.slot < data.slot and not is_payload_decision:
        raise GossipReject("head vote for an earlier block must be empty or full")

    if data.payload_status != PAYLOAD_STATUS_FULL:
        return

    # [IGNORE] The corresponding execution payload envelope has been seen and verified
    # (MAY queue head votes for processing once the payload is retrieved and
    # SHOULD request the payload envelope via ExecutionPayloadEnvelopesByRoot
    # using data.beacon_block_root)
    if not is_payload_verified(store, block_root):
        raise GossipIgnore("execution payload envelope has not been seen")

    validation_status = block_payload_statuses.get(block_root, PAYLOAD_STATUS_NOT_VALIDATED)

    # [IGNORE] The voted execution payload is not optimistic
    if validation_status == PAYLOAD_STATUS_NOT_VALIDATED:
        raise GossipIgnore("voted payload is optimistic")

    # [REJECT] The voted execution payload is processed and invalid
    if validation_status == PAYLOAD_STATUS_INVALIDATED:
        raise GossipReject("voted payload is invalid")
```

## The gossip domain: gossipsub

### Topics and messages

Topics follow the same specification as in prior upgrades. Every topic whose
message holds a validator or builder signature is updated to the modified type,
which carries an XMSS signature instead. The `bls_to_execution_change` topic is
removed, because `BLSToExecutionChange` is disabled. The `voluntary_exit` topic
is removed, because voluntary exits are execution layer requests.

The `beacon_block` and `attester_slashing` topics are updated with modified
types, the `beacon_aggregate_and_proof` and `beacon_attestation_{subnet_id}`
topics are deprecated, and the `head_vote` and `attestation_{subnet_id}` topics
are new:

| Name                      | Message Type                   |
| ------------------------- | ------------------------------ |
| `beacon_block`            | `SignedBeaconBlock` (modified) |
| `attester_slashing`       | `AttesterSlashing` (modified)  |
| `head_vote`               | `HeadVoteMessage`              |
| `attestation_{subnet_id}` | `SingleAttestation` (modified) |

*Note*: At the EIP8453 fork, nodes stop serving and validating the PQ topics
when they convert their fork choice store, at the start of the fork slot (see
[Upgrading the fork choice store](./fork.md#upgrading-the-fork-choice-store)),
in place of the inherited guidance to unsubscribe from pre-fork topics two
epochs after the fork. PQ gossip validation reads PQ fork choice checkpoints,
which the converted store does not hold. Blocks and execution payload envelopes
from before the fork that are still missing, such as the envelope of the last
block before the fork, are fetched by request/response, including
`ExecutionPayloadEnvelopesByRoot`. After the conversion, messages on the PQ
topics are IGNOREd, not REJECTed, and peers that still propagate messages there
MUST NOT be scored negatively.

#### Global topics

##### Modified `beacon_block`

*Note*: This function is modified to read the finalized block from the finality
gadget, which finalizes blocks at heights rather than epoch checkpoints.

```python
def validate_beacon_block_gossip(
    seen: Seen,
    store: Store,
    signed_beacon_block: SignedBeaconBlock,
    current_time_ms: Uint64,
) -> None:
    """
    Validate a SignedBeaconBlock for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    block = signed_beacon_block.message
    bid = block.body.signed_execution_payload_bid.message

    # [IGNORE] The block is the first block with valid signature received for the slot and proposer
    proposer_slot_key = (block.slot, block.proposer_index)
    if proposer_slot_key in seen.proposer_slots:
        raise GossipIgnore("block is not the first valid block for this slot and proposer")

    # [IGNORE] The block is not from a future slot
    # (MAY be queued for processing at the appropriate slot)
    if is_future_slot(store, block.slot, current_time_ms):
        raise GossipIgnore("block is from a future slot")

    # [New in EIP8453]
    # [IGNORE] The block is from a slot at or after the EIP8453 fork
    if compute_epoch_at_slot(block.slot) < EIP8453_FORK_EPOCH:
        raise GossipIgnore("block is from a slot before the eip8453 fork")

    # [Modified in EIP8453]
    state = get_block_state(store, get_head(store).root)

    # [Modified in EIP8453]
    # [IGNORE] The block is from a slot greater than the latest finalized slot
    # (MAY choose to validate and store such blocks for additional purposes
    # -- e.g. slashing detection, archive nodes, etc)
    if block.slot <= state.finalized_slot:
        raise GossipIgnore("block is from a finalized slot")

    # [REJECT] The block body operation counts are within their limits
    verify_block_body_operation_limits(block.body)
    # [New in EIP8453]
    # [REJECT] The declarations and support bits are well formed
    if not is_valid_head_vote_declarations(block.body, block.slot):
        raise GossipReject("invalid head vote declarations")

    # [REJECT] The parent execution request counts are within their limits
    verify_execution_requests_limits(block.body.parent_execution_requests)

    # [IGNORE] The block's parent has been seen (via gossip or non-gossip sources)
    # (MAY be queued until parent is retrieved)
    if block.parent_root not in store.blocks:
        raise GossipIgnore("block's parent has not been seen")

    # [REJECT] The block's parent passes validation
    if block.parent_root not in store.block_states:
        raise GossipReject("block's parent is invalid")

    # [REJECT] The block is from a higher slot than its parent
    if block.slot <= store.blocks[block.parent_root].slot:
        raise GossipReject("block is not from a higher slot than its parent")

    # [Modified in EIP8453]
    # The proposer's key is read from the parent's state, before it is advanced:
    # keys never change and indices are never reused on a branch
    parent_state = get_block_state(store, block.parent_root)

    # [IGNORE] The proposer is in the registry of the parent's state
    # (MAY be validated against the parent's state advanced to the block's slot)
    if block.proposer_index >= len(parent_state.validators):
        raise GossipIgnore("proposer is not in the registry of the parent's state")

    # [REJECT] The proposer signature is valid
    proposer = parent_state.validators[block.proposer_index]
    domain = get_domain(parent_state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(block.slot))
    signing_root = compute_signing_root(block, domain)
    leaf_index = compute_xmss_leaf_index(block.slot, LEAF_OFFSET_BEACON_PROPOSER)
    if not xmss_verify(proposer.pubkey, leaf_index, signing_root, signed_beacon_block.signature):
        raise GossipReject("invalid proposer signature")

    # [IGNORE] If the parent block is full, the parent payload is valid
    # (MAY be queued until the parent payload is verified)
    if is_parent_node_full(store, block):
        if not is_payload_verified(store, block.parent_root):
            raise GossipIgnore("parent payload is not verified")

    # [Modified in EIP8453]
    # [REJECT] The finalized block is an ancestor of the block
    if not is_finalized_ancestor(store, state, block.parent_root):
        raise GossipReject("finalized block is not an ancestor of block")

    # [REJECT] The bid's blob KZG commitment count is within the per-epoch limit
    max_blobs = get_blob_parameters(compute_epoch_at_slot(block.slot)).max_blobs_per_block
    if len(bid.blob_kzg_commitments) > max_blobs:
        raise GossipReject("too many blob kzg commitments")

    # [REJECT] The bid's parent equals the block's parent
    if bid.parent_block_root != block.parent_root:
        raise GossipReject("bid's parent does not equal block's parent")

    # [Modified in EIP8453]
    # The parent's state advanced to the block's slot selects the proposer
    parent_state = get_block_pre_state(store, block)

    # [REJECT] The block is proposed by the expected proposer for the slot
    expected_proposer = get_beacon_proposer_index(parent_state)
    if block.proposer_index != expected_proposer:
        raise GossipReject("block proposer_index does not match expected proposer")

    # [REJECT] If the parent is not full, the bid builds on the parent's execution head
    if not is_parent_node_full(store, block):
        if bid.parent_block_hash != parent_state.latest_block_hash:
            raise GossipReject("bid does not build on the parent's execution head")

    # Mark this block as seen
    seen.proposer_slots.add(proposer_slot_key)
```

##### Deprecated `beacon_aggregate_and_proof`

`beacon_aggregate_and_proof` is deprecated.

##### Modified `attester_slashing`

*Note*: The `AttesterSlashing` type is modified to carry FG attestations, each
with a `proof` of its attesters' signatures in place of an aggregate signature.
The validation logic is unchanged. `MAX_ATTESTER_SLASHING_SIZE_EIP8453`
supersedes `MAX_ATTESTER_SLASHING_SIZE_PQ` for this topic.

##### New `head_vote`

This topic is used to propagate head votes as `HeadVoteMessage`. Forward at most
two distinct valid vote data values per validator and slot, so one equivocation
can propagate. The current/previous-slot window includes
`MAXIMUM_GOSSIP_CLOCK_DISPARITY` at both boundaries. Up to three slots may be
retained near a boundary, with at most six data roots per validator. Invalid
messages do not consume this allowance. Unknown-block queues, if used, must be
bounded per peer and globally and expire when the vote is no longer admissible;
clients may drop queued messages under resource pressure.

```python
def validate_head_vote_gossip(
    seen: Seen,
    store: Store,
    head_vote_message: HeadVoteMessage,
    current_time_ms: Uint64,
    block_payload_statuses: dict[Root, PayloadValidationStatus],
) -> None:
    """
    Validate a HeadVoteMessage for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    data = head_vote_message.data
    validator_index = head_vote_message.validator_index

    # [REJECT] The head vote's slot is at or after the EIP8453 fork
    if compute_epoch_at_slot(data.slot) < EIP8453_FORK_EPOCH:
        raise GossipReject("head vote's slot is pre-pq")

    current_slot = compute_slot_at_time_ms(
        store.genesis_time_ms, current_time_ms + MAXIMUM_GOSSIP_CLOCK_DISPARITY
    )
    previous_slot = saturating_sub(
        compute_slot_at_time_ms(
            store.genesis_time_ms,
            max(
                store.genesis_time_ms,
                saturating_sub(current_time_ms, MAXIMUM_GOSSIP_CLOCK_DISPARITY),
            ),
        ),
        1,
    )
    seen.head_vote_validator_slots = {
        key: roots
        for key, roots in seen.head_vote_validator_slots.items()
        if previous_slot <= key[0] <= current_slot
    }
    # [IGNORE] Only current and previous slot votes are forwarded
    if not previous_slot <= data.slot <= current_slot:
        raise GossipIgnore("head vote is not for the current or previous slot")

    # [IGNORE] The block being voted for has been seen (via gossip or non-gossip sources)
    # (MAY be queued until block is retrieved)
    block_root = data.beacon_block_root
    if block_root not in store.blocks:
        raise GossipIgnore("block being voted for has not been seen")

    # [REJECT] The block being voted for passes validation
    if block_root not in store.block_states:
        raise GossipReject("block being voted for failed validation")

    # [REJECT] The block being voted for is not from a later slot than the head vote
    if store.blocks[block_root].slot > data.slot:
        raise GossipReject("block being voted for is from a later slot")

    # [IGNORE] The finalized block is an ancestor of the block being voted for
    finalized_root = store.finalized_checkpoint.root
    if finalized_root != Root() and not is_ancestor_root(store, block_root, finalized_root):
        raise GossipIgnore("finalized block is not an ancestor of the block being voted for")

    # The payload status is consistent with the block being voted for
    verify_head_vote_payload_status(store, data, block_payload_statuses)

    state = get_block_state(store, block_root)
    # [REJECT] The validator index exists in the voted head's registry
    if validator_index >= len(state.validators):
        raise GossipReject("head vote validator index out of range")

    # [IGNORE] Forward at most two distinct vote data roots per signing key and slot
    head_vote_key = (data.slot, state.validators[validator_index].pubkey)
    data_root = hash_tree_root(data)
    roots = seen.head_vote_validator_slots.get(head_vote_key, set())
    if data_root in roots or len(roots) >= 2:
        raise GossipIgnore("duplicate head vote or two-vote limit reached")

    # [REJECT] The vote has a valid opening on the voted head
    if not is_valid_head_vote_opening(state, head_vote_message):
        raise GossipReject("invalid head vote opening")

    # [IGNORE] The opening wins in the local current or previous dynasty
    vote = get_ac_vote(state, head_vote_message)
    if not has_ac_admission_ticket(get_ac_tally_state(store), vote):
        raise GossipIgnore("no head vote ticket in the local admission window")

    # [REJECT] The vote has a valid signature on the voted head
    if not is_valid_head_vote_signature(state, head_vote_message):
        raise GossipReject("invalid head vote signature")

    # Mark this head vote as seen
    if head_vote_key not in seen.head_vote_validator_slots:
        seen.head_vote_validator_slots[head_vote_key] = set()
    seen.head_vote_validator_slots[head_vote_key].add(data_root)
```

##### New `head_vote_aggregate`

*TODO*: Specify this topic, which propagates aggregated head votes, together
with aggregator selection in the honest validator guide.

*TODO*: Specify the message of this topic. A head vote in a block carries no
signature, so an aggregate on the wire must carry a STARK `proof` of the
signatures of its voters, which the proposer merges into the block's `proof`.

##### New `attestation_aggregate`

An aggregate can still be relayed after the height advances or a checkpoint
finalizes if a vote can earn an outstanding reward or record activity for its
assigned target under `process_attestation`. If an omitted vote is held as a
`SingleAttestation`, it can be relayed here in a one-signer aggregate using the
original committee epoch. The usual validation rules still apply on the
attestation subnet.

*TODO*: Specify this topic, which propagates aggregated FG attestations.

*TODO*: Specify the message of this topic. An attestation carries no signature,
so an aggregate on the wire must carry a STARK `proof` of the signatures of its
attesters, which the proposer merges into the block's `proof`.

##### Modified `proposer_slashing`

```python
def validate_proposer_slashing_gossip(
    seen: Seen,
    store: Store,
    proposer_slashing: ProposerSlashing,
) -> None:
    """
    Validate a ProposerSlashing for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    header_1 = proposer_slashing.signed_header_1.message
    header_2 = proposer_slashing.signed_header_2.message
    proposer_index = header_1.proposer_index

    # [IGNORE] The proposer slashing is the first valid proposer slashing received for this proposer
    if proposer_index in seen.proposer_slashing_indices:
        raise GossipIgnore("already seen proposer slashing for this proposer")

    # [REJECT] The header slots match
    if header_1.slot != header_2.slot:
        raise GossipReject("header slots do not match")

    # [REJECT] The header proposer indices match
    if header_1.proposer_index != header_2.proposer_index:
        raise GossipReject("header proposer indices do not match")

    # [REJECT] The headers are different
    if header_1 == header_2:
        raise GossipReject("headers are not different")

    # [Modified in EIP8453]
    state = get_block_state(store, get_head(store).root)

    # [REJECT] The proposer index is a valid validator index
    if proposer_index >= len(state.validators):
        raise GossipReject("proposer index out of range")

    # [REJECT] The proposer is slashable
    proposer = state.validators[proposer_index]
    if not is_slashable_validator(proposer, get_current_epoch(state)):
        raise GossipReject("proposer is not slashable")

    # [REJECT] The signatures are valid
    for signed_header in (proposer_slashing.signed_header_1, proposer_slashing.signed_header_2):
        domain = get_domain(
            state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(signed_header.message.slot)
        )
        signing_root = compute_signing_root(signed_header.message, domain)
        leaf_index = compute_xmss_leaf_index(
            signed_header.message.slot, LEAF_OFFSET_BEACON_PROPOSER
        )
        if not xmss_verify(proposer.pubkey, leaf_index, signing_root, signed_header.signature):
            raise GossipReject("invalid proposer slashing signature")

    # Mark this proposer slashing as seen
    seen.proposer_slashing_indices.add(proposer_index)
```

##### Modified `payload_attestation_message`

```python
def validate_payload_attestation_message_gossip(
    seen: Seen,
    store: Store,
    payload_attestation_message: PayloadAttestationMessage,
    current_time_ms: Uint64,
) -> None:
    """
    Validate a PayloadAttestationMessage for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    data = payload_attestation_message.data
    validator_index = payload_attestation_message.validator_index

    # [REJECT] The payload attestation's slot is at or after the Gloas fork
    if compute_epoch_at_slot(data.slot) < GLOAS_FORK_EPOCH:
        raise GossipReject("payload attestation's slot is pre-gloas")

    # [IGNORE] This is the first valid payload attestation from this validator index
    payload_attestation_key = (data.slot, validator_index)
    if payload_attestation_key in seen.payload_attestation_validators:
        raise GossipIgnore("already seen payload attestation from this validator")

    # [IGNORE] The payload attestation's slot is for the current slot
    if not is_current_slot(store, data.slot, current_time_ms):
        raise GossipIgnore("payload attestation is not for the current slot")

    # [IGNORE] The payload attestation's block has been seen (via gossip or non-gossip sources)
    # (MAY be queued until block is retrieved)
    if data.beacon_block_root not in store.blocks:
        raise GossipIgnore("payload attestation's block has not been seen")

    # [REJECT] The payload attestation's block passes validation
    if data.beacon_block_root not in store.block_states:
        raise GossipReject("payload attestation's block failed validation")

    # [IGNORE] The payload attestation's block is at the assigned slot
    if store.blocks[data.beacon_block_root].slot != data.slot:
        raise GossipIgnore("payload attestation's block is not at the assigned slot")

    # [Modified in EIP8453]
    state = get_block_state(store, get_head(store).root)

    # [REJECT] The validator index is valid
    if validator_index >= len(state.validators):
        raise GossipReject("validator index out of range")

    # [REJECT] The validator is a member of the payload timeliness committee
    if validator_index not in get_ptc(state, data.slot):
        raise GossipReject("validator is not in the payload timeliness committee")

    # [REJECT] The signature is valid
    validator = state.validators[validator_index]
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(data.slot))
    signing_root = compute_signing_root(data, domain)
    leaf_index = compute_xmss_leaf_index(data.slot, LEAF_OFFSET_PTC_ATTESTER)
    if not xmss_verify(
        validator.pubkey, leaf_index, signing_root, payload_attestation_message.signature
    ):
        raise GossipReject("invalid payload attestation signature")

    # Mark this payload_attestation as seen
    seen.payload_attestation_validators.add(payload_attestation_key)
```

##### Modified `execution_payload_bid`

```python
def validate_execution_payload_bid_gossip(
    seen: Seen,
    store: Store,
    signed_execution_payload_bid: SignedExecutionPayloadBid,
    current_time_ms: Uint64,
) -> None:
    """
    Validate a SignedExecutionPayloadBid for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    bid = signed_execution_payload_bid.message

    # [IGNORE] This is the highest value bid seen for the slot and parent
    best_bid_key = (bid.slot, bid.parent_block_hash, bid.parent_block_root)
    if best_bid_key in seen.best_execution_payload_bid:
        if bid.value <= seen.best_execution_payload_bid[best_bid_key]:
            raise GossipIgnore("bid is not the highest value bid seen for this slot and parent")

    # [IGNORE] The bid's slot is the current slot or the next slot
    if not is_current_or_next_slot(store, bid.slot, current_time_ms):
        raise GossipIgnore("bid's slot is not the current or next slot")

    # [IGNORE] The bid is received after the payload attestation deadline of the previous slot
    previous_slot_time_ms = compute_time_at_slot_ms(store.genesis_time_ms, bid.slot - 1)
    payload_attestation_due_time_ms = previous_slot_time_ms + get_payload_attestation_due_ms()
    if current_time_ms < payload_attestation_due_time_ms:
        raise GossipIgnore("bid is received before the payload attestation deadline")

    # [REJECT] The bid's execution payment is zero
    if bid.execution_payment != 0:
        raise GossipReject("bid's execution payment must be zero")

    # [REJECT] The bid's block hash is not equal to its parent block hash
    if bid.block_hash == bid.parent_block_hash:
        raise GossipReject("bid's block hash equals its parent block hash")

    # [REJECT] The bid's blob KZG commitment count is within the per-epoch limit
    proposal_epoch = compute_epoch_at_slot(bid.slot)
    max_blobs = get_blob_parameters(proposal_epoch).max_blobs_per_block
    if len(bid.blob_kzg_commitments) > max_blobs:
        raise GossipReject("too many blob kzg commitments")

    # [IGNORE] The bid's parent block root is a known beacon block
    # (MAY be queued until parent is retrieved)
    if bid.parent_block_root not in store.blocks:
        raise GossipIgnore("bid's parent block root is not a known beacon block")

    # [REJECT] The bid is for a higher slot than its parent block
    if bid.slot <= store.blocks[bid.parent_block_root].slot:
        raise GossipReject("bid's slot is not higher than its parent's slot")

    # [IGNORE] The bid's parent block has been imported
    # (MAY be queued until parent is imported)
    if bid.parent_block_root not in store.block_states:
        raise GossipIgnore("bid's parent block post-state is unavailable")

    # [Modified in EIP8453]
    state = get_block_state(store, bid.parent_block_root)

    # [IGNORE] The bid's slot is within the parent's proposer lookahead
    if proposal_epoch > get_current_epoch(state) + MIN_SEED_LOOKAHEAD:
        raise GossipIgnore("bid's slot is past the parent's proposer lookahead")

    # [IGNORE] The matching proposer preferences have been seen
    dependent_root = get_shuffling_dependent_root(store, bid.parent_block_root, proposal_epoch)
    prefs_key = (bid.slot, dependent_root)
    if prefs_key not in seen.proposer_preferences:
        raise GossipIgnore("matching proposer preferences have not been seen")

    proposer_preferences = seen.proposer_preferences[prefs_key]

    # [IGNORE] The bid's fee recipient matches the proposer's preference
    if bid.fee_recipient != proposer_preferences.fee_recipient:
        raise GossipIgnore("bid's fee recipient does not match the proposer's preference")

    # [IGNORE] The bid's parent block hash is the hash of a known execution payload
    if bid.parent_block_hash not in seen.execution_payloads:
        raise GossipIgnore("bid's parent block hash is not a known execution payload")

    # [IGNORE] The bid's gas limit is compatible with the proposer's target gas limit
    parent_gas_limit = seen.execution_payloads[bid.parent_block_hash].gas_limit
    if not is_gas_limit_target_compatible(
        parent_gas_limit, bid.gas_limit, proposer_preferences.target_gas_limit
    ):
        raise GossipIgnore("bid's gas limit is not compatible with the proposer's target")

    # [IGNORE] The bid is compatible with the current head branch
    if not is_bid_compatible_with_head(store, bid):
        raise GossipIgnore("bid is not compatible with the current head branch")

    # [REJECT] The bid's previous randao is correct
    if bid.prev_randao != get_randao_mix(state, get_current_epoch(state)):
        raise GossipReject("bid's previous randao is incorrect")

    state = state.copy()
    process_slots(state, bid.slot)

    # [REJECT] The builder index is valid
    if bid.builder_index >= len(state.builders):
        raise GossipReject("builder index out of range")

    builder = state.builders[bid.builder_index]

    # [REJECT] The builder is a payload builder
    if builder.version != PAYLOAD_BUILDER_VERSION:
        raise GossipReject("builder is not a payload builder")

    # [REJECT] The builder is active
    if not is_active_builder(state, bid.builder_index):
        raise GossipReject("builder is not active")

    # [IGNORE] The builder has not reached its bid limit for this slot and parent
    bid_key = (bid.slot, bid.parent_block_hash, bid.parent_block_root, bid.builder_index)
    bid_limit = get_builder_bid_limit(state, bid.builder_index)
    if seen.execution_payload_bid_counts[bid_key] >= bid_limit:
        raise GossipIgnore("builder has reached its bid limit for this slot and parent")

    # [IGNORE] The builder can cover the bid
    if not can_builder_cover_bid(state, bid.builder_index, bid.value):
        raise GossipIgnore("builder cannot cover bid value")

    # [IGNORE] The parent's payload does not try to exit the builder
    if bid.parent_block_hash == state.latest_execution_payload_bid.block_hash:
        envelope = store.payloads[bid.parent_block_root]
        for request in envelope.execution_requests.builder_exits:
            if XMSSPubkey(request.pubkey[16:]) == builder.pubkey:
                if request.source_address == builder.execution_address:
                    raise GossipIgnore("builder may exit")

    # [REJECT] The bid signature is valid
    if not verify_execution_payload_bid_signature(state, signed_execution_payload_bid):
        raise GossipReject("invalid bid signature")

    # Count this bid and update the highest-value bid for this slot/parent
    seen.execution_payload_bid_counts[bid_key] += 1
    seen.best_execution_payload_bid[best_bid_key] = bid.value
```

##### Modified `proposer_preferences`

*Note*: A proposer signs its preferences for a slot at the same leaf, so it must
not sign preferences for the same proposal slot under two different dependent
roots, even though this topic accepts one message per dependent root.

```python
def validate_proposer_preferences_gossip(
    seen: Seen,
    store: Store,
    signed_proposer_preferences: SignedProposerPreferences,
    current_time_ms: Uint64,
) -> None:
    """
    Validate a SignedProposerPreferences for gossip propagation.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    preferences = signed_proposer_preferences.message

    # [IGNORE] These are the first valid preferences seen for this dependent root and slot
    prefs_key = (preferences.proposal_slot, preferences.dependent_root)
    if prefs_key in seen.proposer_preferences:
        raise GossipIgnore("already seen preferences for this dependent root and proposal slot")

    # [IGNORE] The proposal epoch is after the Gloas upgrade
    proposal_epoch = compute_epoch_at_slot(preferences.proposal_slot)
    if proposal_epoch < GLOAS_FORK_EPOCH:
        raise GossipIgnore("proposal epoch is pre-gloas")

    # [IGNORE] The proposal slot has not started yet
    if is_past_slot(store, preferences.proposal_slot, current_time_ms):
        raise GossipIgnore("proposal slot has already started")

    # [IGNORE] The proposer for the proposal slot is known
    lookahead_start_slot = compute_shuffling_lookahead_start_slot(proposal_epoch)
    if is_future_slot(store, lookahead_start_slot, current_time_ms):
        raise GossipIgnore("proposer for the proposal slot is not yet known")

    # [IGNORE] The dependent block has been seen (via gossip or non-gossip sources)
    # (MAY be queued until block is retrieved)
    if preferences.dependent_root not in store.blocks:
        raise GossipIgnore("dependent block has not been seen")

    # [IGNORE] The dependent block passes validation
    if preferences.dependent_root not in store.block_states:
        raise GossipIgnore("dependent block failed validation")

    # [REJECT] The dependent block's slot is not after the shuffling dependent slot
    dependent_slot = compute_shuffling_dependent_slot(proposal_epoch)
    if store.blocks[preferences.dependent_root].slot > dependent_slot:
        raise GossipReject("dependent block is after the shuffling dependent slot")

    # [IGNORE] The dependent block is a possible dependent block for the proposer lookahead
    if not is_valid_dependent_root(store, preferences.dependent_root, dependent_slot):
        raise GossipIgnore("dependent block is not a possible dependent block")

    # [Modified in EIP8453]
    state = get_block_state(store, preferences.dependent_root).copy()
    if state.slot < lookahead_start_slot:
        process_slots(state, lookahead_start_slot)

    # [REJECT] The validator is the proposer for the given slot in the proposer lookahead
    lookahead_index = preferences.proposal_slot - lookahead_start_slot
    if state.proposer_lookahead[lookahead_index] != preferences.validator_index:
        raise GossipReject("validator is not the proposer for the given slot")

    # [REJECT] The signature is valid
    validator = state.validators[preferences.validator_index]
    domain = compute_domain(
        DOMAIN_PROPOSER_PREFERENCES,
        compute_fork_version(proposal_epoch),
        state.genesis_validators_root,
    )
    signing_root = compute_signing_root(preferences, domain)
    leaf_index = compute_xmss_leaf_index(
        preferences.proposal_slot, LEAF_OFFSET_PROPOSER_PREFERENCES
    )
    if not xmss_verify(
        validator.pubkey, leaf_index, signing_root, signed_proposer_preferences.signature
    ):
        raise GossipReject("invalid proposer preferences signature")

    # Mark these preferences as seen
    seen.proposer_preferences[prefs_key] = preferences
```

#### Attestation subnets

##### Deprecated `beacon_attestation_{subnet_id}`

`beacon_attestation_{subnet_id}` is deprecated.

##### New `attestation_{subnet_id}`

The `attestation_{subnet_id}` topics, where each committee index maps to some
`subnet_id`, are used to propagate FG attestations as `SingleAttestation`. FG
attestations carry neither a slot nor a block root. Each validator may propagate
one attestation per round, in the slot of its attestation committee. Only
attestations for the current target of the head state, and attestations for its
previous target whose finality pair names a pending justification of the head
state, are propagated, as only those can be included with an effect. An
attestation for the previous target uses its own seen key, one per validator and
previous target, so it does not take the round of the validator's attestation
for the current target.

There are `ATTESTATION_SUBNET_COUNT_PQ` attestation subnets. `Attnets` keeps its
length of `ATTESTATION_SUBNET_COUNT` bits, so `MetaData` and the `attnets` ENR
entry are unchanged, and only the bits of the `ATTESTATION_SUBNET_COUNT_PQ`
subnets may be set.

```python
def validate_attestation_gossip(
    seen: Seen,
    store: Store,
    attestation: SingleAttestation,
    current_time_ms: Uint64,
    subnet_id: SubnetID,
) -> None:
    """
    Validate a SingleAttestation for gossip propagation on a subnet.
    Raises GossipIgnore or GossipReject on validation failure.
    """
    data = attestation.data
    committee_index = attestation.committee_index
    attester_index = attestation.attester_index

    # [REJECT] The committee index is within the expected range
    if committee_index >= ATTESTATION_COMMITTEES_PER_ROUND:
        raise GossipReject("committee index out of range")

    # [REJECT] The attestation is for the correct subnet
    if compute_subnet_for_attestation(committee_index) != subnet_id:
        raise GossipReject("attestation is for wrong subnet")

    slot = get_latest_attestation_committee_slot(store, committee_index, current_time_ms)

    # [IGNORE] A slot of the attestation committee has started
    if slot is None:
        raise GossipIgnore("no slot of the attestation committee has started")

    # [REJECT] The attestation data is well formed
    if not is_well_formed_attestation_data(data):
        raise GossipReject("attestation data is not well formed")

    # [REJECT] The target block, if it has been validated, opened the target height
    # (the target of height 1 is set by the upgrade to EIP-8453, and only blocks
    # at or after the fork open later heights)
    if data.target.height > Height(1) and data.target.root in store.block_states:
        target_state = store.block_states[data.target.root]
        if (
            isinstance(target_state, pq.BeaconState)
            or target_state.target_checkpoint.root != Root()
            or target_state.target_checkpoint.height != data.target.height
        ):
            raise GossipReject("target block did not open the target height")

    head = get_head(store)
    state = get_block_state(store, head.root)
    target = state.target_checkpoint.copy()
    if target.root == Root():
        # The head block is the target of the head state's height
        target.root = head.root

    # [IGNORE] The attestation is for the current or the previous target of the
    # head state (MAY be queued until the target block is retrieved)
    if data.target != target and not is_previous_target_attestation_data(state, data):
        raise GossipIgnore("attestation is not for the current or previous target")

    if data.target == target:
        # [IGNORE] No other valid attestation for the current target seen for
        # this round and validator
        seen_key = (compute_round_at_slot(slot), attester_index)
        if seen_key in seen.attestation_validator_rounds:
            raise GossipIgnore("already seen attestation for this round and validator")
        # [New in EIP8453]
        # [IGNORE] The attestation is signed at the leaf of the round of its
        # committee's slot
        if attestation.round != compute_round_at_slot(slot):
            raise GossipIgnore("attestation round is not the round of its committee's slot")
    else:
        # [IGNORE] The finality pair of an attestation for the previous target
        # names a pending justification of the head state
        if not any(pending.checkpoint == data.finality for pending in state.pending_finality):
            raise GossipIgnore("previous-target attestation has no pending finality pair")
        # [IGNORE] No other valid attestation for the previous target seen for
        # this validator; it never takes the round of an attestation for the
        # current target
        previous_key = (attester_index, data.target.root)
        if previous_key in seen.attestation_validator_previous_targets:
            raise GossipIgnore("already seen previous-target attestation for this validator")
        # [New in EIP8453]
        # [IGNORE] The attestation, cast in an earlier slot, is not signed at
        # the leaf of a later round
        if attestation.round > compute_round_at_slot(slot):
            raise GossipIgnore("attestation round is after the round of its committee's slot")

    # [REJECT] The attester is a member of the committee
    # (the head state descends from the target, so it has the committees and
    # signature domain of the target's epoch)
    epoch = get_attestation_epoch(state, data)
    committee = get_attestation_committee(state, epoch, committee_index)
    if attester_index not in committee:
        raise GossipReject("attester is not a member of the committee")

    # [IGNORE] The attester is active
    if not is_active_validator(state.validators[attester_index], get_current_epoch(state)):
        raise GossipIgnore("attester is not active")

    # [REJECT] The attestation signature is valid
    attester = state.validators[attester_index]
    domain = get_domain(state, DOMAIN_FINALITY_ATTESTER, epoch)
    signing_root = compute_signing_root(data, domain)
    leaf_index = compute_xmss_attestation_leaf_index(attestation.round)
    if not xmss_verify(attester.pubkey, leaf_index, signing_root, attestation.signature):
        raise GossipReject("invalid attestation signature")

    # Mark this attestation as seen
    if data.target == target:
        seen.attestation_validator_rounds.add(seen_key)
    else:
        seen.attestation_validator_previous_targets.add(previous_key)
```

## The Req/Resp domain

### Messages

#### Status v3

**Protocol ID:** `/eth2/beacon_chain/req/status/3/`

*[New in EIP8453]*

Request, Response Content:

```
(
  fork_digest: ForkDigest
  finalized_root: Root
  # [Modified in EIP8453]
  finalized_slot: Slot
  head_root: Root
  head_slot: Slot
  earliest_available_slot: Slot
)
```

The finality gadget finalizes blocks at heights, so the finalized block need not
be the first block of an epoch. `finalized_slot` replaces `finalized_epoch` so
that peers can compare finalized blocks directly.

As seen by the client at the time of sending the message:

- `finalized_root`: `state.finalized_checkpoint.root`, where `state` is the
  post-state of the node's head.
- `finalized_slot`: `state.finalized_slot`.

The remaining fields are unchanged from Status v2. The disconnect conditions of
Status v1 apply, with a peer's finalized block checked against the latest block
at or before `finalized_slot` in the client's chain.

Once the handshake completes, the client with the lower `finalized_slot` or
`head_slot` (if the clients have equal `finalized_slot`s) SHOULD request beacon
blocks from its counterparty via the `BeaconBlocksByRange` request.

#### BeaconBlocksByRange v2

**Protocol ID:** `/eth2/beacon_chain/req/beacon_blocks_by_range/2/`

The EIP8453 fork digest selects `eip8453.SignedBeaconBlock` in the response
context.

<!-- eth_consensus_specs: skip -->

| `fork_version`           | Chunk SSZ type                |
| ------------------------ | ----------------------------- |
| `GENESIS_FORK_VERSION`   | `phase0.SignedBeaconBlock`    |
| `ALTAIR_FORK_VERSION`    | `altair.SignedBeaconBlock`    |
| `BELLATRIX_FORK_VERSION` | `bellatrix.SignedBeaconBlock` |
| `CAPELLA_FORK_VERSION`   | `capella.SignedBeaconBlock`   |
| `DENEB_FORK_VERSION`     | `deneb.SignedBeaconBlock`     |
| `ELECTRA_FORK_VERSION`   | `electra.SignedBeaconBlock`   |
| `FULU_FORK_VERSION`      | `fulu.SignedBeaconBlock`      |
| `GLOAS_FORK_VERSION`     | `gloas.SignedBeaconBlock`     |
| `HEZE_FORK_VERSION`      | `heze.SignedBeaconBlock`      |
| `EIP8483_FORK_VERSION`   | `eip8483.SignedBeaconBlock`   |
| `PQ_FORK_VERSION`        | `pq.SignedBeaconBlock`        |
| `EIP8453_FORK_VERSION`   | `eip8453.SignedBeaconBlock`   |

#### BeaconBlocksByRoot v2

**Protocol ID:** `/eth2/beacon_chain/req/beacon_blocks_by_root/2/`

The EIP8453 fork digest selects `eip8453.SignedBeaconBlock` in the response
context.

<!-- eth_consensus_specs: skip -->

| `fork_version`           | Chunk SSZ type                |
| ------------------------ | ----------------------------- |
| `GENESIS_FORK_VERSION`   | `phase0.SignedBeaconBlock`    |
| `ALTAIR_FORK_VERSION`    | `altair.SignedBeaconBlock`    |
| `BELLATRIX_FORK_VERSION` | `bellatrix.SignedBeaconBlock` |
| `CAPELLA_FORK_VERSION`   | `capella.SignedBeaconBlock`   |
| `DENEB_FORK_VERSION`     | `deneb.SignedBeaconBlock`     |
| `ELECTRA_FORK_VERSION`   | `electra.SignedBeaconBlock`   |
| `FULU_FORK_VERSION`      | `fulu.SignedBeaconBlock`      |
| `GLOAS_FORK_VERSION`     | `gloas.SignedBeaconBlock`     |
| `HEZE_FORK_VERSION`      | `heze.SignedBeaconBlock`      |
| `EIP8483_FORK_VERSION`   | `eip8483.SignedBeaconBlock`   |
| `PQ_FORK_VERSION`        | `pq.SignedBeaconBlock`        |
| `EIP8453_FORK_VERSION`   | `eip8453.SignedBeaconBlock`   |

#### BeaconBlocksByHead v1

**Protocol ID:** `/eth2/beacon_chain/req/beacon_blocks_by_head/1/`

The EIP8453 fork digest selects `eip8453.SignedBeaconBlock` in the response
context.

<!-- eth_consensus_specs: skip -->

| `fork_version`           | Chunk SSZ type                |
| ------------------------ | ----------------------------- |
| `GENESIS_FORK_VERSION`   | `phase0.SignedBeaconBlock`    |
| `ALTAIR_FORK_VERSION`    | `altair.SignedBeaconBlock`    |
| `BELLATRIX_FORK_VERSION` | `bellatrix.SignedBeaconBlock` |
| `CAPELLA_FORK_VERSION`   | `capella.SignedBeaconBlock`   |
| `DENEB_FORK_VERSION`     | `deneb.SignedBeaconBlock`     |
| `ELECTRA_FORK_VERSION`   | `electra.SignedBeaconBlock`   |
| `FULU_FORK_VERSION`      | `fulu.SignedBeaconBlock`      |
| `GLOAS_FORK_VERSION`     | `gloas.SignedBeaconBlock`     |
| `HEZE_FORK_VERSION`      | `heze.SignedBeaconBlock`      |
| `EIP8483_FORK_VERSION`   | `eip8483.SignedBeaconBlock`   |
| `PQ_FORK_VERSION`        | `pq.SignedBeaconBlock`        |
| `EIP8453_FORK_VERSION`   | `eip8453.SignedBeaconBlock`   |
