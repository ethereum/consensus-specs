from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    spec_test,
    with_all_phases,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_attester_slashing_with_targets,
    get_valid_attester_slashing,
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.constants import (
    ALTAIR,
    DENEB,
    ELECTRA,
    FULU,
    GLOAS,
    PHASE0,
)
from eth_consensus_specs.test.helpers.forks import get_fork_version, is_post_fulu
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_fork_boundary_specs,
    get_fork_schedule,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)


def _message_time(spec, store):
    """
    From Fulu, validation takes ``current_time_ms``, so messages carry it.
    """
    if is_post_fulu(spec):
        return {"current_time_ms": int(store.time_ms)}
    return {}


def _validate_gossip(spec, seen, store, attester_slashing, **kwargs):
    return run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attester_slashing=attester_slashing,
        **_message_time(spec, store),
        **kwargs,
    )


def run_future_fork_target_test(spec, post_spec, state):
    fork_epoch = 2
    spec, post_spec, config = get_fork_boundary_specs(spec, post_spec, fork_epoch)
    schedule = get_fork_schedule(post_spec)
    active_version = post_spec.compute_fork_version(spec.get_current_epoch(state))
    assert state.fork.current_version == active_version == get_fork_version(spec, spec.fork)
    yield "config", "cfg", config
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    ignored = ("ignore", "attester slashing targets a future fork")
    messages = []
    for targets, expected in (
        ((2, 2), ignored),
        ((3, 3), ignored),
        ((2, 1), ignored),
        ((1, 2), ignored),
        ((1, 1), ("valid", None)),
    ):
        slashing = get_attester_slashing_with_targets(spec, state, targets)
        if targets[0] != targets[1]:
            # The guard precedes slashability and signature validation.
            slashing.attestation_1.signature = spec.BLSSignature()
        yield get_filename(slashing), slashing
        assert _validate_gossip(spec, seen, store, slashing, fork_schedule=schedule) == expected
        assert not store.equivocating_indices
        expected_seen = (
            set(slashing.attestation_1.attesting_indices) if expected[0] == "valid" else set()
        )
        assert seen.attester_slashing_indices == expected_seen
        message = {
            **_message_time(spec, store),
            "message": get_filename(slashing),
            "expected": expected[0],
        }
        if expected[1] is not None:
            message["reason"] = expected[1]
        messages.append(message)
    yield "messages", "meta", messages


@with_phases([PHASE0], other_phases=[ALTAIR])
@spec_test
@with_state
@always_bls
def test_gossip_attester_slashing__ignore_future_altair_target(spec, phases, state):
    yield from run_future_fork_target_test(spec, phases[ALTAIR], state)


@with_phases([FULU], other_phases=[GLOAS])
@spec_test
@with_state
@always_bls
def test_gossip_attester_slashing__ignore_future_gloas_target(spec, phases, state):
    yield from run_future_fork_target_test(spec, phases[GLOAS], state)


@with_phases([DENEB], other_phases=[ELECTRA])
@spec_test
@with_state
@always_bls
def test_gossip_attester_slashing__ignore_future_electra_target(spec, phases, state):
    yield from run_future_fork_target_test(spec, phases[ELECTRA], state)


