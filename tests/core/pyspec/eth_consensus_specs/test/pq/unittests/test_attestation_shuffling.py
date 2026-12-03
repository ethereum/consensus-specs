from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    to_single_attestation,
)
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store
from eth_consensus_specs.test.helpers.gossip import get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


def _add_block(spec, store, state, slot):
    block = build_empty_block(spec, state, slot=slot)
    signed_block = state_transition_and_sign_block(spec, state, block)
    spec.on_block(store, signed_block)
    return signed_block.message.hash_tree_root()


def _build_branches(spec, state):
    """
    Build two branches from genesis that diverge before the shuffling of the
    attestation epoch is fixed, each with a block at the start of that epoch.
    Return the store, the state and block root of each branch, and the epoch.
    """
    epoch = spec.Epoch(spec.MIN_SEED_LOOKAHEAD + 1)
    epoch_start_slot = spec.compute_start_slot_at_epoch(epoch)
    store = get_genesis_forkchoice_store(spec, state)
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, epoch_start_slot + 1))

    state_a = state.copy()
    _add_block(spec, store, state_a, spec.Slot(1))
    root_a = _add_block(spec, store, state_a, epoch_start_slot)

    state_b = state.copy()
    _add_block(spec, store, state_b, spec.Slot(2))
    root_b = _add_block(spec, store, state_b, epoch_start_slot)

    assert spec.get_shuffling_dependent_root(
        store, root_a, epoch
    ) != spec.get_shuffling_dependent_root(store, root_b, epoch)
    return store, state_a, root_a, state_b, root_b


@with_phases([PQ])
@spec_state_test
def test_on_attestation_from_block_with_same_shuffling(spec, state):
    store, _, _, state_b, root_b = _build_branches(spec, state)
    attestation = get_valid_attestation(spec, state_b, slot=state_b.slot)
    assert attestation.data.target.root == root_b

    spec.on_attestation(store, attestation, block_root=root_b)

    attester = spec.get_attesting_indices(state_b, attestation).pop()
    assert store.latest_messages[attester].root == root_b


@with_phases([PQ])
@spec_state_test
def test_on_attestation_from_block_with_other_shuffling(spec, state):
    store, _, root_a, state_b, root_b = _build_branches(spec, state)
    attestation = get_valid_attestation(spec, state_b, slot=state_b.slot)
    assert attestation.data.target.root == root_b

    expect_assertion_error(lambda: spec.on_attestation(store, attestation, block_root=root_a))


@with_phases([PQ])
@spec_state_test
def test_on_attestation_from_wire_on_other_branch(spec, state):
    store, _, _, state_b, root_b = _build_branches(spec, state)
    attestation = get_valid_attestation(spec, state_b, slot=state_b.slot)

    spec.on_attestation(store, attestation)

    attester = spec.get_attesting_indices(state_b, attestation).pop()
    assert store.latest_messages[attester].root == root_b


@with_phases([PQ])
@spec_state_test
def test_gossip_attestation_on_other_branch(spec, state):
    """
    Test that gossip checks an attestation against the committees of the block
    it votes for, not those of the head.
    """
    store, state_a, root_a, state_b, root_b = _build_branches(spec, state)
    spec.on_attestation(store, get_valid_attestation(spec, state_a, slot=state_a.slot))
    assert spec.get_head(store).root == root_a

    slot = state_b.slot
    committee_index = spec.CommitteeIndex(0)
    committee_a = spec.get_beacon_committee(state_a, slot, committee_index)
    committee_b = spec.get_beacon_committee(state_b, slot, committee_index)
    attester_index = next(index for index in committee_b if index not in committee_a)
    attestation = get_valid_attestation(spec, state_b, slot=slot, index=committee_index)
    single_attestation = to_single_attestation(spec, state_b, attestation, attester_index)
    assert single_attestation.data.beacon_block_root == root_b

    committees_per_slot = spec.get_committee_count_per_slot(
        state_b, spec.get_current_epoch(state_b)
    )
    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        attestation=single_attestation,
        current_time_ms=spec.compute_time_at_slot_ms(store.genesis_time_ms, slot) + 500,
        subnet_id=spec.compute_subnet_for_attestation(committees_per_slot, slot, committee_index),
        block_payload_statuses={},
    )
    assert result == "valid", reason
