from eth_consensus_specs.test.context import (
    always_bls,
    spec_test,
    with_config_overrides,
    with_matching_spec_config,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.attester_slashings import get_valid_attester_slashing
from eth_consensus_specs.test.helpers.constants import (
    FULU,
    GLOAS,
    MINIMAL,
)
from eth_consensus_specs.test.helpers.fork_transition import do_fork, transition_until_fork


@with_phases(phases=[FULU], other_phases=[GLOAS])
@spec_test
@with_config_overrides({"GLOAS_FORK_EPOCH": 1})
@with_state
@with_matching_spec_config(emitted_fork=GLOAS)
@with_presets([MINIMAL], reason="too slow")
@always_bls
def test_on_attester_slashing_with_pre_fork_justified_state(spec, phases, state):
    post_spec = phases[GLOAS]
    anchor_block = spec.BeaconBlock(state_root=state.hash_tree_root())
    store = post_spec.get_forkchoice_store(state, anchor_block)

    transition_until_fork(spec, state, 1)
    state, _ = do_fork(state, spec, post_spec, 1, with_block=False)
    store.time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    # pyspec `process_slots` does not apply the fork upgrade, so store the advanced state directly
    checkpoint = post_spec.Checkpoint(epoch=1, root=store.justified_checkpoint.root)
    store.checkpoint_states[checkpoint] = state.copy()

    attester_slashing = get_valid_attester_slashing(post_spec, state, signed_1=True, signed_2=True)

    post_spec.on_attester_slashing(store, attester_slashing)
    for index in attester_slashing.attestation_1.attesting_indices:
        assert index in store.equivocating_indices
