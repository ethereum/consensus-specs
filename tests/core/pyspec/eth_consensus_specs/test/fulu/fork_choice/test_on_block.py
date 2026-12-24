from random import Random

from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_all_phases_from_to,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing,
)
from eth_consensus_specs.test.helpers.blob import (
    build_block_with_blobs,
    build_block_with_blobs_for_next_slot,
    get_data_column_sidecars,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.constants import (
    FULU,
    GLOAS,
    IZAR,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    BlobData,
    check_head_against_root,
    get_genesis_forkchoice_store_and_block,
    on_tick_and_append_step,
    tick_and_add_block,
    tick_and_add_block_with_data,
)
from eth_consensus_specs.test.helpers.state import next_slots, state_transition_and_sign_block


def flip_one_bit_in_bytes(data: bytes, index: int = 0) -> bytes:
    """
    Flip one bit in a bytes object at the given index.
    """
    constr = data.__class__
    byte_index = index // 8
    bit_index = 7 - (index % 8)
    byte = data[byte_index]
    flipped_byte = byte ^ (1 << bit_index)

    return constr(bytes(data[:byte_index]) + bytes([flipped_byte]) + bytes(data[byte_index + 1 :]))


def get_alt_sidecars(spec, state):
    """
    Get alternative sidecars for negative test cases.
    """
    rng = Random(4321)
    block, blobs, _, _ = build_block_with_blobs(spec, state, rng=rng, blob_count=2)
    signed_block = sign_block(spec, state, block)
    return get_data_column_sidecars(spec, signed_block, blobs)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__ok(spec, state):
    """
    Similar to test_simple_blob_data, but in PeerDAS version that is from Fulu onwards.
    It covers code related to the blob sidecars because on_block calls `is_data_available`
    and we are calling `get_data_column_sidecars_from_block` in the test itself.
    """
    rng = Random(1234)

    test_steps = []
    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    assert store.time_ms == current_time_ms

    # On receiving a block of `GENESIS_SLOT + 1` slot
    block, blobs, kzg_commitments, _ = build_block_with_blobs_for_next_slot(
        spec, state, rng=rng, blob_count=2
    )
    signed_block = state_transition_and_sign_block(spec, state, block)
    sidecars = get_data_column_sidecars(spec, signed_block, blobs)
    blob_data = BlobData(sidecars=sidecars, kzg_commitments=kzg_commitments)

    yield from tick_and_add_block_with_data(spec, store, signed_block, test_steps, blob_data)

    assert spec.get_head(store).root == signed_block.message.hash_tree_root()

    # On receiving a block that extends the block for `GENESIS_SLOT + 1`
    block, blobs, kzg_commitments, _ = build_block_with_blobs_for_next_slot(
        spec, state, rng=rng, blob_count=2
    )
    signed_block = state_transition_and_sign_block(spec, state, block)
    sidecars = get_data_column_sidecars(spec, signed_block, blobs)
    blob_data = BlobData(sidecars=sidecars, kzg_commitments=kzg_commitments)

    yield from tick_and_add_block_with_data(spec, store, signed_block, test_steps, blob_data)

    assert spec.get_head(store).root == signed_block.message.hash_tree_root()

    yield "steps", test_steps


def run_on_block_peerdas_invalid_test(spec, state, fn):
    """
    Run a invalid PeerDAS on_block test with a sidecars mutation function.
    """
    rng = Random(1234)

    test_steps = []

    # Initialization
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, state.slot)
    on_tick_and_append_step(spec, store, current_time_ms, test_steps)
    assert store.time_ms == current_time_ms

    block, blobs, kzg_commitments, _ = build_block_with_blobs_for_next_slot(
        spec, state, rng=rng, blob_count=2
    )
    signed_block = state_transition_and_sign_block(spec, state, block)
    sidecars = get_data_column_sidecars(spec, signed_block, blobs)
    sidecars = fn(sidecars)
    blob_data = BlobData(sidecars=sidecars, kzg_commitments=kzg_commitments)

    yield from tick_and_add_block_with_data(
        spec, store, signed_block, test_steps, blob_data, valid=False
    )
    assert spec.get_head(store).root != signed_block.message.hash_tree_root()

    yield "steps", test_steps


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__not_available(spec, state):
    """
    Test is_data_available throws an exception when not enough columns are sampled.
    """
    yield from run_on_block_peerdas_invalid_test(
        spec,
        state,
        # Empty sidecars will trigger the simulation of not enough columns being sampled
        lambda _: [],
    )


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_zero_blobs(spec, state):
    """
    Test is_data_available returns false when there are no blobs in the sidecars.
    """

    def invalid_zero_blobs(sidecars):
        sidecars[0].column = spec.DataColumn()
        sidecars[0].kzg_commitments = spec.BlobKZGCommitments()
        sidecars[0].kzg_proofs = spec.KZGProofs()
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_zero_blobs)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_index_1(spec, state):
    """
    Test invalid index in sidecars for negative PeerDAS on_block test.
    """

    def invalid_index(sidecars):
        sidecars[0].index = 128  # Invalid index
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_index)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_index_2(spec, state):
    """
    Test invalid index in sidecars for negative PeerDAS on_block test.
    """

    def invalid_index(sidecars):
        sidecars[0].index = 256  # Invalid index
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_index)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_mismatch_len_column_1(spec, state):
    """
    Test mismatch length in column for negative PeerDAS on_block test.
    """

    def invalid_mismatch_len_column(sidecars):
        sidecars[0].column = spec.DataColumn(data=sidecars[0].column[1:])
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_mismatch_len_column)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_mismatch_len_column_2(spec, state):
    """
    Test mismatch length in column for negative PeerDAS on_block test.
    """

    def invalid_mismatch_len_column(sidecars):
        sidecars[1].column = spec.DataColumn(data=sidecars[1].column[1:])
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_mismatch_len_column)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_mismatch_len_kzg_commitments_1(spec, state):
    """
    Test mismatch length in kzg_commitments for negative PeerDAS on_block test.
    """

    def invalid_mismatch_len_kzg_commitments(sidecars):
        sidecars[0].kzg_commitments = spec.BlobKZGCommitments(data=sidecars[0].kzg_commitments[1:])
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_mismatch_len_kzg_commitments)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_mismatch_len_kzg_commitments_2(spec, state):
    """
    Test mismatch length in kzg_commitments for negative PeerDAS on_block test.
    """

    def invalid_mismatch_len_kzg_commitments(sidecars):
        sidecars[1].kzg_commitments = spec.BlobKZGCommitments(data=sidecars[1].kzg_commitments[1:])
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_mismatch_len_kzg_commitments)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_mismatch_len_kzg_proofs_1(spec, state):
    """
    Test mismatch length in kzg_proofs for negative PeerDAS on_block test.
    """

    def invalid_mismatch_len_kzg_proofs(sidecars):
        sidecars[0].kzg_proofs = spec.KZGProofs(data=sidecars[0].kzg_proofs[1:])
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_mismatch_len_kzg_proofs)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_mismatch_len_kzg_proofs_2(spec, state):
    """
    Test mismatch length in kzg_proofs for negative PeerDAS on_block test.
    """

    def invalid_mismatch_len_kzg_proofs(sidecars):
        sidecars[1].kzg_proofs = spec.KZGProofs(data=sidecars[1].kzg_proofs[1:])
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_mismatch_len_kzg_proofs)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_wrong_column_1(spec, state):
    """
    Test wrong column for negative PeerDAS on_block test.
    """

    def invalid_wrong_column(sidecars):
        sidecars[0].column[0] = flip_one_bit_in_bytes(sidecars[0].column[0], 80)
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_wrong_column)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_wrong_column_2(spec, state):
    """
    Test wrong column for negative PeerDAS on_block test.
    """

    def invalid_wrong_column(sidecars):
        sidecars[1].column[1] = flip_one_bit_in_bytes(sidecars[1].column[1], 20)
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_wrong_column)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_wrong_commitment_1(spec, state):
    """
    Test wrong commitment for negative PeerDAS on_block test.
    """
    alt_sidecars = get_alt_sidecars(spec, state)

    def invalid_wrong_commitment(sidecars, alt_sidecars=alt_sidecars):
        sidecars[0].kzg_commitments[0] = alt_sidecars[0].kzg_commitments[0]
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_wrong_commitment)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_wrong_commitment_2(spec, state):
    """
    Test wrong commitment for negative PeerDAS on_block test.
    """
    alt_sidecars = get_alt_sidecars(spec, state)

    def invalid_wrong_commitment(sidecars, alt_sidecars=alt_sidecars):
        sidecars[1].kzg_commitments[1] = alt_sidecars[1].kzg_commitments[1]
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_wrong_commitment)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_wrong_proof_1(spec, state):
    """
    Test wrong proof for negative PeerDAS on_block test.
    """
    alt_sidecars = get_alt_sidecars(spec, state)

    def invalid_wrong_proof(sidecars, alt_sidecars=alt_sidecars):
        sidecars[0].kzg_proofs[0] = alt_sidecars[0].kzg_proofs[0]
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_wrong_proof)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_wrong_proof_2(spec, state):
    """
    Test wrong proof for negative PeerDAS on_block test.
    """
    alt_sidecars = get_alt_sidecars(spec, state)

    def invalid_wrong_proof(sidecars, alt_sidecars=alt_sidecars):
        sidecars[1].kzg_proofs[1] = alt_sidecars[1].kzg_proofs[1]
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_wrong_proof)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_wrong_block(spec, state):
    """
    Test a sidecar of a different block for negative PeerDAS on_block test.
    """
    alt_sidecars = get_alt_sidecars(spec, state)

    def invalid_wrong_block(sidecars, alt_sidecars=alt_sidecars):
        # A well-formed sidecar whose header does not hash to the block root
        sidecars[0] = alt_sidecars[0]
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_wrong_block)


