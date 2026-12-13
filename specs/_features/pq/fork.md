# PQ -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [New `set_max_effective_balance`](#new-set_max_effective_balance)
  - [New `get_consolidation_targets`](#new-get_consolidation_targets)
  - [New `apply_upgrade_consolidation`](#new-apply_upgrade_consolidation)
  - [New `settle_consolidation_target`](#new-settle_consolidation_target)
  - [New `retarget_pending_operations`](#new-retarget_pending_operations)
  - [New `remove_unfinalized_registrations`](#new-remove_unfinalized_registrations)
  - [New `merge_consolidation_registrations`](#new-merge_consolidation_registrations)
  - [New `get_validator_pq_registrations`](#new-get_validator_pq_registrations)
  - [New `get_builder_pq_registrations`](#new-get_builder_pq_registrations)
  - [New `compute_validators`](#new-compute_validators)
  - [New `compute_builders`](#new-compute_builders)
  - [New `compute_pending_deposits`](#new-compute_pending_deposits)
  - [New `compute_legacy_refund_pubkey`](#new-compute_legacy_refund_pubkey)
  - [New `refund_legacy_pending_deposits`](#new-refund_legacy_pending_deposits)
  - [New `compute_builder_pending_withdrawals`](#new-compute_builder_pending_withdrawals)
  - [New `compute_builder_pending_payments`](#new-compute_builder_pending_payments)
  - [New `initialize_attesting_sets`](#new-initialize_attesting_sets)
- [Fork to PQ](#fork-to-pq)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

This document describes the process of the PQ upgrade.

As in EIP-8530, the upgrade puts each XMSS public key registered in Heze in
place of the BLS public key of its validator or builder, with a validator's VRF
root, and removes the registrations from the state. A validator or builder that
did not register gets a key derived from its BLS public key, which no one can
sign with, and is exited at the upgrade without consuming churn. Only finalized
registrations count, see
[`remove_unfinalized_registrations`](#new-remove_unfinalized_registrations).
Validators that registered a consolidation entry are first consolidated into
their targets, see
[`merge_consolidation_registrations`](#new-merge_consolidation_registrations).

A deposit still pending at the upgrade for a validator that does not exist is
refunded at the upgrade, see
[`refund_legacy_pending_deposits`](#new-refund_legacy_pending_deposits).

Attesting sets have `MIN_SEED_LOOKAHEAD` epochs of lookahead, so the upgrade
computes those of the upgrade epoch and the next, and recomputes the proposer
lookahead, from the upgraded state. The upgrade needs at least `SLOTS_PER_EPOCH`
active, unslashed validators whose registrations are finalized, in the upgrade
epoch and in the next, so that each slot's committees can draw a PTC. The epoch
before the upgrade gets an empty attesting set.

The PTC window keeps the first `PTC_SIZE_PQ` members of each committee of the
epoch before the upgrade, which assumes `PTC_SIZE_PQ <= PTC_SIZE`, and redraws
those of the upgrade epoch and the next from the upgraded state, like the
proposers.

## Configs

Warning: this configuration is not definitive.

| Name              | Value                                 |
| ----------------- | ------------------------------------- |
| `PQ_FORK_VERSION` | `Version("0xef000000")`               |
| `PQ_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Helpers

### New `set_max_effective_balance`

*[New in PQ:EIP8558]*

```python
def set_max_effective_balance(validator: heze.Validator, max_effective_balance: Gwei) -> None:
    """
    Store ``max_effective_balance`` in bytes 1 and 2 of the compounding
    withdrawal credentials of ``validator``.
    """
    credentials = validator.withdrawal_credentials
    increments = Uint16(max_effective_balance // EFFECTIVE_BALANCE_INCREMENT)
    validator.withdrawal_credentials = Bytes32(
        credentials[:1] + uint_to_bytes(increments) + credentials[3:]
    )
```

### New `get_consolidation_targets`

*[New in PQ:EIP8558]*

```python
def get_consolidation_targets(
    pre: heze.BeaconState,
    key_holders: set[ValidatorIndex],
    consolidation_entries: Sequence[heze.ValidatorPQRegistration],
) -> dict[ValidatorIndex, ValidatorIndex]:
    """
    Return the qualifying target of each consolidation entry in
    ``consolidation_entries``.
    """
    validator_indices = {
        validator.pubkey: ValidatorIndex(index) for index, validator in enumerate(pre.validators)
    }
    target_of: dict[ValidatorIndex, ValidatorIndex] = {}
    for entry in consolidation_entries:
        target_pubkey = BLSPubkey(entry.pq_data[24:])
        if target_pubkey not in validator_indices:
            continue
        target = validator_indices[target_pubkey]
        if target not in key_holders:
            continue
        source = entry.validator_index
        target_validator = pre.validators[target]
        source_validator = pre.validators[source]
        if not heze.has_compounding_withdrawal_credential(target_validator):
            continue
        if (
            target_validator.withdrawal_credentials[12:]
            != source_validator.withdrawal_credentials[12:]
        ):
            continue
        target_of[source] = target
    return target_of
```

### New `apply_upgrade_consolidation`

*[New in PQ:EIP8558]*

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

### New `settle_consolidation_target`

*[New in PQ:EIP8558]*

```python
def settle_consolidation_target(pre: heze.BeaconState, target: ValidatorIndex) -> None:
    """
    Set ``target``'s effective balance from its balance, raising its stored cap
    to ``MAX_EFFECTIVE_BALANCE_PQ`` when above
    ``MAX_EFFECTIVE_BALANCE_ELECTRA``.
    """
    balance = pre.balances[target]
    target_validator = pre.validators[target]
    target_validator.effective_balance = min(
        balance - balance % EFFECTIVE_BALANCE_INCREMENT, MAX_EFFECTIVE_BALANCE_PQ
    )
    if target_validator.effective_balance > MAX_EFFECTIVE_BALANCE_ELECTRA:
        set_max_effective_balance(target_validator, MAX_EFFECTIVE_BALANCE_PQ)
```

### New `retarget_pending_operations`

*[New in PQ:EIP8558]*

```python
def retarget_pending_operations(
    pre: heze.BeaconState, target_of: dict[ValidatorIndex, ValidatorIndex]
) -> None:
    """
    Move pending consolidations into a merged source and pending partial
    withdrawals from a merged source to its target.
    """
    for consolidation in pre.pending_consolidations:
        if consolidation.target_index in target_of:
            consolidation.target_index = target_of[consolidation.target_index]
    for withdrawal in pre.pending_partial_withdrawals:
        if withdrawal.validator_index in target_of:
            withdrawal.validator_index = target_of[withdrawal.validator_index]
```

### New `remove_unfinalized_registrations`

*[New in PQ:EIP8558]*

*Note*: A registration counts only once finalized, as a pending deposit is
processed only once finalized. Branches that agree on finality then give each
validator index the same key, or the derived key on one of them, never two keys
anyone can sign with. A validator whose registration was last written after the
finalized slot counts as unregistered, even if an earlier version of it was
finalized.

```python
def remove_unfinalized_registrations(pre: heze.BeaconState) -> None:
    """
    Remove every validator registration last written after the finalized slot
    of ``pre``.
    """
    finalized_slot = compute_start_slot_at_epoch(pre.finalized_checkpoint.epoch)
    pre.validator_pq_registrations = heze.ValidatorPQRegistrations(
        data=[
            registration
            for registration in pre.validator_pq_registrations
            if registration.slot <= finalized_slot
        ]
    )
```

### New `merge_consolidation_registrations`

*[New in PQ:EIP8558]*

*Note*: Only one hop is followed, without consuming churn, and any entry whose
target does not qualify is dropped. A pending deposit for a merged source stays
on the source to be withdrawn by the sweep, and the target keeps its own VRF
root.

```python
def merge_consolidation_registrations(pre: heze.BeaconState) -> None:
    """
    Consolidate each validator that registered a consolidation entry into its
    target, and remove every consolidation entry.
    """
    key_registrations: list[heze.ValidatorPQRegistration] = []
    key_holders: set[ValidatorIndex] = set()
    consolidation_entries: list[heze.ValidatorPQRegistration] = []
    for registration in pre.validator_pq_registrations:
        if registration.pq_data[:24] == PQ_CONSOLIDATION_PREFIX:
            consolidation_entries.append(registration)
        else:
            key_registrations.append(registration)
            key_holders.add(registration.validator_index)

    target_of = get_consolidation_targets(pre, key_holders, consolidation_entries)
    targets: set[ValidatorIndex] = set()
    for source, target in target_of.items():
        apply_upgrade_consolidation(pre, source, target)
        targets.add(target)
    for target in targets:
        settle_consolidation_target(pre, target)

    pre.validator_pq_registrations = heze.ValidatorPQRegistrations(data=key_registrations)
    retarget_pending_operations(pre, target_of)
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
    Return the validator registrations, except those whose XMSS public key is
    derived from the BLS public key of a validator.
    """
    legacy_pubkeys = [compute_legacy_xmss_pubkey(validator.pubkey) for validator in pre.validators]
    return [
        registration
        for registration in pre.validator_pq_registrations
        if XMSSPubkey(registration.pq_data[:36]) not in legacy_pubkeys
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

### New `compute_validators`

*[New in PQ:EIP8530]*

*Note*: A slashed validator without a PQ registration keeps its withdrawable
epoch, so `process_slashings` still applies its penalty.

```python
def compute_validators(pre: heze.BeaconState) -> Validators:
    """
    Return the validators with their XMSS public keys and VRF roots. An
    unregistered validator gets keys derived from its BLS public key and is
    exited.
    """
    epoch = heze.get_current_epoch(pre)
    registered = {
        registration.validator_index: registration.pq_data
        for registration in get_validator_pq_registrations(pre)
    }
    validators = Validators()
    for index, validator in enumerate(pre.validators):
        if ValidatorIndex(index) in registered:
            pq_data = registered[ValidatorIndex(index)]
            pubkey = XMSSPubkey(pq_data[:36])
            vrf_root = VRFRoot(pq_data[36:])
            exit_epoch = validator.exit_epoch
            withdrawable_epoch = validator.withdrawable_epoch
        else:
            pubkey = compute_legacy_xmss_pubkey(validator.pubkey)
            vrf_root = compute_legacy_vrf_root(validator.pubkey)
            exit_epoch = min(validator.exit_epoch, epoch)
            if validator.slashed:
                withdrawable_epoch = validator.withdrawable_epoch
            else:
                withdrawable_epoch = min(
                    validator.withdrawable_epoch,
                    Epoch(epoch + UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY),
                )
        validators.append(
            Validator(
                pubkey=pubkey,
                vrf_root=vrf_root,
                withdrawal_credentials=validator.withdrawal_credentials,
                effective_balance=validator.effective_balance,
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
public key, and is refunded by
[`refund_legacy_pending_deposits`](#new-refund_legacy_pending_deposits).

```python
def compute_pending_deposits(pre: heze.BeaconState, validators: Validators) -> PendingDeposits:
    """
    Return the pending deposits, with those for existing validators updated to
    their XMSS public keys.
    """
    validator_pubkeys = [validator.pubkey for validator in pre.validators]
    pending_deposits = PendingDeposits()
    for deposit in pre.pending_deposits:
        if deposit.pubkey in validator_pubkeys:
            validator = validators[validator_pubkeys.index(deposit.pubkey)]
            pubkey = Bytes48(XMSS_DEPOSIT_PREFIX + validator.pubkey)
        else:
            pubkey = deposit.pubkey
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

### New `compute_legacy_refund_pubkey`

*[New in PQ:EIP8530]*

```python
def compute_legacy_refund_pubkey(deposit: PendingDeposit) -> XMSSPubkey:
    """
    Return the XMSS public key of the validator that refunds ``deposit``,
    derived from its BLS public key and its withdrawal credentials.
    """
    return XMSSPubkey(
        shake256(deposit.pubkey + deposit.withdrawal_credentials + LEGACY_REFUND_PUBKEY_DOMAIN)
    )
```

### New `refund_legacy_pending_deposits`

*[New in PQ:EIP8530]*

*Note*: A key derived from the BLS public key alone can be taken by an earlier
deposit with other withdrawal credentials, which the deposit would then top up.
The key of the refund validator is bound to the withdrawal credentials of the
deposit, and the validator is created here, before any other deposit is
processed. No one can sign with that key, so branches that agree on finality
still never give a validator index two keys anyone can sign with.

```python
def refund_legacy_pending_deposits(state: BeaconState) -> None:
    """
    Move each pending deposit that names a BLS public key to an exited
    validator with the withdrawal credentials of the deposit.
    """
    epoch = get_current_epoch(state)
    refund_indices: dict[XMSSPubkey, ValidatorIndex] = {}
    pending_deposits = PendingDeposits()
    for deposit in state.pending_deposits:
        if not is_legacy_pubkey(deposit.pubkey):
            pending_deposits.append(deposit)
            continue
        # Do not create validators with BLS withdrawal credentials
        if deposit.withdrawal_credentials[:1] == BLS_WITHDRAWAL_PREFIX:
            continue
        pubkey = compute_legacy_refund_pubkey(deposit)
        if pubkey in refund_indices:
            increase_balance(state, refund_indices[pubkey], deposit.amount)
            continue
        index = get_index_for_new_validator(state)
        add_validator_to_registry(
            state,
            pubkey,
            compute_legacy_vrf_root(deposit.pubkey),
            deposit.withdrawal_credentials,
            deposit.amount,
        )
        validator = state.validators[index]
        validator.exit_epoch = epoch
        validator.withdrawable_epoch = epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
        refund_indices[pubkey] = index
    state.pending_deposits = pending_deposits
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

*Note*: The core of the upgrade epoch is its largest non-exiting candidates,
with no entry budget. The next epoch keeps that core.

```python
def initialize_attesting_sets(state: BeaconState) -> None:
    """
    Set an empty attesting set for the epoch before the upgrade, and compute
    the attesting sets of the upgrade epoch and the next.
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

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == PQ_FORK_EPOCH`, an irregular state change
is made to upgrade to PQ.

```python
def upgrade_to_pq(pre: heze.BeaconState) -> BeaconState:
    epoch = heze.get_current_epoch(pre)
    # [New in PQ:EIP8558]
    remove_unfinalized_registrations(pre)
    # [New in PQ:EIP8558]
    merge_consolidation_registrations(pre)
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

    # [New in PQ:EIP8530]
    refund_legacy_pending_deposits(post)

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
