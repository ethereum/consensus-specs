# PQ -- One-time validator signing key rotation

**Research draft.** The execution address of an active validator can hand off
its consensus duties to a new XMSS key once, without exiting or moving stake.
The request comes from the execution layer, like a withdrawal request. The
validator index, execution address, VRF root, balance and committee selection
stay unchanged. No new gossip topic is needed.

The original key takes no part, so a validator with a lost key can rotate. The
signing key alone can no longer rotate. The original key loses its exit
authority at the switch and stops being slashable
`MIN_VALIDATOR_WITHDRAWABILITY_DELAY` epochs later, like the key of an exited
validator.

## Rules

- The execution address of the validator calls the key rotation contract with
  the original key and the replacement key. The request reaches the beacon chain
  with the other execution requests of the payload. A request that fails a check
  is ignored, and the block stays valid.
- A request is ignored during an inactivity leak. With the limit of requests per
  payload, this bounds the rotations that a long fork can leave on one branch
  only.
- The beacon chain sets the switch epoch `S` to `4 + MIN_SEED_LOOKAHEAD` epochs
  after the epoch that processes the request. Four epochs are a proposed
  finality margin. The extra lookahead allows signing proposer preferences ahead
  of the proposal. Branches that process the request in different epochs switch
  at different epochs. Consensus follows the record of each branch, independent
  of local observation time.
- Both signers resolve the key of a duty from a finalized state with
  `get_safe_duty_pubkey`, and sign only when it returns their own key. If
  finality falls `4 + MIN_SEED_LOOKAHEAD` epochs behind the duty while no record
  is finalized, both abstain. Share one slashing history by validator index
  across both signers. Use separate durable leaf counters.
- Keep the original key in `Validator.pubkey`. Resolve every duty signature by
  its own duty epoch. Never try both keys as a fallback for a duty. Slashing
  evidence is the exception. Once a rotation is recorded, either key signs
  evidence for any epoch, since the record binds both keys to the validator. The
  original key stops counting `MIN_VALIDATOR_WITHDRAWABILITY_DELAY` epochs after
  the switch. Exit and slashing do not erase the record.
- A voluntary exit follows the signing key. The original key exits before the
  switch and the replacement key from the switch.

## Constants

*Note*: The request comes from a new system contract, whose address, fee and
queue are to be specified. It is expected to follow the withdrawal request
contract and to set `source_address` to its caller.

| Name                        | Value            |
| --------------------------- | ---------------- |
| `KEY_ROTATION_REQUEST_TYPE` | `Bytes1("0x0b")` |

## Presets

| Name                                    | Value                |
| --------------------------------------- | -------------------- |
| `MAX_KEY_ROTATION_REQUESTS_PER_PAYLOAD` | `Uint64(2**0)` (= 1) |

## Data structures

### New `KeyRotationRequest`

```python
class KeyRotationRequest(Container):
    source_address: ExecutionAddress
    validator_pubkey: XMSSPubkey
    new_pubkey: XMSSPubkey
```

### New `KeyRotationRequests`

```python
class KeyRotationRequests(ProgressiveList[KeyRotationRequest]):
    """
    The key rotation requests pertaining to a single execution payload.
    """

    LIMIT = MAX_KEY_ROTATION_REQUESTS_PER_PAYLOAD
```

### New `KeyRotation`

```python
class KeyRotation(Container):
    validator_index: ValidatorIndex
    new_pubkey: XMSSPubkey
    switch_epoch: Epoch
```

### New `KeyRotations`

The list starts empty at genesis and upgrade. Its length cannot exceed the
number of validators. Clients should index entries by validator index and
replacement key per branch. Linear searches only define semantics.

```python
class KeyRotations(ProgressiveList[KeyRotation]):
    LIMIT = None
```

### Modified `ExecutionRequests`

```python
class ExecutionRequests(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=12)

    deposits: DepositRequests
    withdrawals: WithdrawalRequests
    consolidations: ConsolidationRequests
    builder_deposits: BuilderDepositRequests
    builder_exits: BuilderExitRequests
    validator_pq_registrations: ValidatorPQRegistrationRequests
    builder_pq_registrations: BuilderPQRegistrationRequests
    validator_preregistrations: ValidatorPreregistrationRequests
    builder_preregistrations: BuilderPreregistrationRequests
    voluntary_exits: VoluntaryExitRequests
    sweep_thresholds: SweepThresholdRequests
    key_rotations: KeyRotationRequests
```

<details>
<summary>Diff from Izar</summary>

