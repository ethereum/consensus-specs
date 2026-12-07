# PQ -- Honest Builder

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Builder activities](#builder-activities)
  - [Constructing the `SignedExecutionPayloadBid`](#constructing-the-signedexecutionpayloadbid)
  - [Constructing the `SignedExecutionPayloadEnvelope`](#constructing-the-signedexecutionpayloadenvelope)

<!-- mdformat-toc end -->

## Introduction

This document represents the changes to be made in the code of an "honest
builder" to implement PQ.

A builder signs its bids and envelopes with the XMSS key it registered in Heze,
at a new leaf each time, see the
[honest validator guide](./validator.md#protection-best-practices). A builder
that did not register cannot bid. It leaves with a builder exit request, which
names it by its BLS public key.

## Builder activities

### Constructing the `SignedExecutionPayloadBid`

*[Modified in PQ]*

```python
def get_execution_payload_bid_signature(
    state: BeaconState,
    bid: ExecutionPayloadBid,
    # [Modified in PQ]
    privkey: Bytes32,
    # [New in PQ]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = compute_domain(
        DOMAIN_BEACON_BUILDER,
        compute_fork_version(compute_epoch_at_slot(bid.slot)),
        state.genesis_validators_root,
    )
    signing_root = compute_signing_root(bid, domain)
    # [Modified in PQ]
    return xmss_sign(privkey, leaf_index, signing_root)
```

### Constructing the `SignedExecutionPayloadEnvelope`

*[Modified in PQ]*

```python
def get_execution_payload_envelope_signature(
    state: BeaconState,
    envelope: ExecutionPayloadEnvelope,
    # [Modified in PQ]
    privkey: Bytes32,
    # [New in PQ]
    leaf_index: Uint64,
) -> XMSSSignature:
    domain = get_domain(state, DOMAIN_BEACON_BUILDER, compute_epoch_at_slot(state.slot))
    signing_root = compute_signing_root(envelope, domain)
    # [Modified in PQ]
    return xmss_sign(privkey, leaf_index, signing_root)
```