@with_all_phases_from_to(FULU, GLOAS)
@spec_state_test
def test_on_block_peerdas__invalid_wrong_commitments_with_proofs(spec, state):
    """
    Test commitments not included in the block for negative PeerDAS on_block test.
    """
    alt_sidecars = get_alt_sidecars(spec, state)

    def invalid_wrong_commitments_with_proofs(sidecars, alt_sidecars=alt_sidecars):
        # The column, commitments and proofs are consistent with each other,
        # but the commitments are not the ones included in the block
        sidecars[0].column = alt_sidecars[0].column
        sidecars[0].kzg_commitments = alt_sidecars[0].kzg_commitments
        sidecars[0].kzg_proofs = alt_sidecars[0].kzg_proofs
        return sidecars

    yield from run_on_block_peerdas_invalid_test(spec, state, invalid_wrong_commitments_with_proofs)


@with_all_phases_from_to(FULU, IZAR)
@spec_configured_state_test({"ATTESTER_SLASHINGS_DISABLED_EPOCH": 1}, activate_at_genesis=True)
def test_on_block_attester_slashing_activation_epoch(spec, state):
    """
    Test that on_block accepts a block with an attester slashing before
    ``ATTESTER_SLASHINGS_DISABLED_EPOCH`` and rejects one from that epoch.
    """
    test_steps = []
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block

    next_slots(spec, state, spec.SLOTS_PER_EPOCH - 2)
    block = build_empty_block_for_next_slot(spec, state)
    assert (
        spec.compute_epoch_at_slot(block.slot) + 1 == spec.config.ATTESTER_SLASHINGS_DISABLED_EPOCH
    )
    block.body.attester_slashings.append(
        get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    )
    signed_block = state_transition_and_sign_block(spec, state, block)
    yield from tick_and_add_block(spec, store, signed_block, test_steps)
    check_head_against_root(spec, store, signed_block.message.hash_tree_root())

    block = build_empty_block_for_next_slot(spec, state)
    assert spec.compute_epoch_at_slot(block.slot) == spec.config.ATTESTER_SLASHINGS_DISABLED_EPOCH
    block.body.attester_slashings.append(
        get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    )
    signed_block = state_transition_and_sign_block(spec, state, block)
    yield from tick_and_add_block(spec, store, signed_block, test_steps, valid=False)

    yield "steps", test_steps


