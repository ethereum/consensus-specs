# PQ -- Honest Validator

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Validator assignments](#validator-assignments)
- [Beacon chain responsibilities](#beacon-chain-responsibilities)
  - [Block and sidecar proposal](#block-and-sidecar-proposal)
    - [Constructing the `BeaconBlockBody`](#constructing-the-beaconblockbody)
      - [Attestations](#attestations)
      - [Attester slashings](#attester-slashings)
  - [Attesting](#attesting)
    - [Broadcast attestation](#broadcast-attestation)
      - [Modified `compute_subnet_for_attestation`](#modified-compute_subnet_for_attestation)

<!-- mdformat-toc end -->

## Introduction

This document represents the changes to be made in the code of an "honest
validator" to implement PQ.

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
`upgrade_to_pq`, and reads their payload timeliness committees from its
`ptc_window`. The upgrade draws those of the upgrade epoch and the next again
from the upgraded state. A client never reuses any of these computed from a
state before the upgrade, including caches keyed only by the seed and caches
carried through the upgrade. After the upgrade, no attestation whose target is
before the upgrade epoch is included in a block.

The upgrade draws the proposers of the upgrade epoch again, so a validator
learns whether it proposes in that epoch only near the end of the epoch before,
by processing its head state through `upgrade_to_pq`, and checks again if that
head changes. A validator outside the core keeps its client running, since it is
drawn into the orbit and gets proposer slots without acting.

## Beacon chain responsibilities

All validator responsibilities remain unchanged other than those noted below.

### Block and sidecar proposal

#### Constructing the `BeaconBlockBody`

##### Attestations

*[Modified in PQ:EIP8558]*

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
        get_validator_signing_pubkey(state, attester_index, data.target.epoch),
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
    orbit, and ``MAX_ATTESTATIONS_PQ`` attestations.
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
            if len(groups) == MAX_ATTESTATIONS_PQ:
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

A block holds at most `MAX_ATTESTATIONS_PQ` attestations, one per data, and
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

##### Attester slashings

*[New in PQ:EIP8558]*

Each attesting index of an attester slashing carries its own signature, so any
subset of the indices that both attestations share is itself a valid attester
slashing. A validator that builds or includes an attester slashing keeps only
the shared indices, and splits them into attester slashings of at most
`MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK // 2` indices each.

The proposer includes attester slashings first, up to
`MAX_ATTESTER_SLASHINGS_PQ` of them with at most
`MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK` signatures in all, and the
attestations get the signatures left, see `compute_block_attestations`.

### Attesting

#### Broadcast attestation

##### Modified `compute_subnet_for_attestation`

*[Modified in PQ:EIP8558]*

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

    # [Modified in PQ:EIP8558]
    return SubnetID((committees_since_epoch_start + committee_index) % ATTESTATION_SUBNET_COUNT_PQ)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def compute_subnet_for_attestation(
-    committees_per_slot: Uint64, slot: Slot, committee_index: CommitteeIndex
+    committees_per_slot: Uint64,
+    slot: Slot,
+    committee_index: CommitteeIndex,
 ) -> SubnetID:
     """
-    Compute the correct subnet for an attestation for Phase 0.
-    Note, this mimics expected future behavior where attestations will be mapped to their shard subnet.
+    Compute the correct subnet for an attestation.
     """
     slots_since_epoch_start = Uint64(slot % SLOTS_PER_EPOCH)
     committees_since_epoch_start = committees_per_slot * slots_since_epoch_start

-    return SubnetID((committees_since_epoch_start + committee_index) % ATTESTATION_SUBNET_COUNT)
+    return SubnetID((committees_since_epoch_start + committee_index) % ATTESTATION_SUBNET_COUNT_PQ)
```

</details>
