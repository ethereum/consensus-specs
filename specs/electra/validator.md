# Electra -- Honest Validator

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Prerequisites](#prerequisites)
- [Helpers](#helpers)
  - [Modified `GetPayloadResponse`](#modified-getpayloadresponse)
- [Containers](#containers)
  - [Modified containers](#modified-containers)
    - [`AggregateAndProof`](#aggregateandproof)
    - [`SignedAggregateAndProof`](#signedaggregateandproof)
- [Protocols](#protocols)
  - [`ExecutionEngine`](#executionengine)
    - [Modified `get_payload`](#modified-get_payload)
- [Block and sidecar proposal](#block-and-sidecar-proposal)
  - [Constructing the `BeaconBlockBody`](#constructing-the-beaconblockbody)
    - [Attester slashings](#attester-slashings)
    - [Attestations](#attestations)
    - [Deposits](#deposits)
    - [Execution requests](#execution-requests)
  - [Constructing the `BlobSidecar`s](#constructing-the-blobsidecars)
    - [Sidecar](#sidecar)
- [Attesting](#attesting)
  - [Construct attestation](#construct-attestation)
  - [Broadcast attestation](#broadcast-attestation)
- [Attestation aggregation](#attestation-aggregation)
  - [Construct aggregate](#construct-aggregate)

<!-- mdformat-toc end -->

## Introduction

This document represents the changes to be made in the code of an "honest
validator" to implement Electra.

## Prerequisites

This document is an extension of the
[Deneb -- Honest Validator](../deneb/validator.md) guide. All behaviors and
definitions defined in this document, and documents it extends, carry over
unless explicitly noted or overridden.

All terminology, constants, functions, and protocol mechanics defined in the
updated beacon-chain specifications of [Electra](./beacon-chain.md) are
requisite for this document and used throughout. Please see related beacon-chain
specifications before continuing and use them as a reference throughout.

## Helpers

### Modified `GetPayloadResponse`

```python
@dataclass
class GetPayloadResponse:
    execution_payload: ExecutionPayload
    block_value: Uint256
    blobs_bundle: BlobsBundle
    # [New in Electra]
    execution_requests: Sequence[bytes]
```

## Containers

### Modified containers

#### `AggregateAndProof`

```python
class AggregateAndProof(Container):
    aggregator_index: ValidatorIndex
    # [Modified in Electra:EIP7549]
    aggregate: Attestation
    selection_proof: BLSSignature
```

#### `SignedAggregateAndProof`

```python
class SignedAggregateAndProof(Container):
    # [Modified in Electra:EIP7549]
    message: AggregateAndProof
    signature: BLSSignature
```

## Protocols

### `ExecutionEngine`

#### Modified `get_payload`

*Note*: The `get_payload` function returns the updated `GetPayloadResponse`
object.

```python
def get_payload(self: ExecutionEngine, payload_id: PayloadId) -> GetPayloadResponse:
    """
    Return ExecutionPayload, Uint256, BlobsBundle, and execution requests (as Sequence[bytes]) objects.
    """
```

## Block and sidecar proposal

### Constructing the `BeaconBlockBody`

#### Attester slashings

Changed the max attester slashings size to `MAX_ATTESTER_SLASHINGS_ELECTRA`.

#### Attestations

Changed the max attestations size to `MAX_ATTESTATIONS_ELECTRA`.

The network attestation aggregates contain only the assigned committee
attestations. Attestation aggregates received by the block proposer from the
committee aggregators with disjoint `committee_bits` sets and equal
`AttestationData` SHOULD be consolidated into a single `Attestation` object. The
proposer should run the following function to construct an on chain final
aggregate from a list of network aggregates with equal `AttestationData`:

```python
def compute_on_chain_aggregate(network_aggregates: Sequence[Attestation]) -> Attestation | None:
    aggregates = sorted(
        network_aggregates, key=lambda a: get_committee_indices(a.committee_bits)[0]
    )

    data = aggregates[0].data
    aggregation_bits = AggregationBits()
    for a in aggregates:
        for b in a.aggregation_bits:
            aggregation_bits.append(b)

    signature = bls_aggregate_signatures([aggregate.signature for aggregate in aggregates])
    if signature is None:
        return None

    committee_indices = [
        get_committee_indices(aggregate.committee_bits)[0] for aggregate in aggregates
    ]
    committee_flags = [(index in committee_indices) for index in range(MAX_COMMITTEES_PER_SLOT)]
    committee_bits = CommitteeBits(data=committee_flags)

    return Attestation(
        aggregation_bits=AggregationBits(data=aggregation_bits),
        data=data,
        signature=signature,
        committee_bits=CommitteeBits(data=committee_bits),
    )
```

If `compute_on_chain_aggregate` returns `None`, the proposer MUST NOT include
the consolidated aggregate.

#### Deposits

*[New in Electra:EIP6110]* The expected number of deposits MUST be changed from
`min(MAX_DEPOSITS, eth1_data.deposit_count - state.eth1_deposit_index)` to the
result of the following function:

```python
def get_eth1_pending_deposit_count(state: BeaconState) -> Uint64:
    eth1_deposit_index_limit = min(
        state.eth1_data.deposit_count, state.deposit_requests_start_index
    )
    if state.eth1_deposit_index < eth1_deposit_index_limit:
        return min(MAX_DEPOSITS, eth1_deposit_index_limit - state.eth1_deposit_index)
    else:
        return Uint64(0)
```

*Note*: Clients will be able to remove the `Eth1Data` polling mechanism in an
uncoordinated fashion once the transition period is finished. The transition
period is considered finished when a network reaches the point where
`state.eth1_deposit_index == state.deposit_requests_start_index`.

```python
def get_eth1_vote(state: BeaconState, eth1_chain: Sequence[Eth1Block]) -> Eth1Data:
    # [New in Electra:EIP6110]
    if state.eth1_deposit_index == state.deposit_requests_start_index:
        return state.eth1_data

    period_start = voting_period_start_time(state)
    # `eth1_chain` abstractly represents all blocks in the eth1 chain sorted by ascending block height
    votes_to_consider = [
        get_eth1_data(block)
        for block in eth1_chain
        if (
            is_candidate_block(block, period_start)
            # Ensure cannot move back to earlier deposit contract states
            and get_eth1_data(block).deposit_count >= state.eth1_data.deposit_count
        )
    ]

    # Valid votes already cast during this period
    valid_votes = [vote for vote in state.eth1_data_votes if vote in votes_to_consider]

    # Default vote on latest eth1 block data in the period range unless eth1 chain is not live
    # Non-substantive casting for linter
    state_eth1_data: Eth1Data = state.eth1_data
    default_vote = (
        votes_to_consider[len(votes_to_consider) - 1] if any(votes_to_consider) else state_eth1_data
    )

    return max(
        valid_votes,
        # Tiebreak by smallest distance
        key=lambda v: (
            valid_votes.count(v),
            -valid_votes.index(v),
        ),
        default=default_vote,
    )
```

#### Execution requests

*[New in Electra]*

1. The execution payload is obtained from the execution engine as defined above
   using `payload_id`. The response also includes a `execution_requests` entry
   containing a list of bytes. Each element on the list corresponds to one SSZ
   list of requests as defined in
   [EIP-7685](https://eips.ethereum.org/EIPS/eip-7685). The first byte of each
   request is used to determine the request type. Requests must be ordered by
   request type in ascending order. As a result, there can only be at most one
   instance of each request type.
2. Set
   `block.body.execution_requests = get_execution_requests(execution_requests)`,
   where:

```python
def get_execution_requests(execution_requests_list: Sequence[bytes]) -> ExecutionRequests:
    deposits = DepositRequests()
    withdrawals = WithdrawalRequests()
    consolidations = ConsolidationRequests()

    request_types = [
        DEPOSIT_REQUEST_TYPE,
        WITHDRAWAL_REQUEST_TYPE,
        CONSOLIDATION_REQUEST_TYPE,
    ]

    prev_request_type = None
    for request in execution_requests_list:
        request_type, request_data = request[0:1], request[1:]

        # Check that the request type is valid
        assert request_type in request_types
        # Check that the request data is not empty
        assert len(request_data) != 0
        # Check that requests are in strictly ascending order
        # Each successive type must be greater than the last with no duplicates
        assert prev_request_type is None or prev_request_type < request_type
        prev_request_type = request_type

        if request_type == DEPOSIT_REQUEST_TYPE:
            deposits = ssz_deserialize(DepositRequests, request_data)
        elif request_type == WITHDRAWAL_REQUEST_TYPE:
            withdrawals = ssz_deserialize(WithdrawalRequests, request_data)
        elif request_type == CONSOLIDATION_REQUEST_TYPE:
            consolidations = ssz_deserialize(ConsolidationRequests, request_data)

    return ExecutionRequests(
        deposits=deposits,
        withdrawals=withdrawals,
        consolidations=consolidations,
    )
```

### Constructing the `BlobSidecar`s

#### Sidecar

*[Modified in Electra:EIP7691]*

```python
def compute_subnet_for_blob_sidecar(blob_index: BlobIndex) -> SubnetID:
    return SubnetID(blob_index % BLOB_SIDECAR_SUBNET_COUNT_ELECTRA)
```

## Attesting

### Construct attestation

The validator creates `attestation` as a `SingleAttestation` container with
updated field assignments:

- Set `attestation_data.index = 0`.
- Set `attestation.committee_index` to the index associated with the validator's
  committee.
- Set `attestation.attester_index` to the index of the validator.

### Broadcast attestation

The `subnet_id` for the `attestation` is now calculated with
`attestation.committee_index` instead of `attestation.data.index`:

- Let
  `committees_per_slot = get_committee_count_per_slot(state, attestation.data.target.epoch)`.
- Let
  `subnet_id = compute_subnet_for_attestation(committees_per_slot, attestation.data.slot, attestation.committee_index)`.

## Attestation aggregation

### Construct aggregate

- Set `attestation_data.index = 0`.
- Set `aggregate_attestation.aggregation_bits` to an `AggregationBits` of length
  `len(committee)` with the bits corresponding to the `attester_index` of each
  `SingleAttestation` input set to `0b1`.
- Set `aggregate_attestation.committee_bits` to a `CommitteeBits` with the
  single bit corresponding to the shared `committee_index` across all
  `SingleAttestation` inputs set to `0b1`.