```diff
 class ExecutionRequests(ProgressiveContainer):
-    ACTIVE_FIELDS = active_fields(width=11)
+    ACTIVE_FIELDS = active_fields(width=12)

     deposits: DepositRequests
     withdrawals: WithdrawalRequests
     consolidations: ConsolidationRequests
     builder_deposits: BuilderDepositRequests
     builder_exits: BuilderExitRequests
     validator_pq_registrations: ValidatorPQRegistrationRequests
     builder_pq_registrations: BuilderPQRegistrationRequests
     validator_preregistrations: ValidatorPreregistrationRequests
     builder_preregistrations: BuilderPreregistrationRequests
     voluntary_exits: VoluntaryExitRequests
     sweep_thresholds: SweepThresholdRequests
+    key_rotations: KeyRotationRequests
```

</details>

## Helpers

### New `get_key_rotation_epoch`

```python
def get_key_rotation_epoch(epoch: Epoch) -> Epoch:
    """
    Return the switch epoch of a rotation that is recorded at ``epoch``.
    """
    return Epoch(epoch + 4 + MIN_SEED_LOOKAHEAD)
```

### Modified `get_validator_signing_pubkey`

Use the target epoch for attestations, the proposal slot for preferences and the
signed slot for other duties. Use the block slot for self-built payloads.
Builder signatures are unchanged.

```python
def get_validator_signing_pubkey(
    state: BeaconState, index: ValidatorIndex, epoch: Epoch
) -> XMSSPubkey:
    for rotation in state.key_rotations:
        if rotation.validator_index == index and epoch >= rotation.switch_epoch:
            return rotation.new_pubkey
    return state.validators[index].pubkey
```

<details>
<summary>Diff from Izar</summary>

```diff
 def get_validator_signing_pubkey(
-    state: BeaconState,
-    index: ValidatorIndex,
-    epoch: Epoch,
+    state: BeaconState, index: ValidatorIndex, epoch: Epoch
 ) -> XMSSPubkey:
+    for rotation in state.key_rotations:
+        if rotation.validator_index == index and epoch >= rotation.switch_epoch:
+            return rotation.new_pubkey
     return state.validators[index].pubkey
```

</details>

### Modified `get_validator_slashing_pubkeys`

Honest signers never sign with the original key from the switch or with the
replacement before it. A signature from either key is still evidence against the
validator. A signature carries no time, so the original key could sign for a
past epoch forever. It stops counting `MIN_VALIDATOR_WITHDRAWABILITY_DELAY`
epochs after the switch, the delay after which an exited validator stops being
slashable.

```python
def get_validator_slashing_pubkeys(
    state: BeaconState, index: ValidatorIndex
) -> Sequence[XMSSPubkey]:
    for rotation in state.key_rotations:
        if rotation.validator_index == index:
            retirement_epoch = rotation.switch_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
            if get_current_epoch(state) >= retirement_epoch:
                return [rotation.new_pubkey]
            return [state.validators[index].pubkey, rotation.new_pubkey]
    return [state.validators[index].pubkey]
```

<details>
<summary>Diff from Izar</summary>

```diff
 def get_validator_slashing_pubkeys(
     state: BeaconState, index: ValidatorIndex
 ) -> Sequence[XMSSPubkey]:
+    for rotation in state.key_rotations:
+        if rotation.validator_index == index:
+            retirement_epoch = rotation.switch_epoch + MIN_VALIDATOR_WITHDRAWABILITY_DELAY
+            if get_current_epoch(state) >= retirement_epoch:
+                return [rotation.new_pubkey]
+            return [state.validators[index].pubkey, rotation.new_pubkey]
     return [state.validators[index].pubkey]
```

</details>

### New `is_valid_slashing_attestation`

```python
def is_valid_slashing_attestation(
    state: BeaconState, indexed_attestation: IndexedAttestation
) -> bool:
    indices = indexed_attestation.attesting_indices
    if len(indices) == 0 or list(indices) != sorted(set(indices)):
        return False
    if len(indexed_attestation.signature) != len(indices):
        return False
    domain = get_domain(state, DOMAIN_BEACON_ATTESTER, indexed_attestation.data.target.epoch)
    signing_root = compute_signing_root(indexed_attestation.data, domain)
    for index, signature in zip(indices, indexed_attestation.signature, strict=True):
        pubkeys = get_validator_slashing_pubkeys(state, index)
        if not any(xmss_verify(pubkey, signing_root, signature) for pubkey in pubkeys):
            return False
    return True
```

### Modified `get_validator_deposit_identity`

Reserve the replacement immediately. A later validator deposit naming either key
tops up the same index, even before activation. Neither key can create a second
validator or validator preregistration. Only the original key identifies the
validator for withdrawals, consolidations, threshold changes, voluntary exits
and key rotations. A voluntary exit names the signing key.

```python
def get_validator_deposit_identity(state: BeaconState, pubkey: XMSSPubkey) -> XMSSPubkey:
    for rotation in state.key_rotations:
        if rotation.new_pubkey == pubkey:
            return state.validators[rotation.validator_index].pubkey
    return pubkey
```

