from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    ForkMeta,
    get_copy_of_spec,
    spec_with_config_overrides,
    with_fork_metas,
)
from eth_consensus_specs.test.gloas.block_processing.test_process_payload_attestation import (
    prepare_signed_payload_attestation,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.constants import GLOAS, HEZE
from eth_consensus_specs.test.helpers.fork_transition import do_fork
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block, transition_to


def _transition_to_last_gloas_slot_with_block(spec, state, fork_epoch):
    last_gloas_slot = spec.compute_start_slot_at_epoch(fork_epoch) - 1
    transition_to(spec, state, last_gloas_slot - 1)
    block = build_empty_block_for_next_slot(spec, state)
    state_transition_and_sign_block(spec, state, block)
    assert state.slot == last_gloas_slot


def _build_first_heze_block_with_payload_attestation(
    spec, post_spec, state, fork_epoch, domain_epoch=None
):
    """
    Upgrade the state at the fork slot and build the first Heze block with a
    payload attestation from the full PTC of the last Gloas slot. Return the
    post-fork state and the unsigned block.
    """
    last_gloas_slot = state.slot
    state, _ = do_fork(state, spec, post_spec, fork_epoch, with_block=False)
    block = build_empty_block(post_spec, state)
    payload_attestation = prepare_signed_payload_attestation(
        post_spec,
        state,
        slot=last_gloas_slot,
        beacon_block_root=block.parent_root,
        domain_epoch=domain_epoch,
    )
    block.body.payload_attestations.append(payload_attestation)
    return state, block


@with_fork_metas([ForkMeta(pre_fork_name=GLOAS, post_fork_name=HEZE, fork_epoch=2)])
@always_bls
def test_transition_payload_attestation_for_last_gloas_slot(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first Heze block accepts a payload attestation for the last
    Gloas slot, signed with the Gloas fork version, which the upgraded state
    keeps as its previous version.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"GLOAS_FORK_EPOCH": 0, "HEZE_FORK_EPOCH": fork_epoch}
    )
    _transition_to_last_gloas_slot_with_block(spec, state, fork_epoch)
    yield "pre", state

    state, block = _build_first_heze_block_with_payload_attestation(
        spec, post_spec, state, fork_epoch
    )
    assert state.fork.previous_version == post_spec.config.GLOAS_FORK_VERSION
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    signed_block = sign_block(post_spec, state, block)

    yield "blocks", [post_tag(signed_block)]
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=GLOAS, post_fork_name=HEZE, fork_epoch=2)])
@always_bls
def test_transition_payload_attestation_for_last_gloas_slot_signed_with_heze_version(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first Heze block rejects a payload attestation for the last
    Gloas slot that is signed with the Heze fork version. The block's state
    root assumes the payload attestation signature is valid, so the signature
    is the only reason to reject the block.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"GLOAS_FORK_EPOCH": 0, "HEZE_FORK_EPOCH": fork_epoch}
    )
    _transition_to_last_gloas_slot_with_block(spec, state, fork_epoch)
    yield "pre", state

    state, block = _build_first_heze_block_with_payload_attestation(
        spec, post_spec, state, fork_epoch, domain_epoch=fork_epoch
    )
    assert state.fork.current_version == post_spec.config.HEZE_FORK_VERSION

    lenient_spec = get_copy_of_spec(post_spec)
    lenient_spec.is_valid_indexed_payload_attestation = lambda state, attestation: True
    lenient_state = state.copy()
    lenient_spec.process_block(lenient_state, block)
    block.state_root = lenient_state.hash_tree_root()
    signed_block = sign_block(post_spec, state, block)

    expect_assertion_error(lambda: post_spec.process_block(state, block))
    yield "blocks", [post_tag(signed_block)]
    yield "post", None
