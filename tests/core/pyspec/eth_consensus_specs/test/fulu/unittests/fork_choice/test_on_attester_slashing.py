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
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.fork_choice import add_block, get_current_head_state
from eth_consensus_specs.test.helpers.fork_transition import do_fork, transition_until_fork
from eth_consensus_specs.test.helpers.gossip import get_seen, run_validate_gossip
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
    spec.on_attester_slashing(store, slashing, head_state)
    assert store.equivocating_indices == set(slashing.attestation_1.attesting_indices)


@with_phases([FULU], other_phases=[GLOAS])
@spec_test
@with_config_overrides({"GLOAS_FORK_EPOCH": 1})
@with_state
@with_matching_spec_config()
@with_presets([MINIMAL], reason="cross-fork BLS integration")
@always_bls
def test_wire_advances_pre_fork_head_through_missed_epochs(spec, phases, state):
    anchor = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = spec.get_forkchoice_store(state, anchor)
    head_state = state.copy()
    current_state = state.copy()
    transition_until_fork(spec, current_state, 1)
    post_spec = phases[GLOAS]
    current_state, _ = do_fork(current_state, spec, post_spec, 1, with_block=False)
    _tick_after_empty_epochs(post_spec, store, current_state, 6)
    slashing = _signed_slashing(post_spec, current_state, target_epoch=6)

    # Neither the raw head nor an omitted context may silently stand in for the clock state.
    _assert_wire_rejected(post_spec, store, slashing)
    _assert_wire_rejected(post_spec, store, slashing, head_state)
    seen = get_seen(post_spec)
    expect_assertion_error(
        lambda: post_spec.validate_attester_slashing_gossip(seen, store, slashing, head_state)
    )
    assert not seen.attester_slashing_indices

    # The same new target signed under the stale head's Fulu domain is invalid.
    stale_domain_slashing = slashing.copy()
    _sign_slashing(post_spec, head_state, stale_domain_slashing)
    _assert_wire_rejected(post_spec, store, stale_domain_slashing, current_state)
    _assert_gossip_rejected(post_spec, store, stale_domain_slashing, current_state)

    _assert_current_context_accepts(post_spec, store, slashing, current_state)
    assert spec.get_head(store).root == anchor.hash_tree_root()
    assert store.block_states[anchor.hash_tree_root()] == head_state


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
    expect_assertion_error(lambda: fulu_spec.on_attester_slashing(store, slashing, head_state))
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


def _sign_slashing(spec, state, slashing):
    for attestation in (slashing.attestation_1, slashing.attestation_2):
        sign_indexed_attestation(spec, state, attestation)


def _signed_slashing(spec, state, target_epoch, indices_1=None, indices_2=None):
    if indices_1 is None:
        indices_1 = [0]
    if indices_2 is None:
        indices_2 = indices_1
    attestation = spec.IndexedAttestation(
        attesting_indices=spec.AttestingIndices(data=indices_1),
        data=spec.AttestationData(
            slot=spec.compute_start_slot_at_epoch(spec.Epoch(target_epoch)),
            target=spec.Checkpoint(epoch=target_epoch),
        ),
    )
    slashing = spec.AttesterSlashing(attestation_1=attestation, attestation_2=attestation.copy())
    slashing.attestation_2.attesting_indices = spec.AttestingIndices(data=indices_2)
    slashing.attestation_2.data.target.root = b"\x01" * 32
    _sign_slashing(spec, state, slashing)
    return slashing


def _tick_after_empty_epochs(spec, store, state, epoch):
    slot = spec.compute_start_slot_at_epoch(spec.Epoch(epoch))
    if state.slot < slot:
        spec.process_slots(state, slot)
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, slot))
    assert state.slot == spec.get_current_slot(store)


def _assert_wire_rejected(spec, store, slashing, state=None):
    before = set(store.equivocating_indices)
    if state is None:
        expect_assertion_error(lambda: spec.on_attester_slashing(store, slashing))
    else:
        expect_assertion_error(lambda: spec.on_attester_slashing(store, slashing, state))
    assert store.equivocating_indices == before