<details>
<summary>Diff from Izar</summary>

```diff
-def get_validator_deposit_identity(
-    state: BeaconState,
-    pubkey: XMSSPubkey,
-) -> XMSSPubkey:
+def get_validator_deposit_identity(state: BeaconState, pubkey: XMSSPubkey) -> XMSSPubkey:
+    for rotation in state.key_rotations:
+        if rotation.new_pubkey == pubkey:
+            return state.validators[rotation.validator_index].pubkey
     return pubkey
```

</details>

### New `compute_izar_execution_requests_root`

```python
def compute_izar_execution_requests_root(requests: ExecutionRequests) -> Root:
    """
    Return the root of ``requests`` as the Izar ``ExecutionRequests``.
    """
    return hash_tree_root(
        izar.ExecutionRequests(
            deposits=requests.deposits,
            withdrawals=requests.withdrawals,
            consolidations=requests.consolidations,
            builder_deposits=requests.builder_deposits,
            builder_exits=requests.builder_exits,
            validator_pq_registrations=requests.validator_pq_registrations,
            builder_pq_registrations=requests.builder_pq_registrations,
            validator_preregistrations=requests.validator_preregistrations,
            builder_preregistrations=requests.builder_preregistrations,
            voluntary_exits=requests.voluntary_exits,
            sweep_thresholds=requests.sweep_thresholds,
        )
    )
```

## Block processing

### Modified `get_execution_requests_list`

```python
def get_execution_requests_list(execution_requests: ExecutionRequests) -> Sequence[bytes]:
    requests: Sequence[tuple[Bytes1, ProgressiveList]] = [
        (DEPOSIT_REQUEST_TYPE, execution_requests.deposits),
        (WITHDRAWAL_REQUEST_TYPE, execution_requests.withdrawals),
        (CONSOLIDATION_REQUEST_TYPE, execution_requests.consolidations),
        (BUILDER_DEPOSIT_REQUEST_TYPE, execution_requests.builder_deposits),
        (BUILDER_EXIT_REQUEST_TYPE, execution_requests.builder_exits),
        (VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.validator_pq_registrations),
        (BUILDER_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.builder_pq_registrations),
        (VALIDATOR_PREREGISTRATION_REQUEST_TYPE, execution_requests.validator_preregistrations),
        (BUILDER_PREREGISTRATION_REQUEST_TYPE, execution_requests.builder_preregistrations),
        (VOLUNTARY_EXIT_REQUEST_TYPE, execution_requests.voluntary_exits),
        (SWEEP_THRESHOLD_REQUEST_TYPE, execution_requests.sweep_thresholds),
        (KEY_ROTATION_REQUEST_TYPE, execution_requests.key_rotations),
    ]

    return [
        request_type + ssz_serialize(request_data)
        for request_type, request_data in requests
        if len(request_data) != 0
    ]
```

<details>
<summary>Diff from Izar</summary>

```diff
 def get_execution_requests_list(execution_requests: ExecutionRequests) -> Sequence[bytes]:
     requests: Sequence[tuple[Bytes1, ProgressiveList]] = [
         (DEPOSIT_REQUEST_TYPE, execution_requests.deposits),
         (WITHDRAWAL_REQUEST_TYPE, execution_requests.withdrawals),
         (CONSOLIDATION_REQUEST_TYPE, execution_requests.consolidations),
         (BUILDER_DEPOSIT_REQUEST_TYPE, execution_requests.builder_deposits),
         (BUILDER_EXIT_REQUEST_TYPE, execution_requests.builder_exits),
         (VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.validator_pq_registrations),
         (BUILDER_PQ_REGISTRATION_REQUEST_TYPE, execution_requests.builder_pq_registrations),
         (VALIDATOR_PREREGISTRATION_REQUEST_TYPE, execution_requests.validator_preregistrations),
         (BUILDER_PREREGISTRATION_REQUEST_TYPE, execution_requests.builder_preregistrations),
         (VOLUNTARY_EXIT_REQUEST_TYPE, execution_requests.voluntary_exits),
         (SWEEP_THRESHOLD_REQUEST_TYPE, execution_requests.sweep_thresholds),
+        (KEY_ROTATION_REQUEST_TYPE, execution_requests.key_rotations),
     ]

     return [
         request_type + ssz_serialize(request_data)
         for request_type, request_data in requests
         if len(request_data) != 0
     ]
```

</details>

### New `process_key_rotation_request`

