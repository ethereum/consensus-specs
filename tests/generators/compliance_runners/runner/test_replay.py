"""Replay isolation and serialized vector regression tests."""

import pytest
import snappy
from eth_utils import encode_hex
from ssz.exceptions import SSZValueError, ValueFault

from eth_consensus_specs.test.context import get_copy_of_spec, spec_with_config_overrides
from eth_consensus_specs.test.helpers.blob import (
    build_block_with_blobs_for_next_slot,
    get_data_column_sidecars,
)
from eth_consensus_specs.test.helpers.execution_payload import (
    build_signed_execution_payload_envelope,
    commit_bid_to_execution_payload,
)
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.specs import spec_targets
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block
from eth_consensus_specs.test.helpers.voluntary_exits import prepare_signed_exits
from eth_consensus_specs.test.utils.dumper import Dumper
from eth_consensus_specs.utils import bls, kzg

from . import fork_choice, state_transition
from .config import load_spec
from .discovery import VectorCase


@pytest.mark.parametrize("fork", ["bellatrix", "capella", "deneb", "electra", "fulu"])
def test_execution_payload_replay_uses_engine_result(tmp_path, fork):
    spec = spec_targets["minimal"][fork]
    pre = create_genesis_state(spec, [spec.MAX_EFFECTIVE_BALANCE] * 64, spec.MAX_EFFECTIVE_BALANCE)
    body = spec.BeaconBlockBody(
        execution_payload=spec.ExecutionPayload(
            parent_hash=pre.latest_execution_payload_header.block_hash,
            prev_randao=spec.get_randao_mix(pre, spec.get_current_epoch(pre)),
            timestamp=spec.compute_time_at_slot(pre.genesis_time, pre.slot),
        )
    )
    post = pre.copy()
    spec.process_execution_payload(post, body, spec.NoopExecutionEngine())
    for name, value in (("pre", pre), ("body", body), ("post", post)):
        (tmp_path / f"{name}.ssz_snappy").write_bytes(snappy.compress(value.encode_bytes()))
    case = VectorCase("minimal", fork, "operations", "execution_payload", "main", tmp_path)
    execution_path = tmp_path / "execution.yaml"
    execution_path.write_text("execution_valid: true\n")
    state_transition.run_test(case)

    execution_path.write_text("execution_valid: false\n")
    with pytest.raises(AssertionError):
        state_transition.run_test(case)
    (tmp_path / "post.ssz_snappy").unlink()
    state_transition.run_test(case)
    execution_path.write_text("execution_valid: true\n")
    with pytest.raises(AssertionError, match="expected an assertion error, but got none"):
        state_transition.run_test(case)
    execution_path.write_text("execution_valid: invalid\n")
    with pytest.raises(ValueError, match="boolean execution_valid"):
        state_transition.run_test(case)


@pytest.mark.parametrize(
    "handler", ["validator_pq_registration_request", "builder_pq_registration_request"]
)
def test_replay_heze_pq_registration(tmp_path, handler):
    spec = spec_targets["minimal"]["heze"]
    pre = create_genesis_state(spec, [spec.MAX_EFFECTIVE_BALANCE] * 64, spec.MAX_EFFECTIVE_BALANCE)
    if handler == "validator_pq_registration_request":
        address = b"\x11" * 20
        pre.validators[0].withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address
        )
        request = spec.ValidatorPQRegistrationRequest(
            source_address=address, validator_pubkey=pre.validators[0].pubkey, pq_data=b"\x22" * 72
        )
        post = pre.copy()
        post.validator_pq_registrations.append(
            spec.ValidatorPQRegistration(validator_index=0, pq_data=request.pq_data, slot=pre.slot)
        )
    else:
        builder = pre.builders[0]
        request = spec.BuilderPQRegistrationRequest(
            source_address=builder.execution_address,
            builder_pubkey=builder.pubkey,
            pq_data=b"\x33" * 36,
        )
        post = pre.copy()
        post.builder_pq_registrations.append(
            spec.BuilderPQRegistration(
                builder_pubkey=builder.pubkey, pq_data=request.pq_data, slot=pre.slot
            )
        )

    dumper = Dumper()
    for name, value in (("pre", pre), (handler, request), ("post", post)):
        dumper.dump_ssz(tmp_path, name, value.encode_bytes())
    state_transition.run_test(
        VectorCase("minimal", "heze", "operations", handler, "main", tmp_path)
    )


