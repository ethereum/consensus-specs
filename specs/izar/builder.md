# Izar -- Honest Builder

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Becoming a builder](#becoming-a-builder)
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
joins with a deposit instead, see [Becoming a builder](#becoming-a-builder).

## Becoming a builder

### Submit deposit

*[Modified in Izar:EIP8530]*

After the upgrade, a builder deposit carries no signature. Its `pubkey` is
`XMSS_DEPOSIT_PREFIX`, 8 zero bytes, followed by the builder's XMSS public key,
and its `signature` is ignored. A deposit whose XMSS public key is already in
`state.builders` tops up that builder.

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

A proposer that builds its own payload (`envelope.builder_index` is
`BUILDER_INDEX_SELF_BUILD`) does not sign the envelope and uses no XMSS leaf for
it: it sets `signed_execution_payload_envelope.signature` to the empty
`XMSSSignature()`. A builder signs the envelope using:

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
