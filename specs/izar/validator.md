# Izar -- Honest Validator

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Constants](#constants)
  - [Misc](#misc)
- [Helpers](#helpers)
  - [New `XMSSLeafCounter`](#new-xmssleafcounter)
  - [New `get_next_xmss_leaf_index`](#new-get_next_xmss_leaf_index)
- [Becoming a validator](#becoming-a-validator)
  - [Initialization](#initialization)
    - [VRF tree](#vrf-tree)
      - [New `compute_vrf_secret`](#new-compute_vrf_secret)
      - [New `compute_vrf_node`](#new-compute_vrf_node)
      - [New `compute_vrf_root`](#new-compute_vrf_root)
      - [New `compute_vrf_proof`](#new-compute_vrf_proof)
    - [XMSS public key](#xmss-public-key)
  - [Preregister](#preregister)
  - [Submit deposit](#submit-deposit)
- [Beacon chain responsibilities](#beacon-chain-responsibilities)
  - [Block and sidecar proposal](#block-and-sidecar-proposal)
    - [Broadcasting `SignedProposerPreferences`](#broadcasting-signedproposerpreferences)
    - [Constructing the `BeaconBlockBody`](#constructing-the-beaconblockbody)
      - [Randao reveal](#randao-reveal)
      - [Attester slashings](#attester-slashings)
      - [Attestations](#attestations)
      - [Voluntary exits](#voluntary-exits)
      - [Sync committee](#sync-committee)
      - [BLS to execution changes](#bls-to-execution-changes)
      - [Payload attestations](#payload-attestations)
      - [Signed execution payload bid](#signed-execution-payload-bid)
      - [Parent execution requests](#parent-execution-requests)
      - [Execution requests](#execution-requests)
    - [Packaging into a `SignedBeaconBlock`](#packaging-into-a-signedbeaconblock)
      - [State root](#state-root)
      - [Signature](#signature)
  - [Attesting](#attesting)
    - [Construct attestation](#construct-attestation)
      - [Signature](#signature-1)
  - [Attestation aggregation](#attestation-aggregation)
  - [Sync committees](#sync-committees)
  - [Payload timeliness attestation](#payload-timeliness-attestation)
    - [Constructing the `PayloadAttestationMessage`](#constructing-the-payloadattestationmessage)
- [Protection best practices](#protection-best-practices)

<!-- mdformat-toc end -->

## Introduction

This document represents the changes to be made in the code of an "honest
validator" to implement Izar.

Validators sign with leanXMSS instead of BLS. Each signing function takes the
leaf to sign at, `leaf_index`, which the validator chooses so that it never
signs at the same leaf twice, see
[Protection best practices](#protection-best-practices).

## Constants

### Misc

*[New in Izar:EIP8530]*

| Name                    | Value                             |
| ----------------------- | --------------------------------- |
| `VRF_SECRET_DOMAIN`     | `b"VRF_SECRET"`                   |
| `VRF_SECRET_BATCH_SIZE` | `Uint64(2**10)` (= 1,024)         |
| `XMSS_KEY_LEAVES`       | `Uint64(2**32)` (= 4,294,967,296) |

## Helpers

### New `XMSSLeafCounter`

*[New in Izar:EIP8530]*

```python
@dataclass
class XMSSLeafCounter:
    next_leaf_index: Uint64
```

### New `get_next_xmss_leaf_index`

*[New in Izar:EIP8530]*

*Note*: This function is a minimal example of leaf management. Validator clients
must make sure a leaf is never used twice, even across restarts, crashes,
concurrent signing requests, and migrations between clients.

*Note*: Once all `XMSS_KEY_LEAVES` leaves are used, the validator must rotate
its key.

```python
def get_next_xmss_leaf_index(counter: XMSSLeafCounter) -> Uint64:
    """
    Return the next unused leaf of an XMSS key and advance ``counter`` past it.
    """
    assert counter.next_leaf_index < XMSS_KEY_LEAVES
    leaf_index = counter.next_leaf_index
    counter.next_leaf_index += 1
    return leaf_index
```

## Becoming a validator

### Initialization

#### VRF tree

*[New in Izar:EIP8530]*

A validator's VRF seed, `vrf_seed`, is a secret 32-byte value from which its VRF
tree is derived. It must be securely generated and kept secret, since anyone who
learns it can compute the validator's future RANDAO reveals.

The VRF seed is independent of the validator's XMSS private key. A validator's
VRF root cannot be changed, so the validator must keep its VRF seed for as long
as it validates and take it along when it moves to another client. A tree
derived from any other seed has a different root, so its proofs fail
verification and the validator's blocks are invalid.

The VRF tree is a Merkle tree of depth `VRF_TREE_DEPTH`, hashed with `shake256`,
with one leaf for each slot. The leaf at index `slot` commits to the validator's
secret for the slot, `compute_vrf_secret(vrf_seed, slot)`. A validator's VRF
root is the root of its VRF tree, `compute_vrf_root(vrf_seed)`. Its VRF proof
for a slot, `compute_vrf_proof(vrf_seed, slot)`, is the secret for the slot
followed by the leaf's Merkle branch. It reveals the proof as its RANDAO reveal
when it proposes. The branch holds only commitments, so it reveals no other
secret. The tree is fixed in advance, so a validator cannot grind its proofs,
and nobody can predict them before they are revealed.

##### New `compute_vrf_secret`

*[New in Izar:EIP8530]*

```python
def compute_vrf_secret(vrf_seed: Bytes32, index: Uint64) -> Bytes40:
    """
    Return the secret for ``index`` of the VRF tree derived from ``vrf_seed``.
    """
    batch = index // VRF_SECRET_BATCH_SIZE
    offset = 40 * (index % VRF_SECRET_BATCH_SIZE)
    data = VRF_SECRET_DOMAIN + vrf_seed + uint_to_bytes(batch)
    secrets = shake256_hash(data).digest(offset + 40)
    return Bytes40(secrets[offset:])
```

##### New `compute_vrf_node`

*[New in Izar:EIP8530]*

```python
def compute_vrf_node(vrf_seed: Bytes32, height: Uint64, index: Uint64) -> Bytes40:
    """
    Return the node at ``index`` among the nodes ``height`` levels above the
    leaves of the VRF tree derived from ``vrf_seed``.
    """
    if height == 0:
        return compute_vrf_leaf(compute_vrf_secret(vrf_seed, index), index)
    left = compute_vrf_node(vrf_seed, height - 1, 2 * index)
    right = compute_vrf_node(vrf_seed, height - 1, 2 * index + 1)
    return shake256(left + right)
```

##### New `compute_vrf_root`

*[New in Izar:EIP8530]*

```python
def compute_vrf_root(vrf_seed: Bytes32) -> VRFRoot:
    """
    Return the root of the VRF tree derived from ``vrf_seed``.
    """
    return VRFRoot(compute_vrf_node(vrf_seed, VRF_TREE_DEPTH, Uint64(0)))
```

##### New `compute_vrf_proof`

*[New in Izar:EIP8530]*

```python
def compute_vrf_proof(vrf_seed: Bytes32, slot: Slot) -> VRFProof:
    """
    Return the secret for ``slot`` of the VRF tree derived from ``vrf_seed``,
    followed by the Merkle branch of the leaf at index ``slot``.
    """
    branch = [
        compute_vrf_node(vrf_seed, Uint64(height), Uint64((slot // 2**height) ^ 1))
        for height in range(VRF_TREE_DEPTH)
    ]
    return VRFProof(data=[compute_vrf_secret(vrf_seed, Uint64(slot))] + branch)
```

#### XMSS public key

*[New in Izar:EIP8530]*

A validator's XMSS private key, `privkey`, is a 32-byte seed from which its
leanXMSS key is derived. It must be securely generated along with the resultant
XMSS public key. This `privkey` must be "hot", that is, constantly available to
sign data throughout the lifetime of the validator.

### Preregister

*[New in Izar:EIP8205]*

A deposit carries no signature, so anyone who sees the first deposit for a new
XMSS public key before it is included could get in first with a deposit of their
own withdrawal credentials and VRF root. To prevent this, a validator first
preregisters, binding its XMSS public key to its withdrawal credentials and VRF
root. It signs the binding at a new leaf and submits it with the signature to
the system contract, which verifies the signature and emits a
`ValidatorPreregistrationRequest` without it.

The validator waits until its binding is in `state.validator_preregistrations`,
then submits its deposit before the binding's `expiry_epoch`. If the binding is
not stored, a deposit for the key may already be pending, so the validator
generates a new key and preregisters that one instead.

To renew an expired binding, the validator resubmits the same request after the
binding's `expiry_epoch`. To change its binding, it generates a new key, since
anyone can resubmit the old binding once it expires.

### Submit deposit

*[Modified in Izar:EIP8530]*

After the upgrade, a deposit carries no signature. Its `pubkey` is
`XMSS_DEPOSIT_PREFIX`, 8 zero bytes, followed by the validator's XMSS public
key, and its `signature` holds the validator's VRF root followed by 56 zero
bytes. A deposit whose XMSS public key is already in `state.validators` tops up
that validator. While the key has a validator preregistration, a deposit for it
is discarded unless its withdrawal credentials and VRF root match the binding.

The last 20 bytes of the withdrawal credentials of a deposit that creates a
validator become its execution address, and bytes 1 and 2 can set its sweep
threshold in ETH, little-endian, which is otherwise
`MAX_EFFECTIVE_BALANCE_IZAR`. A deposit with the `0x00` prefix creates no
validator.

*Note*: A deposit whose `pubkey` does not start with 8 zero bytes names a BLS
public key. It is ignored, and its amount is not credited.

## Beacon chain responsibilities

All validator responsibilities remain unchanged other than those noted below.

*Note*: The upgrade draws the proposers and payload timeliness committees of the
upgrade epoch and the next again, so a validator learns its duties in those
epochs from its head state processed through `upgrade_to_izar`, not from a state
before the upgrade.

### Block and sidecar proposal

#### Broadcasting `SignedProposerPreferences`

*[Modified in Izar:EIP8530]*

*Note*: No proposer preferences are broadcast for the upgrade epoch, whose
proposers are known only at its start. Its proposers build their own payloads or
take bids sent to them directly.

```python
def get_signed_proposer_preferences(
    store: Store,
    state: BeaconState,
    head_root: Root,
    proposal_slot: Slot,
    validator_index: ValidatorIndex,
    fee_recipient: ExecutionAddress,
    target_gas_limit: Uint64,
    # [Modified in Izar:EIP8530]
    privkey: Bytes32,
    # [New in Izar:EIP8530]
    leaf_index: Uint64,
) -> SignedProposerPreferences:
    proposal_epoch = compute_epoch_at_slot(proposal_slot)
    dependent_root = get_shuffling_dependent_root(store, head_root, proposal_epoch)
    preferences = ProposerPreferences(
        dependent_root=dependent_root,
        proposal_slot=proposal_slot,
        validator_index=validator_index,
        fee_recipient=fee_recipient,
        target_gas_limit=target_gas_limit,
    )
    domain = compute_domain(
        DOMAIN_PROPOSER_PREFERENCES,
        compute_fork_version(proposal_epoch),
        state.genesis_validators_root,
    )
    signing_root = compute_signing_root(preferences, domain)
    # [Modified in Izar:EIP8530]
    signature = xmss_sign(privkey, leaf_index, signing_root)
    return SignedProposerPreferences(message=preferences, signature=signature)
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def get_signed_proposer_preferences(
     store: Store,
     state: BeaconState,
     head_root: Root,
     proposal_slot: Slot,
     validator_index: ValidatorIndex,
     fee_recipient: ExecutionAddress,
     target_gas_limit: Uint64,
-    privkey: int,
+    privkey: Bytes32,
+    leaf_index: Uint64,
 ) -> SignedProposerPreferences:
     proposal_epoch = compute_epoch_at_slot(proposal_slot)
     dependent_root = get_shuffling_dependent_root(store, head_root, proposal_epoch)
     preferences = ProposerPreferences(
         dependent_root=dependent_root,
         proposal_slot=proposal_slot,
         validator_index=validator_index,
         fee_recipient=fee_recipient,
         target_gas_limit=target_gas_limit,
     )
     domain = compute_domain(
         DOMAIN_PROPOSER_PREFERENCES,
         compute_fork_version(proposal_epoch),
         state.genesis_validators_root,
     )
     signing_root = compute_signing_root(preferences, domain)
-    signature = bls.Sign(privkey, signing_root)
+    signature = xmss_sign(privkey, leaf_index, signing_root)
     return SignedProposerPreferences(message=preferences, signature=signature)
```

</details>

#### Constructing the `BeaconBlockBody`

##### Randao reveal

*[Modified in Izar:EIP8530]*

Set `block.body.randao_reveal` to `compute_vrf_proof(vrf_seed, block.slot)`, the
proposer's VRF proof for `block.slot`.

##### Attester slashings

*[Modified in Izar:EIP8560]*

Attester slashings are enabled again, so proposers MAY include them in blocks.

##### Attestations

*[Modified in Izar:EIP8530]*

Attestations no longer carry a signature, so the proposer no longer aggregates
signatures when it constructs an on chain aggregate:

```python
def compute_on_chain_aggregate(network_aggregates: Sequence[Attestation]) -> Attestation:
    aggregates = sorted(
        network_aggregates, key=lambda a: get_committee_indices(a.committee_bits)[0]
    )

    data = aggregates[0].data
    aggregation_bits = AggregationBits()
    for a in aggregates:
        for b in a.aggregation_bits:
            aggregation_bits.append(b)

    committee_indices = [
        get_committee_indices(aggregate.committee_bits)[0] for aggregate in aggregates
    ]
    committee_flags = [(index in committee_indices) for index in range(MAX_COMMITTEES_PER_SLOT)]
    committee_bits = CommitteeBits(data=committee_flags)

    return Attestation(
        aggregation_bits=AggregationBits(data=aggregation_bits),
        data=data,
        # [Modified in Izar:EIP8530]
        # Removed `signature`
        committee_bits=CommitteeBits(data=committee_bits),
    )
```

<details>
<summary>Diff from Electra</summary>

```diff
-def compute_on_chain_aggregate(network_aggregates: Sequence[Attestation]) -> Attestation | None:
+def compute_on_chain_aggregate(network_aggregates: Sequence[Attestation]) -> Attestation:
     aggregates = sorted(
         network_aggregates, key=lambda a: get_committee_indices(a.committee_bits)[0]
     )

     data = aggregates[0].data
     aggregation_bits = AggregationBits()
     for a in aggregates:
         for b in a.aggregation_bits:
             aggregation_bits.append(b)

-    signature = bls_aggregate_signatures([aggregate.signature for aggregate in aggregates])
-    if signature is None:
-        return None
-
     committee_indices = [
         get_committee_indices(aggregate.committee_bits)[0] for aggregate in aggregates
     ]
     committee_flags = [(index in committee_indices) for index in range(MAX_COMMITTEES_PER_SLOT)]
     committee_bits = CommitteeBits(data=committee_flags)

     return Attestation(
         aggregation_bits=AggregationBits(data=aggregation_bits),
         data=data,
-        signature=signature,
         committee_bits=CommitteeBits(data=committee_bits),
     )
```

</details>

##### Voluntary exits

*[Modified in Izar:EIP8531]*

The block body no longer has `voluntary_exits`. To exit, a validator signs its
exit at a new leaf and submits it with the signature to the system contract,
which verifies the signature and emits a `VoluntaryExitRequest` without it.
Anyone can submit a signed exit, not only the validator's withdrawal address.

##### Sync committee

*[Modified in Izar:EIP8390]*

Sync committees are removed in Izar, so the block body no longer has a
`sync_aggregate`.

##### BLS to execution changes

*[Modified in Izar:EIP8530]*

`BLSToExecutionChange` is disabled in Izar, so the block body no longer has
`bls_to_execution_changes`.

##### Payload attestations

*[Modified in Izar:EIP8530]*

The block body no longer has `payload_attestations`, so the proposer does not
aggregate payload attestation messages.

##### Signed execution payload bid

*[Modified in Izar:EIP8530]*

For self-builds, the signature MUST be the empty `XMSSSignature()`, which is all
zero bytes, and the `bid.value` MUST be zero. All other conditions on
`signed_execution_payload_bid` are unchanged.

##### Parent execution requests

*[Modified in Izar:EIP8530]*

When building on a full parent from before the fork,
`store.payloads[head.root].execution_requests` has the Heze `ExecutionRequests`
type. The proposer converts it to the Izar type by copying its request lists and
leaving the preregistration, voluntary exit, and sweep threshold request lists
empty, both for `parent_execution_requests` and for the call to
`apply_parent_execution_payload` in `prepare_execution_payload`.

##### Execution requests

*[Modified in Izar:EIP8148:EIP8205:EIP8531]*

```python
def get_execution_requests(execution_requests_list: Sequence[bytes]) -> ExecutionRequests:
    deposits = DepositRequests()
    withdrawals = WithdrawalRequests()
    consolidations = ConsolidationRequests()
    builder_deposits = BuilderDepositRequests()
    builder_exits = BuilderExitRequests()
    validator_pq_registrations = ValidatorPQRegistrationRequests()
    builder_pq_registrations = BuilderPQRegistrationRequests()
    # [New in Izar:EIP8205]
    validator_preregistrations = ValidatorPreregistrationRequests()
    # [New in Izar:EIP8205]
    builder_preregistrations = BuilderPreregistrationRequests()
    # [New in Izar:EIP8531]
    voluntary_exits = VoluntaryExitRequests()
    # [New in Izar:EIP8148]
    sweep_thresholds = SweepThresholdRequests()

    request_types = [
        DEPOSIT_REQUEST_TYPE,
        WITHDRAWAL_REQUEST_TYPE,
        CONSOLIDATION_REQUEST_TYPE,
        BUILDER_DEPOSIT_REQUEST_TYPE,
        BUILDER_EXIT_REQUEST_TYPE,
        VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
        BUILDER_PQ_REGISTRATION_REQUEST_TYPE,
        # [New in Izar:EIP8205]
        VALIDATOR_PREREGISTRATION_REQUEST_TYPE,
        # [New in Izar:EIP8205]
        BUILDER_PREREGISTRATION_REQUEST_TYPE,
        # [New in Izar:EIP8531]
        VOLUNTARY_EXIT_REQUEST_TYPE,
        # [New in Izar:EIP8148]
        SWEEP_THRESHOLD_REQUEST_TYPE,
    ]

    prev_request_type = None
    for request in execution_requests_list:
        request_type, request_data = request[0:1], request[1:]

        # Check that the request type is valid
        assert request_type in request_types
        # Check that the request data is not empty
        assert len(request_data) != 0
        # Check that requests are in strictly ascending order
        # Each successive type must be greater than the last with no duplicates
        assert prev_request_type is None or prev_request_type < request_type
        prev_request_type = request_type

        if request_type == DEPOSIT_REQUEST_TYPE:
            deposits = ssz_deserialize(DepositRequests, request_data)
        elif request_type == WITHDRAWAL_REQUEST_TYPE:
            withdrawals = ssz_deserialize(WithdrawalRequests, request_data)
        elif request_type == CONSOLIDATION_REQUEST_TYPE:
            consolidations = ssz_deserialize(ConsolidationRequests, request_data)
        elif request_type == BUILDER_DEPOSIT_REQUEST_TYPE:
            builder_deposits = ssz_deserialize(BuilderDepositRequests, request_data)
        elif request_type == BUILDER_EXIT_REQUEST_TYPE:
            builder_exits = ssz_deserialize(BuilderExitRequests, request_data)
        elif request_type == VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE:
            validator_pq_registrations = ssz_deserialize(
                ValidatorPQRegistrationRequests, request_data
            )
        elif request_type == BUILDER_PQ_REGISTRATION_REQUEST_TYPE:
            builder_pq_registrations = ssz_deserialize(BuilderPQRegistrationRequests, request_data)
        # [New in Izar:EIP8205]
        elif request_type == VALIDATOR_PREREGISTRATION_REQUEST_TYPE:
            validator_preregistrations = ssz_deserialize(
                ValidatorPreregistrationRequests, request_data
            )
        # [New in Izar:EIP8205]
        elif request_type == BUILDER_PREREGISTRATION_REQUEST_TYPE:
            builder_preregistrations = ssz_deserialize(BuilderPreregistrationRequests, request_data)
        # [New in Izar:EIP8531]
        elif request_type == VOLUNTARY_EXIT_REQUEST_TYPE:
            voluntary_exits = ssz_deserialize(VoluntaryExitRequests, request_data)
        # [New in Izar:EIP8148]
        elif request_type == SWEEP_THRESHOLD_REQUEST_TYPE:
            sweep_thresholds = ssz_deserialize(SweepThresholdRequests, request_data)

    return ExecutionRequests(
        deposits=deposits,
        withdrawals=withdrawals,
        consolidations=consolidations,
        builder_deposits=builder_deposits,
        builder_exits=builder_exits,
        validator_pq_registrations=validator_pq_registrations,
        builder_pq_registrations=builder_pq_registrations,
        # [New in Izar:EIP8205]
        validator_preregistrations=validator_preregistrations,
        # [New in Izar:EIP8205]
        builder_preregistrations=builder_preregistrations,
        # [New in Izar:EIP8531]
        voluntary_exits=voluntary_exits,
        # [New in Izar:EIP8148]
        sweep_thresholds=sweep_thresholds,
    )
```

<details>
<summary>Diff from Heze</summary>

```diff
 def get_execution_requests(execution_requests_list: Sequence[bytes]) -> ExecutionRequests:
     deposits = DepositRequests()
     withdrawals = WithdrawalRequests()
     consolidations = ConsolidationRequests()
     builder_deposits = BuilderDepositRequests()
     builder_exits = BuilderExitRequests()
     validator_pq_registrations = ValidatorPQRegistrationRequests()
     builder_pq_registrations = BuilderPQRegistrationRequests()
+    validator_preregistrations = ValidatorPreregistrationRequests()
+    builder_preregistrations = BuilderPreregistrationRequests()
+    voluntary_exits = VoluntaryExitRequests()
+    sweep_thresholds = SweepThresholdRequests()

     request_types = [
         DEPOSIT_REQUEST_TYPE,
         WITHDRAWAL_REQUEST_TYPE,
         CONSOLIDATION_REQUEST_TYPE,
         BUILDER_DEPOSIT_REQUEST_TYPE,
         BUILDER_EXIT_REQUEST_TYPE,
         VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
         BUILDER_PQ_REGISTRATION_REQUEST_TYPE,
+        VALIDATOR_PREREGISTRATION_REQUEST_TYPE,
+        BUILDER_PREREGISTRATION_REQUEST_TYPE,
+        VOLUNTARY_EXIT_REQUEST_TYPE,
+        SWEEP_THRESHOLD_REQUEST_TYPE,
     ]

     prev_request_type = None
     for request in execution_requests_list:
         request_type, request_data = request[0:1], request[1:]

         assert request_type in request_types
         assert len(request_data) != 0
         assert prev_request_type is None or prev_request_type < request_type
         prev_request_type = request_type

         if request_type == DEPOSIT_REQUEST_TYPE:
             deposits = ssz_deserialize(DepositRequests, request_data)
         elif request_type == WITHDRAWAL_REQUEST_TYPE:
             withdrawals = ssz_deserialize(WithdrawalRequests, request_data)
         elif request_type == CONSOLIDATION_REQUEST_TYPE:
             consolidations = ssz_deserialize(ConsolidationRequests, request_data)
         elif request_type == BUILDER_DEPOSIT_REQUEST_TYPE:
             builder_deposits = ssz_deserialize(BuilderDepositRequests, request_data)
         elif request_type == BUILDER_EXIT_REQUEST_TYPE:
             builder_exits = ssz_deserialize(BuilderExitRequests, request_data)
         elif request_type == VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE:
             validator_pq_registrations = ssz_deserialize(
                 ValidatorPQRegistrationRequests, request_data
             )
         elif request_type == BUILDER_PQ_REGISTRATION_REQUEST_TYPE:
             builder_pq_registrations = ssz_deserialize(BuilderPQRegistrationRequests, request_data)
+        elif request_type == VALIDATOR_PREREGISTRATION_REQUEST_TYPE:
+            validator_preregistrations = ssz_deserialize(
+                ValidatorPreregistrationRequests, request_data
+            )
+        elif request_type == BUILDER_PREREGISTRATION_REQUEST_TYPE:
+            builder_preregistrations = ssz_deserialize(BuilderPreregistrationRequests, request_data)
+        elif request_type == VOLUNTARY_EXIT_REQUEST_TYPE:
+            voluntary_exits = ssz_deserialize(VoluntaryExitRequests, request_data)
+        elif request_type == SWEEP_THRESHOLD_REQUEST_TYPE:
+            sweep_thresholds = ssz_deserialize(SweepThresholdRequests, request_data)

     return ExecutionRequests(
         deposits=deposits,
         withdrawals=withdrawals,
         consolidations=consolidations,
         builder_deposits=builder_deposits,
         builder_exits=builder_exits,
         validator_pq_registrations=validator_pq_registrations,
         builder_pq_registrations=builder_pq_registrations,
+        validator_preregistrations=validator_preregistrations,
+        builder_preregistrations=builder_preregistrations,
+        voluntary_exits=voluntary_exits,
+        sweep_thresholds=sweep_thresholds,
     )
```

</details>

#### Packaging into a `SignedBeaconBlock`

##### State root

*[Modified in Izar:EIP8530]*

```python
def compute_new_state_root(state: BeaconState, block: BeaconBlock) -> Root:
    temp_state: BeaconState = state.copy()
    # [Modified in Izar:EIP8530]
    signed_block = SignedBeaconBlock(message=block, signature=XMSSSignature())
    state_transition(temp_state, signed_block, validate_result=False)
    return hash_tree_root(temp_state)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def compute_new_state_root(state: BeaconState, block: BeaconBlock) -> Root:
     temp_state: BeaconState = state.copy()
-    signed_block = SignedBeaconBlock(message=block, signature=BLSSignature())
+    signed_block = SignedBeaconBlock(message=block, signature=XMSSSignature())
     state_transition(temp_state, signed_block, validate_result=False)
     return hash_tree_root(temp_state)
```

</details>

##### Signature

*[Modified in Izar:EIP8530]*

`signed_block = SignedBeaconBlock(message=block, signature=block_signature)`,
where `block_signature` is obtained from:

```python
def get_block_signature(
    state: BeaconState,
    block: BeaconBlock,
    # [Modified in Izar:EIP8530]
    privkey: Bytes32,
    # [New in Izar:EIP8530]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(block.slot))
    signing_root = compute_signing_root(block, domain)
    # [Modified in Izar:EIP8530]
    return xmss_sign(privkey, leaf_index, signing_root)
```

<details>
<summary>Diff from Phase0</summary>

```diff
-def get_block_signature(state: BeaconState, block: BeaconBlock, privkey: int) -> BLSSignature:
+def get_block_signature(
+    state: BeaconState,
+    block: BeaconBlock,
+    privkey: Bytes32,
+    leaf_index: Uint64,
+) -> XMSSSignature:
     domain = get_domain(state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(block.slot))
     signing_root = compute_signing_root(block, domain)
-    return bls.Sign(privkey, signing_root)
+    return xmss_sign(privkey, leaf_index, signing_root)
```

</details>

### Attesting

#### Construct attestation

##### Signature

*[Modified in Izar:EIP8530]*

An attestation carries no signature. The validator broadcasts it as a
`SingleAttestation`, whose `signature` is obtained from:

```python
def get_attestation_signature(
    state: BeaconState,
    attestation_data: AttestationData,
    # [Modified in Izar:EIP8530]
    privkey: Bytes32,
    # [New in Izar:EIP8530]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, attestation_data.target.epoch)
    signing_root = compute_signing_root(attestation_data, domain)
    # [Modified in Izar:EIP8530]
    return xmss_sign(privkey, leaf_index, signing_root)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def get_attestation_signature(
-    state: BeaconState, attestation_data: AttestationData, privkey: int
-) -> BLSSignature:
+    state: BeaconState,
+    attestation_data: AttestationData,
+    privkey: Bytes32,
+    leaf_index: Uint64,
+) -> XMSSSignature:
     domain = get_domain(state, DOMAIN_BEACON_ATTESTER, attestation_data.target.epoch)
     signing_root = compute_signing_root(attestation_data, domain)
-    return bls.Sign(privkey, signing_root)
+    return xmss_sign(privkey, leaf_index, signing_root)
```

</details>

### Attestation aggregation

*[Modified in Izar:EIP8530]*

XMSS signatures cannot be aggregated like BLS signatures, so a validator is
never selected as an aggregator and does not broadcast a
`SignedAggregateAndProof`.

### Sync committees

*[Modified in Izar:EIP8390]*

Sync committees are removed in Izar, so validators have no sync committee
duties.

### Payload timeliness attestation

#### Constructing the `PayloadAttestationMessage`

*[Modified in Izar:EIP8530]*

```python
def get_payload_attestation_message_signature(
    state: BeaconState,
    attestation: PayloadAttestationMessage,
    # [Modified in Izar:EIP8530]
    privkey: Bytes32,
    # [New in Izar:EIP8530]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(attestation.data.slot))
    signing_root = compute_signing_root(attestation.data, domain)
    # [Modified in Izar:EIP8530]
    return xmss_sign(privkey, leaf_index, signing_root)
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def get_payload_attestation_message_signature(
-    state: BeaconState, attestation: PayloadAttestationMessage, privkey: int
-) -> BLSSignature:
+    state: BeaconState,
+    attestation: PayloadAttestationMessage,
+    privkey: Bytes32,
+    leaf_index: Uint64,
+) -> XMSSSignature:
     domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(attestation.data.slot))
     signing_root = compute_signing_root(attestation.data, domain)
-    return bls.Sign(privkey, signing_root)
+    return xmss_sign(privkey, leaf_index, signing_root)
```

</details>

## Protection best practices

*[Modified in Izar:EIP8530]*

An XMSS key MUST NOT sign two different messages at the same leaf, because that
exposes the leaf and lets others forge signatures at it. A validator client
SHOULD therefore sign each message at a new leaf, for example one from
`get_next_xmss_leaf_index`, and record that the leaf is used before releasing
the signature. Like the slashing protection database, this record must survive
restarts and move with the key. It covers every message the key signs, including
its preregistration, which is signed before the validator exists.