@pytest.mark.parametrize("case_type", ["processing", "blocks"])
@pytest.mark.parametrize("direction", ["overflow", "underflow"])
def test_invalid_transition_accepts_uint64_range_error(case_type, direction):
    spec = spec_targets["minimal"]["gloas"]

    def process(*args, **kwargs):
        if direction == "overflow":
            return spec.Uint64((1 << 64) - 1) + 1
        return spec.Uint64(0) - 1

    if case_type == "processing":
        state_transition.run_processing_case(process, None, None, None)
    else:

        class BlockSpec:
            state_transition = staticmethod(process)

        state_transition.run_sanity_blocks_case(BlockSpec, None, [object()], None)


def test_invalid_transition_does_not_hide_other_ssz_errors():
    def process(state):
        raise SSZValueError(ValueFault.NOT_A_BIT, value=2)

    with pytest.raises(SSZValueError, match="boolean"):
        state_transition.run_processing_case(process, None, None, None)


def test_valid_transition_does_not_hide_uint64_range_error():
    def process(state):
        spec = spec_targets["minimal"]["gloas"]
        return spec.Uint64(0) - 1

    with pytest.raises(SSZValueError):
        state_transition.run_processing_case(process, None, None, object())


@pytest.mark.parametrize(
    ("runner", "handler"),
    [("epoch_processing", "pending_deposits_churn"), ("operations", "voluntary_exit_churn")],
)
def test_replay_churn_handler_aliases(tmp_path, runner, handler):
    spec = spec_targets["minimal"]["gloas"]
    pre = create_genesis_state(spec, [spec.MAX_EFFECTIVE_BALANCE] * 64, spec.MAX_EFFECTIVE_BALANCE)
    vectors = {"pre": pre}
    if runner == "operations":
        pre.slot = spec.Slot(int(spec.config.SHARD_COMMITTEE_PERIOD) * int(spec.SLOTS_PER_EPOCH))
        operation = prepare_signed_exits(spec, pre, [0])[0]
        vectors["voluntary_exit"] = operation
    post = pre.copy()
    if runner == "operations":
        spec.process_voluntary_exit(post, operation)
    else:
        spec.process_pending_deposits(post)
    vectors["post"] = post
    for name, value in vectors.items():
        (tmp_path / f"{name}.ssz_snappy").write_bytes(snappy.compress(value.encode_bytes()))

    state_transition.run_test(VectorCase("minimal", "gloas", runner, handler, "main", tmp_path))


@pytest.mark.parametrize(
    ("steps", "expected_error"),
    [
        ([], None),
        ([{"unknown": True}], "Unsupported step: .*unknown"),
        ([{"checks": {"unknown": True}}], "Unsupported check: unknown"),
    ],
    ids=["valid", "unsupported_step", "unsupported_check"],
)
def test_fork_choice_replay_restores_bls(tmp_path, steps, expected_error):
    spec = spec_targets["minimal"]["phase0"]
    state = create_genesis_state(
        spec, [spec.MAX_EFFECTIVE_BALANCE] * 64, spec.MAX_EFFECTIVE_BALANCE
    )
    block = spec.BeaconBlock(state_root=state.hash_tree_root())
    for name, value in (("anchor_state", state), ("anchor_block", block)):
        (tmp_path / f"{name}.ssz_snappy").write_bytes(snappy.compress(value.encode_bytes()))
    (tmp_path / "meta.yaml").write_text(f"bls_setting: {int(not bls.bls_active)}\n")
    Dumper().dump_data(tmp_path, "steps", steps)
    original = bls.bls_active
    case = VectorCase("minimal", "phase0", "fork_choice", "handler", "main", tmp_path)
    if expected_error is not None:
        with pytest.raises(ValueError, match=expected_error):
            fork_choice.run_test(case)
    else:
        fork_choice.run_test(case)
    assert bls.bls_active == original


