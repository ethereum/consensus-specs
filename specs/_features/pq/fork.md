# PQ -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [New `remove_unfinalized_pq_registrations`](#new-remove_unfinalized_pq_registrations)
  - [New `get_consolidation_targets`](#new-get_consolidation_targets)
  - [New `apply_upgrade_consolidation`](#new-apply_upgrade_consolidation)
  - [New `process_validator_pq_registrations`](#new-process_validator_pq_registrations)
  - [New `get_validator_pq_registrations`](#new-get_validator_pq_registrations)
  - [New `get_builder_pq_registrations`](#new-get_builder_pq_registrations)
  - [New `get_upgrade_sweep_threshold`](#new-get_upgrade_sweep_threshold)
  - [New `compute_validators`](#new-compute_validators)
  - [New `compute_builders`](#new-compute_builders)
  - [New `compute_pending_deposits`](#new-compute_pending_deposits)
  - [New `compute_builder_pending_withdrawals`](#new-compute_builder_pending_withdrawals)
  - [New `compute_builder_pending_payments`](#new-compute_builder_pending_payments)
  - [New `initialize_attesting_sets`](#new-initialize_attesting_sets)
- [Fork to PQ](#fork-to-pq)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

This document describes the process of the PQ upgrade.

Before the fork, validators register their XMSS public key and VRF root, and
builders their XMSS public key, through [Heze](../../heze/beacon-chain.md) PQ
registrations. At the fork, each takes its registered keys in place of its BLS
public key, and each without a PQ registration is exited. A validator that
registered a consolidation is first consolidated into its target, see
[`process_validator_pq_registrations`](#new-process_validator_pq_registrations).
The withdrawal credentials of each validator are replaced by an execution
address and a sweep threshold, see
[`compute_validators`](#new-compute_validators).

## Configs

Warning: this configuration is not definitive.

| Name              | Value                                 |
| ----------------- | ------------------------------------- |
| `PQ_FORK_VERSION` | `Version("0xef000000")`               |
| `PQ_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Helpers

### New `remove_unfinalized_pq_registrations`

*[New in PQ:EIP8558]*

*Note*: A validator or builder registration counts only once finalized, as a
pending deposit is processed only once finalized. Branches that agree on
finality then give each validator or builder the same key, or the derived key on
one of them, never two keys anyone can sign with. A registration last written
after the finalized slot is dropped, even if an earlier version of it was
finalized.

```python
def remove_unfinalized_pq_registrations(pre: heze.BeaconState) -> None:
    """
    Remove every validator and builder registration last written after the
    finalized slot of ``pre``.
    """
    finalized_slot = compute_start_slot_at_epoch(pre.finalized_checkpoint.epoch)
    pre.validator_pq_registrations = heze.ValidatorPQRegistrations(
        data=[r for r in pre.validator_pq_registrations if r.slot <= finalized_slot]
    )
    pre.builder_pq_registrations = heze.BuilderPQRegistrations(
        data=[r for r in pre.builder_pq_registrations if r.slot <= finalized_slot]
    )
```

### New `get_consolidation_targets`

*[New in PQ]*

```python
def get_consolidation_targets(pre: heze.BeaconState) -> dict[ValidatorIndex, ValidatorIndex]:
    """
    Return the target of each validator that registered a consolidation into a
    validator that holds a registration for itself.
    """
    registered = {
        registration.validator_index for registration in get_validator_pq_registrations(pre)
    }
    target_of: dict[ValidatorIndex, ValidatorIndex] = {}
    for registration in pre.validator_pq_registrations:
        if registration.target_index == registration.validator_index:
            continue
        if registration.target_index not in registered:
            continue
        target_of[registration.validator_index] = registration.target_index
    return target_of
```

### New `apply_upgrade_consolidation`

*[New in PQ]*

```python
def apply_upgrade_consolidation(
    pre: heze.BeaconState, source: ValidatorIndex, target: ValidatorIndex
) -> None:
    """
    Move ``source``'s balance into ``target`` and exit ``source`` at the
    upgrade epoch.
    """
    epoch = heze.get_current_epoch(pre)
    heze.increase_balance(pre, target, pre.balances[source])
    pre.balances[source] = Gwei(0)
    source_validator = pre.validators[source]
    source_validator.effective_balance = Gwei(0)
    source_validator.exit_epoch = epoch
    source_validator.withdrawable_epoch = epoch
```

### New `process_validator_pq_registrations`

*[New in PQ]*

*Note*: Consolidations consume no churn. One is not applied if its target does
not hold a registration for itself, or if it would leave its target more than
`EFFECTIVE_BALANCE_INCREMENT` above `MAX_EFFECTIVE_BALANCE_ELECTRA`, an excess
that the sweep would withdraw at once. Its source is then unregistered.
Consolidations are considered in the order of `validator_pq_registrations`. The
sweep threshold of a target is raised to hold the balance it receives, see
[`get_upgrade_sweep_threshold`](#new-get_upgrade_sweep_threshold).

*Note*: Heze ensures that a validator that registered a consolidation is not the
source of a pending consolidation, and that the target of a consolidation is
active. A validator that registered a consolidation can be the target of a
pending consolidation: `pending_consolidations` is left as it is, so that
balance reaches it after the upgrade and is withdrawn to its address. A pending
deposit for a consolidated source stays on the source to be withdrawn by the
sweep, and its pending partial withdrawals are not processed, since it has
exited.

```python
def process_validator_pq_registrations(pre: heze.BeaconState) -> None:
    """
    Consolidate each validator that registered a consolidation into its target.
    """
    targets: set[ValidatorIndex] = set()
    for source, target in get_consolidation_targets(pre).items():
        consolidated_balance = pre.balances[source] + pre.balances[target]
        if consolidated_balance > MAX_EFFECTIVE_BALANCE_ELECTRA + EFFECTIVE_BALANCE_INCREMENT:
            continue
        apply_upgrade_consolidation(pre, source, target)
        targets.add(target)

    # A target counts its consolidated balance at once
    for target in sorted(targets):
        balance = pre.balances[target]
        pre.validators[target].effective_balance = min(
            balance - balance % EFFECTIVE_BALANCE_INCREMENT, MAX_EFFECTIVE_BALANCE_ELECTRA
        )
```

### New `get_validator_pq_registrations`

*[New in PQ:EIP8530]*

*Note*: Anyone can compute the key derived from a validator's BLS public key, so
a registration of it is ignored. Otherwise, two validators could share the same
XMSS public key.

```python
def get_validator_pq_registrations(
    pre: heze.BeaconState,
) -> Sequence[heze.ValidatorPQRegistration]:
    """
    Return the registrations of validators for themselves, except those whose
    XMSS public key is derived from the BLS public key of a validator.
    """
    legacy_pubkeys = [compute_legacy_xmss_pubkey(validator.pubkey) for validator in pre.validators]
    return [
        registration
        for registration in pre.validator_pq_registrations
        if registration.target_index == registration.validator_index
        and XMSSPubkey(registration.pq_data[:40]) not in legacy_pubkeys
    ]
```

### New `get_builder_pq_registrations`

*[New in PQ:EIP8530]*

*Note*: A registration of the key derived from a builder's BLS public key is
ignored, as in `get_validator_pq_registrations`.

```python
def get_builder_pq_registrations(
    pre: heze.BeaconState,
) -> Sequence[heze.BuilderPQRegistration]:
    """
    Return the builder registrations, except those whose XMSS public key is
    derived from the BLS public key of a builder.
    """
    legacy_pubkeys = [compute_legacy_xmss_pubkey(builder.pubkey) for builder in pre.builders]
    return [
        registration
        for registration in pre.builder_pq_registrations
        if XMSSPubkey(registration.pq_data) not in legacy_pubkeys
    ]
```

### New `get_upgrade_sweep_threshold`

*[New in PQ]*

*Note*: A sweep threshold more than `EFFECTIVE_BALANCE_INCREMENT` below the
balance is raised to the balance, so that a registration cannot be used to
withdraw without consuming churn.

```python
def get_upgrade_sweep_threshold(
    pre: heze.BeaconState, registration: heze.ValidatorPQRegistration
) -> Uint16:
    """
    Return the sweep threshold for the validator of ``registration``: the one
    it registered, or the maximum effective balance it had when that is out of
    range, raised to its balance when more than one increment below it.
    """
    index = registration.validator_index
    max_effective_balance = Gwei(registration.sweep_threshold) * EFFECTIVE_BALANCE_INCREMENT
    if (
        max_effective_balance < MIN_ACTIVATION_BALANCE
        or max_effective_balance > MAX_EFFECTIVE_BALANCE_ELECTRA
    ):
        max_effective_balance = heze.get_max_effective_balance(pre.validators[index])
    balance = pre.balances[index]
    if max_effective_balance + EFFECTIVE_BALANCE_INCREMENT < balance:
        max_effective_balance = min(
            balance - balance % EFFECTIVE_BALANCE_INCREMENT, MAX_EFFECTIVE_BALANCE_ELECTRA
        )
    return Uint16(max_effective_balance // EFFECTIVE_BALANCE_INCREMENT)
```

### New `compute_validators`

*[New in PQ:EIP8530]*

*Note*: A slashed validator without a PQ registration keeps its withdrawable
epoch, so `process_slashings` still applies its penalty.

*Note*: A validator takes the execution address of its withdrawal credentials
and `version` zero. One with BLS withdrawal credentials has no execution
address. It cannot have registered, so it is exited, and it gets the zero
address, to which its balance is withdrawn. A validator without a PQ
registration keeps the maximum effective balance it had as its sweep threshold.

```python
def compute_validators(pre: heze.BeaconState) -> Validators:
    """
    Return the validators with their XMSS public keys and VRF roots. An
    unregistered validator gets keys derived from its BLS public key and is
    exited.
    """
    epoch = heze.get_current_epoch(pre)
    registered = {
        registration.validator_index: registration
        for registration in get_validator_pq_registrations(pre)
    }
    validators = Validators()
    for index, validator in enumerate(pre.validators):
        if ValidatorIndex(index) in registered:
            registration = registered[ValidatorIndex(index)]
            pubkey = XMSSPubkey(registration.pq_data[:40])
            vrf_root = VRFRoot(registration.pq_data[40:])
            # [New in PQ]
            sweep_threshold = get_upgrade_sweep_threshold(pre, registration)
            exit_epoch = validator.exit_epoch
            withdrawable_epoch = validator.withdrawable_epoch
        else:
            pubkey = compute_legacy_xmss_pubkey(validator.pubkey)
            vrf_root = compute_legacy_vrf_root(validator.pubkey)
            # [New in PQ]
            sweep_threshold = Uint16(
                heze.get_max_effective_balance(validator) // EFFECTIVE_BALANCE_INCREMENT
            )
            exit_epoch = min(validator.exit_epoch, epoch)
            if validator.slashed:
                withdrawable_epoch = validator.withdrawable_epoch
            else:
                withdrawable_epoch = min(
                    validator.withdrawable_epoch,
                    Epoch(epoch + UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY),
                )
        # [New in PQ]
        if heze.has_execution_withdrawal_credential(validator):
            execution_address = ExecutionAddress(validator.withdrawal_credentials[12:])
        else:
            execution_address = ExecutionAddress()
        validators.append(
            Validator(
                pubkey=pubkey,
                vrf_root=vrf_root,
                # [New in PQ]
                version=Uint8(0),
                # [New in PQ]
                execution_address=execution_address,
                # [New in PQ]
                sweep_threshold=sweep_threshold,
                # [Modified in PQ]
                effective_balance=min(
                    validator.effective_balance,
                    Gwei(sweep_threshold) * EFFECTIVE_BALANCE_INCREMENT,
                ),
                slashed=validator.slashed,
                activation_eligibility_epoch=validator.activation_eligibility_epoch,
                activation_epoch=validator.activation_epoch,
                exit_epoch=exit_epoch,
                withdrawable_epoch=withdrawable_epoch,
            )
        )
    return validators
```

### New `compute_builders`

*[New in PQ:EIP8530]*

```python
def compute_builders(pre: heze.BeaconState) -> Builders:
    """
    Return the builders with their XMSS public keys. An unregistered builder
    gets a key derived from its BLS public key and is exited.
    """
    epoch = heze.get_current_epoch(pre)
    registered = {
        registration.builder_pubkey: registration.pq_data
        for registration in get_builder_pq_registrations(pre)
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

### New `compute_pending_deposits`

*[New in PQ:EIP8530]*

*Note*: A pending deposit for a validator that does not exist yet keeps its BLS
public key. The validator it creates after the upgrade is exited at once, so the
deposit is refunded to the execution address of its withdrawal credentials. A
deposit with BLS withdrawal credentials creates no validator and is not
refunded. One that names an XMSS public key is not valid before the upgrade and
is removed, as it could otherwise create the validator that a deposit behind it
is refunded through.

```python
def compute_pending_deposits(pre: heze.BeaconState, validators: Validators) -> PendingDeposits:
    """
    Return the pending deposits, with those for existing validators updated to
    their XMSS public keys and the others that name an XMSS public key removed.
    """
    validator_pubkeys = [validator.pubkey for validator in pre.validators]
    pending_deposits = PendingDeposits()
    for deposit in pre.pending_deposits:
        if deposit.pubkey in validator_pubkeys:
            validator = validators[validator_pubkeys.index(deposit.pubkey)]
            pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + validator.pubkey)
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
    return pending_deposits
```

### New `compute_builder_pending_withdrawals`

*[New in PQ:EIP8530]*

```python
def compute_builder_pending_withdrawals(
    pre: heze.BeaconState,
) -> BuilderPendingWithdrawals:
    """
    Return the builder pending withdrawals, with the pending payments of
    unregistered builders that reached the quorum appended.
    """
    builder_pubkeys = [
        registration.builder_pubkey for registration in get_builder_pq_registrations(pre)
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

### New `compute_builder_pending_payments`

*[New in PQ:EIP8530]*

```python
def compute_builder_pending_payments(pre: heze.BeaconState) -> BuilderPendingPayments:
    """
    Return the builder pending payments, with those of unregistered builders
    cleared.
    """
    builder_pubkeys = [
        registration.builder_pubkey for registration in get_builder_pq_registrations(pre)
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
        )
```

## Fork to PQ

### Fork trigger

The fork is triggered at epoch `PQ_FORK_EPOCH`.

### Upgrading the state

*[New in PQ:EIP8205:EIP8390:EIP8530:EIP8558]*

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == PQ_FORK_EPOCH`, an irregular state change
is made to upgrade to PQ.

*Note*: Each committee in `ptc_window` for the epoch before the upgrade keeps
its first `PTC_SIZE_PQ` members, assuming `PTC_SIZE_PQ <= PTC_SIZE`. Those of
the upgrade epoch and the next are redrawn from the upgraded state, as the
proposer lookahead is.

```python
def upgrade_to_pq(pre: heze.BeaconState) -> BeaconState:
    epoch = heze.get_current_epoch(pre)
    # [New in PQ:EIP8558]
    remove_unfinalized_pq_registrations(pre)
    # [New in PQ]
    process_validator_pq_registrations(pre)
    # [Modified in PQ:EIP8530]
    validators = compute_validators(pre)

    post = BeaconState(
        genesis_time=pre.genesis_time,
        genesis_validators_root=pre.genesis_validators_root,
        slot=pre.slot,
        fork=Fork(
            previous_version=pre.fork.current_version,
            # [Modified in PQ:EIP8530]
            current_version=PQ_FORK_VERSION,
            epoch=epoch,
        ),
        latest_block_header=pre.latest_block_header,
        block_roots=pre.block_roots,
        state_roots=pre.state_roots,
        historical_roots=pre.historical_roots,
        # [Modified in PQ:EIP8530]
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
        # [Modified in PQ:EIP8390]
        # Removed `current_sync_committee`
        # [Modified in PQ:EIP8390]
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
        # [Modified in PQ:EIP8530]
        pending_deposits=compute_pending_deposits(pre, validators),
        pending_partial_withdrawals=pre.pending_partial_withdrawals,
        pending_consolidations=pre.pending_consolidations,
        # [Modified in PQ:EIP8558]
        proposer_lookahead=ProposerLookahead(),
        # [Modified in PQ:EIP8530]
        builders=compute_builders(pre),
        next_withdrawal_builder_index=pre.next_withdrawal_builder_index,
        execution_payload_availability=pre.execution_payload_availability,
        # [Modified in PQ:EIP8530]
        builder_pending_payments=compute_builder_pending_payments(pre),
        # [Modified in PQ:EIP8530]
        builder_pending_withdrawals=compute_builder_pending_withdrawals(pre),
        latest_execution_payload_bid=pre.latest_execution_payload_bid,
        payload_expected_withdrawals=pre.payload_expected_withdrawals,
        # [Modified in PQ:EIP8530]
        ptc_window=PayloadTimelinessCommitteeWindow(
            data=[PayloadTimelinessCommittee(data=ptc[:PTC_SIZE_PQ]) for ptc in pre.ptc_window]
        ),
        # [Modified in PQ:EIP8530]
        # Removed `validator_pq_registrations`
        # [Modified in PQ:EIP8530]
        # Removed `builder_pq_registrations`
        # [New in PQ:EIP8205]
        validator_preregistrations=ValidatorPreregistrations(),
        # [New in PQ:EIP8205]
        builder_preregistrations=BuilderPreregistrations(),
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
    # Redraw the PTC of the upgrade epoch and the next from the upgraded state
    for offset in range(SLOTS_PER_EPOCH, len(post.ptc_window)):
        slot = Slot(compute_start_slot_at_epoch(epoch) + offset - SLOTS_PER_EPOCH)
        post.ptc_window[offset] = compute_ptc(post, slot)

    return post
```
