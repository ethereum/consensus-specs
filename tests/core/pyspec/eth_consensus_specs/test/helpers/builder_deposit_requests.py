from eth_consensus_specs.test.helpers.deposits import sign_builder_deposit_request
from eth_consensus_specs.test.helpers.forks import is_post_pq
from eth_consensus_specs.test.helpers.keys import (
    builder_pubkey_to_privkey,
    builder_pubkeys,
    get_deposit_pubkey,
    get_request_pubkey,
)
from eth_consensus_specs.test.helpers.registry import get_builders, set_builders
from eth_consensus_specs.test.helpers.state import next_epoch


def run_builder_deposit_request_processing(spec, state, builder_deposit_request):
    """
    Run process_builder_deposit_request, yielding pre/post states for test vectors.

    The function never raises. Requests that fail a precondition are consumed
    without changing the state.
    """
    yield "pre", state
    yield "builder_deposit_request", builder_deposit_request

    spec.process_builder_deposit_request(state, builder_deposit_request)
    yield "post", state


def prepare_process_builder_deposit_request(
    spec,
    state,
    advance_epochs=None,
    builder_index=None,
    pubkey=None,
    withdrawal_credentials=None,
    amount=None,
    signed=False,
    builders=None,
    builder_modifications=None,
):
    """
    Prepare a builder deposit request operation with configurable parameters.

    This helper creates a BuilderDepositRequest object and optionally modifies
    state fields related to builder deposit request processing.

    Args:
        spec: The spec object.
        state: The beacon state to modify.
        advance_epochs: Number of epochs to advance before setup.
        builder_index: Index for builder pubkey lookup. Default: len(state.builders)
            (a new builder).
        pubkey: Explicit BLSPubkey. Default: derived from builder_index.
        withdrawal_credentials: Explicit Bytes32 credentials. Default:
            BUILDER_WITHDRAWAL_PREFIX followed by an eth1 address derived from the pubkey.
        amount: Deposit amount in Gwei. Default: MIN_ACTIVATION_BALANCE.
        signed: If True, sign with a valid builder deposit signature.
        builders: Override get_builders(spec, state) list entirely. Use [] for empty registry.
        builder_modifications: Dict mapping builder index to dict of field modifications.
            Supported fields: "withdrawable_epoch", "balance".
            Example: {0: {"withdrawable_epoch": 5, "balance": 0}} sets builder[0]
            to withdrawable at epoch 5 with zero balance.
            Use "current_epoch" as a special value to set to current epoch.
            Use "current_epoch-1" or "current_epoch+1" for relative epochs.

    Returns:
        BuilderDepositRequest: The builder deposit request.
    """
    # Phase 1: Advance epochs if requested (before setup)
    if advance_epochs is not None:
        for _ in range(advance_epochs):
            next_epoch(spec, state)

    # Phase 2: Derive effective values
    index = builder_index if builder_index is not None else len(state.builders)
    effective_pubkey = pubkey if pubkey is not None else builder_pubkeys[index]
    effective_amount = amount if amount is not None else spec.MIN_ACTIVATION_BALANCE
    if withdrawal_credentials is not None:
        effective_withdrawal_credentials = withdrawal_credentials
    else:
        # Builder withdrawal prefix followed by an eth1 address derived from the pubkey
        effective_withdrawal_credentials = (
            spec.BUILDER_WITHDRAWAL_PREFIX + b"\x00" * 11 + spec.sha256(effective_pubkey)[12:]
        )
    effective_privkey = builder_pubkey_to_privkey.get(effective_pubkey)
    if effective_privkey is None:
        effective_privkey = builder_pubkey_to_privkey[
            get_deposit_pubkey(spec, effective_pubkey, effective_withdrawal_credentials)
        ]

    # Phase 3: Apply state overrides (before creating request)
    if builders is not None:
        set_builders(spec, state, builders)

    if builder_modifications is not None:
        current_epoch = spec.get_current_epoch(state)
        for idx, mods in builder_modifications.items():
            if "withdrawable_epoch" in mods:
                epoch_value = mods["withdrawable_epoch"]
                # Support special string values for relative epochs
                if epoch_value == "current_epoch":
                    epoch_value = current_epoch
                elif epoch_value == "current_epoch-1":
                    epoch_value = current_epoch - 1
                elif epoch_value == "current_epoch+1":
                    epoch_value = current_epoch + 1
                get_builders(spec, state)[idx].withdrawable_epoch = epoch_value
            if "balance" in mods:
                get_builders(spec, state)[idx].balance = spec.Gwei(mods["balance"])

    # Phase 4: Build the request and optionally sign
    request = spec.BuilderDepositRequest(
        pubkey=get_request_pubkey(spec, effective_pubkey),
        withdrawal_credentials=effective_withdrawal_credentials,
        amount=effective_amount,
    )
    if signed:
        request.signature = sign_builder_deposit_request(spec, request, effective_privkey)

    return request