def _assert_gossip_rejected(spec, store, slashing, state):
    seen = get_seen(spec)
    result, _ = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=slashing, state=state
    )
    assert result == "reject"
    assert not seen.attester_slashing_indices


def _assert_current_context_accepts(spec, store, slashing, state):
    seen = get_seen(spec)
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=slashing, state=state
    )
    assert result == "valid"
    assert reason is None
    indices = set(slashing.attestation_1.attesting_indices).intersection(
        slashing.attestation_2.attesting_indices
    )
    assert seen.attester_slashing_indices == indices
    spec.on_attester_slashing(store, slashing, state)
    assert indices <= store.equivocating_indices


@with_phases([FULU])
@spec_state_test
@with_presets([MINIMAL], reason="missed-epoch BLS integration")
@always_bls
def test_wire_current_context_after_many_same_fork_epochs(spec, state):
    anchor = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = spec.get_forkchoice_store(state, anchor)
    head_state = state.copy()
    # The no-gap path must not ask process_slots to advance to the same slot.
    assert get_current_head_state(spec, store) == head_state
    clock_slot = spec.compute_start_slot_at_epoch(spec.Epoch(6))
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, clock_slot))
    current_state = get_current_head_state(spec, store)
    assert current_state.fork == head_state.fork
    for target_epoch in (0, 6):
        slashing = _signed_slashing(spec, current_state, target_epoch)
        _assert_wire_rejected(spec, store, slashing)
        _assert_wire_rejected(spec, store, slashing, head_state)
        _assert_current_context_accepts(spec, store, slashing, current_state)
        bad_signature = slashing.copy()
        bad_signature.attestation_2.signature = spec.BLSSignature()
        _assert_wire_rejected(spec, store, bad_signature, current_state)
        _assert_gossip_rejected(spec, store, bad_signature, current_state)
    assert store.block_states[anchor.hash_tree_root()] == head_state


def _check_multiple_empty_fork_upgrades(spec, phases, state, co_scheduled):
    anchor = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = spec.get_forkchoice_store(state, anchor)
    head_state = state.copy()
    current_state = state.copy()
    fulu_spec, post_spec = phases[FULU], phases[GLOAS]
    transition_until_fork(spec, current_state, 1)
    current_state, _ = do_fork(current_state, spec, fulu_spec, 1, with_block=False)
    if co_scheduled:
        # Process the boundary slot once, then apply both real upgrades at that slot.
        current_state = post_spec.upgrade_to_gloas(current_state)
        fork_epoch = 1
    else:
        transition_until_fork(fulu_spec, current_state, 3)
        current_state, _ = do_fork(current_state, fulu_spec, post_spec, 3, with_block=False)
        fork_epoch = 3
    _tick_after_empty_epochs(post_spec, store, current_state, 6)
    assert current_state.fork.previous_version == post_spec.config.FULU_FORK_VERSION
    assert current_state.fork.current_version == post_spec.config.GLOAS_FORK_VERSION
    assert current_state.fork.epoch == fork_epoch

    # Even a target older than Fulu uses this context's immediate predecessor,
    # not an arbitrary historical fork-version lookup. Future targets use current.
    for target_epoch in sorted({0, fork_epoch - 1, fork_epoch, 7}):
        expected_version = (
            post_spec.config.FULU_FORK_VERSION
            if target_epoch < fork_epoch
            else post_spec.config.GLOAS_FORK_VERSION
        )
        assert post_spec.get_domain(
            current_state, post_spec.DOMAIN_BEACON_ATTESTER, post_spec.Epoch(target_epoch)
        ) == post_spec.compute_domain(
            post_spec.DOMAIN_BEACON_ATTESTER,
            expected_version,
            current_state.genesis_validators_root,
        )
        slashing = _signed_slashing(post_spec, current_state, target_epoch)
        stale_domain_slashing = slashing.copy()
        _sign_slashing(spec, head_state, stale_domain_slashing)
        _assert_wire_rejected(post_spec, store, stale_domain_slashing, current_state)
        _assert_gossip_rejected(post_spec, store, stale_domain_slashing, current_state)
        _assert_current_context_accepts(post_spec, store, slashing, current_state)
    assert spec.get_head(store).root == anchor.hash_tree_root()
    assert store.block_states[anchor.hash_tree_root()] == head_state


