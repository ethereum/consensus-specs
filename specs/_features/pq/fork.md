# PQ -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [New `merge_consolidation_registrations`](#new-merge_consolidation_registrations)
  - [New `compute_validators`](#new-compute_validators)
  - [New `compute_attester_records`](#new-compute_attester_records)
- [Fork to PQ](#fork-to-pq)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

This document describes the process of the PQ upgrade.

Validators and builders registered their XMSS public keys in Heze. Those
registrations stay in the state, and from the upgrade on every validator and
builder signature is verified against the registered key. Validators and
builders keep their indices and their BLS public keys, which name them in
execution layer requests.

A validator that did not register has no key to sign with. It is exited at the
upgrade and becomes withdrawable `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY`
epochs later, unless it was already due to become withdrawable sooner, or it
joins the reserve as described below. A slashed validator keeps its withdrawable
epoch, so `process_slashings` still applies its slashing penalty before the
sweep. A validator with `0x00` withdrawal credentials has no withdrawal address,
so its balance stays locked until a later upgrade adds a quantum-safe way to set
one.

Validators that registered a consolidation entry are first consolidated into
their targets, with no churn, see
[`merge_consolidation_registrations`](#new-merge_consolidation_registrations).
Every registration left then holds a key.

The registered validators that are active at the upgrade form the attesting set,
up to `MAX_ACTIVE_VALIDATORS`, by effective balance, ties broken by the lower
index: each gets an attester record from the upgrade epoch, with no exit. No
registered validator is exiting or slashed, since Heze removes the registration
of a validator that initiates an exit or a consolidation, and slashing initiates
an exit. Every other validator that stays is in the reserve: a registered
validator beyond the cap or not yet active, and a validator that did not
register but was active and not exiting, with an execution withdrawal address.
Its validator record does not change, except that a registered validator that
was not yet active is activated at the upgrade if its eligibility epoch is
finalized, as an activation before the upgrade needs. So it stays active, keeps
its balance and is paid a share of an attesting validator's reward, see
[`is_reserve_validator`](./beacon-chain.md#new-is_reserve_validator). A
registered validator whose eligibility epoch is not finalized keeps waiting, as
a validator that entered by deposit after the upgrade does: once its eligibility
epoch is finalized, it takes a seat or is exited and refunded. So every
validator that is active after the upgrade was activated with a finalized
eligibility epoch.

The attesting set starts at the upgrade epoch, so the epoch before it is left to
Heze: in the upgraded state no validator attests in it, so the committees a
later state computes for it are empty, and no attestation whose target is before
the upgrade epoch can be included in a block after the upgrade. Its BLS votes
count in justification only through the processing of that epoch, before the
upgrade; if it is not justified then, it never is. At the end of the upgrade
epoch no validator is rewarded for it, and only a slashed validator is
penalized: its participation flags are not counted, and the reserve reward for
it, weighed by the participation of an empty attesting set, rounds to nothing.
The committees of the epoch before the upgrade, of the upgrade epoch and of the
next change at the upgrade, after their seeds are fixed, so duties, committees
and committee caches for them must be computed from the upgraded state. Fast
confirmation reads the committees of up to two epochs before the current one
from the head state, and those before the upgrade are empty, so it should not
confirm a block across the upgrade until the justified checkpoint is at or after
the upgrade epoch.

A builder that did not register has no key to bid with. It keeps its balance and
leaves with a builder exit request, which names it by its BLS public key.

Pending deposits are kept. A top-up for a validator that did not register and is
exited is postponed until the validator is withdrawable, as for any exiting
validator, and is then applied without consuming churn, so the validator sweep
withdraws it. Every other pending deposit is applied as a deposit made after the
upgrade is.

The exit and consolidation queues start again at the upgrade, as at the Electra
upgrade. Every validator that was exiting, including the source of every pending
consolidation, did not register, since Heze removes the registration on an exit
or a consolidation, so the upgrade exits it at the upgrade epoch. The queues
therefore hold no exit that is still to come, and a pending consolidation waits
only for its source to become withdrawable, not for the queue. Without the
reset, later exits, partial withdrawals, consolidations and seat entries would
wait behind exits that already happened.

The registrations are taken from the state the upgrade starts from, including
those processed in epochs that are not yet finalized, with no further finality
check: the validators they name take seats and propose from the upgrade epoch
on. Another branch can carry different registrations, or different keys for the
same validator, so the two branches can disagree on the attesting set and the
keys until one of them is finalized. This is accepted. Heze stores no epoch for
a registration, so a check would need new state; an upgrade that activates only
on a finalized epoch would cover it.

The proposer lookahead is computed again from the upgraded state, as at the Fulu
upgrade, with the same seeds. So every proposer of the upgrade epoch and the
next is a registered validator, active or in the reserve, as in every later
epoch, and no slot goes to a validator that did not register and is exited at
the upgrade. The upgrade needs at least one registered validator, as every later
epoch does. The PTC window is kept, so the votes it assigns to validators that
did not register are missed. Each committee in it keeps only its first
`PTC_SIZE_PQ` members, which are the members that `compute_ptc` selects for the
smaller committee.

## Configs

Warning: this configuration is not definitive.

| Name              | Value                                 |
| ----------------- | ------------------------------------- |
| `PQ_FORK_VERSION` | `Version("0xef000000")`               |
| `PQ_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Helpers

### New `merge_consolidation_registrations`

*[New in PQ]*

*Note*: Heze lets a validator register, in place of a key, PQ data that starts
with `PQ_CONSOLIDATION_PREFIX` and names a target by its BLS public key. The
upgrade consolidates it into that target, with no churn, if the target holds a
key registration, has compounding withdrawal credentials and the same withdrawal
address. An entry whose target does not qualify, for example one that exited or
replaced its own key with such an entry, is dropped, so only one hop is
followed. The target takes the source's balance, and its effective balance is
set from its new balance at once, up to `MAX_EFFECTIVE_BALANCE_PQ`, which it
takes as its maximum effective balance if the consolidation takes it above
`MAX_EFFECTIVE_BALANCE_ELECTRA`, so the attesting set and the proposers are
drawn by the consolidated stake. The sweep withdraws any balance above its
effective balance. The source is exited at the upgrade with no balance and no
churn. Consolidations into a source and partial withdrawals from it move to the
target, and a deposit for a source is applied to it and returned by the sweep.
Every entry is then removed, so each registration left holds a key. A
consolidation entry holds no VRF root, so the target keeps the VRF root of its
own registration.

```python
def merge_consolidation_registrations(pre: heze.BeaconState) -> None:
    """
    Consolidate each validator that registered a consolidation entry into its
    target, and remove every consolidation entry.
    """
    epoch = heze.get_current_epoch(pre)
    validator_pubkeys = [validator.pubkey for validator in pre.validators]
    key_holders = [
        registration.validator_index
        for registration in pre.validator_pq_registrations
        if registration.pq_data[:16] != PQ_CONSOLIDATION_PREFIX
    ]
    target_of: dict[ValidatorIndex, ValidatorIndex] = {}
    for registration in pre.validator_pq_registrations:
        if registration.pq_data[:16] != PQ_CONSOLIDATION_PREFIX:
            continue
        target_pubkey = BLSPubkey(registration.pq_data[16:])
        if target_pubkey not in validator_pubkeys:
            continue
        target = ValidatorIndex(validator_pubkeys.index(target_pubkey))
        source = registration.validator_index
        target_validator = pre.validators[target]
        source_validator = pre.validators[source]
        if target not in key_holders:
            continue
        if not heze.has_compounding_withdrawal_credential(target_validator):
            continue
        if (
            target_validator.withdrawal_credentials[12:]
            != source_validator.withdrawal_credentials[12:]
        ):
            continue
        heze.increase_balance(pre, target, pre.balances[source])
        pre.balances[source] = Gwei(0)
        source_validator.effective_balance = Gwei(0)
        source_validator.exit_epoch = epoch
        source_validator.withdrawable_epoch = epoch
        target_of[source] = target

    for target in set(target_of.values()):
        balance = pre.balances[target]
        target_validator = pre.validators[target]
        target_validator.effective_balance = min(
            balance - balance % EFFECTIVE_BALANCE_INCREMENT, MAX_EFFECTIVE_BALANCE_PQ
        )
        # A target consolidated above the default cap keeps its effective balance
        if target_validator.effective_balance > MAX_EFFECTIVE_BALANCE_ELECTRA:
            set_max_effective_balance(target_validator, MAX_EFFECTIVE_BALANCE_PQ)

    pre.validator_pq_registrations = heze.ValidatorPQRegistrations(
        data=[
            registration
            for registration in pre.validator_pq_registrations
            if registration.pq_data[:16] != PQ_CONSOLIDATION_PREFIX
        ]
    )
    for consolidation in pre.pending_consolidations:
        if consolidation.target_index in target_of:
            consolidation.target_index = target_of[consolidation.target_index]
    for withdrawal in pre.pending_partial_withdrawals:
        if withdrawal.validator_index in target_of:
            withdrawal.validator_index = target_of[withdrawal.validator_index]
```

### New `compute_validators`

*[New in PQ]*

```python
def compute_validators(pre: heze.BeaconState) -> Validators:
    """
    Return the validators, with those that registered active, and the other
    validators that did not register exited unless they stay in the reserve.
    """
    epoch = heze.get_current_epoch(pre)
    # A registered validator is not exiting or slashed and has execution
    # withdrawal credentials, since Heze removes the registration on an exit
    registered = {registration.validator_index for registration in pre.validator_pq_registrations}
    validators = Validators()
    for index, validator in enumerate(pre.validators):
        validator = validator.copy()
        if ValidatorIndex(index) in registered:
            # Active, from the upgrade if it was not yet and its eligibility is
            # finalized; otherwise it waits as an entrant
            if validator.activation_eligibility_epoch <= pre.finalized_checkpoint.epoch:
                validator.activation_epoch = min(validator.activation_epoch, epoch)
        elif (
            heze.is_active_validator(validator, epoch)
            and validator.exit_epoch == FAR_FUTURE_EPOCH
            and heze.has_execution_withdrawal_credential(validator)
        ):
            # Active, in the reserve
            pass
        else:
            # Exited
            validator.exit_epoch = min(validator.exit_epoch, epoch)
            if not validator.slashed:
                validator.withdrawable_epoch = min(
                    validator.withdrawable_epoch,
                    Epoch(epoch + UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY),
                )
        validators.append(validator)
    return validators
```

### New `compute_attester_records`

*[New in PQ]*

```python
def compute_attester_records(pre: heze.BeaconState) -> AttesterRecords:
    """
    Return the attester records of the registered validators that are active,
    up to the cap, largest effective balance first and ties by lowest index, in
    the order of their indices.
    """
    epoch = heze.get_current_epoch(pre)
    registered = {registration.validator_index for registration in pre.validator_pq_registrations}
    ranked = sorted(
        [index for index in registered if heze.is_active_validator(pre.validators[index], epoch)],
        key=lambda index: (
            MAX_EFFECTIVE_BALANCE_PQ - pre.validators[index].effective_balance,
            index,
        ),
    )
    return AttesterRecords(
        data=[
            AttesterRecord(
                validator_index=index,
                attester_activation_epoch=epoch,
                attester_exit_epoch=FAR_FUTURE_EPOCH,
            )
            for index in sorted(ranked[:MAX_ACTIVE_VALIDATORS])
        ]
    )
```

## Fork to PQ

### Fork trigger

The fork is triggered at epoch `PQ_FORK_EPOCH`.

### Upgrading the state

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == PQ_FORK_EPOCH`, an irregular state change
is made to upgrade to PQ.

```python
def upgrade_to_pq(pre: heze.BeaconState) -> BeaconState:
    epoch = heze.get_current_epoch(pre)
    # [New in PQ]
    merge_consolidation_registrations(pre)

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
        # [Modified in PQ]
        validators=compute_validators(pre),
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
        # [Modified in PQ]
        # Removed `current_sync_committee`
        # [Modified in PQ]
        # Removed `next_sync_committee`
        latest_block_hash=pre.latest_block_hash,
        next_withdrawal_index=pre.next_withdrawal_index,
        next_withdrawal_validator_index=pre.next_withdrawal_validator_index,
        historical_summaries=pre.historical_summaries,
        deposit_balance_to_consume=pre.deposit_balance_to_consume,
        # [Modified in PQ]
        exit_balance_to_consume=Gwei(0),
        # [Modified in PQ]
        earliest_exit_epoch=compute_activation_exit_epoch(epoch),
        # [Modified in PQ]
        consolidation_balance_to_consume=Gwei(0),
        # [Modified in PQ]
        earliest_consolidation_epoch=compute_activation_exit_epoch(epoch),
        pending_deposits=pre.pending_deposits,
        pending_partial_withdrawals=pre.pending_partial_withdrawals,
        pending_consolidations=pre.pending_consolidations,
        # [Modified in PQ]
        proposer_lookahead=ProposerLookahead(),
        builders=pre.builders,
        next_withdrawal_builder_index=pre.next_withdrawal_builder_index,
        execution_payload_availability=pre.execution_payload_availability,
        builder_pending_payments=pre.builder_pending_payments,
        builder_pending_withdrawals=pre.builder_pending_withdrawals,
        latest_execution_payload_bid=pre.latest_execution_payload_bid,
        payload_expected_withdrawals=pre.payload_expected_withdrawals,
        # [Modified in PQ]
        ptc_window=PayloadTimelinessCommitteeWindow(
            data=[PayloadTimelinessCommittee(data=ptc[:PTC_SIZE_PQ]) for ptc in pre.ptc_window]
        ),
        validator_pq_registrations=pre.validator_pq_registrations,
        builder_pq_registrations=pre.builder_pq_registrations,
        # [New in PQ:EIP8205]
        validator_preregistrations=ValidatorPreregistrations(),
        # [New in PQ]
        attester_records=compute_attester_records(pre),
    )

    # [New in PQ]
    # The proposers of the upgrade epoch and the next are drawn from the signers
    post.proposer_lookahead = ProposerLookahead(
        data=[
            proposer_index
            for i in range(MIN_SEED_LOOKAHEAD + 1)
            for proposer_index in get_beacon_proposer_indices(post, Epoch(epoch + i))
        ]
    )

    # [New in PQ]
    # The exit and consolidation queues start again, as at the Electra upgrade
    post.exit_balance_to_consume = get_exit_churn_limit(post)
    post.consolidation_balance_to_consume = get_consolidation_churn_limit(post)

    return post
```
