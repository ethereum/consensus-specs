# EIP8453 -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Fork to EIP8453](#fork-to-eip8453)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the fork choice store](#upgrading-the-fork-choice-store)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

EIP8453 activates decoupled consensus on a PQ chain. Validators and builders
retain their PQ registrations, keys, balances and pending execution requests.

## Configs

Warning: this configuration is not definitive.

| Name                   | Value                                 |
| ---------------------- | ------------------------------------- |
| `EIP8453_FORK_VERSION` | `Version("0xe1000000")`               |
| `EIP8453_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Fork to EIP8453

### Fork trigger

The fork is triggered at epoch `EIP8453_FORK_EPOCH`.

### Upgrading the fork choice store

When its clock reaches the start of the fork slot, and before it runs any
EIP8453 fork choice handler, gossip validation or duty, a node converts its PQ
fork choice store with
[`upgrade_store_to_eip8453`](./fork-choice/local-store.md#new-upgrade_store_to_eip8453).
Its justified and finalized checkpoints become the last finalized Casper FFG
checkpoint at height 0, matching the upgraded state. It keeps its blocks and
their post-states, and the post-states of blocks before the fork stay PQ states.
EIP8453 fork choice, gossip and duties read stored states through
[`get_block_state`](./fork-choice/local-store.md#new-get_block_state), which
upgrades a PQ state with `get_upgraded_state`. A block or execution payload
envelope for a block before the fork that arrives after the conversion is
processed with the PQ rules against the block's PQ state. Nodes stop serving and
validating the PQ gossip topics at the conversion, since PQ gossip validation
reads PQ fork choice checkpoints, and fetch blocks and execution payload
envelopes from before the fork that are still missing by request/response,
including `ExecutionPayloadEnvelopesByRoot`. Messages on the PQ topics after the
conversion are IGNOREd, not REJECTed, and peers that still propagate them are
not scored negatively.

### Upgrading the state

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == EIP8453_FORK_EPOCH`, an irregular state
change is made to upgrade to EIP8453.

*Note*: The finality gadget starts at height 0 from the last finalized Casper
FFG checkpoint, and the target of height 1 is the latest block before the
upgrade. Participation in the last epoch before the upgrade is not rewarded. The
first FG reward duties are assigned in the slot following the upgrade. That is
the first slot whose confirmation update can use EIP-8453 head votes.

AC starts at dynasty zero with snapshot boundary index zero. Snapshots zero and
one use the eligible weights at the fork and the completed pre-fork RANDAO mix
(the genesis mix at a genesis fork), with `seed_epoch` recording the epoch of
that mix. Their snapshot numbers distinguish their draws. The third entry
captures its first snapshot on entry to the last dynasty of the first cycle.

