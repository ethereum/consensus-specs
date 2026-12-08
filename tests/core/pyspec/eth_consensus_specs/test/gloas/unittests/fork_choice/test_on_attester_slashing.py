from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    spec_test,
    with_config_overrides,
    with_matching_spec_config,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import (
    FULU,
    GLOAS,
    MINIMAL,
)
from eth_consensus_specs.test.helpers.fork_transition import do_fork, transition_until_fork
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.utils import bls


def _signed_indexed_attestation(
    spec, genesis_validators_root, indices, source_epoch, target_epoch, fork_version, root
):
    data = spec.AttestationData(
        slot=spec.compute_start_slot_at_epoch(target_epoch),
        index=0,
        beacon_block_root=root,
        source=spec.Checkpoint(epoch=source_epoch),
        target=spec.Checkpoint(epoch=target_epoch, root=root),
    )
    domain = spec.compute_domain(spec.DOMAIN_BEACON_ATTESTER, fork_version, genesis_validators_root)
    signing_root = spec.compute_signing_root(data, domain)
    return spec.IndexedAttestation(
        attesting_indices=spec.AttestingIndices(data=indices),
        data=data,
        signature=bls.Aggregate([bls.Sign(privkeys[index], signing_root) for index in indices]),
    )


def _run_on_attester_slashing(spec, store, post_state, attester_slashing, indices, valid, case):
    if not valid:
        expect_assertion_error(lambda: spec.on_attester_slashing(store, attester_slashing))
        expect_assertion_error(
            lambda: spec.process_attester_slashing(post_state.copy(), attester_slashing)
        )
        assert not set(indices) & store.equivocating_indices, f"case {case}"
        return

    spec.on_attester_slashing(store, attester_slashing)
    assert set(indices) <= store.equivocating_indices, f"case {case}"
    # The same slashing is valid on chain after the fork
    spec.process_attester_slashing(post_state.copy(), attester_slashing)


@with_phases(phases=[FULU], other_phases=[GLOAS])
@spec_test
@with_config_overrides({"GLOAS_FORK_EPOCH": 3})
@with_state
@with_matching_spec_config(emitted_fork=GLOAS)
@with_presets([MINIMAL], reason="too slow")
@always_bls
def test_on_attester_slashing_with_pre_fork_justified_state(spec, phases, state):
    post_spec = phases[GLOAS]
    fork_epoch = post_spec.config.GLOAS_FORK_EPOCH
    pre_fork_version = spec.config.FULU_FORK_VERSION
    post_fork_version = post_spec.config.GLOAS_FORK_VERSION

    # Fork choice right after the fork, while the justified checkpoint is still the pre-fork anchor
    store = post_spec.get_forkchoice_store(
        state, spec.BeaconBlock(state_root=state.hash_tree_root())
    )
    justified_state = store.block_states[store.justified_checkpoint.root]
    assert justified_state.fork.current_version == pre_fork_version

    post_state = state.copy()
    transition_until_fork(spec, post_state, fork_epoch)
    post_state, _ = do_fork(post_state, spec, post_spec, fork_epoch, with_block=False)

    cases = [
        # Double vote for a post-fork target, signed with the post-fork version
        ((0, fork_epoch, post_fork_version), (0, fork_epoch, post_fork_version), True),
        # Double vote for a post-fork target, signed with the pre-fork version
        ((0, fork_epoch, pre_fork_version), (0, fork_epoch, pre_fork_version), False),
        # Double vote for a pre-fork target, signed with the pre-fork version
        ((0, fork_epoch - 1, pre_fork_version), (0, fork_epoch - 1, pre_fork_version), True),
        # Surround vote across the fork, each attestation signed with its target's version
        ((0, fork_epoch, post_fork_version), (1, fork_epoch - 1, pre_fork_version), True),
    ]
    for i, (vote_1, vote_2, valid) in enumerate(cases):
        indices = [2 * i, 2 * i + 1]
        attester_slashing = post_spec.AttesterSlashing(
            attestation_1=_signed_indexed_attestation(
                post_spec,
                state.genesis_validators_root,
                indices,
                *vote_1,
                post_spec.Root(b"\x01" * 32),
            ),
            attestation_2=_signed_indexed_attestation(
                post_spec,
                state.genesis_validators_root,
                indices,
                *vote_2,
                post_spec.Root(b"\x02" * 32),
            ),
        )
        _run_on_attester_slashing(
            post_spec, store, post_state, attester_slashing, indices, valid, case=i
        )
