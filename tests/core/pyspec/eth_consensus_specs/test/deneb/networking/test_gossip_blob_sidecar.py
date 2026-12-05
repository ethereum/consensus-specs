from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_all_phases_from_to,
)
from eth_consensus_specs.test.helpers.blob import (
    build_block_with_blobs,
    build_block_with_blobs_for_next_slot,
    get_max_blob_count,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot, sign_block
from eth_consensus_specs.test.helpers.constants import DENEB, FULU
from eth_consensus_specs.test.helpers.execution_payload import (
    build_state_with_complete_transition,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    get_genesis_forkchoice_store_and_block,
)
from eth_consensus_specs.test.helpers.forks import is_post_electra
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_spec_block_payload_statuses,
    PAYLOAD_STATUS_INVALIDATED,
    PAYLOAD_STATUS_NOT_VALIDATED,
    run_validate_gossip,
    wrap_genesis_block,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.state import (
    state_transition_and_sign_block,
)


def setup_store_with_anchor(spec, state):
    """Return a store seeded with the genesis anchor block."""
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    return store, anchor_block


def correct_subnet(spec, blob_sidecar):
    return spec.compute_subnet_for_blob_sidecar(blob_sidecar.index)


def resign_blob_sidecar_header(spec, state, blob_sidecar):
    proposer_index = blob_sidecar.signed_block_header.message.proposer_index
    domain = spec.get_domain(
        state,
        spec.DOMAIN_BEACON_PROPOSER,
        spec.compute_epoch_at_slot(blob_sidecar.signed_block_header.message.slot),
    )
    signing_root = spec.compute_signing_root(blob_sidecar.signed_block_header.message, domain)
    blob_sidecar.signed_block_header.signature = spec.bls.Sign(
        privkeys[proposer_index], signing_root
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__valid(spec, state):
    """Test that a valid blob sidecar passes gossip validation."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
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
                "message": get_filename(blob_sidecar),
                "expected": "valid",
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_index_out_of_range(spec, state):
    """Test that a blob sidecar with index >= MAX_BLOBS_PER_BLOCK is rejected."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]
    blob_sidecar_slot = blob_sidecar.signed_block_header.message.slot
    blob_sidecar.index = spec.BlobIndex(get_max_blob_count(spec, blob_sidecar_slot))

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, blob_sidecar_slot)

    subnet_id = spec.SubnetID(0)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "blob index out of range"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_wrong_subnet(spec, state):
    """Test that a blob sidecar on the wrong subnet is rejected."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    expected_subnet = correct_subnet(spec, blob_sidecar)
    if is_post_electra(spec):
        subnet_count = spec.config.BLOB_SIDECAR_SUBNET_COUNT_ELECTRA
    else:
        subnet_count = spec.config.BLOB_SIDECAR_SUBNET_COUNT
    wrong_subnet = spec.SubnetID((int(expected_subnet) + 1) % subnet_count)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=wrong_subnet,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "blob sidecar is for wrong subnet"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(wrong_subnet),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
@always_bls
def test_gossip_blob_sidecar__reject_invalid_proposer_signature(spec, state):
    """Test that a blob sidecar with an invalid block header signature is rejected."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]
    # Corrupt the signature
    blob_sidecar.signed_block_header.signature = spec.BLSSignature(b"\x00" * 96)

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "invalid proposer signature on blob sidecar block header"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_invalid_inclusion_proof(spec, state):
    """Test that a blob sidecar with a broken inclusion proof is rejected."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]
    # Corrupt the inclusion proof
    blob_sidecar.kzg_commitment_inclusion_proof = spec.KZGCommitmentInclusionProof()

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "invalid blob sidecar inclusion proof"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_invalid_kzg_proof(spec, state):
    """Test that a blob sidecar with an invalid KZG proof is rejected."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]
    # Corrupt the KZG proof to a zero point (invalid relative to the real commitment)
    blob_sidecar.kzg_proof = spec.KZGProof(b"\xc0" + b"\x00" * 47)

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "invalid blob kzg proof"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_malformed_kzg_proof(spec, state):
    """Test that a blob sidecar with a malformed KZG proof is rejected."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]
    # Corrupt the KZG proof to bytes that are not a valid G1 point
    blob_sidecar.kzg_proof = spec.KZGProof(b"\xff" * 48)

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
    )
    assert result == "reject"
    assert reason == "invalid blob kzg proof"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_malformed_blob(spec, state):
    """Test that a blob sidecar with a non-canonical blob is rejected."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]
    # Corrupt the first field element of the blob to a value above the modulus
    blob = bytes(blob_sidecar.blob)
    bad_field_element = b"\xff" * spec.BYTES_PER_FIELD_ELEMENT
    blob_sidecar.blob = spec.Blob(bad_field_element + blob[spec.BYTES_PER_FIELD_ELEMENT :])

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
    )
    assert result == "reject"
    assert reason == "invalid blob kzg proof"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__ignore_future_slot(spec, state):
    """Test that a blob sidecar from a future slot is ignored."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )
    current_time_ms -= spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY + 1

    subnet_id = correct_subnet(spec, blob_sidecar)
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "ignore"
    assert reason == "blob sidecar is from a future slot"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__valid_slot_within_clock_disparity(spec, state):
    """Test that a blob sidecar at the future-slot boundary is valid."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )
    current_time_ms -= spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY

    subnet_id = correct_subnet(spec, blob_sidecar)
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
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
                "message": get_filename(blob_sidecar),
                "expected": "valid",
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__ignore_not_later_than_finalized_slot(spec, state):
    """Test that a blob sidecar at the latest finalized slot is ignored."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    yield "state", anchor_state

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs(
        spec, state, slot=spec.SLOTS_PER_EPOCH
    )
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    block_header = blob_sidecar.signed_block_header.message
    sidecar_epoch = spec.compute_epoch_at_slot(block_header.slot)
    store.finalized_checkpoint = spec.Checkpoint(
        epoch=sidecar_epoch,
        root=store.finalized_checkpoint.root,
    )
    yield (
        "finalized_checkpoint",
        "meta",
        {
            "epoch": int(sidecar_epoch),
            "block": get_filename(signed_anchor),
        },
    )

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, block_header.slot)

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "ignore"
    assert reason == "blob sidecar is not from a slot greater than the latest finalized slot"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_proposer_index_out_of_range(spec, state):
    """Test that a blob sidecar with proposer_index out of range is rejected."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]
    blob_sidecar.signed_block_header.message.proposer_index = spec.ValidatorIndex(
        len(state.validators)
    )

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "proposer index out of range"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__ignore_parent_not_seen(spec, state):
    """Test that a blob sidecar whose parent is unknown to the store is ignored."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    # Modify parent_root to something unknown to the store
    blob_sidecar.signed_block_header.message.parent_root = b"\x12" * 32
    resign_blob_sidecar_header(spec, state, blob_sidecar)

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "ignore"
    assert reason == "blob sidecar's parent has not been seen"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_parent_failed_validation(spec, state):
    """
    Test that a blob sidecar whose parent failed validation, and whose parent's
    execution payload has not been validated, is rejected.
    """
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor

    # Build the failed parent on a separate state copy so the yielded anchor state stays
    # at slot 0 (its `latest_block_header` points at the genesis-equivalent anchor, not at
    # `signed_parent`)
    parent_state = state.copy()
    parent_block = build_empty_block_for_next_slot(spec, parent_state)
    signed_parent = state_transition_and_sign_block(spec, parent_state, parent_block)

    yield get_filename(signed_parent), signed_parent

    # Add the parent block to store.blocks but not store.block_states, matching
    # the reference-test encoding of a failed block.
    parent_root = signed_parent.message.hash_tree_root()
    store.blocks[parent_root] = signed_parent.message
    block_payload_statuses = {parent_root: PAYLOAD_STATUS_NOT_VALIDATED}

    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {
                "block": get_filename(signed_parent),
                "failed": True,
                "payload_status": PAYLOAD_STATUS_NOT_VALIDATED,
            },
        ],
    )

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, parent_state)
    signed_block = sign_block(spec, parent_state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses=get_spec_block_payload_statuses(spec, block_payload_statuses),
    )
    assert result == "reject"
    assert reason == "blob sidecar's parent is invalid and its payload is optimistic"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__ignore_parent_failed_validation_payload_processed(spec, state):
    """
    Test that a blob sidecar whose parent failed validation because its execution
    payload is invalid is ignored, as optimistic nodes forward it in good faith.
    """
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor

    # Build the failed parent on a separate state copy so the yielded anchor state stays
    # at slot 0 (its `latest_block_header` points at the genesis-equivalent anchor, not at
    # `signed_parent`)
    parent_state = state.copy()
    parent_block = build_empty_block_for_next_slot(spec, parent_state)
    signed_parent = state_transition_and_sign_block(spec, parent_state, parent_block)

    yield get_filename(signed_parent), signed_parent

    # Add the parent block to store.blocks but not store.block_states, matching
    # the reference-test encoding of a failed block.
    parent_root = signed_parent.message.hash_tree_root()
    store.blocks[parent_root] = signed_parent.message
    block_payload_statuses = {parent_root: PAYLOAD_STATUS_INVALIDATED}

    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {
                "block": get_filename(signed_parent),
                "failed": True,
                "payload_status": PAYLOAD_STATUS_INVALIDATED,
            },
        ],
    )

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, parent_state)
    signed_block = sign_block(spec, parent_state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses=get_spec_block_payload_statuses(spec, block_payload_statuses),
    )
    assert result == "ignore"
    assert reason == "blob sidecar's parent is invalid and its payload is processed"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__ignore_parent_payload_invalid(spec, state):
    """
    Test that a blob sidecar whose parent passed validation but whose parent's
    execution payload is invalid is ignored.
    """
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor

    # Build the parent on a separate state copy so the yielded anchor state stays
    # at slot 0 (its `latest_block_header` points at the genesis-equivalent anchor, not at
    # `signed_parent`)
    parent_state = state.copy()
    parent_block = build_empty_block_for_next_slot(spec, parent_state)
    signed_parent = state_transition_and_sign_block(spec, parent_state, parent_block)

    yield get_filename(signed_parent), signed_parent

    parent_root = signed_parent.message.hash_tree_root()
    store.blocks[parent_root] = signed_parent.message
    store.block_states[parent_root] = parent_state.copy()
    block_payload_statuses = {parent_root: PAYLOAD_STATUS_INVALIDATED}

    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {
                "block": get_filename(signed_parent),
                "payload_status": PAYLOAD_STATUS_INVALIDATED,
            },
        ],
    )

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, parent_state)
    signed_block = sign_block(spec, parent_state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses=get_spec_block_payload_statuses(spec, block_payload_statuses),
    )
    assert result == "ignore"
    assert reason == "blob sidecar's parent is valid and its payload is invalid"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__ignore_already_seen(spec, state):
    """
    Test that a duplicate blob sidecar for the same
    (slot, proposer_index, index) tuple is ignored.
    """
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    messages = []
    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)

    # First delivery passes.
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "valid"
    messages.append(
        {
            "subnet_id": int(subnet_id),
            "current_time_ms": int(current_time_ms),
            "message": get_filename(blob_sidecar),
            "expected": "valid",
        }
    )

    # Second delivery of the same sidecar is ignored.
    current_time_ms += 100
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "ignore"
    assert reason == "already seen blob sidecar from this proposer for this slot and index"
    messages.append(
        {
            "subnet_id": int(subnet_id),
            "current_time_ms": int(current_time_ms),
            "message": get_filename(blob_sidecar),
            "expected": "ignore",
            "reason": reason,
        }
    )

    yield "messages", "meta", messages


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_slot_not_higher_than_parent(spec, state):
    """
    Test that a blob sidecar whose block_header.slot is not strictly greater
    than its parent's slot is rejected.
    """
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor

    # Build the parent on a separate state copy so the yielded anchor state stays at
    # slot 0 with `latest_block_header` pointing at the genesis-equivalent anchor.
    parent_state = state.copy()
    parent_block = build_empty_block_for_next_slot(spec, parent_state)
    signed_parent = state_transition_and_sign_block(spec, parent_state, parent_block)

    yield get_filename(signed_parent), signed_parent
    parent_root = signed_parent.message.hash_tree_root()
    store.blocks[parent_root] = signed_parent.message
    store.block_states[parent_root] = parent_state.copy()
    yield (
        "blocks",
        "meta",
        [
            {"block": get_filename(signed_anchor)},
            {"block": get_filename(signed_parent)},
        ],
    )

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, parent_state)
    signed_block = sign_block(spec, parent_state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]
    blob_sidecar.signed_block_header.message.slot = signed_parent.message.slot
    resign_blob_sidecar_header(spec, parent_state, blob_sidecar)

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "blob sidecar is not from a higher slot than its parent"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_non_ancestor_finalized_checkpoint(spec, state):
    """Test that a blob sidecar is rejected if the finalized checkpoint is not an ancestor."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    fake_finalized_root = spec.Root(b"\xab" * 32)
    store.finalized_checkpoint = spec.Checkpoint(
        epoch=spec.Epoch(0),
        root=fake_finalized_root,
    )

    yield "finalized_checkpoint", "meta", {"epoch": 0, "root": "0x" + "ab" * 32}
    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "finalized checkpoint is not an ancestor of blob sidecar's block"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )


@with_all_phases_from_to(DENEB, FULU)
@spec_state_test
def test_gossip_blob_sidecar__reject_wrong_proposer_index(spec, state):
    """Test that a blob sidecar with the wrong proposer_index is rejected."""
    yield "topic", "meta", "blob_sidecar"

    state = build_state_with_complete_transition(spec, state)
    anchor_state = state.copy()
    yield "state", anchor_state

    seen = get_seen(spec)
    store, anchor_block = setup_store_with_anchor(spec, state)
    signed_anchor = wrap_genesis_block(spec, anchor_block)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    block, blobs, _, blob_kzg_proofs = build_block_with_blobs_for_next_slot(spec, state)
    signed_block = sign_block(spec, state, block)
    sidecars = spec.get_blob_sidecars(signed_block, blobs, blob_kzg_proofs)
    blob_sidecar = sidecars[0]

    correct_proposer = blob_sidecar.signed_block_header.message.proposer_index
    wrong_proposer = spec.ValidatorIndex((int(correct_proposer) + 1) % len(state.validators))
    blob_sidecar.signed_block_header.message.proposer_index = wrong_proposer
    resign_blob_sidecar_header(spec, state, blob_sidecar)

    yield get_filename(blob_sidecar), blob_sidecar

    current_time_ms = spec.compute_time_at_slot_ms(
        store.genesis_time_ms, blob_sidecar.signed_block_header.message.slot
    )

    subnet_id = correct_subnet(spec, blob_sidecar)
    current_time_ms += 500
    result, reason = run_validate_gossip(
        spec,
        seen=seen,
        store=store,
        blob_sidecar=blob_sidecar,
        current_time_ms=current_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "reject"
    assert reason == "blob sidecar proposer_index does not match expected proposer"

    yield (
        "messages",
        "meta",
        [
            {
                "subnet_id": int(subnet_id),
                "current_time_ms": int(current_time_ms),
                "message": get_filename(blob_sidecar),
                "expected": "reject",
                "reason": reason,
            }
        ],
    )
