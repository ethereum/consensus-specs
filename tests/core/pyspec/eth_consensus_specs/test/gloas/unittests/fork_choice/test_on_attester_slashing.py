from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    spec_configured_state_test,
    spec_test,
    with_config_overrides,
    with_matching_spec_config,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import sign_indexed_attestation
from eth_consensus_specs.test.helpers.attester_slashings import (
    upgrade_attester_slashing_to_new_spec,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import ELECTRA, FULU, GLOAS, MINIMAL
from eth_consensus_specs.test.helpers.fork_choice import run_on_attester_slashing
from eth_consensus_specs.test.helpers.fork_transition import do_fork, transition_until_fork
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


def _get_store(spec, state, context_epoch):
    anchor_block = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = spec.get_forkchoice_store(state, anchor_block)
    slot = spec.compute_start_slot_at_epoch(context_epoch)
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, slot))
    return store


def _get_signed_slashing(spec, state, target_epoch):
    attestation = spec.IndexedAttestation(
        attesting_indices=[0],
        data=spec.AttestationData(
            slot=spec.compute_start_slot_at_epoch(target_epoch),
            target=spec.Checkpoint(epoch=target_epoch),
        ),
    )
    slashing = spec.AttesterSlashing(attestation_1=attestation, attestation_2=attestation.copy())
    slashing.attestation_2.data.target.root = b"\x01" * 32
    for attestation in (slashing.attestation_1, slashing.attestation_2):
        sign_indexed_attestation(spec, state, attestation)
    return slashing


@with_phases([GLOAS])
@spec_configured_state_test({"FULU_FORK_EPOCH": 2, "GLOAS_FORK_EPOCH": 4}, activate_at_genesis=True)
@always_bls
def test_old_target_uses_context_predecessor(spec, state):
    state.fork = spec.compute_fork(spec.Epoch(4))
    slashing = _get_signed_slashing(spec, state, target_epoch=1)
    # Gloas block validity uses Fulu, not the Electra version scheduled at the target.
    spec.process_attester_slashing(state.copy(), slashing)
    store = _get_store(spec, state, context_epoch=4)
    run_on_attester_slashing(spec, store, slashing)
    assert store.equivocating_indices == {0}

    stale_state = state.copy()
    stale_state.fork = spec.compute_fork(spec.Epoch(1))
    stale_slashing = _get_signed_slashing(spec, stale_state, target_epoch=1)
    expect_assertion_error(lambda: spec.process_attester_slashing(state.copy(), stale_slashing))
    store = _get_store(spec, state, context_epoch=4)
    run_on_attester_slashing(spec, store, stale_slashing, valid=False)
    assert not store.equivocating_indices


@with_phases([ELECTRA], other_phases=[FULU, GLOAS])
@spec_test
@with_config_overrides({"FULU_FORK_EPOCH": 2, "GLOAS_FORK_EPOCH": 4})
@with_state
@with_matching_spec_config()
@with_presets([MINIMAL], reason="cross-fork BLS integration")
@always_bls
def test_historical_block_uses_inclusion_context(spec, phases, state):
    fulu_spec = phases[FULU]
    gloas_spec = phases[GLOAS]
    transition_until_fork(spec, state, 2)
    state, anchor_block = do_fork(state, spec, fulu_spec, 2)
    assert state.slot == fulu_spec.compute_start_slot_at_epoch(fulu_spec.Epoch(2))
    assert state.fork == fulu_spec.compute_fork(fulu_spec.Epoch(2))
    store = fulu_spec.get_forkchoice_store(state, anchor_block.message)

    # Construct and import an actual Fulu block, not a Gloas block with altered metadata.
    slashing = _get_signed_slashing(fulu_spec, state, target_epoch=1)
    block = build_empty_block_for_next_slot(fulu_spec, state)
    block.body.attester_slashings = [slashing]
    signed_block = state_transition_and_sign_block(fulu_spec, state, block)
    clock_slot = gloas_spec.compute_start_slot_at_epoch(gloas_spec.Epoch(4))
    fulu_spec.on_tick(store, fulu_spec.compute_time_at_slot_ms(store.genesis_time_ms, clock_slot))
    fulu_spec.on_block(store, signed_block)
    block_root = signed_block.message.hash_tree_root()
    assert store.block_states[block_root].validators[0].slashed
    assert gloas_spec.get_current_store_epoch(store) == 4
    assert not store.equivocating_indices

    # Gloas has a different indexed-attestation type, but conversion preserves signatures.
    slashing = upgrade_attester_slashing_to_new_spec(fulu_spec, gloas_spec, slashing)
    run_on_attester_slashing(gloas_spec, store, slashing, valid=False)
    assert not store.equivocating_indices
    run_on_attester_slashing(gloas_spec, store, slashing, block_slot=signed_block.message.slot)
    assert store.equivocating_indices == {0}


@with_phases([GLOAS])
@spec_configured_state_test({"FULU_FORK_EPOCH": 2, "GLOAS_FORK_EPOCH": 4}, activate_at_genesis=True)
@always_bls
def test_future_target_uses_context_current_version(spec, state):
    state.fork = spec.compute_fork(spec.Epoch(2))
    store = _get_store(spec, state, context_epoch=2)
    slashing = _get_signed_slashing(spec, state, target_epoch=4)
    run_on_attester_slashing(spec, store, slashing)
    assert store.equivocating_indices == {0}

    future_state = state.copy()
    future_state.fork = spec.compute_fork(spec.Epoch(4))
    future_slashing = _get_signed_slashing(spec, future_state, target_epoch=4)
    store = _get_store(spec, state, context_epoch=2)
    run_on_attester_slashing(spec, store, future_slashing, valid=False)
    assert not store.equivocating_indices


@with_phases([GLOAS])
@spec_configured_state_test({"GLOAS_FORK_EPOCH": 4}, activate_at_genesis=True)
@always_bls
def test_invalid_second_signature_does_not_mark_equivocators(spec, state):
    state.fork = spec.compute_fork(spec.Epoch(4))
    slashing = _get_signed_slashing(spec, state, target_epoch=4)
    slashing.attestation_2.signature = spec.BLSSignature()
    store = _get_store(spec, state, context_epoch=4)
    run_on_attester_slashing(spec, store, slashing, valid=False)
    assert not store.equivocating_indices
