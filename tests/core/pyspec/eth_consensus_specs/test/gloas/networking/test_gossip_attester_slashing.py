from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_gloas_and_later,
    with_phases,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing,
)
from eth_consensus_specs.test.helpers.constants import GLOAS
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)


def _run_attester_slashing_gossip(spec, state, attester_slashing, current_slot):
    """
    Validate an attester slashing at the start of the given slot.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    yield get_filename(attester_slashing), attester_slashing

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, current_slot)
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attester_slashing=attester_slashing,
        current_time_ms=current_time_ms,
    )

    message = {
        "current_time_ms": int(current_time_ms),
        "message": get_filename(attester_slashing),
        "expected": result,
    }
    if reason is not None:
        message["reason"] = reason
    yield "messages", "meta", [message]

    return result, reason, seen


@with_gloas_and_later
@spec_state_test
def test_gossip_attester_slashing__ignore_valid(spec, state):
    """
    Test that a valid attester slashing is ignored after the Gloas fork.
    """
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    result, reason, seen = yield from _run_attester_slashing_gossip(
        spec, state, attester_slashing, state.slot
    )
    assert result == "ignore"
    assert reason == "attester slashings are disabled"
    assert len(seen.attester_slashing_indices) == 0


@with_gloas_and_later
@spec_state_test
def test_gossip_attester_slashing__ignore_not_slashable_data(spec, state):
    """
    Test that an invalid attester slashing is ignored after the Gloas fork,
    since the check for disabled attester slashings comes first.
    """
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    attester_slashing.attestation_2.data = attester_slashing.attestation_1.data.copy()

    result, reason, seen = yield from _run_attester_slashing_gossip(
        spec, state, attester_slashing, state.slot
    )
    assert result == "ignore"
    assert reason == "attester slashings are disabled"
    assert len(seen.attester_slashing_indices) == 0


@with_phases([GLOAS])
@spec_configured_state_test({"GLOAS_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_gossip_attester_slashing__valid_pre_gloas_epoch(spec, state):
    """
    Test that a valid attester slashing is accepted before the Gloas fork.
    """
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    current_slot = spec.Slot(0)
    assert spec.compute_epoch_at_slot(current_slot) < spec.config.GLOAS_FORK_EPOCH

    result, reason, seen = yield from _run_attester_slashing_gossip(
        spec, state, attester_slashing, current_slot
    )
    assert result == "valid"
    assert reason is None
    assert len(seen.attester_slashing_indices) > 0


@with_phases([GLOAS])
@spec_configured_state_test({"GLOAS_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_gossip_attester_slashing__ignore_at_gloas_fork_epoch(spec, state):
    """
    Test that a valid attester slashing is ignored from the first slot of the
    Gloas fork epoch.
    """
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    current_slot = spec.compute_start_slot_at_epoch(spec.config.GLOAS_FORK_EPOCH)

    result, reason, seen = yield from _run_attester_slashing_gossip(
        spec, state, attester_slashing, current_slot
    )
    assert result == "ignore"
    assert reason == "attester slashings are disabled"
    assert len(seen.attester_slashing_indices) == 0
