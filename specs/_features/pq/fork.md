# PQ -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [New `initialize_attesting_sets`](#new-initialize_attesting_sets)
- [Fork to PQ](#fork-to-pq)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

This document describes the process of the PQ upgrade.

## Configs

Warning: this configuration is not definitive.

| Name              | Value                                 |
| ----------------- | ------------------------------------- |
| `PQ_FORK_VERSION` | `Version("0xef000000")`               |
| `PQ_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Helpers

### New `initialize_attesting_sets`

*[New in PQ:EIP8558]*

*Note*: The core of the current epoch is its largest non-exiting candidates,
with no entry budget, and the next epoch keeps that core. Attesting sets have
`MIN_SEED_LOOKAHEAD` epochs of lookahead, so both epochs are computed here. Each
needs at least `SLOTS_PER_EPOCH` active, unslashed candidates, so that each
slot's committees can draw a PTC.

```python
def initialize_attesting_sets(state: BeaconState) -> None:
    """
    Set an empty attesting set for the epoch before the current one, if any,
    and compute the attesting sets of the current epoch and the next. Used to
    initialize the ``attesting_sets`` field in the beacon state at genesis and
    after forks.
    """
    epoch = get_current_epoch(state)
    if epoch > GENESIS_EPOCH:
        previous_epoch = Epoch(epoch - 1)
        state.attesting_sets[previous_epoch % ATTESTING_SET_EPOCHS] = AttestingSet(
            epoch=previous_epoch,
            core=AttestingSetIndices(),
            orbit=AttestingSetIndices(),
            orbit_candidate_count=Uint64(0),
            core_root=hash_tree_root(CoreMembers()),
        )
    eligible = {
        index
        for index in get_attesting_candidates(state, epoch)
        if state.validators[index].exit_epoch == FAR_FUTURE_EPOCH
    }
    ranked = sorted(eligible, key=lambda index: get_core_rank(state, epoch, index))
    upgrade_core = ranked[:CORE_SIZE]
    core_indices = set(upgrade_core)
    for next_epoch in (epoch, Epoch(epoch + 1)):
        orbit_candidates = [
            index
            for index in get_attesting_candidates(state, next_epoch)
            if index not in core_indices
        ]
        state.attesting_sets[next_epoch % ATTESTING_SET_EPOCHS] = AttestingSet(
            epoch=next_epoch,
            core=AttestingSetIndices(data=upgrade_core),
            orbit=AttestingSetIndices(
                data=compute_orbit_indices(state, next_epoch, orbit_candidates)
            ),
            orbit_candidate_count=Uint64(len(orbit_candidates)),
            core_root=hash_tree_root(compute_core_members(state, upgrade_core)),
        )
```

## Fork to PQ

### Fork trigger

The fork is triggered at epoch `PQ_FORK_EPOCH`.

### Upgrading the state

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == PQ_FORK_EPOCH`, an irregular state change
is made to upgrade to PQ.

*Note*: The proposers and the payload timeliness committees of the upgrade epoch
and the next are drawn again from the upgraded state, since committees are drawn
from the attesting sets and proposers from the attesting candidates.

```python
def upgrade_to_pq(pre: izar.BeaconState) -> BeaconState:
    epoch = izar.get_current_epoch(pre)

    post = BeaconState(
        genesis_time=pre.genesis_time,
        genesis_validators_root=pre.genesis_validators_root,
        slot=pre.slot,
        fork=Fork(
            previous_version=pre.fork.current_version,
            # [Modified in PQ]
            current_version=PQ_FORK_VERSION,
            epoch=epoch,
        ),
        latest_block_header=pre.latest_block_header,
        block_roots=pre.block_roots,
        state_roots=pre.state_roots,
        historical_roots=pre.historical_roots,
        validators=pre.validators,
        balances=pre.balances,
        randao_mixes=pre.randao_mixes,
        slashings=pre.slashings,
        previous_epoch_participation=pre.previous_epoch_participation,
        current_epoch_participation=pre.current_epoch_participation,
        justification_bits=pre.justification_bits,
        previous_justified_checkpoint=pre.previous_justified_checkpoint,
        current_justified_checkpoint=pre.current_justified_checkpoint,
        finalized_checkpoint=pre.finalized_checkpoint,
        inactivity_scores=pre.inactivity_scores,
        latest_block_hash=pre.latest_block_hash,
        next_withdrawal_index=pre.next_withdrawal_index,
        next_withdrawal_validator_index=pre.next_withdrawal_validator_index,
        historical_summaries=pre.historical_summaries,
        deposit_balance_to_consume=pre.deposit_balance_to_consume,
        exit_balance_to_consume=pre.exit_balance_to_consume,
        earliest_exit_epoch=pre.earliest_exit_epoch,
        consolidation_balance_to_consume=pre.consolidation_balance_to_consume,
        earliest_consolidation_epoch=pre.earliest_consolidation_epoch,
        pending_deposits=pre.pending_deposits,
        pending_partial_withdrawals=pre.pending_partial_withdrawals,
        pending_consolidations=pre.pending_consolidations,
        # [Modified in PQ:EIP8558]
        proposer_lookahead=ProposerLookahead(),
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
        # [New in PQ:EIP8558]
        attesting_sets=AttestingSets(),
        # [New in PQ:EIP8558]
        core_entry_balance=Gwei(0),
    )

    # [New in PQ:EIP8558]
    initialize_attesting_sets(post)

    # [New in PQ:EIP8558]
    lookahead: list[ValidatorIndex] = []
    for i in range(MIN_SEED_LOOKAHEAD + 1):
        lookahead.extend(get_beacon_proposer_indices(post, Epoch(epoch + i)))
    post.proposer_lookahead = ProposerLookahead(data=lookahead)

    # [New in PQ:EIP8558]
    for offset in range(SLOTS_PER_EPOCH, len(post.ptc_window)):
        slot = Slot(compute_start_slot_at_epoch(epoch) + offset - SLOTS_PER_EPOCH)
        post.ptc_window[offset] = compute_ptc(post, slot)

    return post
```
