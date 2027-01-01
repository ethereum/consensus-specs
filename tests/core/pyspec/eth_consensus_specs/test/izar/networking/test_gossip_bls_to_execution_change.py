from eth_consensus_specs.test.context import (
    always_bls,
    spec_configured_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.bls_to_execution_changes import (
    get_signed_address_change,
    prepare_legacy_withdrawal_change,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 0}, activate_at_genesis=True)
@always_bls
def test_gossip_bls_to_execution_change__invalid_then_valid_then_duplicate(spec, state):
    signed = prepare_legacy_withdrawal_change(spec, state)
    invalid = get_signed_address_change(spec, state, genesis_validators_root=b"\x73" * 32)
    yield "topic", "meta", "bls_to_execution_change"
    yield "state", state
    store, anchor = get_store_from_state(spec, state)
    yield get_filename(anchor), anchor
    yield "blocks", "meta", [{"block": get_filename(anchor)}]
    yield get_filename(invalid), invalid
    yield get_filename(signed), signed

    seen = get_seen(spec)
    messages = []
    for change, expected in [(invalid, "reject"), (signed, "valid"), (signed, "ignore")]:
        result, reason = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            signed_bls_to_execution_change=change,
            current_time_ms=store.genesis_time_ms,
        )
        assert result == expected
        message = {
            "current_time_ms": int(store.genesis_time_ms),
            "message": get_filename(change),
            "expected": expected,
        }
        if reason is not None:
            message["reason"] = reason
        messages.append(message)
    yield "messages", "meta", messages
