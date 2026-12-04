# EIP8453 -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [New `AttestationCommittee`](#new-attestationcommittee)
  - [New `AttestationCommitteeBits`](#new-attestationcommitteebits)
  - [New `EffectiveBalanceIncrements`](#new-effectivebalanceincrements)
  - [New `FinalityRewardHistory`](#new-finalityrewardhistory)
  - [New `Dynasty`](#new-dynasty)
  - [New `ACWeights`](#new-acweights)
  - [New `ACSnapshots`](#new-acsnapshots)
  - [New `HeadVoteCredentials`](#new-headvotecredentials)
  - [New `HeadVotePaymentVoters`](#new-headvotepaymentvoters)
  - [New `HeadVoteParticipation`](#new-headvoteparticipation)
  - [New `HeadVoteDeclarations`](#new-headvotedeclarations)
  - [New `HeadVoteSupportBits`](#new-headvotesupportbits)
  - [New `HeadVotes`](#new-headvotes)
  - [New `Height`](#new-height)
  - [New `HeightParticipation`](#new-heightparticipation)
  - [New `PendingFinalities`](#new-pendingfinalities)
  - [New `Round`](#new-round)
  - [New `RoundParticipation`](#new-roundparticipation)
- [Constants](#constants)
  - [Participation flag indices](#participation-flag-indices)
  - [Incentivization weights](#incentivization-weights)
  - [Domains](#domains)
  - [Misc](#misc)
  - [XMSS leaf offsets](#xmss-leaf-offsets)
- [Presets](#presets)
  - [Finality gadget](#finality-gadget)
  - [Rounds](#rounds)
  - [Head votes](#head-votes)
  - [Rewards](#rewards)
  - [Inactivity leak](#inactivity-leak)
  - [Max operations per block](#max-operations-per-block)
- [Containers](#containers)
  - [New `HeadVoteDeclaration`](#new-headvotedeclaration)
  - [Modified containers](#modified-containers)
    - [`Attestation`](#attestation)
    - [`AttestationData`](#attestationdata)
    - [`BeaconBlockBody`](#beaconblockbody)
    - [`BeaconState`](#beaconstate)
    - [`IndexedAttestation`](#indexedattestation)
    - [`SingleAttestation`](#singleattestation)
  - [New containers](#new-containers)
    - [`HeightCheckpoint`](#heightcheckpoint)
    - [`FinalityRewardSlot`](#finalityrewardslot)
    - [`PendingFinality`](#pendingfinality)
    - [`ACSnapshot`](#acsnapshot)
    - [`HeadVoteCredential`](#headvotecredential)
    - [`HeadVoteData`](#headvotedata)
    - [`HeadVote`](#headvote)
    - [`HeadVoteMessage`](#headvotemessage)
- [Helpers](#helpers)
  - [Misc](#misc-1)
    - [Modified `compute_xmss_attestation_leaf_index`](#modified-compute_xmss_attestation_leaf_index)
    - [New `compute_round_at_slot`](#new-compute_round_at_slot)
    - [New `compute_start_slot_at_round`](#new-compute_start_slot_at_round)
    - [New `compute_attestation_committee_slot`](#new-compute_attestation_committee_slot)
    - [Modified `compute_aggregation_committee`](#modified-compute_aggregation_committee)
    - [Modified `compute_aggregation_committees`](#modified-compute_aggregation_committees)
    - [Modified `compute_ptc`](#modified-compute_ptc)
    - [New `compute_ac_snapshot_seat_indices`](#new-compute_ac_snapshot_seat_indices)
  - [Predicates](#predicates)
    - [Modified `is_valid_indexed_attestation`](#modified-is_valid_indexed_attestation)
    - [New `is_well_formed_attestation_data`](#new-is_well_formed_attestation_data)
    - [New `is_valid_attestation_data`](#new-is_valid_attestation_data)
    - [New `is_previous_target_attestation_data`](#new-is_previous_target_attestation_data)
    - [New `is_double_target_vote`](#new-is_double_target_vote)
    - [New `is_conflicting_with_finality_pair`](#new-is_conflicting_with_finality_pair)
    - [Modified `is_slashable_attestation_data`](#modified-is_slashable_attestation_data)
    - [Modified `is_eligible_for_activation`](#modified-is_eligible_for_activation)
    - [Modified `is_active_builder`](#modified-is_active_builder)
    - [New `is_valid_head_vote_declarations`](#new-is_valid_head_vote_declarations)
    - [New `is_head_vote_same_slot`](#new-is_head_vote_same_slot)
    - [New `is_head_vote_payload_status_valid`](#new-is_head_vote_payload_status_valid)
    - [New `has_builder_payment_quorum`](#new-has_builder_payment_quorum)
    - [New `has_quorum`](#new-has_quorum)
    - [Modified `is_in_inactivity_leak`](#modified-is_in_inactivity_leak)
    - [New `is_valid_aggregation_bits`](#new-is_valid_aggregation_bits)
  - [Beacon state accessors](#beacon-state-accessors)
    - [Modified `get_aggregation_committee`](#modified-get_aggregation_committee)
    - [Modified `get_attesting_indices`](#modified-get_attesting_indices)
    - [Modified `get_indexed_attestation`](#modified-get_indexed_attestation)
    - [Modified `get_attestation_statements`](#modified-get_attestation_statements)
    - [New `get_head_vote_statement`](#new-get_head_vote_statement)
    - [New `get_current_round`](#new-get_current_round)
    - [New `get_previous_round`](#new-get_previous_round)
    - [New `get_attestation_committee`](#new-get_attestation_committee)
    - [New `get_attestation_epoch`](#new-get_attestation_epoch)
    - [New `get_fg_duty_positions`](#new-get_fg_duty_positions)
    - [New `get_previous_fg_duty_slot`](#new-get_previous_fg_duty_slot)
    - [New `get_aggregate_participants`](#new-get_aggregate_participants)
    - [New `is_last_ac_snapshot_dynasty`](#new-is_last_ac_snapshot_dynasty)
    - [New `compute_ac_seat_indices`](#new-compute_ac_seat_indices)
    - [New `compute_ac_ticket_weight`](#new-compute_ac_ticket_weight)
    - [New `get_head_vote_weight`](#new-get_head_vote_weight)
    - [New `get_validator_weight`](#new-get_validator_weight)
    - [New `get_total_weight`](#new-get_total_weight)
    - [New `get_participating_weight`](#new-get_participating_weight)
    - [Modified `get_finality_delay`](#modified-get_finality_delay)
    - [New `get_round_base_reward_per_increment`](#new-get_round_base_reward_per_increment)
    - [New `get_fg_rewards`](#new-get_fg_rewards)
  - [Beacon state mutators](#beacon-state-mutators)
    - [New `process_fg_rewards`](#new-process_fg_rewards)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Modified `state_transition`](#modified-state_transition)
  - [Modified `process_slots`](#modified-process_slots)
  - [Modified `process_slot`](#modified-process_slot)
  - [Slot incentive processing](#slot-incentive-processing)
    - [New `settle_fg_slot`](#new-settle_fg_slot)
    - [New `open_fg_duties`](#new-open_fg_duties)
    - [Modified `process_inactivity_updates`](#modified-process_inactivity_updates)
  - [Epoch processing](#epoch-processing)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [Modified `process_builder_pending_payments`](#modified-process_builder_pending_payments)
    - [New `get_ac_weights`](#new-get_ac_weights)
    - [New `process_ac_snapshot_seed_update`](#new-process_ac_snapshot_seed_update)
    - [Modified `process_pending_deposits`](#modified-process_pending_deposits)
  - [Block processing](#block-processing)
    - [Modified `process_block`](#modified-process_block)
    - [Operations](#operations)
      - [Modified `process_operations`](#modified-process_operations)
      - [Modified `process_stark`](#modified-process_stark)
      - [Attestations](#attestations)
        - [Modified `process_attestation`](#modified-process_attestation)
      - [Head votes](#head-votes-1)
        - [New `process_head_vote`](#new-process_head_vote)
        - [New `process_head_vote_rewards`](#new-process_head_vote_rewards)
      - [Deposit requests](#deposit-requests)
        - [Modified `add_validator_to_registry`](#modified-add_validator_to_registry)
    - [Height events](#height-events)
      - [New `is_previous_height_justified`](#new-is_previous_height_justified)
      - [New `process_height_events`](#new-process_height_events)
      - [New `advance_dynasty`](#new-advance_dynasty)
      - [New `compute_next_ac_snapshot_index`](#new-compute_next_ac_snapshot_index)
      - [New `update_ac_snapshots`](#new-update_ac_snapshots)
      - [New `is_dynasty_ready_to_advance`](#new-is_dynasty_ready_to_advance)
      - [New `advance_height`](#new-advance_height)

<!-- mdformat-toc end -->

## Introduction

EIP-8453 introduces decoupled consensus on top of [PQ](../pq/beacon-chain.md).

Decoupled consensus has two parts. The finality gadget (FG) replaces Casper FFG
and finalizes blocks. The available chain (AC) follows the head with head votes.

The FG advances through heights, and the block that opens a height is its
target. An attestation is a target vote or a timeout for a height, with an
optional finality pair naming a justification below that height. A quorum of
target votes justifies the target and opens the next height. A quorum of target
votes and timeouts also opens the next height, but only `TIMEOUT_DELAY_SLOTS`
slots after the target. A target quorum justifies only if the previous height is
not justified or is already finalized. Validators take the finality pair from
the state in which the chain entered the height: the justified predecessor, or a
pending justification of that state. A finality pair counts only while the
justification it names is still pending on the chain that includes it. A quorum
of finality pairs finalizes a pending justification, before the same block
checks the target quorum.

AC draws fresh balance-proportional tickets every slot from two frozen balance
snapshots. Each new dynasty switches `HEAD_VOTE_SEATS_PER_DYNASTY` seat indices
to the newer snapshot. A block declares the previous slot's votes that its
proposer holds, with one support bit per declaration. Fork choice merges those
declarations with signed votes. For epoch settlement of pending builder
payments, blocks also carry head vote aggregates with a credential for each
distinct voter.

Validators cast FG attestations in rounds of `SLOTS_PER_ROUND` slots. Each
validator sits on the attestation committee given by its index modulo
`ATTESTATION_COMMITTEES_PER_ROUND`, and committees are spread evenly over the
slots of a round, moving by at most one slot from round to round. In every
round, an active validator casts its FG attestation in its committee's slot. A
block includes attestations for the chain's current target, and for its previous
target whose finality pair names a pending justification, which count only
toward that justification. Their bits are laid out in the committees of the
target's epoch, so an aggregate keeps one encoding for as long as it can be
included.

For head votes from the previous slot, an unslashed attester earns a reward for
the correct head and payload status unless the block includes conflicting votes
from that attester. The proposer earns one inclusion reward per winning ticket
represented by a valid vote, including when the votes conflict.

An attester can earn up to `FG_ATTESTER_WEIGHT / WEIGHT_DENOMINATOR` of its base
reward per duty when its attestation is included promptly, in the slot after its
voting slot. That slot's proposer can earn
`FG_PROPOSER_WEIGHT / WEIGHT_DENOMINATOR` of the same base reward. A target vote
earns these net rewards before rounding. If the same attestation also carries a
finality pair for the latest justification pending at the start of the voting
slot, the same reward weights apply separately to that pair.

The payments to the attester and the including proposer decay with each slot of
delay and reach zero after `FG_REWARD_WINDOW` slots. At the end of the first
inclusion slot, the attester and the proposer assigned to that slot each pay a
fixed penalty per duty. A prompt target vote or finality pair pays each party
twice its penalty, so a missed duty costs as much as a prompt one earns. Before
deductions, a timeout pays each party half as much as a target vote included at
the same delay. A prompt timeout therefore covers each party's height vote
penalty. A later proposer can still include the vote for payment even if the
height advances or the checkpoint finalizes.

The chain updates the validator's inactivity score once per round, 16 slots
after its voting slot. The score increases if the chain has recorded neither a
target vote nor a timeout for the assigned target. It also increases for a
timeout, once per height, and for a missing finality pair for the latest pending
justification, once per justification. The same applies to a target vote or
finality pair included too late to count, unless the quorum was reached without
it. The score falls only in a round where none of this applies, and more slowly
while finality is delayed. Voting weight in FG quorums falls with the square of
the score. A short absence costs almost no voting weight, a long one costs a
lot, and a validator whose weight reaches zero is exited and keeps its remaining
stake. When finality is delayed, this lets the participating validators regain a
quorum. Attesters continue earning progress and finality rewards throughout the
delay.

*Note*: A quorum is two thirds of the total weight of the active validators.
Slashed validators count toward the total but not toward a quorum.

An FG attestation uses the XMSS leaf for its round. A head vote uses the leaf
for its slot with offset `LEAF_OFFSET_HEAD_VOTE`. The block's `proof` covers
attestation statements followed by head vote statements. Head vote declarations
and their support bits add no statements to the proof. Fork choice accepts a
declaration only if it holds the signed vote.

*TODO*: Specify how the signatures of head votes are proven. For now, the
block's `proof` covers them together with the attestations.

*TODO*: Specify how `AttestationProof` fits attestations aggregated over
multiple slots. For now, an aggregate covers one round, since its signers must
share an XMSS leaf, and its statements are per attestation committee.

*TODO*: Specify aggregator selection for head votes.

## Types

### New `AttestationCommittee`

```python
class AttestationCommittee(ProgressiveList[ValidatorIndex]):
    """
    An attestation committee of an epoch.
    """
```

### New `AttestationCommitteeBits`

```python
class AttestationCommitteeBits(BitVector):
    """
    Bits marking which attestation committees of an epoch participate in an
    attestation.
    """

    LENGTH = ATTESTATION_COMMITTEES_PER_ROUND
```

### New `EffectiveBalanceIncrements`

```python
class EffectiveBalanceIncrements(ProgressiveList[Uint16]):
    """Effective balances in increments, in committee order."""
```

### New `FinalityRewardHistory`

```python
class FinalityRewardHistory(Vector[FinalityRewardSlot]):
    """The current voting slot and the preceding 16 voting slots."""

    LENGTH = FG_REWARD_WINDOW + 1
```

### New `Dynasty`

```python
class Dynasty(Uint64):
    """
    A chain counter that advances when a block of the current dynasty is finalized.
    """
```

### New `ACWeights`

Each entry counts effective-balance increments. The maximum effective balance is
2048 increments, which fits in `Uint16`.

```python
class ACWeights(List[Uint16]):
    LIMIT = VALIDATOR_REGISTRY_LIMIT
```

### New `ACSnapshots`

```python
class ACSnapshots(Vector[ACSnapshot]):
    LENGTH = 3
```

### New `HeadVoteCredentials`

```python
class HeadVoteCredentials(List[HeadVoteCredential]):
    LIMIT = 2 * HEAD_VOTE_COMMITTEE_SIZE
```

### New `HeadVotePaymentVoters`

```python
class HeadVotePaymentVoters(List[ValidatorIndex]):
    LIMIT = HEAD_VOTE_PAYMENT_TARGET
```

### New `HeadVoteParticipation`

```python
class HeadVoteParticipation(Vector[HeadVotePaymentVoters]):
    """
    Distinct voters credited per slot, for the previous and current epochs.
    """

    LENGTH = 2 * SLOTS_PER_EPOCH
```

### New `HeadVoteDeclarations`

```python
class HeadVoteDeclarations(ProgressiveList[HeadVoteDeclaration]):
    """
    The proposer's declarations for the previous slot.
    """
```

### New `HeadVoteSupportBits`

```python
class HeadVoteSupportBits(ProgressiveBitList):
    """
    One support bit per declaration, in declaration order.
    """
```

### New `HeadVotes`

```python
class HeadVotes(ProgressiveList[HeadVote]):
    """
    The head votes included in a beacon block.
    """
```

### New `Height`

```python
class Height(Uint64):
    """
    A height of the finality gadget. The chain moves to the next height when it
    justifies the target of the current height, or after a delay when target
    votes and timeouts together reach a quorum.
    """
```

### New `HeightParticipation`

```python
class HeightParticipation(ProgressiveList[Boolean]):
    """
    Whether each validator in the registry voted at a height, in validator index
    order.
    """
```

### New `PendingFinalities`

```python
class PendingFinalities(List[PendingFinality]):
    """
    The justifications on the chain that are not yet finalized, in increasing
    order of height.
    """

    LIMIT = PENDING_FINALITY_WINDOW
```

### New `Round`

```python
class Round(Uint64):
    """
    A round number. A round spans ``SLOTS_PER_ROUND`` slots, in which each
    active validator has one assigned FG voting slot.
    """
```

### New `RoundParticipation`

```python
class RoundParticipation(ProgressiveList[ParticipationFlags]):
    """
    Participation flags in registry order, or in committee order for one voting
    slot.
    """
```

## Constants

### Participation flag indices

| Name                        | Value       |
| --------------------------- | ----------- |
| `PROGRESS_FLAG_INDEX`       | `Uint64(0)` |
| `FINALITY_FLAG_INDEX`       | `Uint64(1)` |
| `TIMEOUT_REWARD_FLAG_INDEX` | `Uint64(2)` |
| `ACTIVITY_FLAG_INDEX`       | `Uint64(3)` |
| `TARGET_VOTE_FLAG_INDEX`    | `Uint64(4)` |
| `FINALITY_VOTE_FLAG_INDEX`  | `Uint64(5)` |

In the reward records, a progress flag accompanied by the timeout reward flag
means the attester earned the progress reward for a timeout. The activity flag
records a target vote or timeout for the assigned target, including when its
reward rounds to zero.

The target vote flag and the finality vote flag record votes that count for the
inactivity score. A target vote counts if it is included while its target is
current, or later if the height closed with a quorum of target votes or the vote
is from the slot of the block that closed it. A finality pair counts if it adds
to the participation of its justification.

### Incentivization weights

| Name                        | Value        |
| --------------------------- | ------------ |
| `HEAD_VOTE_ATTESTER_WEIGHT` | `Uint64(6)`  |
| `HEAD_VOTE_PROPOSER_WEIGHT` | `Uint64(4)`  |
| `FG_ATTESTER_WEIGHT`        | `Uint64(24)` |
| `FG_PROPOSER_WEIGHT`        | `Uint64(3)`  |

For the finality gadget, the table gives the net reward for a target vote or
finality pair included at the first opportunity and the penalty for a missed
duty, before rounding. A timeout included at the first opportunity earns zero
net. With target votes and both duties filled, the head, progress and finality
weights sum to `6 + 4 + 2 * (24 + 3) = 64`. PQ has no sync committee duties.

### Domains

| Name                         | Value                      |
| ---------------------------- | -------------------------- |
| `DOMAIN_HEAD_VOTE`           | `DomainType("0x12000000")` |
| `DOMAIN_HEAD_VOTE_COMMITTEE` | `DomainType("0x13000000")` |
| `DOMAIN_FINALITY_ATTESTER`   | `DomainType("0x14000000")` |

### Misc

| Name                  | Value             |
| --------------------- | ----------------- |
| `GENESIS_ROUND`       | `Round(0)`        |
| `TIMEOUT_DELAY_SLOTS` | `SLOTS_PER_ROUND` |
| `FG_REWARD_WINDOW`    | `Slot(16)`        |

### XMSS leaf offsets

| Name                    | Value       |
| ----------------------- | ----------- |
| `LEAF_OFFSET_HEAD_VOTE` | `Uint64(5)` |

## Presets

### Finality gadget

| Name                      | Value                   |
| ------------------------- | ----------------------- |
| `PENDING_FINALITY_WINDOW` | `Uint64(2**1)` (= 2)    |
| `DEEP_FG_SOURCE_SLOTS`    | `Slot(2**10)` (= 1,024) |

*Note*: `PENDING_FINALITY_WINDOW` must be at least 2. The FG client reads its
finality pair from the pending justifications of the state in which its source
entered the height. When the previous height is not justified, it offers the
newest pending justification its signing record permits, and an older one when
the record rules out the newest, so the state keeps the older one too.

*Note*: The mainnet value of `DEEP_FG_SOURCE_SLOTS` is experimental. It is not a
certified production healing bound for PQ.

### Rounds

| Name                               | Value                       |
| ---------------------------------- | --------------------------- |
| `SLOTS_PER_ROUND`                  | `Slot(2**3)` (= 8)          |
| `ATTESTATION_COMMITTEES_PER_ROUND` | `Uint64(2**11)` (= 2,048)   |
| `MAX_VALIDATORS_PER_AGGREGATE`     | `Uint64(2**17)` (= 131,072) |

*Note*: `SLOTS_PER_EPOCH` must be a multiple of `SLOTS_PER_ROUND`, and
`ATTESTATION_COMMITTEES_PER_ROUND` must be a multiple of `SLOTS_PER_ROUND`.

### Head votes

| Name                            | Value                                                     |
| ------------------------------- | --------------------------------------------------------- |
| `HEAD_VOTE_COMMITTEE_SIZE`      | `Uint64(2**9)` (= 512)                                    |
| `HEAD_VOTE_SEATS_PER_DYNASTY`   | `Uint64(1)`                                               |
| `AC_SNAPSHOT_CYCLE_LENGTH`      | `HEAD_VOTE_COMMITTEE_SIZE // HEAD_VOTE_SEATS_PER_DYNASTY` |
| `HEAD_VOTE_FAST_LOCK_THRESHOLD` | `Uint64(327)`                                             |
| `HEAD_VOTE_UNLOCK_THRESHOLD`    | `Uint64(277)`                                             |
| `HEAD_VOTE_PAYMENT_TARGET`      | `Uint64(2**8)` (= 256)                                    |

The committee size is an expectation, not a bound. The fast-lock threshold is
sized against the upper tail of the total ticket count to make disjoint fast
quorums unlikely. The lower unlock threshold is sized against adversarial ticket
weight while allowing honest voters to move older locks with less support. The
mainnet lock thresholds use a 10× seed-grinding buffer in their per-slot risk
budget; they do not imply deterministic quorum intersection. Under a Poisson
model, two thirds of stake voting reaches the mainnet fast-lock threshold in
about 79% of slots; recent fast locks provide sources for finality-gadget
duties.

The builder payment target is half the expected committee size, sized to limit
payments backed by adversarial voters alone while remaining reachable by honest
voters. Settlement counts distinct voters across all seats, not tickets. Minimal
scales each threshold by its committee size relative to mainnet and rounds up to
a whole number; it does not target the same tail probabilities.

The block credential limit is twice the expected committee size so a block can
carry a slot's full set of votes, with slack for variation in the number of
distinct voters. The builder payment target only limits payment accounting.

Presets must set `HEAD_VOTE_COMMITTEE_SIZE` to a power of two so seat assignment
by reduction modulo the committee size is uniform. `HEAD_VOTE_SEATS_PER_DYNASTY`
must be a positive divisor of `HEAD_VOTE_COMMITTEE_SIZE` and must not exceed
`HEAD_VOTE_COMMITTEE_SIZE // 2`. Each snapshot cycle therefore has at least two
dynasties.

The active snapshots retain their frozen stake as the committee interpolates
between them. Through a finality stall, the ticket draws remain fresh each slot
but their weights remain fixed. Validators that exit or are slashed keep the
tickets their frozen weights earn. New validators become eligible when a later
snapshot captures their stake.

Eligibility uses the frozen weights, so nodes do not change a vote's weight
based on locally seen slashing evidence or another branch's exit state. Budget
the frozen weight of exited or slashed validators as potentially adversarial.
Honest exits that stop voting make the absolute fast-lock and unlock ticket
thresholds harder to reach, but their absent votes do not enter the relative
quorum. In particular, honest votes still need to outweigh participating
adversarial votes.

### Rewards

| Name                  | Value                 |
| --------------------- | --------------------- |
| `ROUND_REWARD_FACTOR` | `Uint64(2**4)` (= 16) |

### Inactivity leak

| Name                            | Value                      |
| ------------------------------- | -------------------------- |
| `MIN_ROUNDS_TO_INACTIVITY_LEAK` | `Round(2**4)` (= 16)       |
| `EJECTION_INACTIVITY_SCORE`     | `Uint64(2**16)` (= 65,536) |

### Max operations per block

| Name             | Value                |
| ---------------- | -------------------- |
| `MAX_HEAD_VOTES` | `Uint64(2**3)` (= 8) |

## Containers

### New `HeadVoteDeclaration`

*Note*: Each declaration occupies 41 SSZ bytes. At one declaration per seat for
1,024 distinct mainnet participants, the declarations occupy 41,984 bytes (about
42 kB before Snappy), excluding the support bits. Two declarations per
participant double that budget.

```python
class HeadVoteDeclaration(Container):
    validator_index: ValidatorIndex
    beacon_block_root: Root
    payload_status: PayloadStatus
```

### Modified containers

#### `Attestation`

*Note*: The committees and signature domain of an attestation are those of the
epoch of the target slot. The aggregate carries this epoch so its proof can be
checked after the height advances. `round` is not signed. It only selects the
XMSS leaf at which the attesters signed, so an attestation holds the signatures
of one round.

```python
class Attestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=6, gaps=(2,))

    aggregation_bits: AggregationBits
    data: AttestationData
    # [Modified in EIP8453]
    committee_bits: AttestationCommitteeBits
    # [New in EIP8453]
    round: Round
    # [New in EIP8453]
    epoch: Epoch
```

#### `AttestationData`

*Note*: The height pair is (`target`, `timeout`): a target vote when `timeout`
is false, and a timeout when it is true. The finality pair is `finality`.

```python
class AttestationData(Container):
    # [Modified in EIP8453]
    # Removed `slot`
    # [Modified in EIP8453]
    # Removed `index`
    # [Modified in EIP8453]
    # Removed `beacon_block_root`
    # [Modified in EIP8453]
    # Removed `source`
    # [Modified in EIP8453]
    target: HeightCheckpoint
    # [New in EIP8453]
    timeout: Boolean
    # [New in EIP8453]
    finality: HeightCheckpoint
```

#### `BeaconBlockBody`

```python
class BeaconBlockBody(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=17, gaps=(7, 8, 9, 11))

    randao_reveal: VRFProof
    eth1_data: Eth1Data
    graffiti: Bytes32
    proposer_slashings: ProposerSlashings
    attester_slashings: AttesterSlashings
    attestations: Attestations
    deposits: Deposits
    signed_execution_payload_bid: SignedExecutionPayloadBid
    parent_execution_requests: ExecutionRequests
    proof: AttestationProof
    # [New in EIP8453]
    head_votes: HeadVotes
    # [New in EIP8453]
    head_vote_support_bits: HeadVoteSupportBits
    # [New in EIP8453]
    head_vote_declarations: HeadVoteDeclarations
```

#### `BeaconState`

*Note*: The positions of the epoch participation and Casper FFG fields are left
as gaps, so their generalized indices are never reused. `finalized_checkpoint`
keeps its name but moves to a new position.

```python
class BeaconState(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=68, gaps=(15, 16, 17, 18, 19, 20, 22, 23, 46, 47))

    genesis_time: Uint64
    genesis_validators_root: Root
    slot: Slot
    fork: Fork
    latest_block_header: BeaconBlockHeader
    block_roots: BlockRoots
    state_roots: StateRoots
    historical_roots: HistoricalRoots
    eth1_data: Eth1Data
    eth1_data_votes: Eth1DataVotes
    eth1_deposit_index: Uint64
    validators: Validators
    balances: Balances
    randao_mixes: RandaoMixes
    slashings: Slashings
    # [Modified in EIP8453]
    # Removed `previous_epoch_participation`
    # [Modified in EIP8453]
    # Removed `current_epoch_participation`
    # [Modified in EIP8453]
    # Removed `justification_bits`
    # [Modified in EIP8453]
    # Removed `previous_justified_checkpoint`
    # [Modified in EIP8453]
    # Removed `current_justified_checkpoint`
    # [Modified in EIP8453]
    # Removed `finalized_checkpoint`
    inactivity_scores: InactivityScores
    latest_block_hash: Hash32
    next_withdrawal_index: WithdrawalIndex
    next_withdrawal_validator_index: ValidatorIndex
    historical_summaries: HistoricalSummaries
    deposit_requests_start_index: Uint64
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
    aggregation_committee_window: AggregationCommitteeWindow
    # [New in EIP8453]
    previous_target_checkpoint: HeightCheckpoint
    # [New in EIP8453]
    target_checkpoint: HeightCheckpoint
    # [New in EIP8453]
    justified_checkpoint: HeightCheckpoint
    # [New in EIP8453]
    finalized_checkpoint: HeightCheckpoint
    # [New in EIP8453]
    previous_target_slot: Slot
    # [New in EIP8453]
    target_slot: Slot
    # [New in EIP8453]
    finalized_slot: Slot
    # [New in EIP8453]
    target_participation: HeightParticipation
    # [New in EIP8453]
    progress_participation: HeightParticipation
    # [New in EIP8453]
    pending_finality: PendingFinalities
    # [New in EIP8453]
    head_vote_participation: HeadVoteParticipation
    # [New in EIP8453]
    dynasty: Dynasty
    dynasty_start_slot: Slot
    previous_dynasty_start_slot: Slot
    ac_snapshots: ACSnapshots
    # [New in EIP8453]
    reward_history: FinalityRewardHistory
    # [New in EIP8453]
    rewarded_flags: RoundParticipation
```

#### `IndexedAttestation`

*Note*: `epoch` selects the signature domain and `round` the XMSS leaf, so that
slashing evidence can be verified in any later state. Both are outside the
signed data, and a wrong value makes the proof invalid.

```python
class IndexedAttestation(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=6, gaps=(2,))

    attesting_indices: AttestingIndices
    data: AttestationData
    proof: AttestationProof
    # [New in EIP8453]
    epoch: Epoch
    # [New in EIP8453]
    round: Round
```

#### `SingleAttestation`

```python
class SingleAttestation(Container):
    committee_index: CommitteeIndex
    attester_index: ValidatorIndex
    data: AttestationData
    signature: XMSSSignature
    # [New in EIP8453]
    round: Round
```

### New containers

#### `HeightCheckpoint`

*Note*: The empty checkpoint, `HeightCheckpoint.empty()`, stands for an absent
finality pair.

```python
class HeightCheckpoint(Container):
    height: Height
    root: Root
```

#### `FinalityRewardSlot`

*Note*: For the inactivity score, the record marks the first round in which the
validators voting in its slot are assigned its target (`new_target`) and its
finality pair (`new_finality`). A timeout or a missing pair increases the score
only in that round. The record also marks whether a target vote still counts
when it is included after the height has closed (`late_target`).

```python
class FinalityRewardSlot(Container):
    target: HeightCheckpoint
    finality: HeightCheckpoint
    new_target: Boolean
    new_finality: Boolean
    late_target: Boolean
    finalized_epoch: Epoch
    reward_per_increment: Gwei
    increments: EffectiveBalanceIncrements
    flags: RoundParticipation
```

#### `PendingFinality`

```python
class PendingFinality(Container):
    checkpoint: HeightCheckpoint
    slot: Slot
    participation: HeightParticipation
```

#### `ACSnapshot`

```python
class ACSnapshot(Container):
    weights: ACWeights
    seed: Bytes32
    seed_epoch: Epoch
```

#### `HeadVoteCredential`

```python
class HeadVoteCredential(Container):
    validator_index: ValidatorIndex
    proof: VRFProof
```

#### `HeadVoteData`

```python
class HeadVoteData(Container):
    slot: Slot
    beacon_block_root: Root
    payload_status: PayloadStatus
```

#### `HeadVote`

*Note*: A head vote in a block carries no signature. The block's `proof` proves
the signatures of its voters.

```python
class HeadVote(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=2)

    credentials: HeadVoteCredentials
    data: HeadVoteData
```

#### `HeadVoteMessage`

```python
class HeadVoteMessage(Container):
    validator_index: ValidatorIndex
    data: HeadVoteData
    signature: XMSSSignature
    proof: VRFProof
```

## Helpers

### Misc

#### Modified `compute_xmss_attestation_leaf_index`

Each validator uses one attestation leaf per round and attests in its
committee's slot.

```python
def compute_xmss_attestation_leaf_index(round: Round) -> Uint64:
    """
    Return the XMSS leaf at which an attestation is signed in ``round``.
    """
    return Uint64(XMSS_RESERVED_LEAVES + round)
```

#### New `compute_round_at_slot`

```python
def compute_round_at_slot(slot: Slot) -> Round:
    """
    Return the round number at ``slot``.
    """
    return Round(slot // SLOTS_PER_ROUND)
```

#### New `compute_start_slot_at_round`

```python
def compute_start_slot_at_round(round: Round) -> Slot:
    """
    Return the start slot of ``round``.
    """
    return Slot(round) * SLOTS_PER_ROUND
```

#### New `compute_attestation_committee_slot`

*Note*: The committees are split in index order into blocks of
`ATTESTATION_COMMITTEES_PER_ROUND // SLOTS_PER_ROUND` committees, one block per
slot of a round. From one round to the next, neighbouring blocks swap slots: the
blocks in slots `(0, 1), (2, 3), ...` after an even round and in slots
`(1, 2), (3, 4), ...` after an odd round. Each block moves towards one end of
the round, stays there for one round and moves back, so it votes in every slot
twice every `2 * SLOTS_PER_ROUND` rounds. Consecutive votes of a committee are
`SLOTS_PER_ROUND - 1`, `SLOTS_PER_ROUND` or `SLOTS_PER_ROUND + 1` slots apart.

```python
def compute_attestation_committee_slot(round: Round, index: CommitteeIndex) -> Slot:
    """
    Return the slot of ``round`` assigned to the committee at ``index``.
    """
    committees_per_slot = ATTESTATION_COMMITTEES_PER_ROUND // Uint64(SLOTS_PER_ROUND)
    block = Uint64(index) // committees_per_slot
    period = 2 * Uint64(SLOTS_PER_ROUND)
    # Even blocks move towards the last slot first, odd blocks towards the first
    if block % 2 == 0:
        position = (block + Uint64(round)) % period
    else:
        position = (block + period - Uint64(round) % period) % period
    # Positions past the last slot walk back from it
    if position >= SLOTS_PER_ROUND:
        position = period - 1 - position
    return compute_start_slot_at_round(round) + Slot(position)
```

#### Modified `compute_aggregation_committee`

```python
def compute_aggregation_committee(
    state: BeaconState,
    slot: Slot,
    index: CommitteeIndex,
) -> AggregationCommittee:
    """
    Return the aggregation committee of the attestation committee at ``slot`` for
    ``index``, sampled by effective balance without duplicates.
    """
    epoch = compute_epoch_at_slot(slot)
    seed = sha256(
        get_seed(state, epoch, DOMAIN_SELECTION_PROOF) + uint_to_bytes(slot) + uint_to_bytes(index)
    )
    candidates = list(get_attestation_committee(state, epoch, index))
    aggregators: list[ValidatorIndex] = []
    while len(aggregators) < AGGREGATORS_PER_COMMITTEE and len(candidates) > 0:
        aggregator = compute_balance_weighted_selection(
            state,
            candidates,
            sha256(seed + uint_to_bytes(Uint64(len(aggregators)))),
            size=Uint64(1),
            shuffle_indices=False,
        )[0]
        aggregators.append(aggregator)
        candidates = [candidate for candidate in candidates if candidate != aggregator]
    return AggregationCommittee(data=aggregators)
```

#### Modified `compute_aggregation_committees`

The window stores one entry per attestation committee scheduled for the slot, in
committee index order. Each slot is assigned one contiguous block of indices.

```python
def compute_aggregation_committees(state: BeaconState, slot: Slot) -> AggregationCommittees:
    round = compute_round_at_slot(slot)
    committees_per_slot = ATTESTATION_COMMITTEES_PER_ROUND // Uint64(SLOTS_PER_ROUND)
    for start in range(0, ATTESTATION_COMMITTEES_PER_ROUND, committees_per_slot):
        if compute_attestation_committee_slot(round, CommitteeIndex(start)) == slot:
            return AggregationCommittees(
                data=[
                    compute_aggregation_committee(state, slot, CommitteeIndex(index))
                    for index in range(start, start + committees_per_slot)
                ]
            )
    raise AssertionError("No attestation committees assigned to slot")
```

#### Modified `compute_ptc`

```python
def compute_ptc(state: BeaconState, slot: Slot) -> PayloadTimelinessCommittee:
    """
    Get the payload timeliness committee for ``slot``, with possible duplicates.
    """
    epoch = compute_epoch_at_slot(slot)
    seed = sha256(get_seed(state, epoch, DOMAIN_PTC_ATTESTER) + uint_to_bytes(slot))
    # [Modified in EIP8453]
    indices = get_active_validator_indices(state, epoch)
    # [Modified in EIP8453]
    return PayloadTimelinessCommittee(
        data=compute_balance_weighted_selection(
            state,
            indices,
            seed,
            size=PTC_SIZE,
            shuffle_indices=True,
        )
    )
```

#### New `compute_ac_snapshot_seat_indices`

For a validator of weight `w`, the target expected ticket count is `w * T / W`,
where `T` is the seat count and `W` is the frozen total weight. The validator
receives the integer part plus one ticket with probability equal to the
fractional part. Rejection sampling draws a uniform residue modulo `W`. Each
ticket independently chooses a seat index uniformly, with replacement. Repeated
seat indices count as separate tickets. A validator with zero weight receives no
seats, including when an upgraded historical head has no eligible validators.
Clients may cache the total weight for each snapshot.

```python
def compute_ac_snapshot_seat_indices(
    snapshot: ACSnapshot,
    snapshot_number: Uint64,
    slot: Slot,
    validator_index: ValidatorIndex,
    secret: Bytes32,
) -> Sequence[Uint64]:
    if validator_index >= len(snapshot.weights):
        return []
    weight = snapshot.weights[validator_index]
    if weight == 0:
        return []
    total = sum(Uint64(weight) for weight in snapshot.weights)
    numerator = Uint64(weight) * HEAD_VOTE_COMMITTEE_SIZE
    count = numerator // total
    remainder = numerator % total
    seed = sha256(
        DOMAIN_HEAD_VOTE_COMMITTEE
        + snapshot.seed
        + uint_to_bytes(snapshot_number)
        + uint_to_bytes(slot)
        + uint_to_bytes(validator_index)
        + secret
    )
    if remainder > 0:
        # Accept a multiple of total draws. At most total < 2**56 draws are
        # rejected, so the rejection probability is below 1/256.
        limit = UINT64_MAX // total * total
        attempt = Uint64(0)
        while True:
            draw = bytes_to_uint64(sha256(seed + b"\x00" + uint_to_bytes(attempt))[:8])
            if draw < limit:
                if draw % total < remainder:
                    count += 1
                break
            attempt = Uint64(0) if attempt == UINT64_MAX else attempt + 1
    return [
        Uint64(
            bytes_to_uint64(sha256(seed + b"\x01" + uint_to_bytes(Uint64(ticket)))[:8])
            % HEAD_VOTE_COMMITTEE_SIZE
        )
        for ticket in range(count)
    ]
```

### Predicates

#### Modified `is_valid_indexed_attestation`

```python
def is_valid_indexed_attestation(
    state: BeaconState,
    indexed_attestation: IndexedAttestation,
) -> bool:
    """
    Check if ``indexed_attestation`` is not empty, has sorted and unique
    indices and has a valid stark proof.
    """
    # Verify indices are sorted and unique
    indices = indexed_attestation.attesting_indices
    if (
        len(indices) == 0
        # [Modified in EIP8453]
        or len(indices) > MAX_VALIDATORS_PER_AGGREGATE
        or list(indices) != sorted(set(indices))
    ):
        return False
    pubkeys = [state.validators[index].pubkey for index in indices]
    # [Modified in EIP8453]
    domain = get_domain(state, DOMAIN_FINALITY_ATTESTER, indexed_attestation.epoch)
    signing_root = compute_signing_root(indexed_attestation.data, domain)
    # [Modified in EIP8453]
    leaf_index = compute_xmss_attestation_leaf_index(indexed_attestation.round)
    statement = XMSSAggregateStatement(pubkeys=pubkeys, leaf_index=leaf_index, message=signing_root)
    return stark_verify_aggregates([statement], indexed_attestation.proof)
```

#### New `is_well_formed_attestation_data`

```python
def is_well_formed_attestation_data(data: AttestationData) -> bool:
    """
    Check if the height pair and the finality pair of ``data`` have valid
    forms.
    """
    if data.target.height == 0 or data.target.root == Root():
        return False
    if data.finality == HeightCheckpoint.empty():
        return True
    return data.finality.root != Root() and data.finality.height < data.target.height
```

#### New `is_valid_attestation_data`

```python
def is_valid_attestation_data(state: BeaconState, data: AttestationData) -> bool:
    """
    Check if ``data`` names the current target checkpoint of ``state``, or
    names its previous target checkpoint with a pending finality pair.
    """
    if data.target == state.target_checkpoint:
        return True
    # A vote for the previous target counts only through a pending finality pair
    return is_previous_target_attestation_data(state, data) and any(
        pending.checkpoint == data.finality for pending in state.pending_finality
    )
```

#### New `is_previous_target_attestation_data`

```python
def is_previous_target_attestation_data(state: BeaconState, data: AttestationData) -> bool:
    """
    Check if ``data`` names the previous target checkpoint of ``state``.
    """
    previous_target = state.previous_target_checkpoint
    return previous_target.height > 0 and data.target == previous_target
```

#### New `is_double_target_vote`

```python
def is_double_target_vote(data_1: AttestationData, data_2: AttestationData) -> bool:
    """
    Check if ``data_1`` and ``data_2`` are target votes for different roots
    at the same height.
    """
    if data_1.timeout:
        return False
    if data_2.timeout:
        return False
    if data_1.target.height != data_2.target.height:
        return False
    if data_1.target.root == data_2.target.root:
        return False
    return True
```

#### New `is_conflicting_with_finality_pair`

*Note*: A timeout that names the root of the finality pair does not conflict
with it.

```python
def is_conflicting_with_finality_pair(data: AttestationData, finality: HeightCheckpoint) -> bool:
    """
    Check if ``data`` votes at the height of the non-empty ``finality`` pair
    for another root, as a target vote or a timeout.
    """
    if finality == HeightCheckpoint.empty():
        return False
    if data.target.height != finality.height:
        return False
    if data.target.root != finality.root:
        return True
    return False
```

#### Modified `is_slashable_attestation_data`

*Note*: The function `is_slashable_attestation_data` is rewritten for the
finality gadget.

```python
def is_slashable_attestation_data(data_1: AttestationData, data_2: AttestationData) -> bool:
    """
    Check if ``data_1`` and ``data_2`` are slashable according to the finality
    gadget rules.
    """
    if is_double_target_vote(data_1, data_2):
        return True
    if is_conflicting_with_finality_pair(data_1, data_2.finality):
        return True
    if is_conflicting_with_finality_pair(data_2, data_1.finality):
        return True
    return False
```

#### Modified `is_eligible_for_activation`

```python
def is_eligible_for_activation(state: BeaconState, validator: Validator) -> bool:
    """
    Check if ``validator`` is eligible for activation.
    """
    return (
        # [Modified in EIP8453]
        # Placement in queue is finalized
        validator.activation_eligibility_epoch <= compute_epoch_at_slot(state.finalized_slot)
        # Has not yet been activated
        and validator.activation_epoch == FAR_FUTURE_EPOCH
    )
```

#### Modified `is_active_builder`

```python
def is_active_builder(state: BeaconState, builder_index: BuilderIndex) -> bool:
    """
    Check if the builder at ``builder_index`` is active for the given ``state``.
    """
    builder = state.builders[builder_index]
    return (
        # [Modified in EIP8453]
        # Placement in builder list is finalized
        builder.deposit_epoch < compute_epoch_at_slot(state.finalized_slot)
        # Has not initiated exit
        and builder.withdrawable_epoch == FAR_FUTURE_EPOCH
    )
```

#### New `is_valid_head_vote_declarations`

```python
def is_valid_head_vote_declarations(body: BeaconBlockBody, slot: Slot) -> bool:
    declarations = body.head_vote_declarations
    if len(declarations) != len(body.head_vote_support_bits):
        return False
    if len(declarations) > 4 * HEAD_VOTE_COMMITTEE_SIZE:
        return False
    if declarations and (
        slot == GENESIS_SLOT or compute_epoch_at_slot(slot - 1) < EIP8453_FORK_EPOCH
    ):
        return False
    heads: dict[ValidatorIndex, set[tuple[Root, PayloadStatus]]] = {}
    for declaration in declarations:
        status = declaration.payload_status
        if status not in (PAYLOAD_STATUS_PENDING, PAYLOAD_STATUS_EMPTY, PAYLOAD_STATUS_FULL):
            return False
        if declaration.validator_index not in heads:
            heads[declaration.validator_index] = set()
        previous = heads[declaration.validator_index]
        head = (declaration.beacon_block_root, status)
        if head in previous:
            return False
        previous.add(head)
    return True
```

#### New `is_head_vote_same_slot`

```python
def is_head_vote_same_slot(state: BeaconState, data: HeadVoteData) -> bool:
    """
    Check if ``data`` votes for the block proposed at its slot.
    """
    if data.beacon_block_root != get_block_root_at_slot(state, data.slot):
        return False
    if data.slot == GENESIS_SLOT:
        return True
    if data.beacon_block_root == get_block_root_at_slot(state, data.slot - 1):
        return False
    return True
```

#### New `is_head_vote_payload_status_valid`

*Note*: The beacon state checks payload status against its retained canonical
block roots. A canonical block from the vote's own slot requires PENDING; a root
recorded at an earlier slot requires EMPTY or FULL. Non-canonical roots may name
same-slot siblings, so their slot is checked by store-aware paths when the block
is available. Clients should index retained roots by root, recording the
earliest retained slot for each root, to avoid scanning the history for each
vote.

```python
def is_head_vote_payload_status_valid(state: BeaconState, data: HeadVoteData) -> bool:
    if data.payload_status not in (
        PAYLOAD_STATUS_EMPTY,
        PAYLOAD_STATUS_FULL,
        PAYLOAD_STATUS_PENDING,
    ):
        return False

    oldest_slot = Slot(max(state.slot, SLOTS_PER_HISTORICAL_ROOT) - SLOTS_PER_HISTORICAL_ROOT)
    if (
        data.slot < state.slot
        and (data.slot > oldest_slot or (data.slot == GENESIS_SLOT and oldest_slot == GENESIS_SLOT))
        and is_head_vote_same_slot(state, data)
    ):
        return data.payload_status == PAYLOAD_STATUS_PENDING
    if data.payload_status == PAYLOAD_STATUS_PENDING:
        for slot in range(oldest_slot, min(data.slot, state.slot)):
            if get_block_root_at_slot(state, Slot(slot)) == data.beacon_block_root:
                return False
    return True
```

#### New `has_builder_payment_quorum`

```python
def has_builder_payment_quorum(participation: HeadVotePaymentVoters) -> bool:
    """
    Check whether the distinct voters reach the payment target.
    """
    return len(participation) == HEAD_VOTE_PAYMENT_TARGET
```

#### New `has_quorum`

```python
def has_quorum(state: BeaconState, participation: HeightParticipation) -> bool:
    """
    Check if the validators marked in ``participation`` hold at least two
    thirds of the total weight of the active validators.
    Math safe up to ~1.4B ETH of total effective balance (1,431,655,765
    increments), bounded by three times the maximum participating weight.
    """
    active_indices = set(get_active_validator_indices(state, get_current_epoch(state)))
    participating_weight = get_participating_weight(state, participation)
    total_weight = get_total_weight(state, active_indices)
    return participating_weight > 0 and participating_weight * 3 >= total_weight * 2
```

#### Modified `is_in_inactivity_leak`

```python
def is_in_inactivity_leak(state: BeaconState) -> bool:
    # [Modified in EIP8453]
    return get_finality_delay(state) > MIN_ROUNDS_TO_INACTIVITY_LEAK
```

#### New `is_valid_aggregation_bits`

```python
def is_valid_aggregation_bits(state: BeaconState, epoch: Epoch, aggregate: Attestation) -> bool:
    """
    Check if the ``aggregation_bits`` of ``aggregate`` has one bit for each
    member of the attestation committees marked in its ``committee_bits``,
    within the aggregate limit.
    """
    committees_size = 0
    for committee_index in get_committee_indices(aggregate.committee_bits):
        committees_size += len(get_attestation_committee(state, epoch, committee_index))
    if committees_size > MAX_VALIDATORS_PER_AGGREGATE:
        return False
    return len(aggregate.aggregation_bits) == committees_size
```

### Beacon state accessors

#### Modified `get_aggregation_committee`

```python
def get_aggregation_committee(
    state: BeaconState,
    slot: Slot,
    index: CommitteeIndex,
) -> AggregationCommittee:
    """
    Return the aggregation committee of the attestation committee at ``slot`` for
    ``index``.
    """
    assert index < ATTESTATION_COMMITTEES_PER_ROUND
    assert compute_attestation_committee_slot(compute_round_at_slot(slot), index) == slot
    committees_per_slot = ATTESTATION_COMMITTEES_PER_ROUND // Uint64(SLOTS_PER_ROUND)
    position = index % committees_per_slot
    epoch = compute_epoch_at_slot(slot)
    state_epoch = get_current_epoch(state)
    if epoch < state_epoch:
        assert epoch + 1 == state_epoch
        return state.aggregation_committee_window[slot % SLOTS_PER_EPOCH][position]
    assert epoch <= state_epoch + MIN_SEED_LOOKAHEAD
    offset = Uint64(epoch - state_epoch + 1) * SLOTS_PER_EPOCH
    return state.aggregation_committee_window[offset + slot % SLOTS_PER_EPOCH][position]
```

#### Modified `get_attesting_indices`

```python
def get_attesting_indices(state: BeaconState, attestation: Attestation) -> set[ValidatorIndex]:
    """
    Return the set of attesting indices corresponding to ``aggregation_bits``
    and ``committee_bits``.
    """
    # [Modified in EIP8453]
    return get_aggregate_participants(state, attestation.epoch, attestation)
```

#### Modified `get_indexed_attestation`

```python
def get_indexed_attestation(
    state: BeaconState,
    attestation: Attestation,
    proof: AttestationProof,
) -> IndexedAttestation:
    """
    Return the indexed attestation corresponding to ``attestation`` and the
    ``proof`` of its attesters' signatures.
    """
    attesting_indices = get_attesting_indices(state, attestation)

    return IndexedAttestation(
        attesting_indices=AttestingIndices(data=sorted(attesting_indices)),
        data=attestation.data,
        proof=proof,
        # [New in EIP8453]
        epoch=attestation.epoch,
        # [New in EIP8453]
        round=attestation.round,
    )
```

#### Modified `get_attestation_statements`

Each attester signs at the XMSS leaf for the attestation's `round`.

*TODO*: Revisit the statements once the aggregation of attestations over
multiple slots is specified.

```python
def get_attestation_statements(
    state: BeaconState,
    attestation: Attestation,
) -> Sequence[XMSSAggregateStatement]:
    """
    Return, for each committee of ``attestation`` in order, the statement that the
    signatures of its attesters in that committee prove.
    """
    # [Modified in EIP8453]
    epoch = attestation.epoch
    domain = get_domain(state, DOMAIN_FINALITY_ATTESTER, epoch)
    message = compute_signing_root(attestation.data, domain)
    leaf_index = compute_xmss_attestation_leaf_index(attestation.round)
    statements = []
    committee_offset = 0
    for committee_index in get_committee_indices(attestation.committee_bits):
        committee = get_attestation_committee(state, epoch, committee_index)
        pubkeys = [
            state.validators[validator_index].pubkey
            for i, validator_index in enumerate(committee)
            if attestation.aggregation_bits[committee_offset + i]
        ]
        statements.append(
            XMSSAggregateStatement(pubkeys=pubkeys, leaf_index=leaf_index, message=message)
        )
        committee_offset += len(committee)
    return statements
```

#### New `get_head_vote_statement`

*TODO*: Revisit once the proof of head vote signatures is specified.

```python
def get_head_vote_statement(state: BeaconState, vote: HeadVote) -> XMSSAggregateStatement:
    """
    Return the statement that the signatures of the voters of ``vote`` prove.
    """
    data = vote.data
    domain = get_domain(state, DOMAIN_HEAD_VOTE, compute_epoch_at_slot(data.slot))
    message = compute_signing_root(data, domain)
    leaf_index = compute_xmss_leaf_index(data.slot, LEAF_OFFSET_HEAD_VOTE)
    pubkeys = [
        state.validators[credential.validator_index].pubkey for credential in vote.credentials
    ]
    return XMSSAggregateStatement(pubkeys=pubkeys, leaf_index=leaf_index, message=message)
```

#### New `get_current_round`

```python
def get_current_round(state: BeaconState) -> Round:
    """
    Return the current round.
    """
    return compute_round_at_slot(state.slot)
```

#### New `get_previous_round`

```python
def get_previous_round(state: BeaconState) -> Round:
    """
    Return the previous round, or ``GENESIS_ROUND`` if that is
    the current round.
    """
    current_round = get_current_round(state)
    if current_round == GENESIS_ROUND:
        return GENESIS_ROUND
    return current_round - 1
```

#### New `get_attestation_committee`

*Note*: The committee at `index` holds the validators whose index is `index`
modulo `ATTESTATION_COMMITTEES_PER_ROUND`, in index order, that are eligible for
activation by `epoch` and have not exited by `epoch`. A validator's committee
index is fixed by its validator index. The committees include validators that
are not yet active, and validators that exit later; their signatures verify but
do not count.

*Note*: `process_registry_updates` sets `activation_eligibility_epoch` once, to
the epoch after the one being processed, and an exit epoch is set at least
`1 + MAX_SEED_LOOKAHEAD` epochs ahead. The committees of `epoch` are therefore
fixed before the start of `epoch`: two chains that share a block of `epoch` or
of a later epoch have the same committees of `epoch`. Every validator that is
active in a state whose target is in `epoch` is eligible for activation by
`epoch`, since its activation required its eligibility to be finalized.

```python
def get_attestation_committee(
    state: BeaconState, epoch: Epoch, index: CommitteeIndex
) -> AttestationCommittee:
    """
    Return the attestation committee at ``index`` for ``epoch``.
    """
    return AttestationCommittee(
        data=[
            ValidatorIndex(validator_index)
            for validator_index in range(
                index, len(state.validators), ATTESTATION_COMMITTEES_PER_ROUND
            )
            if state.validators[validator_index].activation_eligibility_epoch
            <= epoch
            < state.validators[validator_index].exit_epoch
        ]
    )
```

#### New `get_attestation_epoch`

*Note*: For a live attestation, the chain contains the target block. So the
committees of the target's epoch, and the signature domain, are the same on
every chain that can include an attestation, and an aggregate has one encoding
on all of them. The committees of an earlier epoch read from a later state are
the same, since eligibility and exit epochs are only ever set to later epochs.

```python
def get_attestation_epoch(state: BeaconState, data: AttestationData) -> Epoch:
    """
    Return the epoch of the committees and the signature domain of an
    attestation with ``data`` included in ``state``, the epoch of its target.
    """
    if is_previous_target_attestation_data(state, data):
        return compute_epoch_at_slot(state.previous_target_slot)
    return compute_epoch_at_slot(state.target_slot)
```

#### New `get_fg_duty_positions`

Return the position of each validator assigned to vote in `slot`, as used in
that slot's reward record. Implementations can cache the positions within an
epoch.

```python
def get_fg_duty_positions(state: BeaconState, slot: Slot) -> dict[ValidatorIndex, int]:
    epoch = compute_epoch_at_slot(slot)
    round = compute_round_at_slot(slot)
    positions = {}
    for committee in range(ATTESTATION_COMMITTEES_PER_ROUND):
        if compute_attestation_committee_slot(round, CommitteeIndex(committee)) != slot:
            continue
        for index in get_attestation_committee(state, epoch, CommitteeIndex(committee)):
            if is_active_validator(state.validators[index], epoch):
                positions[index] = len(positions)
    return positions
```

#### New `get_previous_fg_duty_slot`

*Note*: The committees that vote in the same slot do so in every round, since
they change slot as one block. In the genesis round, the function returns the
current slot, whose reward record is still empty.

```python
def get_previous_fg_duty_slot(state: BeaconState) -> Slot:
    """
    Return the slot in which the attestation committees of the current slot
    voted in the previous round.
    """
    committees_per_slot = ATTESTATION_COMMITTEES_PER_ROUND // Uint64(SLOTS_PER_ROUND)
    for start in range(0, ATTESTATION_COMMITTEES_PER_ROUND, committees_per_slot):
        index = CommitteeIndex(start)
        if compute_attestation_committee_slot(get_current_round(state), index) == state.slot:
            return compute_attestation_committee_slot(get_previous_round(state), index)
    raise AssertionError("No attestation committees assigned to slot")
```

#### New `get_aggregate_participants`

```python
def get_aggregate_participants(
    state: BeaconState, epoch: Epoch, aggregate: Attestation
) -> set[ValidatorIndex]:
    """
    Return the validators marked in the ``aggregation_bits`` of ``aggregate``,
    which concatenates the attestation committees marked in its
    ``committee_bits`` for ``epoch``.
    """
    participants: set[ValidatorIndex] = set()
    committee_offset = 0
    for committee_index in get_committee_indices(aggregate.committee_bits):
        committee = get_attestation_committee(state, epoch, committee_index)
        for i, validator_index in enumerate(committee):
            if aggregate.aggregation_bits[committee_offset + i]:
                participants.add(validator_index)
        committee_offset += len(committee)
    return participants
```

#### New `is_last_ac_snapshot_dynasty`

```python
def is_last_ac_snapshot_dynasty(dynasty: Dynasty) -> bool:
    return dynasty % AC_SNAPSHOT_CYCLE_LENGTH == AC_SNAPSHOT_CYCLE_LENGTH - 1
```

#### New `compute_ac_seat_indices`

For dynasty `d` and cycle length `C`, the caller supplies snapshots numbered
`d // C` and `d // C + 1` as `old_snapshot` and `new_snapshot`, respectively.
The boundary index is `(d % C) * HEAD_VOTE_SEATS_PER_DYNASTY`. Seat indices
below it use the newer snapshot; seat indices at or above it use the older
snapshot. Storage uses the snapshot number modulo three. Draws use the full
number, so seats staying with a snapshot retain their draws for the same slot
across a rollover. The returned sequence retains one entry per winning ticket,
including repeated seat indices.

```python
def compute_ac_seat_indices(
    old_snapshot: ACSnapshot,
    new_snapshot: ACSnapshot,
    dynasty: Dynasty,
    slot: Slot,
    validator_index: ValidatorIndex,
    secret: Bytes32,
) -> Sequence[Uint64]:
    snapshot_number = Uint64(dynasty // AC_SNAPSHOT_CYCLE_LENGTH)
    snapshot_boundary_index = (dynasty % AC_SNAPSHOT_CYCLE_LENGTH) * HEAD_VOTE_SEATS_PER_DYNASTY
    old_seat_indices = compute_ac_snapshot_seat_indices(
        old_snapshot, snapshot_number, slot, validator_index, secret
    )
    seat_indices = [
        seat_index for seat_index in old_seat_indices if seat_index >= snapshot_boundary_index
    ]
    if snapshot_boundary_index > 0:
        new_seat_indices = compute_ac_snapshot_seat_indices(
            new_snapshot, snapshot_number + 1, slot, validator_index, secret
        )
        seat_indices.extend(
            seat_index for seat_index in new_seat_indices if seat_index < snapshot_boundary_index
        )
    return seat_indices
```

#### New `compute_ac_ticket_weight`

```python
def compute_ac_ticket_weight(
    snapshots: ACSnapshots,
    dynasty: Dynasty,
    slot: Slot,
    validator_index: ValidatorIndex,
    secret: Bytes32,
) -> Uint64:
    snapshot_number = Uint64(dynasty // AC_SNAPSHOT_CYCLE_LENGTH)
    old_index = snapshot_number % len(snapshots)
    seat_indices = compute_ac_seat_indices(
        snapshots[old_index],
        snapshots[(old_index + 1) % len(snapshots)],
        dynasty,
        slot,
        validator_index,
        secret,
    )
    return Uint64(len(seat_indices))
```

#### New `get_head_vote_weight`

Validator duties use the voting head's post-state and the full duty slot,
including when the head is older than the duty. Block inclusion uses the
including chain's dynasty at the end of the duty slot, carried forward over
empty slots. A duty before the previous dynasty has no weight for inclusion.
Fork-choice tallies use the node's highest known dynasty instead.

The draft uses the registered RANDAO tree. A proposer reveal also reveals the
proposer's AC opening for that slot, and an AC vote reveals the voter's RANDAO
secret for that slot. The sampler uses the authenticated secret, whose leaf
commitment is checked by `is_valid_vrf_proof`. The commitment itself can appear
in another slot's proof and is not the lottery input.

```python
def get_head_vote_weight(
    state: BeaconState, slot: Slot, validator_index: ValidatorIndex, proof: VRFProof
) -> Uint64:
    if compute_epoch_at_slot(slot) < EIP8453_FORK_EPOCH:
        return Uint64(0)
    if validator_index >= len(state.validators):
        return Uint64(0)
    if slot < state.previous_dynasty_start_slot:
        return Uint64(0)
    if not is_valid_vrf_proof(state, validator_index, slot, proof):
        return Uint64(0)

    dynasty = state.dynasty if slot >= state.dynasty_start_slot else state.dynasty - 1
    return compute_ac_ticket_weight(state.ac_snapshots, dynasty, slot, validator_index, proof[0])
```

#### New `get_validator_weight`

*Note*: A validator's weight is its current effective balance in increments,
multiplied by `EJECTION_INACTIVITY_SCORE**2 - inactivity_score**2`. The weight
reaches zero at `EJECTION_INACTIVITY_SCORE` and is at most `2**43`.

```python
def get_validator_weight(state: BeaconState, index: ValidatorIndex) -> Uint64:
    """
    Return the weight of the validator at ``index`` in finality gadget quorums.
    """
    increments = Uint64(state.validators[index].effective_balance // EFFECTIVE_BALANCE_INCREMENT)
    inactivity_score = min(state.inactivity_scores[index], EJECTION_INACTIVITY_SCORE)
    inactivity_weight = (
        EJECTION_INACTIVITY_SCORE * EJECTION_INACTIVITY_SCORE - inactivity_score * inactivity_score
    )
    return increments * inactivity_weight
```

#### New `get_total_weight`

```python
def get_total_weight(state: BeaconState, indices: set[ValidatorIndex]) -> Uint64:
    """
    Return the combined weight of the ``indices``.
    """
    total_weight = Uint64(0)
    for index in indices:
        total_weight += get_validator_weight(state, index)
    return total_weight
```

#### New `get_participating_weight`

```python
def get_participating_weight(state: BeaconState, participation: HeightParticipation) -> Uint64:
    """
    Return the combined weight of the active and unslashed validators marked in
    ``participation``.
    """
    participating_indices: set[ValidatorIndex] = set()
    for index in get_active_validator_indices(state, get_current_epoch(state)):
        if participation[index] and not state.validators[index].slashed:
            participating_indices.add(index)
    return get_total_weight(state, participating_indices)
```

#### Modified `get_finality_delay`

*Note*: The function `get_finality_delay` is rewritten to measure the delay in
rounds. The finality gadget can finalize a block of the current round, so the
delay stops at zero rather than going negative.

```python
def get_finality_delay(state: BeaconState) -> Round:
    previous_round = get_previous_round(state)
    finalized_round = compute_round_at_slot(state.finalized_slot)
    if finalized_round > previous_round:
        return Round(0)
    return previous_round - finalized_round
```

#### New `get_round_base_reward_per_increment`

```python
def get_round_base_reward_per_increment(state: BeaconState) -> Gwei:
    total_balance_root = integer_squareroot(get_total_active_balance(state))
    return EFFECTIVE_BALANCE_INCREMENT * ROUND_REWARD_FACTOR // total_balance_root
```

#### New `get_fg_rewards`

Return the attester's and the including proposer's rewards before the fixed
penalty. For a vote included `d >= 1` slots after its first inclusion slot, let
`r = (7/8) * (23/24)**(d - 1)` and `x = (d - 1) / (FG_REWARD_WINDOW - 1)`. The
attester retains `r` of its reward and the proposer `2**(-d) + x * r / 4`, both
multiplied by the taper `(1 - x**3)**3`. A vote whose attester reward rounds to
zero earns neither payment.

```python
def get_fg_rewards(base_reward: Gwei, delay: Slot, timeout: bool = False) -> tuple[Gwei, Gwei]:
    if delay >= FG_REWARD_WINDOW:
        return Gwei(0), Gwei(0)
    gross = Uint256(base_reward) * (1 if timeout else 2)
    attester = gross * Uint256(FG_ATTESTER_WEIGHT)
    proposer = gross * Uint256(FG_PROPOSER_WEIGHT)
    denominator = Uint256(WEIGHT_DENOMINATOR)
    if delay > 0:
        elapsed = Uint256(delay - 1)
        span = Uint256(FG_REWARD_WINDOW - 1)
        taper = (span**3 - elapsed**3) ** 3
        retention_num = 7 * 23**elapsed
        retention_den = 8 * 24**elapsed
        halvings = 2 ** Uint256(delay)
        scale = 4 * span * halvings
        attester *= taper * retention_num * scale
        proposer *= taper * (4 * span * retention_den + elapsed * retention_num * halvings)
        denominator *= span**9 * retention_den * scale
    attester_reward = Gwei(attester // denominator)
    if attester_reward == 0:
        return Gwei(0), Gwei(0)
    return attester_reward, Gwei((proposer + denominator - 1) // denominator)
```

### Beacon state mutators

#### New `process_fg_rewards`

Return whether `data` earned a reward or recorded activity for an earlier voting
slot. A vote included in its own voting slot only records activity for that
slot. A reward first earned during the validator's next voting slot also carries
into that slot's duties: the progress reward if the target is the same, and the
finality reward if the same pair is still pending. The target vote and finality
vote flags are set in every record where the vote counts, including the record
of the current slot.

```python
def process_fg_rewards(
    state: BeaconState, data: AttestationData, indices: Sequence[ValidatorIndex], epoch: Epoch
) -> bool:
    current = state.reward_history[state.slot % len(state.reward_history)]
    current_positions = get_fg_duty_positions(state, state.slot)
    recorded = False
    proposer_reward = Gwei(0)
    finality_counted = is_valid_attestation_data(state, data) and any(
        pending.checkpoint == data.finality for pending in state.pending_finality
    )
    for age in range(min(FG_REWARD_WINDOW, state.slot) + 1):
        voting_slot = state.slot - age
        row = state.reward_history[voting_slot % len(state.reward_history)]
        if len(row.flags) == 0 or epoch < row.finalized_epoch:
            continue
        components = []
        if data.target == row.target:
            components.append(PROGRESS_FLAG_INDEX)
        if row.finality != HeightCheckpoint.empty() and data.finality == row.finality:
            components.append(FINALITY_FLAG_INDEX)
        if not components:
            continue
        counted = ParticipationFlags(0)
        if (
            data.target == row.target
            and not data.timeout
            and (data.target == state.target_checkpoint or row.late_target)
        ):
            counted = add_flag(counted, TARGET_VOTE_FLAG_INDEX)
        if FINALITY_FLAG_INDEX in components and finality_counted:
            counted = add_flag(counted, FINALITY_VOTE_FLAG_INDEX)
        positions = current_positions if age == 0 else get_fg_duty_positions(state, voting_slot)
        for index in indices:
            pos = positions.get(index)
            if pos is None or state.validators[index].slashed:
                continue
            flags = row.flags[pos]
            if data.target == row.target and not (
                has_flag(flags, ACTIVITY_FLAG_INDEX) or has_flag(flags, PROGRESS_FLAG_INDEX)
            ):
                row.flags[pos] = add_flag(row.flags[pos], ACTIVITY_FLAG_INDEX)
                recorded |= age > 0
            row.flags[pos] |= counted
            if age == 0:
                continue
            delay = Slot(age - 1)
            base = Gwei(row.increments[pos]) * row.reward_per_increment
            for component in components:
                if has_flag(row.flags[pos], component):
                    continue
                timeout = component == PROGRESS_FLAG_INDEX and bool(data.timeout)
                attester, proposer = get_fg_rewards(base, delay, timeout)
                if attester == 0:
                    continue
                flags = add_flag(ParticipationFlags(0), component)
                if timeout:
                    flags = add_flag(flags, TIMEOUT_REWARD_FLAG_INDEX)
                row.flags[pos] |= flags
                recorded = True
                if delay > 0:
                    increase_balance(state, index, attester)
                    proposer_reward += proposer
                if not has_flag(state.rewarded_flags[index], component) and (
                    (component == PROGRESS_FLAG_INDEX and data.target == current.target)
                    or (component == FINALITY_FLAG_INDEX and data.finality == current.finality)
                ):
                    state.rewarded_flags[index] |= flags
                    current_pos = current_positions.get(index)
                    if current_pos is not None:
                        current.flags[current_pos] |= flags
    if proposer_reward > 0:
        increase_balance(state, get_beacon_proposer_index(state), proposer_reward)
    return recorded
```

## Beacon chain state transition function

### Modified `state_transition`

*Note*: The upgraded state of the last block before the EIP8453 fork is already
at the fork slot, where the first block after the fork can be. Slots are
processed only up to the block's slot.

```python
def state_transition(
    state: BeaconState, signed_block: SignedBeaconBlock, validate_result: bool = True
) -> None:
    block = signed_block.message
    # [Modified in EIP8453]
    # Process slots (including those with no blocks) since block
    if state.slot < block.slot:
        process_slots(state, block.slot)
    # Verify signature
    if validate_result:
        assert verify_block_signature(state, signed_block)
    # Process block
    process_block(state, block)
    # Verify state root
    if validate_result:
        assert block.state_root == hash_tree_root(state)
```

### Modified `process_slots`

```python
def process_slots(state: BeaconState, slot: Slot) -> None:
    assert state.slot < slot
    while state.slot < slot:
        process_slot(state)
        # Process epoch on the start slot of the next epoch
        if (state.slot + 1) % SLOTS_PER_EPOCH == 0:
            process_epoch(state)
        state.slot = state.slot + 1
        # [New in EIP8453]
        open_fg_duties(state)
```

### Modified `process_slot`

*Note*: The block that moves the chain to a new height is the target of that
height, and a post-state cannot contain the root of its own block. So
`advance_height` leaves the root of `target_checkpoint` empty, and the next
`process_slot` fills it in, as it does for the state root of
`latest_block_header`.

```python
def process_slot(state: BeaconState) -> None:
    slot_index = state.slot % SLOTS_PER_HISTORICAL_ROOT
    # Cache state root
    previous_state_root = hash_tree_root(state)
    state.state_roots[slot_index] = previous_state_root
    # Cache latest block header state root
    if state.latest_block_header.state_root == Bytes32():
        state.latest_block_header.state_root = previous_state_root
    # Cache block root
    previous_block_root = hash_tree_root(state.latest_block_header)
    state.block_roots[slot_index] = previous_block_root
    # [New in EIP8453]
    # Cache target checkpoint root
    if state.target_checkpoint.root == Root():
        state.target_checkpoint.root = previous_block_root
    # [New in EIP8453]
    settle_fg_slot(state)
    # [New in EIP8453]
    process_inactivity_updates(state)
    # Unset the next payload availability
    next_slot_index = (state.slot + 1) % SLOTS_PER_HISTORICAL_ROOT
    state.execution_payload_availability[next_slot_index] = Boolean(False)
```

### Slot incentive processing

#### New `settle_fg_slot`

A missed block still charges the slot's proposer and pays the attesters whose
votes carried forward.

```python
def settle_fg_slot(state: BeaconState) -> None:
    if state.slot == 0:
        return
    voting_slot = state.slot - 1
    slot_index = voting_slot % len(state.reward_history)
    row = state.reward_history[slot_index]
    if len(row.flags) == 0:
        return
    component_count = 1 + int(row.finality != HeightCheckpoint.empty())
    produced = state.latest_block_header.slot == state.slot
    proposer = get_beacon_proposer_index(state)
    proposer_earned, proposer_penalty = Gwei(0), Gwei(0)
    for index, pos in get_fg_duty_positions(state, voting_slot).items():
        if state.validators[index].slashed:
            continue
        base = Gwei(row.increments[pos]) * row.reward_per_increment
        attester_gross, proposer_gross = get_fg_rewards(base, Slot(0))
        if attester_gross == 0:
            continue
        # A prompt timeout covers each party's penalty.
        attester_half, proposer_half = get_fg_rewards(base, Slot(0), timeout=True)
        flags = row.flags[pos]
        paid = int(has_flag(flags, PROGRESS_FLAG_INDEX)) + int(has_flag(flags, FINALITY_FLAG_INDEX))
        timeouts = int(has_flag(flags, TIMEOUT_REWARD_FLAG_INDEX))
        full = paid - timeouts
        earned = attester_gross * full + attester_half * timeouts
        penalty = attester_half * component_count
        if index == proposer:
            proposer_earned += earned
            proposer_penalty += penalty
        else:
            increase_balance(state, index, earned)
            decrease_balance(state, index, penalty)
        if produced:
            proposer_earned += proposer_gross * full + proposer_half * timeouts
        proposer_penalty += proposer_half * component_count
    increase_balance(state, proposer, proposer_earned)
    decrease_balance(state, proposer, proposer_penalty)
```

#### New `open_fg_duties`

A vote already rewarded for the same target or finality pair carries forward and
earns the first-slot reward again each round. A timeout carries forward at the
timeout rate. A vote already counted for the same target or finality pair keeps
its vote flag.

```python
def open_fg_duties(state: BeaconState) -> None:
    finality = state.justified_checkpoint
    if finality.height <= state.finalized_checkpoint.height:
        finality = HeightCheckpoint.empty()
    previous = state.reward_history[get_previous_fg_duty_slot(state) % len(state.reward_history)]
    row = FinalityRewardSlot(
        target=state.target_checkpoint.copy(),
        finality=finality.copy(),
        new_target=Boolean(previous.target != state.target_checkpoint),
        new_finality=Boolean(previous.finality != finality),
        late_target=Boolean(False),
        finalized_epoch=compute_epoch_at_slot(state.finalized_slot),
        reward_per_increment=get_round_base_reward_per_increment(state),
        increments=EffectiveBalanceIncrements(),
        flags=RoundParticipation(),
    )
    for index in get_fg_duty_positions(state, state.slot):
        validator = state.validators[index]
        increments = validator.effective_balance // EFFECTIVE_BALANCE_INCREMENT
        row.increments.append(Uint16(increments))
        flags = state.rewarded_flags[index]
        if state.progress_participation[index]:
            flags = add_flag(flags, ACTIVITY_FLAG_INDEX)
        if state.target_participation[index]:
            flags = add_flag(flags, TARGET_VOTE_FLAG_INDEX)
        for pending in state.pending_finality:
            if pending.checkpoint == finality and pending.participation[index]:
                flags = add_flag(flags, FINALITY_VOTE_FLAG_INDEX)
        if finality == HeightCheckpoint.empty():
            flags &= ~add_flag(ParticipationFlags(0), FINALITY_FLAG_INDEX)
        row.flags.append(flags)
    state.reward_history[state.slot % len(state.reward_history)] = row
```

#### Modified `process_inactivity_updates`

Update each assigned validator once its inclusion window has closed. This keeps
score changes in assignment order when several rounds have outstanding duties.

The score increases when the height vote is missing. It also increases at the
validator's first voting slot for a target if the target vote flag is missing,
and at its first voting slot for a finality pair if the pair is missing. The
pair is missing if the finality vote flag is not set, unless the pair earned its
reward and its justification has been finalized. At later voting slots for the
same target or pair, a missing flag or pair leaves the score unchanged.
Otherwise the score falls, by `INACTIVITY_SCORE_RECOVERY_RATE`, or by one point
while finality is delayed.

```python
def process_inactivity_updates(state: BeaconState) -> None:
    if state.slot < FG_REWARD_WINDOW:
        return
    voting_slot = state.slot - FG_REWARD_WINDOW
    row = state.reward_history[voting_slot % len(state.reward_history)]
    if len(row.flags) == 0:
        return
    recovery_rate = INACTIVITY_SCORE_RECOVERY_RATE
    if is_in_inactivity_leak(state):
        recovery_rate = Uint64(1)
    pair_finalized = row.finality.height <= state.finalized_checkpoint.height
    for index, pos in get_fg_duty_positions(state, voting_slot).items():
        flags = row.flags[pos]
        voted = has_flag(flags, PROGRESS_FLAG_INDEX) or has_flag(flags, ACTIVITY_FLAG_INDEX)
        missed_target = not has_flag(flags, TARGET_VOTE_FLAG_INDEX)
        missed_finality = row.finality != HeightCheckpoint.empty() and not (
            has_flag(flags, FINALITY_VOTE_FLAG_INDEX)
            or (pair_finalized and has_flag(flags, FINALITY_FLAG_INDEX))
        )
        if (
            not voted
            or state.validators[index].slashed
            or (missed_target and row.new_target)
            or (missed_finality and row.new_finality)
        ):
            state.inactivity_scores[index] += INACTIVITY_SCORE_BIAS
            if state.inactivity_scores[index] >= EJECTION_INACTIVITY_SCORE:
                initiate_validator_exit(state, index)
        elif not missed_target and not missed_finality:
            state.inactivity_scores[index] = saturating_sub(
                state.inactivity_scores[index], recovery_rate
            )
```

*Note*: A timeout does not help justify the target, and a missing finality pair
does not help finalize, so neither lets the score fall. A validator's signing
record can force both: it sends a timeout if it has voted for another target at
that height, and it sends no finality pair for a justification at that height.
Its score then increases once for the height and once for the justification, not
in every round. While finality is delayed, a clean round takes back one point,
so that validators taking turns cannot cancel four increases with one clean
round.

*Note*: A validator gains `INACTIVITY_SCORE_BIAS` points for each missed height
vote once its inclusion window closes. Its weight falls with the square of its
score. The table below shows the weight of a validator that was fully active and
then stays offline. Weights are shown as a percentage of full weight. The
inactivity score itself affects voting weight. Ordinary missed-duty deductions
also apply. When the weight reaches zero, the validator is force-exited and
keeps its stake.

| Rounds offline | Inactivity score | Voting weight |
| -------------: | ---------------: | ------------: |
|              0 |                0 |       100.00% |
|          1,024 |            4,096 |        99.61% |
|          2,048 |            8,192 |        98.44% |
|          3,072 |           12,288 |        96.48% |
|          4,096 |           16,384 |        93.75% |
|          5,120 |           20,480 |        90.23% |
|          6,144 |           24,576 |        85.94% |
|          7,168 |           28,672 |        80.86% |
|          8,192 |           32,768 |        75.00% |
|          9,216 |           36,864 |        68.36% |
|         10,240 |           40,960 |        60.94% |
|         11,264 |           45,056 |        52.73% |
|         12,288 |           49,152 |        43.75% |
|         13,312 |           53,248 |        33.98% |
|         14,336 |           57,344 |        23.44% |
|         15,360 |           61,440 |        12.11% |
|         16,384 |           65,536 |         0.00% |

### Epoch processing

#### Modified `process_epoch`

```python
def process_epoch(state: BeaconState) -> None:
    # [Modified in EIP8453]
    # Removed `process_justification_and_finalization`
    # [Modified in EIP8453]
    # Removed `process_inactivity_updates`
    # [Modified in EIP8453]
    # Removed `process_rewards_and_penalties`
    process_registry_updates(state)
    process_slashings(state)
    process_eth1_data_reset(state)
    process_pending_deposits(state)
    process_pending_consolidations(state)
    process_builder_pending_payments(state)
    process_effective_balance_updates(state)
    process_slashings_reset(state)
    process_randao_mixes_reset(state)
    process_historical_summaries_update(state)
    # [Modified in EIP8453]
    # Removed `process_participation_flag_updates`
    process_proposer_lookahead(state)
    process_ptc_window(state)
    process_aggregation_committee_window(state)
    # [New in EIP8453]
    process_ac_snapshot_seed_update(state)
    process_preregistration_expiry(state)
```

#### Modified `process_builder_pending_payments`

*Note*: The function `process_builder_pending_payments` is rewritten to weigh
payments by the head votes recorded in `head_vote_participation`.

```python
def process_builder_pending_payments(state: BeaconState) -> None:
    """
    Processes the builder pending payments from the previous epoch.
    """
    for index in range(SLOTS_PER_EPOCH):
        payment = state.builder_pending_payments[index]
        if payment.withdrawal.amount == 0:
            continue
        if has_builder_payment_quorum(state.head_vote_participation[index]):
            state.builder_pending_withdrawals.append(payment.withdrawal)

    old_payments = state.builder_pending_payments[SLOTS_PER_EPOCH:]
    state.builder_pending_payments[:SLOTS_PER_EPOCH] = old_payments
    new_payments = [BuilderPendingPayment.empty() for _ in range(SLOTS_PER_EPOCH)]
    state.builder_pending_payments[SLOTS_PER_EPOCH:] = new_payments

    old_participation = state.head_vote_participation[SLOTS_PER_EPOCH:]
    state.head_vote_participation[:SLOTS_PER_EPOCH] = old_participation
    new_participation = [HeadVotePaymentVoters() for _ in range(SLOTS_PER_EPOCH)]
    state.head_vote_participation[SLOTS_PER_EPOCH:] = new_participation
```

#### New `get_ac_weights`

```python
def get_ac_weights(state: BeaconState, epoch: Epoch) -> ACWeights:
    return ACWeights(
        data=[
            Uint16(v.effective_balance // EFFECTIVE_BALANCE_INCREMENT)
            if is_active_validator(v, epoch) and not v.slashed
            else Uint16(0)
            for v in state.validators
        ]
    )
```

#### New `process_ac_snapshot_seed_update`

Seal at the end of `snapshot.seed_epoch`, the first full epoch after capture,
using that epoch's completed RANDAO mix. A slashing before capture can change
which weights are recorded. In the last slot of the capture epoch, the block's
RANDAO reveal runs before capture, so that epoch's completed mix may already be
known when the weights are fixed.

```python
def process_ac_snapshot_seed_update(state: BeaconState) -> None:
    if not is_last_ac_snapshot_dynasty(state.dynasty):
        return
    epoch = get_current_epoch(state)
    snapshot = state.ac_snapshots[compute_next_ac_snapshot_index(state.dynasty)]
    if epoch == snapshot.seed_epoch:
        snapshot.seed = get_randao_mix(state, snapshot.seed_epoch)
```

#### Modified `process_pending_deposits`

```python
def process_pending_deposits(state: BeaconState) -> None:
    next_epoch = get_current_epoch(state) + 1
    # Deposits still consume the activation-only churn budget in Gloas.
    available_for_processing = state.deposit_balance_to_consume + get_activation_churn_limit(state)
    processed_amount = 0
    next_deposit_index = 0
    deposits_to_postpone = []
    is_churn_limit_reached = False

    for deposit in state.pending_deposits:
        # [Modified in EIP8453]
        # Check if deposit has been finalized, otherwise, stop processing.
        if deposit.slot > state.finalized_slot:
            break

        # Check if number of processed deposits has not reached the limit, otherwise, stop processing.
        if next_deposit_index >= MAX_PENDING_DEPOSITS_PER_EPOCH:
            break

        # Read validator state
        is_validator_exited = False
        is_validator_withdrawn = False
        # [Modified in PQ]
        pubkey = compute_deposit_pubkey(deposit.pubkey)
        validator_pubkeys = [validator.pubkey for validator in state.validators]
        if pubkey in validator_pubkeys:
            validator = state.validators[ValidatorIndex(validator_pubkeys.index(pubkey))]
            is_validator_exited = validator.exit_epoch < FAR_FUTURE_EPOCH
            is_validator_withdrawn = validator.withdrawable_epoch < next_epoch

        # [Modified in PQ]
        if is_validator_withdrawn or is_legacy_pubkey(deposit.pubkey):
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

### Block processing

#### Modified `process_block`

*Note*: The height events of a block are processed once, after all of its
attestations.

```python
def process_block(state: BeaconState, block: BeaconBlock) -> None:
    parent_slot = state.latest_block_header.slot
    process_parent_execution_payload(state, block)
    process_block_header(state, block)
    process_withdrawals(state)
    process_execution_payload_bid(state, block.body.signed_execution_payload_bid)
    process_randao(state, block.body)
    process_eth1_data(state, block.body)
    process_operations(state, block.body, parent_slot)
    # [New in EIP8453]
    process_height_events(state)
```

#### Operations

##### Modified `process_operations`

```python
def process_operations(
    state: BeaconState,
    body: BeaconBlockBody,
    parent_slot: Slot,
) -> None:
    assert len(body.deposits) == 0

    def for_ops(operations: Sequence[Any], fn: Callable[..., None], *args: Any) -> None:
        for operation in operations:
            fn(state, operation, *args)

    assert len(body.proposer_slashings) <= MAX_PROPOSER_SLASHINGS
    assert len(body.attester_slashings) <= MAX_ATTESTER_SLASHINGS_ELECTRA
    assert len(body.attestations) <= MAX_ATTESTATIONS_PQ
    # [New in EIP8453]
    assert len(body.head_votes) <= MAX_HEAD_VOTES
    assert sum(len(vote.credentials) for vote in body.head_votes) <= 2 * HEAD_VOTE_COMMITTEE_SIZE
    # [New in EIP8453]
    assert is_valid_head_vote_declarations(body, state.slot)

    for_ops(body.proposer_slashings, process_proposer_slashing)
    for_ops(body.attester_slashings, process_attester_slashing)
    # [Modified in EIP8453]
    for_ops(body.attestations, process_attestation)
    # [New in EIP8453]
    for_ops(body.head_votes, process_head_vote)
    process_stark(state, body)
    # [New in EIP8453]
    process_head_vote_rewards(state, body.head_votes, parent_slot)
```

##### Modified `process_stark`

*Note*: The block's `proof` proves the XMSS statements of its attestations,
followed by those of its head votes. Head vote VRF openings are verified in
`process_head_vote`; aggregating them requires LeanVM support for the Keccak-256
opening statement.

```python
def process_stark(state: BeaconState, body: BeaconBlockBody) -> None:
    statements = []
    for attestation in body.attestations:
        statements.extend(get_attestation_statements(state, attestation))
    for vote in body.head_votes:
        statements.append(get_head_vote_statement(state, vote))
    assert stark_verify_aggregates(statements, body.proof)
```

##### Attestations

###### Modified `process_attestation`

A live attestation names the current target, or the previous target with a
pending finality pair. Its committee epoch must match the epoch of that target.
Any other attestation is valid only if it earns a reward or records activity for
a duty in the reward window. A duty accepts committee epochs from the finalized
epoch recorded at its assignment. Clients can check for a matching duty before
looking up the committees.

A timeout earns the lower progress reward. A finality pair in the same
attestation still earns its full reward at that delay.

```python
def process_attestation(state: BeaconState, attestation: Attestation) -> None:
    data = attestation.data
    epoch = attestation.epoch
    assert is_well_formed_attestation_data(data)
    assert attestation.round <= get_current_round(state)
    assert epoch <= get_current_epoch(state)
    live = is_valid_attestation_data(state, data)
    if live:
        assert epoch == get_attestation_epoch(state, data)
    else:
        assert data.target.height < state.target_checkpoint.height
    assert is_valid_aggregation_bits(state, epoch, attestation)
    indices = sorted(get_attesting_indices(state, attestation))
    recorded = process_fg_rewards(state, data, indices, epoch)
    assert live or recorded
    if not live:
        return
    for index in indices:
        if not is_active_validator(state.validators[index], get_current_epoch(state)):
            continue
        for pending in state.pending_finality:
            if pending.checkpoint == data.finality:
                pending.participation[index] = Boolean(True)
        if data.target == state.target_checkpoint:
            state.progress_participation[index] = Boolean(True)
            if not data.timeout:
                state.target_participation[index] = Boolean(True)
```

##### Head votes

###### New `process_head_vote`

*Note*: The beacon state credits a distinct voter for the canonical block of the
duty slot until the payment reaches its target. The epoch window matches the two
epochs of payment participation kept in state. A vote must also belong to the
current or previous dynasty of the including block's entering state. Operations
run before dynasty advancement, so an entry block may include a duty from the
dynasty it makes ineligible for subsequent blocks. With a dynasty advance every
two slots, this gives votes three or four slots for inclusion, depending on the
duty slot. `process_stark` verifies the XMSS signatures; this operation checks
the raw VRF Merkle openings. Every eligible voter can count once toward payment
regardless of which seat indices they hold.

```python
def process_head_vote(state: BeaconState, vote: HeadVote) -> None:
    data = vote.data
    assert data.slot + MIN_ATTESTATION_INCLUSION_DELAY <= state.slot
    assert data.slot >= state.previous_dynasty_start_slot
    assert compute_epoch_at_slot(data.slot) in (get_previous_epoch(state), get_current_epoch(state))
    assert is_head_vote_payload_status_valid(state, data)

    indices = [credential.validator_index for credential in vote.credentials]
    assert len(indices) > 0
    assert indices == sorted(set(indices))
    for credential in vote.credentials:
        assert (
            get_head_vote_weight(state, data.slot, credential.validator_index, credential.proof) > 0
        )

    if is_head_vote_same_slot(state, data):
        if compute_epoch_at_slot(data.slot) == get_current_epoch(state):
            participation_index = SLOTS_PER_EPOCH + data.slot % SLOTS_PER_EPOCH
        else:
            participation_index = data.slot % SLOTS_PER_EPOCH
        participation = state.head_vote_participation[participation_index]
        for index in indices:
            if has_builder_payment_quorum(participation):
                break
            if index not in participation:
                participation.append(index)
```

###### New `process_head_vote_rewards`

Only head votes from the previous slot earn rewards. An attester whose votes in
the block disagree on the head or payload status earns nothing, while the
proposer still earns one inclusion reward for each of that attester's winning
tickets. A validator with several winning tickets earns once per ticket.

```python
def process_head_vote_rewards(state: BeaconState, head_votes: HeadVotes, parent_slot: Slot) -> None:
    timely_votes = [vote for vote in head_votes if vote.data.slot + 1 == state.slot]
    if len(timely_votes) == 0:
        return

    vote_slot = state.slot - 1
    correct_root = get_block_root_at_slot(state, vote_slot)
    if parent_slot == vote_slot:
        correct_status = PAYLOAD_STATUS_PENDING
    elif state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT]:
        correct_status = PAYLOAD_STATUS_FULL
    else:
        correct_status = PAYLOAD_STATUS_EMPTY
    correct_indices: set[ValidatorIndex] = set()
    other_indices: set[ValidatorIndex] = set()
    weights = {}
    for vote in timely_votes:
        indices = []
        for credential in vote.credentials:
            index = credential.validator_index
            indices.append(index)
            if index not in weights:
                weights[index] = get_head_vote_weight(state, vote_slot, index, credential.proof)
        if (
            vote.data.beacon_block_root == correct_root
            and vote.data.payload_status == correct_status
        ):
            correct_indices.update(indices)
        else:
            other_indices.update(indices)
    included_indices = correct_indices | other_indices
    rewarded_indices = correct_indices - other_indices

    active_increments = get_total_active_balance(state) // EFFECTIVE_BALANCE_INCREMENT
    total_base_rewards = get_round_base_reward_per_increment(state) * active_increments
    divisor = WEIGHT_DENOMINATOR * Uint64(SLOTS_PER_ROUND) * HEAD_VOTE_COMMITTEE_SIZE
    attester_reward = total_base_rewards * HEAD_VOTE_ATTESTER_WEIGHT // divisor
    proposer_reward = total_base_rewards * HEAD_VOTE_PROPOSER_WEIGHT // divisor

    for index in rewarded_indices:
        if not state.validators[index].slashed:
            increase_balance(state, index, attester_reward * weights[index])
    included_tickets = sum(weights[index] for index in included_indices)
    increase_balance(state, get_beacon_proposer_index(state), proposer_reward * included_tickets)
```

##### Deposit requests

###### Modified `add_validator_to_registry`

```python
def add_validator_to_registry(
    state: BeaconState,
    pubkey: XMSSPubkey,
    vrf_root: Root,
    withdrawal_credentials: Bytes32,
    amount: Gwei,
) -> None:
    index = get_index_for_new_validator(state)
    validator = get_validator_from_deposit(pubkey, vrf_root, withdrawal_credentials, amount)
    set_or_append_list(state.validators, index, validator)
    set_or_append_list(state.balances, index, amount)
    set_or_append_list(state.inactivity_scores, index, Uint64(0))
    # [New in EIP8453]
    set_or_append_list(state.rewarded_flags, index, ParticipationFlags(0b0000_0000))
    # [New in EIP8453]
    set_or_append_list(state.target_participation, index, Boolean(False))
    # [New in EIP8453]
    set_or_append_list(state.progress_participation, index, Boolean(False))
    # [New in EIP8453]
    for pending in state.pending_finality:
        set_or_append_list(pending.participation, index, Boolean(False))
```

#### Height events

##### New `is_previous_height_justified`

```python
def is_previous_height_justified(state: BeaconState) -> bool:
    """
    Check if the chain entered the current height by justifying the previous one.
    """
    justified_height = state.justified_checkpoint.height
    return justified_height > 0 and justified_height + 1 == state.target_checkpoint.height
```

##### New `process_height_events`

*Note*: A target quorum justifies the current height only if the previous height
is not justified or is already finalized. Otherwise the height waits for its
predecessor, and a quorum of progress flags can still advance it after the
timeout delay.

Late finality pairs can finalize a checkpoint without opening a height; the
dynasty check runs only when a height opens.

```python
def process_height_events(state: BeaconState) -> None:
    # Finalize the highest pending justification with a quorum
    for pending in state.pending_finality:
        if has_quorum(state, pending.participation):
            state.finalized_checkpoint = pending.checkpoint
            state.finalized_slot = pending.slot
    state.pending_finality = PendingFinalities(
        data=[
            pending
            for pending in state.pending_finality
            if pending.checkpoint.height > state.finalized_checkpoint.height
        ]
    )

    if has_quorum(state, state.target_participation) and (
        not is_previous_height_justified(state)
        or state.finalized_checkpoint.height == state.justified_checkpoint.height
    ):
        state.justified_checkpoint = state.target_checkpoint
        # Keep only the newest pending justifications
        if len(state.pending_finality) == PENDING_FINALITY_WINDOW:
            state.pending_finality = state.pending_finality[1:]
        state.pending_finality.append(
            PendingFinality(
                checkpoint=state.target_checkpoint,
                slot=state.target_slot,
                participation=HeightParticipation(data=[Boolean(False)] * len(state.validators)),
            )
        )
    elif not (
        has_quorum(state, state.progress_participation)
        # Timeouts count only after the delay
        and state.slot >= state.target_slot + TIMEOUT_DELAY_SLOTS
    ):
        return

    advance_height(state)
```

##### New `advance_dynasty`

```python
def advance_dynasty(state: BeaconState) -> None:
    state.dynasty += 1
    state.previous_dynasty_start_slot = state.dynasty_start_slot
    state.dynasty_start_slot = state.slot
```

##### New `compute_next_ac_snapshot_index`

The ring entry that will become active at the next rollover.

```python
def compute_next_ac_snapshot_index(dynasty: Dynasty) -> Uint64:
    return (Uint64(dynasty // AC_SNAPSHOT_CYCLE_LENGTH) + 2) % 3
```

##### New `update_ac_snapshots`

At rollover, the third ring entry becomes the newest descriptor and the old
entry is retained for votes from the previous dynasty. Capture into the retired
entry on entry to the last dynasty of the cycle. Registry indices are
append-only on descendants of the capture block.

```python
def update_ac_snapshots(state: BeaconState) -> None:
    epoch = get_current_epoch(state)
    snapshots = state.ac_snapshots
    snapshots[compute_next_ac_snapshot_index(state.dynasty)] = ACSnapshot(
        weights=get_ac_weights(state, epoch), seed=Bytes32(), seed_epoch=epoch + 1
    )
```

##### New `is_dynasty_ready_to_advance`

Rollover requires a finalized block from after the next descriptor's seal.
Heights can advance while the last dynasty waits for that block.

```python
def is_dynasty_ready_to_advance(state: BeaconState) -> bool:
    # A finalized block at or after the entry slot belongs to this dynasty.
    if state.finalized_checkpoint.height == 0 or state.finalized_slot < state.dynasty_start_slot:
        return False

    if is_last_ac_snapshot_dynasty(state.dynasty):
        snapshot = state.ac_snapshots[compute_next_ac_snapshot_index(state.dynasty)]
        return compute_epoch_at_slot(state.finalized_slot) > snapshot.seed_epoch
    return True
```

##### New `advance_height`

```python
def advance_height(state: BeaconState) -> None:
    # A target vote for the closing height still counts when it is included
    # later if the height had a quorum of target votes, or if its voting slot is
    # the current slot
    target_quorum = has_quorum(state, state.target_participation)
    for age in range(min(FG_REWARD_WINDOW, state.slot) + 1):
        row = state.reward_history[(state.slot - age) % len(state.reward_history)]
        if row.target == state.target_checkpoint and (target_quorum or age == 0):
            row.late_target = Boolean(True)
    state.previous_target_checkpoint = state.target_checkpoint
    state.previous_target_slot = state.target_slot
    if state.target_checkpoint == state.justified_checkpoint:
        state.rewarded_flags = RoundParticipation(
            data=[ParticipationFlags(0)] * len(state.validators)
        )
    else:
        finality_flag = add_flag(ParticipationFlags(0), FINALITY_FLAG_INDEX)
        state.rewarded_flags = RoundParticipation(
            data=[flags & finality_flag for flags in state.rewarded_flags]
        )
    state.target_checkpoint = HeightCheckpoint(
        height=state.target_checkpoint.height + 1,
        # Filled in by the next ``process_slot``
        root=Root(),
    )
    state.target_slot = state.latest_block_header.slot
    state.target_participation = HeightParticipation(data=[Boolean(False)] * len(state.validators))
    state.progress_participation = HeightParticipation(
        data=[Boolean(False)] * len(state.validators)
    )

    if is_dynasty_ready_to_advance(state):
        advance_dynasty(state)
        if is_last_ac_snapshot_dynasty(state.dynasty):
            update_ac_snapshots(state)
```
