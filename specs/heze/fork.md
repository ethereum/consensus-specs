# Heze -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Fork to Heze](#fork-to-heze)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

This document describes the process of the Heze upgrade.

## Configs

Warning: this configuration is not definitive.

| Name                | Value                                 |
| ------------------- | ------------------------------------- |
| `HEZE_FORK_VERSION` | `Version("0x08000000")`               |
| `HEZE_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Fork to Heze

### Fork trigger

The fork is triggered at epoch `HEZE_FORK_EPOCH`.

### Upgrading the state

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == HEZE_FORK_EPOCH`, an irregular state
change is made to upgrade to Heze.

*Note*: `latest_execution_payload_bid` is copied unchanged. Its
`execution_requests_root` may commit to the pre-fork `ExecutionRequests` type,
whose root differs from the extended type even for identical content. The
upgrade cannot recompute it because the state stores only the commitment.
Instead, `process_parent_execution_payload` verifies the execution requests of a
full pre-fork parent against `gloas.ExecutionRequests`.

*Note*: The sweep threshold of every existing compounding validator is set to
the default, `MAX_EFFECTIVE_BALANCE_ELECTRA`, regardless of what its credentials
carried before. This changes the withdrawal credentials of every compounding
validator.

```python
def upgrade_to_heze(pre: gloas.BeaconState) -> BeaconState:
    epoch = gloas.get_current_epoch(pre)

    post = BeaconState(
        genesis_time=pre.genesis_time,
        genesis_validators_root=pre.genesis_validators_root,
        slot=pre.slot,
        fork=Fork(
            previous_version=pre.fork.current_version,
            # [Modified in Heze]
            current_version=HEZE_FORK_VERSION,
            epoch=epoch,
        ),
        latest_block_header=pre.latest_block_header,
        block_roots=pre.block_roots,
        state_roots=pre.state_roots,
        historical_roots=pre.historical_roots,
        # [Modified in Heze:EIP8015]
        # Removed `eth1_data`
        # [Modified in Heze:EIP8015]
        # Removed `eth1_data_votes`
        # [Modified in Heze:EIP8015]
        # Removed `eth1_deposit_index`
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
        current_sync_committee=pre.current_sync_committee,
        next_sync_committee=pre.next_sync_committee,
        latest_block_hash=pre.latest_block_hash,
        next_withdrawal_index=pre.next_withdrawal_index,
        next_withdrawal_validator_index=pre.next_withdrawal_validator_index,
        historical_summaries=pre.historical_summaries,
        # [Modified in Heze:EIP8015]
        # Removed `deposit_requests_start_index`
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
        # [New in Heze:EIP8483]
        validator_pq_registrations=ValidatorPQRegistrations(),
        # [New in Heze:EIP8483]
        builder_pq_registrations=BuilderPQRegistrations(),
    )

    # [New in Heze:EIP8148]
    for validator in post.validators:
        if has_compounding_withdrawal_credential(validator):
            set_sweep_threshold(validator, MAX_EFFECTIVE_BALANCE_ELECTRA)

    return post
```
