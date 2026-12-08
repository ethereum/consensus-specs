# EIP-8148 -- Networking

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Helpers](#helpers)
  - [Modified `get_fork_schedule`](#modified-get_fork_schedule)
- [The gossip domain: gossipsub](#the-gossip-domain-gossipsub)
  - [Topics and messages](#topics-and-messages)
    - [Global topics](#global-topics)
      - [Modified `beacon_block`](#modified-beacon_block)
      - [Modified `execution_payload`](#modified-execution_payload)

<!-- mdformat-toc end -->

## Introduction

This document contains the consensus-layer networking specifications for
EIP-8148.

The specification of these changes continues in the same format as the network
specifications of previous upgrades, and assumes them as pre-requisite.

## Helpers

### Modified `get_fork_schedule`

```python
def get_fork_schedule() -> Sequence[tuple[Epoch, Version]]:
    """
    Return fork activation epochs and versions in protocol order.
    """
    return [
        (GENESIS_EPOCH, GENESIS_FORK_VERSION),
        (ALTAIR_FORK_EPOCH, ALTAIR_FORK_VERSION),
        (BELLATRIX_FORK_EPOCH, BELLATRIX_FORK_VERSION),
        (CAPELLA_FORK_EPOCH, CAPELLA_FORK_VERSION),
        (DENEB_FORK_EPOCH, DENEB_FORK_VERSION),
        (ELECTRA_FORK_EPOCH, ELECTRA_FORK_VERSION),
        (FULU_FORK_EPOCH, FULU_FORK_VERSION),
        (GLOAS_FORK_EPOCH, GLOAS_FORK_VERSION),
        (HEZE_FORK_EPOCH, HEZE_FORK_VERSION),
        (EIP8148_FORK_EPOCH, EIP8148_FORK_VERSION),
    ]
```

## The gossip domain: gossipsub

### Topics and messages

#### Global topics

##### Modified `beacon_block`

*[Modified in EIP8148]*

**Added in EIP8148:**

- _[REJECT]_ The count of
  `block.body.parent_execution_requests.sweep_thresholds` is within its limit --
  i.e. validate that
  `len(block.body.parent_execution_requests.sweep_thresholds) <= MAX_SET_SWEEP_THRESHOLD_REQUESTS_PER_PAYLOAD`.

##### Modified `execution_payload`

*[Modified in EIP8148]*

**Added in EIP8148:**

- _[REJECT]_ The count of `execution_requests.sweep_thresholds` is within its
  limit -- i.e. validate that
  `len(execution_requests.sweep_thresholds) <= MAX_SET_SWEEP_THRESHOLD_REQUESTS_PER_PAYLOAD`,
  with the alias `execution_requests = envelope.execution_requests`.
