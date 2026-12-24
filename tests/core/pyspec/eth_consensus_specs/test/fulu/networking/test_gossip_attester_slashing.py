from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    with_all_phases_from_to,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing,
)
from eth_consensus_specs.test.helpers.constants import FULU, IZAR
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)


def _run_attester_slashing_gossip(spec, state, attester_slashing, current_time_ms=None):
    """
    Validate an attester slashing at ``current_time_ms``, or at the start of the
    state's slot by default.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    yield get_filename(attester_slashing), attester_slashing

    if current_time_ms is None:
        current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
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


@with_all_phases_from_to(FULU, IZAR)
@spec_configured_state_test({"ATTESTER_SLASHINGS_DISABLED_EPOCH": 0}, activate_at_genesis=True)
def test_gossip_attester_slashing__ignore_valid(spec, state):
    """
    Test that a valid attester slashing is ignored from
    ``ATTESTER_SLASHINGS_DISABLED_EPOCH``.
    """
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    result, reason, seen = yield from _run_attester_slashing_gossip(spec, state, attester_slashing)
    assert result == "ignore"
    assert reason == "attester slashings are disabled"
    assert len(seen.attester_slashing_indices) == 0


@with_all_phases_from_to(FULU, IZAR)
@spec_configured_state_test({"ATTESTER_SLASHINGS_DISABLED_EPOCH": 0}, activate_at_genesis=True)
def test_gossip_attester_slashing__ignore_not_slashable_data(spec, state):
    """
    Test that an invalid attester slashing is ignored from
    ``ATTESTER_SLASHINGS_DISABLED_EPOCH``, since the check for disabled attester
    slashings comes first.
    """
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    attester_slashing.attestation_2.data = attester_slashing.attestation_1.data.copy()

    result, reason, seen = yield from _run_attester_slashing_gossip(spec, state, attester_slashing)
    assert result == "ignore"
    assert reason == "attester slashings are disabled"
    assert len(seen.attester_slashing_indices) == 0


def _get_activation_time_ms(spec, state):
    genesis_time_ms = spec.seconds_to_milliseconds(state.genesis_time)
    slot = spec.compute_start_slot_at_epoch(spec.config.ATTESTER_SLASHINGS_DISABLED_EPOCH)
    return spec.compute_time_at_slot_ms(genesis_time_ms, slot)


@with_all_phases_from_to(FULU, IZAR)
@spec_configured_state_test({"ATTESTER_SLASHINGS_DISABLED_EPOCH": 1}, activate_at_genesis=True)
def test_gossip_attester_slashing__valid_before_activation_epoch(spec, state):
    """
    Test that a valid attester slashing is valid until the clock is within
    ``MAXIMUM_GOSSIP_CLOCK_DISPARITY`` of ``ATTESTER_SLASHINGS_DISABLED_EPOCH``.
    """
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    current_time_ms = _get_activation_time_ms(spec, state)
    current_time_ms -= spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY + 1

    result, reason, seen = yield from _run_attester_slashing_gossip(
        spec, state, attester_slashing, current_time_ms
    )
    assert result == "valid"
    assert reason is None
    assert seen.attester_slashing_indices == set(attester_slashing.attestation_1.attesting_indices)


@with_all_phases_from_to(FULU, IZAR)
@spec_configured_state_test({"ATTESTER_SLASHINGS_DISABLED_EPOCH": 1}, activate_at_genesis=True)
def test_gossip_attester_slashing__ignore_at_activation_epoch(spec, state):
    """
    Test that a valid attester slashing is ignored once the clock reaches
    ``ATTESTER_SLASHINGS_DISABLED_EPOCH``, though the head state is from an
    earlier epoch.
    """
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    current_time_ms = _get_activation_time_ms(spec, state)
    assert spec.get_current_epoch(state) < spec.config.ATTESTER_SLASHINGS_DISABLED_EPOCH

    result, reason, seen = yield from _run_attester_slashing_gossip(
        spec, state, attester_slashing, current_time_ms
    )
    assert result == "ignore"
    assert reason == "attester slashings are disabled"
    assert len(seen.attester_slashing_indices) == 0
