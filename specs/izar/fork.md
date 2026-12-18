# Izar -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [Validators](#validators)
    - [New `get_upgrade_sweep_threshold`](#new-get_upgrade_sweep_threshold)
    - [New `upgrade_validators_to_izar`](#new-upgrade_validators_to_izar)
    - [New `is_legacy_validator`](#new-is_legacy_validator)
    - [New `is_valid_consolidation`](#new-is_valid_consolidation)
    - [New `apply_consolidation`](#new-apply_consolidation)
    - [New `process_consolidations`](#new-process_consolidations)
    - [New `initiate_legacy_validator_exits`](#new-initiate_legacy_validator_exits)
    - [New `process_legacy_deposits`](#new-process_legacy_deposits)
    - [New `process_legacy_partial_withdrawals`](#new-process_legacy_partial_withdrawals)
    - [New `initialize_attesting_sets`](#new-initialize_attesting_sets)
  - [Builders](#builders)
    - [New `get_eligible_builder_pq_registrations`](#new-get_eligible_builder_pq_registrations)
    - [New `upgrade_builders_to_izar`](#new-upgrade_builders_to_izar)
    - [New `compute_builder_pending_withdrawals`](#new-compute_builder_pending_withdrawals)
    - [New `compute_builder_pending_payments`](#new-compute_builder_pending_payments)
    - [New `process_builder_payments`](#new-process_builder_payments)
- [Fork to Izar](#fork-to-izar)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

This document describes the process of the Izar upgrade.

## Configs

Warning: this configuration is not definitive.

| Name                | Value                                 |
| ------------------- | ------------------------------------- |
| `IZAR_FORK_VERSION` | `Version("0x09000000")`               |
| `IZAR_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Helpers

### Validators

#### New `get_upgrade_sweep_threshold`

*Note*: A sweep threshold below the effective balance is raised to it, so that a
registration cannot be used to withdraw counted stake without consuming churn.

```python
def get_upgrade_sweep_threshold(
    pre: heze.BeaconState,
    registration: heze.ValidatorPQRegistration,
) -> Gwei:
    """
    Return the sweep threshold for the validator of ``registration``: the one
    it registered, or its maximum effective balance when that is out of range,
    raised to its effective balance when below it.
    """
    validator = pre.validators[registration.validator_index]
    sweep_threshold = Gwei(registration.sweep_threshold) * EFFECTIVE_BALANCE_INCREMENT
    if sweep_threshold < MIN_ACTIVATION_BALANCE or sweep_threshold > MAX_EFFECTIVE_BALANCE_IZAR:
        sweep_threshold = heze.get_max_effective_balance(validator)
    return max(sweep_threshold, validator.effective_balance)
```

#### New `upgrade_validators_to_izar`

*Note*: A validator's registration for itself is eligible only if its latest
write occurred at or before the finalized slot. An update after that slot
overwrites the earlier registration, even if it was finalized.

*Note*: A validator keeps its eligible registration even if it has initiated an
exit. This ensures that an exit alone cannot change the public key assigned to
the validator at the upgrade.

*Note*: A validator with BLS withdrawal credentials cannot hold a PQ
registration and receives no execution address at the upgrade. Since withdrawal
credentials can no longer be changed after the upgrade, its balance remains
locked. To avoid this, the validator must switch to execution withdrawal
credentials with a nonzero execution address before the upgrade.

```python
def upgrade_validators_to_izar(pre: heze.BeaconState) -> Validators:
    """
    Return the validators with their XMSS public keys and VRF roots. An
    unregistered validator gets keys derived from its BLS public key.
    """
    validators = Validators()
    for validator in pre.validators:
        if heze.has_execution_withdrawal_credential(validator):
            execution_address = ExecutionAddress(validator.withdrawal_credentials[12:])
        else:
            execution_address = ExecutionAddress()

        validators.append(
            Validator(
                version=Uint8(0),
                pubkey=compute_legacy_xmss_pubkey(validator.pubkey),
                vrf_root=compute_legacy_vrf_root(validator.pubkey),
                execution_address=execution_address,
                max_effective_balance=heze.get_max_effective_balance(validator),
                effective_balance=validator.effective_balance,
                slashed=validator.slashed,
                activation_eligibility_epoch=validator.activation_eligibility_epoch,
                activation_epoch=validator.activation_epoch,
                exit_epoch=validator.exit_epoch,
                withdrawable_epoch=validator.withdrawable_epoch,
            )
        )

    finalized_slot = compute_start_slot_at_epoch(pre.finalized_checkpoint.epoch)
    for registration in pre.validator_pq_registrations:
        if registration.slot > finalized_slot:
            continue
        if registration.validator_index != registration.target_index:
            continue

        validator = validators[registration.validator_index]
        validator.pubkey = XMSSPubkey(registration.pq_data[:40])
        validator.vrf_root = VRFRoot(registration.pq_data[40:])
        validator.max_effective_balance = get_upgrade_sweep_threshold(pre, registration)

    return validators
```

#### New `is_legacy_validator`

*Note*: A validator without an eligible registration for itself is assigned the
XMSS public key derived from its BLS public key. Legacy validators are
identified by checking for that derived key. This works only because a
registered XMSS public key can never be a derived one. The PQ registration
system contract checks a proof of possession for each registered XMSS public
key. Producing one for a derived XMSS public key would require an XMSS secret
key whose public key equals a hash of a BLS public key. Finding such a key is
computationally infeasible.

```python
def is_legacy_validator(
    pre: heze.BeaconState,
    post: BeaconState,
    validator_index: ValidatorIndex,
) -> bool:
    legacy_pubkey = compute_legacy_xmss_pubkey(pre.validators[validator_index].pubkey)
    return post.validators[validator_index].pubkey == legacy_pubkey
```

#### New `is_valid_consolidation`

```python
def is_valid_consolidation(
    pre: heze.BeaconState,
    post: BeaconState,
    source_index: ValidatorIndex,
    target_index: ValidatorIndex,
) -> bool:
    source_validator = post.validators[source_index]
    target_validator = post.validators[target_index]

    if source_validator.activation_epoch > get_current_epoch(post):
        return False
    if source_validator.slashed:
        return False
    if target_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return False
    if is_legacy_validator(pre, post, target_index):
        return False

    return True
```

#### New `apply_consolidation`

```python
def apply_consolidation(
    pre: heze.BeaconState,
    post: BeaconState,
    source_index: ValidatorIndex,
    target_index: ValidatorIndex,
) -> None:
    target_validator = post.validators[target_index]
    target_balance = post.balances[target_index]
    target_capacity = saturating_sub(target_validator.max_effective_balance, target_balance)
    locked_balance = heze.get_pending_balance_to_withdraw(pre, source_index)
    unlocked_balance = saturating_sub(post.balances[source_index], locked_balance)
    amount = min(target_capacity, unlocked_balance)
    decrease_balance(post, source_index, amount)
    increase_balance(post, target_index, amount)
```

#### New `process_consolidations`

*Note*: Pending consolidations are considered first, in queue order, followed by
consolidations via PQ registration in registration order. Consolidations consume
no additional churn. Consolidation churn already consumed is not released.

*Note*: A pending consolidation can follow any number of pending consolidations
and at most one eligible PQ consolidation. Each source transfers directly to the
final target, subject to its remaining capacity. A slashed source breaks the
chain. Earlier sources that depend on it keep their balances.

*Note*: A consolidation via PQ registration is eligible only if the source's
latest registration was written at or before the finalized slot. An update after
that slot overwrites the earlier registration, even if it was finalized.

*Note*: A source that has initiated an exit is ineligible for consolidation via
PQ registration. This restriction does not apply to pending consolidations.

*Note*: A consolidation source must have reached its activation epoch so that
consolidation cannot bypass the activation delay. The activation epoch may equal
the fork epoch. A slashed source retains its balance so that it remains subject
to slashing penalties. The final target must hold a PQ registration for itself
and must not have initiated an exit. This prevents a consolidation from making
stake withdrawable through an exiting validator. See `is_valid_consolidation`.

*Note*: Sweep thresholds are fixed by `upgrade_validators_to_izar` before
consolidations are applied, so that no one can raise the threshold of another
validator by consolidating into it.

*Note*: A source transfers as much of its balance as fits below the sweep
threshold of its target, excluding the balance committed to pending partial
withdrawals before the upgrade. The remaining balance stays with the source.
This ensures that consolidations cannot increase the excess balance of the
target. See `apply_consolidation`.

*Note*: Applying a pending consolidation at the upgrade allows its balance to
contribute to the effective balance of the target without waiting for the source
to become withdrawable. No pending consolidation survives the upgrade, including
those that cannot be applied or can only be applied partially.

```python
def process_consolidations(pre: heze.BeaconState, post: BeaconState) -> None:
    pq_consolidations: list[tuple[ValidatorIndex, ValidatorIndex]] = []
    finalized_slot = compute_start_slot_at_epoch(pre.finalized_checkpoint.epoch)
    for registration in pre.validator_pq_registrations:
        if registration.slot > finalized_slot:
            continue
        if registration.validator_index == registration.target_index:
            continue
        if pre.validators[registration.validator_index].exit_epoch != FAR_FUTURE_EPOCH:
            continue
        if is_valid_consolidation(
            pre, post, registration.validator_index, registration.target_index
        ):
            pq_consolidations.append((registration.validator_index, registration.target_index))

    # Initiating a pending consolidation schedules the source's exit, so any
    # pending transfers into that source must precede it in the queue.
    destinations = dict(pq_consolidations)
    pending: list[tuple[ValidatorIndex, ValidatorIndex]] = []
    for consolidation in reversed(pre.pending_consolidations):
        source = consolidation.source_index
        target = consolidation.target_index
        destination = destinations.get(target, target)
        if is_valid_consolidation(pre, post, source, destination):
            destinations[source] = destination
            pending.append((source, destination))

    # Allocate capacity in the original queue order before PQ consolidations.
    for source, target in reversed(pending):
        apply_consolidation(pre, post, source, target)
    for source, target in pq_consolidations:
        apply_consolidation(pre, post, source, target)
```

#### New `initiate_legacy_validator_exits`

*Note*: A non-slashed legacy validator that has not initiated an exit exits at
the upgrade epoch and becomes withdrawable
`UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` epochs later.

*Note*: If a non-slashed legacy validator has already initiated an exit, the
upgrade brings any later exit forward to the upgrade epoch without releasing
exit churn already consumed. The same withdrawal delay applies unless the
validator was already withdrawable before the upgrade. A later withdrawal date
is preserved.

*Note*: A slashed legacy validator keeps its exit and withdrawable epochs so
that `process_slashings` applies its penalty on schedule.

```python
def initiate_legacy_validator_exits(pre: heze.BeaconState, post: BeaconState) -> None:
    current_epoch = get_current_epoch(post)
    withdrawable_epoch = Epoch(current_epoch + UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY)
    for index, post_validator in enumerate(post.validators):
        validator_index = ValidatorIndex(index)
        pre_validator = pre.validators[validator_index]
        if not is_legacy_validator(pre, post, validator_index):
            continue
        if pre_validator.slashed:
            continue
        if pre_validator.withdrawable_epoch < current_epoch:
            continue

        if pre_validator.exit_epoch == FAR_FUTURE_EPOCH:
            post_validator.exit_epoch = current_epoch
            post_validator.withdrawable_epoch = withdrawable_epoch
        else:
            if pre_validator.exit_epoch > current_epoch:
                post_validator.exit_epoch = current_epoch
            if pre_validator.withdrawable_epoch < withdrawable_epoch:
                post_validator.withdrawable_epoch = withdrawable_epoch
```

#### New `process_legacy_deposits`

*Note*: A pending deposit for an existing validator is updated to its XMSS
public key. A deposit for a consolidation source stays with the source, even if
its entire balance was consolidated at the upgrade.

*Note*: A pending deposit for a validator that does not exist yet keeps its BLS
public key. The validator it creates after the upgrade is exited at once, so the
deposit is refunded to the execution address of its withdrawal credentials. A
deposit with BLS withdrawal credentials creates no validator and is not
refunded.

*Note*: A pending deposit naming an XMSS public key is invalid before the
upgrade and is removed, as it could otherwise create the validator through which
a subsequent deposit is refunded.

```python
def process_legacy_deposits(pre: heze.BeaconState, post: BeaconState) -> None:
    pending_deposits = PendingDeposits()
    validator_bls_pubkeys = [validator.pubkey for validator in pre.validators]
    for deposit in pre.pending_deposits:
        if deposit.pubkey in validator_bls_pubkeys:
            validator_index = ValidatorIndex(validator_bls_pubkeys.index(deposit.pubkey))
            pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + post.validators[validator_index].pubkey)
        elif is_legacy_pubkey(deposit.pubkey):
            pubkey = deposit.pubkey
        else:
            continue

        pending_deposits.append(
            PendingDeposit(
                pubkey=pubkey,
                withdrawal_credentials=deposit.withdrawal_credentials,
                amount=deposit.amount,
                signature=deposit.signature,
                slot=deposit.slot,
            )
        )

    post.pending_deposits = pending_deposits
```

#### New `process_legacy_partial_withdrawals`

*Note*: Pending partial withdrawals of legacy validators are discarded, since
these validators have initiated an exit by the end of the upgrade. The balance
reserved for these withdrawals is excluded from consolidations by
`apply_consolidation` and remains with the validator.

```python
def process_legacy_partial_withdrawals(pre: heze.BeaconState, post: BeaconState) -> None:
    pending_partial_withdrawals = PendingPartialWithdrawals()
    for withdrawal in pre.pending_partial_withdrawals:
        if not is_legacy_validator(pre, post, withdrawal.validator_index):
            pending_partial_withdrawals.append(withdrawal)

    post.pending_partial_withdrawals = pending_partial_withdrawals
```

#### New `initialize_attesting_sets`

*[New in Izar:EIP8558]*

*Note*: The core of the current epoch is its largest non-exiting candidates,
with no entry budget, and the next epoch keeps that core. Attesting sets have
`MIN_SEED_LOOKAHEAD` epochs of lookahead, so both epochs are computed here. Each
needs at least `SLOTS_PER_EPOCH` active, unslashed candidates, so that each
slot's committees can draw a PTC.

```python
def initialize_attesting_sets(state: BeaconState) -> None:
    """
    Initialize ``state.attesting_sets`` for a state that has none yet.
    """
    epoch = get_current_epoch(state)
    if epoch > GENESIS_EPOCH:
        previous_epoch = epoch - 1
        previous_epoch_index = previous_epoch % ATTESTING_SET_EPOCHS
        state.attesting_sets[previous_epoch_index] = AttestingSet(
            epoch=previous_epoch,
            core=AttestingSetIndices(),
            orbit=AttestingSetIndices(),
            orbit_candidate_count=Uint64(0),
        )

    core_candidates: list[ValidatorIndex] = []
    for index in get_attesting_candidates(state, epoch):
        if state.validators[index].exit_epoch == FAR_FUTURE_EPOCH:
            core_candidates.append(index)

    rank = lambda index: get_core_rank(state, epoch, index)
    ranked_core_candidates = sorted(core_candidates, key=rank)
    core_indices = ranked_core_candidates[:CORE_SIZE]

    for next_epoch in (epoch, epoch + 1):
        orbit_candidates: list[ValidatorIndex] = []
        for index in get_attesting_candidates(state, next_epoch):
            if index not in core_indices:
                orbit_candidates.append(index)

        orbit_indices = compute_orbit_indices(state, next_epoch, orbit_candidates)
        next_epoch_index = next_epoch % ATTESTING_SET_EPOCHS
        state.attesting_sets[next_epoch_index] = AttestingSet(
            epoch=next_epoch,
            core=AttestingSetIndices(data=core_indices),
            orbit=AttestingSetIndices(data=orbit_indices),
            orbit_candidate_count=Uint64(len(orbit_candidates)),
        )
```

### Builders

#### New `get_eligible_builder_pq_registrations`

*Note*: The upgrade uses the latest builder PQ registration even if it is
unfinalized. Two branches with the same finalized checkpoint can therefore
assign different registered public keys to the same builder.

*Note*: A builder that has not initiated an exit can inherit a PQ registration
for its BLS public key, even if the registration predates the creation of the
current builder registry entry.

```python
def get_eligible_builder_pq_registrations(
    pre: heze.BeaconState,
) -> Sequence[heze.BuilderPQRegistration]:
    """
    Return registrations for builders that have not initiated an exit.
    """
    not_exiting_builder_pubkeys = {
        builder.pubkey for builder in pre.builders if builder.withdrawable_epoch == FAR_FUTURE_EPOCH
    }
    return [
        registration
        for registration in pre.builder_pq_registrations
        if registration.builder_pubkey in not_exiting_builder_pubkeys
    ]
```

#### New `upgrade_builders_to_izar`

```python
def upgrade_builders_to_izar(pre: heze.BeaconState) -> Builders:
    """
    Return the builders with their XMSS public keys. An unregistered builder
    gets a key derived from its BLS public key and is exited.
    """
    epoch = heze.get_current_epoch(pre)
    registered = {
        registration.builder_pubkey: registration.pq_data
        for registration in get_eligible_builder_pq_registrations(pre)
    }
    builders = Builders()
    for builder in pre.builders:
        if builder.pubkey in registered:
            pubkey = XMSSPubkey(registered[builder.pubkey])
            withdrawable_epoch = builder.withdrawable_epoch
        else:
            pubkey = compute_legacy_xmss_pubkey(builder.pubkey)
            withdrawable_epoch = min(builder.withdrawable_epoch, epoch)
        builders.append(
            Builder(
                pubkey=pubkey,
                version=builder.version,
                execution_address=builder.execution_address,
                balance=builder.balance,
                deposit_epoch=builder.deposit_epoch,
                withdrawable_epoch=withdrawable_epoch,
            )
        )
    return builders
```

#### New `compute_builder_pending_withdrawals`

```python
def compute_builder_pending_withdrawals(
    pre: heze.BeaconState,
) -> BuilderPendingWithdrawals:
    """
    Return the builder pending withdrawals, with the pending payments of
    unregistered builders that reached the quorum appended.
    """
    builder_pubkeys = [
        registration.builder_pubkey for registration in get_eligible_builder_pq_registrations(pre)
    ]
    quorum = heze.get_builder_payment_quorum_threshold(pre)
    withdrawals = pre.builder_pending_withdrawals.copy()
    for payment in pre.builder_pending_payments:
        if payment.withdrawal.amount == 0:
            continue
        builder = pre.builders[payment.withdrawal.builder_index]
        if builder.pubkey not in builder_pubkeys and payment.weight >= quorum:
            withdrawals.append(payment.withdrawal)
    return withdrawals
```

#### New `compute_builder_pending_payments`

```python
def compute_builder_pending_payments(pre: heze.BeaconState) -> BuilderPendingPayments:
    """
    Return the builder pending payments, with those of unregistered builders
    cleared.
    """
    builder_pubkeys = [
        registration.builder_pubkey for registration in get_eligible_builder_pq_registrations(pre)
    ]
    payments = []
    for payment in pre.builder_pending_payments:
        if payment.withdrawal.amount == 0:
            payments.append(payment)
            continue
        builder = pre.builders[payment.withdrawal.builder_index]
        if builder.pubkey not in builder_pubkeys:
            payments.append(BuilderPendingPayment.empty())
        else:
            payments.append(payment)
    return BuilderPendingPayments(data=payments)
```

#### New `process_builder_payments`

```python
def process_builder_payments(pre: heze.BeaconState, post: BeaconState) -> None:
    post.builder_pending_payments = compute_builder_pending_payments(pre)
    post.builder_pending_withdrawals = compute_builder_pending_withdrawals(pre)
```

## Fork to Izar

### Fork trigger

The fork is triggered at epoch `IZAR_FORK_EPOCH`.

### Upgrading the state

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == IZAR_FORK_EPOCH`, an irregular state
change is made to upgrade to Izar.

*Note*: A validator PQ registration counts only once finalized. Two branches
with the same finalized checkpoint cannot assign different registered public
keys to the same validator. One branch may assign a derived public key while the
other assigns the registered public key.

*Note*: The upgrade ignores a validator PQ registration last updated after the
finalized slot, even if an earlier version was finalized. The last update must
therefore occur by the first slot of epoch `IZAR_FORK_EPOCH - 2`, or earlier if
finality lags.

*Note*: `latest_execution_payload_bid` keeps its `execution_requests_root`,
which may commit to the Heze `ExecutionRequests` type, whose root differs from
that of the upgraded type even for identical content. The upgrade cannot
recompute it because the state stores only the commitment.

*Note*: The proposers and the payload timeliness committees of the upgrade epoch
and the next are drawn again from the upgraded state, since committees are drawn
from the attesting sets and proposers from the attesting candidates, and those
drawn before the upgrade can include validators that it exits, which cannot
sign. Each committee of the epoch before the upgrade keeps its first
`PTC_SIZE_IZAR` members, which are the members that the Heze `compute_ptc`
selects for the smaller committee, assuming `PTC_SIZE_IZAR <= PTC_SIZE`.

```python
def upgrade_to_izar(pre: heze.BeaconState) -> BeaconState:
    epoch = heze.get_current_epoch(pre)
    validators = upgrade_validators_to_izar(pre)
    builders = upgrade_builders_to_izar(pre)

    post = BeaconState(
        genesis_time=pre.genesis_time,
        genesis_validators_root=pre.genesis_validators_root,
        slot=pre.slot,
        fork=Fork(
            previous_version=pre.fork.current_version,
            # [Modified in Izar]
            current_version=IZAR_FORK_VERSION,
            epoch=epoch,
        ),
        latest_block_header=pre.latest_block_header,
        block_roots=pre.block_roots,
        state_roots=pre.state_roots,
        historical_roots=pre.historical_roots,
        # [Modified in Izar:EIP8530]
        validators=validators,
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
        # [Modified in Izar:EIP8390]
        # Removed `current_sync_committee`
        # [Modified in Izar:EIP8390]
        # Removed `next_sync_committee`
        latest_block_hash=pre.latest_block_hash,
        next_withdrawal_index=pre.next_withdrawal_index,
        next_withdrawal_validator_index=pre.next_withdrawal_validator_index,
        historical_summaries=pre.historical_summaries,
        deposit_balance_to_consume=pre.deposit_balance_to_consume,
        exit_balance_to_consume=pre.exit_balance_to_consume,
        earliest_exit_epoch=pre.earliest_exit_epoch,
        consolidation_balance_to_consume=pre.consolidation_balance_to_consume,
        earliest_consolidation_epoch=pre.earliest_consolidation_epoch,
        # [Modified in Izar:EIP8530]
        pending_deposits=PendingDeposits(),
        pending_partial_withdrawals=PendingPartialWithdrawals(),
        pending_consolidations=PendingConsolidations(),
        # [Modified in Izar:EIP8530]
        proposer_lookahead=ProposerLookahead(),
        # [Modified in Izar:EIP8530]
        builders=builders,
        next_withdrawal_builder_index=pre.next_withdrawal_builder_index,
        execution_payload_availability=pre.execution_payload_availability,
        # [Modified in Izar:EIP8530]
        builder_pending_payments=BuilderPendingPayments(),
        # [Modified in Izar:EIP8530]
        builder_pending_withdrawals=BuilderPendingWithdrawals(),
        latest_execution_payload_bid=pre.latest_execution_payload_bid,
        payload_expected_withdrawals=pre.payload_expected_withdrawals,
        # [Modified in Izar]
        ptc_window=PayloadTimelinessCommitteeWindow(),
        # [Modified in Izar:EIP8530]
        # Removed `validator_pq_registrations`
        # [Modified in Izar:EIP8530]
        # Removed `builder_pq_registrations`
        # [New in Izar:EIP8558]
        attesting_sets=AttestingSets(),
        # [New in Izar:EIP8558]
        core_entry_balance=Gwei(0),
    )

    process_consolidations(pre, post)
    process_legacy_deposits(pre, post)
    process_legacy_partial_withdrawals(pre, post)
    initiate_legacy_validator_exits(pre, post)
    process_effective_balance_updates(post)
    process_builder_payments(pre, post)
    initialize_attesting_sets(post)

    # Recompute the proposer lookahead
    proposer_lookahead: list[ValidatorIndex] = []
    for i in range(MIN_SEED_LOOKAHEAD + 1):
        proposer_lookahead.extend(get_beacon_proposer_indices(post, epoch + i))
    post.proposer_lookahead = ProposerLookahead(data=proposer_lookahead)

    # Truncate the PTCs of the previous epoch
    for offset in range(SLOTS_PER_EPOCH):
        truncated_ptc = pre.ptc_window[offset][:PTC_SIZE_IZAR]
        post.ptc_window[offset] = PayloadTimelinessCommittee(data=truncated_ptc)

    # Recompute the PTCs of the current and lookahead epochs
    for offset in range(SLOTS_PER_EPOCH, len(post.ptc_window)):
        slot = compute_start_slot_at_epoch(epoch) + offset - SLOTS_PER_EPOCH
        post.ptc_window[offset] = compute_ptc(post, slot)

    return post
```
