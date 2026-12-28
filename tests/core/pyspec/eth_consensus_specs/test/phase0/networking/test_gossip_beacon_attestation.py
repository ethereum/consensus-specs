from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_all_phases,
    with_all_phases_from_to,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_attestation_signature,
    get_valid_attestation,
    to_single_attestation,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.constants import (
    DENEB,
    ELECTRA,
    PHASE0,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    get_genesis_forkchoice_store_and_block,
)
from eth_consensus_specs.test.helpers.forks import is_post_electra, is_post_gloas
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    import_diverged_branches,
    run_validate_gossip,
    setup_store_with_failed_block,
    wrap_genesis_block,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import (
    get_dummy_signature,
)
from eth_consensus_specs.test.helpers.state import (
    next_slot,
    state_transition_and_sign_block,
    transition_to,
)


def get_correct_subnet_for_attestation(spec, state, attestation):
    """Get the correct subnet for an attestation."""
    epoch = spec.compute_epoch_at_slot(attestation.data.slot)
    committees_per_slot = spec.get_committee_count_per_slot(state, epoch)
    committee_index = (
        attestation.committee_index if is_post_electra(spec) else attestation.data.index
    )
    return spec.compute_subnet_for_attestation(
        committees_per_slot, attestation.data.slot, committee_index
    )


def get_unaggregated_attestation(spec, state, beacon_block_root, committee, attester_index):
    """
    Get a vote for ``beacon_block_root``, in the slot of ``state``, from
    ``attester_index`` alone. It is a member of ``committee``, the committee
    with index 0.
    """
    attestation = get_valid_attestation(spec, state, beacon_block_root=beacon_block_root)
    if is_post_electra(spec):
        return to_single_attestation(spec, state, attestation, attester_index=attester_index)
    attestation.aggregation_bits = spec.AggregationBits(
        data=[index == attester_index for index in committee]
    )
    attestation.signature = get_attestation_signature(
        spec, state, attestation.data, privkeys[attester_index]
    )
    return attestation