@with_phases([ELECTRA], other_phases=[FULU, GLOAS])
@spec_test
@with_config_overrides({"FULU_FORK_EPOCH": 1, "GLOAS_FORK_EPOCH": 3})
@with_state
@with_matching_spec_config()
@with_presets([MINIMAL], reason="multiple empty-epoch fork upgrades")
@always_bls
def test_wire_current_context_after_two_missed_fork_upgrades(spec, phases, state):
    _check_multiple_empty_fork_upgrades(spec, phases, state, co_scheduled=False)


@with_phases([ELECTRA], other_phases=[FULU, GLOAS])
@spec_test
@with_config_overrides({"FULU_FORK_EPOCH": 1, "GLOAS_FORK_EPOCH": 1})
@with_state
@with_matching_spec_config()
@with_presets([MINIMAL], reason="co-scheduled empty-epoch fork upgrades")
@always_bls
def test_wire_current_context_after_co_scheduled_fork_upgrades(spec, phases, state):
    _check_multiple_empty_fork_upgrades(spec, phases, state, co_scheduled=True)


@with_phases([FULU])
@spec_state_test
@with_presets([MINIMAL], reason="pending-deposit registry BLS integration")
@always_bls
def test_wire_current_registry_after_empty_epoch_pending_deposit(spec, state):
    new_index = len(state.validators)
    state.pending_deposits.append(
        prepare_pending_deposit(spec, new_index, spec.MIN_ACTIVATION_BALANCE, signed=True)
    )
    anchor = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = spec.get_forkchoice_store(state, anchor)
    head_state = state.copy()
    clock_slot = spec.compute_start_slot_at_epoch(spec.Epoch(6))
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, clock_slot))
    current_state = get_current_head_state(spec, store)
    assert len(current_state.validators) == new_index + 1
    assert not current_state.pending_deposits
    assert len(head_state.validators) == new_index
    assert current_state.validators[new_index].pubkey == head_state.pending_deposits[0].pubkey
    assert spec.is_slashable_validator(
        current_state.validators[0], spec.get_current_epoch(current_state)
    )
    # The appended signer need not be active or in the intersection for the
    # aggregate signature to require the clock-advanced validator registry.
    slashing = _signed_slashing(spec, current_state, 6, [0, new_index], [0])
    _assert_wire_rejected(spec, store, slashing, head_state)
    _assert_current_context_accepts(spec, store, slashing, current_state)
    assert store.equivocating_indices == {0}
    assert store.block_states[anchor.hash_tree_root()] == head_state


@with_phases([FULU])
@spec_state_test
@with_presets([MINIMAL], reason="current-epoch gossip slashability")
@always_bls
def test_gossip_slashability_uses_clock_epoch_after_empty_epochs(spec, state):
    state.validators[0].exit_epoch = spec.Epoch(1)
    state.validators[0].withdrawable_epoch = spec.Epoch(2)
    anchor = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = spec.get_forkchoice_store(state, anchor)
    head_state = state.copy()
    slashing = _signed_slashing(spec, head_state, 0)
    result, _ = run_validate_gossip(
        spec, seen=get_seen(spec), store=store, attester_slashing=slashing
    )
    assert result == "valid"
    clock_slot = spec.compute_start_slot_at_epoch(spec.Epoch(6))
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, clock_slot))
    current_state = get_current_head_state(spec, store)
    assert spec.is_slashable_validator(head_state.validators[0], spec.get_current_epoch(head_state))
    assert not spec.is_slashable_validator(
        current_state.validators[0], spec.get_current_epoch(current_state)
    )
    seen = get_seen(spec)
    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=slashing, state=current_state
    )
    assert result == "reject"
    assert reason == "no slashable validators in intersection"
    assert not seen.attester_slashing_indices
    # Fork choice does not impose gossip's slashable-validator predicate.
    spec.on_attester_slashing(store, slashing, current_state)
    assert store.equivocating_indices == {0}
    assert store.block_states[anchor.hash_tree_root()] == head_state