```python
def process_key_rotation_request(state: BeaconState, request: KeyRotationRequest) -> None:
    """
    Record the rotation of the validator with ``request.validator_pubkey`` to
    ``request.new_pubkey`` if its execution address asks for it, the validator
    can rotate and the new key is free.
    """
    if is_in_inactivity_leak(state):
        return

    validator_pubkeys = [validator.pubkey for validator in state.validators]
    if request.validator_pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(request.validator_pubkey))
    validator = state.validators[index]
    epoch = get_current_epoch(state)

    if validator.execution_address != request.source_address:
        return
    if not is_active_validator(validator, epoch):
        return
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return

    new_pubkey = request.new_pubkey
    if new_pubkey == XMSSPubkey():
        return
    for rotation in state.key_rotations:
        if rotation.validator_index == index or rotation.new_pubkey == new_pubkey:
            return
    if new_pubkey in validator_pubkeys:
        return
    if get_validator_preregistration(state, new_pubkey) is not None:
        return
    if is_pending_validator(state.pending_deposits, new_pubkey):
        return

    state.key_rotations.append(
        KeyRotation(
            validator_index=index,
            new_pubkey=new_pubkey,
            switch_epoch=get_key_rotation_epoch(epoch),
        )
    )
```

### Modified `process_voluntary_exit_request`

```python
def process_voluntary_exit_request(state: BeaconState, request: VoluntaryExitRequest) -> None:
    """
    Initiate the exit of the validator that signs with ``request.pubkey`` if
    it can exit.
    """
    validator_pubkeys = [validator.pubkey for validator in state.validators]
    pubkey = get_validator_deposit_identity(state, request.pubkey)
    if pubkey not in validator_pubkeys:
        return
    index = ValidatorIndex(validator_pubkeys.index(pubkey))
    validator = state.validators[index]

    if get_validator_signing_pubkey(state, index, get_current_epoch(state)) != request.pubkey:
        return
    if not is_active_validator(validator, get_current_epoch(state)):
        return
    if validator.exit_epoch != FAR_FUTURE_EPOCH:
        return
    if get_current_epoch(state) < validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
        return
    if get_pending_balance_to_withdraw(state, index) != 0:
        return

    initiate_validator_exit(state, index)
```

<details>
<summary>Diff from Izar</summary>

```diff
 def process_voluntary_exit_request(state: BeaconState, request: VoluntaryExitRequest) -> None:
     """
-    Initiate the exit of the validator with ``request.pubkey`` if it can exit.
+    Initiate the exit of the validator that signs with ``request.pubkey`` if
+    it can exit.
     """
     validator_pubkeys = [validator.pubkey for validator in state.validators]
-    if request.pubkey not in validator_pubkeys:
+    pubkey = get_validator_deposit_identity(state, request.pubkey)
+    if pubkey not in validator_pubkeys:
         return
-    index = ValidatorIndex(validator_pubkeys.index(request.pubkey))
+    index = ValidatorIndex(validator_pubkeys.index(pubkey))
     validator = state.validators[index]

+    if get_validator_signing_pubkey(state, index, get_current_epoch(state)) != request.pubkey:
+        return
     if not is_active_validator(validator, get_current_epoch(state)):
         return
     if validator.exit_epoch != FAR_FUTURE_EPOCH:
         return
     if get_current_epoch(state) < validator.activation_epoch + SHARD_COMMITTEE_PERIOD:
         return
     if get_pending_balance_to_withdraw(state, index) != 0:
         return

     initiate_validator_exit(state, index)
```

</details>

### Modified `apply_parent_execution_payload`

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
    for_ops(requests.validator_preregistrations, process_validator_preregistration_request)
    for_ops(requests.builder_preregistrations, process_builder_preregistration_request)
    for_ops(requests.voluntary_exits, process_voluntary_exit_request)
    for_ops(requests.sweep_thresholds, process_set_sweep_threshold_request)
    for_ops(requests.key_rotations, process_key_rotation_request)

    # Update parent payload availability and latest block hash
    state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
    state.latest_block_hash = parent_bid.block_hash
```

<details>
<summary>Diff from Izar</summary>

```diff
 def apply_parent_execution_payload(
     state: BeaconState,
     requests: ExecutionRequests,
 ) -> None:
     parent_bid = state.latest_execution_payload_bid
     parent_slot = state.latest_block_header.slot
     parent_epoch = compute_epoch_at_slot(parent_slot)

     if parent_epoch == get_current_epoch(state):
         payment_index = SLOTS_PER_EPOCH + parent_slot % SLOTS_PER_EPOCH
         settle_builder_payment(state, payment_index)
     elif parent_epoch == get_previous_epoch(state):
         payment_index = parent_slot % SLOTS_PER_EPOCH
         settle_builder_payment(state, payment_index)
     elif parent_bid.value > 0:
         state.builder_pending_withdrawals.append(
             BuilderPendingWithdrawal(
                 fee_recipient=parent_bid.fee_recipient,
                 amount=parent_bid.value,
                 builder_index=parent_bid.builder_index,
             )
         )

     def for_ops(operations: Sequence[Any], fn: Callable[[BeaconState, Any], None]) -> None:
         for operation in operations:
             fn(state, operation)

     for_ops(requests.deposits, process_deposit_request)
     for_ops(requests.withdrawals, process_withdrawal_request)
     for_ops(requests.consolidations, process_consolidation_request)
     for_ops(requests.builder_deposits, process_builder_deposit_request)
     for_ops(requests.builder_exits, process_builder_exit_request)
     for_ops(requests.validator_preregistrations, process_validator_preregistration_request)
     for_ops(requests.builder_preregistrations, process_builder_preregistration_request)
     for_ops(requests.voluntary_exits, process_voluntary_exit_request)
     for_ops(requests.sweep_thresholds, process_set_sweep_threshold_request)