def assert_process_builder_deposit_request(
    spec,
    state,
    pre_state,
    builder_deposit_request,
    state_unchanged=False,
    expected_builder_balance=None,
    expected_builder_balance_delta=None,
    expected_builder_count=None,
    expected_builder_index=None,
    expected_execution_address=None,
    expected_builder_withdrawable_epoch=None,
    slot_reused=None,
):
    """
    Assert expected outcomes from process_builder_deposit_request.

    TEST-SPECIFIC CHECKS (controlled by parameters):
    - expected_builder_balance: Exact builder balance check
    - expected_builder_balance_delta: Builder balance change check
    - expected_builder_count: Exact builder count check
    - expected_builder_index: Verify builder at specific index
    - expected_execution_address: Verify builder's execution_address
    - expected_builder_withdrawable_epoch: Expected withdrawable_epoch of the builder
    - slot_reused: True = count same (slot reused), False = count +1 (new slot).
      When False, also verifies original builders are unchanged.

    Args:
        spec: The spec module for the fork being tested
        state: State after the builder deposit request was processed
        pre_state: State before the builder deposit request was processed
        builder_deposit_request: The request that was processed
        state_unchanged: If True, asserts state equals pre_state
    """
    if state_unchanged:
        assert state == pre_state, (
            "Expected state to be unchanged after rejected builder deposit request"
        )
        return

    # Find the builder by pubkey
    builder_index = None
    for i, builder in enumerate(state.builders):
        if builder.pubkey == get_deposit_pubkey(
            spec, builder_deposit_request.pubkey, builder_deposit_request.withdrawal_credentials
        ):
            builder_index = i
            break

    assert builder_index is not None, (
        f"Builder with pubkey {builder_deposit_request.pubkey[:8]}... should exist after deposit"
    )

    # Check if this was a new builder or top-up
    pre_builder_index = None
    for i, builder in enumerate(pre_state.builders):
        if builder.pubkey == get_deposit_pubkey(
            spec, builder_deposit_request.pubkey, builder_deposit_request.withdrawal_credentials
        ):
            pre_builder_index = i
            break

    if pre_builder_index is None:
        # New builder was created (could be appended or reused slot)
        # The count either increases by 1 (append) or stays the same (slot reuse)
        # If slot_reused is specified, that takes precedence for the check
        if slot_reused is None:
            # Allow either case (append or reuse) if not explicitly specified
            assert len(state.builders) >= len(pre_state.builders), (
                "Builder count should not decrease for new builder deposit"
            )
    else:
        # Top-up of existing builder
        assert len(state.builders) == len(pre_state.builders), (
            "Builder count should not change for top-up deposit"
        )
        # Balance should increase
        pre_balance = get_builders(spec, pre_state)[pre_builder_index].balance
        post_balance = get_builders(spec, state)[builder_index].balance
        assert post_balance == pre_balance + builder_deposit_request.amount, (
            f"Builder balance should increase by deposit amount: "
            f"pre={pre_balance}, post={post_balance}, amount={builder_deposit_request.amount}"
        )
        # All other builders should remain unchanged
        for i in range(len(pre_state.builders)):
            if i != pre_builder_index:
                assert get_builders(spec, state)[i] == get_builders(spec, pre_state)[i], (
                    f"Builder at index {i} should be unchanged during top-up"
                )

    # Test-specific checks
    if expected_builder_balance is not None:
        assert get_builders(spec, state)[builder_index].balance == expected_builder_balance

    if expected_builder_balance_delta is not None:
        if pre_builder_index is not None:
            pre_balance = get_builders(spec, pre_state)[pre_builder_index].balance
        else:
            pre_balance = 0
        assert (
            get_builders(spec, state)[builder_index].balance
            == pre_balance + expected_builder_balance_delta
        )

    if expected_builder_count is not None:
        assert len(state.builders) == expected_builder_count, (
            f"expected_builder_count: expected={expected_builder_count}, got={len(state.builders)}"
        )

    if expected_builder_index is not None:
        assert builder_index == expected_builder_index, (
            f"expected_builder_index: expected={expected_builder_index}, got={builder_index}"
        )

    if expected_execution_address is not None:
        assert (
            get_builders(spec, state)[builder_index].execution_address == expected_execution_address
        ), (
            f"expected_execution_address: expected={expected_execution_address}, "
            f"got={get_builders(spec, state)[builder_index].execution_address}"
        )

    if (
        is_post_pq(spec)
        and spec.is_legacy_pubkey(builder_deposit_request.pubkey)
        and pre_builder_index is None
        and expected_builder_withdrawable_epoch is not None
        and expected_builder_withdrawable_epoch == spec.FAR_FUTURE_EPOCH
    ):
        # From PQ onwards a new builder named by a BLS public key initiates its exit at once
        expected_builder_withdrawable_epoch = (
            spec.get_current_epoch(state) + spec.config.MIN_BUILDER_WITHDRAWABILITY_DELAY
        )

    if expected_builder_withdrawable_epoch is not None:
        assert (
            get_builders(spec, state)[builder_index].withdrawable_epoch
            == expected_builder_withdrawable_epoch
        ), (
            f"expected_builder_withdrawable_epoch: expected={expected_builder_withdrawable_epoch}, "
            f"got={get_builders(spec, state)[builder_index].withdrawable_epoch}"
        )

    if slot_reused is True:
        assert len(state.builders) == len(pre_state.builders), (
            f"slot_reused=True: builder count should be unchanged: "
            f"pre={len(pre_state.builders)}, post={len(state.builders)}"
        )
        # Verify exactly one original builder was replaced and it met reuse criteria
        changed_indices = [
            i
            for i in range(len(pre_state.builders))
            if get_builders(spec, state)[i] != get_builders(spec, pre_state)[i]
        ]
        assert len(changed_indices) == 1, (
            f"slot_reused=True: exactly one builder should change: "
            f"changed_indices={changed_indices}"
        )
        reused_idx = changed_indices[0]
        pre_builder = get_builders(spec, pre_state)[reused_idx]
        current_epoch = spec.get_current_epoch(pre_state)
        assert pre_builder.withdrawable_epoch <= current_epoch, (
            f"slot_reused=True: reused builder at index {reused_idx} must have "
            f"withdrawable_epoch <= current_epoch: "
            f"withdrawable_epoch={pre_builder.withdrawable_epoch}, current_epoch={current_epoch}"
        )
        assert pre_builder.balance == 0, (
            f"slot_reused=True: reused builder at index {reused_idx} must have "
            f"zero balance: balance={pre_builder.balance}"
        )
    elif slot_reused is False:
        assert len(state.builders) == len(pre_state.builders) + 1, (
            f"slot_reused=False: builder count should increase by 1: "
            f"pre={len(pre_state.builders)}, post={len(state.builders)}"
        )
        # Verify original builders are unchanged when new builder is appended
        for i in range(len(pre_state.builders)):
            assert get_builders(spec, state)[i] == get_builders(spec, pre_state)[i], (
                f"slot_reused=False: original builder at index {i} should be unchanged"
            )
