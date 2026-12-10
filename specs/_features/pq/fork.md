# PQ -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [New `set_max_effective_balance`](#new-set_max_effective_balance)
  - [New `merge_consolidation_registrations`](#new-merge_consolidation_registrations)
  - [New `get_validator_pq_registrations`](#new-get_validator_pq_registrations)
  - [New `get_builder_pq_registrations`](#new-get_builder_pq_registrations)
  - [New `compute_validators`](#new-compute_validators)
  - [New `compute_builders`](#new-compute_builders)
  - [New `compute_pending_deposits`](#new-compute_pending_deposits)
  - [New `compute_builder_pending_withdrawals`](#new-compute_builder_pending_withdrawals)
  - [New `compute_builder_pending_payments`](#new-compute_builder_pending_payments)
  - [New `compute_upgrade_attesting_set`](#new-compute_upgrade_attesting_set)
- [Fork to PQ](#fork-to-pq)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

This document describes the process of the PQ upgrade.

Validators and builders registered their XMSS public keys in Heze. As in
EIP-8530, the upgrade puts each registered key in place of the BLS public key of
its validator or builder, with a validator's VRF root next to it, and removes
the registrations from the state. Validators and builders keep their indices.

A validator that did not register gets a key derived from its BLS public key,
which no one can sign with. It is exited at the upgrade and becomes withdrawable
`UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` epochs later, unless it was
already due to become withdrawable sooner, as in EIP-8530. The exits consume no
churn. A slashed validator keeps its withdrawable epoch, so `process_slashings`
still applies its slashing penalty before the sweep. A validator with `0x00`
withdrawal credentials has no withdrawal address, so its balance stays locked
until a later upgrade adds a quantum-safe way to set one.

Validators that registered a consolidation entry are first consolidated into
their targets, with no churn, see
[`merge_consolidation_registrations`](#new-merge_consolidation_registrations).
Every registration left then holds a key.

The registered validators that are active in an epoch are the candidates of its
attesting set: those active at the upgrade for the upgrade epoch, and also those
activated at the next epoch for the next. The core of the upgrade epoch is the
`CORE_SIZE` largest, ties broken by the upgrade epoch's seed, see
`get_core_rank`, with no entry budget. The next epoch keeps that core, less any
validator that is no longer a candidate then, so a validator activated at the
next epoch can be drawn into its orbit but enters the core only through
`update_core`, within the entry budget. Each orbit is drawn from the other
candidates of its epoch. No registered validator is exiting or slashed, since
Heze removes the registration of a validator that initiates an exit or a
consolidation, and slashing initiates an exit. Every other registered validator
is active outside the attesting set. Its validator record does not change: a
registered validator that was not yet active keeps waiting, and is activated as
before the upgrade.

The attesting set starts at the upgrade epoch, so the epoch before it is left to
Heze: in the upgraded state no validator attests in it, so the committees a
later state computes for it are empty, and no attestation whose target is before
the upgrade epoch can be included in a block after the upgrade. Its BLS votes
count in justification only through the processing of that epoch, before the
upgrade; if it is not justified then, it never is. At the end of the upgrade
epoch no validator is rewarded for it, and only a slashed validator is
penalized: its participation flags are not counted. The committees of the epoch
before the upgrade, of the upgrade epoch and of the next change at the upgrade,
after their seeds are fixed, so duties, committees and committee caches for them
must be computed from the upgraded state. Fast confirmation reads the committees
of slots before the upgrade from upgraded states, in which they are empty, so it
should not confirm a block across the upgrade until the justified checkpoint is
at or after the upgrade epoch.

A builder that did not register gets a derived key too, so the upgrade exits it,
as in EIP-8530: it becomes withdrawable at the upgrade epoch, and the builder
sweep withdraws its balance. Its pending payments that reached the quorum are
paid, as withdrawals, and its other pending payments are cleared, since it can
no longer sign the envelope that would settle them.

Pending deposits are kept. A deposit for an existing validator is renamed to its
XMSS public key, so it stays a top-up; a deposit for a new validator keeps its
BLS public key, so the validator it creates is exited at once. A top-up for a
validator that did not register and is exited is postponed until the validator
is withdrawable, as for any exiting validator, and is then applied without
consuming churn, so the validator sweep withdraws it. Every other pending
deposit is applied as a deposit made after the upgrade is.

The exit queue starts again at the upgrade, as at the Electra upgrade. Every
validator that was exiting did not register, since Heze removes the registration
on an exit or a consolidation, so the upgrade exits it at the upgrade epoch, and
the queue holds no exit that is still to come. Without the reset, later exits
and partial withdrawals would wait behind exits that already happened. The
consolidation queue is carried, as in EIP-8530: a pending consolidation applies
in queue order once its source is withdrawable, and the upgrade can leave a
source withdrawable up to `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` epochs
later. A reset queue would make a later consolidation's source withdrawable
first, so the sweep would withdraw its balance while it waits behind that
source, and the consolidation would move nothing.

The registrations are taken from the state the upgrade starts from, including
those processed in epochs that are not yet finalized, with no further finality
check: the validators they name attest and propose from the upgrade epoch on.
Another branch can carry different registrations, or different keys for the same
validator. A registration rewritten after the last finalized checkpoint before
the upgrade can therefore name different keys on two branches, and since no
validator registers after the upgrade, nothing ends the difference. A conflict
whose last shared finalized checkpoint is before the upgrade does not hold the
stake of those validators accountable; a conflict whose last shared finalized
checkpoint is at or after the upgrade does. This is accepted. Heze stores no
epoch for a registration, so a check would need new state; an upgrade that
activates only on a finalized epoch closes it.

Registration ends at the upgrade. A validator that did not register is exited,
as in EIP-8530, and cannot register later: it is withdrawable
`UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY` epochs after the upgrade.

The proposer lookahead is computed again from the upgraded state, as at the Fulu
upgrade, with the same seeds. So every proposer of the upgrade epoch and the
next is a registered validator, in the attesting set or not, as in every later
epoch, and no slot goes to a validator that did not register and is exited at
the upgrade. The upgrade needs at least one registered validator, as every later
epoch does. The PTC window is kept, so the votes it assigns to validators that
did not register are missed. Each committee in it keeps only its first
`PTC_SIZE_PQ` members, which are the members that `compute_ptc` selects for the
smaller committee. This assumes `PTC_SIZE_PQ <= PTC_SIZE`.

## Configs

Warning: this configuration is not definitive.

| Name              | Value                                 |
| ----------------- | ------------------------------------- |
| `PQ_FORK_VERSION` | `Version("0xef000000")`               |
| `PQ_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Helpers

### New `set_max_effective_balance`

*[New in PQ]*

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
        if registration.pq_data[:24] != PQ_CONSOLIDATION_PREFIX
    ]
    target_of: dict[ValidatorIndex, ValidatorIndex] = {}
    for registration in pre.validator_pq_registrations:
        if registration.pq_data[:24] != PQ_CONSOLIDATION_PREFIX:
            continue
        target_pubkey = BLSPubkey(registration.pq_data[24:])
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
            if registration.pq_data[:24] != PQ_CONSOLIDATION_PREFIX
        ]
    )
    for consolidation in pre.pending_consolidations:
        if consolidation.target_index in target_of:
            consolidation.target_index = target_of[consolidation.target_index]
    for withdrawal in pre.pending_partial_withdrawals:
        if withdrawal.validator_index in target_of:
            withdrawal.validator_index = target_of[withdrawal.validator_index]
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
public key. The validator it creates after the fork is exited at once, so the
deposit is refunded.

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

### New `compute_upgrade_attesting_set`

*[New in PQ]*

*Note*: The next epoch keeps the core of the upgrade epoch, ranked with the
upgrade epoch's seed, less any validator that is no longer a candidate then.
With no entry budget at the upgrade, ranking the next epoch's core anew would
let a validator activated at the next epoch, or one tied at the cut under
another seed, take a seat without the budget.

```python
def compute_upgrade_attesting_set(post: BeaconState, epoch: Epoch) -> AttestingSet:
    """
    Return the attesting set of ``epoch`` at the upgrade: the largest candidates
    of the upgrade epoch as the core, with no entry budget, and an orbit drawn
    from the other candidates of ``epoch``.
    """
    upgrade_epoch = get_current_epoch(post)
    upgrade_candidates = get_attesting_candidates(post, upgrade_epoch)
    upgrade_core = get_core_entrants(post, upgrade_epoch, set(), upgrade_candidates)[:CORE_SIZE]
    # The next epoch keeps the upgrade epoch's core
    candidates = get_attesting_candidates(post, epoch)
    core = [index for index in upgrade_core if index in candidates]
    return compute_attesting_set(post, epoch, sorted(core), candidates)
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
    # [Modified in PQ:EIP8530]
    validators = compute_validators(pre)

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
        consolidation_balance_to_consume=pre.consolidation_balance_to_consume,
        earliest_consolidation_epoch=pre.earliest_consolidation_epoch,
        # [Modified in PQ:EIP8530]
        pending_deposits=compute_pending_deposits(pre, validators),
        pending_partial_withdrawals=pre.pending_partial_withdrawals,
        pending_consolidations=pre.pending_consolidations,
        # [Modified in PQ]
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
        # [Modified in PQ]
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
        # [New in PQ]
        attesting_sets=AttestingSets(),
        # [New in PQ]
        core_entry_balance=Gwei(0),
    )

    # [New in PQ]
    # The epoch before the upgrade is left to Heze: no validator attests in it
    if epoch > GENESIS_EPOCH:
        previous_epoch = Epoch(epoch - 1)
        post.attesting_sets[previous_epoch % ATTESTING_SET_EPOCHS] = AttestingSet(
            epoch=previous_epoch,
            core=AttestingSetIndices(),
            orbit=AttestingSetIndices(),
            orbit_candidate_count=Uint64(0),
        )
    # The attesting sets of the upgrade epoch and the next
    for next_epoch in (epoch, epoch + 1):
        attesting_set = compute_upgrade_attesting_set(post, Epoch(next_epoch))
        post.attesting_sets[next_epoch % ATTESTING_SET_EPOCHS] = attesting_set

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
    # The exit queue starts again, as at the Electra upgrade
    post.exit_balance_to_consume = get_exit_churn_limit(post)

    return post
```