@with_phases([PHASE0], other_phases=[ALTAIR])
@spec_test
@with_state
@always_bls
def test_gossip_attester_slashing__valid_past_fork_target(spec, phases, state):
    spec, post_spec, config = get_fork_boundary_specs(spec, phases[ALTAIR], 2)
    spec.process_slots(state, spec.compute_start_slot_at_epoch(2))
    state = post_spec.upgrade_to_altair(state)
    spec = post_spec
    yield "fork", "meta", ALTAIR
    yield "config", "cfg", config
    yield "topic", "meta", "attester_slashing"
    yield "state", state
    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    attester_slashing = get_attester_slashing_with_targets(spec, state, (1, 1))
    yield get_filename(attester_slashing), attester_slashing
    result, reason = _validate_gossip(spec, get_seen(spec), store, attester_slashing)
    assert result == "valid"
    assert reason is None
    yield (
        "messages",
        "meta",
        [{"message": get_filename(attester_slashing), "expected": "valid"}],
    )


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__valid(spec, state):
    """
    Test that a valid attester slashing passes gossip validation.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    # Create a valid attester slashing
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "valid"
    assert reason is None

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "valid",
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__ignore_already_seen(spec, state):
    """
    Test that an attester slashing with all indices already seen is ignored.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    messages = []
    seen = get_seen(spec)

    # Create a valid attester slashing
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    yield get_filename(attester_slashing), attester_slashing

    # First validation should pass
    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            **_message_time(spec, store),
            "message": get_filename(attester_slashing),
            "expected": "valid",
        }
    )

    # Second validation should be ignored (all indices already seen)
    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "ignore"
    assert reason == "all attester slashing indices already seen"
    messages.append(
        {
            **_message_time(spec, store),
            "message": get_filename(attester_slashing),
            "expected": "ignore",
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__reject_not_slashable_data(spec, state):
    """
    Test that an attester slashing with non-slashable attestation data is rejected.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    # Create a valid attester slashing
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    # Make the attestation data identical (not a double vote or surround vote)
    attester_slashing.attestation_2.data = attester_slashing.attestation_1.data.copy()

    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "reject"
    assert reason == "attestation data is not slashable"

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_invalid_attestation_1(spec, state):
    """
    Test that an attester slashing with invalid first attestation is rejected.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    # Create an attester slashing with only second attestation signed
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=False, signed_2=True)

    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "reject"
    assert reason == "invalid indexed attestation 1"

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_invalid_attestation_2(spec, state):
    """
    Test that an attester slashing with invalid second attestation is rejected.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    # Create an attester slashing with only first attestation signed
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=False)

    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "reject"
    assert reason == "invalid indexed attestation 2"

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__reject_attesting_index_out_of_range_1(spec, state):
    """
    Test that out-of-range attesting indices in attestation_1 are rejected.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    invalid_index = len(state.validators) + 1
    attester_slashing.attestation_1.attesting_indices = spec.AttestingIndices(data=[invalid_index])
    attester_slashing.attestation_2.attesting_indices = spec.AttestingIndices(data=[invalid_index])

    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "reject"
    assert reason == "validator index out of range in indexed attestation 1"

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__reject_attesting_index_out_of_range_2(spec, state):
    """
    Test that out-of-range attesting indices in attestation_2 are rejected.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    invalid_index = len(state.validators) + 1
    valid_index = int(attester_slashing.attestation_1.attesting_indices[0])
    attester_slashing.attestation_2.attesting_indices = spec.AttestingIndices(
        data=[valid_index, invalid_index]
    )

    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "reject"
    assert reason == "validator index out of range in indexed attestation 2"

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__ignore_empty_attesting_indices_1(spec, state):
    """
    Test that empty attesting indices in attestation_1 are ignored by early dedup check.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    attester_slashing.attestation_1.attesting_indices = spec.AttestingIndices(data=[])

    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "ignore"
    assert reason == "all attester slashing indices already seen"

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__ignore_empty_attesting_indices_2(spec, state):
    """
    Test that empty attesting indices in attestation_2 are ignored by early dedup check.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    attester_slashing.attestation_2.attesting_indices = spec.AttestingIndices(data=[])

    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "ignore"
    assert reason == "all attester slashing indices already seen"

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__reject_unsorted_indices_1(spec, state):
    """
    Test that an attester slashing with unsorted attestation_2 indices is rejected.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    # Create a valid attester slashing
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    # Make attestation_1 have unsorted indices (will fail is_valid_indexed_attestation)
    # The indices need to still have an intersection with attestation_2
    original_indices = list(attester_slashing.attestation_1.attesting_indices)
    if len(original_indices) >= 2:
        # Reverse to make unsorted
        unsorted_indices = original_indices[::-1]
        attester_slashing.attestation_1.attesting_indices = spec.AttestingIndices(
            data=unsorted_indices
        )

    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "reject"
    assert reason == "invalid indexed attestation 1"

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__reject_unsorted_indices_2(spec, state):
    """
    Test that an attester slashing with unsorted attestation_2 indices is rejected.
    """
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)

    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    original_indices = list(attester_slashing.attestation_2.attesting_indices)
    if len(original_indices) >= 2:
        attester_slashing.attestation_2.attesting_indices = spec.AttestingIndices(
            data=original_indices[::-1]
        )

    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "reject"
    assert reason == "invalid indexed attestation 2"

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__reject_no_slashable_validators(spec, state):
    """
    Test that an attester slashing with no slashable validators is rejected.
    """
    yield "topic", "meta", "attester_slashing"

    seen = get_seen(spec)

    # Create a valid attester slashing
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    # Mark all validators in the intersection as already slashed
    indices = set(attester_slashing.attestation_1.attesting_indices).intersection(
        attester_slashing.attestation_2.attesting_indices
    )
    for index in indices:
        state.validators[index].slashed = True

    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]
    yield get_filename(attester_slashing), attester_slashing

    result, reason = _validate_gossip(spec, seen, store, attester_slashing)
    assert result == "reject"
    assert reason == "no slashable validators in intersection"

    yield (
        "messages",
        "meta",
        [
            {
                **_message_time(spec, store),
                "message": get_filename(attester_slashing),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__ignore_all_slashable_validators_already_seen(spec, state):
    """
    Test that an attester slashing whose only unseen validator is not slashable is ignored.
    """
    yield "topic", "meta", "attester_slashing"

    messages = []
    seen = get_seen(spec)

    # The last validator is in the registry but has not been activated yet
    slashable_index = 0
    pending_index = len(state.validators) - 1
    state.validators[pending_index].activation_epoch = spec.FAR_FUTURE_EPOCH

    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    # An attester slashing for the slashable validator should pass
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, [slashable_index], signed_1=True, signed_2=True
    )
    yield get_filename(attester_slashing), attester_slashing

    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=attester_slashing
    )
    assert result == "valid"
    assert reason is None
    messages.append({"message": get_filename(attester_slashing), "expected": "valid"})

    # The same attester slashing co-signed by the pending validator should be ignored,
    # since it cannot slash any validator that has not already been seen
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, [slashable_index, pending_index], signed_1=True, signed_2=True
    )
    yield get_filename(attester_slashing), attester_slashing

    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=attester_slashing
    )
    assert result == "ignore"
    assert reason == "all slashable validators in intersection already seen"
    messages.append(
        {
            "message": get_filename(attester_slashing),
            "expected": "ignore",
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_all_phases
@spec_state_test
def test_gossip_attester_slashing__not_slashable_validator_not_marked_as_seen(spec, state):
    """
    Test that an attester slashing only marks the validators it can slash as seen.
    """
    yield "topic", "meta", "attester_slashing"

    messages = []
    seen = get_seen(spec)

    # The last validator is in the registry but has not been activated yet
    slashable_index = 0
    pending_index = len(state.validators) - 1
    state.validators[pending_index].activation_epoch = spec.FAR_FUTURE_EPOCH

    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    # An attester slashing for both validators should pass
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, [slashable_index, pending_index], signed_1=True, signed_2=True
    )
    yield get_filename(attester_slashing), attester_slashing

    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=attester_slashing
    )
    assert result == "valid"
    assert reason is None
    # Only the slashable validator is marked as seen
    assert seen.attester_slashing_indices == {slashable_index}
    messages.append({"message": get_filename(attester_slashing), "expected": "valid"})

    # An attester slashing for the pending validator alone is rejected as not slashable,
    # not ignored as already seen
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, [pending_index], signed_1=True, signed_2=True
    )
    yield get_filename(attester_slashing), attester_slashing

    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=attester_slashing
    )
    assert result == "reject"
    assert reason == "no slashable validators in intersection"
    messages.append(
        {
            "message": get_filename(attester_slashing),
            "expected": "reject",
            "reason": reason,
        }
    )

    yield "messages", "meta", messages
