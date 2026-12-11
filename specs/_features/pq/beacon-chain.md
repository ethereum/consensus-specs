# PQ -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [Modified `Attestations`](#modified-attestations)
  - [New `XMSSPubkey`](#new-xmsspubkey)
  - [New `XMSSSignature`](#new-xmsssignature)
  - [New `XMSSSignatures`](#new-xmsssignatures)
  - [New `VRFRoot`](#new-vrfroot)
  - [New `VRFProof`](#new-vrfproof)
  - [New `ValidatorPreregistrationRequests`](#new-validatorpreregistrationrequests)
  - [New `BuilderPreregistrationRequests`](#new-builderpreregistrationrequests)
  - [New `ValidatorPreregistrations`](#new-validatorpreregistrations)
  - [New `BuilderPreregistrations`](#new-builderpreregistrations)
  - [New `AttestingSetIndices`](#new-attestingsetindices)
  - [New `AttestingSets`](#new-attestingsets)
  - [New `VoluntaryExitRequests`](#new-voluntaryexitrequests)
  - [Modified `PayloadTimelinessCommittee`](#modified-payloadtimelinesscommittee)
- [Constants](#constants)
  - [XMSS](#xmss)
  - [Domain types](#domain-types)
  - [Incentivization weights](#incentivization-weights)
  - [VRF](#vrf)
  - [Deposits](#deposits)
  - [Legacy domains](#legacy-domains)
  - [Execution-layer triggered requests](#execution-layer-triggered-requests)
- [Presets](#presets)
  - [Misc](#misc)
  - [Gwei values](#gwei-values)
  - [Max operations per block](#max-operations-per-block)
  - [Execution](#execution)
- [Configs](#configs)
  - [Time parameters](#time-parameters)
  - [Attesting set](#attesting-set)
- [Containers](#containers)
  - [Modified containers](#modified-containers)
    - [`Attestation`](#attestation)
    - [`IndexedAttestation`](#indexedattestation)
    - [`SingleAttestation`](#singleattestation)
    - [`BeaconBlockBody`](#beaconblockbody)
    - [`ExecutionRequests`](#executionrequests)
    - [`BeaconState`](#beaconstate)
    - [`Builder`](#builder)
    - [`BuilderDepositRequest`](#builderdepositrequest)
    - [`BuilderExitRequest`](#builderexitrequest)
    - [`ConsolidationRequest`](#consolidationrequest)
    - [`DepositRequest`](#depositrequest)
    - [`PendingDeposit`](#pendingdeposit)
    - [`Validator`](#validator)
    - [`WithdrawalRequest`](#withdrawalrequest)
    - [`PayloadAttestationMessage`](#payloadattestationmessage)
    - [`SignedBeaconBlock`](#signedbeaconblock)
    - [`SignedBeaconBlockHeader`](#signedbeaconblockheader)
    - [`SignedExecutionPayloadBid`](#signedexecutionpayloadbid)
    - [`SignedExecutionPayloadEnvelope`](#signedexecutionpayloadenvelope)
  - [New containers](#new-containers)
    - [`ValidatorPreregistrationRequest`](#validatorpreregistrationrequest)
    - [`ValidatorPreregistration`](#validatorpreregistration)
    - [`BuilderPreregistrationRequest`](#builderpreregistrationrequest)
    - [`BuilderPreregistration`](#builderpreregistration)
    - [`AttestingSet`](#attestingset)
    - [`VoluntaryExitRequest`](#voluntaryexitrequest)
- [Helpers](#helpers)
  - [Crypto](#crypto)
    - [New `shake256`](#new-shake256)
    - [New `xmss_sign`](#new-xmss_sign)
    - [New `xmss_verify`](#new-xmss_verify)
  - [Misc](#misc-1)
    - [Modified `compute_signing_root`](#modified-compute_signing_root)
    - [New `bytes_to_uint16`](#new-bytes_to_uint16)
    - [Modified `compute_balance_weighted_selection`](#modified-compute_balance_weighted_selection)
    - [Modified `compute_ptc`](#modified-compute_ptc)
    - [New `compute_vrf_leaf`](#new-compute_vrf_leaf)
    - [New `compute_legacy_xmss_pubkey`](#new-compute_legacy_xmss_pubkey)
    - [New `compute_legacy_vrf_root`](#new-compute_legacy_vrf_root)
    - [New `compute_deposit_pubkey`](#new-compute_deposit_pubkey)
    - [New `compute_deposit_vrf_root`](#new-compute_deposit_vrf_root)
    - [New `compute_pre_fork_execution_requests_root`](#new-compute_pre_fork_execution_requests_root)
  - [Predicates](#predicates)
    - [Modified `get_max_effective_balance`](#modified-get_max_effective_balance)
    - [New `is_legacy_pubkey`](#new-is_legacy_pubkey)
    - [New `is_valid_vrf_proof`](#new-is_valid_vrf_proof)
    - [Modified `is_pending_validator`](#modified-is_pending_validator)
    - [Modified `is_valid_indexed_attestation`](#modified-is_valid_indexed_attestation)
  - [Beacon state accessors](#beacon-state-accessors)
    - [New `get_attesting_set`](#new-get_attesting_set)
    - [Modified `get_active_validator_indices`](#modified-get_active_validator_indices)
    - [Modified `get_eligible_validator_indices`](#modified-get_eligible_validator_indices)
    - [New `get_attesting_candidates`](#new-get_attesting_candidates)
    - [New `get_total_active_stake`](#new-get_total_active_stake)
    - [New `get_total_core_balance`](#new-get_total_core_balance)
    - [Modified `get_beacon_proposer_indices`](#modified-get_beacon_proposer_indices)
    - [New `get_core_entry_churn_limit`](#new-get_core_entry_churn_limit)
    - [New `get_core_rank`](#new-get_core_rank)
    - [New `get_core_entrants`](#new-get_core_entrants)
    - [New `get_lowest_balance_core_validator`](#new-get_lowest_balance_core_validator)
    - [New `can_enter_core`](#new-can_enter_core)
    - [New `get_attestation_signature_count`](#new-get_attestation_signature_count)
    - [Modified `get_base_reward_per_increment`](#modified-get_base_reward_per_increment)
    - [New `get_attester_base_reward`](#new-get_attester_base_reward)
    - [New `get_validator_preregistration`](#new-get_validator_preregistration)
    - [New `get_builder_preregistration`](#new-get_builder_preregistration)
  - [Beacon state mutators](#beacon-state-mutators)
    - [Modified `queue_excess_active_balance`](#modified-queue_excess_active_balance)
    - [Modified `initiate_validator_exit`](#modified-initiate_validator_exit)
    - [Modified `initiate_validator_consolidation`](#modified-initiate_validator_consolidation)
    - [Modified `initiate_builder_exit`](#modified-initiate_builder_exit)
    - [New `enter_core`](#new-enter_core)
    - [New `update_core`](#new-update_core)
    - [New `compute_orbit`](#new-compute_orbit)
    - [New `compute_attesting_set`](#new-compute_attesting_set)
    - [New `remove_validator_preregistration`](#new-remove_validator_preregistration)
    - [New `remove_builder_preregistration`](#new-remove_builder_preregistration)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Modified `verify_block_signature`](#modified-verify_block_signature)
  - [Epoch processing](#epoch-processing)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [Modified `process_justification_and_finalization`](#modified-process_justification_and_finalization)
    - [Modified `process_rewards_and_penalties`](#modified-process_rewards_and_penalties)
    - [New `scale_orbit_deltas`](#new-scale_orbit_deltas)
    - [Modified `get_flag_index_deltas`](#modified-get_flag_index_deltas)
    - [New `process_attesting_set_update`](#new-process_attesting_set_update)
    - [Modified `apply_pending_deposit`](#modified-apply_pending_deposit)
    - [Modified `process_pending_deposits`](#modified-process_pending_deposits)
    - [New `process_preregistration_expiry`](#new-process_preregistration_expiry)
  - [Block processing](#block-processing)
    - [Modified `process_block`](#modified-process_block)
    - [Modified `process_randao`](#modified-process_randao)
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
      - [Modified `process_attestation`](#modified-process_attestation)
      - [Deposit requests](#deposit-requests)
        - [Modified `process_deposit_request`](#modified-process_deposit_request)
        - [Modified `get_validator_from_deposit`](#modified-get_validator_from_deposit)
        - [Modified `add_validator_to_registry`](#modified-add_validator_to_registry)
      - [Builder deposit requests](#builder-deposit-requests)
        - [Modified `add_builder_to_registry`](#modified-add_builder_to_registry)
        - [Modified `process_builder_deposit_request`](#modified-process_builder_deposit_request)
      - [Builder exit requests](#builder-exit-requests)
        - [Modified `process_builder_exit_request`](#modified-process_builder_exit_request)
      - [Execution-layer withdrawal requests](#execution-layer-withdrawal-requests)
        - [Modified `process_withdrawal_request`](#modified-process_withdrawal_request)
      - [Execution-layer consolidation requests](#execution-layer-consolidation-requests)
        - [Modified `is_valid_switch_to_compounding_request`](#modified-is_valid_switch_to_compounding_request)
        - [Modified `process_consolidation_request`](#modified-process_consolidation_request)
      - [Validator preregistration requests](#validator-preregistration-requests)
        - [New `process_validator_preregistration_request`](#new-process_validator_preregistration_request)
      - [Builder preregistration requests](#builder-preregistration-requests)
        - [New `process_builder_preregistration_request`](#new-process_builder_preregistration_request)
      - [Voluntary exit requests](#voluntary-exit-requests)
        - [New `process_voluntary_exit_request`](#new-process_voluntary_exit_request)

<!-- mdformat-toc end -->

## Introduction

PQ is an emergency upgrade that moves the signatures of validators and builders
from BLS to leanXMSS, a hash-based signature scheme that a quantum computer
cannot break. It is the smallest change on top of Heze that does this, and
nothing else.

It includes the following features, where items tagged with an EIP are as in
that EIP or derived from it, and items tagged `PQ` alone are specific to this
upgrade:

- [EIP-8205](https://github.com/ethereum/EIPs/blob/26eb9245919439fad389fc6802a34f9589aa1929/EIPS/eip-8205.md):
  Withdrawal credentials preregistration, for validators only
- [EIP-8530](https://github.com/ethereum/EIPs/blob/94433ac718cc93de3a0cc1ce674c019ccd4d1d5f/EIPS/eip-8530.md):
  Post-Quantum Consensus Signatures, without aggregation
- [EIP-8531](https://github.com/frisitano/EIPs/blob/2bf5d81f7350f936619cea70e623af2d41388630/EIPS/eip-8531.md):
  EL-Triggered Validator Voluntary Exits

*Note*: These EIPs are in draft and may change or be removed. Each link above
points to the specific version targeted by this specification.

**Keys.** As in EIP-8530, the upgrade puts each XMSS public key registered in
Heze in place of its validator's or builder's BLS public key, and gives the
others a derived key that cannot sign. Execution layer requests name a validator
or builder by `XMSS_DEPOSIT_PREFIX` followed by its XMSS public key.

**RANDAO.** XMSS signatures are not unique, so a proposer could grind a
signature-based RANDAO reveal. A validator's record therefore also holds its VRF
root, the root of a Merkle tree whose leaf for a slot commits to a secret for
that slot. Its RANDAO reveal is the secret for the slot with the leaf's Merkle
branch, a `VRFProof`, which the proposer committed to before the upgrade. The
branch holds only commitments, so it reveals no other secret.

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
the signatures a slot needs. The attesting set of an epoch is its core and its
orbit, and the state holds those of the previous, current and next epochs.
Justification and finalization count the target votes of the core only, so the
orbit, which is drawn anew each epoch, never takes part in a supermajority link.
Everything else that weighs votes, and every churn limit, counts the attesting
set; only the base reward counts all active stake (see
`get_active_validator_indices`). At the end of each epoch, the attesting set of
the epoch after next is fixed, when its seed is. Its candidates are the active
validators that are not slashed, all of which are registered. The core is the
`CORE_SIZE` candidates with the largest effective balances: those of the
previous core that are still candidates keep their place, and a candidate with a
higher effective balance than the lowest of them takes its place, or a seat that
a validator freed by leaving, as long as the effective balance entering the core
stays within the entry budget: `get_core_entry_churn_limit` per epoch plus the
effective balance of the core validators that left. The orbit is `ORBIT_SIZE` of
the other candidates, drawn uniformly whatever their effective balance, and its
votes count at their own effective balance. A validator in the orbit is paid for
the epoch it attests: its flag rewards and penalties are scaled by the number of
candidates it was drawn from over the size of the orbit, so that in expectation
a registered validator outside the core is paid as an attester. An active
validator outside the attesting set is otherwise active as before: it proposes,
can be slashed, and exits, withdraws and consolidates as an active validator
does.

**Deposits.** Deposits continue. As in EIP-8530, a deposit for a new validator
names `XMSS_DEPOSIT_PREFIX` followed by its XMSS public key, and the first 36
bytes of its signature field are its VRF root. When the deposit is applied, a
deposit for a key that a validator holds tops it up, and any other creates a
validator with that key, whatever its balance, as in EIP-8530. It is then
activated as before the upgrade, and becomes a candidate of the attesting set. A
new validator named by a BLS public key gets a derived key, so it is exited at
once, as in EIP-8530. A deposit carries no signature, so anyone who sees a
deposit for a new XMSS public key can get a deposit for the same key with its
own withdrawal credentials applied first; the later deposit then tops up that
validator. As in EIP-8530, only a preregistration, described below, protects
against this, so a deposit made without one stays exposed. A deposit that names
a new validator or builder by a BLS public key is not verified either, as in
EIP-8530: the validator is exited at once, and the builder, which has no XMSS
key, initiates its exit at once. A builder deposit names its key in the same
format as a validator's, as in EIP-8530, and the new builder takes that key, so
it can bid.

**Preregistrations.** As in EIP-8205, the holder of a key can first bind the key
to its withdrawal credentials and VRF root, with a preregistration signed by the
key. The system contract verifies the signature, so the preregistration request
it emits carries none. While the binding is active, a deposit for the key is
discarded unless it matches the binding, and the deposit that matches consumes
it. A builder preregisters its key with its withdrawal credentials in the same
way, and a builder deposit for the key is discarded unless its withdrawal
credentials match.

**Removed.** Sync committees are removed, since their aggregate signatures are
BLS signatures, and with them the light client protocol, which this upgrade does
not replace. `BLSToExecutionChange` is removed, because its BLS signature could
be forged. Blocks no longer carry payload attestations, whose aggregate
signatures are BLS signatures; the payload timeliness committee, reduced to
`PTC_SIZE_PQ` members, still broadcasts its votes, which fork choice uses as
before.

*Note*: This specification is built upon [Heze](../../heze/beacon-chain.md).

## Types

### Modified `Attestations`

*[Modified in PQ:EIP8530]*

```python
class Attestations(ProgressiveList[Attestation]):
    """
    The attestations included in a beacon block.
    """

    # [Modified in PQ:EIP8530]
    LIMIT = MAX_ATTESTATIONS_PQ
```

### New `XMSSPubkey`

*[New in PQ:EIP8530]*

```python
class XMSSPubkey(Bytes36):
    """
    A leanXMSS public key.
    """
```

### New `XMSSSignature`

*[New in PQ:EIP8530]*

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

### New `VRFRoot`

*[New in PQ:EIP8530]*

```python
class VRFRoot(Bytes36):
    """
    The root of a validator's VRF tree.
    """
```

### New `VRFProof`

*[New in PQ:EIP8530]*

```python
class VRFProof(Vector[Bytes36]):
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

### New `BuilderPreregistrationRequests`

*[New in PQ:EIP8205]*

```python
class BuilderPreregistrationRequests(ProgressiveList[BuilderPreregistrationRequest]):
    """
    The builder preregistration requests pertaining to a single execution
    payload.
    """

    LIMIT = MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD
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

### New `BuilderPreregistrations`

*[New in PQ:EIP8205]*

```python
class BuilderPreregistrations(ProgressiveList[BuilderPreregistration]):
    """
    The builder preregistrations stored in the beacon state.
    """

    LIMIT = None
```

### New `AttestingSetIndices`

*[New in PQ]*

```python
class AttestingSetIndices(ProgressiveList[ValidatorIndex]):
    """
    Validator indices of a core or an orbit.
    """

    LIMIT = ATTESTING_SET_LIMIT
```

### New `AttestingSets`

*[New in PQ]*

```python
class AttestingSets(Vector[AttestingSet]):
    """
    The attesting sets of the previous, current and next epochs, indexed by
    epoch modulo ``ATTESTING_SET_EPOCHS``.
    """

    LENGTH = ATTESTING_SET_EPOCHS
```

### New `VoluntaryExitRequests`

*[New in PQ:EIP8531]*

```python
class VoluntaryExitRequests(ProgressiveList[VoluntaryExitRequest]):
    """
    The voluntary exit requests pertaining to a single execution payload.
    """

    LIMIT = MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD
```

### Modified `PayloadTimelinessCommittee`

*[Modified in PQ:EIP8530]*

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

*[New in PQ:EIP8530]*

| Name                   | Value                      |
| ---------------------- | -------------------------- |
| `XMSS_SIGNATURE_SIZE`  | `Uint64(1894)`             |
| `XMSS_RESERVED_LEAVES` | `Uint64(2**15)` (= 32,768) |

*Note*: The leaves below `XMSS_RESERVED_LEAVES` are reserved for the messages
that system contracts verify: the proof of possession of an EIP-8483
registration at leaf 0, preregistrations and voluntary exits. The value must
match the range those contracts use.

### Domain types

*[New in PQ]*

| Name           | Value                      |
| -------------- | -------------------------- |
| `DOMAIN_ORBIT` | `DomainType("0x12000000")` |

### Incentivization weights

*[Modified in PQ]*

| Name                   | Value        |
| ---------------------- | ------------ |
| `TIMELY_SOURCE_WEIGHT` | `Uint64(15)` |
| `TIMELY_TARGET_WEIGHT` | `Uint64(27)` |
| `TIMELY_HEAD_WEIGHT`   | `Uint64(14)` |
| `SYNC_REWARD_WEIGHT`   | `Uint64(0)`  |
| `PROPOSER_WEIGHT`      | `Uint64(8)`  |
| `WEIGHT_DENOMINATOR`   | `Uint64(64)` |

*Note*: Sync committees are removed, so their weight goes to the source and
target flags. The weights still sum to `WEIGHT_DENOMINATOR`, and the flag
weights to `WEIGHT_DENOMINATOR - PROPOSER_WEIGHT`, so the proposer's reward for
including attestations keeps its denominator, and an epoch in which every
validator attests issues the full base reward, as before the removal.

### VRF

*[New in PQ:EIP8530]*

| Name              | Value         |
| ----------------- | ------------- |
| `VRF_TREE_DEPTH`  | `Uint64(32)`  |
| `VRF_LEAF_DOMAIN` | `b"VRF_LEAF"` |

### Deposits

*[New in PQ:EIP8530]*

| Name                  | Value       |
| --------------------- | ----------- |
| `XMSS_DEPOSIT_PREFIX` | `Bytes12()` |

*Note*: A compressed BLS public key always has the top bit of its first byte
set, so no BLS public key starts with `XMSS_DEPOSIT_PREFIX`.

### Legacy domains

*[New in PQ:EIP8530]*

| Name                        | Value            |
| --------------------------- | ---------------- |
| `LEGACY_XMSS_PUBKEY_DOMAIN` | `Bytes1("0x00")` |
| `LEGACY_VRF_ROOT_DOMAIN`    | `Bytes1("0x01")` |

### Execution-layer triggered requests

*[New in PQ:EIP8205]*

| Name                                     | Value            |
| ---------------------------------------- | ---------------- |
| `VALIDATOR_PREREGISTRATION_REQUEST_TYPE` | `Bytes1("0x07")` |
| `BUILDER_PREREGISTRATION_REQUEST_TYPE`   | `Bytes1("0x08")` |

*[New in PQ]*

| Name                          | Value            |
| ----------------------------- | ---------------- |
| `VOLUNTARY_EXIT_REQUEST_TYPE` | `Bytes1("0x09")` |

## Presets

### Misc

*[New in PQ:EIP8530]*

| Name                   | Value                      |
| ---------------------- | -------------------------- |
| `PTC_SIZE_PQ`          | `Uint64(2**7)` (= 128)     |
| `ATTESTING_SET_EPOCHS` | `Uint64(3)`                |
| `ATTESTING_SET_LIMIT`  | `Uint64(2**14)` (= 16,384) |

*Note*: `ATTESTING_SET_LIMIT` bounds the core and the orbit of an attesting set
in SSZ; `CORE_SIZE + ORBIT_SIZE` must not exceed it.

The state holds the attesting sets of the previous epoch, whose attestations
blocks still include and rewards count, of the current one, and of the next,
whose duties validators look ahead to.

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

*[New in PQ:EIP8530]*

| Name                                   | Value                     |
| -------------------------------------- | ------------------------- |
| `MAX_ATTESTATIONS_PQ`                  | `Uint64(2**4)` (= 16)     |
| `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` | `Uint64(2**10)` (= 1,024) |

*Note*: `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` is at least two slots of a full
attesting set, `2 * (CORE_SIZE + ORBIT_SIZE) // SLOTS_PER_EPOCH` on mainnet, so
a block after a missed slot carries both slots' attestations. It bounds the
attestation signatures of a block, those of attester slashings included, to
about 1.85 MiB, however votes split across heads. `MAX_ATTESTATIONS_PQ`
attestations leave room for several distinct votes per slot in such a block.

### Execution

*[New in PQ:EIP8205]*

| Name                                      | Value                 |
| ----------------------------------------- | --------------------- |
| `MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD` | `Uint64(2**4)` (= 16) |

*[New in PQ:EIP8205]*

| Name                                                 | Value                       |
| ---------------------------------------------------- | --------------------------- |
| `MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD` | `Uint64(2**6)` (= 64)       |
| `MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD`   | `Uint64(2**2)` (= 4)        |
| `PREREGISTRATIONS_LIMIT`                             | `Uint64(2**19)` (= 524,288) |
| `PREREGISTRATION_EXPIRY_EPOCHS`                      | `Epoch(2**13)` (= 8,192)    |

## Configs

### Time parameters

*[New in PQ:EIP8530]*

| Name                                           | Value                     |
| ---------------------------------------------- | ------------------------- |
| `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` | `Epoch(2**14)` (= 16,384) |

### Attesting set

*[New in PQ]*

| Name         | Value                     |
| ------------ | ------------------------- |
| `CORE_SIZE`  | `Uint64(6144)`            |
| `ORBIT_SIZE` | `Uint64(2**11)` (= 2,048) |

## Containers

### Modified containers

#### `Attestation`

*[Modified in PQ:EIP8530]*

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

*[Modified in PQ:EIP8530]*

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

*[Modified in PQ:EIP8530]*

```python
class SingleAttestation(Container):
    committee_index: CommitteeIndex
    attester_index: ValidatorIndex
    data: AttestationData
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `BeaconBlockBody`

*[Modified in PQ:EIP8530:EIP8531]*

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

*[Modified in PQ:EIP8205:EIP8531]*

*Note*: The fields keep the positions they have in EIP-8530's
`ExecutionRequests`.

```python
class ExecutionRequests(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=10)

    deposits: DepositRequests
    withdrawals: WithdrawalRequests
    consolidations: ConsolidationRequests
    builder_deposits: BuilderDepositRequests
    builder_exits: BuilderExitRequests
    validator_pq_registrations: ValidatorPQRegistrationRequests
    builder_pq_registrations: BuilderPQRegistrationRequests
    # [New in PQ:EIP8205]
    validator_preregistrations: ValidatorPreregistrationRequests
    # [New in PQ:EIP8205]
    builder_preregistrations: BuilderPreregistrationRequests
    # [New in PQ]
    voluntary_exits: VoluntaryExitRequests
```

#### `BeaconState`

*[Modified in PQ:EIP8205:EIP8530]*

*Note*: `attesting_sets` holds the attesting sets of the previous, current and
next epochs, at the position of the epoch modulo `ATTESTING_SET_EPOCHS`;
`process_attesting_set_update` writes the epoch after next over the oldest.
`core_entry_balance` is the effective balance that waiting core entrants have
accumulated, see `update_core`.

```python
class BeaconState(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=53, gaps=(8, 9, 10, 22, 23, 28, 46, 47, 50))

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
    # [Modified in PQ:EIP8530]
    # Removed `validator_pq_registrations`
    # [Modified in PQ:EIP8530]
    # Removed `builder_pq_registrations`
    # [New in PQ:EIP8205]
    validator_preregistrations: ValidatorPreregistrations
    # [New in PQ:EIP8205]
    builder_preregistrations: BuilderPreregistrations
    # [New in PQ]
    attesting_sets: AttestingSets
    # [New in PQ]
    core_entry_balance: Gwei
```

#### `Builder`

*[Modified in PQ:EIP8530]*

```python
class Builder(Container):
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey
    version: Uint8
    execution_address: ExecutionAddress
    balance: Gwei
    deposit_epoch: Epoch
    withdrawable_epoch: Epoch
```

#### `BuilderDepositRequest`

*[Modified in PQ:EIP8530]*

```python
class BuilderDepositRequest(Container):
    # [Modified in PQ:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in PQ:EIP8530]
    signature: Bytes96
```

#### `BuilderExitRequest`

*[Modified in PQ:EIP8530]*

```python
class BuilderExitRequest(Container):
    source_address: ExecutionAddress
    # [Modified in PQ:EIP8530]
    pubkey: Bytes48
```

#### `ConsolidationRequest`

*[Modified in PQ:EIP8530]*

```python
class ConsolidationRequest(Container):
    source_address: ExecutionAddress
    # [Modified in PQ:EIP8530]
    source_pubkey: Bytes48
    # [Modified in PQ:EIP8530]
    target_pubkey: Bytes48
```

#### `DepositRequest`

*[Modified in PQ:EIP8530]*

```python
class DepositRequest(Container):
    # [Modified in PQ:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in PQ:EIP8530]
    signature: Bytes96
    index: Uint64
```

#### `PendingDeposit`

*[Modified in PQ:EIP8530]*

```python
class PendingDeposit(Container):
    # [Modified in PQ:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in PQ:EIP8530]
    signature: Bytes96
    slot: Slot
```

#### `Validator`

*[Modified in PQ:EIP8530]*

```python
class Validator(Container):
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey
    # [New in PQ:EIP8530]
    vrf_root: VRFRoot
    withdrawal_credentials: Bytes32
    effective_balance: Gwei
    slashed: Boolean
    activation_eligibility_epoch: Epoch
    activation_epoch: Epoch
    exit_epoch: Epoch
    withdrawable_epoch: Epoch
```

#### `WithdrawalRequest`

*[Modified in PQ:EIP8530]*

```python
class WithdrawalRequest(Container):
    source_address: ExecutionAddress
    # [Modified in PQ:EIP8530]
    validator_pubkey: Bytes48
    amount: Gwei
```

#### `PayloadAttestationMessage`

*[Modified in PQ:EIP8530]*

```python
class PayloadAttestationMessage(Container):
    validator_index: ValidatorIndex
    data: PayloadAttestationData
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedBeaconBlock`

*[Modified in PQ:EIP8530]*

```python
class SignedBeaconBlock(Container):
    message: BeaconBlock
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedBeaconBlockHeader`

*[Modified in PQ:EIP8530]*

```python
class SignedBeaconBlockHeader(Container):
    message: BeaconBlockHeader
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedExecutionPayloadBid`

*[Modified in PQ:EIP8530]*

```python
class SignedExecutionPayloadBid(Container):
    message: ExecutionPayloadBid
    # [Modified in PQ]
    signature: XMSSSignature
```

#### `SignedExecutionPayloadEnvelope`

*[Modified in PQ:EIP8530]*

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
    vrf_root: VRFRoot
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
    vrf_root: VRFRoot
    expiry_epoch: Epoch
```

#### `BuilderPreregistrationRequest`

*[New in PQ:EIP8205]*

*Note*: Before it emits a request, the system contract verifies that the binding
is signed by `pubkey`. The request therefore carries no signature.

```python
class BuilderPreregistrationRequest(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
```

#### `BuilderPreregistration`

*[New in PQ:EIP8205]*

```python
class BuilderPreregistration(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    expiry_epoch: Epoch
```

#### `AttestingSet`

*[New in PQ]*

*Note*: The attesting set of `epoch`: the validators of the core and of the
orbit, each in the order of their indices, and the number of candidates the
orbit was drawn from, which scales its rewards.

```python
class AttestingSet(Container):
    epoch: Epoch
    core: AttestingSetIndices
    orbit: AttestingSetIndices
    orbit_candidate_count: Uint64
```

#### `VoluntaryExitRequest`

*[New in PQ:EIP8531]*

*Note*: Before it emits a request, the system contract verifies that the exit is
signed by `pubkey`. The request therefore carries no signature.

```python
class VoluntaryExitRequest(Container):
    pubkey: XMSSPubkey
```

## Helpers

### Crypto

#### New `shake256`

*[New in PQ:EIP8530]*

```python
def shake256(data: bytes) -> Bytes36:
    """
    Return the first 36 bytes of the SHAKE256 output of ``data``.
    """
    return Bytes36(shake256_hash(data).digest(36))
```

#### New `xmss_sign`

*[New in PQ:EIP8530]*

*Note*: An XMSS key can sign once at each leaf. A signer must never sign two
messages at the same leaf, see the
[honest validator guide](./validator.md#protection-best-practices).

```python
def xmss_sign(privkey: Bytes32, leaf_index: Uint64, message: Bytes36) -> XMSSSignature:
    """
    Return the signature of ``message`` at ``leaf_index``.
    """
    return XMSSSignature(xmss.Sign(privkey, leaf_index, message))
```

#### New `xmss_verify`

*[New in PQ:EIP8530]*

*Note*: No signature at a reserved leaf is accepted. Those leaves sign the
messages that system contracts verify, such as the proof of possession at leaf
0, which are public and often made with other tools than the validator client,
so a second message signed at one of them would let anyone forge signatures at
it.

```python
def xmss_verify(pubkey: XMSSPubkey, message: Bytes36, signature: XMSSSignature) -> bool:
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

#### Modified `compute_signing_root`

*[Modified in PQ:EIP8530]*

```python
def compute_signing_root(ssz_object: SSZObject, domain: Domain) -> Bytes36:
    """
    Return the signing root for the corresponding signing data, padded with
    zero bytes to the 36 bytes that leanXMSS signs.
    """
    signing_root = hash_tree_root(
        SigningData(
            object_root=hash_tree_root(ssz_object),
            domain=domain,
        )
    )
    # [Modified in PQ]
    return Bytes36(signing_root + Bytes4())
```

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

*[Modified in PQ:EIP8530]*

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

*[New in PQ:EIP8530]*

*Note*: A leaf commits to its index as well as its secret, so no two leaves of a
tree are the same, even if its secrets repeat. A validator cannot save work by
repeating a small subtree in place of computing the whole tree.

```python
def compute_vrf_leaf(secret: Bytes36, index: Uint64) -> Bytes36:
    """
    Return the leaf at ``index`` of a VRF tree, which commits to ``secret``.
    """
    return shake256(VRF_LEAF_DOMAIN + secret + uint_to_bytes(index))
```

#### New `compute_legacy_xmss_pubkey`

*[New in PQ:EIP8530]*

```python
def compute_legacy_xmss_pubkey(pubkey: Bytes48) -> XMSSPubkey:
    """
    Return the XMSS public key derived from the BLS public key ``pubkey``.
    """
    return XMSSPubkey(shake256(pubkey + LEGACY_XMSS_PUBKEY_DOMAIN))
```

#### New `compute_legacy_vrf_root`

*[New in PQ:EIP8530]*

```python
def compute_legacy_vrf_root(pubkey: Bytes48) -> VRFRoot:
    """
    Return the VRF root derived from the BLS public key ``pubkey``.
    """
    return VRFRoot(shake256(pubkey + LEGACY_VRF_ROOT_DOMAIN))
```

#### New `compute_deposit_pubkey`

*[New in PQ:EIP8530]*

```python
def compute_deposit_pubkey(pubkey: Bytes48) -> XMSSPubkey:
    """
    Return the XMSS public key that a deposit naming ``pubkey`` is for.
    """
    if is_legacy_pubkey(pubkey):
        return compute_legacy_xmss_pubkey(pubkey)
    return XMSSPubkey(pubkey[12:])
```

#### New `compute_deposit_vrf_root`

*[New in PQ:EIP8530]*

```python
def compute_deposit_vrf_root(deposit: PendingDeposit) -> VRFRoot:
    """
    Return the VRF root of the validator that ``deposit`` creates.
    """
    if is_legacy_pubkey(deposit.pubkey):
        return compute_legacy_vrf_root(deposit.pubkey)
    return VRFRoot(deposit.signature[:36])
```

#### New `compute_pre_fork_execution_requests_root`

*[New in PQ:EIP8530]*

```python
def compute_pre_fork_execution_requests_root(requests: ExecutionRequests) -> Root:
    """
    Return the root of ``requests`` as the pre-fork ``ExecutionRequests``.
    """
    deposits = ssz_serialize(requests.deposits)
    withdrawals = ssz_serialize(requests.withdrawals)
    consolidations = ssz_serialize(requests.consolidations)
    builder_deposits = ssz_serialize(requests.builder_deposits)
    builder_exits = ssz_serialize(requests.builder_exits)
    return hash_tree_root(
        heze.ExecutionRequests(
            deposits=ssz_deserialize(heze.DepositRequests, deposits),
            withdrawals=ssz_deserialize(heze.WithdrawalRequests, withdrawals),
            consolidations=ssz_deserialize(heze.ConsolidationRequests, consolidations),
            builder_deposits=ssz_deserialize(heze.BuilderDepositRequests, builder_deposits),
            builder_exits=ssz_deserialize(heze.BuilderExitRequests, builder_exits),
            validator_pq_registrations=requests.validator_pq_registrations,
            builder_pq_registrations=requests.builder_pq_registrations,
        )
    )
```

### Predicates

#### Modified `get_max_effective_balance`

*[Modified in PQ]*

*Note*: Bytes 1 and 2 of compounding withdrawal credentials hold the maximum
effective balance in ETH, little-endian, as in EIP-8148. Zero, which a switch to
compounding credentials leaves, and any value outside
`[MAX_EFFECTIVE_BALANCE_ELECTRA, MAX_EFFECTIVE_BALANCE_PQ]` mean
`MAX_EFFECTIVE_BALANCE_ELECTRA`, so those validators keep their credentials and
their sweep. A stored value can only raise the maximum, never lower it below
`MAX_EFFECTIVE_BALANCE_ELECTRA`. Heze does not read these bytes, so a validator
whose deposit stored a lower value can hold up to
`MAX_EFFECTIVE_BALANCE_ELECTRA` at the upgrade; a lower maximum would cut its
effective balance at the next update and let the sweep withdraw the rest without
exit churn. Lower sweep thresholds are EIP-8148's, not this fork's. A deposit
can choose the value, including one made before the upgrade, which takes effect
from it, and the upgrade sets it to `MAX_EFFECTIVE_BALANCE_PQ` for a validator
it merges above `MAX_EFFECTIVE_BALANCE_ELECTRA`. Nothing else changes it: an
EIP-7251 switch request only switches `0x01` credentials to compounding, as
before the upgrade. Every reader of the maximum effective balance goes through
this function, so the effective balance changes only in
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
        if MAX_EFFECTIVE_BALANCE_ELECTRA <= max_effective_balance <= MAX_EFFECTIVE_BALANCE_PQ:
            return max_effective_balance
        return MAX_EFFECTIVE_BALANCE_ELECTRA
    else:
        return MIN_ACTIVATION_BALANCE
```

#### New `is_legacy_pubkey`

*[New in PQ:EIP8530]*

```python
def is_legacy_pubkey(pubkey: Bytes48) -> bool:
    """
    Check if ``pubkey`` is a BLS public key rather than an XMSS public key.
    """
    return pubkey[:12] != XMSS_DEPOSIT_PREFIX
```

#### New `is_valid_vrf_proof`

*[New in PQ:EIP8530]*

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
            value = shake256(proof[height + 1] + value)
        else:
            value = shake256(value + proof[height + 1])
    return value == state.validators[validator_index].vrf_root
```

#### Modified `is_pending_validator`

*[Modified in PQ:EIP8530]*

```python
def is_pending_validator(
    pending_deposits: Sequence[PendingDeposit],
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey,
) -> bool:
    """
    Check if a pending deposit is in the queue for the given pubkey.
    """
    for pending_deposit in pending_deposits:
        # [Modified in PQ:EIP8530]
        if compute_deposit_pubkey(pending_deposit.pubkey) == pubkey:
            return True
    return False
```

#### Modified `is_valid_indexed_attestation`

*[Modified in PQ:EIP8530]*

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
        if not xmss_verify(state.validators[index].pubkey, signing_root, signature):
            return False
    return True
```

### Beacon state accessors

#### New `get_attesting_set`

*[New in PQ]*

*Note*: The assertion catches a read outside the epochs the state holds, which
would otherwise return the attesting set of an epoch three apart. The upgrade
writes an empty attesting set for the epoch before it.

```python
def get_attesting_set(state: BeaconState, epoch: Epoch) -> AttestingSet:
    """
    Return the attesting set of ``epoch``.
    """
    attesting_set = state.attesting_sets[epoch % ATTESTING_SET_EPOCHS]
    assert attesting_set.epoch == epoch
    return attesting_set
```

#### Modified `get_active_validator_indices`

*[Modified in PQ]*

*Note*: The function keeps its inherited name, so that every inherited caller
that weighs votes or totals active stake counts the attesting set: committees,
the payload timeliness committee, builder payments, attestation rewards, the
inactivity leak, the proportional slashing penalty, and every churn limit.
Justification counts the core only, see
`process_justification_and_finalization`, and so does the weak subjectivity
period. Only the base reward counts all active stake. `is_active_validator`
keeps its meaning, so a validator outside the attesting set still proposes, can
be slashed, and exits, withdraws and consolidates through the same churn. A
slashed validator outside the attesting set adds its effective balance to
`state.slashings` as any other, which raises the penalty measured against the
stake of the attesting set.

```python
def get_active_validator_indices(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
    """
    Return the attesting set (core and orbit) of ``epoch``.
    """
    # [Modified in PQ]
    attesting_set = get_attesting_set(state, epoch)
    return sorted(list(attesting_set.core) + list(attesting_set.orbit))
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

#### New `get_attesting_candidates`

*[New in PQ]*

*Note*: Every active validator holds an XMSS key: the upgrade exits the
validators that did not register, and a deposit naming a BLS public key exits
its validator.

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

*[New in PQ]*

```python
def get_total_active_stake(state: BeaconState) -> Gwei:
    """
    Return the combined effective balance of all active validators, in the
    attesting set or not.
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

*[New in PQ]*

```python
def get_total_core_balance(state: BeaconState) -> Gwei:
    """
    Return the combined effective balance of the core of the current epoch,
    whose target votes justify.
    """
    return get_total_balance(state, set(get_attesting_set(state, get_current_epoch(state)).core))
```

#### Modified `get_beacon_proposer_indices`

*[Modified in PQ]*

*Note*: Proposers are drawn from the attesting candidates, in the attesting set
or not.

```python
def get_beacon_proposer_indices(state: BeaconState, epoch: Epoch) -> ProposerIndices:
    """
    Return the proposer indices for the given ``epoch``.
    """
    # [Modified in PQ]
    indices = get_attesting_candidates(state, epoch)
    seed = get_seed(state, epoch, DOMAIN_BEACON_PROPOSER)
    return compute_proposer_indices(state, epoch, seed, indices)
```

#### New `get_core_entry_churn_limit`

*[New in PQ]*

*Note*: The entry budget of the core is this displacement churn, half the
consolidation churn, plus the effective balance of the core validators that
left, which funds the seats they freed. `compute_weak_subjectivity_period`
counts the displacement churn in full, since an entrant joins the attesting set
and the validator it replaces leaves it, and counts exit churn in full, since
the seat an exit frees refills.

```python
def get_core_entry_churn_limit(state: BeaconState) -> Gwei:
    """
    Return the effective balance that may enter the core per epoch by
    displacing its last-ranked validators.
    """
    return get_consolidation_churn_limit(state) // 2
```

#### New `get_core_rank`

*[New in PQ]*

*Note*: Validators rank for the core of an epoch by effective balance, and on a
tie by a hash of the epoch's orbit seed and their index, drawn anew each epoch.
Ranking ties by index would leave validators with the lowest indices first in
line for every freed seat, and a core of validators at the same effective
balance closed to every other validator at it. With the hash, a candidate tied
with the lowest-ranked core validator displaces it if it ranks higher, within
the entry budget, so tied validators rotate through the core at the pace of core
entry churn.

```python
def get_core_rank(
    state: BeaconState, epoch: Epoch, index: ValidatorIndex
) -> tuple[Gwei, Uint64, ValidatorIndex]:
    """
    Return the rank of the validator at ``index`` for the core of ``epoch``,
    the lowest rank first: the highest effective balance, then the lowest hash
    of the epoch's orbit seed and the index, then the lowest index.
    """
    seed = get_seed(state, epoch, DOMAIN_ORBIT)
    return (
        Gwei(MAX_EFFECTIVE_BALANCE_PQ - state.validators[index].effective_balance),
        bytes_to_uint64(sha256(seed + uint_to_bytes(index))[0:8]),
        index,
    )
```

#### New `get_core_entrants`

*[New in PQ]*

```python
def get_core_entrants(
    state: BeaconState,
    epoch: Epoch,
    core: set[ValidatorIndex],
    candidates: Sequence[ValidatorIndex],
) -> Sequence[ValidatorIndex]:
    """
    Return the candidates outside ``core`` that are not exiting, in their
    order of rank for the core of ``epoch``.
    """
    entrants = [
        index
        for index in candidates
        if index not in core and state.validators[index].exit_epoch == FAR_FUTURE_EPOCH
    ]
    return sorted(entrants, key=lambda index: get_core_rank(state, epoch, index))
```

#### New `get_lowest_balance_core_validator`

*[New in PQ]*

```python
def get_lowest_balance_core_validator(
    state: BeaconState, epoch: Epoch, core: set[ValidatorIndex]
) -> ValidatorIndex:
    """
    Return the core validator with the last rank for the core of ``epoch``.
    """
    return max(core, key=lambda index: get_core_rank(state, epoch, index))
```

#### New `can_enter_core`

*[New in PQ]*

```python
def can_enter_core(
    state: BeaconState, epoch: Epoch, core: set[ValidatorIndex], index: ValidatorIndex
) -> bool:
    """
    Check if the validator at ``index`` can enter ``core``: ``core`` has a free
    seat, or its last validator ranks below it for the core of ``epoch``.
    """
    if len(core) < CORE_SIZE:
        return True
    lowest = get_lowest_balance_core_validator(state, epoch, core)
    return get_core_rank(state, epoch, index) < get_core_rank(state, epoch, lowest)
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
`get_active_validator_indices`), so a change of the attesting set changes no
validator's base reward.

```python
def get_base_reward_per_increment(state: BeaconState) -> Gwei:
    return Gwei(
        EFFECTIVE_BALANCE_INCREMENT
        * BASE_REWARD_FACTOR
        # [Modified in PQ]
        // integer_squareroot(get_total_active_stake(state))
    )
```

#### New `get_attester_base_reward`

*[New in PQ]*

*Note*: The proposer's reward for including an attestation is built from the
base rewards of its attesters. That of a validator of the orbit is multiplied as
its flag rewards are, see `scale_orbit_deltas`, so that the proposer is paid in
expectation as if every candidate attested.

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

#### New `get_builder_preregistration`

*[New in PQ:EIP8205]*

```python
def get_builder_preregistration(
    state: BeaconState, pubkey: XMSSPubkey
) -> BuilderPreregistration | None:
    """
    Return the builder preregistration of ``pubkey``, if any.
    """
    for preregistration in state.builder_preregistrations:
        if preregistration.pubkey == pubkey:
            return preregistration
    return None
```

### Beacon state mutators

#### Modified `queue_excess_active_balance`

*[Modified in PQ:EIP8530]*

```python
def queue_excess_active_balance(state: BeaconState, index: ValidatorIndex) -> None:
    balance = state.balances[index]
    if balance > MIN_ACTIVATION_BALANCE:
        excess_balance = balance - MIN_ACTIVATION_BALANCE
        state.balances[index] = MIN_ACTIVATION_BALANCE
        validator = state.validators[index]
        state.pending_deposits.append(
            PendingDeposit(
                # [Modified in PQ:EIP8530]
                pubkey=Bytes48(XMSS_DEPOSIT_PREFIX + validator.pubkey),
                withdrawal_credentials=validator.withdrawal_credentials,
                amount=excess_balance,
                # [Modified in PQ:EIP8530]
                signature=Bytes96(),
                slot=GENESIS_SLOT,
            )
        )
```

#### Modified `initiate_validator_exit`

*[Modified in PQ:EIP8530]*

*Note*: This no longer removes the PQ registration.

```python
def initiate_validator_exit(state: BeaconState, index: ValidatorIndex) -> None:
    """
    Initiate the exit of the validator with index ``index``.
    """
    validator = state.validators[index]
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return

    exit_queue_epoch = compute_exit_epoch_and_update_churn(state, validator.effective_balance)

    validator.exit_epoch = exit_queue_epoch
    validator.withdrawable_epoch = validator.exit_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
```

#### Modified `initiate_validator_consolidation`

*[Modified in PQ:EIP8530]*

*Note*: This no longer removes the PQ registration.

```python
def initiate_validator_consolidation(
    state: BeaconState,
    source_index: ValidatorIndex,
    target_index: ValidatorIndex,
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
```

#### Modified `initiate_builder_exit`

*[Modified in PQ:EIP8530]*

*Note*: This no longer removes the PQ registration.

```python
def initiate_builder_exit(state: BeaconState, builder_index: BuilderIndex) -> None:
    """
    Initiate the exit of the builder with index ``index``.
    """
    builder = state.builders[builder_index]
    builder.withdrawable_epoch = get_current_epoch(state) + MIN_BUILDER_WITHDRAWABILITY_DELAY
```

#### New `enter_core`

*[New in PQ]*

```python
def enter_core(
    state: BeaconState, epoch: Epoch, core: set[ValidatorIndex], index: ValidatorIndex
) -> None:
    """
    Add the validator at ``index`` to ``core``, replacing its last validator
    for the core of ``epoch`` if ``core`` is full.
    """
    if len(core) >= CORE_SIZE:
        core.remove(get_lowest_balance_core_validator(state, epoch, core))
    core.add(index)
```

#### New `update_core`

*[New in PQ]*

*Note*: Entrants enter in their order of rank, see `get_core_rank`, into a free
seat or in place of the last-ranked core validator, while the entry budget
covers their effective balance. The budget is what waiting entrants accumulated,
plus `get_core_entry_churn_limit`, plus the effective balance of the core
validators that left by exiting or by being slashed: what leaves the core funds
the seats it frees, and an entrant larger than that waits for the excess. One
that does not fit keeps the budget for the next epoch, so a validator of up to
`MAX_EFFECTIVE_BALANCE_PQ` enters in time; once no entrant waits, nothing
accumulates. So the effective balance entering the core over any epochs is at
most the budget carried into them plus their churn plus what left the core, and
the carry is at most `MAX_EFFECTIVE_BALANCE_PQ`.

As an activation needs a finalized eligibility epoch, no validator enters the
core during an inactivity leak, and the budget gains no churn. It keeps the
effective balance of the core validators that leave, up to
`MAX_EFFECTIVE_BALANCE_PQ`, so their seats refill once the leak ends, at once up
to that balance and then from later departures and churn. The cap keeps core
entry after a leak stricter than the activations after a stall, where every
validator whose eligibility epoch becomes finalized activates at once. A core
that the leak has emptied takes entrants within the budget, since justification
counts only the core: an empty core would justify with no votes, as its total is
floored at `EFFECTIVE_BALANCE_INCREMENT`.

```python
def update_core(
    state: BeaconState, epoch: Epoch, candidates: Sequence[ValidatorIndex]
) -> Sequence[ValidatorIndex]:
    """
    Return the core of ``epoch``: the previous core, less the validators that
    are no longer candidates, with the entrants that fill its free seats or
    outrank its last-ranked validators, within the entry budget.
    """
    previous = get_attesting_set(state, Epoch(epoch - 1)).core
    core = set(previous) & set(candidates)
    # The effective balance of the core validators that left funds their seats
    departed = sum(state.validators[index].effective_balance for index in set(previous) - core)
    # No entrants while finality is stalled, unless the core is empty
    if is_in_inactivity_leak(state) and len(core) > 0:
        state.core_entry_balance = min(
            state.core_entry_balance + departed, MAX_EFFECTIVE_BALANCE_PQ
        )
        return sorted(core)
    budget = state.core_entry_balance + get_core_entry_churn_limit(state) + departed
    for index in get_core_entrants(state, epoch, core, candidates):
        if not can_enter_core(state, epoch, core, index):
            break
        balance = state.validators[index].effective_balance
        # Keep the budget for the entrant that waits
        if balance > budget:
            state.core_entry_balance = budget
            return sorted(core)
        enter_core(state, epoch, core, index)
        budget -= balance
    state.core_entry_balance = Gwei(0)
    return sorted(core)
```

#### New `compute_orbit`

*[New in PQ]*

```python
def compute_orbit(
    state: BeaconState, epoch: Epoch, pool: Sequence[ValidatorIndex]
) -> Sequence[ValidatorIndex]:
    """
    Return ``ORBIT_SIZE`` validators of ``pool``, drawn uniformly without
    replacement, in the order of their indices.
    """
    seed = get_seed(state, epoch, DOMAIN_ORBIT)
    size = min(ORBIT_SIZE, len(pool))
    return sorted(
        pool[compute_shuffled_index(Uint64(i), Uint64(len(pool)), seed)] for i in range(size)
    )
```

#### New `compute_attesting_set`

*[New in PQ]*

```python
def compute_attesting_set(
    state: BeaconState,
    epoch: Epoch,
    core: Sequence[ValidatorIndex],
    candidates: Sequence[ValidatorIndex],
) -> AttestingSet:
    """
    Return the attesting set of ``epoch``: ``core``, and an orbit drawn from the
    other candidates.
    """
    pool = [index for index in candidates if index not in set(core)]
    return AttestingSet(
        epoch=epoch,
        core=AttestingSetIndices(data=core),
        orbit=AttestingSetIndices(data=compute_orbit(state, epoch, pool)),
        orbit_candidate_count=Uint64(len(pool)),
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

#### New `remove_builder_preregistration`

*[New in PQ:EIP8205]*

```python
def remove_builder_preregistration(state: BeaconState, pubkey: XMSSPubkey) -> None:
    """
    Remove the builder preregistration of ``pubkey``.
    """
    state.builder_preregistrations = BuilderPreregistrations(
        data=[
            preregistration
            for preregistration in state.builder_preregistrations
            if preregistration.pubkey != pubkey
        ]
    )
```

## Beacon chain state transition function

### Modified `verify_block_signature`

*[Modified in PQ:EIP8530]*

```python
def verify_block_signature(state: BeaconState, signed_block: SignedBeaconBlock) -> bool:
    proposer = state.validators[signed_block.message.proposer_index]
    signing_root = compute_signing_root(
        signed_block.message, get_domain(state, DOMAIN_BEACON_PROPOSER)
    )
    # [Modified in PQ:EIP8530]
    return xmss_verify(proposer.pubkey, signing_root, signed_block.signature)
```

### Epoch processing

#### Modified `process_epoch`

*[Modified in PQ:EIP8205:EIP8530]*

*Note*: `process_attesting_set_update` runs once effective balances are final,
and before `process_ptc_window`, which reads the committees of the epoch after
next.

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
    # [Modified in PQ]
    # Removed `process_sync_committee_updates`
    process_proposer_lookahead(state)
    # [New in PQ]
    process_attesting_set_update(state)
    process_ptc_window(state)
    # [New in PQ:EIP8205]
    process_preregistration_expiry(state)
```

#### Modified `process_justification_and_finalization`

*[Modified in PQ]*

*Note*: Only the target votes of the core count, against the stake of the core
of the current epoch. The core changes within the churn limits, as the active
set does in Heze, except that the seat of a slashed validator refills outside
them, funded by its effective balance, see `update_core`; the validator that
left is slashable already. So two conflicting finalized checkpoints make at
least a third of the core's stake slashable, less what churned between them. The
orbit is drawn anew each epoch, so counting its votes would subtract up to its
weight from that bound. Its votes are still paid, and count neither here nor in
fork choice.

```python
def process_justification_and_finalization(state: BeaconState) -> None:
    # Initial FFG checkpoint values have a `0x00` stub for `root`.
    # Skip FFG updates in the first two epochs to avoid corner cases that might result in modifying this stub.
    if get_current_epoch(state) <= GENESIS_EPOCH + 1:
        return
    # [Modified in PQ]
    previous_epoch = get_previous_epoch(state)
    current_epoch = get_current_epoch(state)
    previous_indices = get_unslashed_participating_indices(
        state, TIMELY_TARGET_FLAG_INDEX, previous_epoch
    ) & set(get_attesting_set(state, previous_epoch).core)
    current_indices = get_unslashed_participating_indices(
        state, TIMELY_TARGET_FLAG_INDEX, current_epoch
    ) & set(get_attesting_set(state, current_epoch).core)
    total_core_balance = get_total_core_balance(state)
    previous_target_balance = get_total_balance(state, previous_indices)
    current_target_balance = get_total_balance(state, current_indices)
    weigh_justification_and_finalization(
        state, total_core_balance, previous_target_balance, current_target_balance
    )
```

#### Modified `process_rewards_and_penalties`

*[Modified in PQ]*

*Note*: A validator of the orbit is one of `orbit_candidate_count` validators
that could have been drawn, so its flag rewards and penalties are scaled by that
count over the size of the orbit. In expectation a registered validator outside
the core is then paid and penalized as an attester for the same record. Its
inactivity penalty is not scaled. The leak has to drain only the core, whose
votes justify, and it does so as in Heze. The inactivity score of a validator
outside the core moves only in the epochs it is in the orbit, so over a leak it
loses about the square of the orbit size over the candidate count of what a core
validator loses.

```python
def process_rewards_and_penalties(state: BeaconState) -> None:
    # No rewards are applied at the end of `GENESIS_EPOCH` because rewards are for work done in the previous epoch
    if get_current_epoch(state) == GENESIS_EPOCH:
        return

    flag_deltas = [
        scale_orbit_deltas(state, get_flag_index_deltas(state, flag_index))
        for flag_index in range(len(PARTICIPATION_FLAG_WEIGHTS))
    ]
    deltas = flag_deltas + [get_inactivity_penalty_deltas(state)]
    for rewards, penalties in deltas:
        for index in range(len(state.validators)):
            increase_balance(state, ValidatorIndex(index), rewards[index])
            decrease_balance(state, ValidatorIndex(index), penalties[index])
```

#### New `scale_orbit_deltas`

*[New in PQ]*

```python
def scale_orbit_deltas(
    state: BeaconState, deltas: tuple[Sequence[Gwei], Sequence[Gwei]]
) -> tuple[Sequence[Gwei], Sequence[Gwei]]:
    """
    Return ``deltas`` with those of the previous epoch's orbit multiplied by its
    number of candidates over its size.
    """
    rewards, penalties = list(deltas[0]), list(deltas[1])
    attesting_set = get_attesting_set(state, get_previous_epoch(state))
    orbit, count = attesting_set.orbit, attesting_set.orbit_candidate_count
    for index in orbit:
        rewards[index] = Gwei(rewards[index] * count // len(orbit))
        penalties[index] = Gwei(penalties[index] * count // len(orbit))
    return rewards, penalties
```

#### Modified `get_flag_index_deltas`

*[Modified in PQ]*

*Note*: The participating stake of the previous epoch is weighed against the
total of the previous epoch's attesting set, whose members it holds, not against
the current epoch's. The orbit is drawn anew each epoch, so the current epoch's
attesting set can hold less stake than the previous epoch's participants, and a
reward share above 1 would overpay.

```python
def get_flag_index_deltas(
    state: BeaconState, flag_index: int
) -> tuple[Sequence[Gwei], Sequence[Gwei]]:
    """
    Return the deltas for a given ``flag_index`` by scanning through the participation flags.
    """
    rewards = [Gwei(0)] * len(state.validators)
    penalties = [Gwei(0)] * len(state.validators)
    previous_epoch = get_previous_epoch(state)
    unslashed_participating_indices = get_unslashed_participating_indices(
        state, flag_index, previous_epoch
    )
    weight = PARTICIPATION_FLAG_WEIGHTS[flag_index]
    unslashed_participating_balance = get_total_balance(state, unslashed_participating_indices)
    unslashed_participating_increments = (
        unslashed_participating_balance // EFFECTIVE_BALANCE_INCREMENT
    )
    # [Modified in PQ]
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
    return rewards, penalties
```

#### New `process_attesting_set_update`

*[New in PQ]*

*Note*: The attesting set of the epoch after next is fixed when its seed is,
from the effective balances, registrations and finality of the state at the end
of the current epoch. So its committees, and the duties of its validators, are
known an epoch ahead, as its proposers are, and caches keyed by the seed or the
dependent root stay correct.

```python
def process_attesting_set_update(state: BeaconState) -> None:
    """
    Fix the attesting set of the epoch after next.
    """
    epoch = Epoch(get_current_epoch(state) + MIN_SEED_LOOKAHEAD + 1)
    candidates = get_attesting_candidates(state, epoch)
    core = update_core(state, epoch, candidates)
    state.attesting_sets[epoch % ATTESTING_SET_EPOCHS] = compute_attesting_set(
        state, epoch, core, candidates
    )
```

#### Modified `apply_pending_deposit`

*[Modified in PQ:EIP8530]*

*Note*: Deposits carry no signature, so a deposit for a new validator is not
verified. The validator of a legacy deposit is exited at once without consuming
exit churn, since it was never active, and becomes withdrawable after
`MIN_VALIDATOR_WITHDRAWABILITY_DELAY` epochs, as after any exit.

```python
def apply_pending_deposit(state: BeaconState, deposit: PendingDeposit) -> None:
    """
    Applies ``deposit`` to the ``state`` without creating validators with BLS withdrawal credentials.
    """
    # [New in PQ:EIP8530]
    pubkey = compute_deposit_pubkey(deposit.pubkey)
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # [Modified in PQ:EIP8530]
    if pubkey not in validator_pubkeys:
        # Do not create validators with BLS withdrawal credentials
        if deposit.withdrawal_credentials[:1] == BLS_WITHDRAWAL_PREFIX:
            return
        # [New in PQ:EIP8530]
        index = get_index_for_new_validator(state)
        add_validator_to_registry(
            state,
            # [Modified in PQ:EIP8530]
            pubkey,
            # [New in PQ:EIP8530]
            compute_deposit_vrf_root(deposit),
            deposit.withdrawal_credentials,
            deposit.amount,
        )
        # [New in PQ:EIP8530]
        if is_legacy_pubkey(deposit.pubkey):
            epoch = get_current_epoch(state)
            validator = state.validators[index]
            validator.exit_epoch = epoch
            validator.withdrawable_epoch = epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    else:
        # [Modified in PQ:EIP8530]
        validator_index = ValidatorIndex(validator_pubkeys.index(pubkey))
        increase_balance(state, validator_index, deposit.amount)
```

#### Modified `process_pending_deposits`

*[Modified in PQ:EIP8530]*

```python
def process_pending_deposits(state: BeaconState) -> None:
    next_epoch = get_current_epoch(state) + 1
    available_for_processing = state.deposit_balance_to_consume + get_activation_churn_limit(state)
    processed_amount = 0
    next_deposit_index = 0
    deposits_to_postpone = []
    is_churn_limit_reached = False
    finalized_slot = compute_start_slot_at_epoch(state.finalized_checkpoint.epoch)

    for deposit in state.pending_deposits:
        if deposit.slot > finalized_slot:
            break

        if next_deposit_index >= MAX_PENDING_DEPOSITS_PER_EPOCH:
            break

        is_validator_exited = False
        is_validator_withdrawn = False
        # [New in PQ:EIP8530]
        pubkey = compute_deposit_pubkey(deposit.pubkey)
        validator_pubkeys = [validator.pubkey for validator in state.validators]
        # [Modified in PQ:EIP8530]
        if pubkey in validator_pubkeys:
            # [Modified in PQ:EIP8530]
            validator = state.validators[ValidatorIndex(validator_pubkeys.index(pubkey))]
            is_validator_exited = validator.exit_epoch < FAR_FUTURE_EPOCH
            is_validator_withdrawn = validator.withdrawable_epoch < next_epoch

        if is_validator_withdrawn:
            apply_pending_deposit(state, deposit)
        elif is_validator_exited:
            deposits_to_postpone.append(deposit)
        else:
            is_churn_limit_reached = processed_amount + deposit.amount > available_for_processing
            if is_churn_limit_reached:
                break

            processed_amount += deposit.amount
            apply_pending_deposit(state, deposit)

        next_deposit_index += 1

    state.pending_deposits = state.pending_deposits[next_deposit_index:] + deposits_to_postpone

    if is_churn_limit_reached:
        state.deposit_balance_to_consume = available_for_processing - processed_amount
    else:
        state.deposit_balance_to_consume = Gwei(0)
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
    Remove the validator and builder preregistrations that have expired.
    """
    latest_payload_epoch = compute_epoch_at_slot(state.latest_execution_payload_bid.slot)
    state.validator_preregistrations = ValidatorPreregistrations(
        data=[
            preregistration
            for preregistration in state.validator_preregistrations
            if latest_payload_epoch < preregistration.expiry_epoch
        ]
    )
    state.builder_preregistrations = BuilderPreregistrations(
        data=[
            preregistration
            for preregistration in state.builder_preregistrations
            if latest_payload_epoch < preregistration.expiry_epoch
        ]
    )
```

### Block processing

#### Modified `process_block`

*[Modified in PQ:EIP8530]*

*Note*: Without sync aggregates, the sync committee rewards are no longer
issued. Their weight goes to the source and target flags, see the
incentivization weights, so issuance is unchanged.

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

*[Modified in PQ:EIP8530]*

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

#### Parent execution payload

##### Modified `apply_parent_execution_payload`

*[Modified in PQ:EIP8205:EIP8530:EIP8531]*

*Note*: This function queues the builder payment, processes the parent's
execution requests, updates payload availability, and updates the latest block
hash. It is called by `process_parent_execution_payload` during block processing
and by the validator during block production before computing withdrawals.

*Note*: Builder PQ registration requests are no longer processed, even those of
a full parent from before the upgrade. They are still part of the payload's
execution requests, whose root the bid commits to. Neither are validator PQ
registration requests: registration ends at the upgrade.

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
    # [Modified in PQ:EIP8530]
    # Removed `process_validator_pq_registration_request`
    # [Modified in PQ:EIP8530]
    # Removed `process_builder_pq_registration_request`
    # [New in PQ:EIP8205]
    for_ops(requests.validator_preregistrations, process_validator_preregistration_request)
    # [New in PQ:EIP8205]
    for_ops(requests.builder_preregistrations, process_builder_preregistration_request)
    # [New in PQ]
    for_ops(requests.voluntary_exits, process_voluntary_exit_request)

    # Update parent payload availability and latest block hash
    state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
    state.latest_block_hash = parent_bid.block_hash
```

##### Modified `process_parent_execution_payload`

*[Modified in PQ:EIP8205:EIP8530:EIP8531]*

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
        # [New in PQ:EIP8205]
        assert len(requests.validator_preregistrations) == 0
        assert len(requests.builder_preregistrations) == 0
        assert len(requests.voluntary_exits) == 0
        # [Modified in PQ:EIP8530]
        requests_root = compute_pre_fork_execution_requests_root(requests)
    else:
        requests_root = hash_tree_root(requests)
    # Parent was FULL -- verify the bid commitment and apply the payload
    assert requests_root == parent_bid.execution_requests_root
    apply_parent_execution_payload(state, requests)
```

#### Execution payload

##### Modified `get_execution_requests_list`

*[Modified in PQ:EIP8205:EIP8531]*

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
        # [New in PQ:EIP8205]
        (BUILDER_PREREGISTRATION_REQUEST_TYPE, execution_requests.builder_preregistrations),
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

*[Modified in PQ:EIP8530]*

```python
def verify_execution_payload_envelope_signature(
    state: BeaconState,
    signed_envelope: SignedExecutionPayloadEnvelope,
) -> bool:
    builder_index = signed_envelope.message.builder_index
    if builder_index == BUILDER_INDEX_SELF_BUILD:
        validator_index = state.latest_block_header.proposer_index
        pubkey = state.validators[validator_index].pubkey
    else:
        pubkey = state.builders[builder_index].pubkey

    signing_root = compute_signing_root(
        signed_envelope.message, get_domain(state, DOMAIN_BEACON_BUILDER)
    )
    # [Modified in PQ:EIP8530]
    return xmss_verify(pubkey, signing_root, signed_envelope.signature)
```

#### Execution payload bid

##### Modified `verify_execution_payload_bid_signature`

*[Modified in PQ:EIP8530]*

```python
def verify_execution_payload_bid_signature(
    state: BeaconState,
    signed_bid: SignedExecutionPayloadBid,
) -> bool:
    builder = state.builders[signed_bid.message.builder_index]
    signing_root = compute_signing_root(
        signed_bid.message, get_domain(state, DOMAIN_BEACON_BUILDER)
    )
    # [Modified in PQ:EIP8530]
    return xmss_verify(builder.pubkey, signing_root, signed_bid.signature)
```

##### Modified `process_execution_payload_bid`

*[Modified in PQ:EIP8530]*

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

*[Modified in PQ:EIP8530:EIP8531]*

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

*[Modified in PQ:EIP8530]*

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
        # [Modified in PQ:EIP8530]
        assert xmss_verify(proposer.pubkey, signing_root, signed_header.signature)

    slash_validator(state, header_1.proposer_index)
```

##### Modified `process_attestation`

*[Modified in PQ:EIP8530]*

*Note*: The proposer reward counts each attester's base reward through
`get_attester_base_reward`. The target epoch is the current or the previous one,
whose attesting sets the state holds.

```python
def process_attestation(
    state: BeaconState,
    attestation: Attestation,
    # [New in Gloas:EIP7732]
    parent_slot: Slot,
) -> None:
    data = attestation.data
    assert data.target.epoch in (get_previous_epoch(state), get_current_epoch(state))
    assert data.target.epoch == compute_epoch_at_slot(data.slot)
    assert data.slot + MIN_ATTESTATION_INCLUSION_DELAY <= state.slot

    # [Modified in Gloas:EIP7732]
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
    # [Modified in Gloas:EIP7732]
    participation_flag_indices = get_attestation_participation_flag_indices(
        state, data, state.slot - data.slot, parent_slot
    )

    # Verify signature
    assert is_valid_indexed_attestation(state, get_indexed_attestation(state, attestation))

    # [Modified in Gloas:EIP7732]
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
        # [New in Gloas:EIP7732]
        had_no_participation = epoch_participation[index] == 0b0000_0000
        will_set_new_flag = False

        for flag_index, weight in enumerate(PARTICIPATION_FLAG_WEIGHTS):
            if flag_index in participation_flag_indices and not has_flag(
                epoch_participation[index], flag_index
            ):
                epoch_participation[index] = add_flag(epoch_participation[index], flag_index)
                # [Modified in PQ]
                proposer_reward_numerator += (
                    get_attester_base_reward(state, index, data.target.epoch) * weight
                )
                # [New in Gloas:EIP7732]
                will_set_new_flag = True

        # [New in Gloas:EIP7732]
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

    # [New in Gloas:EIP7732]
    # Update builder payment weight
    if current_epoch_target:
        state.builder_pending_payments[SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH] = payment
    else:
        state.builder_pending_payments[data.slot % SLOTS_PER_EPOCH] = payment
```

##### Deposit requests

###### Modified `process_deposit_request`

*[Modified in PQ:EIP8205:EIP8530]*

```python
def process_deposit_request(state: BeaconState, deposit_request: DepositRequest) -> None:
    # [New in PQ:EIP8530]
    pubkey = compute_deposit_pubkey(deposit_request.pubkey)
    # [New in PQ:EIP8205]
    preregistration = get_validator_preregistration(state, pubkey)
    if preregistration is not None:
        if deposit_request.withdrawal_credentials != preregistration.withdrawal_credentials:
            return
        if VRFRoot(deposit_request.signature[:36]) != preregistration.vrf_root:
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

###### Modified `get_validator_from_deposit`

*[Modified in PQ:EIP8530]*

```python
def get_validator_from_deposit(
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey,
    # [New in PQ:EIP8530]
    vrf_root: VRFRoot,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> Validator:
    validator = Validator(
        pubkey=pubkey,
        # [New in PQ:EIP8530]
        vrf_root=vrf_root,
        withdrawal_credentials=withdrawal_credentials,
        effective_balance=Gwei(0),
        slashed=Boolean(False),
        activation_eligibility_epoch=FAR_FUTURE_EPOCH,
        activation_epoch=FAR_FUTURE_EPOCH,
        exit_epoch=FAR_FUTURE_EPOCH,
        withdrawable_epoch=FAR_FUTURE_EPOCH,
    )

    max_effective_balance = get_max_effective_balance(validator)
    validator.effective_balance = min(
        amount - amount % EFFECTIVE_BALANCE_INCREMENT, max_effective_balance
    )

    return validator
```

###### Modified `add_validator_to_registry`

*[Modified in PQ:EIP8530]*

```python
def add_validator_to_registry(
    state: BeaconState,
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey,
    # [New in PQ:EIP8530]
    vrf_root: VRFRoot,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> None:
    index = get_index_for_new_validator(state)
    # [Modified in PQ:EIP8530]
    validator = get_validator_from_deposit(pubkey, vrf_root, withdrawal_credentials, amount)
    set_or_append_list(state.validators, index, validator)
    set_or_append_list(state.balances, index, amount)
    set_or_append_list(state.previous_epoch_participation, index, ParticipationFlags(0b0000_0000))
    set_or_append_list(state.current_epoch_participation, index, ParticipationFlags(0b0000_0000))
    set_or_append_list(state.inactivity_scores, index, Uint64(0))
```

##### Builder deposit requests

###### Modified `add_builder_to_registry`

*[Modified in PQ:EIP8530]*

```python
def add_builder_to_registry(
    state: BeaconState,
    # [Modified in PQ:EIP8530]
    pubkey: XMSSPubkey,
    version: Uint8,
    execution_address: ExecutionAddress,
    amount: Gwei,
    slot: Slot,
) -> None:
    set_or_append_list(
        state.builders,
        get_index_for_new_builder(state),
        Builder(
            pubkey=pubkey,
            version=version,
            execution_address=execution_address,
            balance=amount,
            deposit_epoch=compute_epoch_at_slot(slot),
            withdrawable_epoch=FAR_FUTURE_EPOCH,
        ),
    )
```

###### Modified `process_builder_deposit_request`

*[Modified in PQ:EIP8205:EIP8530]*

```python
def process_builder_deposit_request(state: BeaconState, request: BuilderDepositRequest) -> None:
    if not is_builder_withdrawal_credential(request.withdrawal_credentials):
        return

    # [New in PQ:EIP8530]
    pubkey = compute_deposit_pubkey(request.pubkey)
    # [New in PQ:EIP8205]
    preregistration = get_builder_preregistration(state, pubkey)
    if preregistration is not None:
        if request.withdrawal_credentials != preregistration.withdrawal_credentials:
            return
        remove_builder_preregistration(state, pubkey)

    builder_pubkeys = [builder.pubkey for builder in state.builders]
    # [Modified in PQ:EIP8530]
    if pubkey not in builder_pubkeys:
        # [New in PQ:EIP8530]
        builder_index = get_index_for_new_builder(state)
        add_builder_to_registry(
            state,
            # [Modified in PQ:EIP8530]
            pubkey,
            PAYLOAD_BUILDER_VERSION,
            ExecutionAddress(request.withdrawal_credentials[12:]),
            request.amount,
            state.slot,
        )
        # [New in PQ:EIP8530]
        if is_legacy_pubkey(request.pubkey):
            initiate_builder_exit(state, builder_index)
    else:
        # [Modified in PQ:EIP8530]
        builder_index = BuilderIndex(builder_pubkeys.index(pubkey))
        builder = state.builders[builder_index]

        if builder.withdrawable_epoch != FAR_FUTURE_EPOCH and builder.balance == 0:
            epoch = get_current_epoch(state)
            builder.withdrawable_epoch = epoch + MIN_BUILDER_WITHDRAWABILITY_DELAY

        builder.balance += request.amount
```

##### Builder exit requests

###### Modified `process_builder_exit_request`

*[Modified in PQ:EIP8530]*

```python
def process_builder_exit_request(state: BeaconState, request: BuilderExitRequest) -> None:
    # [New in PQ:EIP8530]
    pubkey = XMSSPubkey(request.pubkey[12:])
    builder_pubkeys = [builder.pubkey for builder in state.builders]
    # [Modified in PQ:EIP8530]
    if pubkey not in builder_pubkeys:
        return

    # [Modified in PQ:EIP8530]
    builder_index = BuilderIndex(builder_pubkeys.index(pubkey))
    builder = state.builders[builder_index]

    if not is_active_builder(state, builder_index):
        return
    if builder.execution_address != request.source_address:
        return
    if get_pending_balance_to_withdraw_for_builder(state, builder_index) != 0:
        return

    initiate_builder_exit(state, builder_index)
```

##### Execution-layer withdrawal requests

###### Modified `process_withdrawal_request`

*[Modified in PQ:EIP8530]*

```python
def process_withdrawal_request(state: BeaconState, withdrawal_request: WithdrawalRequest) -> None:
    # [New in PQ:EIP8530]
    if is_legacy_pubkey(withdrawal_request.validator_pubkey):
        return

    amount = withdrawal_request.amount
    is_full_exit_request = amount == FULL_EXIT_REQUEST_AMOUNT

    if (
        len(state.pending_partial_withdrawals) == PENDING_PARTIAL_WITHDRAWALS_LIMIT
        and not is_full_exit_request
    ):
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # [Modified in PQ:EIP8530]
    request_pubkey = XMSSPubkey(withdrawal_request.validator_pubkey[12:])
    if request_pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(request_pubkey))
    validator = state.validators[index]

    has_correct_credential = has_execution_withdrawal_credential(validator)
    is_correct_source_address = (
        validator.withdrawal_credentials[12:] == withdrawal_request.source_address
    )
    if not (has_correct_credential and is_correct_source_address):
        return
    if not is_active_validator(validator, get_current_epoch(state)):
        return
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if get_current_epoch(state) < validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return

    pending_balance_to_withdraw = get_pending_balance_to_withdraw(state, index)

    if is_full_exit_request:
        if pending_balance_to_withdraw == 0:
            initiate_validator_exit(state, index)
        return

    has_sufficient_effective_balance = validator.effective_balance >= MIN_ACTIVATION_BALANCE
    has_excess_balance = (
        state.balances[index] > MIN_ACTIVATION_BALANCE + pending_balance_to_withdraw
    )

    if (
        has_compounding_withdrawal_credential(validator)
        and has_sufficient_effective_balance
        and has_excess_balance
    ):
        to_withdraw = min(
            state.balances[index] - MIN_ACTIVATION_BALANCE - pending_balance_to_withdraw, amount
        )
        exit_queue_epoch = compute_exit_epoch_and_update_churn(state, to_withdraw)
        withdrawable_epoch = exit_queue_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
        state.pending_partial_withdrawals.append(
            PendingPartialWithdrawal(
                validator_index=index,
                amount=to_withdraw,
                withdrawable_epoch=withdrawable_epoch,
            )
        )
```

##### Execution-layer consolidation requests

###### Modified `is_valid_switch_to_compounding_request`

*[Modified in PQ:EIP8530]*

```python
def is_valid_switch_to_compounding_request(
    state: BeaconState,
    consolidation_request: ConsolidationRequest,
) -> bool:
    if consolidation_request.source_pubkey != consolidation_request.target_pubkey:
        return False

    # [Modified in PQ:EIP8530]
    source_pubkey = XMSSPubkey(consolidation_request.source_pubkey[12:])
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if source_pubkey not in validator_pubkeys:
        return False

    source_validator = state.validators[ValidatorIndex(validator_pubkeys.index(source_pubkey))]

    if source_validator.withdrawal_credentials[12:] != consolidation_request.source_address:
        return False

    if not has_eth1_withdrawal_credential(source_validator):
        return False

    current_epoch = get_current_epoch(state)
    if not is_active_validator(source_validator, current_epoch):
        return False

    if source_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return False

    return True
```

###### Modified `process_consolidation_request`

*[Modified in PQ:EIP8530]*

```python
def process_consolidation_request(
    state: BeaconState,
    consolidation_request: ConsolidationRequest,
) -> None:
    # [New in PQ:EIP8530]
    if is_legacy_pubkey(consolidation_request.source_pubkey):
        return
    if is_legacy_pubkey(consolidation_request.target_pubkey):
        return

    if is_valid_switch_to_compounding_request(state, consolidation_request):
        validator_pubkeys = [validator.pubkey for validator in state.validators]
        # [Modified in PQ:EIP8530]
        request_source_pubkey = XMSSPubkey(consolidation_request.source_pubkey[12:])
        source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
        switch_to_compounding_validator(state, source_index)
        return

    if consolidation_request.source_pubkey == consolidation_request.target_pubkey:
        return
    if len(state.pending_consolidations) == PENDING_CONSOLIDATIONS_LIMIT:
        return
    if get_consolidation_churn_limit(state) <= MIN_ACTIVATION_BALANCE:
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # [Modified in PQ:EIP8530]
    request_source_pubkey = XMSSPubkey(consolidation_request.source_pubkey[12:])
    request_target_pubkey = XMSSPubkey(consolidation_request.target_pubkey[12:])
    if request_source_pubkey not in validator_pubkeys:
        return
    if request_target_pubkey not in validator_pubkeys:
        return
    source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
    target_index = ValidatorIndex(validator_pubkeys.index(request_target_pubkey))
    source_validator = state.validators[source_index]
    target_validator = state.validators[target_index]

    has_correct_credential = has_execution_withdrawal_credential(source_validator)
    is_correct_source_address = (
        source_validator.withdrawal_credentials[12:] == consolidation_request.source_address
    )
    if not (has_correct_credential and is_correct_source_address):
        return

    if not has_compounding_withdrawal_credential(target_validator):
        return

    current_epoch = get_current_epoch(state)
    if not is_active_validator(source_validator, current_epoch):
        return
    if not is_active_validator(target_validator, current_epoch):
        return
    if source_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if target_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if current_epoch < source_validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return
    if get_pending_balance_to_withdraw(state, source_index) > 0:
        return

    initiate_validator_consolidation(state, source_index, target_index)
```

##### Validator preregistration requests

###### New `process_validator_preregistration_request`

*[New in PQ:EIP8205]*

```python
def process_validator_preregistration_request(
    state: BeaconState,
    request: ValidatorPreregistrationRequest,
) -> None:
    """
    Preregister ``request.pubkey`` with its withdrawal credentials and VRF
    root, unless the preregistrations are full or the key is already
    preregistered, a validator, or in a pending deposit.
    """
    if len(state.validator_preregistrations) >= PREREGISTRATIONS_LIMIT:
        return
    if get_validator_preregistration(state, request.pubkey) is not None:
        return
    if request.pubkey in [validator.pubkey for validator in state.validators]:
        return
    if is_pending_validator(state.pending_deposits, request.pubkey):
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

##### Builder preregistration requests

###### New `process_builder_preregistration_request`

*[New in PQ:EIP8205]*

```python
def process_builder_preregistration_request(
    state: BeaconState,
    request: BuilderPreregistrationRequest,
) -> None:
    """
    Preregister ``request.pubkey`` with its withdrawal credentials, unless the
    preregistrations are full or the key is already preregistered or a builder.
    """
    if len(state.builder_preregistrations) >= PREREGISTRATIONS_LIMIT:
        return
    if get_builder_preregistration(state, request.pubkey) is not None:
        return
    if request.pubkey in [builder.pubkey for builder in state.builders]:
        return

    state.builder_preregistrations.append(
        BuilderPreregistration(
            pubkey=request.pubkey,
            withdrawal_credentials=request.withdrawal_credentials,
            expiry_epoch=get_current_epoch(state) + PREREGISTRATION_EXPIRY_EPOCHS,
        )
    )
```

##### Voluntary exit requests

###### New `process_voluntary_exit_request`

*[New in PQ:EIP8531]*

```python
def process_voluntary_exit_request(state: BeaconState, request: VoluntaryExitRequest) -> None:
    """
    Initiate the exit of the validator with ``request.pubkey`` if it can exit.
    """
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if request.pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(request.pubkey))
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
