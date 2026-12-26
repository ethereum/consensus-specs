from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.gloas.networking.test_gossip_execution_payload_envelope import (
    setup_store_with_block,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import (
    get_xmss_privkey,
    XMSS_TEST_LEAF_INDEX,
)


@with_izar_and_later
@spec_state_test
@always_bls
def test_gossip_execution_payload_envelope__reject_signed_self_build(spec, state):
    """
    A self-built envelope signed with the proposer's key is rejected: its
    signature must be the empty one.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "execution_payload"

    store, blocks, signed_envelope = setup_store_with_block(spec, state)
    assert signed_envelope.message.builder_index == spec.BUILDER_INDEX_SELF_BUILD
    yield "state", anchor_state
    for signed in blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in blocks]

    seen = get_seen(spec)
    proposer_index = blocks[-1].message.proposer_index
    signed_envelope.signature = spec.get_execution_payload_envelope_signature(
        state,
        signed_envelope.message,
        get_xmss_privkey(privkeys[proposer_index]),
        XMSS_TEST_LEAF_INDEX,
    )
    yield get_filename(signed_envelope), signed_envelope

    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, signed_execution_payload_envelope=signed_envelope
    )
    assert result == "reject"
    assert reason == "invalid envelope signature"

    yield (
        "messages",
        "meta",
        [{"message": get_filename(signed_envelope), "expected": result, "reason": reason}],
    )
