# Altair Light Client -- Networking

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Types](#types)
  - [`LightClientUpdates`](#lightclientupdates)
- [Configs](#configs)

<!-- mdformat-toc end -->

## Introduction

This document contains the consensus-layer definitions used by the light client
networking protocol.

The light client networking protocol itself -- the light client gossip topics
and Req/Resp methods -- is specified in the
[consensus-layer networking specification](https://github.com/ethereum/network-specs/blob/master/consensus/beacon.md#light-client-networking)
of the [network-specs](https://github.com/ethereum/network-specs) repository.

## Types

### `LightClientUpdates`

```python
class LightClientUpdates(List[LightClientUpdate]):
    """
    Light client updates returned in a ``LightClientUpdatesByRange`` response.
    """

    LIMIT = MAX_REQUEST_LIGHT_CLIENT_UPDATES
```

## Configs

| Name                               | Value                  | Description                                                         |
| ---------------------------------- | ---------------------- | ------------------------------------------------------------------- |
| `MAX_REQUEST_LIGHT_CLIENT_UPDATES` | `Uint64(2**7)` (= 128) | Maximum number of `LightClientUpdate` instances in a single request |
