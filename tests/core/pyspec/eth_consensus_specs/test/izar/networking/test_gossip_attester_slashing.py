from eth_consensus_specs.test.context import (
    always_bls,
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing,
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.state import transition_to


def run_attester_slashing_gossip(spec, state, attester_slashings, time_offsets_ms=None):
    """
    Validate each of ``attester_slashings`` in turn at the start of the
    state's slot, or its offset in ``time_offsets_ms`` from it, yielding the
    vector. Return the results and reasons, and the seen cache after the last.
    """
    if time_offsets_ms is None:
        time_offsets_ms = [0] * len(attester_slashings)

    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    slot_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    results = []
    messages = []
    for attester_slashing, offset_ms in zip(attester_slashings, time_offsets_ms, strict=True):
        current_time_ms = slot_time_ms + offset_ms
        yield get_filename(attester_slashing), attester_slashing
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
        results.append((result, reason))
        messages.append(message)
    yield "messages", "meta", messages

    return results, seen


def run_single_attester_slashing_gossip(spec, state, attester_slashing):
    results, seen = yield from run_attester_slashing_gossip(spec, state, [attester_slashing])
    return (*results[0], seen)


def get_indexed_attestation(attester_slashing, number):
    return (attester_slashing.attestation_1, attester_slashing.attestation_2)[number - 1]


def set_indices(spec, indexed_attestation, indices):
    indexed_attestation.attesting_indices = spec.AttestingIndices(data=indices)


def get_indices(indexed_attestation):
    indices = [int(index) for index in indexed_attestation.attesting_indices]
    assert len(indices) >= 2
    return indices


def unsort_indices(spec, indexed_attestation):
    set_indices(spec, indexed_attestation, get_indices(indexed_attestation)[::-1])


def duplicate_first_index(spec, indexed_attestation):
    indices = get_indices(indexed_attestation)
    set_indices(spec, indexed_attestation, [indices[0], *indices])


def append_out_of_range_index(spec, state, indexed_attestation):
    indices = get_indices(indexed_attestation)
    set_indices(spec, indexed_attestation, [*indices, len(state.validators)])


def drop_last_signature(spec, indexed_attestation):
    signatures = list(indexed_attestation.signature)
    indexed_attestation.signature = spec.XMSSSignatures(data=signatures[:-1])


def append_signature(spec, indexed_attestation):
    signatures = list(indexed_attestation.signature)
    indexed_attestation.signature = spec.XMSSSignatures(data=[*signatures, signatures[0]])


def swap_signatures(attester_slashing):
    """
    Give each indexed attestation the signatures of the other, made over other
    data, so that neither verifies.
    """
    signature_1 = attester_slashing.attestation_1.signature.copy()
    attester_slashing.attestation_1.signature = attester_slashing.attestation_2.signature.copy()
    attester_slashing.attestation_2.signature = signature_1


def slash_intersection(state, attester_slashing):
    indices = set(attester_slashing.attestation_1.attesting_indices).intersection(
        attester_slashing.attestation_2.attesting_indices
    )
    for index in indices:
        state.validators[index].slashed = True


def get_signed_attester_slashing(spec, state):
    return get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)


def run_reject(spec, state, attester_slashing, expected_reason):
    result, reason, seen = yield from run_single_attester_slashing_gossip(
        spec, state, attester_slashing
    )
    assert result == "reject"
    assert reason == expected_reason
    assert len(seen.attester_slashing_indices) == 0


@with_izar_and_later
@spec_state_test
@always_bls
def test_gossip_attester_slashing__valid(spec, state):
    """
    Test that a valid attester slashing, with one signature for each index of
    each indexed attestation, passes gossip validation.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)

    result, reason, seen = yield from run_single_attester_slashing_gossip(
        spec, state, attester_slashing
    )
    assert result == "valid"
    assert reason is None
    assert seen.attester_slashing_indices == set(attester_slashing.attestation_1.attesting_indices)


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__ignore_already_seen(spec, state):
    """
    Test that an attester slashing whose slashable indices were all seen is
    ignored.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)

    results, _ = yield from run_attester_slashing_gossip(
        spec, state, [attester_slashing, attester_slashing]
    )
    assert results == [("valid", None), ("ignore", "all attester slashing indices already seen")]