+    for_ops(requests.key_rotations, process_key_rotation_request)

     state.execution_payload_availability[parent_slot % SLOTS_PER_HISTORICAL_ROOT] = Boolean(True)
     state.latest_block_hash = parent_bid.block_hash
```

</details>

### Modified `process_parent_execution_payload`

*Note*: The bid of a full parent from before the fork commits to the Izar
`ExecutionRequests`, or to the Heze type if the parent is also from before Izar.
Such a parent has no key rotation requests.

```python
def process_parent_execution_payload(state: BeaconState, block: BeaconBlock) -> None:
    bid = block.body.signed_execution_payload_bid.message
    parent_bid = state.latest_execution_payload_bid
    requests = block.body.parent_execution_requests

    if bid.parent_block_hash != parent_bid.block_hash:
        # Parent was EMPTY -- no execution requests expected
        assert requests == ExecutionRequests.empty()
        return

    parent_epoch = compute_epoch_at_slot(parent_bid.slot)
    if parent_epoch < PQ_FORK_EPOCH:
        # Parent was FULL before the fork -- its bid commits to an earlier type
        assert len(requests.key_rotations) == 0
    if parent_epoch < IZAR_FORK_EPOCH:
        assert len(requests.validator_preregistrations) == 0
        assert len(requests.builder_preregistrations) == 0
        assert len(requests.voluntary_exits) == 0
        assert len(requests.sweep_thresholds) == 0
        requests_root = compute_pre_fork_execution_requests_root(requests)
    elif parent_epoch < PQ_FORK_EPOCH:
        requests_root = compute_izar_execution_requests_root(requests)
    else:
        requests_root = hash_tree_root(requests)

    # Parent was FULL -- verify the bid commitment and apply the payload
    assert requests_root == parent_bid.execution_requests_root
    apply_parent_execution_payload(state, requests)
```

<details>
<summary>Diff from Izar</summary>

```diff
 def process_parent_execution_payload(state: BeaconState, block: BeaconBlock) -> None:
     bid = block.body.signed_execution_payload_bid.message
     parent_bid = state.latest_execution_payload_bid
     requests = block.body.parent_execution_requests

     if bid.parent_block_hash != parent_bid.block_hash:
         assert requests == ExecutionRequests.empty()
         return

-    if compute_epoch_at_slot(parent_bid.slot) < IZAR_FORK_EPOCH:
+    parent_epoch = compute_epoch_at_slot(parent_bid.slot)
+    if parent_epoch < PQ_FORK_EPOCH:
+        assert len(requests.key_rotations) == 0
+    if parent_epoch < IZAR_FORK_EPOCH:
         assert len(requests.validator_preregistrations) == 0
         assert len(requests.builder_preregistrations) == 0
         assert len(requests.voluntary_exits) == 0
         assert len(requests.sweep_thresholds) == 0
         requests_root = compute_pre_fork_execution_requests_root(requests)
+    elif parent_epoch < PQ_FORK_EPOCH:
+        requests_root = compute_izar_execution_requests_root(requests)
     else:
         requests_root = hash_tree_root(requests)

     assert requests_root == parent_bid.execution_requests_root
     apply_parent_execution_payload(state, requests)
```

</details>

### Modified `process_attester_slashing`

```python
def process_attester_slashing(state: BeaconState, attester_slashing: AttesterSlashing) -> None:
    attestation_1 = attester_slashing.attestation_1
    attestation_2 = attester_slashing.attestation_2
    assert is_slashable_attestation_data(attestation_1.data, attestation_2.data)
    assert is_valid_slashing_attestation(state, attestation_1)
    assert is_valid_slashing_attestation(state, attestation_2)

    slashed_any = False
    indices = set(attestation_1.attesting_indices).intersection(attestation_2.attesting_indices)
    for index in sorted(indices):
        if is_slashable_validator(state.validators[index], get_current_epoch(state)):
            slash_validator(state, index)
            slashed_any = True
    assert slashed_any
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def process_attester_slashing(state: BeaconState, attester_slashing: AttesterSlashing) -> None:
     attestation_1 = attester_slashing.attestation_1
     attestation_2 = attester_slashing.attestation_2
     assert is_slashable_attestation_data(attestation_1.data, attestation_2.data)
