# PQ -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [New `XMSSPubkey`](#new-xmsspubkey)
  - [New `XMSSSignature`](#new-xmsssignature)
  - [New `XMSSSignatures`](#new-xmsssignatures)
  - [New `VRFProof`](#new-vrfproof)
  - [New `ValidatorPreregistrationRequests`](#new-validatorpreregistrationrequests)
  - [New `ValidatorPreregistrations`](#new-validatorpreregistrations)
  - [New `AttesterRecords`](#new-attesterrecords)
  - [New `VoluntaryExitRequests`](#new-voluntaryexitrequests)
  - [Modified `PayloadTimelinessCommittee`](#modified-payloadtimelinesscommittee)
- [Constants](#constants)
  - [XMSS](#xmss)
  - [VRF](#vrf)
  - [Deposits](#deposits)
  - [Execution-layer triggered requests](#execution-layer-triggered-requests)
- [Presets](#presets)
  - [Misc](#misc)
  - [Gwei values](#gwei-values)
  - [Max operations per block](#max-operations-per-block)
  - [Execution](#execution)
- [Configs](#configs)
  - [Time parameters](#time-parameters)
  - [Active set](#active-set)
- [Containers](#containers)
  - [Modified containers](#modified-containers)
    - [`Attestation`](#attestation)
    - [`IndexedAttestation`](#indexedattestation)
    - [`SingleAttestation`](#singleattestation)
    - [`BeaconBlockBody`](#beaconblockbody)
    - [`ExecutionRequests`](#executionrequests)
    - [`BeaconState`](#beaconstate)
    - [`PayloadAttestationMessage`](#payloadattestationmessage)
    - [`SignedBeaconBlock`](#signedbeaconblock)
    - [`SignedBeaconBlockHeader`](#signedbeaconblockheader)
    - [`SignedExecutionPayloadBid`](#signedexecutionpayloadbid)
    - [`SignedExecutionPayloadEnvelope`](#signedexecutionpayloadenvelope)
  - [New containers](#new-containers)
    - [`ValidatorPreregistrationRequest`](#validatorpreregistrationrequest)
    - [`ValidatorPreregistration`](#validatorpreregistration)
    - [`AttesterRecord`](#attesterrecord)
    - [`VoluntaryExitRequest`](#voluntaryexitrequest)
- [Helpers](#helpers)
  - [Crypto](#crypto)
    - [New `xmss_sign`](#new-xmss_sign)
    - [New `xmss_verify`](#new-xmss_verify)
  - [Misc](#misc-1)
    - [New `bytes_to_uint16`](#new-bytes_to_uint16)
    - [Modified `compute_balance_weighted_selection`](#modified-compute_balance_weighted_selection)
    - [Modified `compute_ptc`](#modified-compute_ptc)
    - [New `compute_vrf_leaf`](#new-compute_vrf_leaf)
  - [Predicates](#predicates)
    - [Modified `get_max_effective_balance`](#modified-get_max_effective_balance)
    - [New `is_valid_vrf_proof`](#new-is_valid_vrf_proof)
    - [Modified `is_valid_indexed_attestation`](#modified-is_valid_indexed_attestation)
    - [New `is_attesting_validator`](#new-is_attesting_validator)
    - [New `is_reserve_validator`](#new-is_reserve_validator)
    - [New `is_registered_validator`](#new-is_registered_validator)
    - [New `has_seat`](#new-has_seat)
    - [New `is_refill_candidate`](#new-is_refill_candidate)
    - [New `is_seat_candidate`](#new-is_seat_candidate)
  - [Beacon state accessors](#beacon-state-accessors)
    - [New `get_validator_xmss_pubkey`](#new-get_validator_xmss_pubkey)
    - [New `get_validator_vrf_root`](#new-get_validator_vrf_root)
    - [New `get_builder_xmss_pubkey`](#new-get_builder_xmss_pubkey)
    - [New `get_attester_indices`](#new-get_attester_indices)
    - [New `get_attester_record`](#new-get_attester_record)
    - [Modified `get_active_validator_indices`](#modified-get_active_validator_indices)
    - [Modified `get_eligible_validator_indices`](#modified-get_eligible_validator_indices)
    - [New `get_reserve_validator_indices`](#new-get_reserve_validator_indices)
    - [New `get_total_reserve_balance`](#new-get_total_reserve_balance)
    - [Modified `get_beacon_proposer_indices`](#modified-get_beacon_proposer_indices)
    - [New `get_replaceable_validator_indices`](#new-get_replaceable_validator_indices)
    - [New `get_seat_effective_balance`](#new-get_seat_effective_balance)
    - [New `get_seat_holders`](#new-get_seat_holders)
    - [New `get_top_seat_candidates`](#new-get_top_seat_candidates)
    - [New `get_effective_balance_cap`](#new-get_effective_balance_cap)
    - [New `get_attestation_signature_count`](#new-get_attestation_signature_count)
    - [Modified `get_base_reward_per_increment`](#modified-get_base_reward_per_increment)
    - [New `get_validator_preregistration`](#new-get_validator_preregistration)
  - [Beacon state mutators](#beacon-state-mutators)
    - [Modified `initiate_validator_exit`](#modified-initiate_validator_exit)
    - [Modified `initiate_validator_consolidation`](#modified-initiate_validator_consolidation)
    - [Modified `initiate_builder_exit`](#modified-initiate_builder_exit)
    - [New `move_to_attesting_set`](#new-move_to_attesting_set)
    - [New `replace_attesting_validator`](#new-replace_attesting_validator)
    - [New `replace_smallest_attesting_validator`](#new-replace_smallest_attesting_validator)
    - [New `set_max_effective_balance`](#new-set_max_effective_balance)
    - [Modified `switch_to_compounding_validator`](#modified-switch_to_compounding_validator)
    - [New `increase_frozen_effective_balance`](#new-increase_frozen_effective_balance)
    - [New `remove_validator_preregistration`](#new-remove_validator_preregistration)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Modified `verify_block_signature`](#modified-verify_block_signature)
  - [Epoch processing](#epoch-processing)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [New `process_reserve_rewards`](#new-process_reserve_rewards)
    - [Modified `process_registry_updates`](#modified-process_registry_updates)
    - [New `prune_attester_records`](#new-prune_attester_records)
    - [New `process_seat_updates`](#new-process_seat_updates)
    - [New `exit_unseated_entrants`](#new-exit_unseated_entrants)
    - [Modified `apply_pending_deposit`](#modified-apply_pending_deposit)
    - [Modified `process_pending_consolidations`](#modified-process_pending_consolidations)
    - [Modified `process_effective_balance_updates`](#modified-process_effective_balance_updates)
    - [New `process_preregistration_expiry`](#new-process_preregistration_expiry)
  - [Block processing](#block-processing)
    - [Modified `process_block`](#modified-process_block)
    - [Modified `process_randao`](#modified-process_randao)
    - [Withdrawals](#withdrawals)
      - [Modified `get_validators_sweep_withdrawals`](#modified-get_validators_sweep_withdrawals)
    - [Parent execution payload](#parent-execution-payload)
      - [Modified `apply_parent_execution_payload`](#modified-apply_parent_execution_payload)
      - [Modified `process_parent_execution_payload`](#modified-process_parent_execution_payload)
    - [Execution payload](#execution-payload)
      - [Modified `get_execution_requests_list`](#modified-get_execution_requests_list)
      - [Modified `verify_execution_payload_envelope_signature`](#modified-verify_execution_payload_envelope_signature)
    - [Execution payload bid](#execution-payload-bid)
      - [Modified `verify_execution_payload_bid_signature`](#modified-verify_execution_payload_bid_signature)
      - [Modified `process_execution_payload_bid`](#modified-process_execution_payload_bid)
    - [Operations](#operations)
      - [Modified `process_operations`](#modified-process_operations)
      - [Modified `process_proposer_slashing`](#modified-process_proposer_slashing)
      - [Deposit requests](#deposit-requests)
        - [Modified `process_deposit_request`](#modified-process_deposit_request)
      - [Consolidation requests](#consolidation-requests)
        - [Modified `is_valid_switch_to_compounding_request`](#modified-is_valid_switch_to_compounding_request)
      - [Validator PQ registration requests](#validator-pq-registration-requests)
        - [Modified `process_validator_pq_registration_request`](#modified-process_validator_pq_registration_request)
      - [Validator preregistration requests](#validator-preregistration-requests)
        - [New `process_validator_preregistration_request`](#new-process_validator_preregistration_request)
      - [Voluntary exit requests](#voluntary-exit-requests)
        - [New `process_voluntary_exit_request`](#new-process_voluntary_exit_request)

<!-- mdformat-toc end -->

## Introduction

PQ is an emergency upgrade that moves the signatures of validators and builders
from BLS to leanXMSS, a hash-based signature scheme that a quantum computer
cannot break. It is the smallest change on top of Heze that does this, and
nothing else.

**Keys.** Validators and builders registered their XMSS public keys before the
upgrade, through the EIP-8483 registrations of Heze, which stay in the state.
From the upgrade on, every signature that a validator or builder makes is an
XMSS signature, verified against its registered key. A validator or builder that
did not register has no XMSS key, so it cannot sign. The BLS public key stays in
the registry as the name of a validator or builder, so execution layer requests
keep their formats. An active validator that did not register can still register
after the upgrade, with a key that no validator holds, until a later upgrade
removes registrations; it can propose or take a seat once the epoch after its
registration is finalized. Builders no longer register, and no validator changes
its key.

**RANDAO.** XMSS signatures are not unique, so a proposer could grind a
signature-based RANDAO reveal. A validator's registration therefore also holds
its VRF root, the root of a Merkle tree whose leaf for a slot commits to a
secret for that slot. Its RANDAO reveal is the secret for the slot with the
leaf's Merkle branch, a `VRFProof`, which the proposer committed to before the
upgrade. The branch holds only commitments, so it reveals no other secret.

**Exits.** A validator signs its voluntary exit with its XMSS key, and the
system contract verifies the signature, so the voluntary exit request it emits
as an execution layer request carries none. Anyone can submit a signed exit. The
block body no longer has `voluntary_exits`, since their BLS signatures could be
forged.

**Attestations.** XMSS has no aggregation. An attestation instead carries the
XMSS signatures of its attesters concatenated, in the order of their validator
indices, as in an indexed attestation. A block carries at most
`MAX_ATTESTATION_SIGNATURES_PER_BLOCK` attestation signatures, counting those of
its attester slashings. There are no aggregators: the proposer builds the
attestations of its block from the single attestations it receives.

**Attesting set.** Only the validators of the attesting set attest, which bounds
the signatures a slot needs. It has `MAX_ACTIVE_VALIDATORS` seats. The state
holds an attester record for each validator that holds a seat or is handing one
over: the epoch at which it joins the attesting set and the epoch at which it
leaves it. A validator attests while it is active and between those two epochs.
Everything that weighs votes, and every churn limit, counts only the attesting
set; only the base reward counts all active stake (see
`get_active_validator_indices`). An active validator outside the attesting set
is in the reserve. At the upgrade, the registered validators with the largest
effective balances form the attesting set, up to the cap. Every other validator
that stays is in the reserve: a registered validator beyond the cap or not yet
active, and a validator that did not register but was active and not exiting,
with an execution withdrawal address. A validator in the reserve is otherwise
active as before: a registered one proposes, any can be slashed, and each exits,
withdraws and consolidates as an active validator does. Its effective balance
does not rise. Each epoch the seats go to the registered validators with the
largest effective balances, in the attesting set or in the reserve, at the pace
of consolidation churn: a validator in the reserve takes a seat that an exit
frees, or that of a smaller attesting validator, which joins the reserve. Other
validators enter only by deposit, as described below. A validator in the reserve
is paid the attestation reward of a validator that attested, less
`1 / RESERVE_REWARD_QUOTIENT` of it.

**Deposits.** Deposits continue, but a new validator enters only by winning a
seat. As in EIP-8530, a deposit for a new validator names `XMSS_DEPOSIT_PREFIX`
followed by its XMSS public key, and the first 32 bytes of its signature field
are its VRF root. When the deposit is applied, the new validator is registered
if its key is not already registered and it holds at least
`MIN_ACTIVATION_BALANCE`; otherwise it is exited at once, so that the validator
sweep refunds it, as is a new validator named by a BLS public key. Once its
eligibility epoch is finalized, as for an activation before the upgrade, it
takes a seat in the epoch's seat update if its effective balance ranks it among
the seats, and is activated as it joins the attesting set. Otherwise it is
exited and refunded. A top-up is credited. A top-up to a registered validator of
the reserve that neither holds a seat nor is handing one over makes it enter at
once, in place of the smallest attesting validator, when the effective balance
its balance gives is larger; otherwise the effective balance of an active
validator without a seat does not rise, so the sweep withdraws the top-up. A
deposit carries no signature, so anyone who sees a deposit for a new XMSS public
key can get a deposit for the same key with its own withdrawal credentials
applied first; the later deposit then tops up that validator. As in EIP-8530,
only a preregistration, described below, protects against this, so a deposit
made without one stays exposed. Builder deposits continue as before. A builder
created after the upgrade has no XMSS key, so it cannot bid; its builder exit
request still withdraws it.

**Preregistrations.** As in EIP-8205, the holder of a key can first bind the key
to its withdrawal credentials and VRF root, with a preregistration signed by the
key. The system contract verifies the signature, so the preregistration request
it emits carries none. While the binding is active, a deposit for the key is
discarded unless it matches the binding, and the deposit that matches consumes
it. Builders do not preregister, since a builder created after the upgrade
cannot bid.

**Removed.** Sync committees are removed, since their aggregate signatures are
BLS signatures, and with them the light client protocol, which this upgrade does
not replace. `BLSToExecutionChange` is removed, because its BLS signature could
be forged. Blocks no longer carry payload attestations, whose aggregate
signatures are BLS signatures; the payload timeliness committee, reduced to
`PTC_SIZE_PQ` members, still broadcasts its votes, which fork choice uses as
before.

*Note*: This specification is built upon [Heze](../../heze/beacon-chain.md).

## Types

### New `XMSSPubkey`

*[New in PQ]*

```python
class XMSSPubkey(Bytes32):
    """
    A leanXMSS public key.
    """
```

### New `XMSSSignature`

*[New in PQ]*

```python
class XMSSSignature(ByteVector):
    """
    A leanXMSS signature, which carries the index of the leaf it was made at.
    """

    LENGTH = XMSS_SIGNATURE_SIZE
```

### New `XMSSSignatures`

*[New in PQ]*

```python
class XMSSSignatures(ByteList):
    """
    The XMSS signatures of the participants of an attestation, concatenated.
    """

    LIMIT = MAX_VALIDATORS_PER_COMMITTEE * MAX_COMMITTEES_PER_SLOT * XMSS_SIGNATURE_SIZE
```

### New `VRFProof`

*[New in PQ]*

```python
class VRFProof(Vector[Bytes32]):
    """
    A secret committed to by a leaf of the tree under a validator's VRF root,
    followed by the leaf's Merkle branch.
    """

    LENGTH = VRF_TREE_DEPTH + 1
```

### New `ValidatorPreregistrationRequests`

*[New in PQ:EIP8205]*

```python
class ValidatorPreregistrationRequests(ProgressiveList[ValidatorPreregistrationRequest]):
    """
    The validator preregistration requests pertaining to a single execution
    payload.
    """

    LIMIT = MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD
```

### New `ValidatorPreregistrations`

*[New in PQ:EIP8205]*

```python
class ValidatorPreregistrations(ProgressiveList[ValidatorPreregistration]):
    """
    The validator preregistrations stored in the beacon state.
    """

    LIMIT = None
```

### New `AttesterRecords`

*[New in PQ]*

```python
class AttesterRecords(ProgressiveList[AttesterRecord]):
    """
    The attester records stored in the beacon state.
    """

    LIMIT = None
```

### New `VoluntaryExitRequests`

*[New in PQ]*

```python
class VoluntaryExitRequests(ProgressiveList[VoluntaryExitRequest]):
    """
    The voluntary exit requests pertaining to a single execution payload.
    """

    LIMIT = MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD
```

### Modified `PayloadTimelinessCommittee`

*[Modified in PQ]*

```python
class PayloadTimelinessCommittee(Vector[ValidatorIndex]):
    """
    The payload timeliness committee of a slot.
    """

    # [Modified in PQ]
    LENGTH = PTC_SIZE_PQ
```

## Constants

### XMSS

*[New in PQ]*

| Name                   | Value                      |
| ---------------------- | -------------------------- |
| `XMSS_SIGNATURE_SIZE`  | `Uint64(2404)`             |
| `XMSS_RESERVED_LEAVES` | `Uint64(2**15)` (= 32,768) |

*Note*: The leaves below `XMSS_RESERVED_LEAVES` are reserved for the messages
that system contracts verify: the proof of possession of an EIP-8483
registration at leaf 0, preregistrations and voluntary exits. The value must
match the range those contracts use.

### VRF

*[New in PQ]*

| Name              | Value         |
| ----------------- | ------------- |
| `VRF_TREE_DEPTH`  | `Uint64(31)`  |
| `VRF_LEAF_DOMAIN` | `b"VRF_LEAF"` |

### Deposits

*[New in PQ]*

| Name                  | Value       |
| --------------------- | ----------- |
| `XMSS_DEPOSIT_PREFIX` | `Bytes16()` |

*Note*: A compressed BLS public key always has the top bit of its first byte
set, so no BLS public key starts with `XMSS_DEPOSIT_PREFIX`.

### Execution-layer triggered requests

*[New in PQ:EIP8205]*

| Name                                     | Value            |
| ---------------------------------------- | ---------------- |
| `VALIDATOR_PREREGISTRATION_REQUEST_TYPE` | `Bytes1("0x07")` |

*[New in PQ]*

| Name                          | Value            |
| ----------------------------- | ---------------- |
| `VOLUNTARY_EXIT_REQUEST_TYPE` | `Bytes1("0x09")` |

## Presets

### Misc

*[New in PQ]*

| Name          | Value                  |
| ------------- | ---------------------- |
| `PTC_SIZE_PQ` | `Uint64(2**7)` (= 128) |

### Gwei values

*[New in PQ]*

| Name                       | Value                                       |
| -------------------------- | ------------------------------------------- |
| `MAX_EFFECTIVE_BALANCE_PQ` | `Gwei(2**13 * 10**9)` (= 8,192,000,000,000) |

*Note*: A validator with compounding withdrawal credentials can choose a maximum
effective balance up to `MAX_EFFECTIVE_BALANCE_PQ` in bytes 1 and 2 of its
credentials, see
[`get_max_effective_balance`](#modified-get_max_effective_balance). Every other
one keeps `MAX_EFFECTIVE_BALANCE_ELECTRA`.

### Max operations per block

*[New in PQ]*

| Name                                   | Value                     |
| -------------------------------------- | ------------------------- |
| `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` | `Uint64(2**10)` (= 1,024) |

*Note*: `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` is two slots of a full active
set, `2 * MAX_ACTIVE_VALIDATORS // SLOTS_PER_EPOCH` on mainnet, so a block after
a missed slot carries both slots' attestations. It bounds the attestation
signatures of a block, those of attester slashings included, to about 2.35 MiB,
however votes split across heads. `MAX_ATTESTATIONS_ELECTRA` attestations leave
room for several distinct votes per slot in such a block.

### Execution

*[New in PQ]*

| Name                                      | Value                 |
| ----------------------------------------- | --------------------- |
| `MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD` | `Uint64(2**4)` (= 16) |

*[New in PQ:EIP8205]*

| Name                                                 | Value                       |
| ---------------------------------------------------- | --------------------------- |
| `MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD` | `Uint64(2**6)` (= 64)       |
| `VALIDATOR_PREREGISTRATIONS_LIMIT`                   | `Uint64(2**19)` (= 524,288) |
| `PREREGISTRATION_EXPIRY_EPOCHS`                      | `Epoch(2**13)` (= 8,192)    |

## Configs

### Time parameters

*[New in PQ]*

| Name                                           | Value                     |
| ---------------------------------------------- | ------------------------- |
| `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` | `Epoch(2**14)` (= 16,384) |

### Active set

*[New in PQ]*

| Name                      | Value                      |
| ------------------------- | -------------------------- |
| `MAX_ACTIVE_VALIDATORS`   | `Uint64(2**14)` (= 16,384) |
| `RESERVE_REWARD_QUOTIENT` | `Uint64(10)`               |

*Note*: A validator in the reserve earns the attestation reward of a validator
that attested, less `1 / RESERVE_REWARD_QUOTIENT` of it, 9/10 of it with 10.
Holding a seat adds the rest. Proposer rewards and execution layer fees go to
the registered validators of the reserve and the attesting set alike.

## Containers

### Modified containers

#### `Attestation`

*[Modified in PQ]*

*Note*: `signature` holds one XMSS signature for each attester, in the order of
their validator indices, so that `get_indexed_attestation` passes it on to the
`IndexedAttestation` unchanged. Bytes beyond the signatures of the attesters
fail the length check of `is_valid_indexed_attestation`.

```python
class Attestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=4)

    aggregation_bits: AggregationBits
    data: AttestationData
    # [Modified in PQ]
    signature: XMSSSignatures
    committee_bits: CommitteeBits
```

#### `IndexedAttestation`

*[Modified in PQ]*

*Note*: `signature` holds one XMSS signature for each of `attesting_indices`, in
the same order.

```python
class IndexedAttestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=3)

    attesting_indices: AttestingIndices
    data: AttestationData
    # [Modified in PQ]
    signature: XMSSSignatures
```

#### `SingleAttestation`

*[Modified in PQ]*

```python
class SingleAttestation(Container):
    committee_index: CommitteeIndex
    attester_index: ValidatorIndex
    data: AttestationData
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `BeaconBlockBody`

*[Modified in PQ]*

```python
class BeaconBlockBody(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=13, gaps=(1, 6, 7, 8, 9, 11))

    # [Modified in PQ]
    randao_reveal: VRFProof
    graffiti: Bytes32
    proposer_slashings: ProposerSlashings
    attester_slashings: AttesterSlashings
    attestations: Attestations
    # [Modified in PQ]
    # Removed `voluntary_exits`
    # [Modified in PQ]
    # Removed `sync_aggregate`
    # [Modified in PQ]
    # Removed `bls_to_execution_changes`
    signed_execution_payload_bid: SignedExecutionPayloadBid
    # [Modified in PQ]
    # Removed `payload_attestations`
    parent_execution_requests: ExecutionRequests
```

#### `ExecutionRequests`

*[Modified in PQ]*

```python
class ExecutionRequests(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=9)

    deposits: DepositRequests
    withdrawals: WithdrawalRequests
    consolidations: ConsolidationRequests
    builder_deposits: BuilderDepositRequests
    builder_exits: BuilderExitRequests
    validator_pq_registrations: ValidatorPQRegistrationRequests
    builder_pq_registrations: BuilderPQRegistrationRequests
    # [New in PQ]
    voluntary_exits: VoluntaryExitRequests
    # [New in PQ:EIP8205]
    validator_preregistrations: ValidatorPreregistrationRequests
```

#### `BeaconState`

*[Modified in PQ]*

*Note*: `validator_pq_registrations` and `builder_pq_registrations` hold the
XMSS public keys of the validators and builders that registered, and of the
validators that entered by deposit after the upgrade, which every signature
after the upgrade is verified against, and the VRF roots of the validators.
`attester_records` holds one record for each validator that holds a seat in the
attesting set, is handing one over, or handed one over in the previous epoch,
and none for any other validator. Records that no longer attest at the previous
epoch are pruned at the start of `process_registry_updates`, before any seat is
written, so that a state can still compute the committees of the epoch before
its previous one, which fast confirmation reads. At most `MAX_ACTIVE_VALIDATORS`
validators hold a seat, and at most `MAX_ACTIVE_VALIDATORS` attest at any epoch:
a validator takes a free seat at a consolidation epoch, which is no earlier than
any epoch at which a validator hands its seat over, since those are earlier
consolidation epochs. Records are written only in epoch processing, and after
pruning a record that began by the previous epoch attests at it. Every other
record begins later and either holds a seat, or held one when the previous
epoch's processing ended and its validator exits at the current epoch. There are
at most `MAX_ACTIVE_VALIDATORS` of each kind, so at most
`3 * MAX_ACTIVE_VALIDATORS` in all. This assumes that every consolidation epoch
is before `FAR_FUTURE_EPOCH`, as it is in any realistic run; otherwise a
replaced validator would keep its seat.

```python
class BeaconState(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=50, gaps=(8, 9, 10, 22, 23, 28))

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
    # [Modified in PQ]
    # Removed `current_sync_committee`
    # [Modified in PQ]
    # Removed `next_sync_committee`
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
    validator_pq_registrations: ValidatorPQRegistrations
    builder_pq_registrations: BuilderPQRegistrations
    # [New in PQ:EIP8205]
    validator_preregistrations: ValidatorPreregistrations
    # [New in PQ]
    attester_records: AttesterRecords
```

#### `PayloadAttestationMessage`

*[Modified in PQ]*

```python
class PayloadAttestationMessage(Container):
    validator_index: ValidatorIndex
    data: PayloadAttestationData
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedBeaconBlock`

*[Modified in PQ]*

```python
class SignedBeaconBlock(Container):
    message: BeaconBlock
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedBeaconBlockHeader`

*[Modified in PQ]*

```python
class SignedBeaconBlockHeader(Container):
    message: BeaconBlockHeader
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedExecutionPayloadBid`

*[Modified in PQ]*

```python
class SignedExecutionPayloadBid(Container):
    message: ExecutionPayloadBid
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedExecutionPayloadEnvelope`

*[Modified in PQ]*

```python
class SignedExecutionPayloadEnvelope(Container):
    message: ExecutionPayloadEnvelope
    # [Modified in PQ]
    signature: XMSSSignature
```

### New containers

#### `ValidatorPreregistrationRequest`

*[New in PQ:EIP8205]*

*Note*: Before it emits a request, the system contract verifies that the binding
is signed by `pubkey`. The request therefore carries no signature.

```python
class ValidatorPreregistrationRequest(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    vrf_root: Root
```

#### `ValidatorPreregistration`

*[New in PQ:EIP8205]*

*Note*: `expiry_epoch` is the absolute deadline computed when the
preregistration is stored. A later change to `PREREGISTRATION_EXPIRY_EPOCHS`
therefore affects only newly stored records.

```python
class ValidatorPreregistration(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    vrf_root: Root
    expiry_epoch: Epoch
```

#### `AttesterRecord`

*[New in PQ]*

*Note*: A validator attests from `attester_activation_epoch` until
`attester_exit_epoch`, while it is active. These are separate from the
validator's own `activation_epoch` and `exit_epoch`, which keep their meaning. A
record with `attester_exit_epoch` at `FAR_FUTURE_EPOCH` holds a seat; one with
an earlier `attester_exit_epoch` hands its seat over at that epoch.

```python
class AttesterRecord(Container):
    validator_index: ValidatorIndex
    attester_activation_epoch: Epoch
    attester_exit_epoch: Epoch
```

#### `VoluntaryExitRequest`

*[New in PQ]*

*Note*: Before it emits a request, the system contract verifies that the exit is
signed by `pubkey`. The request therefore carries no signature.

```python
class VoluntaryExitRequest(Container):
    pubkey: XMSSPubkey
```

## Helpers

### Crypto

#### New `xmss_sign`

*[New in PQ]*

*Note*: An XMSS key can sign once at each leaf. A signer must never sign two
messages at the same leaf, see the
[honest validator guide](./validator.md#protection-best-practices).

```python
def xmss_sign(privkey: Bytes32, leaf_index: Uint64, message: Bytes32) -> XMSSSignature:
    """
    Return the signature of ``message`` at ``leaf_index``.
    """
    return XMSSSignature(xmss.Sign(privkey, leaf_index, message))
```

#### New `xmss_verify`

*[New in PQ]*

*Note*: No signature at a reserved leaf is accepted. Those leaves sign the
messages that system contracts verify, such as the proof of possession at leaf
0, which are public and often made with other tools than the validator client,
so a second message signed at one of them would let anyone forge signatures at
it.

```python
def xmss_verify(pubkey: XMSSPubkey, message: Bytes32, signature: XMSSSignature) -> bool:
    """
    Return ``True`` only if ``signature`` is a signature of ``message`` by
    ``pubkey`` at the leaf that ``signature`` carries, which is not reserved.
    """
    # [New in PQ]
    if xmss.LeafIndex(signature) < XMSS_RESERVED_LEAVES:
        return False
    return xmss.Verify(pubkey, message, signature)
```

### Misc

#### New `bytes_to_uint16`

*[New in PQ]*

```python
def bytes_to_uint16(data: bytes) -> Uint16:
    """
    Return the integer deserialization of ``data`` interpreted as ``ENDIANNESS``-endian.
    """
    return Uint16(int.from_bytes(data, ENDIANNESS))
```

#### Modified `compute_balance_weighted_selection`

*[Modified in PQ]*

*Note*: Proposers and the payload timeliness committee are drawn in proportion
to effective balances up to `MAX_EFFECTIVE_BALANCE_PQ`.

```python
def compute_balance_weighted_selection(
    state: BeaconState,
    indices: Sequence[ValidatorIndex],
    seed: Bytes32,
    size: Uint64,
    shuffle_indices: bool,
) -> Sequence[ValidatorIndex]:
    """
    Return ``size`` indices sampled by effective balance, using ``indices``
    as candidates. If ``shuffle_indices`` is ``True``, candidate indices
    are themselves sampled from ``indices`` by shuffling it, otherwise
    ``indices`` is traversed in order. The returned list can contain duplicates.
    """
    MAX_RANDOM_VALUE = 2**16 - 1
    total = Uint64(len(indices))
    assert total > 0
    effective_balances = [state.validators[index].effective_balance for index in indices]
    selected: list[ValidatorIndex] = []
    i = Uint64(0)
    while len(selected) < size:
        offset = i % 16 * 2
        if offset == 0:
            random_bytes = sha256(seed + uint_to_bytes(i // 16))
        next_index = i % total
        if shuffle_indices:
            next_index = compute_shuffled_index(next_index, total, seed)
        weight = effective_balances[next_index] * MAX_RANDOM_VALUE
        random_value = bytes_to_uint64(random_bytes[offset : offset + 2])
        # [Modified in PQ]
        threshold = MAX_EFFECTIVE_BALANCE_PQ * random_value
        if weight >= threshold:
            selected.append(indices[next_index])
        i += 1
    return selected
```

#### Modified `compute_ptc`

*[Modified in PQ]*

```python
def compute_ptc(state: BeaconState, slot: Slot) -> PayloadTimelinessCommittee:
    """
    Get the payload timeliness committee, with possible duplicates, for the given ``slot``.
    """
    epoch = compute_epoch_at_slot(slot)
    seed = sha256(get_seed(state, epoch, DOMAIN_PTC_ATTESTER) + uint_to_bytes(slot))
    indices: list[ValidatorIndex] = []
    # Concatenate all committees for this slot in order
    committees_per_slot = get_committee_count_per_slot(state, epoch)
    for i in range(committees_per_slot):
        committee = get_beacon_committee(state, slot, CommitteeIndex(i))
        indices.extend(committee)
    return PayloadTimelinessCommittee(
        data=compute_balance_weighted_selection(
            state,
            indices,
            seed,
            # [Modified in PQ]
            size=PTC_SIZE_PQ,
            shuffle_indices=False,
        )
    )
```

#### New `compute_vrf_leaf`

*[New in PQ]*

*Note*: A leaf commits to its index as well as its secret, so no two leaves of a
tree are the same, even if its secrets repeat. A validator cannot save work by
repeating a small subtree in place of computing the whole tree.

```python
def compute_vrf_leaf(secret: Bytes32, index: Uint64) -> Bytes32:
    """
    Return the leaf at ``index`` of a VRF tree, which commits to ``secret``.
    """
    return keccak256(VRF_LEAF_DOMAIN + secret + uint_to_bytes(index))
```

### Predicates

#### Modified `get_max_effective_balance`

*[Modified in PQ]*

*Note*: Bytes 1 and 2 of compounding withdrawal credentials hold the maximum
effective balance in ETH, little-endian, as in EIP-8148. Zero, which a switch to
compounding credentials leaves, and any value outside
`[MIN_ACTIVATION_BALANCE, MAX_EFFECTIVE_BALANCE_PQ]` mean
`MAX_EFFECTIVE_BALANCE_ELECTRA`, so those validators keep their credentials and
their sweep. A deposit can choose the value, including one made before the
upgrade, which takes effect from it, an EIP-7251 switch request sets it to
`MAX_EFFECTIVE_BALANCE_PQ`, and so does the upgrade for a validator it merges
above `MAX_EFFECTIVE_BALANCE_ELECTRA`. Every reader of the maximum effective
balance goes through this function, so the effective balance changes only in
`process_effective_balance_updates`, as before.

```python
def get_max_effective_balance(validator: Validator) -> Gwei:
    """
    Get max effective balance for ``validator``.
    """
    if has_compounding_withdrawal_credential(validator):
        # [New in PQ]
        increments = bytes_to_uint16(validator.withdrawal_credentials[1:3])
        max_effective_balance = Gwei(increments) * EFFECTIVE_BALANCE_INCREMENT
        if MIN_ACTIVATION_BALANCE <= max_effective_balance <= MAX_EFFECTIVE_BALANCE_PQ:
            return max_effective_balance
        return MAX_EFFECTIVE_BALANCE_ELECTRA
    else:
        return MIN_ACTIVATION_BALANCE
```

#### New `is_valid_vrf_proof`

*[New in PQ]*

```python
def is_valid_vrf_proof(
    state: BeaconState,
    validator_index: ValidatorIndex,
    slot: Slot,
    proof: VRFProof,
) -> bool:
    """
    Check that ``proof`` reveals the secret that the leaf at index ``slot`` of
    the tree under the VRF root of the validator at ``validator_index`` commits
    to.
    """
    value = compute_vrf_leaf(proof[0], Uint64(slot))
    for height in range(VRF_TREE_DEPTH):
        if slot // (2**height) % 2:
            value = keccak256(proof[height + 1] + value)
        else:
            value = keccak256(value + proof[height + 1])
    return value == get_validator_vrf_root(state, validator_index)
```

#### Modified `is_valid_indexed_attestation`

*[Modified in PQ]*

```python
def is_valid_indexed_attestation(
    state: BeaconState, indexed_attestation: IndexedAttestation
) -> bool:
    """
    Check if ``indexed_attestation`` is not empty, has sorted and unique indices and has a valid signature for each index.
    """
    # Verify indices are sorted and unique
    indices = indexed_attestation.attesting_indices
    if len(indices) == 0 or list(indices) != sorted(set(indices)):
        return False
    # [Modified in PQ]
    # Verify one signature for each index
    if len(indexed_attestation.signature) != len(indices) * XMSS_SIGNATURE_SIZE:
        return False
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, indexed_attestation.data.target.epoch)
    signing_root = compute_signing_root(indexed_attestation.data, domain)
    for i, index in enumerate(indices):
        signature = XMSSSignature(
            indexed_attestation.signature[i * XMSS_SIGNATURE_SIZE : (i + 1) * XMSS_SIGNATURE_SIZE]
        )
        if not xmss_verify(get_validator_xmss_pubkey(state, index), signing_root, signature):
            return False
    return True
```

#### New `is_attesting_validator`

*[New in PQ]*

```python
def is_attesting_validator(state: BeaconState, index: ValidatorIndex, epoch: Epoch) -> bool:
    """
    Check if the validator at ``index`` is in the attesting set at ``epoch``.
    """
    if index not in get_attester_indices(state):
        return False
    record = get_attester_record(state, index)
    return (
        is_active_validator(state.validators[index], epoch)
        and record.attester_activation_epoch <= epoch < record.attester_exit_epoch
    )
```

#### New `is_reserve_validator`

*[New in PQ]*

*Note*: Every exit epoch and every attester record epoch is set for a later
epoch, so a validator joins or leaves the reserve only at an epoch boundary, and
the stake the base reward counts does not change within an epoch.

```python
def is_reserve_validator(state: BeaconState, index: ValidatorIndex, epoch: Epoch) -> bool:
    """
    Check if the validator at ``index`` is in the reserve at ``epoch``.
    """
    validator = state.validators[index]
    return is_active_validator(validator, epoch) and not is_attesting_validator(state, index, epoch)
```

#### New `is_registered_validator`

*[New in PQ]*

```python
def is_registered_validator(state: BeaconState, index: ValidatorIndex) -> bool:
    """
    Check if the validator at ``index`` has an XMSS key.
    """
    return index in [
        registration.validator_index for registration in state.validator_pq_registrations
    ]
```

#### New `has_seat`

*[New in PQ]*

*Note*: A validator holds a seat from when its record is written until its exit
epoch, unless it hands the seat over.

```python
def has_seat(state: BeaconState, index: ValidatorIndex) -> bool:
    """
    Check if the validator at ``index`` holds a seat in the attesting set.
    """
    if index not in get_attester_indices(state):
        return False
    record = get_attester_record(state, index)
    return (
        record.attester_exit_epoch == FAR_FUTURE_EPOCH
        and get_current_epoch(state) < state.validators[index].exit_epoch
    )
```

#### New `is_refill_candidate`

*[New in PQ]*

*Note*: A validator in the reserve without an attester record neither holds a
seat nor is handing one over. A replaced validator has its record until two
epochs after it hands its seat over, so it is not a refill candidate before
then. As for an activation before the upgrade, its eligibility epoch must be
finalized, so that its index exists at the finalized checkpoint.

```python
def is_refill_candidate(state: BeaconState, index: ValidatorIndex) -> bool:
    """
    Check if the validator at ``index`` is a registered validator of the
    reserve without an attester record.
    """
    validator = state.validators[index]
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return False
    if not is_registered_validator(state, index):
        return False
    if index in get_attester_indices(state):
        return False
    if validator.activation_eligibility_epoch > state.finalized_checkpoint.epoch:
        return False
    return is_active_validator(validator, get_current_epoch(state))
```

#### New `is_seat_candidate`

*[New in PQ]*

*Note*: The seat candidates are the validators that hold a seat and have not
begun to exit, the refill candidates, and the validators that entered by
deposit. Each but a holder needs its eligibility epoch finalized, so every
validator that takes a seat has an index that exists at the finalized
checkpoint. Each needs `MIN_ACTIVATION_BALANCE`, so that it is not ejected once
it attests.

```python
def is_seat_candidate(state: BeaconState, index: ValidatorIndex) -> bool:
    """
    Check if the validator at ``index`` can compete for a seat.
    """
    validator = state.validators[index]
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return False
    if validator.effective_balance < MIN_ACTIVATION_BALANCE:
        return False
    if has_seat(state, index) or is_refill_candidate(state, index):
        return True
    # A validator that entered by deposit, once its entry is finalized
    return is_registered_validator(state, index) and is_eligible_for_activation(state, validator)
```

### Beacon state accessors

#### New `get_validator_xmss_pubkey`

*[New in PQ]*

*Note*: A validator that did not register has no XMSS public key. It gets the
zero key, which no signature verifies against.

```python
def get_validator_xmss_pubkey(state: BeaconState, index: ValidatorIndex) -> XMSSPubkey:
    """
    Return the XMSS public key that the validator at ``index`` registered.
    """
    for registration in state.validator_pq_registrations:
        if registration.validator_index == index:
            return XMSSPubkey(registration.pq_data[:32])
    return XMSSPubkey()
```

#### New `get_validator_vrf_root`

*[New in PQ]*

*Note*: A validator that did not register has no VRF root. It gets the zero
root, which no proof verifies against.

```python
def get_validator_vrf_root(state: BeaconState, index: ValidatorIndex) -> Root:
    """
    Return the VRF root that the validator at ``index`` registered.
    """
    for registration in state.validator_pq_registrations:
        if registration.validator_index == index:
            return Root(registration.pq_data[32:])
    return Root()
```

#### New `get_builder_xmss_pubkey`

*[New in PQ]*

*Note*: A builder that did not register has no XMSS public key. It gets the zero
key, which no signature verifies against.

```python
def get_builder_xmss_pubkey(state: BeaconState, builder_index: BuilderIndex) -> XMSSPubkey:
    """
    Return the XMSS public key that the builder at ``builder_index`` registered.
    """
    builder_pubkey = state.builders[builder_index].pubkey
    for registration in state.builder_pq_registrations:
        if registration.builder_pubkey == builder_pubkey:
            return XMSSPubkey(registration.pq_data)
    return XMSSPubkey()
```

#### New `get_attester_indices`

*[New in PQ]*

*Note*: A validator has at most one attester record.

```python
def get_attester_indices(state: BeaconState) -> Sequence[ValidatorIndex]:
    """
    Return the indices of the validators that have an attester record.
    """
    return [record.validator_index for record in state.attester_records]
```

#### New `get_attester_record`

*[New in PQ]*

```python
def get_attester_record(state: BeaconState, index: ValidatorIndex) -> AttesterRecord:
    """
    Return the attester record of the validator at ``index``, which has one.
    """
    return state.attester_records[get_attester_indices(state).index(index)]
```

#### Modified `get_active_validator_indices`

*[Modified in PQ]*

*Note*: The active validators that committees and every total of active stake
count are those of the attesting set, in the order of their indices. One rule
follows. Everything that weighs votes counts the attesting set: committees, the
payload timeliness committee, justification, fork choice, builder payments,
participation in attestation rewards, the inactivity leak and the denominator of
the proportional slashing penalty. So does every churn limit, and with it the
weak subjectivity period, since churn bounds how fast the attesting set changes.
Only the base reward counts all active stake, so that issuance follows the curve
over it. `is_active_validator` keeps its meaning, so a validator in the reserve
is still active, as before, for proposals, slashings, ejection, exits,
withdrawals and consolidations. Its exits, partial withdrawals and
consolidations consume the same churn, although they do not change the attesting
set, which is conservative for the weak subjectivity period, and keeps a
validator of the reserve, which is paid for less work, no more liquid than an
attesting one. This is accepted, although a large exit wave of the reserve then
queues the exits of attesting validators behind it. A slashed validator of the
reserve adds its effective balance to `state.slashings` as any other, so it
raises the proportional penalty of every validator slashed in the same period,
measured against the stake of the attesting set.

```python
def get_active_validator_indices(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
    """
    Return the sequence of attesting validator indices at ``epoch``.
    """
    # [Modified in PQ]
    return sorted(
        record.validator_index
        for record in state.attester_records
        if is_attesting_validator(state, record.validator_index, epoch)
    )
```

#### Modified `get_eligible_validator_indices`

*[Modified in PQ]*

```python
def get_eligible_validator_indices(state: BeaconState) -> Sequence[ValidatorIndex]:
    previous_epoch = get_previous_epoch(state)
    # [New in PQ]
    attesting_indices = set(get_active_validator_indices(state, previous_epoch))
    return [
        ValidatorIndex(index)
        for index, validator in enumerate(state.validators)
        # [Modified in PQ]
        if index in attesting_indices
        or (validator.slashed and previous_epoch + 1 < validator.withdrawable_epoch)
    ]
```

#### New `get_reserve_validator_indices`

*[New in PQ]*

```python
def get_reserve_validator_indices(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
    """
    Return the indices of the validators in the reserve at ``epoch``.
    """
    attesting_indices = set(get_active_validator_indices(state, epoch))
    return [
        ValidatorIndex(index)
        for index, validator in enumerate(state.validators)
        if is_active_validator(validator, epoch) and index not in attesting_indices
    ]
```

#### New `get_total_reserve_balance`

*[New in PQ]*

```python
def get_total_reserve_balance(state: BeaconState) -> Gwei:
    """
    Return the combined effective balance of the validators in the reserve
    at the current epoch.
    """
    return Gwei(
        sum(
            state.validators[index].effective_balance
            for index in get_reserve_validator_indices(state, get_current_epoch(state))
        )
    )
```

#### Modified `get_beacon_proposer_indices`

*[Modified in PQ]*

*Note*: Proposers are drawn by effective balance from the active validators that
registered, so from the attesting set and the registered validators of the
reserve. A validator that did not register has no key to sign a block with.

```python
def get_beacon_proposer_indices(state: BeaconState, epoch: Epoch) -> ProposerIndices:
    """
    Return the proposer indices for the given ``epoch``.
    """
    # [New in PQ]
    registered = {registration.validator_index for registration in state.validator_pq_registrations}
    indices = [
        ValidatorIndex(index)
        for index, validator in enumerate(state.validators)
        # [Modified in PQ]
        if is_active_validator(validator, epoch)
        and ValidatorIndex(index) in registered
        and not validator.slashed
        # [New in PQ]
        # A late registration proposes once it is finalized
        and validator.activation_eligibility_epoch <= state.finalized_checkpoint.epoch
    ]
    seed = get_seed(state, epoch, DOMAIN_BEACON_PROPOSER)
    return compute_proposer_indices(state, epoch, seed, indices)
```

#### New `get_replaceable_validator_indices`

*[New in PQ]*

*Note*: Only an attesting validator that holds its seat and is not exiting can
be replaced.

```python
def get_replaceable_validator_indices(state: BeaconState) -> Sequence[ValidatorIndex]:
    """
    Return the indices of the attesting validators that a new validator can
    replace.
    """
    current_epoch = get_current_epoch(state)
    return [
        index
        for index in get_active_validator_indices(state, current_epoch)
        if has_seat(state, index) and state.validators[index].exit_epoch == FAR_FUTURE_EPOCH
    ]
```

#### New `get_seat_effective_balance`

*[New in PQ]*

*Note*: The effective balance of an active validator without a seat does not
rise, so its balance can hold more than it. This is the effective balance it has
once it takes a seat, which the churn books: the larger of its effective balance
and the one its balance gives.

```python
def get_seat_effective_balance(state: BeaconState, index: ValidatorIndex) -> Gwei:
    """
    Return the effective balance that the validator at ``index`` has once it
    takes a seat.
    """
    validator = state.validators[index]
    balance = state.balances[index]
    return max(
        validator.effective_balance,
        min(balance - balance % EFFECTIVE_BALANCE_INCREMENT, get_max_effective_balance(validator)),
    )
```

#### New `get_seat_holders`

*[New in PQ]*

```python
def get_seat_holders(state: BeaconState) -> Sequence[ValidatorIndex]:
    """
    Return the validators that hold a seat in the attesting set.
    """
    return [
        record.validator_index
        for record in state.attester_records
        if has_seat(state, record.validator_index)
    ]
```

#### New `get_top_seat_candidates`

*[New in PQ]*

*Note*: An exiting holder keeps its seat until its exit epoch, since its
departure is already charged to exit churn at that epoch, so the candidates
compete for the other seats. They rank by effective balance, largest first; on a
tie a holder ranks before a newcomer, then the lowest index first. Effective
balance hysteresis keeps seats from changing hands when a balance dips by less
than an increment. The effective balance of a validator in the reserve does not
fall with penalties, so a holder whose effective balance falls an increment, as
after a few days offline, ranks below a candidate of the reserve that holds the
balance it had.

```python
def get_top_seat_candidates(state: BeaconState) -> Sequence[ValidatorIndex]:
    """
    Return the seat candidates that win the seats not held by exiting
    validators, best first.
    """
    holders = get_seat_holders(state)
    exiting = [index for index in holders if state.validators[index].exit_epoch != FAR_FUTURE_EPOCH]
    seats = MAX_ACTIVE_VALIDATORS - min(len(exiting), MAX_ACTIVE_VALIDATORS)
    candidates = [
        ValidatorIndex(index)
        for index in range(len(state.validators))
        if is_seat_candidate(state, ValidatorIndex(index))
    ]
    candidates.sort(
        key=lambda index: (
            MAX_EFFECTIVE_BALANCE_PQ - state.validators[index].effective_balance,
            index not in holders,
            index,
        )
    )
    return candidates[:seats]
```

#### New `get_effective_balance_cap`

*[New in PQ]*

*Note*: The effective balance of an active validator without a seat, in the
reserve or handing its seat over, can fall but not rise, and the sweep withdraws
its balance above it, as above the maximum effective balance of any other
validator. Capital added to the reserve earns nothing there and is withdrawn.

```python
def get_effective_balance_cap(state: BeaconState, index: ValidatorIndex) -> Gwei:
    """
    Return the largest effective balance that the validator at ``index`` can
    have, above which the sweep withdraws its balance.
    """
    validator = state.validators[index]
    if is_active_validator(validator, get_current_epoch(state)) and not has_seat(state, index):
        return validator.effective_balance
    return get_max_effective_balance(validator)
```

#### New `get_attestation_signature_count`

*[New in PQ]*

```python
def get_attestation_signature_count(body: BeaconBlockBody) -> Uint64:
    """
    Return the number of attestation signatures that ``body`` carries, in its
    attestations and its attester slashings.
    """
    return Uint64(
        sum(get_set_bit_count(attestation.aggregation_bits) for attestation in body.attestations)
        + sum(
            len(attester_slashing.attestation_1.attesting_indices)
            + len(attester_slashing.attestation_2.attesting_indices)
            for attester_slashing in body.attester_slashings
        )
    )
```

#### Modified `get_base_reward_per_increment`

*[Modified in PQ]*

*Note*: This is the one total over all active stake (see
`get_active_validator_indices`), so moving a validator to the reserve changes no
other validator's base reward.

```python
def get_base_reward_per_increment(state: BeaconState) -> Gwei:
    return Gwei(
        EFFECTIVE_BALANCE_INCREMENT
        * BASE_REWARD_FACTOR
        # [Modified in PQ]
        // integer_squareroot(get_total_active_balance(state) + get_total_reserve_balance(state))
    )
```

#### New `get_validator_preregistration`

*[New in PQ:EIP8205]*

```python
def get_validator_preregistration(
    state: BeaconState, pubkey: XMSSPubkey
) -> ValidatorPreregistration | None:
    """
    Return the validator preregistration of ``pubkey``, if any.
    """
    for preregistration in state.validator_preregistrations:
        if preregistration.pubkey == pubkey:
            return preregistration
    return None
```

### Beacon state mutators

#### Modified `initiate_validator_exit`

*[Modified in PQ]*

*Note*: The registration holds the validator's XMSS public key, which it signs
with until it exits, and which slashing evidence against it is verified with. An
exit no longer removes it. A validator in the reserve exits through exit churn
too (see `get_active_validator_indices`).

```python
def initiate_validator_exit(state: BeaconState, index: ValidatorIndex) -> None:
    """
    Initiate the exit of the validator with index ``index``.
    """
    # Return if validator already initiated exit
    validator = state.validators[index]
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return

    # Compute exit queue epoch
    exit_queue_epoch = compute_exit_epoch_and_update_churn(state, validator.effective_balance)

    # Set validator exit epoch and withdrawable epoch
    validator.exit_epoch = exit_queue_epoch
    validator.withdrawable_epoch = validator.exit_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    # [Modified in PQ]
    # Removed `remove_validator_pq_registration`
```

#### Modified `initiate_validator_consolidation`

*[Modified in PQ]*

*Note*: As for an exit, a consolidation no longer removes the source's
registration.

```python
def initiate_validator_consolidation(
    state: BeaconState, source_index: ValidatorIndex, target_index: ValidatorIndex
) -> None:
    """
    Initiate the consolidation of the validator with index ``source_index`` into
    the validator with index ``target_index``.
    """
    source_validator = state.validators[source_index]
    source_validator.exit_epoch = compute_consolidation_epoch_and_update_churn(
        state, source_validator.effective_balance
    )
    source_validator.withdrawable_epoch = (
        source_validator.exit_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    state.pending_consolidations.append(
        PendingConsolidation(source_index=source_index, target_index=target_index)
    )
    # [Modified in PQ]
    # Removed `remove_validator_pq_registration`
```

#### Modified `initiate_builder_exit`

*[Modified in PQ]*

*Note*: As for a validator, an exit no longer removes the builder's
registration.

```python
def initiate_builder_exit(state: BeaconState, builder_index: BuilderIndex) -> None:
    """
    Initiate the exit of the builder with index ``index``.
    """
    # Set builder exit epoch
    builder = state.builders[builder_index]
    builder.withdrawable_epoch = get_current_epoch(state) + MIN_BUILDER_WITHDRAWABILITY_DELAY
    # [Modified in PQ]
    # Removed `remove_builder_pq_registration`
```

#### New `move_to_attesting_set`

*[New in PQ]*

*Note*: A validator joins the attesting set at the consolidation epoch for
`effective_balance`, which `compute_weak_subjectivity_period` counts in full, so
the weak subjectivity period still holds. A validator that entered by deposit is
activated as it joins. The caller ensures that the validator has no record.

```python
def move_to_attesting_set(
    state: BeaconState, index: ValidatorIndex, effective_balance: Gwei
) -> None:
    """
    Schedule the validator at ``index`` to join the attesting set, booked on
    consolidation churn for ``effective_balance``.
    """
    epoch = compute_consolidation_epoch_and_update_churn(state, effective_balance)
    state.attester_records.append(
        AttesterRecord(
            validator_index=index,
            attester_activation_epoch=epoch,
            attester_exit_epoch=FAR_FUTURE_EPOCH,
        )
    )
    validator = state.validators[index]
    if validator.activation_epoch == FAR_FUTURE_EPOCH:
        validator.activation_epoch = epoch
```

#### New `replace_attesting_validator`

*[New in PQ]*

*Note*: The replaced validator leaves the attesting set at the epoch the
entering validator joins it, with no churn of its own. It keeps its record until
then, so it holds no seat but is still in the committees it was drawn into. The
entering validator must hold strictly more than the replaced validator, so the
amount booked for it is the larger of the two effective balances, and the weak
subjectivity period still holds.

```python
def replace_attesting_validator(
    state: BeaconState, replaced: ValidatorIndex, index: ValidatorIndex, effective_balance: Gwei
) -> None:
    """
    Schedule the validator at ``index`` to join the attesting set in place of
    the validator at ``replaced``.
    """
    move_to_attesting_set(state, index, effective_balance)
    entering_record = get_attester_record(state, index)
    replaced_record = get_attester_record(state, replaced)
    replaced_record.attester_exit_epoch = entering_record.attester_activation_epoch
```

#### New `replace_smallest_attesting_validator`

*[New in PQ]*

*Note*: As for seat updates, no validator enters while consolidations stop, when
the churn is too small for a single validator.

```python
def replace_smallest_attesting_validator(
    state: BeaconState, index: ValidatorIndex, effective_balance: Gwei
) -> bool:
    """
    Schedule the validator at ``index`` to join the attesting set in place of
    the smallest attesting validator if ``effective_balance`` is larger, and
    return whether it was.
    """
    if get_consolidation_churn_limit(state) <= MIN_ACTIVATION_BALANCE:
        return False
    replaceable_indices = get_replaceable_validator_indices(state)
    if len(replaceable_indices) == 0:
        return False
    # Of those with the smallest effective balance, the one with the highest
    # index, as the upgrade keeps lower indices
    smallest = min(
        replaceable_indices,
        key=lambda index: (
            state.validators[index].effective_balance,
            len(state.validators) - index,
        ),
    )
    if effective_balance <= state.validators[smallest].effective_balance:
        return False
    replace_attesting_validator(state, smallest, index, effective_balance)
    return True
```

#### New `set_max_effective_balance`

*[New in PQ]*

```python
def set_max_effective_balance(validator: Validator, max_effective_balance: Gwei) -> None:
    """
    Store ``max_effective_balance`` in bytes 1 and 2 of the compounding
    withdrawal credentials of ``validator``.
    """
    credentials = validator.withdrawal_credentials
    increments = Uint16(max_effective_balance // EFFECTIVE_BALANCE_INCREMENT)
    validator.withdrawal_credentials = Bytes32(
        credentials[:1] + uint_to_bytes(increments) + credentials[3:]
    )
```

#### Modified `switch_to_compounding_validator`

*[Modified in PQ]*

*Note*: A switch request from a compounding validator raises its maximum
effective balance to `MAX_EFFECTIVE_BALANCE_PQ`. Its effective balance rises
with its balance at the next effective balance update.

```python
def switch_to_compounding_validator(state: BeaconState, index: ValidatorIndex) -> None:
    validator = state.validators[index]
    # [New in PQ]
    if has_compounding_withdrawal_credential(validator):
        set_max_effective_balance(validator, MAX_EFFECTIVE_BALANCE_PQ)
        return
    validator.withdrawal_credentials = Bytes32(
        COMPOUNDING_WITHDRAWAL_PREFIX + validator.withdrawal_credentials[1:]
    )
    queue_excess_active_balance(state, index)
```

#### New `increase_frozen_effective_balance`

*[New in PQ]*

*Note*: Only a validator of the reserve is raised, not one that is handing its
seat over and still attests, so the stake of the attesting set changes only in
`process_effective_balance_updates`, as before the upgrade. Totals of attesting
stake that a client computes at the start of epoch processing, such as the one
the builder payment quorum reads, stay correct. Stake consolidated into a
validator that is handing its seat over is withdrawn by the sweep.

```python
def increase_frozen_effective_balance(
    state: BeaconState, index: ValidatorIndex, amount: Gwei
) -> None:
    """
    Raise the effective balance of the validator at ``index`` by ``amount``, in
    whole increments, if it is in the reserve without a seat, when it cannot
    rise otherwise.
    """
    validator = state.validators[index]
    if not is_reserve_validator(state, index, get_current_epoch(state)):
        return
    if has_seat(state, index):
        return
    validator.effective_balance = min(
        validator.effective_balance + amount - amount % EFFECTIVE_BALANCE_INCREMENT,
        get_max_effective_balance(validator),
    )
```

#### New `remove_validator_preregistration`

*[New in PQ:EIP8205]*

*Note*: Removal preserves the order of the remaining records, which the state
root commits to.

```python
def remove_validator_preregistration(state: BeaconState, pubkey: XMSSPubkey) -> None:
    """
    Remove the validator preregistration of ``pubkey``.
    """
    state.validator_preregistrations = ValidatorPreregistrations(
        data=[
            preregistration
            for preregistration in state.validator_preregistrations
            if preregistration.pubkey != pubkey
        ]
    )
```

## Beacon chain state transition function

### Modified `verify_block_signature`

*[Modified in PQ]*

```python
def verify_block_signature(state: BeaconState, signed_block: SignedBeaconBlock) -> bool:
    proposer_index = signed_block.message.proposer_index
    signing_root = compute_signing_root(
        signed_block.message, get_domain(state, DOMAIN_BEACON_PROPOSER)
    )
    # [Modified in PQ]
    pubkey = get_validator_xmss_pubkey(state, proposer_index)
    return xmss_verify(pubkey, signing_root, signed_block.signature)
```

### Epoch processing

#### Modified `process_epoch`

*[Modified in PQ]*

```python
def process_epoch(state: BeaconState) -> None:
    process_justification_and_finalization(state)
    process_inactivity_updates(state)
    process_rewards_and_penalties(state)
    # [New in PQ]
    process_reserve_rewards(state)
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
    # [Modified in PQ]
    # Removed `process_sync_committee_updates`
    process_proposer_lookahead(state)
    process_ptc_window(state)
    # [New in PQ:EIP8205]
    process_preregistration_expiry(state)
```

#### New `process_reserve_rewards`

*[New in PQ]*

*Note*: A validator in the reserve is paid each flag's reward of a validator
that attested in the previous epoch, on its own effective balance, less
`1 / RESERVE_REWARD_QUOTIENT` of it. It is paid nothing in a leak or in the
genesis epoch, and never penalized. A flag's participating balance is
`get_total_balance`, which is at least `EFFECTIVE_BALANCE_INCREMENT` even when
nobody attested.

*Note*: A validator of the reserve that did not register is paid this share too,
until a later upgrade ends it together with registrations. It is its only pay: a
validator that did not register never proposes, see
[`get_beacon_proposer_indices`](#modified-get_beacon_proposer_indices), so it
earns no proposer reward for attestations or slashings, no execution layer fees
and no builder payments, and the reserve earns no inclusion or sync committee
reward.

```python
def process_reserve_rewards(state: BeaconState) -> None:
    # No rewards are paid in the genesis epoch, as in `process_rewards_and_penalties`
    if get_current_epoch(state) == GENESIS_EPOCH:
        return
    if is_in_inactivity_leak(state):
        return
    previous_epoch = get_previous_epoch(state)
    active_increments = get_total_active_balance(state) // EFFECTIVE_BALANCE_INCREMENT
    participating_increments = [
        get_total_balance(
            state, get_unslashed_participating_indices(state, flag_index, previous_epoch)
        )
        // EFFECTIVE_BALANCE_INCREMENT
        for flag_index in range(len(PARTICIPATION_FLAG_WEIGHTS))
    ]
    for index in get_reserve_validator_indices(state, previous_epoch):
        # A slashed validator is paid nothing
        if state.validators[index].slashed:
            continue
        base_reward = get_base_reward(state, index)
        reward = Gwei(0)
        for flag_index, weight in enumerate(PARTICIPATION_FLAG_WEIGHTS):
            reward_numerator = base_reward * weight * participating_increments[flag_index]
            reward += reward_numerator // (active_increments * WEIGHT_DENOMINATOR)
        increase_balance(state, index, reward - reward // RESERVE_REWARD_QUOTIENT)
```

#### Modified `process_registry_updates`

*[Modified in PQ]*

*Note*: Activations are replaced by seat updates, which give the seats to the
top seat candidates, and the entrants that win no seat once their eligibility
epoch is finalized are exited. Attester records are pruned first, so that seat
updates and the replacements of later deposits in this epoch see only the
records that still matter.

```python
def process_registry_updates(state: BeaconState) -> None:
    current_epoch = get_current_epoch(state)

    # [New in PQ]
    prune_attester_records(state)

    # Process activation eligibility and ejections
    for index, validator in enumerate(state.validators):
        if is_eligible_for_activation_queue(validator):
            validator.activation_eligibility_epoch = current_epoch + 1
        elif (
            is_active_validator(validator, current_epoch)
            and validator.effective_balance <= EJECTION_BALANCE
        ):
            initiate_validator_exit(state, ValidatorIndex(index))
        # [Modified in PQ]
        # Removed activations

    # [New in PQ]
    process_seat_updates(state)
    exit_unseated_entrants(state)
```

#### New `prune_attester_records`

*[New in PQ]*

*Note*: A record that does not attest at the previous epoch or later is no
longer needed: once this epoch ends, attestations can be included only for it
and the next, and fast confirmation computes committees from at most two epochs
before a state's current epoch. Removal preserves the order of the remaining
records, which the state root commits to. After pruning, a validator that handed
its seat over has no record, so it can take a seat again.

```python
def prune_attester_records(state: BeaconState) -> None:
    """
    Remove the attester records that no longer attest.
    """
    previous_epoch = get_previous_epoch(state)
    state.attester_records = AttesterRecords(
        data=[
            record
            for record in state.attester_records
            if previous_epoch < record.attester_exit_epoch
            and previous_epoch < state.validators[record.validator_index].exit_epoch
        ]
    )
```

#### New `process_seat_updates`

*[New in PQ]*

*Note*: Each newcomer in the top set takes a seat, in rank order: first the free
seats, then those of the attesting holders outside the top set that are not
exiting, smallest first and, on a tie, highest index first. A holder scheduled
but not yet attesting keeps its seat. A displaced holder leaves the attesting
set when its replacement joins it, with no churn of its own. A newcomer ranks
above the holder it displaces, so it holds strictly more, the amount booked for
it is the larger of the two effective balances, and the weak subjectivity period
still holds. Each entry is charged to consolidation churn for the effective
balance the validator has once it takes a seat, which
`compute_weak_subjectivity_period` counts in full. Candidates rank by their
stored effective balance, which hysteresis damps, and the booked amount is never
smaller. No validator enters while consolidations stop, when the churn is too
small for a single validator. The churn is the attesting stake divided by
`CONSOLIDATION_CHURN_LIMIT_QUOTIENT`, so seat updates and refills stop whenever
the attesting set averages at most
`MIN_ACTIVATION_BALANCE * CONSOLIDATION_CHURN_LIMIT_QUOTIENT / MAX_ACTIVE_VALIDATORS`
per seat, 128 ETH on mainnet. This is accepted: until the attesting stake grows,
a seat that an exit frees stays empty and no holder is replaced. A newcomer is
booked behind the consolidations already queued, so a seat that an exit frees
also stays empty until the consolidation queue reaches it. Seat updates run
during an inactivity leak too: a holder whose effective balance leaks below a
candidate's is replaced, and leaks until its replacement joins, as an exit at
consolidation churn.

```python
def process_seat_updates(state: BeaconState) -> None:
    """
    Give the seats to the top seat candidates.
    """
    if get_consolidation_churn_limit(state) <= MIN_ACTIVATION_BALANCE:
        return
    epoch = get_current_epoch(state)
    holders = get_seat_holders(state)
    top = get_top_seat_candidates(state)
    newcomers = [index for index in top if index not in holders]
    free_seats = MAX_ACTIVE_VALIDATORS - min(len(holders), MAX_ACTIVE_VALIDATORS)
    # Attesting, non-exiting holders outside the top set, smallest first
    displaced = sorted(
        [
            index
            for index in holders
            if index not in top
            and state.validators[index].exit_epoch == FAR_FUTURE_EPOCH
            and is_attesting_validator(state, index, epoch)
        ],
        key=lambda index: (
            state.validators[index].effective_balance,
            len(state.validators) - index,
        ),
    )
    # Newcomers take the free seats first, in rank order
    for index in newcomers[:free_seats]:
        move_to_attesting_set(state, index, get_seat_effective_balance(state, index))
    # Each remaining newcomer replaces the next displaced holder
    for index, replaced in zip(newcomers[free_seats:], displaced, strict=False):
        replace_attesting_validator(
            state, replaced, index, get_seat_effective_balance(state, index)
        )
```

#### New `exit_unseated_entrants`

*[New in PQ]*

*Note*: A validator that entered by deposit, or that registered and was still
waiting at the upgrade, and won no seat once its eligibility epoch is finalized
is exited, without consuming exit churn since it was never active, so the
validator sweep refunds its deposit. Every other validator that stays is active
from the upgrade on, so only such entrants are still waiting for activation.
This also runs while consolidations stop.

```python
def exit_unseated_entrants(state: BeaconState) -> None:
    """
    Exit the finalized entrants that won no seat, so the sweep refunds them.
    """
    epoch = get_current_epoch(state)
    for validator in state.validators:
        if validator.exit_epoch == FAR_FUTURE_EPOCH and is_eligible_for_activation(
            state, validator
        ):
            validator.exit_epoch = epoch
            validator.withdrawable_epoch = epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
```

#### Modified `apply_pending_deposit`

*[Modified in PQ]*

*Note*: A new validator named by `XMSS_DEPOSIT_PREFIX` is registered if its key
is not already registered and it holds at least `MIN_ACTIVATION_BALANCE`.
`process_registry_updates` then gives it an eligibility epoch, as before the
upgrade, and it competes for a seat once that epoch is finalized. A deposit
carries no signature, so it is not verified; the VRF root is the first 32 bytes
of its signature field. Every other new validator is exited at once, without
consuming exit churn since it was never active, and becomes withdrawable after
`MIN_VALIDATOR_WITHDRAWABILITY_DELAY` epochs, as after any exit, so the
validator sweep refunds its deposit. A top-up to a refill candidate makes it
replace the smallest attesting validator when the effective balance its balance
gives would be larger.

```python
def apply_pending_deposit(state: BeaconState, deposit: PendingDeposit) -> None:
    """
    Applies ``deposit`` to the ``state`` without creating validators with BLS withdrawal credentials.
    """
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if deposit.pubkey in validator_pubkeys:
        validator_index = ValidatorIndex(validator_pubkeys.index(deposit.pubkey))
        increase_balance(state, validator_index, deposit.amount)
        # [New in PQ]
        if is_refill_candidate(state, validator_index):
            replace_smallest_attesting_validator(
                state, validator_index, get_seat_effective_balance(state, validator_index)
            )
        return

    # Do not create validators with BLS withdrawal credentials
    if deposit.withdrawal_credentials[:1] == BLS_WITHDRAWAL_PREFIX:
        return
    # [New in PQ]
    is_xmss_deposit = deposit.pubkey[:16] == XMSS_DEPOSIT_PREFIX
    # Verify the deposit signature (proof of possession) which is not checked by the deposit contract
    # [Modified in PQ]
    if not is_xmss_deposit and not is_valid_deposit_signature(
        deposit.pubkey, deposit.withdrawal_credentials, deposit.amount, deposit.signature
    ):
        return
    # [New in PQ]
    index = get_index_for_new_validator(state)
    add_validator_to_registry(state, deposit.pubkey, deposit.withdrawal_credentials, deposit.amount)
    # [New in PQ]
    validator = state.validators[index]
    if is_xmss_deposit:
        xmss_pubkey = XMSSPubkey(deposit.pubkey[16:])
        registered_pubkeys = [
            XMSSPubkey(registration.pq_data[:32])
            for registration in state.validator_pq_registrations
        ]
        if (
            xmss_pubkey not in registered_pubkeys
            and validator.effective_balance >= MIN_ACTIVATION_BALANCE
        ):
            pq_data = Bytes64(xmss_pubkey + deposit.signature[:32])
            state.validator_pq_registrations.append(
                ValidatorPQRegistration(validator_index=index, pq_data=pq_data)
            )
            return
    # Every other new validator is exited at once
    current_epoch = get_current_epoch(state)
    validator.exit_epoch = current_epoch
    validator.withdrawable_epoch = current_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
```

#### Modified `process_pending_consolidations`

*[Modified in PQ]*

*Note*: The effective balance of a target in the reserve without a seat rises by
the stake it receives, so a consolidation within the reserve is not undone by
the sweep. The stake comes from an active validator, so no new capital enters
the reserve.

```python
def process_pending_consolidations(state: BeaconState) -> None:
    next_epoch = get_current_epoch(state) + 1
    next_pending_consolidation = 0
    for pending_consolidation in state.pending_consolidations:
        source_validator = state.validators[pending_consolidation.source_index]
        if source_validator.slashed:
            next_pending_consolidation += 1
            continue
        if source_validator.withdrawable_epoch > next_epoch:
            break

        # Calculate the consolidated balance
        source_effective_balance = min(
            state.balances[pending_consolidation.source_index], source_validator.effective_balance
        )

        # Move active balance to target. Excess balance is withdrawable.
        decrease_balance(state, pending_consolidation.source_index, source_effective_balance)
        increase_balance(state, pending_consolidation.target_index, source_effective_balance)
        # [New in PQ]
        increase_frozen_effective_balance(
            state, pending_consolidation.target_index, source_effective_balance
        )
        next_pending_consolidation += 1

    state.pending_consolidations = state.pending_consolidations[next_pending_consolidation:]
```

#### Modified `process_effective_balance_updates`

*[Modified in PQ]*

```python
def process_effective_balance_updates(state: BeaconState) -> None:
    # Update effective balances with hysteresis
    for index, validator in enumerate(state.validators):
        balance = state.balances[index]
        HYSTERESIS_INCREMENT = Uint64(EFFECTIVE_BALANCE_INCREMENT // HYSTERESIS_QUOTIENT)
        DOWNWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_DOWNWARD_MULTIPLIER
        UPWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_UPWARD_MULTIPLIER
        # [Modified in PQ]
        max_effective_balance = get_effective_balance_cap(state, ValidatorIndex(index))

        if (
            balance + DOWNWARD_THRESHOLD < validator.effective_balance
            or validator.effective_balance + UPWARD_THRESHOLD < balance
        ):
            validator.effective_balance = min(
                balance - balance % EFFECTIVE_BALANCE_INCREMENT, max_effective_balance
            )
```

#### New `process_preregistration_expiry`

*[New in PQ:EIP8205]*

*Note*: Expiry is evaluated against the epoch of the latest payload, since its
execution requests are not applied until the next block. This keeps a
preregistration until every payload before its `expiry_epoch` has had its
requests checked against it, even across empty epochs.

```python
def process_preregistration_expiry(state: BeaconState) -> None:
    """
    Remove the validator preregistrations that have expired.
    """
    latest_payload_epoch = compute_epoch_at_slot(state.latest_execution_payload_bid.slot)
    state.validator_preregistrations = ValidatorPreregistrations(
        data=[
            preregistration
            for preregistration in state.validator_preregistrations
            if latest_payload_epoch < preregistration.expiry_epoch
        ]
    )
```

### Block processing

#### Modified `process_block`

*[Modified in PQ]*

*Note*: Without sync aggregates, the sync committee rewards are no longer
issued, which lowers issuance by `SYNC_REWARD_WEIGHT / WEIGHT_DENOMINATOR`.

```python
def process_block(state: BeaconState, block: BeaconBlock) -> None:
    parent_slot = state.latest_block_header.slot
    process_parent_execution_payload(state, block)
    process_block_header(state, block)
    process_withdrawals(state)
    process_execution_payload_bid(state, block.body.signed_execution_payload_bid)
    process_randao(state, block.body)
    process_operations(state, block.body, parent_slot)
    # [Modified in PQ]
    # Removed `process_sync_aggregate`
```

#### Modified `process_randao`

*[Modified in PQ]*

*Note*: The reveal is the proposer's VRF proof for the slot, and the secret it
reveals is mixed in. The proposer committed to its secrets when it registered
its VRF root, so it cannot grind the reveal and can only withhold its block, as
with BLS. Since Heze lets a validator update the VRF root of its registration
without a new XMSS key (#5956), a validator can change its VRF root until the
upgrade, but not after it.

```python
def process_randao(state: BeaconState, body: BeaconBlockBody) -> None:
    epoch = get_current_epoch(state)
    # [Modified in PQ]
    assert is_valid_vrf_proof(
        state,
        get_beacon_proposer_index(state),
        state.slot,
        body.randao_reveal,
    )
    # [New in PQ]
    prev_randao = get_randao_mix(state, epoch)
    # [Modified in PQ]
    mix = sha256(prev_randao + body.randao_reveal[0] + DOMAIN_RANDAO)
    state.randao_mixes[epoch % EPOCHS_PER_HISTORICAL_VECTOR] = mix
```

#### Withdrawals

##### Modified `get_validators_sweep_withdrawals`

*[Modified in PQ]*

*Note*: The sweep withdraws a balance above the validator's effective balance
cap, which is its maximum effective balance unless it is active without a seat.

```python
def get_validators_sweep_withdrawals(
    state: BeaconState,
    withdrawal_index: WithdrawalIndex,
    prior_withdrawals: Sequence[Withdrawal],
) -> tuple[Sequence[Withdrawal], WithdrawalIndex, Uint64]:
    epoch = get_current_epoch(state)
    validators_limit = min(len(state.validators), MAX_VALIDATORS_PER_WITHDRAWALS_SWEEP)
    withdrawals_limit = MAX_WITHDRAWALS_PER_PAYLOAD
    # There must be at least one space reserved for validator sweep withdrawals
    assert len(prior_withdrawals) < withdrawals_limit

    processed_count = Uint64(0)
    withdrawals: list[Withdrawal] = []
    validator_index = state.next_withdrawal_validator_index
    for _ in range(validators_limit):
        all_withdrawals = list(prior_withdrawals) + withdrawals
        has_reached_limit = len(all_withdrawals) >= withdrawals_limit
        if has_reached_limit:
            break

        validator = state.validators[validator_index]
        balance = get_balance_after_withdrawals(state, validator_index, all_withdrawals)
        # [New in PQ]
        effective_balance_cap = get_effective_balance_cap(state, validator_index)
        if is_fully_withdrawable_validator(validator, balance, epoch):
            withdrawals.append(
                Withdrawal(
                    index=withdrawal_index,
                    validator_index=validator_index,
                    address=ExecutionAddress(validator.withdrawal_credentials[12:]),
                    amount=balance,
                )
            )
            withdrawal_index += 1
        # [Modified in PQ]
        elif (
            has_execution_withdrawal_credential(validator)
            and validator.effective_balance == effective_balance_cap
            and balance > effective_balance_cap
        ):
            withdrawals.append(
                Withdrawal(
                    index=withdrawal_index,
                    validator_index=validator_index,
                    address=ExecutionAddress(validator.withdrawal_credentials[12:]),
                    # [Modified in PQ]
                    amount=balance - effective_balance_cap,
                )
            )
            withdrawal_index += 1

        validator_index = (validator_index + 1) % len(state.validators)
        processed_count += 1

    return withdrawals, withdrawal_index, processed_count
```

#### Parent execution payload

##### Modified `apply_parent_execution_payload`

*[Modified in PQ]*

*Note*: This function queues the builder payment, processes the parent's
execution requests, updates payload availability, and updates the latest block
hash. It is called by `process_parent_execution_payload` during block processing
and by the validator during block production before computing withdrawals.

*Note*: Builder PQ registration requests are no longer processed, even those of
a full parent from before the upgrade. They are still part of the payload's
execution requests, whose root the bid commits to. Validator PQ registration
requests are processed as late registrations, see
[`process_validator_pq_registration_request`](#modified-process_validator_pq_registration_request).

```python
def apply_parent_execution_payload(
    state: BeaconState,
    requests: ExecutionRequests,
) -> None:
    parent_bid = state.latest_execution_payload_bid
    parent_slot = state.latest_block_header.slot
    parent_epoch = compute_epoch_at_slot(parent_slot)

    # Settle the builder payment before the requests so that a builder exit
    # request is rejected while the payment is pending
    if parent_epoch == get_current_epoch(state):
        payment_index = SLOTS_PER_EPOCH + parent_slot % SLOTS_PER_EPOCH
        settle_builder_payment(state, payment_index)
    elif parent_epoch == get_previous_epoch(state):
        payment_index = parent_slot % SLOTS_PER_EPOCH
        settle_builder_payment(state, payment_index)
    elif parent_bid.value > 0:
        # Parent is older than the previous epoch, its payment entry has been
        # evicted from builder_pending_payments. Append the withdrawal directly.
        state.builder_pending_withdrawals.append(
            BuilderPendingWithdrawal(
                fee_recipient=parent_bid.fee_recipient,
                amount=parent_bid.value,
                builder_index=parent_bid.builder_index,
            )
        )

    # Process execution requests from parent's payload. The execution
    # requests are processed at state.slot (child's slot), not the parent's slot.
    def for_ops(operations: Sequence[Any], fn: Callable[[BeaconState, Any], None]) -> None:
        for operation in operations:
            fn(state, operation)

    for_ops(requests.deposits, process_deposit_request)
    for_ops(requests.withdrawals, process_withdrawal_request)
    for_ops(requests.consolidations, process_consolidation_request)
    for_ops(requests.builder_deposits, process_builder_deposit_request)
    for_ops(requests.builder_exits, process_builder_exit_request)
    for_ops(requests.validator_pq_registrations, process_validator_pq_registration_request)
    # [Modified in PQ]
    # Removed `process_builder_pq_registration_request`
    # [New in PQ:EIP8205]
    for_ops(requests.validator_preregistrations, process_validator_preregistration_request)
    # [New in PQ]
    for_ops(requests.voluntary_exits, process_voluntary_exit_request)

    # Update parent payload availability and latest block hash
    state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
    state.latest_block_hash = parent_bid.block_hash
```

##### Modified `process_parent_execution_payload`

*[Modified in PQ]*

*Note*: The bid of a full parent from before the upgrade commits to the Heze
`ExecutionRequests` type, so the parent's execution requests are checked against
that type, and it cannot include voluntary exit or preregistration requests. The
upgrade assumes that `HEZE_FORK_EPOCH < PQ_FORK_EPOCH` and that the chain has a
block after the Heze upgrade, so the bid of a full parent is never a Gloas bid.
Otherwise a block after the upgrade can build on such a parent only as empty.

```python
def process_parent_execution_payload(state: BeaconState, block: BeaconBlock) -> None:
    bid = block.body.signed_execution_payload_bid.message
    parent_bid = state.latest_execution_payload_bid
    requests = block.body.parent_execution_requests

    if bid.parent_block_hash != parent_bid.block_hash:
        # Parent was EMPTY -- no execution requests expected
        assert requests == ExecutionRequests.empty()
        return

    # [Modified in PQ]
    if compute_epoch_at_slot(parent_bid.slot) < PQ_FORK_EPOCH:
        # Parent was FULL before the upgrade -- its bid commits to the Heze type
        assert len(requests.voluntary_exits) == 0
        # [New in PQ:EIP8205]
        assert len(requests.validator_preregistrations) == 0
        requests_root = hash_tree_root(
            heze.ExecutionRequests(
                deposits=requests.deposits,
                withdrawals=requests.withdrawals,
                consolidations=requests.consolidations,
                builder_deposits=requests.builder_deposits,
                builder_exits=requests.builder_exits,
                validator_pq_registrations=requests.validator_pq_registrations,
                builder_pq_registrations=requests.builder_pq_registrations,
            )
        )
    else:
        requests_root = hash_tree_root(requests)
    # Parent was FULL -- verify the bid commitment and apply the payload
    assert requests_root == parent_bid.execution_requests_root
    apply_parent_execution_payload(state, requests)
```

#### Execution payload

##### Modified `get_execution_requests_list`

*[Modified in PQ]*

*Note*: Encodes execution requests as defined by
[EIP-7685](https://eips.ethereum.org/EIPS/eip-7685).

```python
def get_execution_requests_list(execution_requests: ExecutionRequests) -> Sequence[bytes]:
    requests: Sequence[tuple[Bytes1, ProgressiveList]] = [
        (DEPOSIT_REQUEST_TYPE, execution_requests.deposits),
        (WITHDRAWAL_REQUEST_TYPE, execution_requests.withdrawals),
        (CONSOLIDATION_REQUEST_TYPE, execution_requests.consolidations),
        (BUILDER_DEPOSIT_REQUEST_TYPE, execution_requests.builder_deposits),
        (BUILDER_EXIT_REQUEST_TYPE, execution_requests.builder_exits),
        (VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.validator_pq_registrations),
        (BUILDER_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.builder_pq_registrations),
        # [New in PQ:EIP8205]
        (VALIDATOR_PREREGISTRATION_REQUEST_TYPE, execution_requests.validator_preregistrations),
        # [New in PQ]
        (VOLUNTARY_EXIT_REQUEST_TYPE, execution_requests.voluntary_exits),
    ]

    return [
        request_type + ssz_serialize(request_data)
        for request_type, request_data in requests
        if len(request_data) != 0
    ]
```

##### Modified `verify_execution_payload_envelope_signature`

*[Modified in PQ]*

```python
def verify_execution_payload_envelope_signature(
    state: BeaconState, signed_envelope: SignedExecutionPayloadEnvelope
) -> bool:
    builder_index = signed_envelope.message.builder_index
    # [Modified in PQ]
    if builder_index == BUILDER_INDEX_SELF_BUILD:
        validator_index = state.latest_block_header.proposer_index
        pubkey = get_validator_xmss_pubkey(state, validator_index)
    else:
        pubkey = get_builder_xmss_pubkey(state, builder_index)

    signing_root = compute_signing_root(
        signed_envelope.message, get_domain(state, DOMAIN_BEACON_BUILDER)
    )
    # [Modified in PQ]
    return xmss_verify(pubkey, signing_root, signed_envelope.signature)
```

#### Execution payload bid

##### Modified `verify_execution_payload_bid_signature`

*[Modified in PQ]*

```python
def verify_execution_payload_bid_signature(
    state: BeaconState, signed_bid: SignedExecutionPayloadBid
) -> bool:
    signing_root = compute_signing_root(
        signed_bid.message, get_domain(state, DOMAIN_BEACON_BUILDER)
    )
    # [Modified in PQ]
    pubkey = get_builder_xmss_pubkey(state, signed_bid.message.builder_index)
    return xmss_verify(pubkey, signing_root, signed_bid.signature)
```

##### Modified `process_execution_payload_bid`

*[Modified in PQ]*

```python
def process_execution_payload_bid(
    state: BeaconState, signed_bid: SignedExecutionPayloadBid
) -> None:
    bid = signed_bid.message
    builder_index = bid.builder_index
    amount = bid.value

    # For self-builds, amount must be zero regardless of withdrawal credential prefix
    if builder_index == BUILDER_INDEX_SELF_BUILD:
        assert amount == 0
        # [Modified in PQ]
        assert signed_bid.signature == XMSSSignature()
    else:
        # Verify that the builder is active
        assert is_active_builder(state, builder_index)
        # Verify that the builder is a payload builder
        assert state.builders[builder_index].version == PAYLOAD_BUILDER_VERSION
        # Verify that the builder has funds to cover the bid
        assert can_builder_cover_bid(state, builder_index, amount)
        # Verify that the bid signature is valid
        assert verify_execution_payload_bid_signature(state, signed_bid)

    # Verify commitments are under limit
    assert (
        len(bid.blob_kzg_commitments)
        <= get_blob_parameters(get_current_epoch(state)).max_blobs_per_block
    )

    # Verify that the bid is for the current slot
    assert bid.slot == state.slot
    assert state.slot > GENESIS_SLOT
    # Verify that the bid is for the right parent block
    assert bid.parent_block_hash == state.latest_block_hash
    # Verify that the bid's block hash differs from its parent block hash
    assert bid.block_hash != bid.parent_block_hash
    assert bid.parent_block_root == get_block_root_at_slot(state, state.slot - 1)
    assert bid.prev_randao == get_randao_mix(state, get_current_epoch(state))

    # Record the pending payment if there is some payment
    if amount > 0:
        pending_payment = BuilderPendingPayment(
            weight=Gwei(0),
            withdrawal=BuilderPendingWithdrawal(
                fee_recipient=bid.fee_recipient,
                amount=amount,
                builder_index=builder_index,
            ),
            proposer_index=get_beacon_proposer_index(state),
        )
        state.builder_pending_payments[SLOTS_PER_EPOCH + bid.slot % SLOTS_PER_EPOCH] = (
            pending_payment
        )

    # Cache the signed execution payload bid
    state.latest_execution_payload_bid = bid
```

#### Operations

##### Modified `process_operations`

*[Modified in PQ]*

```python
def process_operations(state: BeaconState, body: BeaconBlockBody, parent_slot: Slot) -> None:
    def for_ops(operations: Sequence[Any], fn: Callable[..., None], *args: Any) -> None:
        for operation in operations:
            fn(state, operation, *args)

    # [New in PQ]
    assert get_attestation_signature_count(body) <= MAX_ATTESTATION_SIGNATURES_PER_BLOCK

    for_ops(body.proposer_slashings, process_proposer_slashing)
    for_ops(body.attester_slashings, process_attester_slashing)
    for_ops(body.attestations, process_attestation, parent_slot)
    # [Modified in PQ]
    # Removed `process_voluntary_exit`
    # [Modified in PQ]
    # Removed `process_bls_to_execution_change`
    # [Modified in PQ]
    # Removed `process_payload_attestation`
```

##### Modified `process_proposer_slashing`

*[Modified in PQ]*

```python
def process_proposer_slashing(state: BeaconState, proposer_slashing: ProposerSlashing) -> None:
    header_1 = proposer_slashing.signed_header_1.message
    header_2 = proposer_slashing.signed_header_2.message

    # Verify header slots match
    assert header_1.slot == header_2.slot
    # Verify header proposer indices match
    assert header_1.proposer_index == header_2.proposer_index
    # Verify the headers are different
    assert header_1 != header_2
    # Verify the proposer is slashable
    proposer = state.validators[header_1.proposer_index]
    assert is_slashable_validator(proposer, get_current_epoch(state))
    # Verify signatures
    for signed_header in (proposer_slashing.signed_header_1, proposer_slashing.signed_header_2):
        domain = get_domain(
            state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(signed_header.message.slot)
        )
        signing_root = compute_signing_root(signed_header.message, domain)
        # [Modified in PQ]
        pubkey = get_validator_xmss_pubkey(state, header_1.proposer_index)
        assert xmss_verify(pubkey, signing_root, signed_header.signature)

    slash_validator(state, header_1.proposer_index)
```

##### Deposit requests

###### Modified `process_deposit_request`

*[Modified in PQ:EIP8205]*

```python
def process_deposit_request(state: BeaconState, deposit_request: DepositRequest) -> None:
    # [New in PQ:EIP8205]
    if deposit_request.pubkey[:16] == XMSS_DEPOSIT_PREFIX:
        pubkey = XMSSPubkey(deposit_request.pubkey[16:])
        preregistration = get_validator_preregistration(state, pubkey)
        if preregistration is not None:
            if deposit_request.withdrawal_credentials != preregistration.withdrawal_credentials:
                return
            if Root(deposit_request.signature[:32]) != preregistration.vrf_root:
                return
            remove_validator_preregistration(state, pubkey)

    state.pending_deposits.append(
        PendingDeposit(
            pubkey=deposit_request.pubkey,
            withdrawal_credentials=deposit_request.withdrawal_credentials,
            amount=deposit_request.amount,
            signature=deposit_request.signature,
            slot=state.slot,
        )
    )
```

##### Consolidation requests

###### Modified `is_valid_switch_to_compounding_request`

*[Modified in PQ]*

```python
def is_valid_switch_to_compounding_request(
    state: BeaconState, consolidation_request: ConsolidationRequest
) -> bool:
    # Switch to compounding requires source and target be equal
    if consolidation_request.source_pubkey != consolidation_request.target_pubkey:
        return False

    # Verify pubkey exists
    source_pubkey = consolidation_request.source_pubkey
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if source_pubkey not in validator_pubkeys:
        return False

    source_validator = state.validators[ValidatorIndex(validator_pubkeys.index(source_pubkey))]

    # Verify request has been authorized
    if source_validator.withdrawal_credentials[12:] != consolidation_request.source_address:
        return False

    # [Modified in PQ]
    # Verify source withdrawal credentials: `0x01`, or compounding below the
    # largest maximum effective balance
    if not (
        has_eth1_withdrawal_credential(source_validator)
        or (
            has_compounding_withdrawal_credential(source_validator)
            and get_max_effective_balance(source_validator) < MAX_EFFECTIVE_BALANCE_PQ
        )
    ):
        return False

    # Verify the source is active
    current_epoch = get_current_epoch(state)
    if not is_active_validator(source_validator, current_epoch):
        return False

    # Verify exit for source has not been initiated
    if source_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return False

    return True
```

##### Validator PQ registration requests

###### Modified `process_validator_pq_registration_request`

*[Modified in PQ]*

*Note*: An active validator that did not register and is not exiting can
register, from its withdrawal address, as in Heze, until a later upgrade removes
registrations. It cannot register a consolidation entry, which carries no proof
of possession and is processed only at the upgrade. Its key must be held by no
validator, preregistration or pending deposit, so no key is shared after the
upgrade, and a registered validator cannot change its key or VRF root, which
would let it grind RANDAO. Its activation eligibility epoch moves to the next
epoch, which affects no active validator except through the finality checks of
[`is_refill_candidate`](#new-is_refill_candidate) and
[`get_beacon_proposer_indices`](#modified-get_beacon_proposer_indices): it can
take a seat or propose only once the registration is finalized. Otherwise its
owner could register different keys on two branches and equivocate across them
with neither key slashable on the other branch.

*Note*: Registrations have no deadline, which is an accepted risk: whoever
controls a withdrawal address, including someone who breaks its ECDSA key, can
attach a key of their own to an unregistered validator and so gain attesting
weight through refill, not only withdraw its balance.

```python
def process_validator_pq_registration_request(
    state: BeaconState, request: ValidatorPQRegistrationRequest
) -> None:
    current_epoch = get_current_epoch(state)
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if request.validator_pubkey not in validator_pubkeys:
        return
    validator_index = ValidatorIndex(validator_pubkeys.index(request.validator_pubkey))
    validator = state.validators[validator_index]

    # [Modified in PQ]
    # Verify the validator is active, not exiting and not registered
    if not is_active_validator(validator, current_epoch):
        return
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if is_registered_validator(state, validator_index):
        return

    # Verify the validator has execution withdrawal credentials
    if not has_execution_withdrawal_credential(validator):
        return

    # Verify the request comes from the validator's withdrawal address
    if validator.withdrawal_credentials[12:] != request.source_address:
        return

    # [Modified in PQ]
    # Consolidation entries are processed only at the upgrade, and carry no
    # proof of possession
    if request.pq_data[:16] == PQ_CONSOLIDATION_PREFIX:
        return

    # [Modified in PQ]
    # Verify no validator, preregistration or pending deposit holds the key
    pubkey = XMSSPubkey(request.pq_data[:32])
    for registration in state.validator_pq_registrations:
        if registration.pq_data[:32] == pubkey:
            return
    if get_validator_preregistration(state, pubkey) is not None:
        return
    deposit_pubkey = BLSPubkey(XMSS_DEPOSIT_PREFIX + pubkey)
    if deposit_pubkey in validator_pubkeys:
        return
    if deposit_pubkey in [deposit.pubkey for deposit in state.pending_deposits]:
        return

    state.validator_pq_registrations.append(
        ValidatorPQRegistration(
            validator_index=validator_index,
            pq_data=request.pq_data,
        )
    )
    # [New in PQ]
    # It can take a seat or propose once the registration is finalized
    validator.activation_eligibility_epoch = current_epoch + 1
```

##### Validator preregistration requests

###### New `process_validator_preregistration_request`

*[New in PQ:EIP8205]*

```python
def process_validator_preregistration_request(
    state: BeaconState, request: ValidatorPreregistrationRequest
) -> None:
    """
    Preregister ``request.pubkey`` with its withdrawal credentials and VRF
    root, unless the preregistrations are full or the key is already
    preregistered, registered, the name of a validator, or in a pending deposit.
    """
    if len(state.validator_preregistrations) >= VALIDATOR_PREREGISTRATIONS_LIMIT:
        return
    if get_validator_preregistration(state, request.pubkey) is not None:
        return
    registered_pubkeys = [
        registration.pq_data[:32] for registration in state.validator_pq_registrations
    ]
    if request.pubkey in registered_pubkeys:
        return
    deposit_pubkey = BLSPubkey(XMSS_DEPOSIT_PREFIX + request.pubkey)
    if deposit_pubkey in [validator.pubkey for validator in state.validators]:
        return
    if deposit_pubkey in [deposit.pubkey for deposit in state.pending_deposits]:
        return

    state.validator_preregistrations.append(
        ValidatorPreregistration(
            pubkey=request.pubkey,
            withdrawal_credentials=request.withdrawal_credentials,
            vrf_root=request.vrf_root,
            expiry_epoch=get_current_epoch(state) + PREREGISTRATION_EXPIRY_EPOCHS,
        )
    )
```

##### Voluntary exit requests

###### New `process_voluntary_exit_request`

*[New in PQ]*

*Note*: The request names the validator by the XMSS public key it registered, so
a validator in the reserve that did not register cannot use it; its withdrawal
address can still ask for a full exit.

```python
def process_voluntary_exit_request(state: BeaconState, request: VoluntaryExitRequest) -> None:
    """
    Initiate the exit of the validator that registered ``request.pubkey`` if
    it can exit.
    """
    validator_indices = [
        registration.validator_index
        for registration in state.validator_pq_registrations
        if XMSSPubkey(registration.pq_data[:32]) == request.pubkey
    ]
    if len(validator_indices) == 0:
        return
    index = validator_indices[0]
    validator = state.validators[index]

    if not is_active_validator(validator, get_current_epoch(state)):
        return
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if get_current_epoch(state) < validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return
    if get_pending_balance_to_withdraw(state, index) != 0:
        return

    initiate_validator_exit(state, index)
```
