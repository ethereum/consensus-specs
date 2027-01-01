# EIP-8576 Light Client -- Sync Protocol

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [`AttestingSetBranch`](#attestingsetbranch)
  - [`RandaoMixBranch`](#randaomixbranch)
  - [`ExecutionBlockHashBranch`](#executionblockhashbranch)
  - [`FinalizedRootBranch`](#finalizedrootbranch)
  - [`CoreParticipation`](#coreparticipation)
  - [`HeadChain`](#headchain)
  - [`CoreAttestations`](#coreattestations)
  - [`EpochProofData`](#epochproofdata)
- [Constants](#constants)
  - [Generalized indices](#generalized-indices)
  - [Misc](#misc)
- [Containers](#containers)
  - [`LightClientCoreHeader`](#lightclientcoreheader)
  - [`CompactCoreAttestation`](#compactcoreattestation)
  - [`AttestingSetSummary`](#attestingsetsummary)
  - [`CoreSnapshot`](#coresnapshot)
  - [`LightClientCoreBootstrap`](#lightclientcorebootstrap)
  - [`LightClientHeadConfirmation`](#lightclientheadconfirmation)
  - [`CoreDelta`](#coredelta)
  - [`LightClientCoreUpdate`](#lightclientcoreupdate)
  - [`EpochProofPublicInputs`](#epochproofpublicinputs)
  - [`LightClientEpochProof`](#lightclientepochproof)
  - [`LightClientCoreStore`](#lightclientcorestore)
- [Helpers](#helpers)
  - [`get_attesting_set_gindex`](#get_attesting_set_gindex)
  - [`get_randao_mix_gindex`](#get_randao_mix_gindex)
  - [`compute_attesting_set_root`](#compute_attesting_set_root)
  - [`compute_attester_seed`](#compute_attester_seed)
  - [`get_slot_core_positions`](#get_slot_core_positions)
  - [`is_valid_light_client_core_header`](#is_valid_light_client_core_header)
  - [`is_valid_core_snapshot`](#is_valid_core_snapshot)
  - [`apply_core_delta`](#apply_core_delta)
  - [`has_finalized_header`](#has_finalized_header)
  - [`is_supported_proof_system`](#is_supported_proof_system)
  - [`verify_epoch_proof`](#verify_epoch_proof)
- [Light client initialization](#light-client-initialization)
  - [`initialize_light_client_core_store`](#initialize_light_client_core_store)
- [Light client state updates](#light-client-state-updates)
  - [`validate_head_confirmation`](#validate_head_confirmation)
  - [`process_head_confirmation`](#process_head_confirmation)
  - [`process_core_update`](#process_core_update)
  - [`process_epoch_proof`](#process_epoch_proof)

<!-- mdformat-toc end -->

## Introduction

PQ Orbit
([EIP-8558](https://github.com/ethereum/EIPs/blob/92808c5065daa5690cd46c1e6973bd30e8ae6be2/EIPS/eip-8558.md))
removes the sync committee, and with it the light client protocol of
[Altair](../../../altair/light-client/sync-protocol.md). This document specifies
its replacement. A light client holds the core of the current epoch, as the
beacon state commits to it in `AttestingSet.core_root`: every core member with
its validator index, XMSS public key, effective balance and slashed status. It
confirms a head by checking the XMSS signatures of the core members on duty in
one slot against that set, and it moves to the next epoch's core with a Merkle
branch from a confirmed state and a delta between the two member lists. A head
or a core reached this way is confirmed, not justified. The state of a confirmed
header records the finalized checkpoint the chain computed, and a set update
proves it with a branch, as the Altair protocol does: the light client then
holds a finalized header with the assurance of the confirmation that led to it,
not with a verification of the target votes. Verified justification and
finalization reach a light client only through an epoch proof, an optional
extension whose statement and public inputs this document fixes while the proof
systems that produce it are not.

The protocol is designed so that a full node can serve it from the data it
already holds, the single attestations of the attestation subnet and the beacon
states, with no new duty for validators and no new key set.

## Types

### `AttestingSetBranch`

```python
class AttestingSetBranch(Vector[Bytes32]):
    """
    A Merkle branch proving one of the ``attesting_sets`` within
    ``BeaconState``.
    """

    LENGTH = floorlog2(ATTESTING_SET_GINDEX_IZAR)
```

### `RandaoMixBranch`

```python
class RandaoMixBranch(Vector[Bytes32]):
    """
    A Merkle branch proving one of the ``randao_mixes`` within ``BeaconState``.
    """

    LENGTH = floorlog2(RANDAO_MIXES_GINDEX_IZAR) + floorlog2(EPOCHS_PER_HISTORICAL_VECTOR)
```

### `ExecutionBlockHashBranch`

```python
class ExecutionBlockHashBranch(Vector[Bytes32]):
    """
    A Merkle branch proving the ``parent_block_hash`` of the payload bid within
    ``BeaconBlockBody``.
    """

    LENGTH = floorlog2(EXECUTION_BLOCK_HASH_GINDEX_IZAR)
```

### `FinalizedRootBranch`

```python
class FinalizedRootBranch(Vector[Bytes32]):
    """
    A Merkle branch proving ``finalized_checkpoint.root`` within ``BeaconState``.
    """

    LENGTH = floorlog2(FINALIZED_ROOT_GINDEX_IZAR)
```

### `CoreParticipation`

```python
class CoreParticipation(BitList):
    """
    One bit per core member, in the order of ``CoreMembers``: the members whose
    signatures a ``CompactCoreAttestation`` carries.
    """

    LIMIT = ATTESTING_SET_LIMIT
```

### `HeadChain`

```python
class HeadChain(List[BeaconBlockHeader]):
    """
    The headers between a confirmed block and the block its votes name, oldest
    first, each the parent of the next.
    """

    LIMIT = MAX_HEAD_CHAIN
```

### `CoreAttestations`

```python
class CoreAttestations(List[CompactCoreAttestation]):
    """
    The attestation groups of one head confirmation, one per distinct
    ``AttestationData``.
    """

    LIMIT = MAX_CONFIRMATION_GROUPS
```

### `EpochProofData`

```python
class EpochProofData(ByteList):
    """
    The opaque bytes of an epoch proof, in the format of its proof system.
    """

    LIMIT = MAX_EPOCH_PROOF_SIZE
```

## Constants

### Generalized indices

| Name                               | Value                                                                                                              |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `ATTESTING_SET_GINDEX_IZAR`        | `get_generalized_index(BeaconState, "attesting_sets", 0)` (= 11,884)                                               |
| `RANDAO_MIXES_GINDEX_IZAR`         | `get_generalized_index(BeaconState, "randao_mixes")` (= 360)                                                       |
| `EXECUTION_BLOCK_HASH_GINDEX_IZAR` | `get_generalized_index(BeaconBlockBody, "signed_execution_payload_bid", "message", "parent_block_hash")` (= 2,856) |
| `FINALIZED_ROOT_GINDEX_IZAR`       | `get_generalized_index(BeaconState, "finalized_checkpoint", "root")` (= 735)                                       |

*Note*: The branches to the three attesting sets have the same length, and so
have those to the randao mixes; `get_attesting_set_gindex` and
`get_randao_mix_gindex` give their generalized indices. Izar deprecates the
light client header of Gloas with the sync committee, so this document defines
`LightClientCoreHeader` with the same fields; its execution branch proves the
same field of the payload bid.

### Misc

| Name                            | Value                         |
| ------------------------------- | ----------------------------- |
| `HEAD_CONFIRMATION_NUMERATOR`   | `Uint64(2)`                   |
| `HEAD_CONFIRMATION_DENOMINATOR` | `Uint64(3)`                   |
| `MAX_CONFIRMATION_GROUPS`       | `Uint64(2**2)` (= 4)          |
| `MAX_HEAD_CHAIN`                | `Uint64(2**3)` (= 8)          |
| `MAX_EPOCH_PROOF_SIZE`          | `Uint64(2**21)` (= 2,097,152) |

## Containers

### `LightClientCoreHeader`

*Note*: `execution_block_hash` is the `parent_block_hash` of the block's payload
bid: the execution block that the attesters of the block's slot have verified,
as in the Gloas light client.

```python
class LightClientCoreHeader(Container):
    beacon: BeaconBlockHeader
    execution_block_hash: Hash32
    execution_branch: ExecutionBlockHashBranch
```

### `CompactCoreAttestation`

*Note*: The votes of core members for one `AttestationData`. `participation`
marks positions in the `CoreMembers` of the core the votes are weighed with, and
`signatures` holds one XMSS signature per set bit, in position order.

```python
class CompactCoreAttestation(Container):
    data: AttestationData
    participation: CoreParticipation
    signatures: XMSSSignatures
```

### `AttestingSetSummary`

*Note*: The fields of an `AttestingSet` that a light client reads, with the core
list replaced by its hash tree root: the core indices are those of the core
members, while the orbit indices are needed to recompute the committees of a
slot, which `get_beacon_committee` draws from core and orbit together.
`compute_attesting_set_root` gives the root of the `AttestingSet` a summary
stands for, so one branch proves it. The summary saves the core list, about 57
KB, in every bootstrap and set update.

```python
class AttestingSetSummary(Container):
    epoch: Epoch
    core_list_root: Root
    orbit: AttestingSetIndices
    orbit_candidate_count: Uint64
    core_root: Root
```

### `CoreSnapshot`

*Note*: The attesting set of one epoch, as its summary, with its core members
and the randao mix that seeds its committees, each proven against the state root
of a block whose state holds them. `hash_tree_root(core_members)` is
`attesting_set.core_root`.

```python
class CoreSnapshot(Container):
    attesting_set: AttestingSetSummary
    attesting_set_branch: AttestingSetBranch
    core_members: CoreMembers
    randao_mix: Bytes32
    randao_mix_branch: RandaoMixBranch
```

### `LightClientCoreBootstrap`

*Note*: `snapshot` is the attesting set of the epoch of `header.beacon.slot`,
proven under `header.beacon.state_root`.

```python
class LightClientCoreBootstrap(Container):
    header: LightClientCoreHeader
    snapshot: CoreSnapshot
```

### `LightClientHeadConfirmation`

*Note*: `attested_header` is the block being confirmed. The votes name that
block or a descendant: `head_chain` holds the headers from the child of
`attested_header` to the voted block, oldest first, and is empty when the votes
name `attested_header` itself. `core_root` names the core the votes are weighed
with, and all `attestations` carry the same slot.

```python
class LightClientHeadConfirmation(Container):
    attested_header: LightClientCoreHeader
    head_chain: HeadChain
    core_root: Root
    attestations: CoreAttestations
```

### `CoreDelta`

*Note*: The change from the `CoreMembers` with root `base_root` to the next:
`removed` holds the validator indices of members that leave, `upserted` the
members that join and the members whose key, effective balance or slashed status
changes.

```python
class CoreDelta(Container):
    base_root: Root
    removed: AttestingSetIndices
    upserted: CoreMembers
```

### `LightClientCoreUpdate`

*Note*: `confirmation.attested_header` is a block of epoch `e`, confirmed by
`confirmation` under the core of `e`. Its state holds the attesting set of
`e + 1` and the randao mix that seeds the committees of `e + 1`, proven here,
and `delta` leads from the core members of `e` to those of `e + 1`.
`finalized_header` is the block of the finalized checkpoint recorded in that
state, proven by `finality_branch`; both are empty when the update carries no
finality, and `finalized_header` alone is empty while the recorded root is the
zero root of genesis.

```python
class LightClientCoreUpdate(Container):
    confirmation: LightClientHeadConfirmation
    attesting_set: AttestingSetSummary
    attesting_set_branch: AttestingSetBranch
    randao_mix: Bytes32
    randao_mix_branch: RandaoMixBranch
    delta: CoreDelta
    finalized_header: LightClientCoreHeader
    finality_branch: FinalizedRootBranch
```

### `EpochProofPublicInputs`

*Note*: The public inputs of an epoch proof. `origin` and `origin_core_root`
name the checkpoint the proof starts from and the core root of its epoch.
`justified` is the last checkpoint the proof justifies, `justified_state_root`
the state root of its block, `core_root` the `core_root` of `justified.epoch` in
that state, and `finalized` the latest checkpoint finalized along the way.

```python
class EpochProofPublicInputs(Container):
    origin: Checkpoint
    origin_core_root: Root
    justified: Checkpoint
    justified_state_root: Root
    core_root: Root
    finalized: Checkpoint
```

### `LightClientEpochProof`

*Note*: `proof_system` is a registered identifier and `program_hash` identifies
the program the proof system verified. The registry is empty in this version of
the specification.

```python
class LightClientEpochProof(Container):
    public_inputs: EpochProofPublicInputs
    proof_system: Bytes4
    program_hash: Bytes32
    proof: EpochProofData
```

### `LightClientCoreStore`

```python
@dataclass
class LightClientCoreStore:
    # Last header whose state supplied the attesting set
    header: LightClientCoreHeader
    # Attesting set of the epoch the store is in, as its summary; carries core_root
    attesting_set: AttestingSetSummary
    # Members of its core, hash_tree_root == attesting_set.core_root
    core_members: CoreMembers
    # Seed of the attestation committees of attesting_set.epoch
    seed: Bytes32
    # Latest confirmed head
    head: LightClientCoreHeader
    # Block of the finalized checkpoint recorded in the state of an accepted
    # header; the bootstrap header at initialization. Its assurance is that of
    # the confirmations that led to it
    finalized_header: LightClientCoreHeader
    # Only from epoch proofs, which verify the target votes
    justified: Checkpoint | None
    finalized: Checkpoint | None
```

## Helpers

### `get_attesting_set_gindex`

```python
def get_attesting_set_gindex(epoch: Epoch) -> GeneralizedIndex:
    """
    Return the generalized index of the attesting set of ``epoch`` in the
    beacon state.
    """
    return get_generalized_index(BeaconState, "attesting_sets", epoch % ATTESTING_SET_EPOCHS)
```

### `get_randao_mix_gindex`

```python
def get_randao_mix_gindex(epoch: Epoch) -> GeneralizedIndex:
    """
    Return the generalized index of the randao mix that seeds the committees of
    ``epoch``, the mix that ``get_seed`` reads.
    """
    index = (
        epoch + EPOCHS_PER_HISTORICAL_VECTOR - MIN_SEED_LOOKAHEAD - 1
    ) % EPOCHS_PER_HISTORICAL_VECTOR
    return get_generalized_index(BeaconState, "randao_mixes", index)
```

### `compute_attesting_set_root`

*Note*: `AttestingSet` has five fields, so its hash tree root is the Merkle root
of their roots padded to eight leaves. A change to the fields of `AttestingSet`
changes this function.

```python
def compute_attesting_set_root(summary: AttestingSetSummary) -> Root:
    """
    Return the hash tree root of the ``AttestingSet`` that ``summary`` stands
    for.
    """
    leaves = [
        hash_tree_root(summary.epoch),
        summary.core_list_root,
        hash_tree_root(summary.orbit),
        hash_tree_root(summary.orbit_candidate_count),
        summary.core_root,
        Bytes32(),
        Bytes32(),
        Bytes32(),
    ]
    while len(leaves) > 1:
        leaves = [sha256(leaves[i] + leaves[i + 1]) for i in range(0, len(leaves), 2)]
    return Root(leaves[0])
```

### `compute_attester_seed`

```python
def compute_attester_seed(epoch: Epoch, randao_mix: Bytes32) -> Bytes32:
    """
    Return the seed of the attestation committees of ``epoch``, as ``get_seed``
    computes it from ``randao_mix``.
    """
    return sha256(DOMAIN_BEACON_ATTESTER + uint_to_bytes(epoch) + randao_mix)
```

### `get_slot_core_positions`

```python
def get_slot_core_positions(store: LightClientCoreStore, slot: Slot) -> Sequence[Uint64]:
    """
    Return the positions in ``store.core_members`` of the core members on duty
    in ``slot``, computed as ``get_beacon_committee`` does over the attesting
    set of the store.
    """
    core_indices = [member.validator_index for member in store.core_members]
    indices = sorted(core_indices + list(store.attesting_set.orbit))
    committees_per_slot = max(
        Uint64(1),
        min(
            MAX_COMMITTEES_PER_SLOT,
            Uint64(len(indices)) // Uint64(SLOTS_PER_EPOCH) // TARGET_COMMITTEE_SIZE,
        ),
    )
    on_duty = set()
    for committee_index in range(committees_per_slot):
        on_duty |= set(
            compute_committee(
                indices=indices,
                seed=store.seed,
                index=Uint64(slot % SLOTS_PER_EPOCH) * committees_per_slot
                + Uint64(committee_index),
                count=committees_per_slot * Uint64(SLOTS_PER_EPOCH),
            )
        )
    return [
        Uint64(position)
        for position, member in enumerate(store.core_members)
        if member.validator_index in on_duty
    ]
```

### `is_valid_light_client_core_header`

```python
def is_valid_light_client_core_header(header: LightClientCoreHeader) -> bool:
    """
    Return whether ``header.execution_block_hash`` is the ``parent_block_hash``
    of the payload bid of ``header.beacon``.
    """
    return is_valid_merkle_branch(
        leaf=Bytes32(header.execution_block_hash),
        branch=header.execution_branch,
        depth=floorlog2(EXECUTION_BLOCK_HASH_GINDEX_IZAR),
        index=get_subtree_index(EXECUTION_BLOCK_HASH_GINDEX_IZAR),
        root=header.beacon.body_root,
    )
```

### `is_valid_core_snapshot`

```python
def is_valid_core_snapshot(snapshot: CoreSnapshot, state_root: Root) -> bool:
    """
    Return whether ``snapshot`` holds the attesting set of its epoch and the
    randao mix that seeds its committees under ``state_root``, and the members
    the set commits to.
    """
    epoch = snapshot.attesting_set.epoch
    gindex = get_attesting_set_gindex(epoch)
    if not is_valid_merkle_branch(
        leaf=compute_attesting_set_root(snapshot.attesting_set),
        branch=snapshot.attesting_set_branch,
        depth=floorlog2(gindex),
        index=get_subtree_index(gindex),
        root=state_root,
    ):
        return False
    gindex = get_randao_mix_gindex(epoch)
    if not is_valid_merkle_branch(
        leaf=snapshot.randao_mix,
        branch=snapshot.randao_mix_branch,
        depth=floorlog2(gindex),
        index=get_subtree_index(gindex),
        root=state_root,
    ):
        return False
    return hash_tree_root(snapshot.core_members) == snapshot.attesting_set.core_root
```

### `apply_core_delta`

*Note*: An index that is both removed and upserted, a duplicate index in either
list, or a removed index that is not a member makes the delta invalid. The lists
are bounded only by `ATTESTING_SET_LIMIT`: the core entry churn limits new
members per epoch, not how many effective balances or slashed flags change.

```python
def apply_core_delta(members: CoreMembers, delta: CoreDelta) -> CoreMembers:
    """
    Return ``members`` without those whose index is in ``delta.removed``, with
    those in ``delta.upserted`` inserted or replaced by validator index, sorted
    by validator index.
    """
    removed = set(delta.removed)
    upserted = {member.validator_index: member for member in delta.upserted}
    assert len(removed) == len(delta.removed)
    assert len(upserted) == len(delta.upserted)
    assert removed.isdisjoint(upserted)
    current = {member.validator_index: member for member in members}
    assert removed <= set(current)
    for index in removed:
        del current[index]
    current.update(upserted)
    return CoreMembers(data=[current[index] for index in sorted(current)])
```

### `has_finalized_header`

```python
def has_finalized_header(update: LightClientCoreUpdate) -> bool:
    """
    Return whether ``update`` proves the finalized checkpoint recorded in the
    state of its attested header.
    """
    return update.finality_branch != FinalizedRootBranch()
```

### `is_supported_proof_system`

*Note*: The registry of proof systems is empty in this version, so no epoch
proof verifies. An entry names a `proof_system` identifier, the program hashes
it accepts and the verifier of its proofs.

```python
def is_supported_proof_system(proof_system: Bytes4, program_hash: Bytes32) -> bool:
    """
    Return whether ``proof_system`` with ``program_hash`` is in the registry.
    """
    del proof_system, program_hash  # the registry is empty
    return False
```

### `verify_epoch_proof`

```python
def verify_epoch_proof(proof: LightClientEpochProof) -> bool:
    """
    Return whether ``proof.proof`` is a valid proof of the statement over
    ``proof.public_inputs`` under the verifier of ``proof.proof_system``.
    """
    if not is_supported_proof_system(proof.proof_system, proof.program_hash):
        return False
    return False
```

## Light client initialization

A light client is configured with a trusted block root, as the Altair light
client is, and MUST check that root against `bootstrap.header` before it uses
any field of the bootstrap.

### `initialize_light_client_core_store`

```python
def initialize_light_client_core_store(
    trusted_block_root: Root, bootstrap: LightClientCoreBootstrap
) -> LightClientCoreStore:
    assert is_valid_light_client_core_header(bootstrap.header)
    assert hash_tree_root(bootstrap.header.beacon) == trusted_block_root

    snapshot = bootstrap.snapshot
    assert snapshot.attesting_set.epoch == compute_epoch_at_slot(bootstrap.header.beacon.slot)
    assert is_valid_core_snapshot(snapshot, bootstrap.header.beacon.state_root)

    return LightClientCoreStore(
        header=bootstrap.header,
        attesting_set=snapshot.attesting_set,
        core_members=snapshot.core_members,
        seed=compute_attester_seed(snapshot.attesting_set.epoch, snapshot.randao_mix),
        head=bootstrap.header,
        finalized_header=bootstrap.header,
        justified=None,
        finalized=None,
    )
```

## Light client state updates

### `validate_head_confirmation`

*Note*: Only core members on duty in the slot of the votes count, and the
threshold is relative to their weight, so a confirmation needs
`HEAD_CONFIRMATION_NUMERATOR / HEAD_CONFIRMATION_DENOMINATOR` of a committee
drawn uniformly from the core. Orbit members in the same committees are ignored.
A slashed member stays in the core until its exit epoch: its balance counts in
the weight on duty, but its vote adds no weight, as in justification. A
confirmation without weight confirms nothing. Implementations MAY use a higher
threshold.

```python
def validate_head_confirmation(
    store: LightClientCoreStore,
    confirmation: LightClientHeadConfirmation,
    current_slot: Slot,
    genesis_validators_root: Root,
) -> None:
    assert confirmation.core_root == store.attesting_set.core_root
    assert is_valid_light_client_core_header(confirmation.attested_header)
    assert len(confirmation.attestations) > 0

    # The voted block is the attested block or a descendant linked by parent_root
    voted_root = hash_tree_root(confirmation.attested_header.beacon)
    for header in confirmation.head_chain:
        assert header.parent_root == voted_root
        voted_root = hash_tree_root(header)

    # All votes come from one slot of the stored set's epoch
    slot = confirmation.attestations[0].data.slot
    assert compute_epoch_at_slot(slot) == store.attesting_set.epoch
    # Descendants come in slot order; the vote is cast at or after the last one and not in the future
    slots = [confirmation.attested_header.beacon.slot] + [
        header.slot for header in confirmation.head_chain
    ]
    assert all(slots[i] < slots[i + 1] for i in range(len(slots) - 1))
    assert slots[-1] <= slot <= current_slot

    # Only the core members on duty in the slot count, against their weight
    on_duty = set(get_slot_core_positions(store, slot))
    slot_weight = sum(store.core_members[position].effective_balance for position in on_duty)
    assert slot_weight > 0

    seen = set()
    weight = Gwei(0)
    for attestation in confirmation.attestations:
        data = attestation.data
        assert data.slot == slot
        assert data.beacon_block_root == voted_root
        assert data.target.epoch == store.attesting_set.epoch
        domain = compute_domain(
            DOMAIN_BEACON_ATTESTER, compute_fork_version(data.target.epoch), genesis_validators_root
        )
        signing_root = compute_signing_root(data, domain)
        positions = [
            Uint64(position) for position, bit in enumerate(attestation.participation) if bit
        ]
        assert len(positions) == len(attestation.signatures)
        for position, signature in zip(positions, attestation.signatures, strict=True):
            # on_duty bounds position by the length of core_members
            assert position in on_duty
            assert position not in seen
            member = store.core_members[position]
            assert xmss_verify(member.pubkey, signing_root, signature)
            seen.add(position)
            if not member.slashed:
                weight += member.effective_balance

    assert weight * HEAD_CONFIRMATION_DENOMINATOR >= slot_weight * HEAD_CONFIRMATION_NUMERATOR
```

### `process_head_confirmation`

*Note*: The execution block of a confirmed head is
`attested_header.execution_block_hash`, which the Gloas header proves against
the `parent_block_hash` of the block's payload bid: the payload that the
attesters of the slot have verified. A light client MUST NOT treat the bid's
`block_hash` as confirmed.

```python
def process_head_confirmation(
    store: LightClientCoreStore,
    confirmation: LightClientHeadConfirmation,
    current_slot: Slot,
    genesis_validators_root: Root,
) -> None:
    validate_head_confirmation(store, confirmation, current_slot, genesis_validators_root)
    if confirmation.attested_header.beacon.slot > store.head.beacon.slot:
        store.head = confirmation.attested_header
```

### `process_core_update`

*Note*: The confirmation's `attested_header` is any block of the epoch of the
stored set. A header the store already accepted, the bootstrap header or a
confirmed head, needs no new votes: its state was accepted with it, so the
update MAY carry a confirmation without attestations. This is how a light client
leaves the epoch of its trusted checkpoint without a confirmation of another
block of that epoch. A light client that missed `n` epochs applies `n` updates
in sequence; an epoch proof replaces them by one. An update that carries
finality moves `store.finalized_header` forward; the genesis checkpoint is
recorded as the zero root, so an empty `finalized_header` with a branch proves
that root.

```python
def process_core_update(
    store: LightClientCoreStore,
    update: LightClientCoreUpdate,
    current_slot: Slot,
    genesis_validators_root: Root,
) -> None:
    header = update.confirmation.attested_header
    assert is_valid_light_client_core_header(header)
    assert compute_epoch_at_slot(header.beacon.slot) == store.attesting_set.epoch
    # The state of an accepted header serves the next set without new votes
    if header not in (store.header, store.head):
        validate_head_confirmation(
            store, update.confirmation, current_slot, genesis_validators_root
        )

    # A state of epoch e holds the attesting set of e + 1 and the mix that seeds its committees
    next_epoch = Epoch(store.attesting_set.epoch + 1)
    assert update.attesting_set.epoch == next_epoch
    gindex = get_attesting_set_gindex(next_epoch)
    assert is_valid_merkle_branch(
        leaf=compute_attesting_set_root(update.attesting_set),
        branch=update.attesting_set_branch,
        depth=floorlog2(gindex),
        index=get_subtree_index(gindex),
        root=header.beacon.state_root,
    )
    gindex = get_randao_mix_gindex(next_epoch)
    assert is_valid_merkle_branch(
        leaf=update.randao_mix,
        branch=update.randao_mix_branch,
        depth=floorlog2(gindex),
        index=get_subtree_index(gindex),
        root=header.beacon.state_root,
    )

    assert update.delta.base_root == store.attesting_set.core_root
    core_members = apply_core_delta(store.core_members, update.delta)
    assert hash_tree_root(core_members) == update.attesting_set.core_root

    # The finalized checkpoint recorded in the state, if the update carries it
    if not has_finalized_header(update):
        assert update.finalized_header == LightClientCoreHeader.empty()
    else:
        if update.finalized_header == LightClientCoreHeader.empty():
            finalized_root = Bytes32()
        else:
            assert is_valid_light_client_core_header(update.finalized_header)
            finalized_root = hash_tree_root(update.finalized_header.beacon)
        gindex = FINALIZED_ROOT_GINDEX_IZAR
        assert is_valid_merkle_branch(
            leaf=finalized_root,
            branch=update.finality_branch,
            depth=floorlog2(gindex),
            index=get_subtree_index(gindex),
            root=header.beacon.state_root,
        )

    store.header = header
    store.attesting_set = update.attesting_set
    store.core_members = core_members
    store.seed = compute_attester_seed(next_epoch, update.randao_mix)
    if header.beacon.slot > store.head.beacon.slot:
        store.head = header
    if (
        has_finalized_header(update)
        and update.finalized_header.beacon.slot > store.finalized_header.beacon.slot
    ):
        store.finalized_header = update.finalized_header
```

### `process_epoch_proof`

A `LightClientEpochProof` proves this statement: there is a chain of checkpoints
from `origin` to `justified` in which each checkpoint is justified by core
target votes as EIP-8558 counts them, starting from the core committed in
`origin_core_root`; `justified_state_root` is the state root of the `justified`
block, `core_root` is the `core_root` of `justified.epoch` in that state, and
`finalized` is the latest checkpoint finalized along that chain.

*Note*: The statement counts target votes with the balances committed in each
epoch's `core_root`, while `process_justification_and_finalization` weighs the
live balances of the core. Whether the proof carries the difference, proven
against the justified state, or the statement is defined over the committed
balances with a stated tolerance, is TBD, as is the exact rule set.

*Note*: `justified.root` names a block that can lie in an earlier epoch when the
first slots of `justified.epoch` are empty. Its state still holds the attesting
set of `justified.epoch`, so the snapshot that follows a proof is read at
`justified.epoch`, not at the epoch of the block. A proof whose checkpoints are
older than the stored ones is rejected, and a proof for the same checkpoints
changes nothing.

```python
def process_epoch_proof(
    store: LightClientCoreStore,
    proof: LightClientEpochProof,
    trusted_origin: Checkpoint,
    trusted_origin_core_root: Root,
) -> None:
    inputs = proof.public_inputs
    assert inputs.origin == trusted_origin
    assert inputs.origin_core_root == trusted_origin_core_root
    assert is_supported_proof_system(proof.proof_system, proof.program_hash)
    assert verify_epoch_proof(proof)
    # An older proof never moves the store back
    if store.justified is not None:
        assert inputs.justified.epoch >= store.justified.epoch
    if store.finalized is not None:
        assert inputs.finalized.epoch >= store.finalized.epoch
    store.justified = inputs.justified
    store.finalized = inputs.finalized
```

After a proof, the light client loads the core of `justified.epoch` with a
`CoreSnapshot` that `is_valid_core_snapshot` accepts under
`justified_state_root`, and continues with set updates and head confirmations
from there.