@pytest.mark.parametrize("reference", [None, "unrelated", "../pow_block_1", "pow_block_dir/file"])
def test_replay_rejects_invalid_pow_block_reference(tmp_path, reference):
    spec = spec_targets["minimal"]["bellatrix"]
    state = create_genesis_state(
        spec, [spec.MAX_EFFECTIVE_BALANCE] * 64, spec.MAX_EFFECTIVE_BALANCE
    )
    _, anchor = get_genesis_forkchoice_store_and_block(spec, state)
    dumper = Dumper()
    dumper.dump_ssz(tmp_path, "anchor_state", state.encode_bytes())
    dumper.dump_ssz(tmp_path, "anchor_block", anchor.encode_bytes())
    dumper.dump_data(tmp_path, "steps", [{"pow_block": reference}])
    case = VectorCase("minimal", "bellatrix", "fork_choice", "on_merge_block", "main", tmp_path)
    with pytest.raises(ValueError, match="Invalid pow_block_ reference"):
        fork_choice.run_test(case)


def test_rejects_part_symlink_outside_case(tmp_path):
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    spec = spec_targets["minimal"]["bellatrix"]
    Dumper().dump_ssz(tmp_path, "pow_block_1", spec.PowBlock().encode_bytes())
    (case_dir / "pow_block_1.ssz_snappy").symlink_to(tmp_path / "pow_block_1.ssz_snappy")
    with pytest.raises(ValueError, match="Invalid pow_block_ reference"):
        fork_choice._read_part(case_dir, "pow_block_1", "pow_block_", spec.PowBlock)


def _blob_case(tmp_path, fork):
    kzg.load_trusted_setup()
    spec = spec_targets["minimal"][fork]
    dumper = Dumper()
    if fork == "gloas":
        # With the preset's longer slots the block would arrive too early.
        overrides = {"SLOT_DURATION_MS": 3000, "GLOAS_FORK_EPOCH": 0}
        spec, _ = spec_with_config_overrides(get_copy_of_spec(spec), overrides)
        dumper.dump_cfg(tmp_path, "config", overrides)
    state = create_genesis_state(
        spec, [spec.MAX_EFFECTIVE_BALANCE] * 64, spec.MAX_EFFECTIVE_BALANCE
    )
    _, anchor = get_genesis_forkchoice_store_and_block(spec, state)
    dumper.dump_ssz(tmp_path, "anchor_state", state.encode_bytes())
    dumper.dump_ssz(tmp_path, "anchor_block", anchor.encode_bytes())
    block, blobs, _, proofs = build_block_with_blobs_for_next_slot(spec, state)
    if fork == "gloas":
        commit_bid_to_execution_payload(spec, state, block)
    signed = state_transition_and_sign_block(spec, state, block)
    dumper.dump_ssz(tmp_path, "block_1", signed.encode_bytes())
    steps = [
        {"tick": int(spec.compute_time_at_slot(state.genesis_time, block.slot))},
        {"block": "block_1"},
    ]
    if fork == "gloas":
        envelope = build_signed_execution_payload_envelope(
            spec, state, signed.message.hash_tree_root(), signed
        )
        dumper.dump_ssz(tmp_path, "execution_payload_envelope_1", envelope.encode_bytes())
        steps.append({"execution_payload": "execution_payload_envelope_1"})
    case = VectorCase("minimal", fork, "fork_choice", "on_block", "main", tmp_path)
    return case, steps, signed, blobs, proofs


@pytest.mark.parametrize("fork", ["deneb", "electra"])
def test_replay_uses_serialized_blob_proofs(tmp_path, fork):
    case, steps, _, blobs, proofs = _blob_case(tmp_path, fork)
    spec = spec_targets["minimal"][fork]
    original = spec.retrieve_blobs_and_proofs
    dumper = Dumper()
    dumper.dump_ssz(tmp_path, "blobs_1", spec.Blobs(data=blobs).encode_bytes())
    steps[1].update(blobs="blobs_1", proofs=[encode_hex(proofs[0])])
    dumper.dump_data(tmp_path, "steps", steps)
    fork_choice.run_test(case)

    # A correct proof must not pass a negative vector through an unrelated rejection.
    steps[1]["valid"] = False
    dumper.dump_data(tmp_path, "steps", steps)
    with pytest.raises(AssertionError, match="expected an assertion error, but got none"):
        fork_choice.run_test(case)
    steps[1]["proofs"] = [encode_hex(spec.KZGProof())]
    dumper.dump_data(tmp_path, "steps", steps)
    fork_choice.run_test(case)
    steps[1]["proofs"] = ["0x01"]
    dumper.dump_data(tmp_path, "steps", steps)
    with pytest.raises(SSZValueError):
        fork_choice.run_test(case)
    assert spec.retrieve_blobs_and_proofs is original


