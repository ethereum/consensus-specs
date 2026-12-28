from eth_consensus_specs.test.context import always_bls, spec_test, with_phases, with_state
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_attester_slashing_with_targets,
    get_valid_attester_slashing,
)
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.constants import ALTAIR, PHASE0
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store
from eth_consensus_specs.test.helpers.fork_transition import do_fork
from eth_consensus_specs.test.helpers.gossip import (
    get_fork_boundary_specs,
    get_fork_schedule,
    get_seen,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


@with_phases([PHASE0], other_phases=[ALTAIR])
@spec_test
@with_state
@always_bls
def test_attester_slashing_phase0_to_altair(spec, phases, state):
    spec, post_spec, _ = get_fork_boundary_specs(spec, phases[ALTAIR], 2)
    schedule = get_fork_schedule(post_spec)
    assert schedule[post_spec.config.ALTAIR_FORK_VERSION] == 2
    assert post_spec.config.ALTAIR_FORK_VERSION not in get_fork_schedule(spec)
    fork_slot = spec.compute_start_slot_at_epoch(2)
    store = get_genesis_forkchoice_store(spec, state)
    block = build_empty_block(spec, state, slot=fork_slot - 1)
    signed_block = state_transition_and_sign_block(spec, state, block)
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, block.slot))
    spec.on_block(store, signed_block)
    assert store.block_states[spec.get_head(store).root] == state
    slashing = get_attester_slashing_with_targets(spec, state, (2, 2))

    # An older topic's truncated config misses the boundary; the full schedule does not.
    assert run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        attester_slashing=slashing,
        fork_schedule=get_fork_schedule(spec),
    ) == ("valid", None)
    seen = get_seen(spec)
    assert run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attester_slashing=slashing,
        fork_schedule=schedule,
    ) == ("ignore", "attester slashing targets a future fork")
    assert not seen.attester_slashing_indices
    assert not store.equivocating_indices

    # Advance only the clock. The gate must open even while the head is pre-fork.
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot))
    assert spec.get_current_store_epoch(store) == 2
    assert spec.get_current_epoch(store.block_states[spec.get_head(store).root]) == 1
    unsigned = slashing.copy()
    unsigned.attestation_1.signature = spec.BLSSignature()
    assert run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attester_slashing=unsigned,
        fork_schedule=schedule,
    ) == ("reject", "invalid indexed attestation 1")
    assert not seen.attester_slashing_indices
    assert not store.equivocating_indices

    # Perform the official upgrade and process a signed block at the fork slot.
    post_state, fork_block = do_fork(state.copy(), spec, post_spec, 2, with_block=True)
    assert post_state.slot == fork_block.message.slot == fork_slot
    assert post_state.fork.previous_version == state.fork.current_version
    assert post_state.fork.current_version == post_spec.config.ALTAIR_FORK_VERSION
    assert post_state.fork.epoch == 2
    post_store = post_spec.get_forkchoice_store(post_state, fork_block.message)
    assert not post_spec.is_valid_indexed_attestation(post_state, slashing.attestation_1)
    assert run_validate_gossip(
        post_spec,
        seen=seen,
        store=post_store,
        attester_slashing=slashing,
    ) == ("reject", "invalid indexed attestation 1")
    assert not seen.attester_slashing_indices
    assert not post_store.equivocating_indices

    valid = get_valid_attester_slashing(post_spec, post_state, signed_1=True, signed_2=True)
    assert run_validate_gossip(
        post_spec,
        seen=seen,
        store=post_store,
        attester_slashing=valid,
    ) == ("valid", None)
    assert seen.attester_slashing_indices == set(valid.attestation_1.attesting_indices)
    assert not post_store.equivocating_indices
