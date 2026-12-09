from eth_consensus_specs.test.context import (
    default_activation_threshold,
    large_validator_set,
    never_bls,
    single_phase,
    spec_configured_state_test,
    spec_state_test,
    spec_test,
    with_custom_state,
    with_matching_spec_config,
    with_phases,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import build_attestation_data
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import MINIMAL, PQ
from eth_consensus_specs.test.helpers.pq.attestations import (
    next_epoch_with_attestations,
    state_transition_with_attestations,
)
from eth_consensus_specs.test.helpers.pq.reserve import (
    ADDRESS,
    free_places,
    get_attester_activation_epoch,
    move_to_reserve,
    prepare_xmss_deposit,
    set_fork_in_past,
)
from eth_consensus_specs.test.helpers.state import next_slots, state_transition_and_sign_block

CAP = 60


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@never_bls
def test_reserve_paid_and_refilled_over_epochs(spec, state):
    """
    Blocks with full attestations over several epochs after the fork: the
    reserve is paid every epoch, two validators exit, and the two largest
    registered validators in the reserve fill their seats.
    """
    set_fork_in_past(spec, state)
    inactive = [1, 2, 3, 4]
    for index in inactive:
        move_to_reserve(spec, state, index, registered=index != 4)
    state.validators[3].effective_balance = 40 * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[3] = 40 * spec.EFFECTIVE_BALANCE_INCREMENT
    free_places(spec, state, [10, 11])
    # Draw the proposer lookahead again, since 4 no longer has a key
    epoch = spec.get_current_epoch(state)
    state.proposer_lookahead = spec.ProposerLookahead(
        data=[
            proposer_index
            for i in range(spec.MIN_SEED_LOOKAHEAD + 1)
            for proposer_index in spec.get_beacon_proposer_indices(state, epoch + i)
        ]
    )
    # Advance to the start of an epoch for the attestation helper
    spec.process_slots(state, state.slot + spec.SLOTS_PER_EPOCH - state.slot % spec.SLOTS_PER_EPOCH)
    pre_balances = [int(balance) for balance in state.balances]

    yield "pre", state
    blocks = []
    for _ in range(4):
        blocks += next_epoch_with_attestations(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
    yield "blocks", blocks
    yield "post", state

    current_epoch = spec.get_current_epoch(state)
    for index in inactive:
        assert int(state.balances[index]) > pre_balances[index]
    # 3 (40 ETH) and then 1 (lower index) fill the two seats; 4 never does
    assert get_attester_activation_epoch(spec, state, 3) < spec.FAR_FUTURE_EPOCH
    assert get_attester_activation_epoch(spec, state, 1) < spec.FAR_FUTURE_EPOCH
    assert get_attester_activation_epoch(spec, state, 2) == spec.FAR_FUTURE_EPOCH
    assert get_attester_activation_epoch(spec, state, 4) == spec.FAR_FUTURE_EPOCH
    assert len(spec.get_active_validator_indices(state, current_epoch)) <= CAP


@with_phases([PQ])
@spec_configured_state_test(
    {"MAX_ACTIVE_VALIDATORS": 32, "PQ_FORK_EPOCH": 2}, activate_at_genesis=True
)
@never_bls
def test_reserve_proposes_blocks(spec, state):
    """
    Blocks with full attestations over epochs after the fork, with half the
    stake in the reserve and the active set full: validators in the reserve
    are given slots and propose valid blocks, and stay in the reserve.
    """
    set_fork_in_past(spec, state)
    inactive = list(range(1, len(state.validators), 2))
    for index in inactive:
        move_to_reserve(spec, state, index)
    spec.process_slots(state, state.slot + spec.SLOTS_PER_EPOCH - state.slot % spec.SLOTS_PER_EPOCH)
    # Skip the epochs whose proposers were drawn before the reserve was set up
    for _ in range(spec.MIN_SEED_LOOKAHEAD + 1):
        next_epoch_with_attestations(spec, state, fill_cur_epoch=True, fill_prev_epoch=True)

    yield "pre", state
    blocks = []
    for _ in range(2):
        blocks += next_epoch_with_attestations(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
    yield "blocks", blocks
    yield "post", state

    assert {block.message.proposer_index for block in blocks} & set(inactive)
    current_epoch = spec.get_current_epoch(state)
    for index in inactive:
        assert spec.is_reserve_validator(state, index, current_epoch)


@with_phases([PQ])
@spec_state_test
@never_bls
def test_reserve_full_exit_then_attestations_same_epoch(spec, state):
    """
    A full exit from the reserve, then attestations in later blocks of the
    same epoch: the reserve total, and so the base reward behind the
    proposer reward, stays the same until the epoch ends.
    """
    inactive = [1, 2]
    for index in inactive:
        move_to_reserve(spec, state, index, registered=False)
    # Old enough to exit
    spec.process_slots(
        state,
        state.slot + (int(spec.config.SHARD_COMMITTEE_PERIOD) + 1) * int(spec.SLOTS_PER_EPOCH),
    )
    pre_total = spec.get_total_reserve_balance(state)
    pre_per_increment = spec.get_base_reward_per_increment(state)
    requests = spec.ExecutionRequests(
        withdrawals=spec.WithdrawalRequests(
            data=[
                spec.WithdrawalRequest(
                    source_address=ADDRESS,
                    validator_pubkey=state.validators[1].pubkey,
                    amount=spec.FULL_EXIT_REQUEST_AMOUNT,
                )
            ]
        )
    )

    yield "pre", state
    blocks = []
    # The parent's payload carries the full exit request
    block = build_empty_block_for_next_slot(spec, state)
    bid = block.body.signed_execution_payload_bid.message
    bid.execution_requests_root = spec.hash_tree_root(requests)
    bid.block_hash = spec.Hash32(b"\x42" * 32)
    blocks.append(
        state_transition_with_attestations(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=False, block=block
        )
    )
    # The next block processes it, with attestations
    block = build_empty_block_for_next_slot(spec, state)
    block.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = requests
    blocks.append(
        state_transition_with_attestations(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=False, block=block
        )
    )
    current_epoch = spec.get_current_epoch(state)
    assert state.validators[1].exit_epoch == spec.compute_activation_exit_epoch(current_epoch)
    # A later block of the same epoch, with attestations
    blocks.append(
        state_transition_with_attestations(spec, state, fill_cur_epoch=True, fill_prev_epoch=False)
    )
    assert spec.get_current_epoch(state) == current_epoch
    assert spec.is_reserve_validator(state, 1, current_epoch)
    assert spec.get_total_reserve_balance(state) == pre_total
    assert spec.get_base_reward_per_increment(state) == pre_per_increment
    yield "blocks", blocks
    yield "post", state


# Attestations with set aggregation bits across committees and slots
#
# The minimal preset's 64 validators fill at most ``MAX_ATTESTATIONS_ELECTRA``
# attestations of 8 attesters each, fewer than ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``,
# so these tests use a larger validator set, whose slots have 4 committees of 8.


def build_unsigned_attestation(spec, state, slot, set_bits):
    """
    An attestation for ``slot`` over every committee of the slot, with
    ``set_bits`` aggregation bits set, spread over the committees so that each
    has an attester, and a zero signature for each.
    """
    data = build_attestation_data(spec, state, slot, 0)
    committee_count = spec.get_committee_count_per_slot(state, spec.compute_epoch_at_slot(slot))
    sizes = [
        len(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index)))
        for index in range(committee_count)
    ]
    assert committee_count <= set_bits <= sum(sizes)
    # Set the first member of each committee, then the second, and so on
    positions = sorted(
        (position, index) for index, size in enumerate(sizes) for position in range(size)
    )[:set_bits]
    bits = [
        (position, index) in positions
        for index, size in enumerate(sizes)
        for position in range(size)
    ]
    return spec.Attestation(
        aggregation_bits=spec.AggregationBits(data=bits),
        data=data,
        signature=spec.XMSSSignatures(data=b"\x00" * spec.XMSS_SIGNATURE_SIZE * set_bits),
        committee_bits=spec.CommitteeBits(
            data=[index < committee_count for index in range(spec.MAX_COMMITTEES_PER_SLOT)]
        ),
    )


def run_block_with_attestation_bits(spec, state, set_bits_per_slot, valid=True):
    """
    Apply a block with one attestation for each of the slots before it, the
    attestation for the ``i``-th slot back with ``set_bits_per_slot[i]`` set
    bits.
    """
    next_slots(spec, state, len(set_bits_per_slot))
    block = build_empty_block_for_next_slot(spec, state)
    for offset, set_bits in enumerate(set_bits_per_slot):
        block.body.attestations.append(
            build_unsigned_attestation(spec, state, state.slot - offset, set_bits)
        )
    total_bits = sum(len(attestation.aggregation_bits) for attestation in block.body.attestations)
    set_bits = sum(set_bits_per_slot)
    assert len(block.body.attestations) <= spec.MAX_ATTESTATIONS_ELECTRA
    assert total_bits > spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK

    yield "pre", state
    signed_block = state_transition_and_sign_block(spec, state, block, expect_fail=not valid)
    yield "blocks", [signed_block]
    yield "post", state if valid else None
    return set_bits


@with_phases([PQ])
@with_presets([MINIMAL], reason="sized to the minimal preset's signature limit")
@spec_test
@with_custom_state(balances_fn=large_validator_set, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
@never_bls
def test_attestation_signatures_at_limit(spec, state):
    """
    A block with exactly ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK`` set
    aggregation bits, spread over several attestations with more bits in all,
    is valid.
    """
    per_slot = [31, 31, 31, 31, 4]
    assert sum(per_slot) == spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    yield from run_block_with_attestation_bits(spec, state, per_slot)


@with_phases([PQ])
@with_presets([MINIMAL], reason="sized to the minimal preset's signature limit")
@spec_test
@with_custom_state(balances_fn=large_validator_set, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
@never_bls
def test_invalid_attestation_signatures_over_limit(spec, state):
    """
    A block with one set aggregation bit more than
    ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``, spread over several attestations
    each far below it, is invalid.
    """
    per_slot = [31, 31, 31, 31, 5]
    assert sum(per_slot) == spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK + 1
    yield from run_block_with_attestation_bits(spec, state, per_slot, valid=False)


@with_phases([PQ])
@spec_state_test
def test_xmss_named_deposit_then_blocks(spec, state):
    """
    A pending deposit names a new validator by ``XMSS_DEPOSIT_PREFIX`` and its
    XMSS public key, which is not a BLS public key. The epoch transition in the
    first block creates and registers the validator, and the next block is
    processed with it in the state.
    """
    index = len(state.validators)
    deposit = prepare_xmss_deposit(spec, index, 64)
    state.pending_deposits.append(deposit)
    # Move to the last slot of the epoch, so the next block crosses into the next
    slot = state.slot + spec.SLOTS_PER_EPOCH - (state.slot % spec.SLOTS_PER_EPOCH) - 1
    next_slots(spec, state, slot - state.slot)

    yield "pre", state

    blocks = []
    for _ in range(2):
        block = build_empty_block_for_next_slot(spec, state)
        blocks.append(state_transition_and_sign_block(spec, state, block))

    yield "blocks", blocks
    yield "post", state

    assert len(state.validators) == index + 1
    assert state.validators[index].pubkey == deposit.pubkey
    assert state.validators[index].exit_epoch == spec.FAR_FUTURE_EPOCH
    assert spec.is_registered_validator(state, index)
    assert state.balances[index] == deposit.amount