-    assert is_valid_indexed_attestation(state, attestation_1)
-    assert is_valid_indexed_attestation(state, attestation_2)
+    assert is_valid_slashing_attestation(state, attestation_1)
+    assert is_valid_slashing_attestation(state, attestation_2)

     slashed_any = False
     indices = set(attestation_1.attesting_indices).intersection(attestation_2.attesting_indices)
     for index in sorted(indices):
         if is_slashable_validator(state.validators[index], get_current_epoch(state)):
             slash_validator(state, index)
             slashed_any = True
     assert slashed_any
```

</details>

## Fork choice

### Modified `on_attester_slashing`

```python
def on_attester_slashing(store: Store, attester_slashing: AttesterSlashing) -> None:
    """
    Run ``on_attester_slashing`` immediately upon receiving a new attester slashing
    from either within a block or directly on the wire.
    """
    attestation_1 = attester_slashing.attestation_1
    attestation_2 = attester_slashing.attestation_2
    assert is_slashable_attestation_data(attestation_1.data, attestation_2.data)
    state = get_checkpoint_state(store, store.justified_checkpoint)
    assert is_valid_slashing_attestation(state, attestation_1)
    assert is_valid_slashing_attestation(state, attestation_2)

    indices = set(attestation_1.attesting_indices).intersection(attestation_2.attesting_indices)
    for index in indices:
        store.equivocating_indices.add(index)
```

<details>
<summary>Diff from Phase0</summary>

```diff
 def on_attester_slashing(store: Store, attester_slashing: AttesterSlashing) -> None:
     """
     Run ``on_attester_slashing`` immediately upon receiving a new attester slashing
     from either within a block or directly on the wire.
     """
     attestation_1 = attester_slashing.attestation_1
     attestation_2 = attester_slashing.attestation_2
     assert is_slashable_attestation_data(attestation_1.data, attestation_2.data)
     state = get_checkpoint_state(store, store.justified_checkpoint)
-    assert is_valid_indexed_attestation(state, attestation_1)
-    assert is_valid_indexed_attestation(state, attestation_2)
+    assert is_valid_slashing_attestation(state, attestation_1)
+    assert is_valid_slashing_attestation(state, attestation_2)

     indices = set(attestation_1.attesting_indices).intersection(attestation_2.attesting_indices)
     for index in indices:
         store.equivocating_indices.add(index)
