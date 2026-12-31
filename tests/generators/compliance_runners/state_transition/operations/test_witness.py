"""Check isolated operation lists against serialized blocks and profile obligations."""

from pathlib import Path

import pytest

from eth_consensus_specs.test.helpers.specs import spec_targets
from tests.generators.compliance_runners.state_transition.case_format import decode
from tests.generators.compliance_runners.state_transition.evaluation.coverage_dsl import score
from tests.generators.compliance_runners.state_transition.evaluation.score_vectors import (
    load_observations,
)
from tests.generators.compliance_runners.state_transition.provider import (
    load_target,
    materialize_handler,
)

from .observation import FIELDS, signature_owner
from .target import TARGET

build_profile = load_target("operations").build_profile


@pytest.mark.parametrize("preset", ["minimal", "mainnet"])
def test_profiles_cover_isolated_lists(preset, tmp_path):
    spec = spec_targets[preset]["gloas"]
    target = TARGET.for_spec(spec)
    expected = {("empty", "empty", True)}
    for field in FIELDS:
        for accepted in (False, True):
            expected.add((field, "single", accepted))
            if getattr(spec.BeaconBlockBody(), field).LIMIT > 1:
                expected.add((field, "full", accepted))

    # The dispatch provider writes additional cases into the same directory.
    materialize_handler("blocks", "max", tmp_path, preset_name=preset, seed=124)
    observations = load_observations([tmp_path], target, preset)
    records = [target.record(o) for o in observations]
    assert len(records) == len(expected)
    assert {(r["operation_list"], r["list_size"], r["accepted"]) for r in records} == expected
    assert all(r["accepted"] is not r["zero_tail_signature"] for r in records)

    bodies = {}
    for observation, record in zip(observations, records, strict=True):
        case = Path(observation["_case"])
        block = decode(case / "blocks_0.ssz_snappy", spec.SignedBeaconBlock)
        if (
            record["operation_list"] == "attestations"
            and record["list_size"] == "full"
            and record["accepted"]
        ):
            pre = decode(case / "pre.ssz_snappy", spec.BeaconState)
            post = decode(case / "post.ssz_snappy", spec.BeaconState)
            seen = set()
            for attestation in block.message.body.attestations:
                participants = set(spec.get_attesting_indices(pre, attestation))
                assert participants - seen
                for index in participants - seen:
                    assert pre.current_epoch_participation[index] == 0
                    assert spec.has_flag(
                        post.current_epoch_participation[index], spec.TIMELY_TARGET_FLAG_INDEX
                    )
                seen.update(participants)
        bodies[record["operation_list"], record["list_size"], record["accepted"]] = (
            block.message.body
        )
    for (field, size, accepted), body in bodies.items():
        if not accepted:
            valid = bodies[field, size, True]
            tail = signature_owner(field, getattr(body, field)[-1])
            assert tail.signature == spec.BLSSignature()
            tail.signature = signature_owner(field, getattr(valid, field)[-1]).signature
            assert body == valid

    for profile, formula in target.profiles.items():
        selected = build_profile(profile, spec=spec)
        assert len(selected) == len({tuple(sorted(r.items())) for r in selected})
        assert all(r in records for r in selected)
        if profile in ("normal", "exceptional"):
            assert all(r["accepted"] == (profile == "normal") for r in selected)
        for cases in (selected, records):
            report = score(target, cases, formula)
            assert report.covered == report.total
            assert not report.unexpected
            assert not report.outcome_mismatches
