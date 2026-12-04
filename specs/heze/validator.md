# Heze -- Honest Validator

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Beacon chain responsibilities](#beacon-chain-responsibilities)
  - [Block and sidecar proposal](#block-and-sidecar-proposal)
    - [Constructing the `BeaconBlockBody`](#constructing-the-beaconblockbody)
      - [Eth1 data](#eth1-data)
      - [Deposits](#deposits)

<!-- mdformat-toc end -->

## Introduction

This document represents the changes to be made in the code of an "honest
validator" to implement Heze.

## Beacon chain responsibilities

All validator responsibilities remain unchanged other than those noted below.

### Block and sidecar proposal

#### Constructing the `BeaconBlockBody`

##### Eth1 data

*[Modified in Heze:EIP8015]*

*Note*: The `eth1_data` field is removed from `BeaconBlockBody`.

##### Deposits

*[Modified in Heze:EIP8015]*

*Note*: The `deposits` field is removed from `BeaconBlockBody`.
