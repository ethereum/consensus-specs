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
- [Validator assignments](#validator-assignments)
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
    - [Broadcast attestation](#broadcast-attestation)
      - [Modified `compute_subnet_for_attestation`](#modified-compute_subnet_for_attestation)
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

## Validator assignments

A validator attests in an epoch only if it is in that epoch's attesting set,
`get_attesting_set(state, epoch)`, in its core or its orbit. The attesting set
of the next epoch is in the state from the start of the current one. A validator
outside the attesting set still proposes in the slots that
`state.proposer_lookahead` gives it.

The upgrade empties the attesting set of the epoch before it, and changes the
attesting sets and proposers of the upgrade epoch and the next after their seeds
are fixed. A client computes the shufflings, committees and stake totals of
these three epochs, and the proposer lookahead, from the upgraded state, see
`upgrade_to_izar`, and reads their payload timeliness committees from its
`ptc_window`. The upgrade draws those of the upgrade epoch and the next again
from the upgraded state. A client never reuses any of these computed from a
state before the upgrade, including caches keyed only by the seed and caches
carried through the upgrade. After the upgrade, no attestation whose target is
before the upgrade epoch is included in a block.

The upgrade draws the proposers of the upgrade epoch again, so a validator
learns whether it proposes in that epoch only near the end of the epoch before,
by processing its head state through `upgrade_to_izar`, and checks again if that
head changes. A validator outside the core keeps its client running, since it is
drawn into the orbit and gets proposer slots without acting.

## Beacon chain responsibilities

All validator responsibilities remain unchanged other than those noted below.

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

*[Modified in Izar:EIP8558:EIP8560]*

Attester slashings are enabled again, so proposers MAY include them in blocks.

Each attesting index of an attester slashing carries its own signature, so any
subset of the indices that both attestations share is itself a valid attester
slashing. A validator that builds or includes an attester slashing keeps only
the shared indices, and splits them into attester slashings of at most
`MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK // 2` indices each.

The proposer includes attester slashings first, up to
`MAX_ATTESTER_SLASHINGS_IZAR` of them with at most
`MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` signatures in all, and the
attestations get the signatures left, see `compute_block_attestations`.

##### Attestations

*[Modified in Izar:EIP8530:EIP8558]*

Attestations are not aggregated on the network. The proposer builds the block's
attestations with `compute_block_attestations`, from the `SingleAttestation`s it
received that are valid for inclusion in the block, in order of priority, within
the signatures the block's attester slashings leave. A node that already
verified the same signature bytes for the same public key and signing root need
not verify them again. XMSS signatures are not unique, so the bytes must match,
not only the key and the message.

```python
def is_valid_single_attestation_for_block(
    state: BeaconState,
    single_attestation: SingleAttestation,
) -> bool:
    """
    Check that the attester of ``single_attestation`` is in its committee in
    ``state``, and that its signature verifies against its public key in
    ``state``.
    """
    data = single_attestation.data
    committee_index = single_attestation.committee_index
    attester_index = single_attestation.attester_index
    if committee_index >= get_committee_count_per_slot(state, compute_epoch_at_slot(data.slot)):
        return False
    if attester_index not in get_beacon_committee(state, data.slot, committee_index):
        return False
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, data.target.epoch)
    return xmss_verify(
        state.validators[attester_index].pubkey,
        compute_signing_root(data, domain),
        single_attestation.signature,
    )
```

```python
def group_single_attestations(
    state: BeaconState,
    single_attestations: Sequence[SingleAttestation],
    signature_budget: Uint64,
) -> Sequence[Sequence[SingleAttestation]]:
    """
    Return the valid ``single_attestations`` grouped by data, in order of the
    first single attestation with each data, keeping the first single
    attestation of each attester for each data, within ``signature_budget``
    signatures, ``MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK`` of them of the
    orbit, and ``MAX_ATTESTATIONS_IZAR`` attestations.
    """
    data_roots: list[Root] = []
    groups: list[list[SingleAttestation]] = []
    signature_count = 0
    orbit_signature_count = 0
    for single_attestation in single_attestations:
        if signature_count == signature_budget:
            break
        if not is_valid_single_attestation_for_block(state, single_attestation):
            continue
        epoch = compute_epoch_at_slot(single_attestation.data.slot)
        is_orbit = single_attestation.attester_index in get_attesting_set(state, epoch).orbit
        if is_orbit and orbit_signature_count == MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK:
            continue
        data_root = hash_tree_root(single_attestation.data)
        if data_root not in data_roots:
            if len(groups) == MAX_ATTESTATIONS_IZAR:
                continue
            data_roots.append(data_root)
            groups.append([])
        group = groups[data_roots.index(data_root)]
        attester_indices = [single.attester_index for single in group]
        if single_attestation.attester_index not in attester_indices:
            group.append(single_attestation)
            signature_count += 1
            if is_orbit:
                orbit_signature_count += 1
    return groups
```

```python
def compute_attestation_from_group(
    state: BeaconState,
    group: Sequence[SingleAttestation],
) -> Attestation:
    """
    Return the attestation that ``group``, single attestations with the same
    data from distinct attesters, makes up.
    """
    data = group[0].data
    committee_indices = sorted({single.committee_index for single in group})
    attester_indices = [single.attester_index for single in group]

    aggregation_bits = []
    for committee_index in committee_indices:
        for validator_index in get_beacon_committee(state, data.slot, committee_index):
            aggregation_bits.append(validator_index in attester_indices)

    signature = [
        single.signature for single in sorted(group, key=lambda single: single.attester_index)
    ]

    return Attestation(
        aggregation_bits=AggregationBits(data=aggregation_bits),
        data=data,
        signature=XMSSSignatures(data=signature),
        committee_bits=CommitteeBits(
            data=[index in committee_indices for index in range(MAX_COMMITTEES_PER_SLOT)]
        ),
    )
```

```python
def compute_block_attestations(
    state: BeaconState,
    single_attestations: Sequence[SingleAttestation],
    attester_slashings: Sequence[AttesterSlashing],
) -> Sequence[Attestation]:
    """
    Return the attestations that ``single_attestations`` make up, in order of
    the first single attestation with each data, within the signatures that
    ``attester_slashings``, the block's attester slashings, leave.
    """
    slashing_signature_count = sum(
        len(attester_slashing.attestation_1.attesting_indices)
        + len(attester_slashing.attestation_2.attesting_indices)
        for attester_slashing in attester_slashings
    )
    signature_budget = MAX_ATTESTATION_SIGNATURES_PER_BLOCK - slashing_signature_count
    attestations = []
    for group in group_single_attestations(state, single_attestations, signature_budget):
        attestations.append(compute_attestation_from_group(state, group))
    return attestations
```

A block holds at most `MAX_ATTESTATIONS_IZAR` attestations, one per data, and
`MAX_ATTESTATION_SIGNATURES_PER_BLOCK` signatures, counting those of its
attester slashings, of which at most
`MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK` are attestation signatures of the
orbit. After missed slots, the single attestations of several slots wait for one
block and can exceed these limits, so the proposer orders the single
attestations by the reward they bring:

1. Only those that would earn their attester a flag it does not yet have for the
   data's target epoch are included.
2. Among those, the previous slot's come first, then those still timely for the
   source flag, then the rest, those with a target in the previous epoch first.
3. Within a slot, data with more attesters comes first.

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

The validator broadcasts its attestation as a `SingleAttestation`, whose
`signature` is obtained from:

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

#### Broadcast attestation

##### Modified `compute_subnet_for_attestation`

*[Modified in Izar:EIP8558]*

*Note*: With one subnet, every attestation goes to subnet 0.

```python
def compute_subnet_for_attestation(
    committees_per_slot: Uint64,
    slot: Slot,
    committee_index: CommitteeIndex,
) -> SubnetID:
    """
    Compute the correct subnet for an attestation.
    """
    slots_since_epoch_start = Uint64(slot % SLOTS_PER_EPOCH)
    committees_since_epoch_start = committees_per_slot * slots_since_epoch_start

    # [Modified in Izar:EIP8558]
    return SubnetID(
        (committees_since_epoch_start + committee_index) % ATTESTATION_SUBNET_COUNT_IZAR
    )
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def compute_subnet_for_attestation(
     committees_per_slot: Uint64,
     slot: Slot,
     committee_index: CommitteeIndex,
 ) -> SubnetID:
     """
     Compute the correct subnet for an attestation.
     """
     slots_since_epoch_start = Uint64(slot % SLOTS_PER_EPOCH)
     committees_since_epoch_start = committees_per_slot * slots_since_epoch_start

-    return SubnetID((committees_since_epoch_start + committee_index) % ATTESTATION_SUBNET_COUNT)
+    return SubnetID(
+        (committees_since_epoch_start + committee_index) % ATTESTATION_SUBNET_COUNT_IZAR
+    )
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
