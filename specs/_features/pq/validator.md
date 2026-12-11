# PQ -- Honest Validator

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Constants](#constants)
  - [Misc](#misc)
- [Becoming a validator](#becoming-a-validator)
  - [Initialization](#initialization)
    - [VRF tree](#vrf-tree)
      - [New `compute_vrf_secret`](#new-compute_vrf_secret)
      - [New `compute_vrf_node`](#new-compute_vrf_node)
      - [New `compute_vrf_root`](#new-compute_vrf_root)
      - [New `compute_vrf_proof`](#new-compute_vrf_proof)
    - [XMSS public key](#xmss-public-key)
- [Validator assignments](#validator-assignments)
- [Depositing after the upgrade](#depositing-after-the-upgrade)
- [Beacon chain responsibilities](#beacon-chain-responsibilities)
  - [Block and sidecar proposal](#block-and-sidecar-proposal)
    - [Broadcasting `SignedProposerPreferences`](#broadcasting-signedproposerpreferences)
    - [Constructing the `BeaconBlockBody`](#constructing-the-beaconblockbody)
      - [Randao reveal](#randao-reveal)
      - [Attestations](#attestations)
      - [Attester slashings](#attester-slashings)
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
    - [Attestation subnet](#attestation-subnet)
      - [Modified `compute_subnet_for_attestation`](#modified-compute_subnet_for_attestation)
  - [Attestation aggregation](#attestation-aggregation)
  - [Sync committees](#sync-committees)
  - [Payload timeliness attestation](#payload-timeliness-attestation)
    - [Constructing the `PayloadAttestationMessage`](#constructing-the-payloadattestationmessage)
- [Protection best practices](#protection-best-practices)

<!-- mdformat-toc end -->

## Introduction

This document represents the changes to be made in the code of an "honest
validator" to implement PQ.

A validator signs with the XMSS key in its validator record and reveals the VRF
proofs of its VRF root. There is no aggregation and there are no sync
committees, so a validator has no aggregation or sync committee duties.

## Constants

### Misc

*[New in PQ:EIP8530]*

| Name                    | Value                     |
| ----------------------- | ------------------------- |
| `VRF_SECRET_DOMAIN`     | `b"VRF_SECRET"`           |
| `VRF_SECRET_BATCH_SIZE` | `Uint64(2**10)` (= 1,024) |

## Becoming a validator

### Initialization

#### VRF tree

*[New in PQ:EIP8530]*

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

*[New in PQ:EIP8530]*

```python
def compute_vrf_secret(vrf_seed: Bytes32, index: Uint64) -> Bytes36:
    """
    Return the secret for ``index`` of the VRF tree derived from ``vrf_seed``.
    """
    batch = index // VRF_SECRET_BATCH_SIZE
    offset = 36 * (index % VRF_SECRET_BATCH_SIZE)
    data = VRF_SECRET_DOMAIN + vrf_seed + uint_to_bytes(batch)
    secrets = shake256_hash(data).digest(offset + 36)
    return Bytes36(secrets[offset:])
```

##### New `compute_vrf_node`

*[New in PQ:EIP8530]*

```python
def compute_vrf_node(vrf_seed: Bytes32, height: Uint64, index: Uint64) -> Bytes36:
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

*[New in PQ:EIP8530]*

```python
def compute_vrf_root(vrf_seed: Bytes32) -> VRFRoot:
    """
    Return the root of the VRF tree derived from ``vrf_seed``.
    """
    return VRFRoot(compute_vrf_node(vrf_seed, VRF_TREE_DEPTH, Uint64(0)))
```

##### New `compute_vrf_proof`

*[New in PQ:EIP8530]*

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

*[New in PQ:EIP8530]*

A validator's XMSS private key, `privkey`, is a 32-byte seed from which its
leanXMSS key is derived. It must be securely generated along with the resultant
XMSS public key. This `privkey` must be "hot", that is, constantly available to
sign data throughout the lifetime of the validator.

## Validator assignments

The upgrade empties the attesting set of the epoch before it and changes that of
the upgrade epoch and the next, after their seeds are fixed. A validator
computes its attestation and proposer duties for the upgrade epoch and the next
from the upgraded state, not from a Heze state. A client drops every shuffling,
committee and proposer lookahead it computed for any of these epochs before the
upgrade, whatever key it cached them under, such as the seed, the epoch and
decision root, or a cache carried through the upgrade, and computes them again
from the upgraded state. After the upgrade, no attestation whose target is
before the upgrade epoch is included in a block. The PTC window is carried over.

The upgrade draws the proposers of the upgrade epoch again, from the validators
registered at its start, so a validator learns whether it proposes in that epoch
only near the end of the epoch before, by processing its head state through the
upgrade with `upgrade_to_pq`, and again if that head changes.

A validator attests in an epoch only if it is in that epoch's attesting set,
`get_attesting_set(state, epoch)`, in its core or its orbit. The set of the next
epoch is in the state from the start of the current one, so a validator finds
its committee assignment an epoch ahead, as before. A registered validator
outside the core is drawn into the orbit from time to time with no action of its
own, so its client should keep running and propose in the slots that
`state.proposer_lookahead` gives it. It can be slashed for what it signs, as an
attesting validator can.

## Depositing after the upgrade

*[New in PQ]*

A new validator deposits to the deposit contract with `XMSS_DEPOSIT_PREFIX`
followed by its XMSS public key as the public key, and its VRF root as the first
36 bytes of the signature, followed by 60 zero bytes. A deposit whose key a
validator already holds tops up that validator; any other creates a validator
with that key, whatever the amount, which is activated as before the upgrade,
once it holds `MIN_ACTIVATION_BALANCE`, and becomes a candidate of the attesting
set. Execution layer requests name the validator the same way, by
`XMSS_DEPOSIT_PREFIX` followed by its XMSS public key. Its withdrawal
credentials must have the `0x01` or `0x02` prefix, since a deposit with `0x00`
credentials for a new validator is dropped. The deposit is not signed, so
another deposit with the same public key that is applied first creates the
validator with its own withdrawal credentials. A depositor should preregister
its key, or otherwise send its deposit privately, so that it is not copied
first.

To protect its deposit, a new validator can first preregister, binding its XMSS
public key to its withdrawal credentials and VRF root. It signs the binding at
leaf 2 and submits it with the signature to the system contract, which verifies
the signature and emits a `ValidatorPreregistrationRequest` without it. The
validator waits until its binding is in `state.validator_preregistrations`, then
submits its deposit before the binding's `expiry_epoch`. Until then, a deposit
for the key is discarded unless its withdrawal credentials and VRF root match
the binding. If the binding is not stored, a validator may already hold the key,
or it may be in a deposit, so the validator generates a new key and preregisters
that one instead. Anyone can resubmit an expired binding, so a validator that
wants different credentials or VRF root uses a new key.

## Beacon chain responsibilities

All validator responsibilities remain unchanged other than those noted below.

### Block and sidecar proposal

#### Broadcasting `SignedProposerPreferences`

*[Modified in PQ:EIP8530]*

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
    # [Modified in PQ]
    privkey: Bytes32,
    # [New in PQ]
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
    # [Modified in PQ]
    signature = xmss_sign(privkey, leaf_index, signing_root)
    return SignedProposerPreferences(message=preferences, signature=signature)
```

#### Constructing the `BeaconBlockBody`

##### Randao reveal

*[Modified in PQ:EIP8530]*

Set `block.body.randao_reveal` to `compute_vrf_proof(vrf_seed, block.slot)`, the
proposer's VRF proof for `block.slot`.

##### Attestations

*[Modified in PQ:EIP8530]*

Attestations are not aggregated on the network. The proposer builds the block's
attestations from the `SingleAttestation`s it received on the attestation
subnets, one `Attestation` for each `AttestationData`, with a bit for each
attester in committee order and their signatures in the order of their indices.
It passes the single attestations that are valid for inclusion in the block, in
order of priority, to `compute_block_attestations`, which keeps the first single
attestation of each attester for each data, skips one whose committee index is
out of range, whose attester is not in its committee, or whose signature does
not verify in the block's pre-state, and stops at the per-block limits. Gossip
checked each signature against another state, which another branch can give
other committees or public keys. A node that verified the same signature for the
same public key and signing root need not verify it again.

```python
def compute_block_attestations(
    state: BeaconState,
    single_attestations: Sequence[SingleAttestation],
) -> Sequence[Attestation]:
    """
    Return the attestations that ``single_attestations`` make up, in order of
    the first single attestation with each data.
    """
    groups: dict[Root, dict[ValidatorIndex, SingleAttestation]] = {}
    signature_count = 0
    for single_attestation in single_attestations:
        if signature_count == MAX_ATTESTATION_SIGNATURES_PER_BLOCK:
            break
        data = single_attestation.data
        committee_index = single_attestation.committee_index
        attester_index = single_attestation.attester_index
        # Skip an attester that is not in its committee in ``state``, or whose
        # signature does not verify against its public key in ``state``, as
        # when its attestation was checked against another branch
        if committee_index >= get_committee_count_per_slot(state, compute_epoch_at_slot(data.slot)):
            continue
        if attester_index not in get_beacon_committee(state, data.slot, committee_index):
            continue
        domain = get_domain(state, DOMAIN_BEACON_ATTESTER, data.target.epoch)
        if not xmss_verify(
            state.validators[attester_index].pubkey,
            compute_signing_root(data, domain),
            single_attestation.signature,
        ):
            continue
        data_root = hash_tree_root(data)
        if data_root not in groups:
            if len(groups) == MAX_ATTESTATIONS_PQ:
                continue
            groups[data_root] = {}
        group = groups[data_root]
        if attester_index not in group:
            group[attester_index] = single_attestation
            signature_count += 1

    attestations = []
    for group in groups.values():
        data = next(iter(group.values())).data
        committee_indices = sorted({single.committee_index for single in group.values()})
        aggregation_bits = [
            validator_index in group
            for committee_index in committee_indices
            for validator_index in get_beacon_committee(state, data.slot, committee_index)
        ]
        signature = b"".join(bytes(group[index].signature) for index in sorted(group))
        attestations.append(
            Attestation(
                aggregation_bits=AggregationBits(data=aggregation_bits),
                data=data,
                signature=XMSSSignatures(data=signature),
                committee_bits=CommitteeBits(
                    data=[index in committee_indices for index in range(MAX_COMMITTEES_PER_SLOT)]
                ),
            )
        )
    return attestations
```

A block holds at most `MAX_ATTESTATIONS_PQ` attestations, one per data, and
`MAX_ATTESTATION_SIGNATURES_PER_BLOCK` signatures. After missed slots, the
single attestations of several slots wait for one block and can exceed these
limits. A signature costs the same block space whatever it earns, so the
proposer orders the single attestations by the reward they bring:

1. Those of attesters that the chain does not yet credit for the data's target
   epoch with the flags the attestation would earn come first. Others earn
   nothing, and the proposer leaves them out.
2. Among those, the previous slot's come first, since only they earn the head
   flag, then those still timely for the source flag, then the rest, those with
   a target in the previous epoch first, since they all leave the includable
   range at the next epoch boundary.
3. Within a slot, data with more attesters comes first, so the attestation limit
   leaves out the fewest signatures.

##### Attester slashings

*[New in PQ]*

A block carries at most `MAX_ATTESTATION_SIGNATURES_PER_BLOCK` attestation
signatures, counting both indexed attestations of its attester slashing, and the
`attester_slashing` topic rejects a slashing with more. Each attesting index has
a signature of its own, so any subset of the indices that both attestations
share, with their signatures from each attestation, is itself a valid attester
slashing. A validator that builds or includes an attester slashing therefore
keeps in each indexed attestation only the indices that both share, and splits
them into attester slashings of at most
`MAX_ATTESTATION_SIGNATURES_PER_BLOCK // 2` indices each, which later blocks
include one by one.

##### Voluntary exits

*[Modified in PQ:EIP8531]*

The block body no longer has `voluntary_exits`. To exit, a validator signs its
exit at leaf 1 and submits it with the signature to the system contract, which
verifies the signature and emits a `VoluntaryExitRequest` without it. Anyone can
submit a signed exit, not only the validator's withdrawal address.

##### Sync committee

*[Modified in PQ:EIP8530]*

Sync committees are removed, so the block body has no `sync_aggregate`.

##### BLS to execution changes

*[Modified in PQ:EIP8530]*

`BLSToExecutionChange` is removed, so the block body has no
`bls_to_execution_changes`.

##### Payload attestations

*[Modified in PQ:EIP8530]*

The block body has no `payload_attestations`. The payload timeliness committee
still broadcasts its votes, which fork choice uses.

##### Signed execution payload bid

*[Modified in PQ:EIP8530]*

For self-builds, the signature MUST be the empty `XMSSSignature()`, which is all
zero bytes, and the `bid.value` MUST be zero. All other conditions on
`signed_execution_payload_bid` are unchanged.

##### Parent execution requests

*[Modified in PQ:EIP8530]*

When building on a full parent from before the fork,
`store.payloads[head.root].execution_requests` has the Heze `ExecutionRequests`
type. The proposer converts it to the PQ type by copying its request lists and
leaving the preregistration and voluntary exit request lists empty, both for
`parent_execution_requests` and for the call to `apply_parent_execution_payload`
in `prepare_execution_payload`.

##### Execution requests

*[Modified in PQ:EIP8205:EIP8531]*

*Note*: The function `get_execution_requests` is modified to parse validator
preregistration, builder preregistration, and voluntary exit requests.

```python
def get_execution_requests(execution_requests_list: Sequence[bytes]) -> ExecutionRequests:
    deposits = DepositRequests()
    withdrawals = WithdrawalRequests()
    consolidations = ConsolidationRequests()
    builder_deposits = BuilderDepositRequests()
    builder_exits = BuilderExitRequests()
    validator_pq_registrations = ValidatorPQRegistrationRequests()
    builder_pq_registrations = BuilderPQRegistrationRequests()
    # [New in PQ:EIP8205]
    validator_preregistrations = ValidatorPreregistrationRequests()
    # [New in PQ:EIP8205]
    builder_preregistrations = BuilderPreregistrationRequests()
    # [New in PQ]
    voluntary_exits = VoluntaryExitRequests()

    request_types = [
        DEPOSIT_REQUEST_TYPE,
        WITHDRAWAL_REQUEST_TYPE,
        CONSOLIDATION_REQUEST_TYPE,
        BUILDER_DEPOSIT_REQUEST_TYPE,
        BUILDER_EXIT_REQUEST_TYPE,
        VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
        BUILDER_PQ_REGISTRATION_REQUEST_TYPE,
        # [New in PQ:EIP8205]
        VALIDATOR_PREREGISTRATION_REQUEST_TYPE,
        # [New in PQ:EIP8205]
        BUILDER_PREREGISTRATION_REQUEST_TYPE,
        # [New in PQ]
        VOLUNTARY_EXIT_REQUEST_TYPE,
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
        # [New in PQ:EIP8205]
        elif request_type == VALIDATOR_PREREGISTRATION_REQUEST_TYPE:
            validator_preregistrations = ssz_deserialize(
                ValidatorPreregistrationRequests, request_data
            )
        # [New in PQ:EIP8205]
        elif request_type == BUILDER_PREREGISTRATION_REQUEST_TYPE:
            builder_preregistrations = ssz_deserialize(BuilderPreregistrationRequests, request_data)
        # [New in PQ]
        elif request_type == VOLUNTARY_EXIT_REQUEST_TYPE:
            voluntary_exits = ssz_deserialize(VoluntaryExitRequests, request_data)

    return ExecutionRequests(
        deposits=deposits,
        withdrawals=withdrawals,
        consolidations=consolidations,
        builder_deposits=builder_deposits,
        builder_exits=builder_exits,
        validator_pq_registrations=validator_pq_registrations,
        builder_pq_registrations=builder_pq_registrations,
        # [New in PQ:EIP8205]
        validator_preregistrations=validator_preregistrations,
        # [New in PQ:EIP8205]
        builder_preregistrations=builder_preregistrations,
        # [New in PQ]
        voluntary_exits=voluntary_exits,
    )
```

#### Packaging into a `SignedBeaconBlock`

##### State root

*[Modified in PQ:EIP8530]*

```python
def compute_new_state_root(state: BeaconState, block: BeaconBlock) -> Root:
    temp_state: BeaconState = state.copy()
    # [Modified in PQ]
    signed_block = SignedBeaconBlock(message=block, signature=XMSSSignature())
    state_transition(temp_state, signed_block, validate_result=False)
    return hash_tree_root(temp_state)
```

##### Signature

*[Modified in PQ:EIP8530]*

`signed_block = SignedBeaconBlock(message=block, signature=block_signature)`,
where `block_signature` is obtained from:

```python
def get_block_signature(
    state: BeaconState,
    block: BeaconBlock,
    # [Modified in PQ]
    privkey: Bytes32,
    # [New in PQ]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_BEACON_PROPOSER, compute_epoch_at_slot(block.slot))
    signing_root = compute_signing_root(block, domain)
    # [Modified in PQ]
    return xmss_sign(privkey, leaf_index, signing_root)
```

### Attesting

#### Construct attestation

##### Signature

*[Modified in PQ:EIP8530]*

The validator broadcasts its attestation as a `SingleAttestation`, whose
`signature` is obtained from:

```python
def get_attestation_signature(
    state: BeaconState,
    attestation_data: AttestationData,
    # [Modified in PQ]
    privkey: Bytes32,
    # [New in PQ]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, attestation_data.target.epoch)
    signing_root = compute_signing_root(attestation_data, domain)
    # [Modified in PQ]
    return xmss_sign(privkey, leaf_index, signing_root)
```

#### Attestation subnet

##### Modified `compute_subnet_for_attestation`

*[Modified in PQ:EIP8530]*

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

    # [Modified in PQ]
    return SubnetID((committees_since_epoch_start + committee_index) % ATTESTATION_SUBNET_COUNT_PQ)
```

### Attestation aggregation

*[Modified in PQ]*

Attestations are not aggregated. A validator is never an aggregator, and sends
no `SignedAggregateAndProof`.

### Sync committees

*[Modified in PQ:EIP8530]*

Sync committees are removed, so a validator has no sync committee duties.

### Payload timeliness attestation

#### Constructing the `PayloadAttestationMessage`

*[Modified in PQ:EIP8530]*

```python
def get_payload_attestation_message_signature(
    state: BeaconState,
    attestation: PayloadAttestationMessage,
    # [Modified in PQ]
    privkey: Bytes32,
    # [New in PQ]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_PTC_ATTESTER, compute_epoch_at_slot(attestation.data.slot))
    signing_root = compute_signing_root(attestation.data, domain)
    # [Modified in PQ]
    return xmss_sign(privkey, leaf_index, signing_root)
```

## Protection best practices

*[Modified in PQ:EIP8530]*

An XMSS key MUST NOT sign two different messages at the same leaf, because that
exposes the leaf and lets others forge signatures at it. A validator client
SHOULD therefore sign each message at a new leaf, and record that the leaf is
used before releasing the signature. Like the slashing protection database, this
record must survive restarts and move with the key. It covers every message the
key signs, including its preregistration and its voluntary exit.

A key MUST NOT be used both as a validator's and as a builder's. Their signers
keep separate leaf records, so they would sign at the same leaves. As in
EIP-8530, the beacon chain does not check this across validators and builders.

The leaves below `XMSS_RESERVED_LEAVES` are reserved for the messages that
system contracts verify, each at a fixed leaf, so that a signer does not need to
track them:

- Leaf 0: the proof of possession of the key's EIP-8483 registration, which is
  public, so leaf 0 is never used for anything else.
- Leaf 1: the voluntary exit. After the upgrade a key belongs to one validator,
  which exits once.
- Leaf 2: the preregistration, which binds a key that has no registration.

A signed exit or preregistration that is submitted again MUST be the same bytes,
since a new signature of the same message can differ. Every message that the
beacon chain verifies MUST use a leaf at or above `XMSS_RESERVED_LEAVES`, since
no signature at a reserved leaf is accepted there.
