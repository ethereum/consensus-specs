from collections.abc import Sequence

from ssz.uint import Uint64

from eth_consensus_specs.test.context import expect_assertion_error
from eth_consensus_specs.test.helpers.block import (
    apply_empty_block,
    sign_block,
    transition_unsigned_block,
)
from eth_consensus_specs.test.helpers.forks import is_post_altair, is_post_pq
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.voluntary_exits import get_unslashed_exited_validators
from eth_consensus_specs.utils import bls
from eth_consensus_specs.utils.ssz.bytes import Bytes32


def set_slot_without_processing(spec, state, slot):
    """
    Move ``state`` to ``slot`` without slot or epoch processing. From PQ
    onwards it keeps the attesting set: the state holds the set it held for
    its epoch for the previous, current and next epochs of the new one.
    """
    if not is_post_pq(spec):
        state.slot = slot
        return
    attesting_set = spec.get_attesting_set(state, spec.get_current_epoch(state))
    state.slot = slot
    epoch = spec.get_current_epoch(state)
    for held_epoch in (epoch - 1, epoch, epoch + 1):
        state.attesting_sets[held_epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
            epoch=held_epoch,
            core=attesting_set.core,
            orbit=attesting_set.orbit,
            orbit_candidate_count=attesting_set.orbit_candidate_count,
        )


def advance_past_shard_committee_period(spec, state):
    """
    Move ``state`` ``SHARD_COMMITTEE_PERIOD`` epochs ahead without epoch
    processing, as tests of exits do.
    """
    set_slot_without_processing(
        spec,
        state,
        state.slot + spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH,
    )


def get_balance(spec, state, index):
    return state.balances[index]


def next_slot(spec, state):
    """
    Transition to the next slot.
    """
    spec.process_slots(state, state.slot + 1)


def next_slots(spec, state, slots):
    """
    Transition given slots forward.
    """
    if slots > 0:
        spec.process_slots(state, state.slot + slots)


def transition_to(spec, state, slot):
    """
    Transition to ``slot``.
    """
    assert state.slot <= slot
    for _ in range(slot - state.slot):
        next_slot(spec, state)
    assert state.slot == slot


def transition_to_slot_via_block(spec, state, slot):
    """
    Transition to ``slot`` via an empty block transition
    """
    assert state.slot < slot
    apply_empty_block(spec, state, slot)
    assert state.slot == slot


def next_epoch(spec, state):
    """
    Transition to the start slot of the next epoch
    """
    slot = state.slot + spec.SLOTS_PER_EPOCH - (state.slot % spec.SLOTS_PER_EPOCH)
    if slot > state.slot:
        spec.process_slots(state, slot)


def next_epoch_with_full_participation(spec, state):
    """
    Transition to the start slot of the next epoch with full participation
    """
    set_full_participation(spec, state)
    next_epoch(spec, state)


def next_epoch_via_block(spec, state, insert_state_root=False):
    """
    Transition to the start slot of the next epoch via a full block transition
    """
    block = apply_empty_block(
        spec, state, state.slot + spec.SLOTS_PER_EPOCH - state.slot % spec.SLOTS_PER_EPOCH
    )
    if insert_state_root:
        block.state_root = state.hash_tree_root()
    return block


def next_epoch_via_signed_block(spec, state):
    block = next_epoch_via_block(spec, state, insert_state_root=True)
    return sign_block(spec, state, block)


def get_state_root(spec, state, slot) -> bytes:
    """
    Return the state root at a recent ``slot``.
    """
    assert slot < state.slot <= slot + spec.SLOTS_PER_HISTORICAL_ROOT
    return state.state_roots[slot % spec.SLOTS_PER_HISTORICAL_ROOT]


def state_transition_and_sign_block(spec, state, block, expect_fail=False):
    """
    State transition via the provided ``block``
    then package the block with the correct state root and signature.
    """
    if expect_fail:
        expect_assertion_error(lambda: transition_unsigned_block(spec, state, block))
    else:
        transition_unsigned_block(spec, state, block)
    block.state_root = state.hash_tree_root()
    return sign_block(spec, state, block)


#
# WARNING: The following functions can only be used post-altair due to the manipulation of participation flags directly
#


def _set_full_participation(spec, state, current=True, previous=True):
    assert is_post_altair(spec)

    full_flags = spec.ParticipationFlags(0)
    for flag_index in range(len(spec.PARTICIPATION_FLAG_WEIGHTS)):
        full_flags = spec.add_flag(full_flags, flag_index)

    for index in range(len(state.validators)):
        if current:
            state.current_epoch_participation[index] = full_flags.copy()
        if previous:
            state.previous_epoch_participation[index] = full_flags.copy()


def set_full_participation(spec, state, rng=None):
    _set_full_participation(spec, state)


def set_full_participation_previous_epoch(spec, state, rng=None):
    _set_full_participation(spec, state, current=False, previous=True)


def _set_empty_participation(spec, state, current=True, previous=True):
    assert is_post_altair(spec)

    for index in range(len(state.validators)):
        if current:
            state.current_epoch_participation[index] = spec.ParticipationFlags(0)
        if previous:
            state.previous_epoch_participation[index] = spec.ParticipationFlags(0)


def set_empty_participation(spec, state, rng=None):
    _set_empty_participation(spec, state)


def ensure_state_has_validators_across_lifecycle(spec, state):
    """
    Scan the validator registry to ensure there is at least 1 validator
    for each of the following lifecycle states:
        1. Pending / deposited
        2. Active
        3. Exited (but not slashed)
        4. Slashed
    """
    has_pending = any(filter(spec.is_eligible_for_activation_queue, state.validators))

    current_epoch = spec.get_current_epoch(state)
    has_active = any(filter(lambda v: spec.is_active_validator(v, current_epoch), state.validators))

    has_exited = any(get_unslashed_exited_validators(spec, state))

    has_slashed = any(filter(lambda v: v.slashed, state.validators))

    return has_pending and has_active and has_exited and has_slashed