@with_all_phases_from_to(FULU, IZAR)
@spec_configured_state_test({"ATTESTER_SLASHINGS_DISABLED_EPOCH": 1}, activate_at_genesis=True)
def test_on_block_attester_slashing_before_activation_slot_received_late(spec, state):
    """
    Test that on_block accepts a block with an attester slashing from before
    ``ATTESTER_SLASHINGS_DISABLED_EPOCH`` when it is processed after that epoch starts,
    as after a late arrival or while syncing.
    """
    test_steps = []
    store, anchor_block = get_genesis_forkchoice_store_and_block(spec, state)
    yield "anchor_state", state
    yield "anchor_block", anchor_block

    next_slots(spec, state, spec.SLOTS_PER_EPOCH - 2)
    block = build_empty_block_for_next_slot(spec, state)
    assert (
        spec.compute_epoch_at_slot(block.slot) + 1 == spec.config.ATTESTER_SLASHINGS_DISABLED_EPOCH
    )
    block.body.attester_slashings.append(
        get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    )
    signed_block = state_transition_and_sign_block(spec, state, block)

    # The clock passes into the disabled epoch before the block arrives
    disabled_epoch_start_slot = spec.compute_start_slot_at_epoch(
        spec.config.ATTESTER_SLASHINGS_DISABLED_EPOCH
    )
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, disabled_epoch_start_slot)
    on_tick_and_append_step(spec, store, time_ms, test_steps)
    assert spec.get_current_store_epoch(store) == spec.config.ATTESTER_SLASHINGS_DISABLED_EPOCH

    yield from tick_and_add_block(spec, store, signed_block, test_steps)
    check_head_against_root(spec, store, signed_block.message.hash_tree_root())

    yield "steps", test_steps
