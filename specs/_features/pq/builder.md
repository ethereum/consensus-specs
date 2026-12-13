# PQ -- Honest Builder

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Becoming a builder](#becoming-a-builder)
  - [Preregister](#preregister)
  - [Submit deposit](#submit-deposit)
- [Builder activities](#builder-activities)
  - [Constructing the `SignedExecutionPayloadBid`](#constructing-the-signedexecutionpayloadbid)
  - [Constructing the `SignedExecutionPayloadEnvelope`](#constructing-the-signedexecutionpayloadenvelope)

<!-- mdformat-toc end -->

## Introduction

This document represents the changes to be made in the code of an "honest
builder" to implement PQ.

A builder signs its bids and envelopes with the XMSS key in its builder record,
at a new leaf each time, see the
[honest validator guide](./validator.md#protection-best-practices). A builder
that did not register is exited at the upgrade. A new builder preregisters and
then joins with a deposit that names its key, see
[Becoming a builder](#becoming-a-builder).

## Becoming a builder

### Preregister

*[New in PQ:EIP8205]*

A builder deposit carries no signature, so anyone who sees the first deposit for
a new XMSS public key before it is included could get in first with a builder
deposit of their own withdrawal credentials. To prevent this, a builder first
preregisters, binding its XMSS public key to its withdrawal credentials. It
signs the binding at a new leaf and submits it with the signature to the system
contract, which verifies the signature and emits a
`BuilderPreregistrationRequest` without it.

The builder waits until its binding is in `state.builder_preregistrations`, then
submits its deposit before the binding's `expiry_epoch`. If the binding is not
stored, a builder may already hold the key, so the builder generates a new key
and preregisters that one instead.

To renew an expired binding, the builder resubmits the same request after the
binding's `expiry_epoch`. To change its binding, it generates a new key, since
anyone can resubmit the old binding once it expires.

### Submit deposit

*[Modified in PQ:EIP8530]*

After the upgrade, a new builder's deposit names `XMSS_DEPOSIT_PREFIX`, which is
12 zero bytes, followed by the builder's XMSS public key, and its `signature` is
ignored. A deposit whose key a builder already holds tops up that builder; any
other creates a builder with that key. A builder deposit whose `pubkey` does not
start with `XMSS_DEPOSIT_PREFIX` is treated as a legacy deposit, so the builder
it creates initiates its exit at once. A builder exit request names the builder
the same way, by `XMSS_DEPOSIT_PREFIX` followed by its XMSS public key. A
builder MUST NOT use a key that a validator uses, see the
[honest validator guide](./validator.md#protection-best-practices). While the
key has a builder preregistration, a builder deposit for it is discarded unless
its withdrawal credentials match the binding.

## Builder activities

### Constructing the `SignedExecutionPayloadBid`

*[Modified in PQ:EIP8530]*

```python
def get_execution_payload_bid_signature(
    state: BeaconState,
    bid: ExecutionPayloadBid,
    # [Modified in PQ:EIP8530]
    privkey: Bytes32,
    # [New in PQ:EIP8530]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = compute_domain(
        DOMAIN_BEACON_BUILDER,
        compute_fork_version(compute_epoch_at_slot(bid.slot)),
        state.genesis_validators_root,
    )
    signing_root = compute_signing_root(bid, domain)
    # [Modified in PQ:EIP8530]
    return xmss_sign(privkey, leaf_index, signing_root)
```

### Constructing the `SignedExecutionPayloadEnvelope`

*[Modified in PQ:EIP8530]*

```python
def get_execution_payload_envelope_signature(
    state: BeaconState,
    envelope: ExecutionPayloadEnvelope,
    # [Modified in PQ:EIP8530]
    privkey: Bytes32,
    # [New in PQ:EIP8530]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_BEACON_BUILDER, compute_epoch_at_slot(state.slot))
    signing_root = compute_signing_root(envelope, domain)
    # [Modified in PQ:EIP8530]
    return xmss_sign(privkey, leaf_index, signing_root)
```