@with_all_phases
@spec_state_test
def test_gossip_beacon_attestation__valid(spec, state):
    """
    Test that a valid unaggregated attestation passes gossip validation.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    # Create an unaggregated attestation (single validator) referencing anchor block
    attestation = get_valid_attestation(
        spec, state, signed=True, index=0, beacon_block_root=anchor_root
    )

    if is_post_electra(spec):
        attestation = to_single_attestation(spec, state, attestation)
    else:
        # Make it unaggregated (exactly one bit set)
        committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
        single_bit = [False] * len(committee)
        single_bit[0] = True
        attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
        attestation.signature = spec.get_attestation_signature(
            state, attestation.data, privkeys[committee[0]]
        )

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "valid"
    assert reason is None

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "valid",
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_beacon_attestation__reject_committee_index_out_of_range(spec, state):
    """
    Test that an attestation with committee index out of range is rejected.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    attestation = get_valid_attestation(spec, state, signed=True, beacon_block_root=anchor_root)

    # Set committee index out of range
    committees_per_slot = spec.get_committee_count_per_slot(state, attestation.data.target.epoch)
    if is_post_electra(spec):
        attestation = to_single_attestation(spec, state, attestation)
        attestation.committee_index = committees_per_slot + 10
    else:
        attestation.data.index = committees_per_slot + 10

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    subnet_id = spec.Uint64(0)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "reject"
    assert reason == "committee index out of range"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_beacon_attestation__reject_wrong_subnet(spec, state):
    """
    Test that an attestation sent to the wrong subnet is rejected.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    attestation = get_valid_attestation(spec, state, signed=True, beacon_block_root=anchor_root)
    if is_post_electra(spec):
        attestation = to_single_attestation(spec, state, attestation)

    yield get_filename(attestation), attestation

    # Get correct subnet and use a different one
    correct_subnet = get_correct_subnet_for_attestation(spec, state, attestation)
    wrong_subnet = spec.Uint64((correct_subnet + 1) % spec.config.ATTESTATION_SUBNET_COUNT)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=wrong_subnet,
        **kwargs,
    )
    assert result == "reject"
    assert reason == "attestation is for wrong subnet"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(wrong_subnet),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(PHASE0, DENEB)
@spec_state_test
def test_gossip_beacon_attestation__ignore_slot_not_in_range(spec, state):
    """
    Test that an attestation with slot not in propagation range is ignored.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    # Create an unaggregated attestation referencing anchor block
    attestation = get_valid_attestation(spec, state, signed=False, beacon_block_root=anchor_root)

    # Make it unaggregated (exactly one bit set)
    committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
    single_bit = [False] * len(committee)
    single_bit[0] = True
    attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
    attestation.signature = spec.get_attestation_signature(
        state, attestation.data, privkeys[committee[0]]
    )

    yield get_filename(attestation), attestation

    # Set current time to be before the attestation slot (too far in future)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)
    current_time_ms -= spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY + 1

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "ignore"
    assert reason == "attestation slot not within propagation range"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_beacon_attestation__valid_within_clock_disparity(spec, state):
    """
    Test that an attestation at exactly the clock disparity boundary is valid.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    # Create an unaggregated attestation referencing anchor block
    attestation = get_valid_attestation(spec, state, signed=False, beacon_block_root=anchor_root)

    if is_post_electra(spec):
        attestation = to_single_attestation(spec, state, attestation)
    else:
        # Make it unaggregated (exactly one bit set)
        committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
        single_bit = [False] * len(committee)
        single_bit[0] = True
        attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
        attestation.signature = spec.get_attestation_signature(
            state, attestation.data, privkeys[committee[0]]
        )

    yield get_filename(attestation), attestation

    # Set current time to exactly the boundary (should still be valid)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)
    current_time_ms -= spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "valid"
    assert reason is None

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "valid",
            }
        ],
    )


@with_all_phases_from_to(PHASE0, DENEB)
@spec_state_test
def test_gossip_beacon_attestation__valid_within_clock_disparity_old(spec, state):
    """
    Test that an attestation at exactly the old boundary (expiry + clock disparity) is still valid.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    # Create an unaggregated attestation referencing anchor block
    attestation = get_valid_attestation(spec, state, signed=False, beacon_block_root=anchor_root)

    # Make it unaggregated (exactly one bit set)
    committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
    single_bit = [False] * len(committee)
    single_bit[0] = True
    attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
    attestation.signature = spec.get_attestation_signature(
        state, attestation.data, privkeys[committee[0]]
    )

    yield get_filename(attestation), attestation

    # Set current time to exactly the boundary (should still be valid)
    attestation_latest_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms,
        spec.Slot(attestation.data.slot + spec.config.ATTESTATION_PROPAGATION_SLOT_RANGE + 1),
    )
    current_time_ms = attestation_latest_ms + spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "valid"
    assert reason is None

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "valid",
            }
        ],
    )


@with_all_phases_from_to(PHASE0, DENEB)
@spec_state_test
def test_gossip_beacon_attestation__ignore_slot_too_old(spec, state):
    """
    Test that an attestation that is too old (past propagation range + clock disparity) is ignored.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    # Create an unaggregated attestation referencing anchor block
    attestation = get_valid_attestation(spec, state, signed=False, beacon_block_root=anchor_root)

    # Make it unaggregated (exactly one bit set)
    committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
    single_bit = [False] * len(committee)
    single_bit[0] = True
    attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
    attestation.signature = spec.get_attestation_signature(
        state, attestation.data, privkeys[committee[0]]
    )

    yield get_filename(attestation), attestation

    # Set current time to just past the expiry boundary
    attestation_latest_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms,
        spec.Slot(attestation.data.slot + spec.config.ATTESTATION_PROPAGATION_SLOT_RANGE + 1),
    )
    current_time_ms = attestation_latest_ms + spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY + 1

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "ignore"
    assert reason == "attestation slot not within propagation range"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_beacon_attestation__reject_epoch_mismatch(spec, state):
    """
    Test that an attestation with mismatched epoch and target is rejected.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    attestation = get_valid_attestation(spec, state, signed=True, beacon_block_root=anchor_root)

    # Modify target epoch to not match slot
    attestation.data.target.epoch = spec.Epoch(100)

    if is_post_electra(spec):
        attestation = to_single_attestation(spec, state, attestation)

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "reject"
    assert reason == "attestation epoch does not match target epoch"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(PHASE0, ELECTRA)
