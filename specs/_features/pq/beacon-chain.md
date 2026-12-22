# PQ -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [Modified `Attestations`](#modified-attestations)
  - [New `XMSSSignatures`](#new-xmsssignatures)
  - [New `AttestingSetIndices`](#new-attestingsetindices)
  - [New `AttestingSets`](#new-attestingsets)
  - [New `CoreMembers`](#new-coremembers)
- [Constants](#constants)
  - [Domains](#domains)
- [Presets](#presets)
  - [Misc](#misc)
  - [Max operations per block](#max-operations-per-block)
- [Configs](#configs)
  - [Attesting set](#attesting-set)
- [Containers](#containers)
  - [Modified containers](#modified-containers)
    - [`Attestation`](#attestation)
    - [`AttesterSlashings`](#attesterslashings)
    - [`BeaconState`](#beaconstate)
    - [`IndexedAttestation`](#indexedattestation)
  - [New containers](#new-containers)
    - [`CoreMember`](#coremember)
    - [`AttestingSet`](#attestingset)
- [Helpers](#helpers)
  - [Predicates](#predicates)
    - [Modified `is_valid_indexed_attestation`](#modified-is_valid_indexed_attestation)
  - [Beacon state accessors](#beacon-state-accessors)
    - [Modified `get_indexed_attestation`](#modified-get_indexed_attestation)
    - [New `get_attesting_set`](#new-get_attesting_set)
    - [New `compute_core_members`](#new-compute_core_members)
    - [Modified `get_active_validator_indices`](#modified-get_active_validator_indices)
    - [Modified `get_eligible_validator_indices`](#modified-get_eligible_validator_indices)
    - [New `get_attesting_candidates`](#new-get_attesting_candidates)
    - [New `get_total_active_stake`](#new-get_total_active_stake)
    - [New `get_total_core_balance`](#new-get_total_core_balance)
    - [New `get_core_target_balance`](#new-get_core_target_balance)
    - [Modified `get_beacon_proposer_indices`](#modified-get_beacon_proposer_indices)
    - [New `get_core_entry_churn_limit`](#new-get_core_entry_churn_limit)
    - [New `get_core_rank`](#new-get_core_rank)
    - [New `get_attestation_signature_count`](#new-get_attestation_signature_count)
    - [New `get_attester_slashing_signature_count`](#new-get_attester_slashing_signature_count)
    - [New `get_orbit_attestation_signature_count`](#new-get_orbit_attestation_signature_count)
    - [New `has_valid_signature_counts`](#new-has_valid_signature_counts)
    - [Modified `get_base_reward_per_increment`](#modified-get_base_reward_per_increment)
    - [New `get_attester_base_reward`](#new-get_attester_base_reward)
  - [Beacon state mutators](#beacon-state-mutators)
    - [New `compute_core_indices_and_update_churn`](#new-compute_core_indices_and_update_churn)
    - [New `compute_orbit_indices`](#new-compute_orbit_indices)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Epoch processing](#epoch-processing)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [Modified `process_justification_and_finalization`](#modified-process_justification_and_finalization)
    - [Modified `get_flag_index_deltas`](#modified-get_flag_index_deltas)
    - [New `process_attesting_set_update`](#new-process_attesting_set_update)
  - [Block processing](#block-processing)
    - [Operations](#operations)
      - [Modified `process_operations`](#modified-process_operations)
      - [Modified `process_attestation`](#modified-process_attestation)

<!-- mdformat-toc end -->

## Introduction

PQ is a consensus-layer upgrade containing a number of features. Including:

- [EIP-8558](https://github.com/ethereum/EIPs/blob/92808c5065daa5690cd46c1e6973bd30e8ae6be2/EIPS/eip-8558.md):
  Post-Quantum Orbit Consensus

*Note*: These EIPs are in draft and may change or be removed. Each link above
points to the specific version targeted by this specification, which may differ
from the latest published version of the EIPs.

*Note*: This specification is built upon [Izar](../../izar/beacon-chain.md).

## Types

### Modified `Attestations`

*[Modified in PQ:EIP8558]*

```python
class Attestations(ProgressiveList[Attestation]):
    """
    The attestations included in a beacon block.
    """

    # [Modified in PQ:EIP8558]
    LIMIT = MAX_ATTESTATIONS_PQ
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class Attestations(ProgressiveList[Attestation]):
     """
     The attestations included in a beacon block.
     """

-    LIMIT = MAX_ATTESTATIONS_ELECTRA
+    LIMIT = MAX_ATTESTATIONS_PQ
```

</details>

### New `XMSSSignatures`

*[New in PQ:EIP8558]*

```python
class XMSSSignatures(ProgressiveList[XMSSSignature]):
    """
    The XMSS signatures of the participants of an attestation.
    """

    LIMIT = MAX_VALIDATORS_PER_COMMITTEE * MAX_COMMITTEES_PER_SLOT
```

### New `AttestingSetIndices`

*[New in PQ:EIP8558]*

```python
class AttestingSetIndices(ProgressiveList[ValidatorIndex]):
    """
    Validator indices of a core or an orbit.
    """

    LIMIT = ATTESTING_SET_LIMIT
```

### New `AttestingSets`

*[New in PQ:EIP8558]*

```python
class AttestingSets(Vector[AttestingSet]):
    """
    The attesting sets of the previous, current and next epochs, indexed by
    epoch modulo ``ATTESTING_SET_EPOCHS``.
    """

    LENGTH = ATTESTING_SET_EPOCHS
```

### New `CoreMembers`

*[New in PQ:EIP8558]*

```python
class CoreMembers(ProgressiveList[CoreMember]):
    """
    The members of a core with their public keys and effective balances, sorted
    by validator index.
    """

    LIMIT = ATTESTING_SET_LIMIT
```

## Constants

### Domains

*[New in PQ:EIP8558]*

| Name           | Value                      |
| -------------- | -------------------------- |
| `DOMAIN_ORBIT` | `DomainType("0x12000000")` |

## Presets

### Misc

*[New in PQ:EIP8558]*

| Name                   | Value                      |
| ---------------------- | -------------------------- |
| `ATTESTING_SET_EPOCHS` | `Uint64(3)`                |
| `ATTESTING_SET_LIMIT`  | `Uint64(2**14)` (= 16,384) |

*Note*: `CORE_SIZE + ORBIT_SIZE` must not exceed `ATTESTING_SET_LIMIT`.

### Max operations per block

*[New in PQ:EIP8558]*

| Name                                         | Value                     |
| -------------------------------------------- | ------------------------- |
| `MAX_ATTESTATIONS_PQ`                        | `Uint64(2**4)` (= 16)     |
| `MAX_ATTESTATION_SIGNATURES_PER_BLOCK`       | `Uint64(2**10)` (= 1,024) |
| `MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` | `Uint64(2**7)` (= 128)    |
| `MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK` | `Uint64(2**7)` (= 128)    |
| `MAX_ATTESTER_SLASHINGS_PQ`                  | `Uint64(2**6)` (= 64)     |

*Note*: `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` counts the signatures of
attestations and attester slashings, and attester slashings take at most
`MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` of them. It must be at least
`2 * (CORE_SIZE + ORBIT_SIZE) // SLOTS_PER_EPOCH` more than that, so that a
block can include two slots of attestations beside its attester slashings.

*Note*: `MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK` bounds the signatures of
orbit validators in the attestations of a block, so that after missed slots the
rest is left to the core, whose votes count toward justification. It is the same
multiple of the orbit's signatures in a slot, `ORBIT_SIZE // SLOTS_PER_EPOCH`,
as `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` is of all signatures in a slot.

*Note*: `MAX_ATTESTER_SLASHINGS_PQ` was raised to allow a block to fill
`MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` with attester slashings of one
validator each, which carry two signatures.

## Configs

### Attesting set

*[New in PQ:EIP8558]*

| Name         | Value                         |
| ------------ | ----------------------------- |
| `CORE_SIZE`  | `Uint64(7 * 2**10)` (= 7,168) |
| `ORBIT_SIZE` | `Uint64(2**10)` (= 1,024)     |

## Containers

### Modified containers

#### `Attestation`

*[Modified in PQ:EIP8558]*

*Note*: `signature` holds one XMSS signature for each attester, in the order of
their validator indices.

```python
class Attestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=4)

    aggregation_bits: AggregationBits
    data: AttestationData
    # [New in PQ:EIP8558]
    signature: XMSSSignatures
    committee_bits: CommitteeBits
```

<details>
<summary>Diff from Izar</summary>

```diff
 class Attestation(ProgressiveContainer):
-    ACTIVE_FIELDS = active_fields(width=4, gaps=(2,))
+    ACTIVE_FIELDS = active_fields(width=4)

     aggregation_bits: AggregationBits
     data: AttestationData
+    signature: XMSSSignatures
     committee_bits: CommitteeBits
```

</details>

#### `AttesterSlashings`

*[Modified in PQ:EIP8558]*

```python
class AttesterSlashings(ProgressiveList[AttesterSlashing]):
    """
    The attester slashings included in a beacon block.
    """

    # [Modified in PQ:EIP8558]
    LIMIT = MAX_ATTESTER_SLASHINGS_PQ
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class AttesterSlashings(ProgressiveList[AttesterSlashing]):
     """
     The attester slashings included in a beacon block.
     """

-    LIMIT = MAX_ATTESTER_SLASHINGS_ELECTRA
+    LIMIT = MAX_ATTESTER_SLASHINGS_PQ
```

</details>

#### `BeaconState`

*[Modified in PQ:EIP8558]*

```python
class BeaconState(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=52, gaps=(8, 9, 10, 22, 23, 28, 46, 47))

    genesis_time: Uint64
    genesis_validators_root: Root
    slot: Slot
    fork: Fork
    latest_block_header: BeaconBlockHeader
    block_roots: BlockRoots
    state_roots: StateRoots
    historical_roots: HistoricalRoots
    validators: Validators
    balances: Balances
    randao_mixes: RandaoMixes
    slashings: Slashings
    previous_epoch_participation: EpochParticipation
    current_epoch_participation: EpochParticipation
    justification_bits: JustificationBits
    previous_justified_checkpoint: Checkpoint
    current_justified_checkpoint: Checkpoint
    finalized_checkpoint: Checkpoint
    inactivity_scores: InactivityScores
    latest_block_hash: Hash32
    next_withdrawal_index: WithdrawalIndex
    next_withdrawal_validator_index: ValidatorIndex
    historical_summaries: HistoricalSummaries
    deposit_balance_to_consume: Gwei
    exit_balance_to_consume: Gwei
    earliest_exit_epoch: Epoch
    consolidation_balance_to_consume: Gwei
    earliest_consolidation_epoch: Epoch
    pending_deposits: PendingDeposits
    pending_partial_withdrawals: PendingPartialWithdrawals
    pending_consolidations: PendingConsolidations
    proposer_lookahead: ProposerLookahead
    builders: Builders
    next_withdrawal_builder_index: BuilderIndex
    execution_payload_availability: ExecutionPayloadAvailability
    builder_pending_payments: BuilderPendingPayments
    builder_pending_withdrawals: BuilderPendingWithdrawals
    latest_execution_payload_bid: ExecutionPayloadBid
    payload_expected_withdrawals: Withdrawals
    ptc_window: PayloadTimelinessCommitteeWindow
    validator_preregistrations: ValidatorPreregistrations
    builder_preregistrations: BuilderPreregistrations
    # [New in PQ:EIP8558]
    attesting_sets: AttestingSets
    # [New in PQ:EIP8558]
    core_entry_balance: Gwei
```

<details>
<summary>Diff from Izar</summary>

```diff
 class BeaconState(ProgressiveContainer):
-    ACTIVE_FIELDS = active_fields(width=50, gaps=(8, 9, 10, 22, 23, 28, 46, 47))
+    ACTIVE_FIELDS = active_fields(width=52, gaps=(8, 9, 10, 22, 23, 28, 46, 47))

     genesis_time: Uint64
     genesis_validators_root: Root
     slot: Slot
     fork: Fork
     latest_block_header: BeaconBlockHeader
     block_roots: BlockRoots
     state_roots: StateRoots
     historical_roots: HistoricalRoots
     validators: Validators
     balances: Balances
     randao_mixes: RandaoMixes
     slashings: Slashings
     previous_epoch_participation: EpochParticipation
     current_epoch_participation: EpochParticipation
     justification_bits: JustificationBits
     previous_justified_checkpoint: Checkpoint
     current_justified_checkpoint: Checkpoint
     finalized_checkpoint: Checkpoint
     inactivity_scores: InactivityScores
     latest_block_hash: Hash32
     next_withdrawal_index: WithdrawalIndex
     next_withdrawal_validator_index: ValidatorIndex
     historical_summaries: HistoricalSummaries
     deposit_balance_to_consume: Gwei
     exit_balance_to_consume: Gwei
     earliest_exit_epoch: Epoch
     consolidation_balance_to_consume: Gwei
     earliest_consolidation_epoch: Epoch
     pending_deposits: PendingDeposits
     pending_partial_withdrawals: PendingPartialWithdrawals
     pending_consolidations: PendingConsolidations
     proposer_lookahead: ProposerLookahead
     builders: Builders
     next_withdrawal_builder_index: BuilderIndex
     execution_payload_availability: ExecutionPayloadAvailability
     builder_pending_payments: BuilderPendingPayments
     builder_pending_withdrawals: BuilderPendingWithdrawals
     latest_execution_payload_bid: ExecutionPayloadBid
     payload_expected_withdrawals: Withdrawals
     ptc_window: PayloadTimelinessCommitteeWindow
     validator_preregistrations: ValidatorPreregistrations
     builder_preregistrations: BuilderPreregistrations
+    attesting_sets: AttestingSets
+    core_entry_balance: Gwei
```

</details>

#### `IndexedAttestation`

*[Modified in PQ:EIP8558]*

*Note*: `signature` holds one XMSS signature for each of `attesting_indices`, in
the same order.

```python
class IndexedAttestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=3)

    attesting_indices: AttestingIndices
    data: AttestationData
    # [New in PQ:EIP8558]
    signature: XMSSSignatures
```

<details>
<summary>Diff from Izar</summary>

```diff
 class IndexedAttestation(ProgressiveContainer):
-    ACTIVE_FIELDS = active_fields(width=2)
+    ACTIVE_FIELDS = active_fields(width=3)

     attesting_indices: AttestingIndices
     data: AttestationData
+    signature: XMSSSignatures
```

</details>

### New containers

#### `CoreMember`

*[New in PQ:EIP8558]*

*Note*: A core member as the attesting set commits to it: the validator's index,
its public key and its effective balance as of the update that fixed the set. A
verifier that holds the `CoreMembers` of a core can weigh and check the
attestations of its members without the validator registry.

```python
class CoreMember(Container):
    validator_index: ValidatorIndex
    pubkey: XMSSPubkey
    effective_balance: Gwei
```

#### `AttestingSet`

*[New in PQ:EIP8558]*

*Note*: `core` is in core rank order, best first, as of the last update that
ranked it. `orbit` is sorted by validator index. `orbit_candidate_count` is the
number of candidates the orbit was drawn from. `core_root` is the hash tree root
of the `CoreMembers` of `core`, with public keys and effective balances as of
the update that fixed the set; the live balances of the core, which
justification and fork choice weigh, can differ from them.

```python
class AttestingSet(Container):
    epoch: Epoch
    core: AttestingSetIndices
    orbit: AttestingSetIndices
    orbit_candidate_count: Uint64
    core_root: Root
```

## Helpers

### Predicates

#### Modified `is_valid_indexed_attestation`

*[Modified in PQ:EIP8558]*

```python
def is_valid_indexed_attestation(
    state: BeaconState,
    indexed_attestation: IndexedAttestation,
) -> bool:
    """
    Check if ``indexed_attestation`` is not empty, has sorted and unique indices
    and has a valid signature for each index.
    """
    # Verify indices are sorted and unique
    indices = indexed_attestation.attesting_indices
    if len(indices) == 0 or list(indices) != sorted(set(indices)):
        return False
    # [New in PQ:EIP8558]
    # Verify one signature for each index
    if len(indexed_attestation.signature) != len(indices):
        return False
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, indexed_attestation.data.target.epoch)
    signing_root = compute_signing_root(indexed_attestation.data, domain)
    for index, signature in zip(indices, indexed_attestation.signature, strict=True):
        if not xmss_verify(state.validators[index].pubkey, signing_root, signature):
            return False
    return True
```

<details>
<summary>Diff from Izar</summary>

```diff
 def is_valid_indexed_attestation(
-    state: BeaconState, indexed_attestation: IndexedAttestation
+    state: BeaconState,
+    indexed_attestation: IndexedAttestation,
 ) -> bool:
     """
-    Check if ``indexed_attestation`` is not empty and has sorted and unique
-    indices of validators in ``state``.
+    Check if ``indexed_attestation`` is not empty, has sorted and unique indices
+    and has a valid signature for each index.
     """
     indices = indexed_attestation.attesting_indices
     if len(indices) == 0 or list(indices) != sorted(set(indices)):
         return False
-    return all(index < len(state.validators) for index in indices)
+    if len(indexed_attestation.signature) != len(indices):
+        return False
+    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, indexed_attestation.data.target.epoch)
+    signing_root = compute_signing_root(indexed_attestation.data, domain)
+    for index, signature in zip(indices, indexed_attestation.signature, strict=True):
+        if not xmss_verify(state.validators[index].pubkey, signing_root, signature):
+            return False
+    return True
```

</details>

### Beacon state accessors

#### Modified `get_indexed_attestation`

*[Modified in PQ:EIP8558]*

```python
def get_indexed_attestation(state: BeaconState, attestation: Attestation) -> IndexedAttestation:
    """
    Return the indexed attestation corresponding to ``attestation``.
    """
    attesting_indices = get_attesting_indices(state, attestation)

    return IndexedAttestation(
        attesting_indices=AttestingIndices(data=sorted(attesting_indices)),
        data=attestation.data,
        # [New in PQ:EIP8558]
        signature=attestation.signature,
    )
```

<details>
<summary>Diff from Izar</summary>

```diff
 def get_indexed_attestation(state: BeaconState, attestation: Attestation) -> IndexedAttestation:
     """
     Return the indexed attestation corresponding to ``attestation``.
     """
     attesting_indices = get_attesting_indices(state, attestation)

     return IndexedAttestation(
         attesting_indices=AttestingIndices(data=sorted(attesting_indices)),
         data=attestation.data,
+        signature=attestation.signature,
     )
```

</details>

#### New `get_attesting_set`

*[New in PQ:EIP8558]*

```python
def get_attesting_set(state: BeaconState, epoch: Epoch) -> AttestingSet:
    """
    Return the attesting set of ``epoch``.
    """
    attesting_set = state.attesting_sets[epoch % ATTESTING_SET_EPOCHS]
    assert attesting_set.epoch == epoch
    return attesting_set
```

#### New `compute_core_members`

*[New in PQ:EIP8558]*

```python
def compute_core_members(state: BeaconState, core: Sequence[ValidatorIndex]) -> CoreMembers:
    """
    Return the members of ``core`` with their public keys and effective
    balances, sorted by validator index.
    """
    return CoreMembers(
        data=[
            CoreMember(
                validator_index=index,
                pubkey=state.validators[index].pubkey,
                effective_balance=state.validators[index].effective_balance,
            )
            for index in sorted(core)
        ]
    )
```

#### Modified `get_active_validator_indices`

*[Modified in PQ:EIP8558]*

*Note*: `get_total_active_stake` gives the stake of all active validators.

```python
def get_active_validator_indices(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
    """
    Return the attesting set (core and orbit) of ``epoch``.
    """
    # [Modified in PQ:EIP8558]
    attesting_set = get_attesting_set(state, epoch)
    return sorted(list(attesting_set.core) + list(attesting_set.orbit))
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_active_validator_indices(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
     """
-    Return the sequence of active validator indices at ``epoch``.
+    Return the attesting set (core and orbit) of ``epoch``.
     """
-    return [
-        ValidatorIndex(index)
-        for index, validator in enumerate(state.validators)
-        if is_active_validator(validator, epoch)
-    ]
+    attesting_set = get_attesting_set(state, epoch)
+    return sorted(list(attesting_set.core) + list(attesting_set.orbit))
```

</details>

#### Modified `get_eligible_validator_indices`

*[Modified in PQ:EIP8558]*

```python
def get_eligible_validator_indices(state: BeaconState) -> Sequence[ValidatorIndex]:
    previous_epoch = get_previous_epoch(state)
    # [New in PQ:EIP8558]
    attesting_indices = set(get_active_validator_indices(state, previous_epoch))
    return [
        ValidatorIndex(index)
        for index, validator in enumerate(state.validators)
        # [Modified in PQ:EIP8558]
        if index in attesting_indices
        or (validator.slashed and previous_epoch + 1 < validator.withdrawable_epoch)
    ]
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_eligible_validator_indices(state: BeaconState) -> Sequence[ValidatorIndex]:
     previous_epoch = get_previous_epoch(state)
+    attesting_indices = set(get_active_validator_indices(state, previous_epoch))
     return [
         ValidatorIndex(index)
         for index, validator in enumerate(state.validators)
-        if is_active_validator(validator, previous_epoch)
+        if index in attesting_indices
         or (validator.slashed and previous_epoch + 1 < validator.withdrawable_epoch)
     ]
```

</details>

#### New `get_attesting_candidates`

*[New in PQ:EIP8558]*

```python
def get_attesting_candidates(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
    """
    Return the validators that can be in the attesting set at ``epoch``.
    """
    return [
        ValidatorIndex(index)
        for index, validator in enumerate(state.validators)
        if is_active_validator(validator, epoch) and not validator.slashed
    ]
```

#### New `get_total_active_stake`

*[New in PQ:EIP8558]*

```python
def get_total_active_stake(state: BeaconState) -> Gwei:
    """
    Return the combined effective balance of all active validators, including
    those outside the attesting set.
    """
    epoch = get_current_epoch(state)
    return get_total_balance(
        state,
        {
            ValidatorIndex(index)
            for index, validator in enumerate(state.validators)
            if is_active_validator(validator, epoch)
        },
    )
```

#### New `get_total_core_balance`

*[New in PQ:EIP8558]*

```python
def get_total_core_balance(state: BeaconState) -> Gwei:
    """
    Return the combined effective balance of the core of the current epoch.
    """
    return get_total_balance(state, set(get_attesting_set(state, get_current_epoch(state)).core))
```

#### New `get_core_target_balance`

*[New in PQ:EIP8558]*

```python
def get_core_target_balance(state: BeaconState, epoch: Epoch) -> Gwei:
    """
    Return the combined effective balance of the core of ``epoch`` that voted
    for the target.
    """
    participants = get_unslashed_participating_indices(state, TIMELY_TARGET_FLAG_INDEX, epoch)
    core_participants = participants.intersection(get_attesting_set(state, epoch).core)
    return get_total_balance(state, core_participants)
```

#### Modified `get_beacon_proposer_indices`

*[Modified in PQ:EIP8558]*

*Note*: Proposers are drawn from all attesting candidates, not only the
attesting set.

```python
def get_beacon_proposer_indices(state: BeaconState, epoch: Epoch) -> ProposerIndices:
    """
    Return the proposer indices for the given ``epoch``.
    """
    # [Modified in PQ:EIP8558]
    indices = get_attesting_candidates(state, epoch)
    seed = get_seed(state, epoch, DOMAIN_BEACON_PROPOSER)
    return compute_proposer_indices(state, epoch, seed, indices)
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def get_beacon_proposer_indices(state: BeaconState, epoch: Epoch) -> ProposerIndices:
     """
     Return the proposer indices for the given ``epoch``.
     """
-    indices = [
-        index
-        for index in get_active_validator_indices(state, epoch)
-        if not state.validators[index].slashed
-    ]
+    indices = get_attesting_candidates(state, epoch)
     seed = get_seed(state, epoch, DOMAIN_BEACON_PROPOSER)
     return compute_proposer_indices(state, epoch, seed, indices)
```

</details>

#### New `get_core_entry_churn_limit`

*[New in PQ:EIP8558]*

*Note*: The limit is in units of quorum drift: an entrant's effective balance
counts once and a displaced core validator's twice. See
`compute_core_indices_and_update_churn` for the full entry budget.

```python
def get_core_entry_churn_limit(state: BeaconState) -> Gwei:
    """
    Return the per-epoch churn limit for core entry.
    """
    return get_exit_churn_limit(state)
```

#### New `get_core_rank`

*[New in PQ:EIP8558]*

*Note*: Ties in effective balance are broken by a per-epoch hash so tied
validators rotate through the core.

```python
def get_core_rank(
    state: BeaconState,
    epoch: Epoch,
    index: ValidatorIndex,
) -> tuple[Gwei, Uint64, ValidatorIndex]:
    """
    Return the rank of validator ``index`` for the core of ``epoch``, lowest
    first.
    """
    seed = get_seed(state, epoch, DOMAIN_ORBIT)
    return (
        Gwei(MAX_EFFECTIVE_BALANCE_IZAR - state.validators[index].effective_balance),
        bytes_to_uint64(sha256(seed + uint_to_bytes(index))[0:8]),
        index,
    )
```

#### New `get_attestation_signature_count`

*[New in PQ:EIP8558]*

```python
def get_attestation_signature_count(body: BeaconBlockBody) -> Uint64:
    """
    Return the number of attestation signatures that ``body`` carries, in its
    attestations and its attester slashings.
    """
    return Uint64(
        sum(get_set_bit_count(attestation.aggregation_bits) for attestation in body.attestations)
        + get_attester_slashing_signature_count(body)
    )
```

#### New `get_attester_slashing_signature_count`

*[New in PQ:EIP8558]*

```python
def get_attester_slashing_signature_count(body: BeaconBlockBody) -> Uint64:
    """
    Return the number of signatures that the attester slashings of ``body``
    carry, in both indexed attestations of each.
    """
    return Uint64(
        sum(
            len(attester_slashing.attestation_1.attesting_indices)
            + len(attester_slashing.attestation_2.attesting_indices)
            for attester_slashing in body.attester_slashings
        )
    )
```

#### New `get_orbit_attestation_signature_count`

*[New in PQ:EIP8558]*

```python
def get_orbit_attestation_signature_count(state: BeaconState, body: BeaconBlockBody) -> Uint64:
    """
    Return the number of signatures of orbit validators that the attestations
    of ``body`` carry.
    """
    count = 0
    for attestation in body.attestations:
        orbit = set(get_attesting_set(state, attestation.data.target.epoch).orbit)
        count += len(get_attesting_indices(state, attestation).intersection(orbit))
    return Uint64(count)
```

#### New `has_valid_signature_counts`

*[New in PQ:EIP8558]*

*Note*: Block processing and the `beacon_block` gossip topic both check a block
with this function.

```python
def has_valid_signature_counts(body: BeaconBlockBody) -> bool:
    """
    Check that ``body`` carries no more attestation signatures, and no more
    attester slashing signatures, than a block can.
    """
    return (
        get_attestation_signature_count(body) <= MAX_ATTESTATION_SIGNATURES_PER_BLOCK
        and get_attester_slashing_signature_count(body)
        <= MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK
    )
```

#### Modified `get_base_reward_per_increment`

*[Modified in PQ:EIP8558]*

*Note*: The base reward is computed from all active stake, not only the
attesting set.

```python
def get_base_reward_per_increment(state: BeaconState) -> Gwei:
    return Gwei(
        EFFECTIVE_BALANCE_INCREMENT
        * BASE_REWARD_FACTOR
        # [Modified in PQ:EIP8558]
        // integer_squareroot(get_total_active_stake(state))
    )
```

<details>
<summary>Diff from Altair</summary>

```diff
 def get_base_reward_per_increment(state: BeaconState) -> Gwei:
     return Gwei(
         EFFECTIVE_BALANCE_INCREMENT
         * BASE_REWARD_FACTOR
-        // integer_squareroot(get_total_active_balance(state))
+        // integer_squareroot(get_total_active_stake(state))
     )
```

</details>

#### New `get_attester_base_reward`

*[New in PQ:EIP8558]*

*Note*: The proposer reward for an orbit validator's attestation is scaled as
that validator's flag rewards are, see `get_flag_index_deltas`.

```python
def get_attester_base_reward(state: BeaconState, index: ValidatorIndex, epoch: Epoch) -> Gwei:
    """
    Return the base reward of the validator at ``index`` for attesting at
    ``epoch``, multiplied for a validator of the orbit as its flag rewards are.
    """
    base_reward = get_base_reward(state, index)
    attesting_set = get_attesting_set(state, epoch)
    if index not in attesting_set.orbit:
        return base_reward
    return Gwei(base_reward * attesting_set.orbit_candidate_count // len(attesting_set.orbit))
```

### Beacon state mutators

#### New `compute_core_indices_and_update_churn`

*[New in PQ:EIP8558]*

*Note*: Core validators stay in the core while active, slashed ones until their
exit epoch, as active validators do, so a departure frees a seat but adds no
entry budget. A displacement costs twice the displaced validator's effective
balance on top of the entrant's, since a leaving validator moves the quorum
twice as much as an entering one. The carried budget stays below
`3 * MAX_EFFECTIVE_BALANCE_IZAR`.

```python
def compute_core_indices_and_update_churn(
    state: BeaconState,
    epoch: Epoch,
) -> Sequence[ValidatorIndex]:
    """
    Update ``state.core_entry_balance`` and return the core of ``epoch``.
    """
    previous_core = get_attesting_set(state, Epoch(epoch - 1)).core
    # Core validators stay while active, slashed ones until their exit epoch
    core = {index for index in previous_core if is_active_validator(state.validators[index], epoch)}
    # During an inactivity leak no validator enters a non-empty core
    if is_in_inactivity_leak(state) and len(core) > 0:
        return [index for index in previous_core if index in core]
    budget = state.core_entry_balance + get_core_entry_churn_limit(state)

    # The target core is the top of the core and the non-exiting candidates
    candidates = get_attesting_candidates(state, epoch)
    eligible = core.union(
        index for index in candidates if state.validators[index].exit_epoch == FAR_FUTURE_EPOCH
    )
    target = sorted(eligible, key=lambda index: get_core_rank(state, epoch, index))[:CORE_SIZE]
    # Target validators outside the core enter in rank order while the budget lasts
    entrants = [index for index in target if index not in core]
    staying = sorted(core, key=lambda index: get_core_rank(state, epoch, index))
    admitted: list[ValidatorIndex] = []
    for index in entrants:
        # Each entrant takes a free seat or displaces the lowest-ranked core
        # validator, which counts twice
        cost = state.validators[index].effective_balance
        displaces = len(staying) + len(admitted) >= CORE_SIZE
        if displaces:
            cost += 2 * state.validators[staying[-1]].effective_balance
        if cost > budget:
            break
        if displaces:
            staying.pop()
        admitted.append(index)
        budget -= cost
    # The leftover budget is kept only while an entrant waits
    state.core_entry_balance = budget if len(admitted) < len(entrants) else Gwei(0)
    return sorted(staying + admitted, key=lambda index: get_core_rank(state, epoch, index))
```

#### New `compute_orbit_indices`

*[New in PQ:EIP8558]*

```python
def compute_orbit_indices(
    state: BeaconState,
    epoch: Epoch,
    orbit_candidates: Sequence[ValidatorIndex],
) -> Sequence[ValidatorIndex]:
    """
    Return ``ORBIT_SIZE`` validators of ``orbit_candidates``, the candidates
    outside the core, drawn uniformly without replacement, in the order of
    their indices.
    """
    seed = get_seed(state, epoch, DOMAIN_ORBIT)
    total = Uint64(len(orbit_candidates))
    orbit = []
    for i in range(min(ORBIT_SIZE, total)):
        orbit.append(orbit_candidates[compute_shuffled_index(Uint64(i), total, seed)])
    return sorted(orbit)
```

## Beacon chain state transition function

### Epoch processing

#### Modified `process_epoch`

*[Modified in PQ:EIP8558]*

*Note*: `process_attesting_set_update` runs after
`process_effective_balance_updates` and before `process_ptc_window`, which reads
the committees of the epoch after next.

```python
def process_epoch(state: BeaconState) -> None:
    process_justification_and_finalization(state)
    process_inactivity_updates(state)
    process_rewards_and_penalties(state)
    process_registry_updates(state)
    process_slashings(state)
    process_pending_deposits(state)
    process_pending_consolidations(state)
    process_builder_pending_payments(state)
    process_effective_balance_updates(state)
    process_slashings_reset(state)
    process_randao_mixes_reset(state)
    process_historical_summaries_update(state)
    process_participation_flag_updates(state)
    process_proposer_lookahead(state)
    # [New in PQ:EIP8558]
    process_attesting_set_update(state)
    process_ptc_window(state)
    process_preregistration_expiry(state)
```

<details>
<summary>Diff from Izar</summary>

```diff
 def process_epoch(state: BeaconState) -> None:
     process_justification_and_finalization(state)
     process_inactivity_updates(state)
     process_rewards_and_penalties(state)
     process_registry_updates(state)
     process_slashings(state)
     process_pending_deposits(state)
     process_pending_consolidations(state)
     process_builder_pending_payments(state)
     process_effective_balance_updates(state)
     process_slashings_reset(state)
     process_randao_mixes_reset(state)
     process_historical_summaries_update(state)
     process_participation_flag_updates(state)
     process_proposer_lookahead(state)
+    process_attesting_set_update(state)
     process_ptc_window(state)
     process_preregistration_expiry(state)
```

</details>

#### Modified `process_justification_and_finalization`

*[Modified in PQ:EIP8558]*

*Note*: Only target votes of the core count, against the stake of the current
epoch's core. The first two epochs are still skipped, since the initial
checkpoints have a `0x00` stub for `root`.

```python
def process_justification_and_finalization(state: BeaconState) -> None:
    if get_current_epoch(state) <= GENESIS_EPOCH + 1:
        return
    weigh_justification_and_finalization(
        state,
        get_total_core_balance(state),
        get_core_target_balance(state, get_previous_epoch(state)),
        get_core_target_balance(state, get_current_epoch(state)),
    )
```

<details>
<summary>Diff from Altair</summary>

```diff
 def process_justification_and_finalization(state: BeaconState) -> None:
     if get_current_epoch(state) <= GENESIS_EPOCH + 1:
         return
-    previous_indices = get_unslashed_participating_indices(
-        state, TIMELY_TARGET_FLAG_INDEX, get_previous_epoch(state)
+    weigh_justification_and_finalization(
+        state,
+        get_total_core_balance(state),
+        get_core_target_balance(state, get_previous_epoch(state)),
+        get_core_target_balance(state, get_current_epoch(state)),
     )
-    current_indices = get_unslashed_participating_indices(
-        state, TIMELY_TARGET_FLAG_INDEX, get_current_epoch(state)
-    )
-    total_active_balance = get_total_active_balance(state)
-    previous_target_balance = get_total_balance(state, previous_indices)
-    current_target_balance = get_total_balance(state, current_indices)
-    weigh_justification_and_finalization(
-        state, total_active_balance, previous_target_balance, current_target_balance
-    )
```

</details>

#### Modified `get_flag_index_deltas`

*[Modified in PQ:EIP8558]*

*Note*: Participation in the previous epoch is weighed against the stake of the
previous epoch's attesting set. The rewards and penalties of an orbit validator
are multiplied by `orbit_candidate_count` over the orbit size; inactivity
penalties are not.

```python
def get_flag_index_deltas(
    state: BeaconState,
    flag_index: int,
) -> tuple[Sequence[Gwei], Sequence[Gwei]]:
    """
    Return the deltas for a given ``flag_index`` by scanning through the
    participation flags.
    """
    rewards = [Gwei(0)] * len(state.validators)
    penalties = [Gwei(0)] * len(state.validators)
    previous_epoch = get_previous_epoch(state)
    unslashed_participating_indices = get_unslashed_participating_indices(
        state, flag_index, previous_epoch
    )
    weight = PARTICIPATION_FLAG_WEIGHTS_IZAR[flag_index]
    unslashed_participating_balance = get_total_balance(state, unslashed_participating_indices)
    unslashed_participating_increments = (
        unslashed_participating_balance // EFFECTIVE_BALANCE_INCREMENT
    )
    # [Modified in PQ:EIP8558]
    previous_attesting_balance = get_total_balance(
        state, set(get_active_validator_indices(state, previous_epoch))
    )
    active_increments = previous_attesting_balance // EFFECTIVE_BALANCE_INCREMENT
    for index in get_eligible_validator_indices(state):
        base_reward = get_base_reward(state, index)
        if index in unslashed_participating_indices:
            if not is_in_inactivity_leak(state):
                reward_numerator = base_reward * weight * unslashed_participating_increments
                rewards[index] += reward_numerator // (active_increments * WEIGHT_DENOMINATOR)
        elif flag_index != TIMELY_HEAD_FLAG_INDEX:
            penalties[index] += base_reward * weight // WEIGHT_DENOMINATOR
    # [New in PQ:EIP8558]
    attesting_set = get_attesting_set(state, previous_epoch)
    orbit = attesting_set.orbit
    count = attesting_set.orbit_candidate_count
    for index in orbit:
        rewards[index] = Gwei(rewards[index] * count // len(orbit))
        penalties[index] = Gwei(penalties[index] * count // len(orbit))
    return rewards, penalties
```

<details>
<summary>Diff from Izar</summary>

```diff
 def get_flag_index_deltas(
-    state: BeaconState, flag_index: int
+    state: BeaconState,
+    flag_index: int,
 ) -> tuple[Sequence[Gwei], Sequence[Gwei]]:
     """
-    Return the deltas for a given ``flag_index`` by scanning through the participation flags.
+    Return the deltas for a given ``flag_index`` by scanning through the
+    participation flags.
     """
     rewards = [Gwei(0)] * len(state.validators)
     penalties = [Gwei(0)] * len(state.validators)
     previous_epoch = get_previous_epoch(state)
     unslashed_participating_indices = get_unslashed_participating_indices(
         state, flag_index, previous_epoch
     )
     weight = PARTICIPATION_FLAG_WEIGHTS_IZAR[flag_index]
     unslashed_participating_balance = get_total_balance(state, unslashed_participating_indices)
     unslashed_participating_increments = (
         unslashed_participating_balance // EFFECTIVE_BALANCE_INCREMENT
     )
-    active_increments = get_total_active_balance(state) // EFFECTIVE_BALANCE_INCREMENT
+    previous_attesting_balance = get_total_balance(
+        state, set(get_active_validator_indices(state, previous_epoch))
+    )
+    active_increments = previous_attesting_balance // EFFECTIVE_BALANCE_INCREMENT
     for index in get_eligible_validator_indices(state):
         base_reward = get_base_reward(state, index)
         if index in unslashed_participating_indices:
             if not is_in_inactivity_leak(state):
                 reward_numerator = base_reward * weight * unslashed_participating_increments
                 rewards[index] += reward_numerator // (active_increments * WEIGHT_DENOMINATOR)
         elif flag_index != TIMELY_HEAD_FLAG_INDEX:
             penalties[index] += base_reward * weight // WEIGHT_DENOMINATOR
+    attesting_set = get_attesting_set(state, previous_epoch)
+    orbit = attesting_set.orbit
+    count = attesting_set.orbit_candidate_count
+    for index in orbit:
+        rewards[index] = Gwei(rewards[index] * count // len(orbit))
+        penalties[index] = Gwei(penalties[index] * count // len(orbit))
     return rewards, penalties
```

</details>

#### New `process_attesting_set_update`

*[New in PQ:EIP8558]*

```python
def process_attesting_set_update(state: BeaconState) -> None:
    """
    Fix the attesting set of the epoch after next.
    """
    epoch = Epoch(get_current_epoch(state) + MIN_SEED_LOOKAHEAD + 1)
    core = compute_core_indices_and_update_churn(state, epoch)
    core_indices = set(core)
    orbit_candidates = [
        index for index in get_attesting_candidates(state, epoch) if index not in core_indices
    ]
    state.attesting_sets[epoch % ATTESTING_SET_EPOCHS] = AttestingSet(
        epoch=epoch,
        core=AttestingSetIndices(data=core),
        orbit=AttestingSetIndices(data=compute_orbit_indices(state, epoch, orbit_candidates)),
        orbit_candidate_count=Uint64(len(orbit_candidates)),
        core_root=hash_tree_root(compute_core_members(state, core)),
    )
```

### Block processing

#### Operations

##### Modified `process_operations`

*[Modified in PQ:EIP8558]*

```python
def process_operations(state: BeaconState, body: BeaconBlockBody, parent_slot: Slot) -> None:
    def for_ops(operations: Sequence[Any], fn: Callable[..., None], *args: Any) -> None:
        for operation in operations:
            fn(state, operation, *args)

    # [New in PQ:EIP8558]
    assert has_valid_signature_counts(body)

    for_ops(body.proposer_slashings, process_proposer_slashing)
    for_ops(body.attester_slashings, process_attester_slashing)
    for_ops(body.attestations, process_attestation, parent_slot)
    # [New in PQ:EIP8558]
    orbit_signature_count = get_orbit_attestation_signature_count(state, body)
    assert orbit_signature_count <= MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK
```

<details>
<summary>Diff from Izar</summary>

```diff
 def process_operations(state: BeaconState, body: BeaconBlockBody, parent_slot: Slot) -> None:
     def for_ops(operations: Sequence[Any], fn: Callable[..., None], *args: Any) -> None:
         for operation in operations:
             fn(state, operation, *args)

+    assert has_valid_signature_counts(body)
+
     for_ops(body.proposer_slashings, process_proposer_slashing)
     for_ops(body.attester_slashings, process_attester_slashing)
     for_ops(body.attestations, process_attestation, parent_slot)
+    orbit_signature_count = get_orbit_attestation_signature_count(state, body)
+    assert orbit_signature_count <= MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK
```

</details>

##### Modified `process_attestation`

*[Modified in PQ:EIP8558]*

*Note*: The proposer reward counts each attester's base reward through
`get_attester_base_reward`. The target epoch is the current or the previous one,
whose attesting sets the state holds.

```python
def process_attestation(
    state: BeaconState,
    attestation: Attestation,
    parent_slot: Slot,
) -> None:
    data = attestation.data
    assert data.target.epoch in (get_previous_epoch(state), get_current_epoch(state))
    assert data.target.epoch == compute_epoch_at_slot(data.slot)
    assert data.slot + MIN_ATTESTATION_INCLUSION_DELAY <= state.slot

    assert data.index < 2
    committee_indices = get_committee_indices(attestation.committee_bits)
    committee_offset = 0
    for committee_index in committee_indices:
        assert committee_index < get_committee_count_per_slot(state, data.target.epoch)
        committee = get_beacon_committee(state, data.slot, committee_index)
        committee_attesters = {
            attester_index
            for index, attester_index in enumerate(committee)
            if attestation.aggregation_bits[committee_offset + index]
        }
        assert len(committee_attesters) > 0
        committee_offset += len(committee)

    # Bitfield length matches total number of participants
    assert len(attestation.aggregation_bits) == committee_offset

    # Participation flag indices
    participation_flag_indices = get_attestation_participation_flag_indices(
        state, data, state.slot - data.slot, parent_slot
    )

    # Verify signature
    assert is_valid_indexed_attestation(state, get_indexed_attestation(state, attestation))

    if data.target.epoch == get_current_epoch(state):
        current_epoch_target = True
        epoch_participation = state.current_epoch_participation
        payment = state.builder_pending_payments[SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH]
    else:
        current_epoch_target = False
        epoch_participation = state.previous_epoch_participation
        payment = state.builder_pending_payments[data.slot % SLOTS_PER_EPOCH]

    proposer_reward_numerator = 0
    for index in get_attesting_indices(state, attestation):
        had_no_participation = epoch_participation[index] == 0b0000_0000
        will_set_new_flag = False

        for flag_index, weight in enumerate(PARTICIPATION_FLAG_WEIGHTS_IZAR):
            if flag_index in participation_flag_indices and not has_flag(
                epoch_participation[index], flag_index
            ):
                epoch_participation[index] = add_flag(epoch_participation[index], flag_index)
                # [Modified in PQ:EIP8558]
                proposer_reward_numerator += (
                    get_attester_base_reward(state, index, data.target.epoch) * weight
                )
                will_set_new_flag = True

        if (
            will_set_new_flag
            and had_no_participation
            and is_attestation_same_slot(state, data)
            and payment.withdrawal.amount > 0
        ):
            payment.weight += state.validators[index].effective_balance

    # Reward proposer
    proposer_reward_denominator = (
        (WEIGHT_DENOMINATOR - PROPOSER_WEIGHT) * WEIGHT_DENOMINATOR // PROPOSER_WEIGHT
    )
    proposer_reward = Gwei(proposer_reward_numerator // proposer_reward_denominator)
    increase_balance(state, get_beacon_proposer_index(state), proposer_reward)

    # Update builder payment weight
    if current_epoch_target:
        state.builder_pending_payments[SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH] = payment
    else:
        state.builder_pending_payments[data.slot % SLOTS_PER_EPOCH] = payment
```

<details>
<summary>Diff from Izar</summary>

```diff
 def process_attestation(
     state: BeaconState,
     attestation: Attestation,
     parent_slot: Slot,
 ) -> None:
     data = attestation.data
     assert data.target.epoch in (get_previous_epoch(state), get_current_epoch(state))
     assert data.target.epoch == compute_epoch_at_slot(data.slot)
     assert data.slot + MIN_ATTESTATION_INCLUSION_DELAY <= state.slot

     assert data.index < 2
     committee_indices = get_committee_indices(attestation.committee_bits)
     committee_offset = 0
     for committee_index in committee_indices:
         assert committee_index < get_committee_count_per_slot(state, data.target.epoch)
         committee = get_beacon_committee(state, data.slot, committee_index)
         committee_attesters = {
             attester_index
             for index, attester_index in enumerate(committee)
             if attestation.aggregation_bits[committee_offset + index]
         }
         assert len(committee_attesters) > 0
         committee_offset += len(committee)

     assert len(attestation.aggregation_bits) == committee_offset

     participation_flag_indices = get_attestation_participation_flag_indices(
         state, data, state.slot - data.slot, parent_slot
     )

     assert is_valid_indexed_attestation(state, get_indexed_attestation(state, attestation))

     if data.target.epoch == get_current_epoch(state):
         current_epoch_target = True
         epoch_participation = state.current_epoch_participation
         payment = state.builder_pending_payments[SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH]
     else:
         current_epoch_target = False
         epoch_participation = state.previous_epoch_participation
         payment = state.builder_pending_payments[data.slot % SLOTS_PER_EPOCH]

     proposer_reward_numerator = 0
     for index in get_attesting_indices(state, attestation):
         had_no_participation = epoch_participation[index] == 0b0000_0000
         will_set_new_flag = False

         for flag_index, weight in enumerate(PARTICIPATION_FLAG_WEIGHTS_IZAR):
             if flag_index in participation_flag_indices and not has_flag(
                 epoch_participation[index], flag_index
             ):
                 epoch_participation[index] = add_flag(epoch_participation[index], flag_index)
-                proposer_reward_numerator += get_base_reward(state, index) * weight
+                proposer_reward_numerator += (
+                    get_attester_base_reward(state, index, data.target.epoch) * weight
+                )
                 will_set_new_flag = True

         if (
             will_set_new_flag
             and had_no_participation
             and is_attestation_same_slot(state, data)
             and payment.withdrawal.amount > 0
         ):
             payment.weight += state.validators[index].effective_balance

     proposer_reward_denominator = (
         (WEIGHT_DENOMINATOR - PROPOSER_WEIGHT) * WEIGHT_DENOMINATOR // PROPOSER_WEIGHT
     )
     proposer_reward = Gwei(proposer_reward_numerator // proposer_reward_denominator)
     increase_balance(state, get_beacon_proposer_index(state), proposer_reward)

     if current_epoch_target:
         state.builder_pending_payments[SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH] = payment
     else:
         state.builder_pending_payments[data.slot % SLOTS_PER_EPOCH] = payment
```

</details>
