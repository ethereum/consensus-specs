from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    spec_state_test,
    spec_test,
    with_config_overrides,
    with_matching_spec_config,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import sign_indexed_attestation
from eth_consensus_specs.test.helpers.attester_slashings import get_valid_attester_slashing
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import ELECTRA, FULU, GLOAS, MINIMAL
from eth_consensus_specs.test.helpers.fork_choice import add_block
from eth_consensus_specs.test.helpers.fork_transition import do_fork, transition_until_fork
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


def _add_post_fork_head(spec, post_spec, store, state, fork_epoch):
    transition_until_fork(spec, state, fork_epoch)
    post_state, post_block = do_fork(state, spec, post_spec, fork_epoch)
    # Seed a real fork-transition block/post-state. Per-fork pyspec on_block
    # does not dispatch upgrades; this tests the shared handler, not that integration.
    root = post_block.message.hash_tree_root()
    store.blocks[root] = post_block.message
    store.block_states[root] = post_state.copy()
    store.unrealized_justifications[root] = store.justified_checkpoint
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, post_state.slot))
    assert spec.get_head(store).root == root
    return post_state


@with_phases([FULU], other_phases=[GLOAS])
@spec_test
@with_config_overrides({"GLOAS_FORK_EPOCH": 1})
@with_state
@with_matching_spec_config()
@with_presets([MINIMAL], reason="cross-fork BLS integration")
@always_bls
def test_wire_uses_post_fork_head_not_justified_state(spec, phases, state):
    anchor = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = spec.get_forkchoice_store(state, anchor)
    head_state = _add_post_fork_head(spec, phases[GLOAS], store, state, 1)
    slashing = get_valid_attester_slashing(phases[GLOAS], head_state, signed_1=True, signed_2=True)
    justified_state = store.block_states[store.justified_checkpoint.root]
    assert justified_state.fork.current_version == spec.config.FULU_FORK_VERSION
    assert not spec.is_valid_indexed_attestation(justified_state, slashing.attestation_1)
    spec.on_attester_slashing(store, slashing)
    assert store.equivocating_indices == set(slashing.attestation_1.attesting_indices)


@with_phases([FULU], other_phases=[GLOAS])
@spec_test
@with_config_overrides({"GLOAS_FORK_EPOCH": 1})
@with_state
@with_matching_spec_config()
@with_presets([MINIMAL], reason="cross-fork BLS integration")
@always_bls
def test_wire_retains_pre_fork_head_context(spec, phases, state):
    anchor = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = spec.get_forkchoice_store(state, anchor)
    transition_until_fork(spec, state, 1)
    post_spec = phases[GLOAS]
    post_state, _ = do_fork(state, spec, post_spec, 1)
    slashing = get_valid_attester_slashing(post_spec, post_state, signed_1=True, signed_2=True)
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, post_state.slot))
    expect_assertion_error(lambda: spec.on_attester_slashing(store, slashing))
    assert not store.equivocating_indices


@with_phases([ELECTRA], other_phases=[FULU, GLOAS])
@spec_test
@with_config_overrides({"FULU_FORK_EPOCH": 2, "GLOAS_FORK_EPOCH": 4})
@with_state
@with_matching_spec_config()
@with_presets([MINIMAL], reason="cross-fork BLS integration")
@always_bls
def test_historical_block_slashing_keeps_inclusion_context(spec, phases, state):
    anchor = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = spec.get_forkchoice_store(state, anchor)
    fulu_spec = phases[FULU]
    pre_state = _add_post_fork_head(spec, fulu_spec, store, state, 2)
    attestation = fulu_spec.IndexedAttestation(
        attesting_indices=fulu_spec.AttestingIndices(data=[0]),
        data=fulu_spec.AttestationData(
            slot=fulu_spec.compute_start_slot_at_epoch(fulu_spec.Epoch(1)),
            target=fulu_spec.Checkpoint(epoch=1),
        ),
    )
    slashing = fulu_spec.AttesterSlashing(
        attestation_1=attestation, attestation_2=attestation.copy()
    )
    slashing.attestation_2.data.target.root = b"\x01" * 32
    for attestation in (slashing.attestation_1, slashing.attestation_2):
        sign_indexed_attestation(fulu_spec, pre_state, attestation)
    block = build_empty_block_for_next_slot(fulu_spec, pre_state)
    block.body.attester_slashings = type(block.body.attester_slashings)(data=[slashing])
    signed_block = state_transition_and_sign_block(fulu_spec, pre_state, block)
    clock_slot = fulu_spec.compute_start_slot_at_epoch(fulu_spec.Epoch(4))
    fulu_spec.on_tick(store, fulu_spec.compute_time_at_slot_ms(store.genesis_time_ms, clock_slot))
    # Actual signed Fulu block import at the Gloas clock, including helper dispatch.
    list(add_block(fulu_spec, store, signed_block, []))
    assert store.block_states[signed_block.message.hash_tree_root()].validators[0].slashed
    assert store.equivocating_indices == {0}
    head_state = _add_post_fork_head(fulu_spec, phases[GLOAS], store, pre_state, 4)
    assert not fulu_spec.is_valid_indexed_attestation(head_state, slashing.attestation_1)
    store.equivocating_indices.clear()
    expect_assertion_error(lambda: fulu_spec.on_attester_slashing(store, slashing))
    fulu_spec.on_attester_slashing(store, slashing, is_from_block=True)
    assert store.equivocating_indices == {0}


@with_phases([FULU])
@spec_state_test
@always_bls
def test_block_origin_still_requires_slashable_data(spec, state):
    anchor = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = spec.get_forkchoice_store(state, anchor)
    slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    slashing.attestation_2.data = slashing.attestation_1.data.copy()
    expect_assertion_error(lambda: spec.on_attester_slashing(store, slashing, is_from_block=True))
    assert not store.equivocating_indices