@spec_state_test
def test_gossip_beacon_attestation__reject_not_unaggregated(spec, state):
    """
    Test that an aggregated attestation (more than one bit set) is rejected.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    # Create an attestation with multiple bits set (aggregated) referencing anchor block
    attestation = get_valid_attestation(spec, state, signed=True, beacon_block_root=anchor_root)

    # Set multiple bits (this makes it aggregated, not unaggregated)
    committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
    if len(committee) >= 2:
        multi_bits = [False] * len(committee)
        multi_bits[0] = True
        multi_bits[1] = True
        attestation.aggregation_bits = spec.AggregationBits(data=multi_bits)

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "reject"
    assert reason == "attestation is not unaggregated"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(PHASE0, ELECTRA)
@spec_state_test
def test_gossip_beacon_attestation__reject_aggregation_bits_size_mismatch(spec, state):
    """
    Test that an attestation with wrong aggregation bits size is rejected.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    attestation = get_valid_attestation(spec, state, signed=True, beacon_block_root=anchor_root)

    # Make aggregation bits wrong size
    committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
    wrong_size = len(committee) + 5
    wrong_bits = [False] * wrong_size
    wrong_bits[0] = True  # Single bit set (unaggregated)
    attestation.aggregation_bits = spec.AggregationBits(data=wrong_bits)

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "reject"
    assert reason == "aggregation bits length does not match committee size"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_beacon_attestation__ignore_already_seen(spec, state):
    """
    Test that a duplicate attestation from same validator/epoch is ignored.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    messages = []
    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    # Create an unaggregated attestation referencing anchor block
    attestation = get_valid_attestation(spec, state, signed=False, beacon_block_root=anchor_root)

    if is_post_electra(spec):
        attestation = to_single_attestation(spec, state, attestation)
    else:
        # Make it unaggregated (exactly one bit set)
        committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
        single_bit = [False] * len(committee)
        single_bit[0] = True
        attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
        attestation.signature = spec.get_attestation_signature(
            state, attestation.data, privkeys[committee[0]]
        )

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    # First validation should pass
    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "valid"
    assert reason is None
    messages.append(
        {
            "subnet_id": int(subnet_id),
            "current_time_ms": int(current_time_ms),
            "message": get_filename(attestation),
            "expected": "valid",
        }
    )

    # Second validation should be ignored
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "ignore"
    assert reason == "already seen attestation for this epoch and validator"
    messages.append(
        {
            "subnet_id": int(subnet_id),
            "current_time_ms": int(current_time_ms),
            "message": get_filename(attestation),
            "expected": "ignore",
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_all_phases
@spec_state_test
def test_gossip_beacon_attestation__ignore_block_not_seen(spec, state):
    """
    Test that an attestation for an unseen block is ignored.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    # Build and apply a block (but don't add to store)
    block = build_empty_block_for_next_slot(spec, state)
    state_transition_and_sign_block(spec, state, block)

    # Create an attestation for the block that's not in store
    attestation = get_valid_attestation(spec, state, signed=False)

    if is_post_electra(spec):
        attestation = to_single_attestation(spec, state, attestation)
    else:
        # Make it unaggregated (exactly one bit set)
        committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
        single_bit = [False] * len(committee)
        single_bit[0] = True
        attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
        attestation.signature = spec.get_attestation_signature(
            state, attestation.data, privkeys[committee[0]]
        )

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "ignore"
    assert reason == "block being voted for has not been seen"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_beacon_attestation__reject_block_failed_validation(spec, state):
    """
    Test that an attestation for a block that failed validation is rejected.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, signed_anchor, signed_block = setup_store_with_failed_block(spec, state)

    yield get_filename(signed_anchor), signed_anchor
    yield get_filename(signed_block), signed_block

    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {"block": get_filename(signed_block), "failed": True},
        ],
    )

    # Create an attestation
    attestation = get_valid_attestation(
        spec, state, signed=False, beacon_block_root=signed_block.message.hash_tree_root()
    )

    if is_post_electra(spec):
        attestation = to_single_attestation(spec, state, attestation)
    else:
        # Make it unaggregated (exactly one bit set)
        committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
        single_bit = [False] * len(committee)
        single_bit[0] = True
        attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
        attestation.signature = spec.get_attestation_signature(
            state, attestation.data, privkeys[committee[0]]
        )

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "reject"
    assert reason == "block being voted for failed validation"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
@always_bls
def test_gossip_beacon_attestation__reject_invalid_signature(spec, state):
    """
    Test that an attestation with invalid signature is rejected.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    # Create an attestation without signing, referencing anchor block
    attestation = get_valid_attestation(spec, state, signed=False, beacon_block_root=anchor_root)

    if is_post_electra(spec):
        attestation = to_single_attestation(spec, state, attestation)
    else:
        # Make it unaggregated (exactly one bit set)
        committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
        single_bit = [False] * len(committee)
        single_bit[0] = True
        attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
    # Invalid signature (zeros)
    attestation.signature = get_dummy_signature(spec)

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "reject"
    assert reason == "invalid attestation signature"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_beacon_attestation__reject_target_not_ancestor(spec, state):
    """
    Test that an attestation whose target is not an ancestor of LMD vote is rejected.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    anchor_root = anchor_block.hash_tree_root()

    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    next_slot(spec, state)

    # Create an attestation with wrong target root, referencing anchor block
    attestation = get_valid_attestation(spec, state, signed=False, beacon_block_root=anchor_root)
    attestation.data.target.root = spec.Root(b"\xcd" * 32)  # Invalid target root

    if is_post_electra(spec):
        # `to_single_attestation` signs with the (now-modified) data.
        attestation = to_single_attestation(spec, state, attestation)
    else:
        # Make it unaggregated (exactly one bit set)
        committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
        single_bit = [False] * len(committee)
        single_bit[0] = True
        attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
        # Sign with the modified data
        attestation.signature = spec.get_attestation_signature(
            state, attestation.data, privkeys[committee[0]]
        )

    yield get_filename(attestation), attestation

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "reject"
    assert reason == "target block is not an ancestor of LMD vote block"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
def test_gossip_beacon_attestation__ignore_finalized_not_ancestor(spec, state):
    """
    Test that an attestation for a block not descending from finalized checkpoint is ignored.
    """
    anchor_state = state.copy()
    yield "topic", "meta", "beacon_attestation"
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)

    yield get_filename(signed_anchor), signed_anchor

    next_slot(spec, state)

    # Build and apply a block
    block = build_empty_block_for_next_slot(spec, state)
    signed_block = state_transition_and_sign_block(spec, state, block)

    yield get_filename(signed_block), signed_block

    # Add block to store
    store.blocks[signed_block.message.hash_tree_root()] = signed_block.message
    store.block_states[signed_block.message.hash_tree_root()] = state.copy()

    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {"block": get_filename(signed_block)},
        ],
    )

    # Create an attestation
    attestation = get_valid_attestation(spec, state, signed=False)

    if is_post_electra(spec):
        attestation = to_single_attestation(spec, state, attestation)
    else:
        # Make it unaggregated (exactly one bit set)
        committee = spec.get_beacon_committee(state, attestation.data.slot, attestation.data.index)
        single_bit = [False] * len(committee)
        single_bit[0] = True
        attestation.aggregation_bits = spec.AggregationBits(data=single_bit)
        attestation.signature = spec.get_attestation_signature(
            state, attestation.data, privkeys[committee[0]]
        )

    yield get_filename(attestation), attestation

    # Set finalized checkpoint to something that is NOT an ancestor of the block
    store.finalized_checkpoint = spec.Checkpoint(
        epoch=spec.Epoch(0),
        root=spec.Root(b"\xef" * 32),
    )

    yield "finalized_checkpoint", "meta", {"epoch": 0, "root": "0x" + "ef" * 32}

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, attestation.data.slot)

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    kwargs = {}
    if is_post_gloas(spec):
        kwargs["block_payload_statuses"] = {}
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **kwargs,
    )
    assert result == "ignore"
    assert reason == "finalized checkpoint is not an ancestor of block"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases
@spec_state_test
@always_bls
def test_gossip_beacon_attestation__valid_target_epoch_after_empty_epochs(spec, state):
    """
    Two empty epochs separate the attested block, here the head, from the target
    epoch. The RANDAO mix that seeds the target epoch is only written at the
    start of the first of them, so the state of the attested block has to be
    processed to the target epoch to give the right committees.
    """
    yield "topic", "meta", "beacon_attestation"
    yield "state", state.copy()
    store, signed_anchor = get_store_from_state(spec, state)

    # The block's RANDAO reveal changes the mix that seeds the target epoch
    block = build_empty_block_for_next_slot(spec, state)
    signed_block = state_transition_and_sign_block(spec, state, block)
    spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, block.slot))
    spec.on_block(store, signed_block)
    signed_blocks = [signed_anchor, signed_block]
    for signed in signed_blocks:
        yield get_filename(signed), signed
    yield "blocks", "meta", [{"block": get_filename(b)} for b in signed_blocks]

    block_epoch = spec.get_current_epoch(state)
    target_epoch = spec.Epoch(block_epoch + spec.MIN_SEED_LOOKAHEAD + 2)
    transition_to(spec, state, spec.compute_start_slot_at_epoch(target_epoch))
    committee = spec.get_beacon_committee(state, state.slot, spec.CommitteeIndex(0))
    attestation = get_unaggregated_attestation(
        spec, state, block.hash_tree_root(), committee, attester_index=committee[0]
    )
    yield get_filename(attestation), attestation

    subnet_id = get_correct_subnet_for_attestation(spec, state, attestation)
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot) + 500
    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        attestation=attestation,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        **({"block_payload_statuses": {}} if is_post_gloas(spec) else {}),
    )
    assert result == "valid", reason
    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": result,
            }
        ],
    )


@with_all_phases
@spec_state_test
@always_bls
def test_gossip_beacon_attestation__committee_from_attested_block_branch(spec, state):
    """
    Two branches that split two epochs ago have different committees. An
    attestation is checked with the committees of the block it votes for: a
    vote for either branch is valid, although only one of them is the head, and
    a vote from a member of only the other branch's committee is rejected.
    """
    yield "topic", "meta", "beacon_attestation"
    yield "state", state
    store, signed_anchor = get_store_from_state(spec, state)
    signed_blocks, branches = import_diverged_branches(spec, state, store)
    signed_blocks = [signed_anchor, *signed_blocks]
    for signed_block in signed_blocks:
        yield get_filename(signed_block), signed_block
    yield "blocks", "meta", [{"block": get_filename(b)} for b in signed_blocks]

    slot = branches[0][1].slot
    committees = [
        spec.get_beacon_committee(branch_state, slot, spec.CommitteeIndex(0))
        for _, branch_state in branches
    ]
    # For each branch, its committee and a validator that is only in that one
    voters = [
        (own, next(index for index in own if index not in other))
        for own, other in [committees, committees[::-1]]
    ]
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, slot) + 500

    seen = get_seen(spec)
    messages = []
    for branch_voters, expected in [(voters[::-1], "reject"), (voters, "valid")]:
        for (block_root, branch_state), voter in zip(branches, branch_voters, strict=True):
            committee, attester_index = voter
            attestation = get_unaggregated_attestation(
                spec, branch_state, block_root, committee, attester_index
            )
            yield get_filename(attestation), attestation
            subnet_id = get_correct_subnet_for_attestation(spec, branch_state, attestation)
            result, reason = run_validate_gossip(
                spec,
                seen=seen,
                store=store,
                attestation=attestation,
                current_time_ms=current_time_ms,
                subnet_id=subnet_id,
                **({"block_payload_statuses": {}} if is_post_gloas(spec) else {}),
            )
            assert result == expected, reason
            message = {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(attestation),
                "expected": result,
            }
            if expected == "reject":
                # Before Electra the attester is given by its position in the
                # committee, where the attested branch has another validator
                assert reason == (
                    "attester is not a member of the committee"
                    if is_post_electra(spec)
                    else "invalid attestation signature"
                )
                message["reason"] = reason
            messages.append(message)
    yield "messages", "meta", messages
