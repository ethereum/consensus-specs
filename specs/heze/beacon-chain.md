# Heze -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [New `ValidatorPQRegistrationRequests`](#new-validatorpqregistrationrequests)
  - [New `ValidatorPQRegistrations`](#new-validatorpqregistrations)
  - [New `BuilderPQRegistrationRequests`](#new-builderpqregistrationrequests)
  - [New `BuilderPQRegistrations`](#new-builderpqregistrations)
  - [New `SweepThresholdRequests`](#new-sweepthresholdrequests)
- [Constants](#constants)
  - [Execution-layer triggered requests](#execution-layer-triggered-requests)
  - [Sweep threshold encoding](#sweep-threshold-encoding)
- [Presets](#presets)
  - [Execution](#execution)
- [Containers](#containers)
  - [New containers](#new-containers)
    - [`ValidatorPQRegistrationRequest`](#validatorpqregistrationrequest)
    - [`ValidatorPQRegistration`](#validatorpqregistration)
    - [`BuilderPQRegistrationRequest`](#builderpqregistrationrequest)
    - [`BuilderPQRegistration`](#builderpqregistration)
    - [`SetSweepThresholdRequest`](#setsweepthresholdrequest)
  - [Modified containers](#modified-containers)
    - [`BeaconBlockBody`](#beaconblockbody)
    - [`BeaconState`](#beaconstate)
    - [`ExecutionRequests`](#executionrequests)
- [Helpers](#helpers)
  - [Math](#math)
    - [New `bytes_to_uint16`](#new-bytes_to_uint16)
  - [Predicates](#predicates)
    - [Modified `is_partially_withdrawable_validator`](#modified-is_partially_withdrawable_validator)
  - [Misc](#misc)
    - [New `get_sweep_threshold`](#new-get_sweep_threshold)
    - [New `set_sweep_threshold`](#new-set_sweep_threshold)
  - [Beacon state mutators](#beacon-state-mutators)
    - [New `remove_validator_pq_registration`](#new-remove_validator_pq_registration)
    - [New `remove_builder_pq_registration`](#new-remove_builder_pq_registration)
    - [Modified `initiate_validator_exit`](#modified-initiate_validator_exit)
    - [Modified `initiate_validator_consolidation`](#modified-initiate_validator_consolidation)
    - [Modified `initiate_builder_exit`](#modified-initiate_builder_exit)
    - [Modified `switch_to_compounding_validator`](#modified-switch_to_compounding_validator)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Epoch processing](#epoch-processing)
    - [Modified `apply_pending_deposit`](#modified-apply_pending_deposit)
    - [Modified `process_epoch`](#modified-process_epoch)
    - [Modified `process_effective_balance_updates`](#modified-process_effective_balance_updates)
  - [Block processing](#block-processing)
    - [Modified `process_block`](#modified-process_block)
    - [Parent execution payload](#parent-execution-payload)
      - [Modified `apply_parent_execution_payload`](#modified-apply_parent_execution_payload)
      - [Modified `process_parent_execution_payload`](#modified-process_parent_execution_payload)
    - [Execution payload](#execution-payload)
      - [Modified `get_execution_requests_list`](#modified-get_execution_requests_list)
    - [Withdrawals](#withdrawals)
      - [Modified `get_validators_sweep_withdrawals`](#modified-get_validators_sweep_withdrawals)
    - [Deposits](#deposits)
      - [Modified `get_validator_from_deposit`](#modified-get_validator_from_deposit)
    - [Operations](#operations)
      - [Validator PQ registration requests](#validator-pq-registration-requests)
        - [New `process_validator_pq_registration_request`](#new-process_validator_pq_registration_request)
      - [Builder PQ registration requests](#builder-pq-registration-requests)
        - [New `process_builder_pq_registration_request`](#new-process_builder_pq_registration_request)
      - [Set sweep threshold requests](#set-sweep-threshold-requests)
        - [New `process_set_sweep_threshold_request`](#new-process_set_sweep_threshold_request)

<!-- mdformat-toc end -->

## Introduction

Heze is a consensus-layer upgrade containing a number of features. Including:

- [EIP-8015](https://github.com/ethereum/EIPs/blob/0ebff04bf89b696d51ebf2ff9d029940ef3ed693/EIPS/eip-8015.md):
  Remove `deposit` and `eth1data` fields
- [EIP-8148](https://github.com/ethereum/EIPs/blob/fdb2d92d73d8118920889f6d0afa47169879a06f/EIPS/eip-8148.md):
  Custom sweep threshold for validators
- [EIP-8365](https://github.com/ethereum/EIPs/blob/718595d75a86eafcf6f005c2b79e23ef941381e5/EIPS/eip-8365.md):
  Disallow new `0x00` validators
- [EIP-8483](https://github.com/ethereum/EIPs/blob/03b1c726e1f3c8a2a3ad3a9793e7253c110bb811/EIPS/eip-8483.md):
  Post-Quantum Material Registration

*Note*: These EIPs are in draft and may change or be removed. Each link above
points to the specific version targeted by this specification, which may differ
from the latest published version of the EIPs.

## Types

### New `ValidatorPQRegistrationRequests`

```python
class ValidatorPQRegistrationRequests(ProgressiveList[ValidatorPQRegistrationRequest]):
    """
    The validator PQ registration requests pertaining to a single execution payload.
    """

    LIMIT = MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
```

### New `ValidatorPQRegistrations`

```python
class ValidatorPQRegistrations(ProgressiveList[ValidatorPQRegistration]):
    """
    The registered validator PQ material, at most one entry per validator.
    """

    LIMIT = None
```

### New `BuilderPQRegistrationRequests`

```python
class BuilderPQRegistrationRequests(ProgressiveList[BuilderPQRegistrationRequest]):
    """
    The builder PQ registration requests pertaining to a single execution payload.
    """

    LIMIT = MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD
```

### New `BuilderPQRegistrations`

```python
class BuilderPQRegistrations(ProgressiveList[BuilderPQRegistration]):
    """
    The registered builder PQ material, at most one entry per builder.
    """

    LIMIT = None
```

### New `SweepThresholdRequests`

```python
class SweepThresholdRequests(ProgressiveList[SetSweepThresholdRequest]):
    """
    The set sweep threshold requests pertaining to a single execution payload.
    """

    LIMIT = MAX_SET_SWEEP_THRESHOLD_REQUESTS_PER_PAYLOAD
```

## Constants

### Execution-layer triggered requests

| Name                                     | Value            |
| ---------------------------------------- | ---------------- |
| `VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE` | `Bytes1("0x05")` |
| `BUILDER_PQ_REGISTRATION_REQUEST_TYPE`   | `Bytes1("0x06")` |
| `SWEEP_THRESHOLD_REQUEST_TYPE`           | `Bytes1("0x07")` |

### Sweep threshold encoding

| Name                                | Value       |
| ----------------------------------- | ----------- |
| `SWEEP_THRESHOLD_CREDENTIAL_OFFSET` | `Uint64(1)` |
| `SWEEP_THRESHOLD_CREDENTIAL_LENGTH` | `Uint64(2)` |

## Presets

### Execution

| Name                                                 | Value                     |
| ---------------------------------------------------- | ------------------------- |
| `MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD` | `Uint64(2**10)` (= 1,024) |
| `MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD`   | `Uint64(2**10)` (= 1,024) |
| `MAX_SET_SWEEP_THRESHOLD_REQUESTS_PER_PAYLOAD`       | `Uint64(2**4)` (= 16)     |

## Containers

### New containers

#### `ValidatorPQRegistrationRequest`

*Note*: The SSZ serialization of `ValidatorPQRegistrationRequest` is the
140-byte record returned by the validator predeploy contract. A validator
registers 72 bytes of post-quantum (PQ) material, enough for a new public key
and a RANDAO commitment.

```python
class ValidatorPQRegistrationRequest(Container):
    source_address: ExecutionAddress
    validator_pubkey: BLSPubkey
    pq_data: Bytes72
```

#### `ValidatorPQRegistration`

```python
class ValidatorPQRegistration(Container):
    validator_index: ValidatorIndex
    pq_data: Bytes72
```

#### `BuilderPQRegistrationRequest`

*Note*: The SSZ serialization of `BuilderPQRegistrationRequest` is the 104-byte
record returned by the builder predeploy contract. A builder registers only 36
bytes of PQ material, enough for a new public key, since builders do not
contribute to RANDAO.

```python
class BuilderPQRegistrationRequest(Container):
    source_address: ExecutionAddress
    builder_pubkey: BLSPubkey
    pq_data: Bytes36
```

#### `BuilderPQRegistration`

*Note*: Builder registrations are keyed by public key rather than index, because
a builder index is reused once its builder has withdrawn.

```python
class BuilderPQRegistration(Container):
    builder_pubkey: BLSPubkey
    pq_data: Bytes36
```

#### `SetSweepThresholdRequest`

```python
class SetSweepThresholdRequest(Container):
    source_address: ExecutionAddress
    validator_pubkey: BLSPubkey
    threshold: Gwei
```

### Modified containers

#### `BeaconBlockBody`

```python
class BeaconBlockBody(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=13, gaps=(1, 6))

    randao_reveal: BLSSignature
    # [Modified in Heze:EIP8015]
    # Removed `eth1_data`
    graffiti: Bytes32
    proposer_slashings: ProposerSlashings
    attester_slashings: AttesterSlashings
    attestations: Attestations
    # [Modified in Heze:EIP8015]
    # Removed `deposits`
    voluntary_exits: VoluntaryExits
    sync_aggregate: SyncAggregate
    bls_to_execution_changes: BLSToExecutionChanges
    signed_execution_payload_bid: SignedExecutionPayloadBid
    payload_attestations: PayloadAttestations
    parent_execution_requests: ExecutionRequests
```

#### `BeaconState`

*Note*: This specification gives the PQ material in `validator_pq_registrations`
and `builder_pq_registrations` no meaning beyond requiring its first 36 bytes to
be unique. A later fork that migrates to post-quantum signatures will define how
it is used. These fields are temporary and will be removed after that migration.

```python
class BeaconState(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=48, gaps=(8, 9, 10, 28))

    genesis_time: Uint64
    genesis_validators_root: Root
    slot: Slot
    fork: Fork
    latest_block_header: BeaconBlockHeader
    block_roots: BlockRoots
    state_roots: StateRoots
    historical_roots: HistoricalRoots
    # [Modified in Heze:EIP8015]
    # Removed `eth1_data`
    # [Modified in Heze:EIP8015]
    # Removed `eth1_data_votes`
    # [Modified in Heze:EIP8015]
    # Removed `eth1_deposit_index`
    validators: Validators
    balances: Balances
    randao_mixes: RandaoMixes
    slashings: Slashings
    previous_epoch_participation: EpochParticipation
    current_epoch_participation: EpochParticipation
    justification_bits: JustificationBits
    previous_justified_checkpoint: Checkpoint
    current_justified_checkpoint: Checkpoint
    finalized_checkpoint: Checkpoint
    inactivity_scores: InactivityScores
    current_sync_committee: SyncCommittee
    next_sync_committee: SyncCommittee
    latest_block_hash: Hash32
    next_withdrawal_index: WithdrawalIndex
    next_withdrawal_validator_index: ValidatorIndex
    historical_summaries: HistoricalSummaries
    # [Modified in Heze:EIP8015]
    # Removed `deposit_requests_start_index`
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
    # [New in Heze:EIP8483]
    validator_pq_registrations: ValidatorPQRegistrations
    # [New in Heze:EIP8483]
    builder_pq_registrations: BuilderPQRegistrations
```

#### `ExecutionRequests`

```python
class ExecutionRequests(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=8)

    deposits: DepositRequests
    withdrawals: WithdrawalRequests
    consolidations: ConsolidationRequests
    builder_deposits: BuilderDepositRequests
    builder_exits: BuilderExitRequests
    # [New in Heze:EIP8483]
    validator_pq_registrations: ValidatorPQRegistrationRequests
    # [New in Heze:EIP8483]
    builder_pq_registrations: BuilderPQRegistrationRequests
    # [New in Heze:EIP8148]
    sweep_thresholds: SweepThresholdRequests
```

## Helpers

### Math

#### New `bytes_to_uint16`

```python
def bytes_to_uint16(data: bytes) -> Uint16:
    """
    Return the integer deserialization of ``data`` interpreted as ``ENDIANNESS``-endian.
    """
    return Uint16(int.from_bytes(data, ENDIANNESS))
```

### Predicates

#### Modified `is_partially_withdrawable_validator`

```python
def is_partially_withdrawable_validator(validator: Validator, balance: Gwei) -> bool:
    """
    Check if ``validator`` is partially withdrawable.
    """
    # [New in Heze:EIP8148]
    sweep_threshold = get_sweep_threshold(validator)
    # [Modified in Heze:EIP8148]
    has_sweep_threshold = validator.effective_balance >= sweep_threshold
    # [Modified in Heze:EIP8148]
    has_excess_balance = balance > sweep_threshold
    return (
        has_execution_withdrawal_credential(validator)
        # [Modified in Heze:EIP8148]
        and has_sweep_threshold
        and has_excess_balance
    )
```

### Misc

#### New `get_sweep_threshold`

A validator's sweep threshold is stored in its compounding withdrawal
credentials. The `SWEEP_THRESHOLD_CREDENTIAL_LENGTH` bytes starting at
`SWEEP_THRESHOLD_CREDENTIAL_OFFSET`, which are unused before Heze, hold the
threshold in units of `EFFECTIVE_BALANCE_INCREMENT`, encoded as a little-endian
integer:

| Bytes    | Contents                                         |
| -------- | ------------------------------------------------ |
| `0`      | `COMPOUNDING_WITHDRAWAL_PREFIX` (`0x02`)         |
| `1..2`   | Threshold in `EFFECTIVE_BALANCE_INCREMENT` units |
| `3..11`  | Reserved                                         |
| `12..31` | Execution address                                |

*Note*: The default threshold, `MAX_EFFECTIVE_BALANCE_ELECTRA`, is stored
explicitly. A value that is out of range, including `0`, is read as the default
but is never stored, because deposits, the switch to compounding credentials and
the upgrade to Heze all write a valid threshold. For credentials with any other
prefix, the threshold is `get_max_effective_balance(validator)`.

```python
def get_sweep_threshold(validator: Validator) -> Gwei:
    """
    Get the sweep threshold of ``validator``.
    """
    if not has_compounding_withdrawal_credential(validator):
        return get_max_effective_balance(validator)

    start = SWEEP_THRESHOLD_CREDENTIAL_OFFSET
    end = start + SWEEP_THRESHOLD_CREDENTIAL_LENGTH
    increments = bytes_to_uint16(validator.withdrawal_credentials[start:end])
    threshold = Gwei(increments) * EFFECTIVE_BALANCE_INCREMENT

    if threshold < MIN_ACTIVATION_BALANCE:
        return MAX_EFFECTIVE_BALANCE_ELECTRA
    if threshold > MAX_EFFECTIVE_BALANCE_ELECTRA:
        return MAX_EFFECTIVE_BALANCE_ELECTRA

    return threshold
```

#### New `set_sweep_threshold`

```python
def set_sweep_threshold(validator: Validator, threshold: Gwei) -> None:
    """
    Store ``threshold`` in the compounding withdrawal credentials of ``validator``.
    """
    increments = Uint16(threshold // EFFECTIVE_BALANCE_INCREMENT)

    start = SWEEP_THRESHOLD_CREDENTIAL_OFFSET
    end = start + SWEEP_THRESHOLD_CREDENTIAL_LENGTH
    credentials = validator.withdrawal_credentials
    validator.withdrawal_credentials = Bytes32(
        credentials[:start] + uint_to_bytes(increments) + credentials[end:]
    )
```

### Beacon state mutators

#### New `remove_validator_pq_registration`

```python
def remove_validator_pq_registration(state: BeaconState, validator_index: ValidatorIndex) -> None:
    registrations = state.validator_pq_registrations
    for i, registration in enumerate(registrations):
        if registration.validator_index == validator_index:
            registrations[i] = registrations[len(registrations) - 1]
            registrations.pop()
            return
```

#### New `remove_builder_pq_registration`

```python
def remove_builder_pq_registration(state: BeaconState, builder_pubkey: BLSPubkey) -> None:
    registrations = state.builder_pq_registrations
    for i, registration in enumerate(registrations):
        if registration.builder_pubkey == builder_pubkey:
            registrations[i] = registrations[len(registrations) - 1]
            registrations.pop()
            return
```

#### Modified `initiate_validator_exit`

```python
def initiate_validator_exit(state: BeaconState, index: ValidatorIndex) -> None:
    """
    Initiate the exit of the validator with index ``index``.
    """
    # Return if validator already initiated exit
    validator = state.validators[index]
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return

    # Compute exit queue epoch
    exit_queue_epoch = compute_exit_epoch_and_update_churn(state, validator.effective_balance)

    # Set validator exit epoch and withdrawable epoch
    validator.exit_epoch = exit_queue_epoch
    validator.withdrawable_epoch = validator.exit_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY

    # [New in Heze:EIP8483]
    remove_validator_pq_registration(state, index)
```

#### Modified `initiate_validator_consolidation`

```python
def initiate_validator_consolidation(
    state: BeaconState, source_index: ValidatorIndex, target_index: ValidatorIndex
) -> None:
    """
    Initiate the consolidation of the validator with index ``source_index`` into
    the validator with index ``target_index``.
    """
    source_validator = state.validators[source_index]
    source_validator.exit_epoch = compute_consolidation_epoch_and_update_churn(
        state, source_validator.effective_balance
    )
    source_validator.withdrawable_epoch = (
        source_validator.exit_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    state.pending_consolidations.append(
        PendingConsolidation(source_index=source_index, target_index=target_index)
    )

    # [New in Heze:EIP8483]
    remove_validator_pq_registration(state, source_index)
```

#### Modified `initiate_builder_exit`

```python
def initiate_builder_exit(state: BeaconState, builder_index: BuilderIndex) -> None:
    """
    Initiate the exit of the builder with index ``index``.
    """
    # Set builder exit epoch
    builder = state.builders[builder_index]
    builder.withdrawable_epoch = get_current_epoch(state) + MIN_BUILDER_WITHDRAWABILITY_DELAY

    # [New in Heze:EIP8483]
    remove_builder_pq_registration(state, builder.pubkey)
```

#### Modified `switch_to_compounding_validator`

*Note*: A validator switching to compounding credentials starts at the default
threshold, regardless of what its credentials carried before.

```python
def switch_to_compounding_validator(state: BeaconState, index: ValidatorIndex) -> None:
    validator = state.validators[index]
    validator.withdrawal_credentials = Bytes32(
        COMPOUNDING_WITHDRAWAL_PREFIX + validator.withdrawal_credentials[1:]
    )
    # [New in Heze:EIP8148]
    set_sweep_threshold(validator, MAX_EFFECTIVE_BALANCE_ELECTRA)
    queue_excess_active_balance(state, index)
```

## Beacon chain state transition function

### Epoch processing

#### Modified `apply_pending_deposit`

*Note*: Deposits that would create new validators with BLS withdrawal
credentials are skipped without a refund, including deposits submitted before
Heze. Top-ups to existing validators are unaffected.

```python
def apply_pending_deposit(state: BeaconState, deposit: PendingDeposit) -> None:
    """
    Applies ``deposit`` to the ``state`` without creating validators with BLS withdrawal credentials.
    """
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if deposit.pubkey not in validator_pubkeys:
        # [New in Heze:EIP8365]
        # Do not create validators with BLS withdrawal credentials
        if deposit.withdrawal_credentials[:1] == BLS_WITHDRAWAL_PREFIX:
            return
        # Verify the deposit signature (proof of possession) which is not checked by the deposit contract
        if is_valid_deposit_signature(
            deposit.pubkey, deposit.withdrawal_credentials, deposit.amount, deposit.signature
        ):
            add_validator_to_registry(
                state, deposit.pubkey, deposit.withdrawal_credentials, deposit.amount
            )
    else:
        validator_index = ValidatorIndex(validator_pubkeys.index(deposit.pubkey))
        increase_balance(state, validator_index, deposit.amount)
```

#### Modified `process_epoch`

*Note*: `process_epoch` removes call to `process_eth1_data_reset`.

```python
def process_epoch(state: BeaconState) -> None:
    process_justification_and_finalization(state)
    process_inactivity_updates(state)
    process_rewards_and_penalties(state)
    process_registry_updates(state)
    process_slashings(state)
    # [Modified in Heze:EIP8015]
    # Removed `process_eth1_data_reset`
    process_pending_deposits(state)
    process_pending_consolidations(state)
    process_builder_pending_payments(state)
    process_effective_balance_updates(state)
    process_slashings_reset(state)
    process_randao_mixes_reset(state)
    process_historical_summaries_update(state)
    process_participation_flag_updates(state)
    process_sync_committee_updates(state)
    process_proposer_lookahead(state)
    process_ptc_window(state)
```

#### Modified `process_effective_balance_updates`

*Note*: The function `process_effective_balance_updates` is modified to use
custom sweep thresholds.

```python
def process_effective_balance_updates(state: BeaconState) -> None:
    # Update effective balances with hysteresis
    for index, validator in enumerate(state.validators):
        balance = state.balances[index]
        HYSTERESIS_INCREMENT = Uint64(EFFECTIVE_BALANCE_INCREMENT // HYSTERESIS_QUOTIENT)
        DOWNWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_DOWNWARD_MULTIPLIER
        UPWARD_THRESHOLD = HYSTERESIS_INCREMENT * HYSTERESIS_UPWARD_MULTIPLIER
        # [Modified in Heze:EIP8148]
        sweep_threshold = get_sweep_threshold(validator)

        if (
            balance + DOWNWARD_THRESHOLD < validator.effective_balance
            or validator.effective_balance + UPWARD_THRESHOLD < balance
        ):
            # [Modified in Heze:EIP8148]
            validator.effective_balance = min(
                balance - balance % EFFECTIVE_BALANCE_INCREMENT, sweep_threshold
            )
```

### Block processing

#### Modified `process_block`

*Note*: `process_block` removes call to `process_eth1_data`.

```python
def process_block(state: BeaconState, block: BeaconBlock) -> None:
    parent_slot = state.latest_block_header.slot

    process_parent_execution_payload(state, block)
    process_block_header(state, block)
    process_withdrawals(state)
    process_execution_payload_bid(state, block.body.signed_execution_payload_bid)
    process_randao(state, block.body)
    # [Modified in Heze:EIP8015]
    # Removed `process_eth1_data`
    process_operations(state, block.body, parent_slot)
    process_sync_aggregate(state, block.body.sync_aggregate)
```

#### Parent execution payload

##### Modified `apply_parent_execution_payload`

*Note*: This function queues the builder payment, processes the parent's
execution requests, updates payload availability, and updates the latest block
hash. It is called by `process_parent_execution_payload` during block processing
and by the validator during block production before computing withdrawals.

```python
def apply_parent_execution_payload(
    state: BeaconState,
    requests: ExecutionRequests,
) -> None:
    parent_bid = state.latest_execution_payload_bid
    parent_slot = state.latest_block_header.slot
    parent_epoch = compute_epoch_at_slot(parent_slot)

    # Settle the builder payment before the requests so that a builder exit
    # request is rejected while the payment is pending
    if parent_epoch == get_current_epoch(state):
        payment_index = SLOTS_PER_EPOCH + parent_slot % SLOTS_PER_EPOCH
        settle_builder_payment(state, payment_index)
    elif parent_epoch == get_previous_epoch(state):
        payment_index = parent_slot % SLOTS_PER_EPOCH
        settle_builder_payment(state, payment_index)
    elif parent_bid.value > 0:
        # Parent is older than the previous epoch, its payment entry has been
        # evicted from builder_pending_payments. Append the withdrawal directly.
        state.builder_pending_withdrawals.append(
            BuilderPendingWithdrawal(
                fee_recipient=parent_bid.fee_recipient,
                amount=parent_bid.value,
                builder_index=parent_bid.builder_index,
            )
        )

    # Process execution requests from parent's payload. The execution
    # requests are processed at state.slot (child's slot), not the parent's slot.
    def for_ops(operations: Sequence[Any], fn: Callable[[BeaconState, Any], None]) -> None:
        for operation in operations:
            fn(state, operation)

    for_ops(requests.deposits, process_deposit_request)
    for_ops(requests.withdrawals, process_withdrawal_request)
    for_ops(requests.consolidations, process_consolidation_request)
    for_ops(requests.builder_deposits, process_builder_deposit_request)
    for_ops(requests.builder_exits, process_builder_exit_request)
    # [New in Heze:EIP8483]
    for_ops(requests.validator_pq_registrations, process_validator_pq_registration_request)
    # [New in Heze:EIP8483]
    for_ops(requests.builder_pq_registrations, process_builder_pq_registration_request)
    # [New in Heze:EIP8148]
    for_ops(requests.sweep_thresholds, process_set_sweep_threshold_request)

    # Update parent payload availability and latest block hash
    state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
    state.latest_block_hash = parent_bid.block_hash
```

##### Modified `process_parent_execution_payload`

*Note*: The first block after the fork may build on a full parent from before
the fork, whose bid commits to the Gloas `ExecutionRequests` type. Its execution
requests are verified against that type and cannot include PQ registration or
set sweep threshold requests.

```python
def process_parent_execution_payload(state: BeaconState, block: BeaconBlock) -> None:
    bid = block.body.signed_execution_payload_bid.message
    parent_bid = state.latest_execution_payload_bid
    requests = block.body.parent_execution_requests

    if bid.parent_block_hash != parent_bid.block_hash:
        # Parent was EMPTY -- no execution requests expected
        assert requests == ExecutionRequests.empty()
        return

    # [New in Heze:EIP8483]
    if compute_epoch_at_slot(parent_bid.slot) < HEZE_FORK_EPOCH:
        # Parent was FULL before the fork -- its bid commits to the Gloas type
        assert len(requests.validator_pq_registrations) == 0
        assert len(requests.builder_pq_registrations) == 0
        # [New in Heze:EIP8148]
        assert len(requests.sweep_thresholds) == 0
        requests_root = hash_tree_root(
            gloas.ExecutionRequests(
                deposits=requests.deposits,
                withdrawals=requests.withdrawals,
                consolidations=requests.consolidations,
                builder_deposits=requests.builder_deposits,
                builder_exits=requests.builder_exits,
            )
        )
    else:
        requests_root = hash_tree_root(requests)

    # [Modified in Heze:EIP8483]
    # Parent was FULL -- verify the bid commitment and apply the payload
    assert requests_root == parent_bid.execution_requests_root
    apply_parent_execution_payload(state, requests)
```

#### Execution payload

##### Modified `get_execution_requests_list`

```python
def get_execution_requests_list(execution_requests: ExecutionRequests) -> Sequence[bytes]:
    requests: Sequence[tuple[Bytes1, ProgressiveList]] = [
        (DEPOSIT_REQUEST_TYPE, execution_requests.deposits),
        (WITHDRAWAL_REQUEST_TYPE, execution_requests.withdrawals),
        (CONSOLIDATION_REQUEST_TYPE, execution_requests.consolidations),
        (BUILDER_DEPOSIT_REQUEST_TYPE, execution_requests.builder_deposits),
        (BUILDER_EXIT_REQUEST_TYPE, execution_requests.builder_exits),
        # [New in Heze:EIP8483]
        (VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.validator_pq_registrations),
        # [New in Heze:EIP8483]
        (BUILDER_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.builder_pq_registrations),
        # [New in Heze:EIP8148]
        (SWEEP_THRESHOLD_REQUEST_TYPE, execution_requests.sweep_thresholds),
    ]

    return [
        request_type + ssz_serialize(request_data)
        for request_type, request_data in requests
        if len(request_data) != 0
    ]
```

#### Withdrawals

##### Modified `get_validators_sweep_withdrawals`

```python
def get_validators_sweep_withdrawals(
    state: BeaconState,
    withdrawal_index: WithdrawalIndex,
    prior_withdrawals: Sequence[Withdrawal],
) -> tuple[Sequence[Withdrawal], WithdrawalIndex, Uint64]:
    epoch = get_current_epoch(state)
    validators_limit = min(len(state.validators), MAX_VALIDATORS_PER_WITHDRAWALS_SWEEP)
    withdrawals_limit = MAX_WITHDRAWALS_PER_PAYLOAD
    # There must be at least one space reserved for validator sweep withdrawals
    assert len(prior_withdrawals) < withdrawals_limit

    processed_count = Uint64(0)
    withdrawals: list[Withdrawal] = []
    validator_index = state.next_withdrawal_validator_index
    for _ in range(validators_limit):
        all_withdrawals = list(prior_withdrawals) + withdrawals
        has_reached_limit = len(all_withdrawals) >= withdrawals_limit
        if has_reached_limit:
            break

        validator = state.validators[validator_index]
        balance = get_balance_after_withdrawals(state, validator_index, all_withdrawals)
        if is_fully_withdrawable_validator(validator, balance, epoch):
            withdrawals.append(
                Withdrawal(
                    index=withdrawal_index,
                    validator_index=validator_index,
                    address=ExecutionAddress(validator.withdrawal_credentials[12:]),
                    amount=balance,
                )
            )
            withdrawal_index += 1
        elif is_partially_withdrawable_validator(validator, balance):
            withdrawals.append(
                Withdrawal(
                    index=withdrawal_index,
                    validator_index=validator_index,
                    address=ExecutionAddress(validator.withdrawal_credentials[12:]),
                    # [Modified in Heze:EIP8148]
                    amount=balance - get_sweep_threshold(validator),
                )
            )
            withdrawal_index += 1

        validator_index = (validator_index + 1) % len(state.validators)
        processed_count += 1

    return withdrawals, withdrawal_index, processed_count
```

#### Deposits

##### Modified `get_validator_from_deposit`

*Note*: The function `get_validator_from_deposit` is modified to replace an
out-of-range threshold of a new compounding validator with the default, and to
cap its initial effective balance at the threshold.

```python
def get_validator_from_deposit(
    pubkey: BLSPubkey, withdrawal_credentials: Bytes32, amount: Gwei
) -> Validator:
    validator = Validator(
        pubkey=pubkey,
        withdrawal_credentials=withdrawal_credentials,
        effective_balance=Gwei(0),
        slashed=Boolean(False),
        activation_eligibility_epoch=FAR_FUTURE_EPOCH,
        activation_epoch=FAR_FUTURE_EPOCH,
        exit_epoch=FAR_FUTURE_EPOCH,
        withdrawable_epoch=FAR_FUTURE_EPOCH,
    )

    # [New in Heze:EIP8148]
    if has_compounding_withdrawal_credential(validator):
        set_sweep_threshold(validator, get_sweep_threshold(validator))

    # [Modified in Heze:EIP8148]
    sweep_threshold = get_sweep_threshold(validator)
    validator.effective_balance = min(
        amount - amount % EFFECTIVE_BALANCE_INCREMENT, sweep_threshold
    )

    return validator
```

#### Operations

##### Validator PQ registration requests

###### New `process_validator_pq_registration_request`

*Note*: Invalid requests are ignored. Validators with `0x00` withdrawal
credentials cannot register, and must switch to `0x01` or `0x02` credentials
before registering. Pending and active validators can register PQ material, as
long as the request comes from their withdrawal address and the first 36 bytes
of its PQ data are not registered by another validator. Exited validators cannot
register.

*Note*: The first 36 bytes of the PQ data are intended for a PQ public key.
Before accepting a request, the predeploy contract checks a proof of possession
over them. Because these bytes must be unique, this prevents someone from
front-running a request by registering the same public key first, which would
prevent that request from being accepted.

```python
def process_validator_pq_registration_request(
    state: BeaconState, request: ValidatorPQRegistrationRequest
) -> None:
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if request.validator_pubkey not in validator_pubkeys:
        return
    validator_index = ValidatorIndex(validator_pubkeys.index(request.validator_pubkey))
    validator = state.validators[validator_index]

    # Verify the validator has not initiated an exit
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return

    # Verify the validator has execution withdrawal credentials
    if not has_execution_withdrawal_credential(validator):
        return

    # Verify the request comes from the validator's withdrawal address
    if validator.withdrawal_credentials[12:] != request.source_address:
        return

    # Verify the first 36 bytes of the PQ data are not already registered
    for registration in state.validator_pq_registrations:
        if registration.validator_index == validator_index:
            continue
        if registration.pq_data[:36] == request.pq_data[:36]:
            return

    # Overwrite an existing registration for this validator
    for registration in state.validator_pq_registrations:
        if registration.validator_index == validator_index:
            registration.pq_data = request.pq_data
            return

    state.validator_pq_registrations.append(
        ValidatorPQRegistration(
            validator_index=validator_index,
            pq_data=request.pq_data,
        )
    )
```

##### Builder PQ registration requests

###### New `process_builder_pq_registration_request`

*Note*: Invalid requests are ignored. Pending and active builders can register
PQ material, as long as the request comes from their execution address and its
PQ data is not registered by another builder. Exited builders cannot register.

```python
def process_builder_pq_registration_request(
    state: BeaconState, request: BuilderPQRegistrationRequest
) -> None:
    builder_pubkeys = [builder.pubkey for builder in state.builders]
    if request.builder_pubkey not in builder_pubkeys:
        return
    builder_index = BuilderIndex(builder_pubkeys.index(request.builder_pubkey))
    builder = state.builders[builder_index]

    # Verify the builder has not initiated an exit
    if builder.withdrawable_epoch != FAR_FUTURE_EPOCH:
        return

    # Verify the request comes from the builder's execution address
    if builder.execution_address != request.source_address:
        return

    # Verify the PQ data is not already registered
    for registration in state.builder_pq_registrations:
        if registration.pq_data == request.pq_data:
            return

    # Overwrite an existing registration for this builder
    for registration in state.builder_pq_registrations:
        if registration.builder_pubkey == request.builder_pubkey:
            registration.pq_data = request.pq_data
            return

    state.builder_pq_registrations.append(
        BuilderPQRegistration(
            builder_pubkey=request.builder_pubkey,
            pq_data=request.pq_data,
        )
    )
```

##### Set sweep threshold requests

###### New `process_set_sweep_threshold_request`

*Note*: A request is rejected if its threshold is below the validator's current
balance. This prevents validators from gaming the sweep cycle to bypass the
partial withdrawal queue and perform immediate withdrawals. To lower its
threshold, a validator first withdraws its balance down to at most the desired
threshold with a partial withdrawal request, then sets the threshold.

```python
def process_set_sweep_threshold_request(
    state: BeaconState, request: SetSweepThresholdRequest
) -> None:
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if request.validator_pubkey not in validator_pubkeys:
        return

    index = ValidatorIndex(validator_pubkeys.index(request.validator_pubkey))
    validator = state.validators[index]

    if not has_compounding_withdrawal_credential(validator):
        return
    if validator.withdrawal_credentials[12:] != request.source_address:
        return
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if get_sweep_threshold(validator) == request.threshold:
        return
    if request.threshold < state.balances[index]:
        return
    if request.threshold % EFFECTIVE_BALANCE_INCREMENT != 0:
        return
    if request.threshold < MIN_ACTIVATION_BALANCE:
        return
    if request.threshold > MAX_EFFECTIVE_BALANCE_ELECTRA:
        return

    set_sweep_threshold(validator, request.threshold)
```