The AC bootstrap captures eligible weight from registered validators at the
fork. For a vote on a pre-fork head, the head's upgraded state authenticates the
voter and opening. The receiver checks admission against the current and
previous dynasties of its
[tally state](./fork-choice/available-chain.md#new-get_ac_tally_state) and
counts weight in its current dynasty only. Before the first accepted EIP8453
block, that state is the upgraded finalized state, which can have a different
bootstrap lottery from the voted head. Proposer and payload timeliness committee
lookahead retain their own requirements during epoch processing.

```python
def upgrade_to_eip8453(pre: pq.BeaconState) -> BeaconState:
    epoch = pq.get_current_epoch(pre)

    post = BeaconState(
        genesis_time=pre.genesis_time,
        genesis_validators_root=pre.genesis_validators_root,
        slot=pre.slot,
        fork=Fork(
            previous_version=pre.fork.current_version,
            current_version=EIP8453_FORK_VERSION,
            epoch=epoch,
        ),
        latest_block_header=pre.latest_block_header,
        block_roots=pre.block_roots,
        state_roots=pre.state_roots,
        historical_roots=pre.historical_roots,
        eth1_data=pre.eth1_data,
        eth1_data_votes=pre.eth1_data_votes,
        eth1_deposit_index=pre.eth1_deposit_index,
        validators=pre.validators,
        balances=pre.balances,
        randao_mixes=pre.randao_mixes,
        slashings=pre.slashings,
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
        inactivity_scores=pre.inactivity_scores,
        latest_block_hash=pre.latest_block_hash,
        next_withdrawal_index=pre.next_withdrawal_index,
        next_withdrawal_validator_index=pre.next_withdrawal_validator_index,
        historical_summaries=pre.historical_summaries,
        deposit_requests_start_index=pre.deposit_requests_start_index,
        deposit_balance_to_consume=pre.deposit_balance_to_consume,
        exit_balance_to_consume=pre.exit_balance_to_consume,
        earliest_exit_epoch=pre.earliest_exit_epoch,
        consolidation_balance_to_consume=pre.consolidation_balance_to_consume,
        earliest_consolidation_epoch=pre.earliest_consolidation_epoch,
        pending_deposits=pre.pending_deposits,
        pending_partial_withdrawals=pre.pending_partial_withdrawals,
        pending_consolidations=pre.pending_consolidations,
        proposer_lookahead=pre.proposer_lookahead,
        builders=pre.builders,
        next_withdrawal_builder_index=pre.next_withdrawal_builder_index,
        execution_payload_availability=pre.execution_payload_availability,
        builder_pending_payments=pre.builder_pending_payments,
        builder_pending_withdrawals=pre.builder_pending_withdrawals,
        latest_execution_payload_bid=pre.latest_execution_payload_bid,
        payload_expected_withdrawals=pre.payload_expected_withdrawals,
        ptc_window=pre.ptc_window,
        validator_preregistrations=pre.validator_preregistrations,
        builder_preregistrations=pre.builder_preregistrations,
        aggregation_committee_window=AggregationCommitteeWindow(),
        # [New in EIP8453]
        previous_target_checkpoint=HeightCheckpoint.empty(),
        # [New in EIP8453]
        target_checkpoint=HeightCheckpoint(
            height=Height(1),
            root=hash_tree_root(pre.latest_block_header),
        ),
        # [New in EIP8453]
        justified_checkpoint=HeightCheckpoint(
            height=Height(0),
            root=pre.finalized_checkpoint.root,
        ),
        # [New in EIP8453]
        finalized_checkpoint=HeightCheckpoint(
            height=Height(0),
            root=pre.finalized_checkpoint.root,
        ),
        # [New in EIP8453]
        previous_target_slot=Slot(0),
        # [New in EIP8453]
        target_slot=pre.latest_block_header.slot,
        # [New in EIP8453]
        finalized_slot=compute_start_slot_at_epoch(pre.finalized_checkpoint.epoch),
        # [New in EIP8453]
        target_participation=HeightParticipation(data=[Boolean(False)] * len(pre.validators)),
        # [New in EIP8453]
        progress_participation=HeightParticipation(data=[Boolean(False)] * len(pre.validators)),
        # [New in EIP8453]
        pending_finality=PendingFinalities(),
        # [New in EIP8453]
        head_vote_participation=HeadVoteParticipation(),
        # [New in EIP8453]
        dynasty=Dynasty(0),
        dynasty_start_slot=pre.slot,
        previous_dynasty_start_slot=pre.slot,
        ac_snapshots=ACSnapshots(),
        # [New in EIP8453]
        reward_history=FinalityRewardHistory(),
        # [New in EIP8453]
        rewarded_flags=RoundParticipation(data=[ParticipationFlags(0)] * len(pre.validators)),
    )

    # [New in EIP8453]
    weights = get_ac_weights(post, epoch)
    seed_epoch = epoch - 1 if epoch > GENESIS_EPOCH else GENESIS_EPOCH
    snapshot = ACSnapshot(
        weights=weights,
        seed=get_randao_mix(post, seed_epoch),
        seed_epoch=seed_epoch,
    )
    post.ac_snapshots[0] = snapshot
    post.ac_snapshots[1] = snapshot
    post.aggregation_committee_window = initialize_aggregation_committee_window(post)

    return post
```
