"""Regression checks for process_operations coverage claims."""

from shutil import copyfile, copytree
from types import SimpleNamespace

from eth_consensus_specs.gloas import minimal as spec
from tests.generators.compliance_runners.state_transition.evaluation.coverage_dsl import score
from tests.generators.compliance_runners.state_transition.evaluation.declarations import (
    BoundFormula,
    fix,
)
from tests.generators.compliance_runners.state_transition.evaluation.score_vectors import (
    load_observations,
)
from tests.generators.compliance_runners.state_transition.provider import load_target

from .materializer import OperationsMaterializer
from .target import TARGET

validate_case = load_target("operations").validate_case


def _write_case(tmp_path, **obligation):
    target = TARGET.for_spec(spec)
    completed = BoundFormula(target, fix(**obligation)).generation_obligations()
    assert len(completed) == 1
    materializer = OperationsMaterializer(spec)
    materializer.test_provider = "process_operations"
    materializer.materialize_reps(tmp_path, [SimpleNamespace(**dict(next(iter(completed))))])
    return tmp_path / "minimal/gloas/sanity/blocks/pyspec_tests/case_0000"


def test_requested_acceptance_survives_failed_materialization(tmp_path, monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("simulated transition failure")

    monkeypatch.setattr(spec, "process_operations", reject)
    monkeypatch.setattr(OperationsMaterializer, "_parent_state", OperationsMaterializer._genesis)
    case_dir = _write_case(tmp_path, operation_list="empty", accepted=True)

    checks = validate_case(case_dir)
    assert any(
        check.dimension == "accepted" and check.claimed is True and check.actual is False
        for check in checks
    )


def test_validator_checks_post_state_presence(tmp_path):
    case_dir = _write_case(tmp_path, operation_list="empty", accepted=True)
    (case_dir / "post.ssz_snappy").unlink()

    checks = validate_case(case_dir)
    assert any(check.dimension == "accepted" and check.status == "mismatch" for check in checks)


def test_zero_tail_signature_predicts_rejection(tmp_path):
    case_dir = _write_case(
        tmp_path, operation_list="voluntary_exits", list_size="full", zero_tail_signature=True
    )

    checks = validate_case(case_dir)
    assert all(check.status == "ok" for check in checks)


def test_smoke_requires_expected_acceptance():
    target = TARGET.for_spec(spec)
    cases = load_target("operations").build_profile("smoke", spec=spec)
    formula = target.profiles["smoke"]
    accepted = [dict(case, accepted=True) for case in cases]
    rejected = [dict(case, accepted=False) for case in cases]
    assert score(target, accepted, formula).covered == 1
    assert score(target, rejected, formula).covered == 6
    assert score(target, accepted, target.profiles["standard"]).covered == 1


def test_rejected_sequence_is_not_a_rejected_first_block(tmp_path):
    case = _write_case(tmp_path, operation_list="empty", accepted=True)
    sequence = copytree(case, case.with_name("case_0001"))
    # Repeating the same signed block fails at the second transition.
    copyfile(sequence / "blocks_0.ssz_snappy", sequence / "blocks_1.ssz_snappy")
    (sequence / "meta.yaml").write_text("blocks_count: 2\nbls_setting: 1\n")
    (sequence / "post.ssz_snappy").unlink()
    target = TARGET.for_spec(spec)
    observations = load_observations([tmp_path], target, "minimal")
    assert [target.record(o)["accepted"] for o in observations] == [True]
