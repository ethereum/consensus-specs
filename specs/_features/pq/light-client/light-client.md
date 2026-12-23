# PQ Light Client -- Light Client

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Light client sync process](#light-client-sync-process)

<!-- mdformat-toc end -->

## Introduction

This document explains how light clients MAY obtain light client data to sync
with the network under PQ Orbit.

## Light client sync process

1. The light client MUST be configured out-of-band with a spec/preset (including
   fork schedule), with `genesis_state` (including `genesis_time` and
   `genesis_validators_root`), and with a trusted block root. The trusted block
   SHOULD be within the weak subjectivity period, which under PQ Orbit follows
   from the core stake and the core entry churn, and its root SHOULD be from a
   finalized `Checkpoint`.
2. The local clock is initialized based on the configured `genesis_time`, and
   the current fork digest is determined to browse for and connect to relevant
   light client data providers.
3. The light client fetches a
   [`LightClientCoreBootstrap`](./sync-protocol.md#lightclientcorebootstrap)
   object for the configured trusted block root. The `bootstrap` object is
   passed to
   [`initialize_light_client_core_store`](./sync-protocol.md#initialize_light_client_core_store)
   to obtain a local
   [`LightClientCoreStore`](./sync-protocol.md#lightclientcorestore).
4. The light client tracks the epoch of its stored attesting set,
   `store.attesting_set.epoch`, against the current epoch. While the store is
   behind, it fetches
   [`LightClientCoreSetUpdate`](./sync-protocol.md#lightclientcoresetupdate)
   objects for the missing epochs and passes each to
   [`process_core_set_update`](./sync-protocol.md#process_core_set_update), in
   order. The update for the epoch of the bootstrap header MAY name that header
   with a confirmation without votes, since the store accepted its state at
   initialization. Where a provider offers
   [`LightClientEpochProof`](./sync-protocol.md#lightclientepochproof) objects
   for a proof system the light client supports, it MAY pass one to
   [`process_epoch_proof`](./sync-protocol.md#process_epoch_proof) instead, then
   load the core of the justified epoch with a
   [`CoreSetSnapshot`](./sync-protocol.md#coresetsnapshot) proven under the
   proof's `justified_state_root`.
5. Once the store is in the current epoch, the light client keeps fetching
   [`LightClientHeadConfirmation`](./sync-protocol.md#lightclientheadconfirmation)
   objects and passes them to
   [`process_head_confirmation`](./sync-protocol.md#process_head_confirmation).
   A confirmed head is not final: applications that move value SHOULD wait for
   `store.finalized_header` to pass the block they rely on, which carries the
   assurance of the confirmations that led to it, or for an epoch proof of
   justification or finality, or use a higher confirmation threshold.
6. At each epoch boundary the light client fetches the set update of the epoch
   that ended, so that its stored set stays the one the current votes are
   weighed with.
