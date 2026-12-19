# Izar -- Honest Builder

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Becoming a builder](#becoming-a-builder)
  - [Preregister](#preregister)
  - [Submit deposit](#submit-deposit)
  - [Exiting](#exiting)
- [Builder activities](#builder-activities)
  - [Constructing the `SignedExecutionPayloadBid`](#constructing-the-signedexecutionpayloadbid)
  - [Constructing the `SignedExecutionPayloadEnvelope`](#constructing-the-signedexecutionpayloadenvelope)

<!-- mdformat-toc end -->

## Introduction

This document represents the changes to be made in the code of an "honest
builder" to implement Izar.

Builders sign with leanXMSS instead of BLS. A builder's private key, `privkey`,
is the 32-byte seed from which its XMSS key is derived. A builder manages the
leaves of its key as a validator does, see the
[honest validator guide](./validator.md#protection-best-practices), so it signs
each message at a new leaf.

At the upgrade, each builder that registered an XMSS public key with a builder
PQ registration request takes it in place of its BLS public key. A builder
without a registration has its balance withdrawn at the upgrade. A new builder
preregisters and then joins with a deposit instead, see
[Becoming a builder](#becoming-a-builder).

## Becoming a builder

### Preregister

*[New in Izar:EIP8205]*

A builder deposit carries no signature, so anyone who sees the first deposit for
a new XMSS public key before it is included could get in first with a builder
deposit of their own withdrawal credentials. To prevent this, a builder first
preregisters, binding its XMSS public key to its withdrawal credentials. It
signs the binding at a new leaf and submits it with the signature to the system
contract, which verifies the signature and emits a
`BuilderPreregistrationRequest` without it.

The builder waits until its binding is in `state.builder_preregistrations`, then
submits its deposit before the binding's `expiry_epoch`. If the binding is not
stored, a builder with the key may already exist, so the builder generates a new
key and preregisters that one instead.

To renew an expired binding, the builder resubmits the same request after the
binding's `expiry_epoch`. To change its binding, it generates a new key, since
anyone can resubmit the old binding once it expires.

### Submit deposit

*[Modified in Izar:EIP8530]*

After the upgrade, a builder deposit carries no signature. Its `pubkey` is
`XMSS_DEPOSIT_PREFIX`, 8 zero bytes, followed by the builder's XMSS public key,
and its `signature` is ignored. A deposit whose XMSS public key is already in
`state.builders` tops up that builder. While the key has a builder
preregistration, a builder deposit for it is discarded unless its withdrawal
credentials match the binding.

*Note*: A builder deposit whose `pubkey` does not start with 8 zero bytes is
treated as a legacy deposit, so the builder it creates initiates its exit at
once. Its key is derived from its `pubkey` and withdrawal credentials, and it is
ignored if a builder with another address already holds that key.

### Exiting

*[Modified in Izar:EIP8530]*

A builder exit request names the builder the same way, by `XMSS_DEPOSIT_PREFIX`
followed by its XMSS public key.

## Builder activities

### Constructing the `SignedExecutionPayloadBid`

*[Modified in Izar:EIP8530]*

```python
def get_execution_payload_bid_signature(
    state: BeaconState,
    bid: ExecutionPayloadBid,
    # [Modified in Izar:EIP8530]
    privkey: Bytes32,
    # [New in Izar:EIP8530]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = compute_domain(
        DOMAIN_BEACON_BUILDER,
        compute_fork_version(compute_epoch_at_slot(bid.slot)),
        state.genesis_validators_root,
    )
    signing_root = compute_signing_root(bid, domain)
    # [Modified in Izar:EIP8530]
    return xmss_sign(privkey, leaf_index, signing_root)
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def get_execution_payload_bid_signature(
-    state: BeaconState, bid: ExecutionPayloadBid, privkey: int
-) -> BLSSignature:
+    state: BeaconState,
+    bid: ExecutionPayloadBid,
+    privkey: Bytes32,
+    leaf_index: Uint64,
+) -> XMSSSignature:
     domain = compute_domain(
         DOMAIN_BEACON_BUILDER,
         compute_fork_version(compute_epoch_at_slot(bid.slot)),
         state.genesis_validators_root,
     )
     signing_root = compute_signing_root(bid, domain)
-    return bls.Sign(privkey, signing_root)
+    return xmss_sign(privkey, leaf_index, signing_root)
```

</details>

### Constructing the `SignedExecutionPayloadEnvelope`

*[Modified in Izar:EIP8530]*

```python
def get_execution_payload_envelope_signature(
    state: BeaconState,
    envelope: ExecutionPayloadEnvelope,
    # [Modified in Izar:EIP8530]
    privkey: Bytes32,
    # [New in Izar:EIP8530]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_BEACON_BUILDER, compute_epoch_at_slot(state.slot))
    signing_root = compute_signing_root(envelope, domain)
    # [Modified in Izar:EIP8530]
    return xmss_sign(privkey, leaf_index, signing_root)
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def get_execution_payload_envelope_signature(
-    state: BeaconState, envelope: ExecutionPayloadEnvelope, privkey: int
-) -> BLSSignature:
+    state: BeaconState,
+    envelope: ExecutionPayloadEnvelope,
+    privkey: Bytes32,
+    leaf_index: Uint64,
+) -> XMSSSignature:
     domain = get_domain(state, DOMAIN_BEACON_BUILDER, compute_epoch_at_slot(state.slot))
     signing_root = compute_signing_root(envelope, domain)
-    return bls.Sign(privkey, signing_root)
+    return xmss_sign(privkey, leaf_index, signing_root)
```

</details>