def has_active_balance_differential(spec, state):
    """
    Ensure there is a difference between the total balance of
    all _active_ validators and _all_ validators.
    """
    active_balance = spec.get_total_active_balance(state)
    total_balance = spec.get_total_balance(state, set(range(len(state.validators))))
    return (
        active_balance // spec.EFFECTIVE_BALANCE_INCREMENT
        != total_balance // spec.EFFECTIVE_BALANCE_INCREMENT
    )


def get_validator_index_by_pubkey(state, pubkey):
    index = next(
        (i for i, validator in enumerate(state.validators) if validator.pubkey == pubkey), None
    )
    return index


def set_negated_key(spec, state, validator_index, other_index):
    """
    Give ``validator_index`` the negation of the key of ``other_index``, so that
    their public keys add up to the point at infinity, including in the sync
    committees, and return its private key.
    """
    privkey = bls.CURVE_ORDER - privkeys[other_index]
    pubkey = bls.SkToPk(privkey)
    if is_post_altair(spec):
        for sync_committee in [state.current_sync_committee, state.next_sync_committee]:
            for position in range(len(sync_committee.pubkeys)):
                if sync_committee.pubkeys[position] == state.validators[validator_index].pubkey:
                    sync_committee.pubkeys[position] = pubkey
            sync_committee.aggregate_pubkey = bls.AggregatePKs(sync_committee.pubkeys)
    state.validators[validator_index].pubkey = pubkey
    return privkey


def advance_finality_to(spec, state, epoch):
    while state.finalized_checkpoint.epoch < epoch:
        next_epoch_with_full_participation(spec, state)


def simulate_lookahead(spec, state):
    """
    Simulate the lookahead by advancing the state forward with empty slots and
    calling `get_beacon_proposer_index`.
    """
    lookahead = []
    simulation_state = state.copy()
    for _ in range(spec.SLOTS_PER_EPOCH * spec.Uint64(spec.MIN_SEED_LOOKAHEAD + 1)):
        proposer_index = spec.get_beacon_proposer_index(simulation_state)
        lookahead.append(proposer_index)
        next_slot(spec, simulation_state)
    return lookahead


def cause_effective_balance_decrease_below_threshold(
    spec, state, validator_index: Uint64, threshold: Uint64
) -> None:
    """
    Cause an effective balance decrease change for the validator at
    `validator_index` below a threshold
    """
    HYSTERESIS_INCREMENT = Uint64(spec.EFFECTIVE_BALANCE_INCREMENT // spec.HYSTERESIS_QUOTIENT)
    DOWNWARD_THRESHOLD = HYSTERESIS_INCREMENT * spec.HYSTERESIS_DOWNWARD_MULTIPLIER
    state.balances[validator_index] = (
        min(threshold, state.validators[validator_index].effective_balance - DOWNWARD_THRESHOLD) - 1
    )


def simulate_lookahead_with_thresholds(spec, state) -> Sequence[tuple[Uint64, Uint64]]:
    """
    Simulate the lookahead by advancing the state forward with empty slots and
    calling `get_beacon_proposer_index`. Returns along, the lookaheads.
    """
    lookahead = []
    simulation_state = state.copy()
    for _ in range(spec.SLOTS_PER_EPOCH * spec.Uint64(spec.MIN_SEED_LOOKAHEAD + 1)):
        proposer_index = get_beacon_proposer_index_and_threshold(spec, simulation_state)
        lookahead.append(proposer_index)
        next_slot(spec, simulation_state)
    return lookahead


def get_beacon_proposer_index_and_threshold(spec, state) -> tuple[Uint64, Uint64]:
    """
    Return the beacon proposer index at the current slot,
    along with the threshold for that index.
    """
    epoch = spec.get_current_epoch(state)
    seed = spec.sha256(
        spec.get_seed(state, epoch, spec.DOMAIN_BEACON_PROPOSER) + spec.uint_to_bytes(state.slot)
    )
    indices = spec.get_active_validator_indices(state, epoch)
    return electra_compute_proposer_index_and_threshold(spec, state, indices, seed)


def electra_compute_proposer_index_and_threshold(
    spec, state, indices: Sequence[Uint64], seed: Bytes32
) -> tuple[Uint64, Uint64]:
    """
    Return from ``indices`` a random index sampled by effective balance,
    along with the threshold for that index.
    """
    assert len(indices) > 0
    MAX_RANDOM_VALUE = 2**16 - 1  # [Modified in Electra]
    i = Uint64(0)
    total = Uint64(len(indices))
    while True:
        candidate_index = indices[spec.compute_shuffled_index(i % total, total, seed)]
        # [Modified in Electra]
        random_bytes = spec.sha256(seed + spec.uint_to_bytes(i // 16))
        offset = i % 16 * 2
        random_value = spec.bytes_to_uint64(random_bytes[offset : offset + 2])
        effective_balance = state.validators[candidate_index].effective_balance
        # The selection threshold, which PQ raises
        max_effective_balance = (
            spec.MAX_EFFECTIVE_BALANCE_PQ
            if is_post_pq(spec)
            else spec.MAX_EFFECTIVE_BALANCE_ELECTRA
        )
        # [Modified in Electra:EIP7251]
        if effective_balance * MAX_RANDOM_VALUE >= max_effective_balance * random_value:
            return candidate_index, (max_effective_balance * random_value) // MAX_RANDOM_VALUE
        i += 1
