# Izar -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [Modified `Attestations`](#modified-attestations)
  - [Modified `AttesterSlashings`](#modified-attesterslashings)
  - [Modified `PayloadTimelinessCommittee`](#modified-payloadtimelinesscommittee)
  - [New `VRFRoot`](#new-vrfroot)
  - [New `VRFProof`](#new-vrfproof)
  - [New `XMSSPubkey`](#new-xmsspubkey)
  - [New `XMSSSignature`](#new-xmsssignature)
  - [New `XMSSSignatures`](#new-xmsssignatures)
  - [New `ValidatorPreregistrationRequests`](#new-validatorpreregistrationrequests)
  - [New `BuilderPreregistrationRequests`](#new-builderpreregistrationrequests)
  - [New `ValidatorPreregistrations`](#new-validatorpreregistrations)
  - [New `BuilderPreregistrations`](#new-builderpreregistrations)
  - [New `VoluntaryExitRequests`](#new-voluntaryexitrequests)
  - [New `SweepThresholdRequests`](#new-sweepthresholdrequests)
  - [New `AttestingSetIndices`](#new-attestingsetindices)
  - [New `AttestingSets`](#new-attestingsets)
- [Constants](#constants)
  - [Incentivization weights](#incentivization-weights)
  - [Domains](#domains)
  - [XMSS](#xmss)
  - [VRF](#vrf)
  - [Deposits](#deposits)
  - [Legacy domains](#legacy-domains)
  - [Execution-layer triggered requests](#execution-layer-triggered-requests)
  - [Misc](#misc)
- [Presets](#presets)
  - [Misc](#misc-1)
  - [Gwei values](#gwei-values)
  - [Max operations per block](#max-operations-per-block)
  - [Execution](#execution)
- [Configs](#configs)
  - [Time parameters](#time-parameters)
  - [Attesting set](#attesting-set)
- [Containers](#containers)
  - [Modified containers](#modified-containers)
    - [`Attestation`](#attestation)
    - [`BeaconBlockBody`](#beaconblockbody)
    - [`BeaconState`](#beaconstate)
    - [`Builder`](#builder)
    - [`BuilderDepositRequest`](#builderdepositrequest)
    - [`BuilderExitRequest`](#builderexitrequest)
    - [`ConsolidationRequest`](#consolidationrequest)
    - [`DepositRequest`](#depositrequest)
    - [`ExecutionRequests`](#executionrequests)
    - [`IndexedAttestation`](#indexedattestation)
    - [`PayloadAttestationMessage`](#payloadattestationmessage)
    - [`PendingDeposit`](#pendingdeposit)
    - [`SignedBeaconBlock`](#signedbeaconblock)
    - [`SignedBeaconBlockHeader`](#signedbeaconblockheader)
    - [`SignedExecutionPayloadBid`](#signedexecutionpayloadbid)
    - [`SignedExecutionPayloadEnvelope`](#signedexecutionpayloadenvelope)
    - [`SingleAttestation`](#singleattestation)
    - [`Validator`](#validator)
    - [`WithdrawalRequest`](#withdrawalrequest)
  - [New containers](#new-containers)
    - [`ValidatorPreregistrationRequest`](#validatorpreregistrationrequest)
    - [`ValidatorPreregistration`](#validatorpreregistration)
    - [`BuilderPreregistrationRequest`](#builderpreregistrationrequest)
    - [`BuilderPreregistration`](#builderpreregistration)
    - [`VoluntaryExitRequest`](#voluntaryexitrequest)
    - [`SetSweepThresholdRequest`](#setsweepthresholdrequest)
    - [`AttestingSet`](#attestingset)
- [Helpers](#helpers)
  - [Math](#math)
    - [New `bytes_to_uint16`](#new-bytes_to_uint16)
  - [Crypto](#crypto)
    - [New `shake256`](#new-shake256)
    - [New `xmss_sign`](#new-xmss_sign)
    - [New `xmss_verify`](#new-xmss_verify)
  - [Misc](#misc-2)
    - [Modified `compute_signing_root`](#modified-compute_signing_root)
    - [Modified `compute_balance_weighted_selection`](#modified-compute_balance_weighted_selection)
    - [Modified `compute_ptc`](#modified-compute_ptc)
    - [New `compute_legacy_xmss_pubkey`](#new-compute_legacy_xmss_pubkey)
    - [New `compute_legacy_vrf_root`](#new-compute_legacy_vrf_root)
    - [New `compute_deposit_pubkey`](#new-compute_deposit_pubkey)
    - [New `compute_vrf_leaf`](#new-compute_vrf_leaf)
    - [New `compute_deposit_vrf_root`](#new-compute_deposit_vrf_root)
    - [New `compute_pre_fork_execution_requests_root`](#new-compute_pre_fork_execution_requests_root)
  - [Predicates](#predicates)
    - [Modified `is_pending_validator`](#modified-is_pending_validator)
    - [Modified `is_valid_indexed_attestation`](#modified-is_valid_indexed_attestation)
    - [Modified `is_fully_withdrawable_validator`](#modified-is_fully_withdrawable_validator)
    - [Modified `is_partially_withdrawable_validator`](#modified-is_partially_withdrawable_validator)
    - [New `is_legacy_pubkey`](#new-is_legacy_pubkey)
    - [New `is_valid_vrf_proof`](#new-is_valid_vrf_proof)
  - [Beacon state accessors](#beacon-state-accessors)
    - [Modified `get_active_validator_indices`](#modified-get_active_validator_indices)
    - [Modified `get_eligible_validator_indices`](#modified-get_eligible_validator_indices)
    - [Modified `get_beacon_proposer_indices`](#modified-get_beacon_proposer_indices)
    - [Modified `get_base_reward_per_increment`](#modified-get_base_reward_per_increment)
    - [Modified `get_flag_index_deltas`](#modified-get_flag_index_deltas)
    - [New `get_attesting_set`](#new-get_attesting_set)
    - [New `get_attesting_candidates`](#new-get_attesting_candidates)
    - [New `get_total_active_stake`](#new-get_total_active_stake)
    - [New `get_total_core_balance`](#new-get_total_core_balance)
    - [New `get_core_target_balance`](#new-get_core_target_balance)
    - [New `get_core_entry_churn_limit`](#new-get_core_entry_churn_limit)
    - [New `get_core_rank`](#new-get_core_rank)
    - [New `get_attestation_signature_count`](#new-get_attestation_signature_count)
    - [New `get_attester_slashing_signature_count`](#new-get_attester_slashing_signature_count)
    - [New `get_orbit_attestation_signature_count`](#new-get_orbit_attestation_signature_count)
    - [New `has_valid_signature_counts`](#new-has_valid_signature_counts)
    - [New `get_attester_base_reward`](#new-get_attester_base_reward)
    - [New `get_validator_preregistration`](#new-get_validator_preregistration)
    - [New `get_builder_preregistration`](#new-get_builder_preregistration)
  - [Beacon state mutators](#beacon-state-mutators)
    - [Modified `initiate_validator_exit`](#modified-initiate_validator_exit)
    - [Modified `initiate_validator_consolidation`](#modified-initiate_validator_consolidation)
    - [Modified `initiate_builder_exit`](#modified-initiate_builder_exit)
    - [New `remove_validator_preregistration`](#new-remove_validator_preregistration)
    - [New `remove_builder_preregistration`](#new-remove_builder_preregistration)
    - [New `compute_core_indices_and_update_churn`](#new-compute_core_indices_and_update_churn)
    - [New `compute_orbit_indices`](#new-compute_orbit_indices)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Modified `verify_block_signature`](#modified-verify_block_signature)
  - [Epoch processing](#epoch-processing)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [Modified `process_justification_and_finalization`](#modified-process_justification_and_finalization)
    - [New `process_attesting_set_update`](#new-process_attesting_set_update)
    - [New `process_preregistration_expiry`](#new-process_preregistration_expiry)
    - [Modified `apply_pending_deposit`](#modified-apply_pending_deposit)
    - [Modified `process_pending_deposits`](#modified-process_pending_deposits)
    - [Modified `process_effective_balance_updates`](#modified-process_effective_balance_updates)
  - [Block processing](#block-processing)
    - [Modified `process_block`](#modified-process_block)
    - [Modified `process_randao`](#modified-process_randao)
    - [Withdrawals](#withdrawals)
      - [Modified `get_pending_partial_withdrawals`](#modified-get_pending_partial_withdrawals)
      - [Modified `get_validators_sweep_withdrawals`](#modified-get_validators_sweep_withdrawals)
    - [Execution payload](#execution-payload)
      - [Modified `get_execution_requests_list`](#modified-get_execution_requests_list)
      - [Modified `verify_execution_payload_envelope_signature`](#modified-verify_execution_payload_envelope_signature)
    - [Execution payload bid](#execution-payload-bid)
      - [Modified `verify_execution_payload_bid_signature`](#modified-verify_execution_payload_bid_signature)
      - [Modified `process_execution_payload_bid`](#modified-process_execution_payload_bid)
    - [Operations](#operations)
      - [Modified `process_operations`](#modified-process_operations)
      - [Modified `process_proposer_slashing`](#modified-process_proposer_slashing)
      - [Attestations](#attestations)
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
        - [Modified `process_consolidation_request`](#modified-process_consolidation_request)
      - [Validator preregistration requests](#validator-preregistration-requests)
        - [New `process_validator_preregistration_request`](#new-process_validator_preregistration_request)
      - [Builder preregistration requests](#builder-preregistration-requests)
        - [New `process_builder_preregistration_request`](#new-process_builder_preregistration_request)
      - [Voluntary exit requests](#voluntary-exit-requests)
        - [New `process_voluntary_exit_request`](#new-process_voluntary_exit_request)
      - [Set sweep threshold requests](#set-sweep-threshold-requests)
        - [New `process_set_sweep_threshold_request`](#new-process_set_sweep_threshold_request)
    - [Parent execution payload](#parent-execution-payload)
      - [Modified `apply_parent_execution_payload`](#modified-apply_parent_execution_payload)
      - [Modified `process_parent_execution_payload`](#modified-process_parent_execution_payload)

<!-- mdformat-toc end -->

## Introduction

Izar is a consensus-layer upgrade containing a number of features. Including:

- [EIP-8148](https://github.com/ethereum/EIPs/blob/fdb2d92d73d8118920889f6d0afa47169879a06f/EIPS/eip-8148.md):
  Custom sweep threshold for validators
- [EIP-8205](https://github.com/ethereum/EIPs/blob/26eb9245919439fad389fc6802a34f9589aa1929/EIPS/eip-8205.md):
  Withdrawal credentials preregistration
- [EIP-8390](https://github.com/ethereum/EIPs/blob/432053151fc6498519e0f118b38bac4f07b6b5ae/EIPS/eip-8390.md):
  Remove the Sync Committee
- [EIP-8530](https://github.com/ethereum/EIPs/blob/94433ac718cc93de3a0cc1ce674c019ccd4d1d5f/EIPS/eip-8530.md):
  Post-Quantum Consensus Signatures
- [EIP-8531](https://github.com/frisitano/EIPs/blob/caebdb20acad081f068a882f6b834838aa5fe421/EIPS/eip-8531.md):
  EL-Triggered Validator Voluntary Exits
- [EIP-8558](https://github.com/ethereum/EIPs/blob/92808c5065daa5690cd46c1e6973bd30e8ae6be2/EIPS/eip-8558.md):
  Post-Quantum Orbit Consensus
- [EIP-8561](https://github.com/ethereum/EIPs/blob/7dcb5d6f9035d9b0316f1c62680096a52b712fac/EIPS/eip-8561.md):
  Raise Maximum Effective Balance to 8192 ETH

*Note*: These EIPs are in draft and may change or be removed. Each link above
points to the specific version targeted by this specification, which may differ
from the latest published version of the EIPs.

## Types

### Modified `Attestations`

*[Modified in Izar:EIP8558]*

```python
class Attestations(ProgressiveList[Attestation]):
    """
    The attestations included in a beacon block.
    """

    # [Modified in Izar:EIP8558]
    LIMIT = MAX_ATTESTATIONS_IZAR
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class Attestations(ProgressiveList[Attestation]):
     """
     The attestations included in a beacon block.
     """

-    LIMIT = MAX_ATTESTATIONS_ELECTRA
+    LIMIT = MAX_ATTESTATIONS_IZAR
```

</details>

### Modified `AttesterSlashings`

*[Modified in Izar:EIP8558]*

```python
class AttesterSlashings(ProgressiveList[AttesterSlashing]):
    """
    The attester slashings included in a beacon block.
    """

    # [Modified in Izar:EIP8558]
    LIMIT = MAX_ATTESTER_SLASHINGS_IZAR
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class AttesterSlashings(ProgressiveList[AttesterSlashing]):
     """
     The attester slashings included in a beacon block.
     """

-    LIMIT = MAX_ATTESTER_SLASHINGS_ELECTRA
+    LIMIT = MAX_ATTESTER_SLASHINGS_IZAR
```

</details>

### Modified `PayloadTimelinessCommittee`

*[Modified in Izar]*

```python
class PayloadTimelinessCommittee(Vector[ValidatorIndex]):
    """
    The payload timeliness committee of a slot.
    """

    # [Modified in Izar]
    LENGTH = PTC_SIZE_IZAR
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class PayloadTimelinessCommittee(Vector[ValidatorIndex]):
     """
     The payload timeliness committee of a slot.
     """

-    LENGTH = PTC_SIZE
+    LENGTH = PTC_SIZE_IZAR
```

</details>

### New `VRFRoot`

*[New in Izar:EIP8530]*

```python
class VRFRoot(Bytes40):
    """
    The root of a validator's VRF tree.
    """
```

### New `VRFProof`

*[New in Izar:EIP8530]*

```python
class VRFProof(Vector[Bytes40]):
    """
    A secret committed to by a leaf of the tree under a validator's VRF root,
    followed by the leaf's Merkle branch.
    """

    LENGTH = VRF_TREE_DEPTH + 1
```

### New `XMSSPubkey`

*[New in Izar:EIP8530]*

```python
class XMSSPubkey(Bytes40):
    """
    A leanXMSS public key, the Merkle root followed by the public parameter.
    """
```

### New `XMSSSignature`

*[New in Izar:EIP8530]*

```python
class XMSSSignature(ByteVector):
    """
    A leanXMSS signature: the leaf index, the randomizer, the chain values, then
    the authentication path.
    """

    LENGTH = XMSS_SIGNATURE_SIZE
```

### New `XMSSSignatures`

*[New in Izar:EIP8558]*

```python
class XMSSSignatures(ProgressiveList[XMSSSignature]):
    """
    The XMSS signatures of the participants of an attestation.
    """

    LIMIT = MAX_VALIDATORS_PER_COMMITTEE * MAX_COMMITTEES_PER_SLOT
```

### New `ValidatorPreregistrationRequests`

*[New in Izar:EIP8205]*

```python
class ValidatorPreregistrationRequests(ProgressiveList[ValidatorPreregistrationRequest]):
    """
    The validator preregistration requests pertaining to a single execution
    payload.
    """

    LIMIT = MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD
```

### New `BuilderPreregistrationRequests`

*[New in Izar:EIP8205]*

```python
class BuilderPreregistrationRequests(ProgressiveList[BuilderPreregistrationRequest]):
    """
    The builder preregistration requests pertaining to a single execution
    payload.
    """

    LIMIT = MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD
```

### New `ValidatorPreregistrations`

*[New in Izar:EIP8205]*

```python
class ValidatorPreregistrations(ProgressiveList[ValidatorPreregistration]):
    """
    The validator preregistrations stored in the beacon state.
    """

    LIMIT = None
```

### New `BuilderPreregistrations`

*[New in Izar:EIP8205]*

```python
class BuilderPreregistrations(ProgressiveList[BuilderPreregistration]):
    """
    The builder preregistrations stored in the beacon state.
    """

    LIMIT = None
```

### New `VoluntaryExitRequests`

*[New in Izar:EIP8531]*

```python
class VoluntaryExitRequests(ProgressiveList[VoluntaryExitRequest]):
    """
    The voluntary exit requests pertaining to a single execution payload.
    """

    LIMIT = MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD
```

### New `SweepThresholdRequests`

*[New in Izar:EIP8148]*

```python
class SweepThresholdRequests(ProgressiveList[SetSweepThresholdRequest]):
    """
    The set-sweep-threshold requests pertaining to a single execution
    payload.
    """

    LIMIT = MAX_SET_SWEEP_THRESHOLD_REQUESTS_PER_PAYLOAD
```

### New `AttestingSetIndices`

*[New in Izar:EIP8558]*

```python
class AttestingSetIndices(ProgressiveList[ValidatorIndex]):
    """
    Validator indices of a core or an orbit.
    """

    LIMIT = ATTESTING_SET_LIMIT
```

### New `AttestingSets`

*[New in Izar:EIP8558]*

```python
class AttestingSets(Vector[AttestingSet]):
    """
    The attesting sets of the previous, current and next epochs, indexed by
    epoch modulo ``ATTESTING_SET_EPOCHS``.
    """

    LENGTH = ATTESTING_SET_EPOCHS
```

## Constants

### Incentivization weights

*[New in Izar:EIP8390]*

| Name                        | Value        |
| --------------------------- | ------------ |
| `TIMELY_SOURCE_WEIGHT_IZAR` | `Uint64(15)` |
| `TIMELY_HEAD_WEIGHT_IZAR`   | `Uint64(15)` |

*Note*: Sync committees are removed, so `SYNC_REWARD_WEIGHT` moves to the source
and head flags. With `TIMELY_TARGET_WEIGHT` and `PROPOSER_WEIGHT`, the weights
still sum to `WEIGHT_DENOMINATOR`.

### Domains

*[New in Izar:EIP8558]*

| Name           | Value                      |
| -------------- | -------------------------- |
| `DOMAIN_ORBIT` | `DomainType("0x12000000")` |

### XMSS

*[New in Izar:EIP8530]*

| Name                  | Value          |
| --------------------- | -------------- |
| `XMSS_SIGNATURE_SIZE` | `Uint64(2264)` |

### VRF

*[New in Izar:EIP8530]*

| Name              | Value         |
| ----------------- | ------------- |
| `VRF_TREE_DEPTH`  | `Uint64(32)`  |
| `VRF_LEAF_DOMAIN` | `b"VRF_LEAF"` |

### Deposits

*[New in Izar:EIP8530]*

| Name                  | Value      |
| --------------------- | ---------- |
| `XMSS_DEPOSIT_PREFIX` | `Bytes8()` |

### Legacy domains

*[New in Izar:EIP8530]*

| Name                           | Value            |
| ------------------------------ | ---------------- |
| `LEGACY_XMSS_PUBKEY_DOMAIN`    | `Bytes1("0x00")` |
| `LEGACY_VRF_ROOT_DOMAIN`       | `Bytes1("0x01")` |
| `LEGACY_DEPOSIT_PUBKEY_DOMAIN` | `Bytes1("0x02")` |

### Execution-layer triggered requests

*[New in Izar:EIP8205]*

| Name                                     | Value            |
| ---------------------------------------- | ---------------- |
| `VALIDATOR_PREREGISTRATION_REQUEST_TYPE` | `Bytes1("0x07")` |
| `BUILDER_PREREGISTRATION_REQUEST_TYPE`   | `Bytes1("0x08")` |

*[New in Izar:EIP8531]*

| Name                          | Value            |
| ----------------------------- | ---------------- |
| `VOLUNTARY_EXIT_REQUEST_TYPE` | `Bytes1("0x09")` |

*[New in Izar:EIP8148]*

| Name                           | Value            |
| ------------------------------ | ---------------- |
| `SWEEP_THRESHOLD_REQUEST_TYPE` | `Bytes1("0x0a")` |

### Misc

*[New in Izar:EIP8390]*

| Name                              | Value                                                                        |
| --------------------------------- | ---------------------------------------------------------------------------- |
| `PARTICIPATION_FLAG_WEIGHTS_IZAR` | `[TIMELY_SOURCE_WEIGHT_IZAR, TIMELY_TARGET_WEIGHT, TIMELY_HEAD_WEIGHT_IZAR]` |

## Presets

### Misc

*[New in Izar]*

| Name            | Value                 |
| --------------- | --------------------- |
| `PTC_SIZE_IZAR` | `Uint64(2**5)` (= 32) |

*[New in Izar:EIP8558]*

| Name                   | Value                      |
| ---------------------- | -------------------------- |
| `ATTESTING_SET_EPOCHS` | `Uint64(3)`                |
| `ATTESTING_SET_LIMIT`  | `Uint64(2**14)` (= 16,384) |

*Note*: `CORE_SIZE + ORBIT_SIZE` must not exceed `ATTESTING_SET_LIMIT`.

### Gwei values

*[New in Izar:EIP8561]*

| Name                         | Value                                       |
| ---------------------------- | ------------------------------------------- |
| `MAX_EFFECTIVE_BALANCE_IZAR` | `Gwei(2**13 * 10**9)` (= 8,192,000,000,000) |

### Max operations per block

*[New in Izar:EIP8558]*

| Name                                         | Value                     |
| -------------------------------------------- | ------------------------- |
| `MAX_ATTESTATIONS_IZAR`                      | `Uint64(2**4)` (= 16)     |
| `MAX_ATTESTATION_SIGNATURES_PER_BLOCK`       | `Uint64(2**10)` (= 1,024) |
| `MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` | `Uint64(2**7)` (= 128)    |
| `MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK` | `Uint64(2**7)` (= 128)    |
| `MAX_ATTESTER_SLASHINGS_IZAR`                | `Uint64(2**6)` (= 64)     |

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

*Note*: `MAX_ATTESTER_SLASHINGS_IZAR` was raised to allow a block to fill
`MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` with attester slashings of one
validator each, which carry two signatures.

### Execution

*[New in Izar:EIP8205]*

| Name                                                 | Value                       |
| ---------------------------------------------------- | --------------------------- |
| `MAX_VALIDATOR_PREREGISTRATION_REQUESTS_PER_PAYLOAD` | `Uint64(2**6)` (= 64)       |
| `MAX_BUILDER_PREREGISTRATION_REQUESTS_PER_PAYLOAD`   | `Uint64(2**2)` (= 4)        |
| `PREREGISTRATIONS_LIMIT`                             | `Uint64(2**19)` (= 524,288) |
| `PREREGISTRATION_EXPIRY_EPOCHS`                      | `Epoch(2**13)` (= 8,192)    |

*[New in Izar:EIP8531]*

| Name                                      | Value                 |
| ----------------------------------------- | --------------------- |
| `MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD` | `Uint64(2**4)` (= 16) |

*[New in Izar:EIP8148]*

| Name                                           | Value                 |
| ---------------------------------------------- | --------------------- |
| `MAX_SET_SWEEP_THRESHOLD_REQUESTS_PER_PAYLOAD` | `Uint64(2**4)` (= 16) |

## Configs

### Time parameters

*[New in Izar:EIP8530]*

| Name                                           | Value                     |
| ---------------------------------------------- | ------------------------- |
| `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` | `Epoch(2**14)` (= 16,384) |

### Attesting set

*[New in Izar:EIP8558]*

| Name         | Value                         |
| ------------ | ----------------------------- |
| `CORE_SIZE`  | `Uint64(7 * 2**10)` (= 7,168) |
| `ORBIT_SIZE` | `Uint64(1 * 2**10)` (= 1,024) |

## Containers

### Modified containers

#### `Attestation`

*[Modified in Izar:EIP8530:EIP8558]*

*Note*: XMSS signatures cannot be aggregated like BLS signatures, so `signature`
holds one XMSS signature for each attester, in the order of their validator
indices.

```python
class Attestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=4)

    aggregation_bits: AggregationBits
    data: AttestationData
    # [Modified in Izar:EIP8530:EIP8558]
    signature: XMSSSignatures
    committee_bits: CommitteeBits
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class Attestation(ProgressiveContainer):
     ACTIVE_FIELDS = active_fields(width=4)

     aggregation_bits: AggregationBits
     data: AttestationData
-    signature: BLSSignature
+    signature: XMSSSignatures
     committee_bits: CommitteeBits
```

</details>

#### `BeaconBlockBody`

*[Modified in Izar:EIP8390:EIP8530:EIP8531]*

```python
class BeaconBlockBody(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=13, gaps=(1, 6, 7, 8, 9, 11))

    # [Modified in Izar:EIP8530]
    randao_reveal: VRFProof
    graffiti: Bytes32
    proposer_slashings: ProposerSlashings
    attester_slashings: AttesterSlashings
    attestations: Attestations
    # [Modified in Izar:EIP8531]
    # Removed `voluntary_exits`
    # [Modified in Izar:EIP8390]
    # Removed `sync_aggregate`
    # [Modified in Izar:EIP8530]
    # Removed `bls_to_execution_changes`
    signed_execution_payload_bid: SignedExecutionPayloadBid
    # [Modified in Izar:EIP8530]
    # Removed `payload_attestations`
    parent_execution_requests: ExecutionRequests
```

<details>
<summary>Diff from Heze</summary>

```diff
 class BeaconBlockBody(ProgressiveContainer):
-    ACTIVE_FIELDS = active_fields(width=13, gaps=(1, 6))
+    ACTIVE_FIELDS = active_fields(width=13, gaps=(1, 6, 7, 8, 9, 11))

-    randao_reveal: BLSSignature
+    randao_reveal: VRFProof
     graffiti: Bytes32
     proposer_slashings: ProposerSlashings
     attester_slashings: AttesterSlashings
     attestations: Attestations
-    voluntary_exits: VoluntaryExits
-    sync_aggregate: SyncAggregate
-    bls_to_execution_changes: BLSToExecutionChanges
     signed_execution_payload_bid: SignedExecutionPayloadBid
-    payload_attestations: PayloadAttestations
     parent_execution_requests: ExecutionRequests
```

</details>

#### `BeaconState`

*[Modified in Izar:EIP8205:EIP8390:EIP8530:EIP8558]*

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
    # [Modified in Izar:EIP8390]
    # Removed `current_sync_committee`
    # [Modified in Izar:EIP8390]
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
    # [Modified in Izar:EIP8530]
    # Removed `validator_pq_registrations`
    # [Modified in Izar:EIP8530]
    # Removed `builder_pq_registrations`
    # [New in Izar:EIP8205]
    validator_preregistrations: ValidatorPreregistrations
    # [New in Izar:EIP8205]
    builder_preregistrations: BuilderPreregistrations
    # [New in Izar:EIP8558]
    attesting_sets: AttestingSets
    # [New in Izar:EIP8558]
    core_entry_balance: Gwei
```

<details>
<summary>Diff from Heze</summary>

```diff
 class BeaconState(ProgressiveContainer):
-    ACTIVE_FIELDS = active_fields(width=48, gaps=(8, 9, 10, 28))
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
-    current_sync_committee: SyncCommittee
-    next_sync_committee: SyncCommittee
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
-    validator_pq_registrations: ValidatorPQRegistrations
-    builder_pq_registrations: BuilderPQRegistrations
+    validator_preregistrations: ValidatorPreregistrations
+    builder_preregistrations: BuilderPreregistrations
+    attesting_sets: AttestingSets
+    core_entry_balance: Gwei
```

</details>

#### `Builder`

*[Modified in Izar:EIP8530]*

```python
class Builder(Container):
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey
    version: Uint8
    execution_address: ExecutionAddress
    balance: Gwei
    deposit_epoch: Epoch
    withdrawable_epoch: Epoch
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class Builder(Container):
-    pubkey: BLSPubkey
+    pubkey: XMSSPubkey
     version: Uint8
     execution_address: ExecutionAddress
     balance: Gwei
     deposit_epoch: Epoch
     withdrawable_epoch: Epoch
```

</details>

#### `BuilderDepositRequest`

*[Modified in Izar:EIP8530]*

```python
class BuilderDepositRequest(Container):
    # [Modified in Izar:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in Izar:EIP8530]
    signature: Bytes96
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class BuilderDepositRequest(Container):
-    pubkey: BLSPubkey
+    pubkey: Bytes48
     withdrawal_credentials: Bytes32
     amount: Gwei
-    signature: BLSSignature
+    signature: Bytes96
```

</details>

#### `BuilderExitRequest`

*[Modified in Izar:EIP8530]*

```python
class BuilderExitRequest(Container):
    source_address: ExecutionAddress
    # [Modified in Izar:EIP8530]
    pubkey: Bytes48
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class BuilderExitRequest(Container):
     source_address: ExecutionAddress
-    pubkey: BLSPubkey
+    pubkey: Bytes48
```

</details>

#### `ConsolidationRequest`

*[Modified in Izar:EIP8530]*

```python
class ConsolidationRequest(Container):
    source_address: ExecutionAddress
    # [Modified in Izar:EIP8530]
    source_pubkey: Bytes48
    # [Modified in Izar:EIP8530]
    target_pubkey: Bytes48
```

<details>
<summary>Diff from Electra</summary>

```diff
 class ConsolidationRequest(Container):
     source_address: ExecutionAddress
-    source_pubkey: BLSPubkey
-    target_pubkey: BLSPubkey
+    source_pubkey: Bytes48
+    target_pubkey: Bytes48
```

</details>

#### `DepositRequest`

*[Modified in Izar:EIP8530]*

```python
class DepositRequest(Container):
    # [Modified in Izar:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in Izar:EIP8530]
    signature: Bytes96
    index: Uint64
```

<details>
<summary>Diff from Electra</summary>

```diff
 class DepositRequest(Container):
-    pubkey: BLSPubkey
+    pubkey: Bytes48
     withdrawal_credentials: Bytes32
     amount: Gwei
-    signature: BLSSignature
+    signature: Bytes96
     index: Uint64
```

</details>

#### `ExecutionRequests`

*[Modified in Izar:EIP8148:EIP8205:EIP8531]*

*Note*: The PQ registration request lists are kept but no longer processed. They
let the first block after the upgrade carry the requests of a full parent from
before it, and are empty for every later parent, since the execution layer no
longer produces them.

```python
class ExecutionRequests(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=11)

    deposits: DepositRequests
    withdrawals: WithdrawalRequests
    consolidations: ConsolidationRequests
    builder_deposits: BuilderDepositRequests
    builder_exits: BuilderExitRequests
    validator_pq_registrations: ValidatorPQRegistrationRequests
    builder_pq_registrations: BuilderPQRegistrationRequests
    # [New in Izar:EIP8205]
    validator_preregistrations: ValidatorPreregistrationRequests
    # [New in Izar:EIP8205]
    builder_preregistrations: BuilderPreregistrationRequests
    # [New in Izar:EIP8531]
    voluntary_exits: VoluntaryExitRequests
    # [New in Izar:EIP8148]
    sweep_thresholds: SweepThresholdRequests
```

<details>
<summary>Diff from Heze</summary>

```diff
 class ExecutionRequests(ProgressiveContainer):
-    ACTIVE_FIELDS = active_fields(width=7)
+    ACTIVE_FIELDS = active_fields(width=11)

     deposits: DepositRequests
     withdrawals: WithdrawalRequests
     consolidations: ConsolidationRequests
     builder_deposits: BuilderDepositRequests
     builder_exits: BuilderExitRequests
     validator_pq_registrations: ValidatorPQRegistrationRequests
     builder_pq_registrations: BuilderPQRegistrationRequests
+    validator_preregistrations: ValidatorPreregistrationRequests
+    builder_preregistrations: BuilderPreregistrationRequests
+    voluntary_exits: VoluntaryExitRequests
+    sweep_thresholds: SweepThresholdRequests
```

</details>

#### `IndexedAttestation`

*[Modified in Izar:EIP8530:EIP8558]*

*Note*: `signature` holds one XMSS signature for each of `attesting_indices`, in
the same order.

```python
class IndexedAttestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=3)

    attesting_indices: AttestingIndices
    data: AttestationData
    # [Modified in Izar:EIP8530:EIP8558]
    signature: XMSSSignatures
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class IndexedAttestation(ProgressiveContainer):
     ACTIVE_FIELDS = active_fields(width=3)

     attesting_indices: AttestingIndices
     data: AttestationData
-    signature: BLSSignature
+    signature: XMSSSignatures
```

</details>

#### `PayloadAttestationMessage`

*[Modified in Izar:EIP8530]*

```python
class PayloadAttestationMessage(Container):
    validator_index: ValidatorIndex
    data: PayloadAttestationData
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class PayloadAttestationMessage(Container):
     validator_index: ValidatorIndex
     data: PayloadAttestationData
-    signature: BLSSignature
+    signature: XMSSSignature
```

</details>

#### `PendingDeposit`

*[Modified in Izar:EIP8530]*

```python
class PendingDeposit(Container):
    # [Modified in Izar:EIP8530]
    pubkey: Bytes48
    withdrawal_credentials: Bytes32
    amount: Gwei
    # [Modified in Izar:EIP8530]
    signature: Bytes96
    slot: Slot
```

<details>
<summary>Diff from Electra</summary>

```diff
 class PendingDeposit(Container):
-    pubkey: BLSPubkey
+    pubkey: Bytes48
     withdrawal_credentials: Bytes32
     amount: Gwei
-    signature: BLSSignature
+    signature: Bytes96
     slot: Slot
```

</details>

#### `SignedBeaconBlock`

*[Modified in Izar:EIP8530]*

```python
class SignedBeaconBlock(Container):
    message: BeaconBlock
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

<details>
<summary>Diff from Phase0</summary>

```diff
 class SignedBeaconBlock(Container):
     message: BeaconBlock
-    signature: BLSSignature
+    signature: XMSSSignature
```

</details>

#### `SignedBeaconBlockHeader`

*[Modified in Izar:EIP8530]*

```python
class SignedBeaconBlockHeader(Container):
    message: BeaconBlockHeader
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

<details>
<summary>Diff from Phase0</summary>

```diff
 class SignedBeaconBlockHeader(Container):
     message: BeaconBlockHeader
-    signature: BLSSignature
+    signature: XMSSSignature
```

</details>

#### `SignedExecutionPayloadBid`

*[Modified in Izar:EIP8530]*

```python
class SignedExecutionPayloadBid(Container):
    message: ExecutionPayloadBid
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class SignedExecutionPayloadBid(Container):
     message: ExecutionPayloadBid
-    signature: BLSSignature
+    signature: XMSSSignature
```

</details>

#### `SignedExecutionPayloadEnvelope`

*[Modified in Izar:EIP8530]*

```python
class SignedExecutionPayloadEnvelope(Container):
    message: ExecutionPayloadEnvelope
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

<details>
<summary>Diff from Gloas</summary>

```diff
 class SignedExecutionPayloadEnvelope(Container):
     message: ExecutionPayloadEnvelope
-    signature: BLSSignature
+    signature: XMSSSignature
```

</details>

#### `SingleAttestation`

*[Modified in Izar:EIP8530]*

```python
class SingleAttestation(Container):
    committee_index: CommitteeIndex
    attester_index: ValidatorIndex
    data: AttestationData
    # [Modified in Izar:EIP8530]
    signature: XMSSSignature
```

<details>
<summary>Diff from Electra</summary>

```diff
 class SingleAttestation(Container):
     committee_index: CommitteeIndex
     attester_index: ValidatorIndex
     data: AttestationData
-    signature: BLSSignature
+    signature: XMSSSignature
```

</details>

#### `Validator`

*[Modified in Izar:EIP8148:EIP8530]*

```python
# [Modified in Izar]
class Validator(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=11)

    # [New in Izar]
    version: Uint8
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey
    # [New in Izar:EIP8530]
    vrf_root: VRFRoot
    # [New in Izar]
    execution_address: ExecutionAddress
    # [New in Izar:EIP8148]
    max_effective_balance: Gwei
    # [Modified in Izar]
    # Removed `withdrawal_credentials`
    effective_balance: Gwei
    slashed: Boolean
    activation_eligibility_epoch: Epoch
    activation_epoch: Epoch
    exit_epoch: Epoch
    withdrawable_epoch: Epoch
```

<details>
<summary>Diff from Phase0</summary>

```diff
-class Validator(Container):
-    pubkey: BLSPubkey
-    withdrawal_credentials: Bytes32
+class Validator(ProgressiveContainer):
+    ACTIVE_FIELDS = active_fields(width=11)
+
+    version: Uint8
+    pubkey: XMSSPubkey
+    vrf_root: VRFRoot
+    execution_address: ExecutionAddress
+    max_effective_balance: Gwei
     effective_balance: Gwei
     slashed: Boolean
     activation_eligibility_epoch: Epoch
     activation_epoch: Epoch
     exit_epoch: Epoch
     withdrawable_epoch: Epoch
```

</details>

#### `WithdrawalRequest`

*[Modified in Izar:EIP8530]*

```python
class WithdrawalRequest(Container):
    source_address: ExecutionAddress
    # [Modified in Izar:EIP8530]
    validator_pubkey: Bytes48
    amount: Gwei
```

<details>
<summary>Diff from Electra</summary>

```diff
 class WithdrawalRequest(Container):
     source_address: ExecutionAddress
-    validator_pubkey: BLSPubkey
+    validator_pubkey: Bytes48
     amount: Gwei
```

</details>

### New containers

#### `ValidatorPreregistrationRequest`

*[New in Izar:EIP8205]*

```python
class ValidatorPreregistrationRequest(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    vrf_root: VRFRoot
```

#### `ValidatorPreregistration`

*[New in Izar:EIP8205]*

```python
class ValidatorPreregistration(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    vrf_root: VRFRoot
    expiry_epoch: Epoch
```

#### `BuilderPreregistrationRequest`

*[New in Izar:EIP8205]*

```python
class BuilderPreregistrationRequest(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
```

#### `BuilderPreregistration`

*[New in Izar:EIP8205]*

```python
class BuilderPreregistration(Container):
    pubkey: XMSSPubkey
    withdrawal_credentials: Bytes32
    expiry_epoch: Epoch
```

#### `VoluntaryExitRequest`

*[New in Izar:EIP8531]*

```python
class VoluntaryExitRequest(Container):
    pubkey: XMSSPubkey
```

#### `SetSweepThresholdRequest`

*[New in Izar:EIP8148]*

```python
class SetSweepThresholdRequest(Container):
    source_address: ExecutionAddress
    validator_pubkey: XMSSPubkey
    threshold: Gwei
```

#### `AttestingSet`

*[New in Izar:EIP8558]*

*Note*: `core` is in core rank order, best first, as of the last update that
ranked it. `orbit` is sorted by validator index. `orbit_candidate_count` is the
number of candidates the orbit was drawn from.

```python
class AttestingSet(Container):
    epoch: Epoch
    core: AttestingSetIndices
    orbit: AttestingSetIndices
    orbit_candidate_count: Uint64
```

## Helpers

### Math

#### New `bytes_to_uint16`

*[New in Izar:EIP8148]*

```python
def bytes_to_uint16(data: bytes) -> Uint16:
    """
    Return the integer deserialization of ``data`` interpreted as
    ``ENDIANNESS``-endian.
    """
    return Uint16(int.from_bytes(data, ENDIANNESS))
```

### Crypto

#### New `shake256`

*[New in Izar:EIP8530]*

```python
def shake256(data: bytes) -> Bytes40:
    """
    Return the first 40 bytes of the SHAKE256 output of ``data``.
    """
    return Bytes40(shake256_hash(data).digest(40))
```

#### New `xmss_sign`

*[New in Izar:EIP8530]*

```python
def xmss_sign(privkey: Bytes32, leaf_index: Uint64, message: Bytes40) -> XMSSSignature:
    """
    Return the signature of ``message`` at ``leaf_index``.
    """
    return XMSSSignature(xmss.Sign(privkey, leaf_index, message))
```

#### New `xmss_verify`

*[New in Izar:EIP8530]*

```python
def xmss_verify(pubkey: XMSSPubkey, message: Bytes40, signature: XMSSSignature) -> bool:
    """
    Return ``True`` only if ``signature`` is a signature of ``message`` by
    ``pubkey`` at the leaf that ``signature`` carries.
    """
    return xmss.Verify(pubkey, message, signature)
```

### Misc

#### Modified `compute_signing_root`

*[Modified in Izar:EIP8530]*

```python
def compute_signing_root(ssz_object: SSZObject, domain: Domain) -> Bytes40:
    """
    Return the signing root for the corresponding signing data, padded with
    zero bytes to the 40 bytes that leanXMSS signs.
    """
    signing_root = hash_tree_root(
        SigningData(
            object_root=hash_tree_root(ssz_object),
            domain=domain,
        )
    )
    # [Modified in Izar:EIP8530]
    return Bytes40(signing_root + Bytes8())
```

<details>
<summary>Diff from Phase0</summary>

```diff
-def compute_signing_root(ssz_object: SSZObject, domain: Domain) -> Root:
+def compute_signing_root(ssz_object: SSZObject, domain: Domain) -> Bytes40:
     """
-    Return the signing root for the corresponding signing data.
+    Return the signing root for the corresponding signing data, padded with
+    zero bytes to the 40 bytes that leanXMSS signs.
     """
-    return hash_tree_root(
+    signing_root = hash_tree_root(
         SigningData(
             object_root=hash_tree_root(ssz_object),
             domain=domain,
         )
     )
+    return Bytes40(signing_root + Bytes8())
```

</details>

#### Modified `compute_balance_weighted_selection`

*[Modified in Izar:EIP8561]*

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
        # [Modified in Izar:EIP8561]
        threshold = MAX_EFFECTIVE_BALANCE_IZAR * random_value
        if weight >= threshold:
            selected.append(indices[next_index])
        i += 1
    return selected
```

<details>
<summary>Diff from Gloas</summary>

```diff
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
-        threshold = MAX_EFFECTIVE_BALANCE_ELECTRA * random_value
+        threshold = MAX_EFFECTIVE_BALANCE_IZAR * random_value
         if weight >= threshold:
             selected.append(indices[next_index])
         i += 1
     return selected
```

</details>

#### Modified `compute_ptc`

*[Modified in Izar]*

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
            # [Modified in Izar]
            size=PTC_SIZE_IZAR,
            shuffle_indices=False,
        )
    )
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def compute_ptc(state: BeaconState, slot: Slot) -> PayloadTimelinessCommittee:
     """
     Get the payload timeliness committee, with possible duplicates, for the given ``slot``.
     """
     epoch = compute_epoch_at_slot(slot)
     seed = sha256(get_seed(state, epoch, DOMAIN_PTC_ATTESTER) + uint_to_bytes(slot))
     indices: list[ValidatorIndex] = []
     committees_per_slot = get_committee_count_per_slot(state, epoch)
     for i in range(committees_per_slot):
         committee = get_beacon_committee(state, slot, CommitteeIndex(i))
         indices.extend(committee)
     return PayloadTimelinessCommittee(
         data=compute_balance_weighted_selection(
-            state, indices, seed, size=PTC_SIZE, shuffle_indices=False
+            state,
+            indices,
+            seed,
+            size=PTC_SIZE_IZAR,
+            shuffle_indices=False,
         )
     )
```

</details>

#### New `compute_legacy_xmss_pubkey`

*[New in Izar:EIP8530]*

```python
def compute_legacy_xmss_pubkey(pubkey: Bytes48) -> XMSSPubkey:
    """
    Return the XMSS public key derived from the BLS public key ``pubkey``.
    """
    return XMSSPubkey(keccak256(pubkey + LEGACY_XMSS_PUBKEY_DOMAIN) + Bytes8())
```

#### New `compute_legacy_vrf_root`

*[New in Izar:EIP8530]*

```python
def compute_legacy_vrf_root(pubkey: Bytes48) -> VRFRoot:
    """
    Return the VRF root derived from the BLS public key ``pubkey``.
    """
    return VRFRoot(keccak256(pubkey + LEGACY_VRF_ROOT_DOMAIN) + Bytes8())
```

#### New `compute_deposit_pubkey`

*[New in Izar:EIP8530]*

*Note*: The key of a legacy deposit is bound to its withdrawal credentials. A
key derived from the BLS public key alone could be taken by an earlier deposit
with other withdrawal credentials, which the deposit would then top up.

```python
def compute_deposit_pubkey(
    pubkey: Bytes48,
    withdrawal_credentials: Bytes32,
) -> XMSSPubkey:
    """
    Return the XMSS public key that a deposit naming ``pubkey`` with
    ``withdrawal_credentials`` is for.
    """
    if is_legacy_pubkey(pubkey):
        digest = keccak256(pubkey + withdrawal_credentials + LEGACY_DEPOSIT_PUBKEY_DOMAIN)
        return XMSSPubkey(digest + Bytes8())
    return XMSSPubkey(pubkey[8:])
```

#### New `compute_vrf_leaf`

*[New in Izar:EIP8530]*

```python
def compute_vrf_leaf(secret: Bytes40, index: Uint64) -> Bytes40:
    """
    Return the leaf at ``index`` of a VRF tree, which commits to ``secret``.
    """
    return shake256(VRF_LEAF_DOMAIN + secret + uint_to_bytes(index))
```

#### New `compute_deposit_vrf_root`

*[New in Izar:EIP8530]*

```python
def compute_deposit_vrf_root(deposit: PendingDeposit) -> VRFRoot:
    """
    Return the VRF root of the validator that ``deposit`` creates.
    """
    if is_legacy_pubkey(deposit.pubkey):
        return compute_legacy_vrf_root(deposit.pubkey)
    return VRFRoot(deposit.signature[:40])
```

#### New `compute_pre_fork_execution_requests_root`

*[New in Izar:EIP8530]*

```python
def compute_pre_fork_execution_requests_root(requests: ExecutionRequests) -> Root:
    """
    Return the root of ``requests`` as the Heze ``ExecutionRequests``.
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

#### Modified `is_pending_validator`

*[Modified in Izar:EIP8530]*

```python
def is_pending_validator(
    pending_deposits: Sequence[PendingDeposit],
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey,
) -> bool:
    """
    Check if a pending deposit is in the queue for the given pubkey.
    """
    for pending_deposit in pending_deposits:
        # [Modified in Izar:EIP8530]
        deposit_pubkey = compute_deposit_pubkey(
            pending_deposit.pubkey, pending_deposit.withdrawal_credentials
        )
        if deposit_pubkey == pubkey:
            return True
    return False
```

<details>
<summary>Diff from Gloas</summary>

```diff
-def is_pending_validator(pending_deposits: Sequence[PendingDeposit], pubkey: BLSPubkey) -> bool:
+def is_pending_validator(
+    pending_deposits: Sequence[PendingDeposit],
+    pubkey: XMSSPubkey,
+) -> bool:
     """
-    Check if a pending deposit with a valid signature is in the queue for the given pubkey.
+    Check if a pending deposit is in the queue for the given pubkey.
     """
     for pending_deposit in pending_deposits:
-        if pending_deposit.pubkey != pubkey:
-            continue
-        if is_valid_deposit_signature(
-            pending_deposit.pubkey,
-            pending_deposit.withdrawal_credentials,
-            pending_deposit.amount,
-            pending_deposit.signature,
-        ):
+        deposit_pubkey = compute_deposit_pubkey(
+            pending_deposit.pubkey, pending_deposit.withdrawal_credentials
+        )
+        if deposit_pubkey == pubkey:
             return True
     return False
```

</details>

#### Modified `is_valid_indexed_attestation`

*[Modified in Izar:EIP8530:EIP8558]*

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
    # [Modified in Izar:EIP8530:EIP8558]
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
<summary>Diff from Phase0</summary>

```diff
 def is_valid_indexed_attestation(
-    state: BeaconState, indexed_attestation: IndexedAttestation
+    state: BeaconState,
+    indexed_attestation: IndexedAttestation,
 ) -> bool:
     """
-    Check if ``indexed_attestation`` is not empty, has sorted and unique indices and has a valid aggregate signature.
+    Check if ``indexed_attestation`` is not empty, has sorted and unique indices
+    and has a valid signature for each index.
     """
     indices = indexed_attestation.attesting_indices
     if len(indices) == 0 or list(indices) != sorted(set(indices)):
         return False
-    pubkeys = [state.validators[index].pubkey for index in indices]
+    if len(indexed_attestation.signature) != len(indices):
+        return False
     domain = get_domain(state, DOMAIN_BEACON_ATTESTER, indexed_attestation.data.target.epoch)
     signing_root = compute_signing_root(indexed_attestation.data, domain)
-    return bls.FastAggregateVerify(pubkeys, signing_root, indexed_attestation.signature)
+    for index, signature in zip(indices, indexed_attestation.signature, strict=True):
+        if not xmss_verify(state.validators[index].pubkey, signing_root, signature):
+            return False
+    return True
```

</details>

#### Modified `is_fully_withdrawable_validator`

*[Modified in Izar]*

*Note*: A validator without an execution address is never withdrawable, as a
validator with BLS withdrawal credentials was not before the upgrade. Its
balance stays in the state instead of being withdrawn to the zero address.

```python
def is_fully_withdrawable_validator(validator: Validator, balance: Gwei, epoch: Epoch) -> bool:
    """
    Check if ``validator`` is fully withdrawable.
    """
    # [Modified in Izar]
    has_execution_address = validator.execution_address != ExecutionAddress()
    # [Modified in Izar]
    return has_execution_address and validator.withdrawable_epoch <= epoch and balance > 0
```

<details>
<summary>Diff from Electra</summary>

```diff
 def is_fully_withdrawable_validator(validator: Validator, balance: Gwei, epoch: Epoch) -> bool:
     """
     Check if ``validator`` is fully withdrawable.
     """
-    return (
-        has_execution_withdrawal_credential(validator)
-        and validator.withdrawable_epoch <= epoch
-        and balance > 0
-    )
+    has_execution_address = validator.execution_address != ExecutionAddress()
+    return has_execution_address and validator.withdrawable_epoch <= epoch and balance > 0
```

</details>

#### Modified `is_partially_withdrawable_validator`

*[Modified in Izar]*

```python
def is_partially_withdrawable_validator(validator: Validator, balance: Gwei) -> bool:
    """
    Check if ``validator`` is partially withdrawable.
    """
    # [Modified in Izar]
    has_execution_address = validator.execution_address != ExecutionAddress()
    # [Modified in Izar]
    has_max_effective_balance = validator.effective_balance == validator.max_effective_balance
    # [Modified in Izar]
    has_excess_balance = balance > validator.max_effective_balance
    # [Modified in Izar]
    return has_execution_address and has_max_effective_balance and has_excess_balance
```

<details>
<summary>Diff from Electra</summary>

```diff
 def is_partially_withdrawable_validator(validator: Validator, balance: Gwei) -> bool:
     """
     Check if ``validator`` is partially withdrawable.
     """
-    max_effective_balance = get_max_effective_balance(validator)
-    has_max_effective_balance = validator.effective_balance == max_effective_balance
-    has_excess_balance = balance > max_effective_balance
-    return (
-        has_execution_withdrawal_credential(validator)
-        and has_max_effective_balance
-        and has_excess_balance
-    )
+    has_execution_address = validator.execution_address != ExecutionAddress()
+    has_max_effective_balance = validator.effective_balance == validator.max_effective_balance
+    has_excess_balance = balance > validator.max_effective_balance
+    return has_execution_address and has_max_effective_balance and has_excess_balance
```

</details>

#### New `is_legacy_pubkey`

*[New in Izar:EIP8530]*

```python
def is_legacy_pubkey(pubkey: Bytes48) -> bool:
    """
    Check if ``pubkey`` is a BLS public key rather than an XMSS public key.
    """
    return pubkey[:8] != XMSS_DEPOSIT_PREFIX
```

#### New `is_valid_vrf_proof`

*[New in Izar:EIP8530]*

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

### Beacon state accessors

#### Modified `get_active_validator_indices`

*[Modified in Izar:EIP8558]*

*Note*: `get_total_active_stake` gives the stake of all active validators.

```python
def get_active_validator_indices(state: BeaconState, epoch: Epoch) -> Sequence[ValidatorIndex]:
    """
    Return the attesting set (core and orbit) of ``epoch``.
    """
    # [Modified in Izar:EIP8558]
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

*[Modified in Izar:EIP8558]*

```python
def get_eligible_validator_indices(state: BeaconState) -> Sequence[ValidatorIndex]:
    previous_epoch = get_previous_epoch(state)
    # [New in Izar:EIP8558]
    attesting_indices = set(get_active_validator_indices(state, previous_epoch))
    return [
        ValidatorIndex(index)
        for index, validator in enumerate(state.validators)
        # [Modified in Izar:EIP8558]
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

#### Modified `get_beacon_proposer_indices`

*[Modified in Izar:EIP8558]*

*Note*: Proposers are drawn from all attesting candidates, not only the
attesting set.

```python
def get_beacon_proposer_indices(state: BeaconState, epoch: Epoch) -> ProposerIndices:
    """
    Return the proposer indices for the given ``epoch``.
    """
    # [Modified in Izar:EIP8558]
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

#### Modified `get_base_reward_per_increment`

*[Modified in Izar:EIP8558]*

*Note*: The base reward is computed from all active stake, not only the
attesting set.

```python
def get_base_reward_per_increment(state: BeaconState) -> Gwei:
    return Gwei(
        EFFECTIVE_BALANCE_INCREMENT
        * BASE_REWARD_FACTOR
        # [Modified in Izar:EIP8558]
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

#### Modified `get_flag_index_deltas`

*[Modified in Izar:EIP8390:EIP8558]*

*Note*: Participation in the previous epoch is weighed against the stake of the
previous epoch's attesting set. The rewards and penalties of an unslashed orbit
validator are multiplied by `orbit_candidate_count` over the orbit size;
inactivity penalties are not. A slashed validator pays the flag penalty every
epoch whether or not it is in the orbit, so it is not multiplied.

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
    # [Modified in Izar:EIP8390]
    weight = PARTICIPATION_FLAG_WEIGHTS_IZAR[flag_index]
    unslashed_participating_balance = get_total_balance(state, unslashed_participating_indices)
    unslashed_participating_increments = (
        unslashed_participating_balance // EFFECTIVE_BALANCE_INCREMENT
    )
    # [Modified in Izar:EIP8558]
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
    # [New in Izar:EIP8558]
    attesting_set = get_attesting_set(state, previous_epoch)
    orbit = attesting_set.orbit
    count = attesting_set.orbit_candidate_count
    for index in orbit:
        if state.validators[index].slashed:
            continue
        rewards[index] = Gwei(rewards[index] * count // len(orbit))
        penalties[index] = Gwei(penalties[index] * count // len(orbit))
    return rewards, penalties
```

<details>
<summary>Diff from Altair</summary>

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
-    weight = PARTICIPATION_FLAG_WEIGHTS[flag_index]
+    weight = PARTICIPATION_FLAG_WEIGHTS_IZAR[flag_index]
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
+        if state.validators[index].slashed:
+            continue
+        rewards[index] = Gwei(rewards[index] * count // len(orbit))
+        penalties[index] = Gwei(penalties[index] * count // len(orbit))
     return rewards, penalties
```

</details>

#### New `get_attesting_set`

*[New in Izar:EIP8558]*

```python
def get_attesting_set(state: BeaconState, epoch: Epoch) -> AttestingSet:
    """
    Return the attesting set of ``epoch``.
    """
    attesting_set = state.attesting_sets[epoch % ATTESTING_SET_EPOCHS]
    assert attesting_set.epoch == epoch
    return attesting_set
```

#### New `get_attesting_candidates`

*[New in Izar:EIP8558]*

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

*[New in Izar:EIP8558]*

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

*[New in Izar:EIP8558]*

```python
def get_total_core_balance(state: BeaconState) -> Gwei:
    """
    Return the combined effective balance of the core of the current epoch.
    """
    return get_total_balance(state, set(get_attesting_set(state, get_current_epoch(state)).core))
```

#### New `get_core_target_balance`

*[New in Izar:EIP8558]*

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

#### New `get_core_entry_churn_limit`

*[New in Izar:EIP8558]*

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

*[New in Izar:EIP8558]*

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

*[New in Izar:EIP8558]*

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

*[New in Izar:EIP8558]*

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

*[New in Izar:EIP8558]*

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

*[New in Izar:EIP8558]*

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

#### New `get_attester_base_reward`

*[New in Izar:EIP8558]*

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

#### New `get_validator_preregistration`

*[New in Izar:EIP8205]*

```python
def get_validator_preregistration(
    state: BeaconState,
    pubkey: XMSSPubkey,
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

*[New in Izar:EIP8205]*

```python
def get_builder_preregistration(
    state: BeaconState,
    pubkey: XMSSPubkey,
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

#### Modified `initiate_validator_exit`

*[Modified in Izar:EIP8530]*

*Note*: This no longer removes the PQ registration.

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
```

<details>
<summary>Diff from Heze</summary>

```diff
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
-
-    remove_validator_pq_registration(state, index)
```

</details>

#### Modified `initiate_validator_consolidation`

*[Modified in Izar:EIP8530]*

*Note*: This no longer removes the PQ registration.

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
```

<details>
<summary>Diff from Heze</summary>

```diff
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
-
-    remove_validator_pq_registration(state, source_index)
```

</details>

#### Modified `initiate_builder_exit`

*[Modified in Izar:EIP8530]*

*Note*: This no longer removes the PQ registration.

```python
def initiate_builder_exit(state: BeaconState, builder_index: BuilderIndex) -> None:
    """
    Initiate the exit of the builder with index ``index``.
    """
    # Set builder exit epoch
    builder = state.builders[builder_index]
    builder.withdrawable_epoch = get_current_epoch(state) + MIN_BUILDER_WITHDRAWABILITY_DELAY
```

<details>
<summary>Diff from Heze</summary>

```diff
 def initiate_builder_exit(state: BeaconState, builder_index: BuilderIndex) -> None:
     """
     Initiate the exit of the builder with index ``index``.
     """
     builder = state.builders[builder_index]
     builder.withdrawable_epoch = get_current_epoch(state) + MIN_BUILDER_WITHDRAWABILITY_DELAY
-
-    remove_builder_pq_registration(state, builder.pubkey)
```

</details>

#### New `remove_validator_preregistration`

*[New in Izar:EIP8205]*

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

*[New in Izar:EIP8205]*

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

#### New `compute_core_indices_and_update_churn`

*[New in Izar:EIP8558]*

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

*[New in Izar:EIP8558]*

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

### Modified `verify_block_signature`

*[Modified in Izar:EIP8530]*

```python
def verify_block_signature(state: BeaconState, signed_block: SignedBeaconBlock) -> bool:
    proposer = state.validators[signed_block.message.proposer_index]
    signing_root = compute_signing_root(
        signed_block.message, get_domain(state, DOMAIN_BEACON_PROPOSER)
    )
    # [Modified in Izar:EIP8530]
    return xmss_verify(proposer.pubkey, signing_root, signed_block.signature)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def verify_block_signature(state: BeaconState, signed_block: SignedBeaconBlock) -> bool:
     proposer = state.validators[signed_block.message.proposer_index]
     signing_root = compute_signing_root(
         signed_block.message, get_domain(state, DOMAIN_BEACON_PROPOSER)
     )
-    return bls.Verify(proposer.pubkey, signing_root, signed_block.signature)
+    return xmss_verify(proposer.pubkey, signing_root, signed_block.signature)
```

</details>

### Epoch processing

#### Modified `process_epoch`

*[Modified in Izar:EIP8205:EIP8390:EIP8558]*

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
    # [Modified in Izar:EIP8390]
    # Removed `process_sync_committee_updates`
    process_proposer_lookahead(state)
    # [New in Izar:EIP8558]
    process_attesting_set_update(state)
    process_ptc_window(state)
    # [New in Izar:EIP8205]
    process_preregistration_expiry(state)
```

<details>
<summary>Diff from Heze</summary>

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
-    process_sync_committee_updates(state)
     process_proposer_lookahead(state)
+    process_attesting_set_update(state)
     process_ptc_window(state)
+    process_preregistration_expiry(state)
```

</details>

#### Modified `process_justification_and_finalization`

*[Modified in Izar:EIP8558]*

*Note*: Only target votes of the core count, against the stake of the current
epoch's core. The first two epochs are still skipped, since the initial
checkpoints have a `0x00` stub for `root`.

```python
def process_justification_and_finalization(state: BeaconState) -> None:
    if get_current_epoch(state) <= GENESIS_EPOCH + 1:
        return
    # [Modified in Izar:EIP8558]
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

#### New `process_attesting_set_update`

*[New in Izar:EIP8558]*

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
    )
```

#### New `process_preregistration_expiry`

*[New in Izar:EIP8205]*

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

#### Modified `apply_pending_deposit`

*[Modified in Izar:EIP8530]*

*Note*: Deposits carry no signature, so a deposit for a new validator is not
verified. The validator of a legacy deposit is exited without consuming exit
churn, since it was never active.

```python
def apply_pending_deposit(state: BeaconState, deposit: PendingDeposit) -> None:
    """
    Applies ``deposit`` to the ``state`` without creating validators with BLS withdrawal credentials.
    """
    # [New in Izar:EIP8530]
    pubkey = compute_deposit_pubkey(deposit.pubkey, deposit.withdrawal_credentials)
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # [Modified in Izar:EIP8530]
    if pubkey not in validator_pubkeys:
        # Do not create validators with BLS withdrawal credentials
        if deposit.withdrawal_credentials[:1] == BLS_WITHDRAWAL_PREFIX:
            return
        # [New in Izar:EIP8530]
        index = get_index_for_new_validator(state)
        add_validator_to_registry(
            state,
            # [Modified in Izar:EIP8530]
            pubkey,
            # [New in Izar:EIP8530]
            compute_deposit_vrf_root(deposit),
            deposit.withdrawal_credentials,
            deposit.amount,
        )
        # [New in Izar:EIP8530]
        if is_legacy_pubkey(deposit.pubkey):
            epoch = get_current_epoch(state)
            validator = state.validators[index]
            validator.exit_epoch = epoch
            validator.withdrawable_epoch = epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    else:
        # [Modified in Izar:EIP8530]
        validator_index = ValidatorIndex(validator_pubkeys.index(pubkey))
        increase_balance(state, validator_index, deposit.amount)
```

<details>
<summary>Diff from Heze</summary>

```diff
 def apply_pending_deposit(state: BeaconState, deposit: PendingDeposit) -> None:
     """
     Applies ``deposit`` to the ``state`` without creating validators with BLS withdrawal credentials.
     """
+    pubkey = compute_deposit_pubkey(deposit.pubkey, deposit.withdrawal_credentials)
     validator_pubkeys = [validator.pubkey for validator in state.validators]
-    if deposit.pubkey not in validator_pubkeys:
+    if pubkey not in validator_pubkeys:
         if deposit.withdrawal_credentials[:1] == BLS_WITHDRAWAL_PREFIX:
             return
-        if is_valid_deposit_signature(
-            deposit.pubkey, deposit.withdrawal_credentials, deposit.amount, deposit.signature
-        ):
-            add_validator_to_registry(
-                state, deposit.pubkey, deposit.withdrawal_credentials, deposit.amount
-            )
+        index = get_index_for_new_validator(state)
+        add_validator_to_registry(
+            state,
+            pubkey,
+            compute_deposit_vrf_root(deposit),
+            deposit.withdrawal_credentials,
+            deposit.amount,
+        )
+        if is_legacy_pubkey(deposit.pubkey):
+            epoch = get_current_epoch(state)
+            validator = state.validators[index]
+            validator.exit_epoch = epoch
+            validator.withdrawable_epoch = epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
     else:
-        validator_index = ValidatorIndex(validator_pubkeys.index(deposit.pubkey))
+        validator_index = ValidatorIndex(validator_pubkeys.index(pubkey))
         increase_balance(state, validator_index, deposit.amount)
```

</details>

#### Modified `process_pending_deposits`

*[Modified in Izar:EIP8530]*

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
        # Check if deposit has been finalized, otherwise, stop processing.
        if deposit.slot > finalized_slot:
            break

        # Check if number of processed deposits has not reached the limit, otherwise, stop processing.
        if next_deposit_index >= MAX_PENDING_DEPOSITS_PER_EPOCH:
            break

        # Read validator state
        is_validator_exited = False
        is_validator_withdrawn = False
        # [New in Izar:EIP8530]
        pubkey = compute_deposit_pubkey(deposit.pubkey, deposit.withdrawal_credentials)
        validator_pubkeys = [validator.pubkey for validator in state.validators]
        # [Modified in Izar:EIP8530]
        if pubkey in validator_pubkeys:
            # [Modified in Izar:EIP8530]
            validator = state.validators[ValidatorIndex(validator_pubkeys.index(pubkey))]
            is_validator_exited = validator.exit_epoch < FAR_FUTURE_EPOCH
            is_validator_withdrawn = validator.withdrawable_epoch < next_epoch

        if is_validator_withdrawn:
            # Deposited balance will never become active. Increase balance but do not consume churn
            apply_pending_deposit(state, deposit)
        elif is_validator_exited:
            # Validator is exiting, postpone the deposit until after withdrawable epoch
            deposits_to_postpone.append(deposit)
        else:
            # Check if deposit fits in the churn, otherwise, do no more deposit processing in this epoch.
            is_churn_limit_reached = processed_amount + deposit.amount > available_for_processing
            if is_churn_limit_reached:
                break

            # Consume churn and apply deposit.
            processed_amount += deposit.amount
            apply_pending_deposit(state, deposit)

        # Regardless of how the deposit was handled, we move on in the queue.
        next_deposit_index += 1

    state.pending_deposits = state.pending_deposits[next_deposit_index:] + deposits_to_postpone

    # Accumulate churn only if the churn limit has been hit.
    if is_churn_limit_reached:
        state.deposit_balance_to_consume = available_for_processing - processed_amount
    else:
        state.deposit_balance_to_consume = Gwei(0)
```

<details>
<summary>Diff from Gloas</summary>

```diff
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
+        pubkey = compute_deposit_pubkey(deposit.pubkey, deposit.withdrawal_credentials)
         validator_pubkeys = [validator.pubkey for validator in state.validators]
-        if deposit.pubkey in validator_pubkeys:
-            validator = state.validators[ValidatorIndex(validator_pubkeys.index(deposit.pubkey))]
+        if pubkey in validator_pubkeys:
+            validator = state.validators[ValidatorIndex(validator_pubkeys.index(pubkey))]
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

</details>

#### Modified `process_effective_balance_updates`

*[Modified in Izar]*

```python
def process_effective_balance_updates(state: BeaconState) -> None:
    # Update effective balances with hysteresis
    for index, validator in enumerate(state.validators):
        balance = state.balances[index]
        HYSTERESIS_INCREMENT = Uint64(EFFECTIVE_BALANCE_INCREMENT // HYSTERESIS_QUOTIENT)
        DOWNWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_DOWNWARD_MULTIPLIER
        UPWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_UPWARD_MULTIPLIER

        if (
            balance + DOWNWARD_THRESHOLD < validator.effective_balance
            or validator.effective_balance + UPWARD_THRESHOLD < balance
        ):
            validator.effective_balance = min(
                balance - balance % EFFECTIVE_BALANCE_INCREMENT,
                # [Modified in Izar]
                validator.max_effective_balance,
            )
```

<details>
<summary>Diff from Electra</summary>

```diff
 def process_effective_balance_updates(state: BeaconState) -> None:
     for index, validator in enumerate(state.validators):
         balance = state.balances[index]
         HYSTERESIS_INCREMENT = Uint64(EFFECTIVE_BALANCE_INCREMENT // HYSTERESIS_QUOTIENT)
         DOWNWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_DOWNWARD_MULTIPLIER
         UPWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_UPWARD_MULTIPLIER
-        max_effective_balance = get_max_effective_balance(validator)

         if (
             balance + DOWNWARD_THRESHOLD < validator.effective_balance
             or validator.effective_balance + UPWARD_THRESHOLD < balance
         ):
             validator.effective_balance = min(
-                balance - balance % EFFECTIVE_BALANCE_INCREMENT, max_effective_balance
+                balance - balance % EFFECTIVE_BALANCE_INCREMENT,
+                validator.max_effective_balance,
             )
```

</details>

### Block processing

#### Modified `process_block`

*[Modified in Izar:EIP8390]*

```python
def process_block(state: BeaconState, block: BeaconBlock) -> None:
    parent_slot = state.latest_block_header.slot

    process_parent_execution_payload(state, block)
    process_block_header(state, block)
    process_withdrawals(state)
    process_execution_payload_bid(state, block.body.signed_execution_payload_bid)
    process_randao(state, block.body)
    process_operations(state, block.body, parent_slot)
    # [Modified in Izar:EIP8390]
    # Removed `process_sync_aggregate`
```

<details>
<summary>Diff from Heze</summary>

```diff
 def process_block(state: BeaconState, block: BeaconBlock) -> None:
     parent_slot = state.latest_block_header.slot

     process_parent_execution_payload(state, block)
     process_block_header(state, block)
     process_withdrawals(state)
     process_execution_payload_bid(state, block.body.signed_execution_payload_bid)
     process_randao(state, block.body)
     process_operations(state, block.body, parent_slot)
-    process_sync_aggregate(state, block.body.sync_aggregate)
```

</details>

#### Modified `process_randao`

*[Modified in Izar:EIP8530]*

*Note*: The reveal is the proposer's VRF proof for the slot, and the secret it
reveals is mixed in. The proposer committed to its secrets when it registered
its VRF root, so it cannot grind the reveal and can only withhold its block.

```python
def process_randao(state: BeaconState, body: BeaconBlockBody) -> None:
    epoch = get_current_epoch(state)
    # Verify RANDAO reveal
    # [Modified in Izar:EIP8530]
    assert is_valid_vrf_proof(
        state,
        get_beacon_proposer_index(state),
        state.slot,
        body.randao_reveal,
    )
    # Mix in RANDAO reveal
    # [New in Izar:EIP8530]
    prev_randao = get_randao_mix(state, epoch)
    # [Modified in Izar:EIP8530]
    mix = sha256(prev_randao + body.randao_reveal[0] + DOMAIN_RANDAO)
    state.randao_mixes[epoch % EPOCHS_PER_HISTORICAL_VECTOR] = mix
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def process_randao(state: BeaconState, body: BeaconBlockBody) -> None:
     epoch = get_current_epoch(state)
-    proposer = state.validators[get_beacon_proposer_index(state)]
-    signing_root = compute_signing_root(epoch, get_domain(state, DOMAIN_RANDAO))
-    assert bls.Verify(proposer.pubkey, signing_root, body.randao_reveal)
-    mix = xor(get_randao_mix(state, epoch), sha256(body.randao_reveal))
+    assert is_valid_vrf_proof(
+        state,
+        get_beacon_proposer_index(state),
+        state.slot,
+        body.randao_reveal,
+    )
+    prev_randao = get_randao_mix(state, epoch)
+    mix = sha256(prev_randao + body.randao_reveal[0] + DOMAIN_RANDAO)
     state.randao_mixes[epoch % EPOCHS_PER_HISTORICAL_VECTOR] = mix
```

</details>

#### Withdrawals

##### Modified `get_pending_partial_withdrawals`

*[Modified in Izar]*

```python
def get_pending_partial_withdrawals(
    state: BeaconState,
    withdrawal_index: WithdrawalIndex,
    prior_withdrawals: Sequence[Withdrawal],
) -> tuple[Sequence[Withdrawal], WithdrawalIndex, Uint64]:
    epoch = get_current_epoch(state)
    withdrawals_limit = min(
        len(prior_withdrawals) + MAX_PENDING_PARTIALS_PER_WITHDRAWALS_SWEEP,
        MAX_WITHDRAWALS_PER_PAYLOAD - 1,
    )
    assert len(prior_withdrawals) <= withdrawals_limit

    processed_count = Uint64(0)
    withdrawals: list[Withdrawal] = []
    for withdrawal in state.pending_partial_withdrawals:
        all_withdrawals = list(prior_withdrawals) + withdrawals
        is_withdrawable = withdrawal.withdrawable_epoch <= epoch
        has_reached_limit = len(all_withdrawals) >= withdrawals_limit
        if not is_withdrawable or has_reached_limit:
            break

        validator_index = withdrawal.validator_index
        validator = state.validators[validator_index]
        balance = get_balance_after_withdrawals(state, validator_index, all_withdrawals)
        if is_eligible_for_partial_withdrawals(validator, balance):
            withdrawal_amount = min(balance - MIN_ACTIVATION_BALANCE, withdrawal.amount)
            withdrawals.append(
                Withdrawal(
                    index=withdrawal_index,
                    validator_index=validator_index,
                    # [Modified in Izar]
                    address=validator.execution_address,
                    amount=withdrawal_amount,
                )
            )
            withdrawal_index += 1

        processed_count += 1

    return withdrawals, withdrawal_index, processed_count
```

<details>
<summary>Diff from Electra</summary>

```diff
 def get_pending_partial_withdrawals(
     state: BeaconState,
     withdrawal_index: WithdrawalIndex,
     prior_withdrawals: Sequence[Withdrawal],
 ) -> tuple[Sequence[Withdrawal], WithdrawalIndex, Uint64]:
     epoch = get_current_epoch(state)
     withdrawals_limit = min(
         len(prior_withdrawals) + MAX_PENDING_PARTIALS_PER_WITHDRAWALS_SWEEP,
         MAX_WITHDRAWALS_PER_PAYLOAD - 1,
     )
     assert len(prior_withdrawals) <= withdrawals_limit

     processed_count = Uint64(0)
     withdrawals: list[Withdrawal] = []
     for withdrawal in state.pending_partial_withdrawals:
         all_withdrawals = list(prior_withdrawals) + withdrawals
         is_withdrawable = withdrawal.withdrawable_epoch <= epoch
         has_reached_limit = len(all_withdrawals) >= withdrawals_limit
         if not is_withdrawable or has_reached_limit:
             break

         validator_index = withdrawal.validator_index
         validator = state.validators[validator_index]
         balance = get_balance_after_withdrawals(state, validator_index, all_withdrawals)
         if is_eligible_for_partial_withdrawals(validator, balance):
             withdrawal_amount = min(balance - MIN_ACTIVATION_BALANCE, withdrawal.amount)
             withdrawals.append(
                 Withdrawal(
                     index=withdrawal_index,
                     validator_index=validator_index,
-                    address=ExecutionAddress(validator.withdrawal_credentials[12:]),
+                    address=validator.execution_address,
                     amount=withdrawal_amount,
                 )
             )
             withdrawal_index += 1

         processed_count += 1

     return withdrawals, withdrawal_index, processed_count
```

</details>

##### Modified `get_validators_sweep_withdrawals`

*[Modified in Izar]*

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
        if is_fully_withdrawable_validator(validator, balance, epoch):
            withdrawals.append(
                Withdrawal(
                    index=withdrawal_index,
                    validator_index=validator_index,
                    # [Modified in Izar]
                    address=validator.execution_address,
                    amount=balance,
                )
            )
            withdrawal_index += 1
        elif is_partially_withdrawable_validator(validator, balance):
            withdrawals.append(
                Withdrawal(
                    index=withdrawal_index,
                    validator_index=validator_index,
                    # [Modified in Izar]
                    address=validator.execution_address,
                    # [Modified in Izar]
                    amount=balance - validator.max_effective_balance,
                )
            )
            withdrawal_index += 1

        validator_index = (validator_index + 1) % len(state.validators)
        processed_count += 1

    return withdrawals, withdrawal_index, processed_count
```

<details>
<summary>Diff from Electra</summary>

```diff
 def get_validators_sweep_withdrawals(
     state: BeaconState,
     withdrawal_index: WithdrawalIndex,
     prior_withdrawals: Sequence[Withdrawal],
 ) -> tuple[Sequence[Withdrawal], WithdrawalIndex, Uint64]:
     epoch = get_current_epoch(state)
     validators_limit = min(len(state.validators), MAX_VALIDATORS_PER_WITHDRAWALS_SWEEP)
     withdrawals_limit = MAX_WITHDRAWALS_PER_PAYLOAD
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
         if is_fully_withdrawable_validator(validator, balance, epoch):
             withdrawals.append(
                 Withdrawal(
                     index=withdrawal_index,
                     validator_index=validator_index,
-                    address=ExecutionAddress(validator.withdrawal_credentials[12:]),
+                    address=validator.execution_address,
                     amount=balance,
                 )
             )
             withdrawal_index += 1
         elif is_partially_withdrawable_validator(validator, balance):
             withdrawals.append(
                 Withdrawal(
                     index=withdrawal_index,
                     validator_index=validator_index,
-                    address=ExecutionAddress(validator.withdrawal_credentials[12:]),
-                    amount=balance - get_max_effective_balance(validator),
+                    address=validator.execution_address,
+                    amount=balance - validator.max_effective_balance,
                 )
             )
             withdrawal_index += 1

         validator_index = (validator_index + 1) % len(state.validators)
         processed_count += 1

     return withdrawals, withdrawal_index, processed_count
```

</details>

#### Execution payload

##### Modified `get_execution_requests_list`

*[Modified in Izar:EIP8148:EIP8205:EIP8531]*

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
        # [New in Izar:EIP8205]
        (VALIDATOR_PREREGISTRATION_REQUEST_TYPE, execution_requests.validator_preregistrations),
        # [New in Izar:EIP8205]
        (BUILDER_PREREGISTRATION_REQUEST_TYPE, execution_requests.builder_preregistrations),
        # [New in Izar:EIP8531]
        (VOLUNTARY_EXIT_REQUEST_TYPE, execution_requests.voluntary_exits),
        # [New in Izar:EIP8148]
        (SWEEP_THRESHOLD_REQUEST_TYPE, execution_requests.sweep_thresholds),
    ]

    return [
        request_type + ssz_serialize(request_data)
        for request_type, request_data in requests
        if len(request_data) != 0
    ]
```

<details>
<summary>Diff from Heze</summary>

```diff
 def get_execution_requests_list(execution_requests: ExecutionRequests) -> Sequence[bytes]:
     requests: Sequence[tuple[Bytes1, ProgressiveList]] = [
         (DEPOSIT_REQUEST_TYPE, execution_requests.deposits),
         (WITHDRAWAL_REQUEST_TYPE, execution_requests.withdrawals),
         (CONSOLIDATION_REQUEST_TYPE, execution_requests.consolidations),
         (BUILDER_DEPOSIT_REQUEST_TYPE, execution_requests.builder_deposits),
         (BUILDER_EXIT_REQUEST_TYPE, execution_requests.builder_exits),
         (VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.validator_pq_registrations),
         (BUILDER_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.builder_pq_registrations),
+        (VALIDATOR_PREREGISTRATION_REQUEST_TYPE, execution_requests.validator_preregistrations),
+        (BUILDER_PREREGISTRATION_REQUEST_TYPE, execution_requests.builder_preregistrations),
+        (VOLUNTARY_EXIT_REQUEST_TYPE, execution_requests.voluntary_exits),
+        (SWEEP_THRESHOLD_REQUEST_TYPE, execution_requests.sweep_thresholds),
     ]

     return [
         request_type + ssz_serialize(request_data)
         for request_type, request_data in requests
         if len(request_data) != 0
     ]
```

</details>

##### Modified `verify_execution_payload_envelope_signature`

*[Modified in Izar:EIP8530]*

```python
def verify_execution_payload_envelope_signature(
    state: BeaconState, signed_envelope: SignedExecutionPayloadEnvelope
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
    # [Modified in Izar:EIP8530]
    return xmss_verify(pubkey, signing_root, signed_envelope.signature)
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def verify_execution_payload_envelope_signature(
     state: BeaconState, signed_envelope: SignedExecutionPayloadEnvelope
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
-    return bls.Verify(pubkey, signing_root, signed_envelope.signature)
+    return xmss_verify(pubkey, signing_root, signed_envelope.signature)
```

</details>

#### Execution payload bid

##### Modified `verify_execution_payload_bid_signature`

*[Modified in Izar:EIP8530]*

```python
def verify_execution_payload_bid_signature(
    state: BeaconState, signed_bid: SignedExecutionPayloadBid
) -> bool:
    builder = state.builders[signed_bid.message.builder_index]
    signing_root = compute_signing_root(
        signed_bid.message, get_domain(state, DOMAIN_BEACON_BUILDER)
    )
    # [Modified in Izar:EIP8530]
    return xmss_verify(builder.pubkey, signing_root, signed_bid.signature)
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def verify_execution_payload_bid_signature(
     state: BeaconState, signed_bid: SignedExecutionPayloadBid
 ) -> bool:
     builder = state.builders[signed_bid.message.builder_index]
     signing_root = compute_signing_root(
         signed_bid.message, get_domain(state, DOMAIN_BEACON_BUILDER)
     )
-    return bls.Verify(builder.pubkey, signing_root, signed_bid.signature)
+    return xmss_verify(builder.pubkey, signing_root, signed_bid.signature)
```

</details>

##### Modified `process_execution_payload_bid`

*[Modified in Izar:EIP8530]*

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
        # [Modified in Izar:EIP8530]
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

<details>
<summary>Diff from Gloas</summary>

```diff
 def process_execution_payload_bid(
     state: BeaconState, signed_bid: SignedExecutionPayloadBid
 ) -> None:
     bid = signed_bid.message
     builder_index = bid.builder_index
     amount = bid.value

     if builder_index == BUILDER_INDEX_SELF_BUILD:
         assert amount == 0
-        assert signed_bid.signature == bls.G2_POINT_AT_INFINITY
+        assert signed_bid.signature == XMSSSignature()
     else:
         assert is_active_builder(state, builder_index)
         assert state.builders[builder_index].version == PAYLOAD_BUILDER_VERSION
         assert can_builder_cover_bid(state, builder_index, amount)
         assert verify_execution_payload_bid_signature(state, signed_bid)

     assert (
         len(bid.blob_kzg_commitments)
         <= get_blob_parameters(get_current_epoch(state)).max_blobs_per_block
     )

     assert bid.slot == state.slot
     assert state.slot > GENESIS_SLOT
     assert bid.parent_block_hash == state.latest_block_hash
     assert bid.block_hash != bid.parent_block_hash
     assert bid.parent_block_root == get_block_root_at_slot(state, state.slot - 1)
     assert bid.prev_randao == get_randao_mix(state, get_current_epoch(state))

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

     state.latest_execution_payload_bid = bid
```

</details>

#### Operations

##### Modified `process_operations`

*[Modified in Izar:EIP8530:EIP8531:EIP8558]*

```python
def process_operations(state: BeaconState, body: BeaconBlockBody, parent_slot: Slot) -> None:
    def for_ops(operations: Sequence[Any], fn: Callable[..., None], *args: Any) -> None:
        for operation in operations:
            fn(state, operation, *args)

    # [New in Izar:EIP8558]
    assert has_valid_signature_counts(body)

    for_ops(body.proposer_slashings, process_proposer_slashing)
    for_ops(body.attester_slashings, process_attester_slashing)
    for_ops(body.attestations, process_attestation, parent_slot)
    # [New in Izar:EIP8558]
    orbit_signature_count = get_orbit_attestation_signature_count(state, body)
    assert orbit_signature_count <= MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK
    # [Modified in Izar:EIP8531]
    # Removed `process_voluntary_exit`
    # [Modified in Izar:EIP8530]
    # Removed `process_bls_to_execution_change`
    # [Modified in Izar:EIP8530]
    # Removed `process_payload_attestation`
```

<details>
<summary>Diff from Gloas</summary>

```diff
-def process_operations(
-    state: BeaconState,
-    body: BeaconBlockBody,
-    parent_slot: Slot,
-) -> None:
+def process_operations(state: BeaconState, body: BeaconBlockBody, parent_slot: Slot) -> None:
     def for_ops(operations: Sequence[Any], fn: Callable[..., None], *args: Any) -> None:
         for operation in operations:
             fn(state, operation, *args)

+    assert has_valid_signature_counts(body)
+
     for_ops(body.proposer_slashings, process_proposer_slashing)
     for_ops(body.attester_slashings, process_attester_slashing)
     for_ops(body.attestations, process_attestation, parent_slot)
-    for_ops(body.voluntary_exits, process_voluntary_exit)
-    for_ops(body.bls_to_execution_changes, process_bls_to_execution_change)
-    for_ops(body.payload_attestations, process_payload_attestation)
+    orbit_signature_count = get_orbit_attestation_signature_count(state, body)
+    assert orbit_signature_count <= MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK
```

</details>

##### Modified `process_proposer_slashing`

*[Modified in Izar:EIP8530]*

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
        # [Modified in Izar:EIP8530]
        assert xmss_verify(proposer.pubkey, signing_root, signed_header.signature)

    slash_validator(state, header_1.proposer_index)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def process_proposer_slashing(state: BeaconState, proposer_slashing: ProposerSlashing) -> None:
     header_1 = proposer_slashing.signed_header_1.message
     header_2 = proposer_slashing.signed_header_2.message

     assert header_1.slot == header_2.slot
     assert header_1.proposer_index == header_2.proposer_index
     assert header_1 != header_2
     proposer = state.validators[header_1.proposer_index]
     assert is_slashable_validator(proposer, get_current_epoch(state))
     for signed_header in (proposer_slashing.signed_header_1, proposer_slashing.signed_header_2):
         domain = get_domain(
             state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(signed_header.message.slot)
         )
         signing_root = compute_signing_root(signed_header.message, domain)
-        assert bls.Verify(proposer.pubkey, signing_root, signed_header.signature)
+        assert xmss_verify(proposer.pubkey, signing_root, signed_header.signature)

     slash_validator(state, header_1.proposer_index)
```

</details>

##### Attestations

###### Modified `process_attestation`

*[Modified in Izar:EIP8390:EIP8558]*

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

        # [Modified in Izar:EIP8390]
        for flag_index, weight in enumerate(PARTICIPATION_FLAG_WEIGHTS_IZAR):
            if flag_index in participation_flag_indices and not has_flag(
                epoch_participation[index], flag_index
            ):
                epoch_participation[index] = add_flag(epoch_participation[index], flag_index)
                # [Modified in Izar:EIP8558]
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
<summary>Diff from Gloas</summary>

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

-        for flag_index, weight in enumerate(PARTICIPATION_FLAG_WEIGHTS):
+        for flag_index, weight in enumerate(PARTICIPATION_FLAG_WEIGHTS_IZAR):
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

##### Deposit requests

###### Modified `process_deposit_request`

*[Modified in Izar:EIP8205:EIP8530]*

*Note*: A deposit request that names a BLS public key is ignored, and its amount
is not credited, including one from the last payload before the upgrade, which
is applied after it. Only deposits already pending at the upgrade can name a BLS
public key, see `compute_pending_deposits`.

```python
def process_deposit_request(state: BeaconState, deposit_request: DepositRequest) -> None:
    # [New in Izar:EIP8530]
    if is_legacy_pubkey(deposit_request.pubkey):
        return
    # [New in Izar:EIP8530]
    pubkey = compute_deposit_pubkey(deposit_request.pubkey, deposit_request.withdrawal_credentials)
    # [New in Izar:EIP8205]
    preregistration = get_validator_preregistration(state, pubkey)
    if preregistration is not None:
        if deposit_request.withdrawal_credentials != preregistration.withdrawal_credentials:
            return
        if VRFRoot(deposit_request.signature[:40]) != preregistration.vrf_root:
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

<details>
<summary>Diff from Fulu</summary>

```diff
 def process_deposit_request(state: BeaconState, deposit_request: DepositRequest) -> None:
+    if is_legacy_pubkey(deposit_request.pubkey):
+        return
+    pubkey = compute_deposit_pubkey(deposit_request.pubkey, deposit_request.withdrawal_credentials)
+    preregistration = get_validator_preregistration(state, pubkey)
+    if preregistration is not None:
+        if deposit_request.withdrawal_credentials != preregistration.withdrawal_credentials:
+            return
+        if VRFRoot(deposit_request.signature[:40]) != preregistration.vrf_root:
+            return
+        remove_validator_preregistration(state, pubkey)
+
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

</details>

###### Modified `get_validator_from_deposit`

*[Modified in Izar:EIP8148:EIP8530:EIP8561]*

```python
def get_validator_from_deposit(
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey,
    # [New in Izar:EIP8530]
    vrf_root: VRFRoot,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> Validator:
    # [New in Izar:EIP8148:EIP8561]
    increments = bytes_to_uint16(withdrawal_credentials[1:3])
    requested_threshold = Gwei(increments) * EFFECTIVE_BALANCE_INCREMENT
    sweep_threshold = requested_threshold
    if requested_threshold < MIN_ACTIVATION_BALANCE:
        sweep_threshold = MAX_EFFECTIVE_BALANCE_IZAR
    if requested_threshold > MAX_EFFECTIVE_BALANCE_IZAR:
        sweep_threshold = MAX_EFFECTIVE_BALANCE_IZAR

    validator = Validator(
        # [New in Izar]
        version=Uint8(0),
        pubkey=pubkey,
        # [New in Izar:EIP8530]
        vrf_root=vrf_root,
        # [New in Izar]
        execution_address=ExecutionAddress(withdrawal_credentials[12:]),
        # [New in Izar:EIP8148]
        max_effective_balance=sweep_threshold,
        effective_balance=Gwei(0),
        slashed=Boolean(False),
        activation_eligibility_epoch=FAR_FUTURE_EPOCH,
        activation_epoch=FAR_FUTURE_EPOCH,
        exit_epoch=FAR_FUTURE_EPOCH,
        withdrawable_epoch=FAR_FUTURE_EPOCH,
    )

    # [Modified in Izar]
    validator.effective_balance = min(
        amount - amount % EFFECTIVE_BALANCE_INCREMENT, validator.max_effective_balance
    )

    return validator
```

<details>
<summary>Diff from Electra</summary>

```diff
 def get_validator_from_deposit(
-    pubkey: BLSPubkey, withdrawal_credentials: Bytes32, amount: Gwei
+    pubkey: XMSSPubkey,
+    vrf_root: VRFRoot,
+    withdrawal_credentials: Bytes32,
+    amount: Gwei,
 ) -> Validator:
+    increments = bytes_to_uint16(withdrawal_credentials[1:3])
+    requested_threshold = Gwei(increments) * EFFECTIVE_BALANCE_INCREMENT
+    sweep_threshold = requested_threshold
+    if requested_threshold < MIN_ACTIVATION_BALANCE:
+        sweep_threshold = MAX_EFFECTIVE_BALANCE_IZAR
+    if requested_threshold > MAX_EFFECTIVE_BALANCE_IZAR:
+        sweep_threshold = MAX_EFFECTIVE_BALANCE_IZAR
+
     validator = Validator(
+        version=Uint8(0),
         pubkey=pubkey,
-        withdrawal_credentials=withdrawal_credentials,
+        vrf_root=vrf_root,
+        execution_address=ExecutionAddress(withdrawal_credentials[12:]),
+        max_effective_balance=sweep_threshold,
         effective_balance=Gwei(0),
         slashed=Boolean(False),
         activation_eligibility_epoch=FAR_FUTURE_EPOCH,
         activation_epoch=FAR_FUTURE_EPOCH,
         exit_epoch=FAR_FUTURE_EPOCH,
         withdrawable_epoch=FAR_FUTURE_EPOCH,
     )

-    max_effective_balance = get_max_effective_balance(validator)
     validator.effective_balance = min(
-        amount - amount % EFFECTIVE_BALANCE_INCREMENT, max_effective_balance
+        amount - amount % EFFECTIVE_BALANCE_INCREMENT, validator.max_effective_balance
     )

     return validator
```

</details>

###### Modified `add_validator_to_registry`

*[Modified in Izar:EIP8530]*

```python
def add_validator_to_registry(
    state: BeaconState,
    # [Modified in Izar:EIP8530]
    pubkey: XMSSPubkey,
    # [New in Izar:EIP8530]
    vrf_root: VRFRoot,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> None:
    index = get_index_for_new_validator(state)
    # [Modified in Izar:EIP8530]
    validator = get_validator_from_deposit(pubkey, vrf_root, withdrawal_credentials, amount)
    set_or_append_list(state.validators, index, validator)
    set_or_append_list(state.balances, index, amount)
    set_or_append_list(state.previous_epoch_participation, index, ParticipationFlags(0b0000_0000))
    set_or_append_list(state.current_epoch_participation, index, ParticipationFlags(0b0000_0000))
    set_or_append_list(state.inactivity_scores, index, Uint64(0))
```

<details>
<summary>Diff from Electra</summary>

```diff
 def add_validator_to_registry(
-    state: BeaconState, pubkey: BLSPubkey, withdrawal_credentials: Bytes32, amount: Gwei
+    state: BeaconState,
+    pubkey: XMSSPubkey,
+    vrf_root: VRFRoot,
+    withdrawal_credentials: Bytes32,
+    amount: Gwei,
 ) -> None:
     index = get_index_for_new_validator(state)
-    validator = get_validator_from_deposit(pubkey, withdrawal_credentials, amount)
+    validator = get_validator_from_deposit(pubkey, vrf_root, withdrawal_credentials, amount)
     set_or_append_list(state.validators, index, validator)
     set_or_append_list(state.balances, index, amount)
     set_or_append_list(state.previous_epoch_participation, index, ParticipationFlags(0b0000_0000))
     set_or_append_list(state.current_epoch_participation, index, ParticipationFlags(0b0000_0000))
     set_or_append_list(state.inactivity_scores, index, Uint64(0))
```

</details>

##### Builder deposit requests

###### Modified `add_builder_to_registry`

*[Modified in Izar:EIP8530]*

```python
def add_builder_to_registry(
    state: BeaconState,
    # [Modified in Izar:EIP8530]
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

<details>
<summary>Diff from Gloas</summary>

```diff
 def add_builder_to_registry(
     state: BeaconState,
-    pubkey: BLSPubkey,
+    pubkey: XMSSPubkey,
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

</details>

###### Modified `process_builder_deposit_request`

*[Modified in Izar:EIP8205:EIP8530]*

*Note*: A builder deposit is processed at once, so anyone who sees a legacy
deposit could get in first with a deposit naming its key as an XMSS public key
and their own address. A legacy deposit is therefore ignored, and its amount is
not credited, if a builder with another address already holds its key.

```python
def process_builder_deposit_request(state: BeaconState, request: BuilderDepositRequest) -> None:
    # Ignore deposits with unexpected withdrawal credential prefixes
    if not is_builder_withdrawal_credential(request.withdrawal_credentials):
        return

    # [New in Izar:EIP8530]
    pubkey = compute_deposit_pubkey(request.pubkey, request.withdrawal_credentials)
    # [New in Izar:EIP8205]
    preregistration = get_builder_preregistration(state, pubkey)
    if preregistration is not None:
        if request.withdrawal_credentials != preregistration.withdrawal_credentials:
            return
        remove_builder_preregistration(state, pubkey)

    builder_pubkeys = [builder.pubkey for builder in state.builders]
    # [Modified in Izar:EIP8530]
    if pubkey not in builder_pubkeys:
        # [New in Izar:EIP8530]
        builder_index = get_index_for_new_builder(state)
        add_builder_to_registry(
            state,
            # [Modified in Izar:EIP8530]
            pubkey,
            PAYLOAD_BUILDER_VERSION,
            ExecutionAddress(request.withdrawal_credentials[12:]),
            request.amount,
            state.slot,
        )
        # [New in Izar:EIP8530]
        if is_legacy_pubkey(request.pubkey):
            initiate_builder_exit(state, builder_index)
    else:
        # [Modified in Izar:EIP8530]
        builder_index = BuilderIndex(builder_pubkeys.index(pubkey))
        builder = state.builders[builder_index]

        # [New in Izar:EIP8530]
        # A legacy deposit tops up only a builder with its own address
        address = ExecutionAddress(request.withdrawal_credentials[12:])
        if is_legacy_pubkey(request.pubkey) and builder.execution_address != address:
            return

        # If exited and swept, reset the withdrawable epoch
        if builder.withdrawable_epoch != FAR_FUTURE_EPOCH and builder.balance == 0:
            epoch = get_current_epoch(state)
            builder.withdrawable_epoch = epoch + MIN_BUILDER_WITHDRAWABILITY_DELAY

        # Increase balance by deposit amount
        builder.balance += request.amount
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def process_builder_deposit_request(state: BeaconState, request: BuilderDepositRequest) -> None:
     if not is_builder_withdrawal_credential(request.withdrawal_credentials):
         return

+    pubkey = compute_deposit_pubkey(request.pubkey, request.withdrawal_credentials)
+    preregistration = get_builder_preregistration(state, pubkey)
+    if preregistration is not None:
+        if request.withdrawal_credentials != preregistration.withdrawal_credentials:
+            return
+        remove_builder_preregistration(state, pubkey)
+
     builder_pubkeys = [builder.pubkey for builder in state.builders]
-    if request.pubkey not in builder_pubkeys:
-        if is_valid_builder_deposit_signature(request):
-            add_builder_to_registry(
-                state,
-                request.pubkey,
-                PAYLOAD_BUILDER_VERSION,
-                ExecutionAddress(request.withdrawal_credentials[12:]),
-                request.amount,
-                state.slot,
-            )
+    if pubkey not in builder_pubkeys:
+        builder_index = get_index_for_new_builder(state)
+        add_builder_to_registry(
+            state,
+            pubkey,
+            PAYLOAD_BUILDER_VERSION,
+            ExecutionAddress(request.withdrawal_credentials[12:]),
+            request.amount,
+            state.slot,
+        )
+        if is_legacy_pubkey(request.pubkey):
+            initiate_builder_exit(state, builder_index)
     else:
-        builder_index = BuilderIndex(builder_pubkeys.index(request.pubkey))
+        builder_index = BuilderIndex(builder_pubkeys.index(pubkey))
         builder = state.builders[builder_index]
+
+        address = ExecutionAddress(request.withdrawal_credentials[12:])
+        if is_legacy_pubkey(request.pubkey) and builder.execution_address != address:
+            return

         if builder.withdrawable_epoch != FAR_FUTURE_EPOCH and builder.balance == 0:
             epoch = get_current_epoch(state)
             builder.withdrawable_epoch = epoch + MIN_BUILDER_WITHDRAWABILITY_DELAY

         builder.balance += request.amount
```

</details>

##### Builder exit requests

###### Modified `process_builder_exit_request`

*[Modified in Izar:EIP8530]*

```python
def process_builder_exit_request(state: BeaconState, request: BuilderExitRequest) -> None:
    # [New in Izar:EIP8530]
    if is_legacy_pubkey(request.pubkey):
        return

    # [New in Izar:EIP8530]
    pubkey = XMSSPubkey(request.pubkey[8:])
    builder_pubkeys = [builder.pubkey for builder in state.builders]
    # [Modified in Izar:EIP8530]
    if pubkey not in builder_pubkeys:
        return

    # [Modified in Izar:EIP8530]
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

<details>
<summary>Diff from Gloas</summary>

```diff
 def process_builder_exit_request(state: BeaconState, request: BuilderExitRequest) -> None:
-    builder_pubkeys = [builder.pubkey for builder in state.builders]
-    if request.pubkey not in builder_pubkeys:
+    if is_legacy_pubkey(request.pubkey):
         return

-    builder_index = BuilderIndex(builder_pubkeys.index(request.pubkey))
+    pubkey = XMSSPubkey(request.pubkey[8:])
+    builder_pubkeys = [builder.pubkey for builder in state.builders]
+    if pubkey not in builder_pubkeys:
+        return
+
+    builder_index = BuilderIndex(builder_pubkeys.index(pubkey))
     builder = state.builders[builder_index]

     if not is_active_builder(state, builder_index):
         return
     if builder.execution_address != request.source_address:
         return
     if get_pending_balance_to_withdraw_for_builder(state, builder_index) != 0:
         return

     initiate_builder_exit(state, builder_index)
```

</details>

##### Execution-layer withdrawal requests

###### Modified `process_withdrawal_request`

*[Modified in Izar:EIP8530]*

```python
def process_withdrawal_request(state: BeaconState, withdrawal_request: WithdrawalRequest) -> None:
    # [New in Izar:EIP8530]
    if is_legacy_pubkey(withdrawal_request.validator_pubkey):
        return

    amount = withdrawal_request.amount
    is_full_exit_request = amount == FULL_EXIT_REQUEST_AMOUNT

    # If partial withdrawal queue is full, only full exits are processed
    if (
        len(state.pending_partial_withdrawals) == PENDING_PARTIAL_WITHDRAWALS_LIMIT
        and not is_full_exit_request
    ):
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # Verify pubkey exists
    # [Modified in Izar:EIP8530]
    request_pubkey = XMSSPubkey(withdrawal_request.validator_pubkey[8:])
    if request_pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(request_pubkey))
    validator = state.validators[index]

    # Verify the execution address
    # [Modified in Izar]
    if validator.execution_address != withdrawal_request.source_address:
        return
    # Verify the validator is active
    if not is_active_validator(validator, get_current_epoch(state)):
        return
    # Verify exit has not been initiated
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    # Verify the validator has been active long enough
    if get_current_epoch(state) < validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return

    pending_balance_to_withdraw = get_pending_balance_to_withdraw(state, index)

    if is_full_exit_request:
        # Only exit validator if it has no pending withdrawals in the queue
        if pending_balance_to_withdraw == 0:
            initiate_validator_exit(state, index)
        return

    has_sufficient_effective_balance = validator.effective_balance >= MIN_ACTIVATION_BALANCE
    has_excess_balance = (
        state.balances[index] > MIN_ACTIVATION_BALANCE + pending_balance_to_withdraw
    )

    # [Modified in Izar]
    if has_sufficient_effective_balance and has_excess_balance:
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

<details>
<summary>Diff from Electra</summary>

```diff
 def process_withdrawal_request(state: BeaconState, withdrawal_request: WithdrawalRequest) -> None:
+    if is_legacy_pubkey(withdrawal_request.validator_pubkey):
+        return
+
     amount = withdrawal_request.amount
     is_full_exit_request = amount == FULL_EXIT_REQUEST_AMOUNT

     if (
         len(state.pending_partial_withdrawals) == PENDING_PARTIAL_WITHDRAWALS_LIMIT
         and not is_full_exit_request
     ):
         return

     validator_pubkeys = [validator.pubkey for validator in state.validators]
-    request_pubkey = withdrawal_request.validator_pubkey
+    request_pubkey = XMSSPubkey(withdrawal_request.validator_pubkey[8:])
     if request_pubkey not in validator_pubkeys:
         return
     index = ValidatorIndex(validator_pubkeys.index(request_pubkey))
     validator = state.validators[index]

-    has_correct_credential = has_execution_withdrawal_credential(validator)
-    is_correct_source_address = (
-        validator.withdrawal_credentials[12:] == withdrawal_request.source_address
-    )
-    if not (has_correct_credential and is_correct_source_address):
+    if validator.execution_address != withdrawal_request.source_address:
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

-    if (
-        has_compounding_withdrawal_credential(validator)
-        and has_sufficient_effective_balance
-        and has_excess_balance
-    ):
+    if has_sufficient_effective_balance and has_excess_balance:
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

</details>

##### Execution-layer consolidation requests

###### Modified `process_consolidation_request`

*[Modified in Izar:EIP8530]*

*Note*: Validators have no withdrawal credentials, so a request whose source and
target are equal no longer switches the validator to compounding credentials.

*Note*: A consolidation request is ignored if it would leave its target more
than `EFFECTIVE_BALANCE_INCREMENT` above its maximum effective balance, an
excess that the sweep would withdraw at once.

```python
def process_consolidation_request(
    state: BeaconState, consolidation_request: ConsolidationRequest
) -> None:
    # [New in Izar:EIP8530]
    if is_legacy_pubkey(consolidation_request.source_pubkey):
        return
    if is_legacy_pubkey(consolidation_request.target_pubkey):
        return

    # Verify that source != target, so a consolidation cannot be used as an exit
    if consolidation_request.source_pubkey == consolidation_request.target_pubkey:
        return
    # If the pending consolidations queue is full, consolidation requests are ignored
    if len(state.pending_consolidations) == PENDING_CONSOLIDATIONS_LIMIT:
        return
    # If there is too little available consolidation churn limit, consolidation requests are ignored
    if get_consolidation_churn_limit(state) <= MIN_ACTIVATION_BALANCE:
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # Verify pubkeys exists
    # [Modified in Izar:EIP8530]
    request_source_pubkey = XMSSPubkey(consolidation_request.source_pubkey[8:])
    # [Modified in Izar:EIP8530]
    request_target_pubkey = XMSSPubkey(consolidation_request.target_pubkey[8:])
    if request_source_pubkey not in validator_pubkeys:
        return
    if request_target_pubkey not in validator_pubkeys:
        return
    source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
    target_index = ValidatorIndex(validator_pubkeys.index(request_target_pubkey))
    source_validator = state.validators[source_index]
    target_validator = state.validators[target_index]

    # Verify the source execution address
    # [Modified in Izar]
    if source_validator.execution_address != consolidation_request.source_address:
        return

    # [New in Izar]
    consolidated_balance = state.balances[source_index] + state.balances[target_index]
    if consolidated_balance > target_validator.max_effective_balance + EFFECTIVE_BALANCE_INCREMENT:
        return

    # Verify the source and the target are active
    current_epoch = get_current_epoch(state)
    if not is_active_validator(source_validator, current_epoch):
        return
    if not is_active_validator(target_validator, current_epoch):
        return
    # Verify exits for source and target have not been initiated
    if source_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if target_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    # Verify the source has been active long enough
    if current_epoch < source_validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return
    # Verify the source has no pending withdrawals in the queue
    if get_pending_balance_to_withdraw(state, source_index) > 0:
        return

    initiate_validator_consolidation(state, source_index, target_index)
```

<details>
<summary>Diff from Electra</summary>

```diff
 def process_consolidation_request(
     state: BeaconState, consolidation_request: ConsolidationRequest
 ) -> None:
-    if is_valid_switch_to_compounding_request(state, consolidation_request):
-        validator_pubkeys = [validator.pubkey for validator in state.validators]
-        request_source_pubkey = consolidation_request.source_pubkey
-        source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
-        switch_to_compounding_validator(state, source_index)
+    if is_legacy_pubkey(consolidation_request.source_pubkey):
+        return
+    if is_legacy_pubkey(consolidation_request.target_pubkey):
         return

     if consolidation_request.source_pubkey == consolidation_request.target_pubkey:
         return
     if len(state.pending_consolidations) == PENDING_CONSOLIDATIONS_LIMIT:
         return
     if get_consolidation_churn_limit(state) <= MIN_ACTIVATION_BALANCE:
         return

     validator_pubkeys = [validator.pubkey for validator in state.validators]
-    request_source_pubkey = consolidation_request.source_pubkey
-    request_target_pubkey = consolidation_request.target_pubkey
+    request_source_pubkey = XMSSPubkey(consolidation_request.source_pubkey[8:])
+    request_target_pubkey = XMSSPubkey(consolidation_request.target_pubkey[8:])
     if request_source_pubkey not in validator_pubkeys:
         return
     if request_target_pubkey not in validator_pubkeys:
         return
     source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
     target_index = ValidatorIndex(validator_pubkeys.index(request_target_pubkey))
     source_validator = state.validators[source_index]
     target_validator = state.validators[target_index]

-    has_correct_credential = has_execution_withdrawal_credential(source_validator)
-    is_correct_source_address = (
-        source_validator.withdrawal_credentials[12:] == consolidation_request.source_address
-    )
-    if not (has_correct_credential and is_correct_source_address):
+    if source_validator.execution_address != consolidation_request.source_address:
         return

-    if not has_compounding_withdrawal_credential(target_validator):
+    consolidated_balance = state.balances[source_index] + state.balances[target_index]
+    if consolidated_balance > target_validator.max_effective_balance + EFFECTIVE_BALANCE_INCREMENT:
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

</details>

##### Validator preregistration requests

###### New `process_validator_preregistration_request`

*[New in Izar:EIP8205]*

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

*[New in Izar:EIP8205]*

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

*[New in Izar:EIP8531]*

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

##### Set sweep threshold requests

###### New `process_set_sweep_threshold_request`

*[New in Izar:EIP8148]*

*Note*: Unlike in EIP-8148, any validator can set its threshold, which can be
raised to `MAX_EFFECTIVE_BALANCE_IZAR`, and a request names the validator by its
XMSS public key.

*Note*: A request is rejected if its threshold is below the validator's current
balance. This prevents validators from gaming the sweep cycle to bypass the
partial withdrawal queue and perform immediate withdrawals. To lower a
threshold, validators must first request a partial withdrawal, wait for
processing, then set the desired threshold.

```python
def process_set_sweep_threshold_request(
    state: BeaconState, request: SetSweepThresholdRequest
) -> None:
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if request.validator_pubkey not in validator_pubkeys:
        return

    index = ValidatorIndex(validator_pubkeys.index(request.validator_pubkey))
    validator = state.validators[index]

    if validator.execution_address != request.source_address:
        return
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if validator.max_effective_balance == request.threshold:
        return
    if request.threshold < state.balances[index]:
        return
    if request.threshold % EFFECTIVE_BALANCE_INCREMENT != 0:
        return
    if request.threshold < MIN_ACTIVATION_BALANCE:
        return
    if request.threshold > MAX_EFFECTIVE_BALANCE_IZAR:
        return

    validator.max_effective_balance = request.threshold
```

#### Parent execution payload

##### Modified `apply_parent_execution_payload`

*[Modified in Izar:EIP8148:EIP8205:EIP8530:EIP8531]*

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
    # [Modified in Izar:EIP8530]
    # Removed `process_validator_pq_registration_request`
    # [Modified in Izar:EIP8530]
    # Removed `process_builder_pq_registration_request`
    # [New in Izar:EIP8205]
    for_ops(requests.validator_preregistrations, process_validator_preregistration_request)
    # [New in Izar:EIP8205]
    for_ops(requests.builder_preregistrations, process_builder_preregistration_request)
    # [New in Izar:EIP8531]
    for_ops(requests.voluntary_exits, process_voluntary_exit_request)
    # [New in Izar:EIP8148]
    for_ops(requests.sweep_thresholds, process_set_sweep_threshold_request)

    # Update parent payload availability and latest block hash
    state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
    state.latest_block_hash = parent_bid.block_hash
```

<details>
<summary>Diff from Heze</summary>

```diff
 def apply_parent_execution_payload(
     state: BeaconState,
     requests: ExecutionRequests,
 ) -> None:
     parent_bid = state.latest_execution_payload_bid
     parent_slot = state.latest_block_header.slot
     parent_epoch = compute_epoch_at_slot(parent_slot)

     if parent_epoch == get_current_epoch(state):
         payment_index = SLOTS_PER_EPOCH + parent_slot % SLOTS_PER_EPOCH
         settle_builder_payment(state, payment_index)
     elif parent_epoch == get_previous_epoch(state):
         payment_index = parent_slot % SLOTS_PER_EPOCH
         settle_builder_payment(state, payment_index)
     elif parent_bid.value > 0:
         state.builder_pending_withdrawals.append(
             BuilderPendingWithdrawal(
                 fee_recipient=parent_bid.fee_recipient,
                 amount=parent_bid.value,
                 builder_index=parent_bid.builder_index,
             )
         )

     def for_ops(operations: Sequence[Any], fn: Callable[[BeaconState, Any], None]) -> None:
         for operation in operations:
             fn(state, operation)

     for_ops(requests.deposits, process_deposit_request)
     for_ops(requests.withdrawals, process_withdrawal_request)
     for_ops(requests.consolidations, process_consolidation_request)
     for_ops(requests.builder_deposits, process_builder_deposit_request)
     for_ops(requests.builder_exits, process_builder_exit_request)
-    for_ops(requests.validator_pq_registrations, process_validator_pq_registration_request)
-    for_ops(requests.builder_pq_registrations, process_builder_pq_registration_request)
+    for_ops(requests.validator_preregistrations, process_validator_preregistration_request)
+    for_ops(requests.builder_preregistrations, process_builder_preregistration_request)
+    for_ops(requests.voluntary_exits, process_voluntary_exit_request)
+    for_ops(requests.sweep_thresholds, process_set_sweep_threshold_request)

     state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
     state.latest_block_hash = parent_bid.block_hash
```

</details>

##### Modified `process_parent_execution_payload`

*[Modified in Izar:EIP8148:EIP8205:EIP8530:EIP8531]*

*Note*: The bid of a full parent from before the fork commits to the Heze
`ExecutionRequests`, so the parent's execution requests are checked against that
type.

```python
def process_parent_execution_payload(state: BeaconState, block: BeaconBlock) -> None:
    bid = block.body.signed_execution_payload_bid.message
    parent_bid = state.latest_execution_payload_bid
    requests = block.body.parent_execution_requests

    if bid.parent_block_hash != parent_bid.block_hash:
        # Parent was EMPTY -- no execution requests expected
        assert requests == ExecutionRequests.empty()
        return

    # [Modified in Izar:EIP8530]
    if compute_epoch_at_slot(parent_bid.slot) < IZAR_FORK_EPOCH:
        # Parent was FULL before the fork -- its bid commits to the Heze type
        # [New in Izar:EIP8205]
        assert len(requests.validator_preregistrations) == 0
        assert len(requests.builder_preregistrations) == 0
        # [New in Izar:EIP8531]
        assert len(requests.voluntary_exits) == 0
        # [New in Izar:EIP8148]
        assert len(requests.sweep_thresholds) == 0
        # [Modified in Izar:EIP8530]
        requests_root = compute_pre_fork_execution_requests_root(requests)
    else:
        requests_root = hash_tree_root(requests)

    # Parent was FULL -- verify the bid commitment and apply the payload
    assert requests_root == parent_bid.execution_requests_root
    apply_parent_execution_payload(state, requests)
```

<details>
<summary>Diff from Heze</summary>

```diff
 def process_parent_execution_payload(state: BeaconState, block: BeaconBlock) -> None:
     bid = block.body.signed_execution_payload_bid.message
     parent_bid = state.latest_execution_payload_bid
     requests = block.body.parent_execution_requests

     if bid.parent_block_hash != parent_bid.block_hash:
         assert requests == ExecutionRequests.empty()
         return

-    if compute_epoch_at_slot(parent_bid.slot) < HEZE_FORK_EPOCH:
-        assert len(requests.validator_pq_registrations) == 0
-        assert len(requests.builder_pq_registrations) == 0
-        requests_root = hash_tree_root(
-            gloas.ExecutionRequests(
-                deposits=requests.deposits,
-                withdrawals=requests.withdrawals,
-                consolidations=requests.consolidations,
-                builder_deposits=requests.builder_deposits,
-                builder_exits=requests.builder_exits,
-            )
-        )
+    if compute_epoch_at_slot(parent_bid.slot) < IZAR_FORK_EPOCH:
+        assert len(requests.validator_preregistrations) == 0
+        assert len(requests.builder_preregistrations) == 0
+        assert len(requests.voluntary_exits) == 0
+        assert len(requests.sweep_thresholds) == 0
+        requests_root = compute_pre_fork_execution_requests_root(requests)
     else:
         requests_root = hash_tree_root(requests)

     assert requests_root == parent_bid.execution_requests_root
     apply_parent_execution_payload(state, requests)
```

</details>
