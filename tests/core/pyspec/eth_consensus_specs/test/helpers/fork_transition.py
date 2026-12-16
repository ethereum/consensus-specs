from enum import auto, Enum

from eth_consensus_specs.test.context import get_copy_of_spec, spec_with_config_overrides
from eth_consensus_specs.test.helpers.attestations import (
    next_slots_with_attestations,
    state_transition_with_full_block,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
    upgrade_attester_slashing_to_new_spec,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.bls_to_execution_changes import get_signed_address_change
from eth_consensus_specs.test.helpers.consolidations import (
    prepare_switch_to_compounding_request,
)
from eth_consensus_specs.test.helpers.constants import (
    DENEB,
    POST_FORK_OF,
    PQ,
)
from eth_consensus_specs.test.helpers.deposits import (
    prepare_deposit_request,
    prepare_state_and_deposit,
)
from eth_consensus_specs.test.helpers.execution_payload import (
    build_empty_execution_payload,
    compute_and_sign_execution_payload_bid,
    compute_el_block_hash,
    compute_el_block_hash_for_block,
)
from eth_consensus_specs.test.helpers.forks import (
    get_fork_version,
    get_next_fork_transition,
    get_previous_fork_version,
    is_post_bellatrix,
    is_post_electra,
    is_post_gloas,
    is_post_pq,
)
from eth_consensus_specs.test.helpers.keys import get_request_pubkey
from eth_consensus_specs.test.helpers.pq.registrations import (
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.pq.upgrade import upgrade_to_pq
from eth_consensus_specs.test.helpers.proposer_slashings import (
    get_valid_proposer_slashing,
)
from eth_consensus_specs.test.helpers.state import (
    next_slot,
    state_transition_and_sign_block,
    transition_to,
)
from eth_consensus_specs.test.helpers.voluntary_exits import (
    prepare_signed_exits,
)
from eth_consensus_specs.test.helpers.withdrawals import (
    prepare_withdrawal_request,
)


class OperationType(Enum):
    PROPOSER_SLASHING = auto()
    ATTESTER_SLASHING = auto()
    DEPOSIT = auto()
    VOLUNTARY_EXIT = auto()
    BLS_TO_EXECUTION_CHANGE = auto()
    DEPOSIT_REQUEST = auto()
    WITHDRAWAL_REQUEST = auto()
    CONSOLIDATION_REQUEST = auto()


def _build_block_with_operations(
    spec,
    state,
    slot=None,
    operation_dict=None,
    execution_requests=None,
):
    """Build a block with operations and an optional payload request commitment."""
    if slot is not None and state.slot < slot:
        state = state.copy()
        spec.process_slots(state, slot)
    block = build_empty_block(spec, state, slot=slot)
    for field, value in (operation_dict or {}).items():
        declared = type(block.body).model_fields[field].annotation
        setattr(block.body, field, declared(data=value))

    if execution_requests is not None:
        if is_post_gloas(spec):
            payload = build_empty_execution_payload(
                spec,
                state,
                randao_mix=spec.get_randao_mix(state, spec.get_current_epoch(state)),
                execution_requests=execution_requests,
            )
            payload.parent_hash = state.latest_block_hash
            payload.block_hash = compute_el_block_hash(spec, payload, state, execution_requests)
            block.body.signed_execution_payload_bid = compute_and_sign_execution_payload_bid(
                spec, state, payload, execution_requests=execution_requests
            )
        else:
            block.body.execution_requests = execution_requests

    if is_post_bellatrix(spec) and not is_post_gloas(spec):
        block.body.execution_payload.block_hash = compute_el_block_hash_for_block(spec, block)
    return block


def _state_transition_and_sign_block_at_slot(
    spec,
    state,
    sync_aggregate=None,
    operation_dict=None,
    execution_requests=None,
):
    """
    Cribbed from ``transition_unsigned_block`` helper
    where the early parts of the state transition have already
    been applied to ``state``.

    Used to produce a block during an irregular state transition.

    `operation_dict` maps operation fields to lists of operations.
    `execution_requests` is an optional ExecutionRequests object: pre-Gloas it
    goes in the body; post-Gloas the bid commits to it for the child to apply.
    """
    block = _build_block_with_operations(
        spec,
        state,
        operation_dict=operation_dict,
        execution_requests=execution_requests,
    )
    if sync_aggregate is not None:
        block.body.sync_aggregate = sync_aggregate

    assert state.latest_block_header.slot < block.slot
    assert state.slot == block.slot
    spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    return sign_block(spec, state, block)


def _all_blocks(_):
    return True


def skip_slots(*slots):
    """
    Skip making a block if its slot is
    passed as an argument to this filter
    """

    def f(state_at_prior_slot):
        return state_at_prior_slot.slot + 1 not in slots

    return f


def no_blocks(_):
    return False


def only_at(slot):
    """
    Only produce a block if its slot is ``slot``.
    """

    def f(state_at_prior_slot):
        return state_at_prior_slot.slot + 1 == slot

    return f


def state_transition_across_slots(spec, state, to_slot, block_filter=_all_blocks):
    assert state.slot < to_slot
    while state.slot < to_slot:
        should_make_block = block_filter(state)
        if should_make_block:
            block = build_empty_block_for_next_slot(spec, state)
            signed_block = state_transition_and_sign_block(spec, state, block)
            yield signed_block
        else:
            next_slot(spec, state)


def state_transition_across_slots_with_ignoring_proposers(
    spec, state, to_slot, ignoring_proposers, only_last_block=False
):
    """
    The slashed validators can't be proposers. Here we ignore the given `ignoring_proposers`
    and ensure that the result state was computed with a block with slot >= to_slot.
    """
    assert state.slot < to_slot

    found_valid = False
    while state.slot < to_slot or not found_valid:
        if state.slot + 1 < to_slot and only_last_block:
            next_slot(spec, state)
            continue

        future_state = state.copy()
        next_slot(spec, future_state)
        proposer_index = spec.get_beacon_proposer_index(future_state)
        if proposer_index not in ignoring_proposers:
            block = build_empty_block_for_next_slot(spec, state)
            signed_block = state_transition_and_sign_block(spec, state, block)
            yield signed_block
            if state.slot >= to_slot:
                found_valid = True
        else:
            next_slot(spec, state)


def get_upgrade_fn(spec, fork):
    # NOTE: `spec` is used for the `eval` call
    assert fork in POST_FORK_OF.values()
    if fork == PQ:
        return lambda state: upgrade_to_pq(spec, state)
    try:
        # TODO: make all upgrade_to_* function names consistent?
        fn = eval(f"spec.upgrade_to_{fork}")
        return fn
    except Exception as e:
        raise ValueError(f"Unknown fork: {fork}") from e


def do_fork(
    state,
    spec,
    post_spec,
    fork_epoch,
    with_block=True,
    sync_aggregate=None,
    operation_dict=None,
    execution_requests=None,
):
    spec.process_slots(state, state.slot + 1)

    assert state.slot % spec.SLOTS_PER_EPOCH == 0
    assert spec.get_current_epoch(state) == fork_epoch

    state = get_upgrade_fn(post_spec, post_spec.fork)(state)

    assert state.fork.epoch == fork_epoch

    previous_version = get_previous_fork_version(post_spec, post_spec.fork)
    current_version = get_fork_version(post_spec, post_spec.fork)

    assert state.fork.previous_version == previous_version
    assert state.fork.current_version == current_version

    if with_block:
        return state, _state_transition_and_sign_block_at_slot(
            post_spec,
            state,
            sync_aggregate=sync_aggregate,
            operation_dict=operation_dict,
            execution_requests=execution_requests,
        )
    else:
        return state, None


def do_fork_generate(
    state,
    spec,
    post_spec,
    fork_epoch,
    with_block=True,
    sync_aggregate=None,
    operation_dict=None,
    execution_requests=None,
):
    if is_post_pq(post_spec):
        # Unlike transition vectors, these fork-only cases emit their pre-state
        # here. Register the validators that are not exiting before that yield.
        register_xmss_pubkeys(
            spec,
            state,
            [
                index
                for index, validator in enumerate(state.validators)
                if validator.exit_epoch == spec.FAR_FUTURE_EPOCH
            ],
        )
    spec.process_slots(state, state.slot + 1)

    assert state.slot % spec.SLOTS_PER_EPOCH == 0
    assert spec.get_current_epoch(state) == fork_epoch

    yield "pre", state

    state = get_upgrade_fn(post_spec, post_spec.fork)(state)

    yield "post", state

    assert state.fork.epoch == fork_epoch

    previous_version = get_previous_fork_version(post_spec, post_spec.fork)
    current_version = get_fork_version(post_spec, post_spec.fork)

    assert state.fork.previous_version == previous_version
    assert state.fork.current_version == current_version

    if with_block:
        return state, _state_transition_and_sign_block_at_slot(
            post_spec,
            state,
            sync_aggregate=sync_aggregate,
            operation_dict=operation_dict,
            execution_requests=execution_requests,
        )
    else:
        return state, None


def transition_until_fork(spec, state, fork_epoch):
    to_slot = spec.Uint64(fork_epoch) * spec.SLOTS_PER_EPOCH - 1
    transition_to(spec, state, to_slot)


def _transition_until_fork_minus_one(spec, state, fork_epoch):
    to_slot = spec.Uint64(fork_epoch) * spec.SLOTS_PER_EPOCH - 2
    transition_to(spec, state, to_slot)


def transition_across_forks(
    spec, state, to_slot, phases=None, with_block=False, sync_aggregate=None
):
    assert to_slot > state.slot
    state = state.copy()
    block = None
    to_epoch = spec.compute_epoch_at_slot(to_slot)
    while state.slot < to_slot:
        assert block is None
        epoch = spec.compute_epoch_at_slot(state.slot)
        post_spec, fork_epoch = get_next_fork_transition(spec, epoch, phases)
        if fork_epoch is None or to_epoch < fork_epoch:
            if with_block and (to_slot == state.slot + 1):
                transition_to(spec, state, to_slot - 1)
                block = state_transition_with_full_block(
                    spec,
                    state,
                    fill_cur_epoch=True,
                    fill_prev_epoch=True,
                    sync_aggregate=sync_aggregate,
                )
            else:
                transition_to(spec, state, to_slot)
        else:
            transition_until_fork(spec, state, fork_epoch)
            state, block = do_fork(
                state,
                spec,
                post_spec,
                fork_epoch,
                with_block=with_block and (to_slot == state.slot + 1),
                sync_aggregate=sync_aggregate,
            )
            spec = post_spec
    return spec, state, block


def transition_to_next_epoch_and_append_blocks(
    spec, state, post_tag, blocks, only_last_block=False, ignoring_proposers=None
):
    to_slot = spec.SLOTS_PER_EPOCH + state.slot

    if only_last_block:
        block_filter = only_at(to_slot)
    else:
        block_filter = _all_blocks

    if ignoring_proposers is None:
        result_blocks = state_transition_across_slots(
            spec, state, to_slot, block_filter=block_filter
        )
    else:
        result_blocks = state_transition_across_slots_with_ignoring_proposers(
            spec,
            state,
            to_slot,
            ignoring_proposers,
            only_last_block=only_last_block,
        )

    blocks.extend([post_tag(block) for block in result_blocks])


def run_transition_with_operation(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag, operation_type, operation_at_slot
):
    """
    Generate `operation_type` operation with the spec before fork.
    The operation would be included into the block at `operation_at_slot`.
    In Gloas, execution requests are committed to in that block and applied by its child.
    """
    # Heze checks whether a parent bid predates the fork, so the post-fork spec
    # must know the fork epoch
    overrides = {f"{post_spec.fork.upper()}_FORK_EPOCH": fork_epoch}
    if is_post_pq(post_spec):
        # A Heze state is upgraded to PQ through Izar at the same epoch
        overrides["IZAR_FORK_EPOCH"] = fork_epoch
    post_spec, _ = spec_with_config_overrides(get_copy_of_spec(post_spec), overrides)

    is_at_fork = operation_at_slot == spec.Uint64(fork_epoch) * spec.SLOTS_PER_EPOCH
    is_right_before_fork = operation_at_slot == spec.Uint64(fork_epoch) * spec.SLOTS_PER_EPOCH - 1
    assert is_at_fork or is_right_before_fork

    if is_at_fork:
        transition_until_fork(spec, state, fork_epoch)
    elif is_right_before_fork:
        _transition_until_fork_minus_one(spec, state, fork_epoch)

    is_slashing_operation = operation_type in (
        OperationType.PROPOSER_SLASHING,
        OperationType.ATTESTER_SLASHING,
    )
    # prepare operation
    selected_validator_index = None
    operation_dict = None
    execution_requests = None
    if is_slashing_operation:
        # avoid slashing the next proposer
        future_state = state.copy()
        next_slot(spec, future_state)
        target_spec = spec
        target_state = state
        if is_at_fork and is_post_pq(post_spec):
            # PQ evidence must be signed with the post-upgrade XMSS key and
            # domain. Prepare it from a copy of the actual fork-slot state.
            target_spec = post_spec
            target_state = upgrade_to_pq(post_spec, future_state)
            future_state = target_state
        proposer_index = target_spec.get_beacon_proposer_index(future_state)
        selected_validator_index = (proposer_index + 1) % len(state.validators)
        if operation_type == OperationType.PROPOSER_SLASHING:
            proposer_slashing = get_valid_proposer_slashing(
                target_spec,
                target_state,
                slashed_index=selected_validator_index,
                signed_1=True,
                signed_2=True,
            )
            operation_dict = {"proposer_slashings": [proposer_slashing]}
        else:
            # operation_type == OperationType.ATTESTER_SLASHING:
            if is_at_fork and spec.fork == DENEB:
                # NOTE: attestation format changes between Deneb and Electra
                # so attester slashing must be made with the `post_spec`
                target_spec = post_spec
                target_state = post_spec.upgrade_to_electra(state.copy())
                target_state.fork = state.fork

            attester_slashing = get_valid_attester_slashing_by_indices(
                target_spec,
                target_state,
                [selected_validator_index],
                signed_1=True,
                signed_2=True,
            )
            if is_at_fork:
                attester_slashing = upgrade_attester_slashing_to_new_spec(
                    target_spec, post_spec, attester_slashing
                )
            operation_dict = {"attester_slashings": [attester_slashing]}
    elif operation_type == OperationType.DEPOSIT:
        # create a new deposit
        selected_validator_index = len(state.validators)
        amount = spec.MAX_EFFECTIVE_BALANCE
        deposit = prepare_state_and_deposit(
            spec, state, selected_validator_index, amount, signed=True
        )
        operation_dict = {"deposits": [deposit]}
    elif operation_type == OperationType.VOLUNTARY_EXIT:
        selected_validator_index = 0
        signed_exits = prepare_signed_exits(spec, state, [selected_validator_index])
        operation_dict = {"voluntary_exits": signed_exits}
    elif operation_type == OperationType.BLS_TO_EXECUTION_CHANGE:
        selected_validator_index = 0
        bls_to_execution_changes = [
            get_signed_address_change(spec, state, selected_validator_index)
        ]
        operation_dict = {"bls_to_execution_changes": bls_to_execution_changes}
    elif operation_type == OperationType.DEPOSIT_REQUEST:
        # create a new deposit request
        selected_validator_index = len(state.validators)
        amount = post_spec.MIN_ACTIVATION_BALANCE
        deposit_request = prepare_deposit_request(
            post_spec, selected_validator_index, amount, signed=True
        )
        execution_requests = post_spec.ExecutionRequests(
            deposits=post_spec.DepositRequests(data=[deposit_request])
        )
    elif operation_type == OperationType.WITHDRAWAL_REQUEST:
        selected_validator_index = 0
        if is_post_pq(post_spec):
            # The state is before the fork, so its credentials are set by the
            # spec before it, and the request names the validator's key after it
            pre_withdrawal_request = prepare_withdrawal_request(
                spec, state, selected_validator_index, amount=post_spec.FULL_EXIT_REQUEST_AMOUNT
            )
            withdrawal_request = post_spec.WithdrawalRequest(
                source_address=pre_withdrawal_request.source_address,
                validator_pubkey=get_request_pubkey(
                    post_spec, state.validators[selected_validator_index].pubkey
                ),
                amount=pre_withdrawal_request.amount,
            )
        else:
            withdrawal_request = prepare_withdrawal_request(
                post_spec,
                state,
                selected_validator_index,
                amount=post_spec.FULL_EXIT_REQUEST_AMOUNT,
            )
        execution_requests = post_spec.ExecutionRequests(
            withdrawals=post_spec.WithdrawalRequests(data=[withdrawal_request])
        )
    elif operation_type == OperationType.CONSOLIDATION_REQUEST:
        selected_validator_index = 0
        consolidation_request = prepare_switch_to_compounding_request(
            post_spec, state, selected_validator_index
        )
        execution_requests = post_spec.ExecutionRequests(
            consolidations=post_spec.ConsolidationRequests(data=[consolidation_request])
        )

    def _check_state():
        if operation_type == OperationType.PROPOSER_SLASHING:
            slashed_proposer = state.validators[
                proposer_slashing.signed_header_1.message.proposer_index
            ]
            assert slashed_proposer.slashed
        elif operation_type == OperationType.ATTESTER_SLASHING:
            indices = set(attester_slashing.attestation_1.attesting_indices).intersection(
                attester_slashing.attestation_2.attesting_indices
            )
            assert selected_validator_index in indices
            assert len(indices) > 0
            for validator_index in indices:
                assert state.validators[validator_index].slashed
        elif operation_type == OperationType.DEPOSIT:
            assert not post_spec.is_active_validator(
                state.validators[selected_validator_index], post_spec.get_current_epoch(state)
            )
        elif operation_type == OperationType.VOLUNTARY_EXIT:
            validator = state.validators[selected_validator_index]
            assert validator.exit_epoch < post_spec.FAR_FUTURE_EPOCH
        elif operation_type == OperationType.BLS_TO_EXECUTION_CHANGE:
            validator = state.validators[selected_validator_index]
            assert validator.withdrawal_credentials[:1] == spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX
        elif operation_type == OperationType.DEPOSIT_REQUEST:
            assert list(state.pending_deposits) == [
                post_spec.PendingDeposit(
                    pubkey=deposit_request.pubkey,
                    withdrawal_credentials=deposit_request.withdrawal_credentials,
                    amount=deposit_request.amount,
                    signature=deposit_request.signature,
                    slot=state.slot,
                )
            ]
        elif operation_type == OperationType.WITHDRAWAL_REQUEST:
            validator = state.validators[selected_validator_index]
            assert validator.exit_epoch < post_spec.FAR_FUTURE_EPOCH
        elif operation_type == OperationType.CONSOLIDATION_REQUEST:
            validator = state.validators[selected_validator_index]
            assert validator.withdrawal_credentials[:1] == post_spec.COMPOUNDING_WITHDRAWAL_PREFIX

    yield "pre", state

    blocks = []

    if is_right_before_fork:
        # add a block with operation.
        block = _build_block_with_operations(
            spec,
            state,
            slot=state.slot + 1,
            operation_dict=operation_dict,
            execution_requests=execution_requests,
        )
        signed_block = state_transition_and_sign_block(spec, state, block)
        blocks.append(pre_tag(signed_block))

        _check_state()

    # irregular state transition to handle fork:
    _operation_at_slot = operation_dict if is_at_fork else None
    state, block = do_fork(
        state,
        spec,
        post_spec,
        fork_epoch,
        operation_dict=_operation_at_slot,
        execution_requests=execution_requests if is_at_fork else None,
    )
    blocks.append(post_tag(block))

    if is_at_fork:
        if is_post_gloas(post_spec) and execution_requests is not None:
            # Gloas commits to requests in the fork block's bid and applies them
            # in the child that selects the FULL parent.
            child = build_empty_block_for_next_slot(post_spec, state)
            child.body.signed_execution_payload_bid.message.parent_block_hash = (
                state.latest_execution_payload_bid.block_hash
            )
            child.body.parent_execution_requests = execution_requests
            blocks.append(post_tag(state_transition_and_sign_block(post_spec, state, child)))
        _check_state()

    # after the fork
    if operation_type == OperationType.DEPOSIT:
        state = _transition_until_active(
            post_spec, state, post_tag, blocks, selected_validator_index
        )
    else:
        # avoid using the slashed validators as block proposers
        ignoring_proposers = [selected_validator_index] if is_slashing_operation else None

        # continue regular state transition with new spec into next epoch
        transition_to_next_epoch_and_append_blocks(
            post_spec,
            state,
            post_tag,
            blocks,
            only_last_block=True,
            ignoring_proposers=ignoring_proposers,
        )

    yield "blocks", blocks
    yield "post", state


def _transition_until_active(post_spec, state, post_tag, blocks, validator_index):
    # continue regular state transition with new spec into next epoch
    transition_to_next_epoch_and_append_blocks(post_spec, state, post_tag, blocks)
    epochs_required_to_activate = 2
    if is_post_electra(post_spec):
        # NOTE: an extra epoch is required given the way balance updates
        # changed with electra
        epochs_required_to_activate = 3
    # finalize activation_eligibility_epoch
    _, blocks_in_epoch, state = next_slots_with_attestations(
        post_spec,
        state,
        post_spec.SLOTS_PER_EPOCH * epochs_required_to_activate,
        fill_cur_epoch=True,
        fill_prev_epoch=True,
    )
    blocks.extend([post_tag(block) for block in blocks_in_epoch])
    assert (
        state.finalized_checkpoint.epoch
        >= state.validators[validator_index].activation_eligibility_epoch
    )

    # continue regular state transition with new spec into next epoch
    transition_to_next_epoch_and_append_blocks(
        post_spec, state, post_tag, blocks, only_last_block=True
    )

    assert state.validators[validator_index].activation_epoch < post_spec.FAR_FUTURE_EPOCH

    to_slot = post_spec.compute_start_slot_at_epoch(
        state.validators[validator_index].activation_epoch
    )
    blocks.extend(
        [
            post_tag(block)
            for block in state_transition_across_slots(
                post_spec, state, to_slot, block_filter=only_at(to_slot)
            )
        ]
    )
    assert post_spec.is_active_validator(
        state.validators[validator_index], post_spec.get_current_epoch(state)
    )

    return state