@pytest.mark.parametrize("fork", ["fulu", "gloas"])
def test_replay_uses_serialized_columns(tmp_path, fork):
    case, steps, signed, blobs, _ = _blob_case(tmp_path, fork)
    spec = spec_targets["minimal"][fork]
    sidecar = get_data_column_sidecars(spec, signed, blobs)[0]
    dumper = Dumper()
    steps[1]["columns"] = ["column_1"]
    dumper.dump_data(tmp_path, "steps", steps)
    with pytest.raises(FileNotFoundError, match="column_1"):
        fork_choice.run_test(case)
    dumper.dump_ssz(tmp_path, "column_1", sidecar.encode_bytes())
    fork_choice.run_test(case)

    # Availability is checked on the block in Fulu and on the envelope in Gloas.
    steps[-1]["valid"] = False
    dumper.dump_data(tmp_path, "steps", steps)
    with pytest.raises(AssertionError, match="expected an assertion error, but got none"):
        fork_choice.run_test(case)
    sidecar.kzg_proofs[0] = spec.KZGProof()
    dumper.dump_ssz(tmp_path, "column_1", sidecar.encode_bytes())
    fork_choice.run_test(case)
    steps[1]["columns"] = []
    dumper.dump_data(tmp_path, "steps", steps)
    fork_choice.run_test(case)
    del steps[1]["columns"]
    dumper.dump_data(tmp_path, "steps", steps)
    with pytest.raises(AssertionError, match="expected an assertion error, but got none"):
        fork_choice.run_test(case)


@pytest.mark.parametrize("initial_bls_active", [False, True])
@pytest.mark.parametrize("valid_signature", [False, True])
@pytest.mark.parametrize("bls_setting", [None, 0, 1, 2])
def test_state_transition_replay_bls_settings(
    tmp_path, monkeypatch, initial_bls_active, valid_signature, bls_setting
):
    spec = spec_targets["minimal"]["gloas"]
    pre = create_genesis_state(spec, [spec.MAX_EFFECTIVE_BALANCE] * 64, spec.MAX_EFFECTIVE_BALANCE)
    pre.slot = spec.Slot(int(spec.config.SHARD_COMMITTEE_PERIOD) * int(spec.SLOTS_PER_EPOCH))
    monkeypatch.setattr(bls, "bls_active", True)
    operation = prepare_signed_exits(spec, pre, [0])[0]
    post = pre.copy()
    spec.process_voluntary_exit(post, operation)
    if not valid_signature:
        operation.signature = spec.BLSSignature()
    for name, value in (("pre", pre), ("voluntary_exit", operation), ("post", post)):
        (tmp_path / f"{name}.ssz_snappy").write_bytes(snappy.compress(value.encode_bytes()))
    metadata = "{}\n" if bls_setting is None else f"bls_setting: {bls_setting}\n"
    (tmp_path / "meta.yaml").write_text(metadata)
    case = VectorCase("minimal", "gloas", "operations", "voluntary_exit", "main", tmp_path)
    monkeypatch.setattr(bls, "bls_active", initial_bls_active)

    if bls_setting == 1 and not valid_signature:
        with pytest.raises(AssertionError):
            state_transition.run_test(case)
    else:
        state_transition.run_test(case)
    assert bls.bls_active is initial_bls_active


@pytest.fixture(params=["capella", "gloas"])
def configured_exit_case(tmp_path, monkeypatch, request):
    spec = spec_targets["minimal"][request.param]
    overrides = {
        "SHARD_COMMITTEE_PERIOD": 0,
        "MIN_VALIDATOR_WITHDRAWABILITY_DELAY": 3,
        "CAPELLA_FORK_VERSION": b"\x00\x00\xab\xcd",
    }
    configured, output_config = spec_with_config_overrides(get_copy_of_spec(spec), overrides)
    monkeypatch.setattr(bls, "bls_active", True)
    pre = create_genesis_state(
        configured, [configured.MAX_EFFECTIVE_BALANCE] * 64, configured.MAX_EFFECTIVE_BALANCE
    )
    operation = prepare_signed_exits(configured, pre, [0])[0]
    post = pre.copy()
    configured.process_voluntary_exit(post, operation)
    for name, value in (("pre", pre), ("voluntary_exit", operation), ("post", post)):
        (tmp_path / f"{name}.ssz_snappy").write_bytes(snappy.compress(value.encode_bytes()))
    (tmp_path / "meta.yaml").write_text("bls_setting: 1\n")
    case = VectorCase("minimal", request.param, "operations", "voluntary_exit", "main", tmp_path)
    return spec, configured, output_config, overrides, post, case


