# Heze -- The Beacon Chain

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [New `ValidatorPQRegistrationRequests`](#new-validatorpqregistrationrequests)
  - [New `ValidatorPQRegistrations`](#new-validatorpqregistrations)
  - [New `BuilderPQRegistrationRequests`](#new-builderpqregistrationrequests)
  - [New `BuilderPQRegistrations`](#new-builderpqregistrations)
- [Constants](#constants)
  - [Execution-layer triggered requests](#execution-layer-triggered-requests)
- [Presets](#presets)
  - [Execution](#execution)
- [Containers](#containers)
  - [New containers](#new-containers)
    - [`ValidatorPQRegistrationRequest`](#validatorpqregistrationrequest)
    - [`ValidatorPQRegistration`](#validatorpqregistration)
    - [`BuilderPQRegistrationRequest`](#builderpqregistrationrequest)
    - [`BuilderPQRegistration`](#builderpqregistration)
  - [Modified containers](#modified-containers)
    - [`BeaconBlockBody`](#beaconblockbody)
    - [`BeaconState`](#beaconstate)
    - [`ExecutionRequests`](#executionrequests)
- [Helpers](#helpers)
  - [Beacon state mutators](#beacon-state-mutators)
    - [New `remove_validator_pq_registration`](#new-remove_validator_pq_registration)
    - [New `remove_builder_pq_registration`](#new-remove_builder_pq_registration)
    - [Modified `initiate_validator_exit`](#modified-initiate_validator_exit)
    - [Modified `initiate_validator_consolidation`](#modified-initiate_validator_consolidation)
    - [Modified `initiate_builder_exit`](#modified-initiate_builder_exit)
- [Beacon chain state transition function](#beacon-chain-state-transition-function)
  - [Epoch processing](#epoch-processing)
    - [Modified `apply_pending_deposit`](#modified-apply_pending_deposit)
    - [Modified `process_epoch`](#modified-process_epoch)
  - [Block processing](#block-processing)
    - [Modified `process_block`](#modified-process_block)
    - [Parent execution payload](#parent-execution-payload)
      - [Modified `apply_parent_execution_payload`](#modified-apply_parent_execution_payload)
      - [Modified `process_parent_execution_payload`](#modified-process_parent_execution_payload)
    - [Execution payload](#execution-payload)
      - [Modified `get_execution_requests_list`](#modified-get_execution_requests_list)
    - [Operations](#operations)
      - [Execution-layer consolidation requests](#execution-layer-consolidation-requests)
        - [Modified `process_consolidation_request`](#modified-process_consolidation_request)
      - [Validator PQ registration requests](#validator-pq-registration-requests)
        - [New `process_validator_pq_registration_request`](#new-process_validator_pq_registration_request)
      - [Builder PQ registration requests](#builder-pq-registration-requests)
        - [New `process_builder_pq_registration_request`](#new-process_builder_pq_registration_request)

<!-- mdformat-toc end -->

## Introduction

Heze is a consensus-layer upgrade containing a number of features. Including:

- [EIP-8015](https://github.com/ethereum/EIPs/blob/0ebff04bf89b696d51ebf2ff9d029940ef3ed693/EIPS/eip-8015.md):
  Remove `deposit` and `eth1data` fields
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

## Constants

### Execution-layer triggered requests

| Name                                     | Value            |
| ---------------------------------------- | ---------------- |
| `VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE` | `Bytes1("0x05")` |
| `BUILDER_PQ_REGISTRATION_REQUEST_TYPE`   | `Bytes1("0x06")` |

## Presets

### Execution

| Name                                                 | Value                     |
| ---------------------------------------------------- | ------------------------- |
| `MAX_VALIDATOR_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD` | `Uint64(2**10)` (= 1,024) |
| `MAX_BUILDER_PQ_REGISTRATION_REQUESTS_PER_PAYLOAD`   | `Uint64(2**10)` (= 1,024) |

## Containers

### New containers

#### `ValidatorPQRegistrationRequest`

*Note*: The SSZ serialization of `ValidatorPQRegistrationRequest` is the
198-byte record returned by the validator predeploy contract. A validator
registers 80 bytes of post-quantum (PQ) material, enough for a new public key
and a RANDAO commitment. When `target_pubkey` differs from `validator_pubkey`,
the validator registers to be consolidated into the target when migrating to
post-quantum signatures. A consolidation has no PQ material and no sweep
threshold, so its `pq_data` and `sweep_threshold` must be zero. Otherwise, the
`sweep_threshold` is a custom sweep threshold, which this specification stores
without validating.

```python
class ValidatorPQRegistrationRequest(Container):
    source_address: ExecutionAddress
    validator_pubkey: BLSPubkey
    pq_data: Bytes80
    target_pubkey: BLSPubkey
    sweep_threshold: Uint16
```

#### `ValidatorPQRegistration`

*Note*: A registration whose `target_index` differs from its `validator_index`
is a consolidation into that target.

*Note*: `slot` is the slot of the latest write to the registration, so a later
fork that uses the registered material can count only registrations written at
or before a finalized slot.

```python
class ValidatorPQRegistration(Container):
    validator_index: ValidatorIndex
    pq_data: Bytes80
    target_index: ValidatorIndex
    sweep_threshold: Uint16
    slot: Slot
```

#### `BuilderPQRegistrationRequest`

*Note*: The SSZ serialization of `BuilderPQRegistrationRequest` is the 108-byte
record returned by the builder predeploy contract. A builder registers only 40
bytes of PQ material, enough for a new public key, since builders do not
contribute to RANDAO.

```python
class BuilderPQRegistrationRequest(Container):
    source_address: ExecutionAddress
    builder_pubkey: BLSPubkey
    pq_data: Bytes40
```

#### `BuilderPQRegistration`

*Note*: Builder registrations are keyed by public key rather than index, because
a builder index is reused once its builder has withdrawn. As for validators,
`slot` is the slot of the latest write to the registration.

```python
class BuilderPQRegistration(Container):
    builder_pubkey: BLSPubkey
    pq_data: Bytes40
    slot: Slot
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
and `builder_pq_registrations` no meaning beyond requiring its first 40 bytes to
be unique, except in validator registrations that are consolidations, where it
is zeroed. A later fork that migrates to post-quantum signatures will define how
the PQ material, the consolidations and the sweep thresholds are used. These
fields are temporary and will be removed after that migration.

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
    ACTIVE_FIELDS = active_fields(width=7)

    deposits: DepositRequests
    withdrawals: WithdrawalRequests
    consolidations: ConsolidationRequests
    builder_deposits: BuilderDepositRequests
    builder_exits: BuilderExitRequests
    # [New in Heze:EIP8483]
    validator_pq_registrations: ValidatorPQRegistrationRequests
    # [New in Heze:EIP8483]
    builder_pq_registrations: BuilderPQRegistrationRequests
```

## Helpers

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

    # Update parent payload availability and latest block hash
    state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
    state.latest_block_hash = parent_bid.block_hash
```

##### Modified `process_parent_execution_payload`

*Note*: The first block after the fork may build on a full parent from before
the fork, whose bid commits to the Gloas `ExecutionRequests` type. Its execution
requests are verified against that type and cannot include PQ registration
requests.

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
    ]

    return [
        request_type + ssz_serialize(request_data)
        for request_type, request_data in requests
        if len(request_data) != 0
    ]
```

#### Operations

##### Execution-layer consolidation requests

###### Modified `process_consolidation_request`

*Note*: A consolidation request is ignored if its target has registered to be
consolidated into another validator when migrating to post-quantum signatures.
Otherwise, the target could be consolidated away before the balance of the
source is moved to it.

```python
def process_consolidation_request(
    state: BeaconState, consolidation_request: ConsolidationRequest
) -> None:
    if is_valid_switch_to_compounding_request(state, consolidation_request):
        validator_pubkeys = [validator.pubkey for validator in state.validators]
        request_source_pubkey = consolidation_request.source_pubkey
        source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
        switch_to_compounding_validator(state, source_index)
        return

    # Verify that source != target, so a consolidation cannot be used as an exit
    if consolidation_request.source_pubkey == consolidation_request.target_pubkey:
        return
    # If the pending consolidations queue is full, consolidation requests are ignored
    if len(state.pending_consolidations) == PENDING_CONSOLIDATIONS_LIMIT:
        return
    # If there is too little available consolidation churn limit, consolidation requests are ignored
    if get_consolidation_churn_limit(state) <= MIN_ACTIVATION_BALANCE:
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    # Verify pubkeys exists
    request_source_pubkey = consolidation_request.source_pubkey
    request_target_pubkey = consolidation_request.target_pubkey
    if request_source_pubkey not in validator_pubkeys:
        return
    if request_target_pubkey not in validator_pubkeys:
        return
    source_index = ValidatorIndex(validator_pubkeys.index(request_source_pubkey))
    target_index = ValidatorIndex(validator_pubkeys.index(request_target_pubkey))
    source_validator = state.validators[source_index]
    target_validator = state.validators[target_index]

    # Verify source withdrawal credentials
    has_correct_credential = has_execution_withdrawal_credential(source_validator)
    is_correct_source_address = (
        source_validator.withdrawal_credentials[12:] == consolidation_request.source_address
    )
    if not (has_correct_credential and is_correct_source_address):
        return

    # Verify that target has compounding withdrawal credentials
    if not has_compounding_withdrawal_credential(target_validator):
        return

    # Verify the source and the target are active
    current_epoch = get_current_epoch(state)
    if not is_active_validator(source_validator, current_epoch):
        return
    if not is_active_validator(target_validator, current_epoch):
        return
    # Verify exits for source and target have not been initiated
    if source_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if target_validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    # Verify the source has been active long enough
    if current_epoch < source_validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return
    # Verify the source has no pending withdrawals in the queue
    if get_pending_balance_to_withdraw(state, source_index) > 0:
        return
    # [New in Heze:EIP8483]
    # Verify the target has not registered to consolidate into another validator
    for registration in state.validator_pq_registrations:
        if (
            registration.validator_index == target_index
            and registration.target_index != target_index
        ):
            return

    initiate_validator_consolidation(state, source_index, target_index)
```

##### Validator PQ registration requests

###### New `process_validator_pq_registration_request`

*Note*: Invalid requests are ignored. Validators with `0x00` withdrawal
credentials cannot register, and must switch to `0x01` or `0x02` credentials
before registering. Pending and active validators can register PQ material, as
long as the request comes from their withdrawal address and the first 40 bytes
of its PQ data are not registered by another validator. Exited validators cannot
register.

*Note*: The first 40 bytes of the PQ data are intended for a PQ public key.
Before accepting a request, the predeploy contract checks a proof of possession
over them. Because these bytes must be unique, this prevents someone from
front-running a request by registering the same public key first, which would
prevent that request from being accepted.

*Note*: A consolidation is ignored unless its PQ data and sweep threshold are
zero. A consolidation is also ignored unless its target has already registered
for itself, so the registration of the target must be processed first. Because a
validator that has registered a consolidation cannot be a target, consolidations
cannot form a loop. A consolidation is also ignored if its source is the target
of a pending consolidation. A later request replaces the registration of its
source, whether or not either is a consolidation.

*Note*: A request only changes the registration of its source. If a validator
registers a consolidation or initiates an exit, the consolidations into it are
kept, and this specification does not act on them. The fork that migrates to
post-quantum signatures is expected to apply a consolidation only if its target
still has a registration for itself, and to treat its source as unregistered
otherwise.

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

    if request.target_pubkey == request.validator_pubkey:
        target_index = validator_index

        # Verify the first 40 bytes of the PQ data are not already registered
        for registration in state.validator_pq_registrations:
            if registration.validator_index == validator_index:
                continue
            # Consolidations have no PQ data
            if registration.target_index != registration.validator_index:
                continue
            if registration.pq_data[:40] == request.pq_data[:40]:
                return
    else:
        # Verify the PQ data is zeroed
        if request.pq_data != Bytes80():
            return

        # Verify the sweep threshold is zero
        if request.sweep_threshold != 0:
            return

        if request.target_pubkey not in validator_pubkeys:
            return
        target_index = ValidatorIndex(validator_pubkeys.index(request.target_pubkey))

        # Verify the validator is not the target of a pending consolidation
        for pending_consolidation in state.pending_consolidations:
            if pending_consolidation.target_index == validator_index:
                return

        # Verify the target has registered for itself
        registered_indices = [
            registration.validator_index
            for registration in state.validator_pq_registrations
            if registration.target_index == registration.validator_index
        ]
        if target_index not in registered_indices:
            return

    # Overwrite an existing registration for the validator
    for registration in state.validator_pq_registrations:
        if registration.validator_index == validator_index:
            registration.pq_data = request.pq_data
            registration.target_index = target_index
            registration.sweep_threshold = request.sweep_threshold
            registration.slot = state.slot
            return

    state.validator_pq_registrations.append(
        ValidatorPQRegistration(
            validator_index=validator_index,
            pq_data=request.pq_data,
            target_index=target_index,
            sweep_threshold=request.sweep_threshold,
            slot=state.slot,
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
            registration.slot = state.slot
            return

    state.builder_pq_registrations.append(
        BuilderPQRegistration(
            builder_pubkey=request.builder_pubkey,
            pq_data=request.pq_data,
            slot=state.slot,
        )
    )
```
