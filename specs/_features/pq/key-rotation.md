# PQ -- One-time validator signing key rotation

**Research draft.** An active validator can hand off consensus duties once
without exiting or moving stake. Both XMSS keys sign the same instruction. The
validator index, withdrawal authority, VRF root, balance and committee selection
stay unchanged. No new execution request or gossip topic is needed.

This requires a working old key with an unused leaf. It cannot recover a lost
key or revoke a compromised signer. Whoever controls the original key can
initiate a handoff without approval from the withdrawal address.

## Rules

- A proposer may include one signed handoff per block, after slashings and
  attestations. The proposer can receive it directly. An invalid operation
  invalidates the block. An empty list is the default.
- Both proofs bind the validator index, original key, replacement key, switch
  epoch `S`, fork and genesis validators root. Any block up to the last
  inclusion epoch `R = S - 4 - MIN_SEED_LOOKAHEAD` may include the request, so a
  missed slot needs no new signature. After `R` the request expires. No block
  more than `MAX_KEY_ROTATION_LOOKAHEAD` epochs before `S` may include it, so a
  signed request cannot stay pending without bound. Never reuse a signing leaf
  on retry.
- A block includes a request only outside an inactivity leak. This bounds the
  rotations that a long fork can leave on one branch only.
- Switch at the start of `S` on every branch that includes the request. Four
  epochs are a proposed finality margin. The extra lookahead allows signing
  proposer preferences ahead of the proposal. Consensus follows the schedule on
  each branch, independent of local observation time.
- Both signers must persist the signed intent before releasing it. Before
  signing for any duty at or after the switch, require a finalized checkpoint
  strictly after `R` and resolve the outcome from that checkpoint's state. If
  finality stalls, both abstain from those duties. This signer rule also applies
  on a branch where the request is absent. Share one slashing history by
  validator index across both signers. Use separate durable leaf counters.
- Keep the original key in `Validator.pubkey`. Resolve every duty signature by
  its own duty epoch. Never try both keys as a fallback for a duty. Slashing
  evidence is the exception. Once a rotation is recorded, either key signs
  evidence for any epoch, since the record binds both keys to the validator.
  Exit and slashing do not erase the record.

## Constants

| Name                         | Value                  |
| ---------------------------- | ---------------------- |
| `MAX_KEY_ROTATION_LOOKAHEAD` | `Uint64(2**8)` (= 256) |

## Data structures

### New `KeyRotation`

```python
class KeyRotation(Container):
    validator_index: ValidatorIndex
    new_pubkey: XMSSPubkey
    switch_epoch: Epoch
```

### New `KeyRotationAuthorization`

```python
class KeyRotationAuthorization(Container):
    current_pubkey: XMSSPubkey
    rotation: KeyRotation
```

### New `SignedKeyRotation`

```python
class SignedKeyRotation(Container):
    message: KeyRotationAuthorization
    current_signature: XMSSSignature
    new_signature: XMSSSignature
```

### New `SignedKeyRotations`

```python
class SignedKeyRotations(ProgressiveList[SignedKeyRotation]):
    LIMIT = 1
```

### New `KeyRotations`

The list starts empty at genesis and upgrade. Its length cannot exceed the
number of validators. Clients should index entries by validator index and
replacement key per branch. Linear searches only define semantics.

```python
class KeyRotations(ProgressiveList[KeyRotation]):
    LIMIT = None
```

### Modified `BeaconBlockBody`

```python
class BeaconBlockBody(ProgressiveContainer):
    ACTIVE_FIELDS = active_fields(width=14, gaps=(1, 6, 7, 8, 9, 11))

    randao_reveal: VRFProof
    graffiti: Bytes32
    proposer_slashings: ProposerSlashings
    attester_slashings: AttesterSlashings
    attestations: Attestations
    signed_execution_payload_bid: SignedExecutionPayloadBid
    parent_execution_requests: ExecutionRequests
    key_rotations: SignedKeyRotations
```

<details>
<summary>Diff from Izar</summary>

```diff
 class BeaconBlockBody(ProgressiveContainer):
-    ACTIVE_FIELDS = active_fields(width=13, gaps=(1, 6, 7, 8, 9, 11))
+    ACTIVE_FIELDS = active_fields(width=14, gaps=(1, 6, 7, 8, 9, 11))

     randao_reveal: VRFProof
     graffiti: Bytes32
     proposer_slashings: ProposerSlashings
     attester_slashings: AttesterSlashings
     attestations: Attestations
     signed_execution_payload_bid: SignedExecutionPayloadBid
     parent_execution_requests: ExecutionRequests
+    key_rotations: SignedKeyRotations
```

</details>

## Helpers

### New `is_key_rotation_includable`

