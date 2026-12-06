# PQ -- Fork Logic

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Configs](#configs)
- [Helpers](#helpers)
  - [New `get_validator_pq_registrations`](#new-get_validator_pq_registrations)
  - [New `get_builder_pq_registrations`](#new-get_builder_pq_registrations)
  - [New `compute_validators`](#new-compute_validators)
  - [New `compute_builders`](#new-compute_builders)
  - [New `compute_pending_deposits`](#new-compute_pending_deposits)
  - [New `compute_builder_pending_withdrawals`](#new-compute_builder_pending_withdrawals)
  - [New `compute_builder_pending_payments`](#new-compute_builder_pending_payments)
  - [New `initialize_aggregation_committee_window`](#new-initialize_aggregation_committee_window)
- [Fork to PQ](#fork-to-pq)
  - [Fork trigger](#fork-trigger)
  - [Upgrading the state](#upgrading-the-state)

<!-- mdformat-toc end -->

## Introduction

This document describes the process of the PQ upgrade.

Before the fork, validators register their XMSS public key and VRF root, and
builders their XMSS public key, through [Heze](../../heze/beacon-chain.md) PQ
registrations. At the fork, each validator and builder that registered takes its
XMSS public key in place of its BLS public key, and each validator its VRF root.
Validators and builders keep their indices.

A validator that did not register takes
`keccak256(pubkey + LEGACY_XMSS_PUBKEY_DOMAIN)` of its BLS public key as its
XMSS public key, and `keccak256(pubkey + LEGACY_VRF_ROOT_DOMAIN)` as its VRF
root. No signature verifies against that key. The validator is exited at the
fork and becomes withdrawable `UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY`
epochs later, unless it was already due to become withdrawable sooner, and the
validator sweep then withdraws its balance. A slashed validator instead keeps
its withdrawable epoch, so `process_slashings` still applies its slashing
penalty before the sweep. A validator with `0x00` withdrawal credentials has no
withdrawal address, so its balance stays locked until a later upgrade adds a
quantum-safe way to set one.

A builder that did not register takes
`keccak256(pubkey + LEGACY_XMSS_PUBKEY_DOMAIN)` of its BLS public key as its
XMSS public key, as a validator does, so a legacy deposit for it still tops it
up. It becomes withdrawable at the fork. Builder withdrawals pay its settled
builder payments to their fee recipients, and the builder sweep then withdraws
the rest of its balance to its execution address. Its unsettled payments are
settled at the fork if they have reached the payment quorum, and dropped
otherwise.

A registration is ignored if its XMSS public key is
`keccak256(pubkey + LEGACY_XMSS_PUBKEY_DOMAIN)`, where `pubkey` is the BLS
public key of a validator, or of a builder for a builder registration. This is
the key a validator or builder takes when it does not register, and anyone can
compute it. Otherwise, someone could register it for their own validator or
builder, so that two would share the same XMSS public key.

Pending deposits name their validator by BLS public key. The fork renames a
pending deposit for an existing validator to 16 zero bytes followed by that
validator's XMSS public key, so it still tops up that validator. A top-up for a
validator that did not register is postponed until the validator is
withdrawable, as for any exiting validator, and is then applied without
consuming churn, so the validator sweep withdraws it.

A pending deposit whose public key starts with 16 zero bytes names no BLS public
key, so no signature verifies for it and Heze would drop it. The fork drops it
too. Kept, it would be read as a deposit for an XMSS public key, and would
create a validator that is not exited, without a preregistration of its key.

Any other pending deposit for a new validator is kept as is, as a legacy
deposit. Its validator takes the XMSS public key and VRF root that a validator
that did not register takes, and it is exited at once, so the validator sweep
refunds its balance after the withdrawability delay.

The proposer lookahead and the PTC window are kept, so the slots and votes they
assign to validators that did not register are missed. Each committee in the PTC
window keeps only its first `PTC_SIZE_PQ` members, which are the members that
`compute_ptc` selects for the smaller committee.

*TODO*: Prevent registrations from stealing new deposits. A deposit for a new
validator or builder that is applied after the fork looks for the XMSS public
key `keccak256(pubkey + LEGACY_XMSS_PUBKEY_DOMAIN)` of its BLS public key.
Anyone who sees the deposit before the fork, whether pending or still on the
execution layer, can register that key for their own validator or builder. The
deposit then tops up theirs instead of creating the depositor's. One option is
for the PQ registration system contracts to require a proof of possession of
each registered XMSS public key.

## Configs

Warning: this configuration is not definitive.

| Name              | Value                                 |
| ----------------- | ------------------------------------- |
| `PQ_FORK_VERSION` | `Version("0xe0000000")`               |
| `PQ_FORK_EPOCH`   | `Epoch(18446744073709551615)` **TBD** |

## Helpers

### New `get_validator_pq_registrations`

*[New in PQ:EIP8530]*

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
        if XMSSPubkey(registration.pq_data[:32]) not in legacy_pubkeys
    ]
```

### New `get_builder_pq_registrations`

*[New in PQ:EIP8530]*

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
            pubkey = XMSSPubkey(pq_data[:32])
            vrf_root = Root(pq_data[32:])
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

```python
def compute_pending_deposits(pre: heze.BeaconState, validators: Validators) -> PendingDeposits:
    """
    Return the pending deposits, with those for existing validators updated to
    their XMSS public keys, and those that name no BLS public key dropped.
    """
    validator_pubkeys = [validator.pubkey for validator in pre.validators]
    pending_deposits = PendingDeposits()
    for deposit in pre.pending_deposits:
        if not is_legacy_pubkey(deposit.pubkey):
            continue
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

### New `initialize_aggregation_committee_window`

*[New in PQ:EIP8530]*

```python
def initialize_aggregation_committee_window(state: BeaconState) -> AggregationCommitteeWindow:
    """
    Return the cached aggregation committee window starting from the current
    epoch. Used to initialize the ``aggregation_committee_window`` field in the
    beacon state at genesis and after forks.
    """
    empty_previous_epoch = [AggregationCommittees() for _ in range(SLOTS_PER_EPOCH)]
    current_epoch = get_current_epoch(state)
    start_slot = compute_start_slot_at_epoch(current_epoch)
    end_slot = compute_start_slot_at_epoch(Epoch(current_epoch + MIN_SEED_LOOKAHEAD + 1))
    aggregation_committees = [
        compute_aggregation_committees(state, Slot(slot)) for slot in range(start_slot, end_slot)
    ]
    return AggregationCommitteeWindow(data=empty_previous_epoch + aggregation_committees)
```

## Fork to PQ

### Fork trigger

The fork is triggered at epoch `PQ_FORK_EPOCH`.

### Upgrading the state

*[New in PQ:EIP8205:EIP8530]*

If `state.slot % SLOTS_PER_EPOCH == 0` and
`compute_epoch_at_slot(state.slot) == PQ_FORK_EPOCH`, an irregular state change
is made to upgrade to PQ.

*Note*: `latest_execution_payload_bid` keeps its `execution_requests_root`,
which may commit to the pre-fork `ExecutionRequests` type, whose root differs
from the PQ type even for identical content. The upgrade cannot recompute it
because the state stores only the commitment.

```python
def upgrade_to_pq(pre: heze.BeaconState) -> BeaconState:
    """
    Upgrade the ``pre`` state to PQ.
    """
    epoch = heze.get_current_epoch(pre)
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
        # [Modified in PQ:EIP8530]
        # Removed `current_sync_committee`
        # [Modified in PQ:EIP8530]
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
        proposer_lookahead=pre.proposer_lookahead,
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
        # [New in PQ:EIP8530]
        aggregation_committee_window=AggregationCommitteeWindow(),
    )

    # [New in PQ:EIP8530]
    post.aggregation_committee_window = initialize_aggregation_committee_window(post)

    return post
```
