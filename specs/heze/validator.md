# Heze -- Honest Validator

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Introduction](#introduction)
- [Beacon chain responsibilities](#beacon-chain-responsibilities)
  - [Block and sidecar proposal](#block-and-sidecar-proposal)
    - [Constructing the `BeaconBlockBody`](#constructing-the-beaconblockbody)
      - [Eth1 data](#eth1-data)
      - [Deposits](#deposits)
      - [Parent execution requests](#parent-execution-requests)
      - [Execution requests](#execution-requests)
  - [PQ registration](#pq-registration)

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

*Note*: The `eth1_data` field is removed from `BeaconBlockBody`. The proposer no
longer casts an `Eth1Data` vote, so the `Eth1Data` polling mechanism is no
longer needed.

##### Deposits

*[Modified in Heze:EIP8015]*

*Note*: The `deposits` field is removed from `BeaconBlockBody`.

##### Parent execution requests

*Note*: When building on a full parent from before the fork,
`store.payloads[head.root].execution_requests` has the Gloas `ExecutionRequests`
type. The proposer converts it to the new type by copying its fields and leaving
the PQ registration request lists empty, both for `parent_execution_requests`
and for the call to `apply_parent_execution_payload` in
`prepare_execution_payload`.

##### Execution requests

*Note*: The function `get_execution_requests` is modified to parse the validator
and builder PQ registration requests.

```python
def get_execution_requests(execution_requests_list: Sequence[bytes]) -> ExecutionRequests:
    deposits = DepositRequests()
    withdrawals = WithdrawalRequests()
    consolidations = ConsolidationRequests()
    builder_deposits = BuilderDepositRequests()
    builder_exits = BuilderExitRequests()
    # [New in Heze:EIP8483]
    validator_pq_registrations = ValidatorPQRegistrationRequests()
    # [New in Heze:EIP8483]
    builder_pq_registrations = BuilderPQRegistrationRequests()

    request_types = [
        DEPOSIT_REQUEST_TYPE,
        WITHDRAWAL_REQUEST_TYPE,
        CONSOLIDATION_REQUEST_TYPE,
        BUILDER_DEPOSIT_REQUEST_TYPE,
        BUILDER_EXIT_REQUEST_TYPE,
        # [New in Heze:EIP8483]
        VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE,
        # [New in Heze:EIP8483]
        BUILDER_PQ_REGISTRATION_REQUEST_TYPE,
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
        elif request_type == BUILDER_DEPOSIT_REQUEST_TYPE:
            builder_deposits = ssz_deserialize(BuilderDepositRequests, request_data)
        elif request_type == BUILDER_EXIT_REQUEST_TYPE:
            builder_exits = ssz_deserialize(BuilderExitRequests, request_data)
        # [New in Heze:EIP8483]
        elif request_type == VALIDATOR_PQ_REGISTRATION_REQUEST_TYPE:
            validator_pq_registrations = ssz_deserialize(
                ValidatorPQRegistrationRequests, request_data
            )
        # [New in Heze:EIP8483]
        elif request_type == BUILDER_PQ_REGISTRATION_REQUEST_TYPE:
            builder_pq_registrations = ssz_deserialize(BuilderPQRegistrationRequests, request_data)

    return ExecutionRequests(
        deposits=deposits,
        withdrawals=withdrawals,
        consolidations=consolidations,
        builder_deposits=builder_deposits,
        builder_exits=builder_exits,
        # [New in Heze:EIP8483]
        validator_pq_registrations=validator_pq_registrations,
        # [New in Heze:EIP8483]
        builder_pq_registrations=builder_pq_registrations,
    )
```

### PQ registration

*Note*: The PQ upgrade applies a validator's PQ registration only if the block
that last wrote it is the finalized checkpoint's block or an ancestor of it, in
the state being upgraded, and the same holds for a builder's PQ registration,
see `remove_unfinalized_pq_registrations` in the PQ
[fork document](../_features/pq/fork.md). A request is processed in the block
after the payload that carries it. So a validator's registration has to be
written by the first slot of epoch `PQ_FORK_EPOCH - 2` at the latest, and
earlier if finality lags. Sending a request again writes the registration again,
which resets this deadline; a validator whose last write is not finalized is
exited at the upgrade.