@pytest.mark.parametrize("full_config", [False, True])
@pytest.mark.parametrize("corrupt_post", [False, True])
def test_state_transition_case_config_is_isolated(configured_exit_case, full_config, corrupt_post):
    spec, configured, output_config, overrides, post, case = configured_exit_case
    original_config = spec.config
    Dumper().dump_cfg(case.test_dir, "config", output_config if full_config else overrides)
    loaded = load_spec(case.preset, case.fork, case.test_dir)
    assert loaded.config == configured.config
    assert hash(loaded.config) == hash(configured.config)
    if corrupt_post:
        post.slot += 1
        (case.test_dir / "post.ssz_snappy").write_bytes(snappy.compress(post.encode_bytes()))
        with pytest.raises(AssertionError):
            state_transition.run_test(case)
    else:
        state_transition.run_test(case)
    assert spec.config is original_config
    assert spec.config.SHARD_COMMITTEE_PERIOD != configured.config.SHARD_COMMITTEE_PERIOD
    # The next replay without config.yaml must use the default committee period.
    (case.test_dir / "config.yaml").unlink()
    with pytest.raises(AssertionError):
        state_transition.run_test(case)


def test_fork_choice_uses_case_fork_epoch(tmp_path):
    spec = spec_targets["minimal"]["gloas"]
    original_config = spec.config
    active, _ = spec_with_config_overrides(get_copy_of_spec(spec), {"GLOAS_FORK_EPOCH": 0})
    state = create_genesis_state(
        active, [active.MAX_EFFECTIVE_BALANCE] * 64, active.MAX_EFFECTIVE_BALANCE
    )
    block = active.BeaconBlock(state_root=state.hash_tree_root())
    ptc = active.get_ptc(state, state.slot)
    message = active.PayloadAttestationMessage(
        validator_index=ptc[0],
        data=active.PayloadAttestationData(
            beacon_block_root=block.hash_tree_root(), slot=state.slot, payload_present=True
        ),
    )
    dumper = Dumper()
    dumper.dump_ssz(tmp_path, "anchor_state", state.encode_bytes())
    dumper.dump_ssz(tmp_path, "anchor_block", block.encode_bytes())
    dumper.dump_ssz(tmp_path, "payload_attestation_message_0", message.encode_bytes())
    vote_check = {
        "block_root": encode_hex(block.hash_tree_root()),
        "votes": [True if index == ptc[0] else None for index in ptc],
    }
    steps = [
        {"payload_attestation_message": "payload_attestation_message_0"},
        {"checks": {"payload_timeliness_vote": vote_check}},
    ]
    dumper.dump_data(tmp_path, "steps", steps)
    case = VectorCase(
        "minimal", "gloas", "fork_choice", "on_payload_attestation_message", "main", tmp_path
    )

    # The slot-zero message requires Gloas to be active at genesis.
    dumper.dump_cfg(tmp_path, "config", {"GLOAS_FORK_EPOCH": 0})
    fork_choice.run_test(case)
    dumper.dump_cfg(tmp_path, "config", {"GLOAS_FORK_EPOCH": 1})
    with pytest.raises(AssertionError):
        fork_choice.run_test(case)
    (tmp_path / "config.yaml").unlink()
    with pytest.raises(AssertionError):
        fork_choice.run_test(case)
    assert spec.config is original_config


def test_case_config_prevents_unrelated_negative_pass(configured_exit_case):
    spec, _, output_config, _, _, case = configured_exit_case
    original_config = spec.config
    Dumper().dump_cfg(case.test_dir, "config", output_config)
    (case.test_dir / "post.ssz_snappy").unlink()
    # This exit is valid under its case config, so declaring it invalid must fail.
    with pytest.raises(AssertionError, match="expected an assertion error, but got none"):
        state_transition.run_test(case)
    assert spec.config is original_config