@with_izar_and_later
@spec_configured_state_test(
    {
        "ATTESTER_SLASHINGS_DISABLED_EPOCH": 0,
        "IZAR_FORK_EPOCH": 0,
        "ATTESTER_SLASHINGS_ENABLED_EPOCH": 2,
    },
    activate_at_genesis=True,
)
def test_gossip_attester_slashing__ignore_while_disabled(spec, state):
    """
    Test that a valid attester slashing is ignored from
    ``ATTESTER_SLASHINGS_DISABLED_EPOCH`` until the clock is within
    ``MAXIMUM_GOSSIP_CLOCK_DISPARITY`` of ``ATTESTER_SLASHINGS_ENABLED_EPOCH``,
    whatever the epoch of the head state, and valid from then on.
    """
    transition_to(spec, state, spec.compute_start_slot_at_epoch(spec.Epoch(2)))
    attester_slashing = get_signed_attester_slashing(spec, state)

    disparity_ms = int(spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY)
    results, _ = yield from run_attester_slashing_gossip(
        spec,
        state,
        [attester_slashing, attester_slashing],
        time_offsets_ms=[-disparity_ms - 1, -disparity_ms],
    )
    assert results == [("ignore", "attester slashings are disabled"), ("valid", None)]


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_too_many_signatures(spec, state):
    """
    Test that an attester slashing with one signature more than a block can
    carry is rejected, before its indices are compared with those already seen.
    """
    limit = int(spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK)
    indices_1 = list(range(limit // 2 + 1))
    indices_2 = list(range(limit - limit // 2))
    assert len(indices_1) + len(indices_2) == limit + 1
    assert len(indices_1) <= len(state.validators)
    attester_slashing = get_valid_attester_slashing_by_indices(spec, state, indices_1, indices_2)

    yield from run_reject(spec, state, attester_slashing, "too many attester slashing signatures")


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__ignore_empty_attesting_indices_1(spec, state):
    """
    Test that an attester slashing whose first indexed attestation has no
    indices is ignored: its intersection is empty, so no index is new.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    set_indices(spec, attester_slashing.attestation_1, [])
    attester_slashing.attestation_1.signature = spec.XMSSSignatures()

    result, reason, _ = yield from run_single_attester_slashing_gossip(
        spec, state, attester_slashing
    )
    assert result == "ignore"
    assert reason == "all attester slashing indices already seen"


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_not_slashable_data(spec, state):
    """
    Test that an attester slashing whose two attestations have the same data is
    rejected.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    attester_slashing.attestation_2.data = attester_slashing.attestation_1.data.copy()

    yield from run_reject(spec, state, attester_slashing, "attestation data is not slashable")


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_index_out_of_range_1(spec, state):
    """
    Test that attestation_1 with an index past the registry is rejected.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    append_out_of_range_index(spec, state, attester_slashing.attestation_1)

    yield from run_reject(
        spec, state, attester_slashing, "validator index out of range in indexed attestation 1"
    )


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_index_out_of_range_2(spec, state):
    """
    Test that attestation_2 with an index past the registry is rejected.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    append_out_of_range_index(spec, state, attester_slashing.attestation_2)

    yield from run_reject(
        spec, state, attester_slashing, "validator index out of range in indexed attestation 2"
    )


def run_reject_unsorted_indices(spec, state, number):
    attester_slashing = get_signed_attester_slashing(spec, state)
    unsort_indices(spec, get_indexed_attestation(attester_slashing, number))

    yield from run_reject(
        spec,
        state,
        attester_slashing,
        f"indexed attestation {number} indices are not sorted and unique",
    )


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_unsorted_indices_1(spec, state):
    """
    Test that attestation_1 with unsorted indices is rejected.
    """
    yield from run_reject_unsorted_indices(spec, state, 1)


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_unsorted_indices_2(spec, state):
    """
    Test that attestation_2 with unsorted indices is rejected.
    """
    yield from run_reject_unsorted_indices(spec, state, 2)


def run_reject_duplicate_index(spec, state, number):
    attester_slashing = get_signed_attester_slashing(spec, state)
    indexed_attestation = get_indexed_attestation(attester_slashing, number)
    duplicate_first_index(spec, indexed_attestation)
    append_signature(spec, indexed_attestation)

    yield from run_reject(
        spec,
        state,
        attester_slashing,
        f"indexed attestation {number} indices are not sorted and unique",
    )


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_duplicate_index_1(spec, state):
    """
    Test that attestation_1 with a duplicate index, and a signature for each
    of its indices, is rejected.
    """
    yield from run_reject_duplicate_index(spec, state, 1)


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_duplicate_index_2(spec, state):
    """
    Test that attestation_2 with a duplicate index, and a signature for each
    of its indices, is rejected.
    """
    yield from run_reject_duplicate_index(spec, state, 2)


def run_reject_wrong_signature_count(spec, state, number, change_signatures):
    attester_slashing = get_signed_attester_slashing(spec, state)
    change_signatures(spec, get_indexed_attestation(attester_slashing, number))

    yield from run_reject(
        spec,
        state,
        attester_slashing,
        f"indexed attestation {number} has the wrong number of signatures",
    )


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_one_signature_short_1(spec, state):
    """
    Test that attestation_1 with one signature fewer than indices is rejected.
    """
    yield from run_reject_wrong_signature_count(spec, state, 1, drop_last_signature)


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_one_signature_short_2(spec, state):
    """
    Test that attestation_2 with one signature fewer than indices is rejected.
    """
    yield from run_reject_wrong_signature_count(spec, state, 2, drop_last_signature)


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_one_signature_extra_1(spec, state):
    """
    Test that attestation_1 with one signature more than indices is rejected.
    """
    yield from run_reject_wrong_signature_count(spec, state, 1, append_signature)


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_one_signature_extra_2(spec, state):
    """
    Test that attestation_2 with one signature more than indices is rejected.
    """
    yield from run_reject_wrong_signature_count(spec, state, 2, append_signature)


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_no_slashable_validators(spec, state):
    """
    Test that an attester slashing whose intersection holds only slashed
    validators is rejected.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    slash_intersection(state, attester_slashing)

    yield from run_reject(spec, state, attester_slashing, "no slashable validators in intersection")


@with_izar_and_later
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_invalid_signature_1(spec, state):
    """
    Test that attestation_1 with a signature that does not verify is rejected.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    attester_slashing.attestation_1.signature = attester_slashing.attestation_2.signature.copy()

    yield from run_reject(spec, state, attester_slashing, "invalid indexed attestation 1")


@with_izar_and_later
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_invalid_signature_2(spec, state):
    """
    Test that attestation_2 with a signature that does not verify is rejected.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    attester_slashing.attestation_2.signature = attester_slashing.attestation_1.signature.copy()

    yield from run_reject(spec, state, attester_slashing, "invalid indexed attestation 2")


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_index_out_of_range_2_before_unsorted_indices_1(
    spec, state
):
    """
    Test that both index range checks run before the index order checks.
    Attestation_1 has unsorted indices and attestation_2 has an index past the
    registry.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    unsort_indices(spec, attester_slashing.attestation_1)
    append_out_of_range_index(spec, state, attester_slashing.attestation_2)

    yield from run_reject(
        spec, state, attester_slashing, "validator index out of range in indexed attestation 2"
    )


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__reject_wrong_signature_count_1_before_unsorted_indices_2(
    spec, state
):
    """
    Test that the index and signature count checks of attestation_1 run before
    those of attestation_2. Attestation_1 is one signature short and
    attestation_2 has unsorted indices.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    drop_last_signature(spec, attester_slashing.attestation_1)
    unsort_indices(spec, attester_slashing.attestation_2)

    yield from run_reject(
        spec,
        state,
        attester_slashing,
        "indexed attestation 1 has the wrong number of signatures",
    )


@with_izar_and_later
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_unsorted_indices_2_before_invalid_signature_1(
    spec, state
):
    """
    Test that the index checks run before the signatures are verified.
    Attestation_1 has a signature that does not verify and attestation_2 has
    unsorted indices.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    attester_slashing.attestation_1.signature = attester_slashing.attestation_2.signature.copy()
    unsort_indices(spec, attester_slashing.attestation_2)

    yield from run_reject(
        spec,
        state,
        attester_slashing,
        "indexed attestation 2 indices are not sorted and unique",
    )


@with_izar_and_later
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_no_slashable_validators_before_invalid_signature(
    spec, state
):
    """
    Test that the slashable validator check runs before the signatures are
    verified. Every validator in the intersection is slashed and neither
    attestation has a signature that verifies.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    swap_signatures(attester_slashing)
    slash_intersection(state, attester_slashing)

    yield from run_reject(spec, state, attester_slashing, "no slashable validators in intersection")


@with_izar_and_later
@spec_state_test
@always_bls
def test_gossip_attester_slashing__reject_invalid_signature_1_before_2(spec, state):
    """
    Test that the signatures of attestation_1 are verified before those of
    attestation_2. Neither attestation has a signature that verifies.
    """
    attester_slashing = get_signed_attester_slashing(spec, state)
    swap_signatures(attester_slashing)

    yield from run_reject(spec, state, attester_slashing, "invalid indexed attestation 1")


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__valid_at_signature_limit(spec, state):
    """
    Test that an attester slashing with as many signatures as a block can carry
    is valid.
    """
    count = int(spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK) // 2
    attester_slashing = get_valid_attester_slashing_by_indices(
        spec, state, list(range(count)), signed_1=True, signed_2=True
    )

    result, reason, _ = yield from run_single_attester_slashing_gossip(
        spec, state, attester_slashing
    )
    assert result == "valid"
    assert reason is None


@with_izar_and_later
@spec_state_test
def test_gossip_attester_slashing__valid_with_one_new_index(spec, state):
    """
    Test that an attester slashing with one slashable index already seen and
    one new one is valid. The new one was in only one of the attestations of the
    first attester slashing, so it was not marked as seen.
    """
    attester_slashings = [
        get_valid_attester_slashing_by_indices(
            spec, state, indices_1, indices_2, signed_1=True, signed_2=True
        )
        for indices_1, indices_2 in (([1, 2], [1, 3]), ([1, 2], [1, 2]))
    ]

    results, seen = yield from run_attester_slashing_gossip(spec, state, attester_slashings)
    assert results == [("valid", None), ("valid", None)]
    assert seen.attester_slashing_indices == {1, 2}