```

</details>

## Validator behavior

### Modified `get_execution_requests`

When building on a full parent from before the fork, the proposer leaves the key
rotation request list empty.

```python
def get_execution_requests(execution_requests_list: Sequence[bytes]) -> ExecutionRequests:
    deposits = DepositRequests()
    withdrawals = WithdrawalRequests()
    consolidations = ConsolidationRequests()
    builder_deposits = BuilderDepositRequests()
    builder_exits = BuilderExitRequests()
    validator_pq_registrations = ValidatorPQRegistrationRequests()
    builder_pq_registrations = BuilderPQRegistrationRequests()
    validator_preregistrations = ValidatorPreregistrationRequests()
    builder_preregistrations = BuilderPreregistrationRequests()
    voluntary_exits = VoluntaryExitRequests()
    sweep_thresholds = SweepThresholdRequests()
    key_rotations = KeyRotationRequests()

    request_types = [
        DEPOSIT_REQUEST_TYPE,
        WITHDRAWAL_REQUEST_TYPE,
        CONSOLIDATION_REQUEST_TYPE,
        BUILDER_DEPOSIT_REQUEST_TYPE,
        BUILDER_EXIT_REQUEST_TYPE,
        VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
        BUILDER_PQ_REGISTRATION_REQUEST_TYPE,
        VALIDATOR_PREREGISTRATION_REQUEST_TYPE,
        BUILDER_PREREGISTRATION_REQUEST_TYPE,
        VOLUNTARY_EXIT_REQUEST_TYPE,
        SWEEP_THRESHOLD_REQUEST_TYPE,
        KEY_ROTATION_REQUEST_TYPE,
    ]

    prev_request_type = None
    for request in execution_requests_list:
        request_type, request_data = request[0:1], request[1:]

        # Check that the request type is valid
        assert request_type in request_types
        # Check that the request data is not empty
        assert len(request_data) != 0
        # Check that requests are in strictly ascending order
        # Each successive type must be greater than the last with no duplicates
        assert prev_request_type is None or prev_request_type < request_type
        prev_request_type = request_type

        if request_type == DEPOSIT_REQUEST_TYPE:
            deposits = ssz_deserialize(DepositRequests, request_data)
        elif request_type == WITHDRAWAL_REQUEST_TYPE:
            withdrawals = ssz_deserialize(WithdrawalRequests, request_data)
        elif request_type == CONSOLIDATION_REQUEST_TYPE:
            consolidations = ssz_deserialize(ConsolidationRequests, request_data)
        elif request_type == BUILDER_DEPOSIT_REQUEST_TYPE:
            builder_deposits = ssz_deserialize(BuilderDepositRequests, request_data)
        elif request_type == BUILDER_EXIT_REQUEST_TYPE:
            builder_exits = ssz_deserialize(BuilderExitRequests, request_data)
        elif request_type == VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE:
            validator_pq_registrations = ssz_deserialize(
                ValidatorPQRegistrationRequests, request_data
            )
        elif request_type == BUILDER_PQ_REGISTRATION_REQUEST_TYPE:
            builder_pq_registrations = ssz_deserialize(BuilderPQRegistrationRequests, request_data)
        elif request_type == VALIDATOR_PREREGISTRATION_REQUEST_TYPE:
            validator_preregistrations = ssz_deserialize(
                ValidatorPreregistrationRequests, request_data
            )
        elif request_type == BUILDER_PREREGISTRATION_REQUEST_TYPE:
            builder_preregistrations = ssz_deserialize(BuilderPreregistrationRequests, request_data)
        elif request_type == VOLUNTARY_EXIT_REQUEST_TYPE:
            voluntary_exits = ssz_deserialize(VoluntaryExitRequests, request_data)
        elif request_type == SWEEP_THRESHOLD_REQUEST_TYPE:
            sweep_thresholds = ssz_deserialize(SweepThresholdRequests, request_data)
        elif request_type == KEY_ROTATION_REQUEST_TYPE:
            key_rotations = ssz_deserialize(KeyRotationRequests, request_data)

    return ExecutionRequests(
        deposits=deposits,
        withdrawals=withdrawals,
        consolidations=consolidations,
        builder_deposits=builder_deposits,
        builder_exits=builder_exits,
        validator_pq_registrations=validator_pq_registrations,
        builder_pq_registrations=builder_pq_registrations,
        validator_preregistrations=validator_preregistrations,
        builder_preregistrations=builder_preregistrations,
        voluntary_exits=voluntary_exits,
        sweep_thresholds=sweep_thresholds,
        key_rotations=key_rotations,
    )
```

<details>
<summary>Diff from Izar</summary>

```diff
 def get_execution_requests(execution_requests_list: Sequence[bytes]) -> ExecutionRequests:
     deposits = DepositRequests()
     withdrawals = WithdrawalRequests()
     consolidations = ConsolidationRequests()
     builder_deposits = BuilderDepositRequests()
     builder_exits = BuilderExitRequests()
     validator_pq_registrations = ValidatorPQRegistrationRequests()
     builder_pq_registrations = BuilderPQRegistrationRequests()
     validator_preregistrations = ValidatorPreregistrationRequests()
     builder_preregistrations = BuilderPreregistrationRequests()
     voluntary_exits = VoluntaryExitRequests()
     sweep_thresholds = SweepThresholdRequests()
+    key_rotations = KeyRotationRequests()

     request_types = [
         DEPOSIT_REQUEST_TYPE,
         WITHDRAWAL_REQUEST_TYPE,
         CONSOLIDATION_REQUEST_TYPE,
         BUILDER_DEPOSIT_REQUEST_TYPE,
         BUILDER_EXIT_REQUEST_TYPE,
         VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
         BUILDER_PQ_REGISTRATION_REQUEST_TYPE,
         VALIDATOR_PREREGISTRATION_REQUEST_TYPE,
         BUILDER_PREREGISTRATION_REQUEST_TYPE,
         VOLUNTARY_EXIT_REQUEST_TYPE,
         SWEEP_THRESHOLD_REQUEST_TYPE,
+        KEY_ROTATION_REQUEST_TYPE,
     ]

     prev_request_type = None
     for request in execution_requests_list:
         request_type, request_data = request[0:1], request[1:]

         assert request_type in request_types
         assert len(request_data) != 0
         assert prev_request_type is None or prev_request_type < request_type
         prev_request_type = request_type

         if request_type == DEPOSIT_REQUEST_TYPE:
             deposits = ssz_deserialize(DepositRequests, request_data)
         elif request_type == WITHDRAWAL_REQUEST_TYPE:
             withdrawals = ssz_deserialize(WithdrawalRequests, request_data)
         elif request_type == CONSOLIDATION_REQUEST_TYPE:
             consolidations = ssz_deserialize(ConsolidationRequests, request_data)
         elif request_type == BUILDER_DEPOSIT_REQUEST_TYPE:
             builder_deposits = ssz_deserialize(BuilderDepositRequests, request_data)
         elif request_type == BUILDER_EXIT_REQUEST_TYPE:
             builder_exits = ssz_deserialize(BuilderExitRequests, request_data)
         elif request_type == VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE:
             validator_pq_registrations = ssz_deserialize(
                 ValidatorPQRegistrationRequests, request_data
             )
         elif request_type == BUILDER_PQ_REGISTRATION_REQUEST_TYPE:
             builder_pq_registrations = ssz_deserialize(BuilderPQRegistrationRequests, request_data)
         elif request_type == VALIDATOR_PREREGISTRATION_REQUEST_TYPE:
             validator_preregistrations = ssz_deserialize(
                 ValidatorPreregistrationRequests, request_data
             )
         elif request_type == BUILDER_PREREGISTRATION_REQUEST_TYPE:
             builder_preregistrations = ssz_deserialize(BuilderPreregistrationRequests, request_data)
         elif request_type == VOLUNTARY_EXIT_REQUEST_TYPE:
             voluntary_exits = ssz_deserialize(VoluntaryExitRequests, request_data)
         elif request_type == SWEEP_THRESHOLD_REQUEST_TYPE:
             sweep_thresholds = ssz_deserialize(SweepThresholdRequests, request_data)
