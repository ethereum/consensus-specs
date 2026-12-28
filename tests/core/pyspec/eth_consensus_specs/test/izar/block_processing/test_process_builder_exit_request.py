from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.gloas.block_processing.test_process_builder_exit_request import (
    advance_past_finalization,
    prepare_builder_exit_request,
    run_builder_exit_request_processing,
)
from eth_consensus_specs.test.helpers.keys import builder_pubkeys


@with_izar_and_later
@spec_state_test
def test_builder_exit_request_bls_pubkey_ignored(spec, state):
    """
    A request that names the builder by its BLS public key names no builder:
    requests name builders by XMSS public key.
    """
    builder_index = 0
    advance_past_finalization(spec, state)
    assert spec.is_active_builder(state, builder_index)
    builder_exit_request = prepare_builder_exit_request(spec, state, builder_index)
    builder_exit_request.pubkey = builder_pubkeys[builder_index]

    yield from run_builder_exit_request_processing(spec, state, builder_exit_request, valid=False)

    assert spec.is_active_builder(state, builder_index)


@with_izar_and_later
@spec_state_test
def test_builder_exit_request_xmss_pubkey_with_nonzero_prefix_ignored(spec, state):
    """
    A request that names the builder's XMSS public key after a prefix other
    than ``XMSS_DEPOSIT_PREFIX`` is read as a BLS public key, and names no
    builder.
    """
    builder_index = 0
    advance_past_finalization(spec, state)
    builder_exit_request = prepare_builder_exit_request(spec, state, builder_index)
    assert builder_exit_request.pubkey[:8] == spec.XMSS_DEPOSIT_PREFIX
    builder_exit_request.pubkey = b"\x01" + bytes(builder_exit_request.pubkey)[1:]

    yield from run_builder_exit_request_processing(spec, state, builder_exit_request, valid=False)

    assert spec.is_active_builder(state, builder_index)