```python
def is_key_rotation_includable(rotation: KeyRotation, epoch: Epoch) -> bool:
    return epoch + 4 + MIN_SEED_LOOKAHEAD <= rotation.switch_epoch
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
validator.

```python
def get_validator_slashing_pubkeys(
    state: BeaconState, index: ValidatorIndex
) -> Sequence[XMSSPubkey]:
    pubkeys = [state.validators[index].pubkey]
    for rotation in state.key_rotations:
        if rotation.validator_index == index:
            pubkeys.append(rotation.new_pubkey)
    return pubkeys
```

<details>
<summary>Diff from Izar</summary>

```diff
 def get_validator_slashing_pubkeys(
     state: BeaconState, index: ValidatorIndex
 ) -> Sequence[XMSSPubkey]:
-    return [state.validators[index].pubkey]
+    pubkeys = [state.validators[index].pubkey]
+    for rotation in state.key_rotations:
+        if rotation.validator_index == index:
+            pubkeys.append(rotation.new_pubkey)
+    return pubkeys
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
validator for withdrawals, consolidations, threshold changes and voluntary
exits. Existing signed exits remain valid. The original key retains exit
authority.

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

## Block processing

### New `process_key_rotation`

```python
def process_key_rotation(state: BeaconState, signed: SignedKeyRotation) -> None:
    message = signed.message
    rotation = message.rotation
    index = rotation.validator_index
    epoch = get_current_epoch(state)
    assert is_key_rotation_includable(rotation, epoch)
    assert rotation.switch_epoch <= epoch + MAX_KEY_ROTATION_LOOKAHEAD
    assert not is_in_inactivity_leak(state)
    assert index < len(state.validators)
    validator = state.validators[index]
    assert is_active_validator(validator, epoch)
    assert not validator.slashed
    assert validator.exit_epoch == FAR_FUTURE_EPOCH
    assert message.current_pubkey == validator.pubkey
    new_key = rotation.new_pubkey
    assert new_key != XMSSPubkey()
    assert all(r.validator_index != index and r.new_pubkey != new_key for r in state.key_rotations)
    assert all(v.pubkey != new_key for v in state.validators)
    assert get_validator_preregistration(state, new_key) is None
    assert not is_pending_validator(state.pending_deposits, new_key)

    domain = get_domain(state, DOMAIN_KEY_ROTATION, epoch)
    root = compute_signing_root(message, domain)
    assert xmss_verify(validator.pubkey, root, signed.current_signature)
    assert xmss_verify(new_key, root, signed.new_signature)
    state.key_rotations.append(rotation)
```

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

### New `get_safe_duty_pubkey`

Both signers use the same persisted instruction and a verified finalized
checkpoint state on the duty branch. A return value of `None` means abstain. If
inclusion failed, only the original key may resume. The signer must also check
its normal slashing protection and the duty branch's expected key. This is a
local signing rule. Nodes verifying a block use the duty epoch and branch state
alone.

```python
def get_safe_duty_pubkey(
    finalized_state: BeaconState, intent: KeyRotationAuthorization, duty_epoch: Epoch
) -> XMSSPubkey | None:
    rotation = intent.rotation
    if duty_epoch < rotation.switch_epoch:
        return intent.current_pubkey
    if is_key_rotation_includable(rotation, get_current_epoch(finalized_state)):
        return None
    index = rotation.validator_index
    if index >= len(finalized_state.validators):
        return None
    if finalized_state.validators[index].pubkey != intent.current_pubkey:
        return None
    for recorded in finalized_state.key_rotations:
        if recorded.validator_index == index:
            return recorded.new_pubkey if recorded == rotation else None
    return intent.current_pubkey
```

## Security considerations

- A retired signer can still sign conflicting messages for any epoch, and they
  remain slashable. Protect old key material. Rotation does not erase liability.
- A finality stall can cost rewards. It is unsafe for the two signers to decide
  independently based on their local heads.
- Competing branches may have different signing keys. A branch that records the
  rotation verifies evidence from either key. A branch that does not record it
  cannot attribute the replacement key. Closing that gap needs evidence that
  carries the signed rotation. The inactivity leak check bounds the validators
  that can exploit it. Fork choice also checks slashing evidence against the
  justified state, which can lag the record during a finality stall.
- A signed request cannot be cancelled. Anyone holding it can include it until
  `R`. The lookahead cap bounds how long that is.
- Use a fresh key dedicated to this validator. A conflicting deposit before
  inclusion can block rotation. Wait for the outcome to finalize before
  retrying. This draft does not change builder registration. A builder may hold
  the same key, as Izar already allows.
- The domain is provisional. Review fork-dependent gossip, authority to rotate,
  direct inclusion and deposit handling before scheduling a fork.