+        elif request_type == KEY_ROTATION_REQUEST_TYPE:
+            key_rotations = ssz_deserialize(KeyRotationRequests, request_data)

     return ExecutionRequests(
         deposits=deposits,
         withdrawals=withdrawals,
         consolidations=consolidations,
         builder_deposits=builder_deposits,
         builder_exits=builder_exits,
         validator_pq_registrations=validator_pq_registrations,
         builder_pq_registrations=builder_pq_registrations,
         validator_preregistrations=validator_preregistrations,
         builder_preregistrations=builder_preregistrations,
         voluntary_exits=voluntary_exits,
         sweep_thresholds=sweep_thresholds,
+        key_rotations=key_rotations,
     )
```

</details>

### New `get_safe_duty_pubkey`

Both signers call this with a verified finalized checkpoint state and sign only
when it returns their own key. A return value of `None` means abstain. A record
that the state lacks was processed at its epoch or later, so it switches no
earlier than `get_key_rotation_epoch` of that epoch. Before that epoch the
original key is the key on every branch. The signer must also check its normal
slashing protection. This is a local signing rule for a validator that expects a
rotation. Nodes verifying a block use the duty epoch and branch state alone.

```python
def get_safe_duty_pubkey(
    finalized_state: BeaconState, index: ValidatorIndex, duty_epoch: Epoch
) -> XMSSPubkey | None:
    for rotation in finalized_state.key_rotations:
        if rotation.validator_index == index:
            return get_validator_signing_pubkey(finalized_state, index, duty_epoch)
    if duty_epoch < get_key_rotation_epoch(get_current_epoch(finalized_state)):
        return finalized_state.validators[index].pubkey
    return None
```

## Security considerations

- The execution address alone authorizes the rotation, as it does an exit. The
  holder of the signing key cannot rotate and is not asked.
- The original key stays slashable for `MIN_VALIDATOR_WITHDRAWABILITY_DELAY`
  epochs after the switch, for any epoch. An old signer that keeps running in
  that window can get the validator slashed. After the window the original key
  can neither exit nor slash the validator. Evidence against it that no block
  includes in the window is lost, as for an exited validator.
- Exits are limited by the churn. Rotations are limited only per payload, not by
  stake. Stake that rotates sheds the liability of its original keys after the
  window, so a fast rotation of much stake weakens weak subjectivity. The switch
  may need to consume exit churn.
- Fork choice checks the retirement of the original key against the justified
  state, so it accepts evidence from that key a little longer than a block does.
- The request carries no proof that anyone holds the replacement key. A wrong
  key leaves the validator unable to sign from the switch until it exits.
- The replacement key is reserved once recorded. If it is a key that another
  party plans to deposit, that party's preregistration fails and its deposit
  would top up the rotated validator, as with a front-run deposit. A depositor
  must see its preregistration in the state before depositing.
- The request is public before it is processed. A deposit that names the
  replacement key first blocks the rotation. Use a fresh key dedicated to this
  validator and retry with another key.
- A finality stall can cost rewards. It is unsafe for the two signers to decide
  independently based on their local heads.
- Competing branches may have different signing keys. A branch that records the
  rotation verifies evidence from either key. A branch that does not record it
  cannot attribute the replacement key. Closing that gap needs evidence that the
  other branch can check. The inactivity leak check and the limit per payload
  bound the number of validators that can exploit it, not their stake. Fork
  choice also checks slashing evidence against the justified state, which can
  lag the record during a finality stall.
- The request type, the limit per payload and the contract are provisional.
  Review authority to rotate, proof of the replacement key and deposit handling
  before scheduling a fork.
