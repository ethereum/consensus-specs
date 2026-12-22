# PQ Light Client -- Networking

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [The gossip domain: gossipsub](#the-gossip-domain-gossipsub)
  - [Topics and messages](#topics-and-messages)
    - [`light_client_head_confirmation`](#light_client_head_confirmation)
    - [`light_client_core_set_update`](#light_client_core_set_update)
- [The Req/Resp domain](#the-reqresp-domain)
  - [Messages](#messages)
    - [LightClientCoreBootstrap](#lightclientcorebootstrap)
    - [LightClientCoreSetUpdatesByRange](#lightclientcoresetupdatesbyrange)
    - [LightClientHeadConfirmation](#lightclientheadconfirmation)
    - [LightClientEpochProofByEpoch](#lightclientepochproofbyepoch)

<!-- mdformat-toc end -->

## Introduction

This document describes the networking of the PQ light client protocol. It
replaces the light client topics and messages of the
[Altair light client networking](../../../altair/light-client/p2p-interface.md),
which end with the sync committee. The structure follows them: the topics and
messages of this document are served by full nodes that opt in, and light
clients consume them. The details, in particular the rate limits and the exact
message names, are TBD.

## The gossip domain: gossipsub

### Topics and messages

#### `light_client_head_confirmation`

This topic is used to propagate the latest `LightClientHeadConfirmation` to
light clients, once per slot, as `light_client_optimistic_update` does today. A
node that serves it SHOULD publish the confirmation of the head of its fork
choice as soon as the votes of the slot reach the threshold.

#### `light_client_core_set_update`

This topic is used to propagate the `LightClientCoreSetUpdate` of the current
epoch, once per epoch, as `light_client_finality_update` does today. A node
SHOULD publish it for the first confirmed block of the epoch.

## The Req/Resp domain

### Messages

#### LightClientCoreBootstrap

Requests the `LightClientCoreBootstrap` for a given block root, as
`LightClientBootstrap` does today.

#### LightClientCoreSetUpdatesByRange

Requests the `LightClientCoreSetUpdate` objects of a range of epochs
`[start_epoch, start_epoch + count)`, in ascending order of epoch, as
`LightClientUpdatesByRange` does for sync committee periods. The response MUST
NOT contain more than `MAX_REQUEST_LIGHT_CLIENT_UPDATES` results.

#### LightClientHeadConfirmation

Requests the latest `LightClientHeadConfirmation` the node holds, or the
confirmation of a given block root.

#### LightClientEpochProofByEpoch

Requests the `LightClientEpochProof` whose `justified.epoch` is a given epoch.
Only nodes with the proof capability answer; the others respond with an error.
