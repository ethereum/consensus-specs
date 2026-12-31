"""Load state-transition vectors and score them against a target's profiles.

Run as ``python -m tests.generators.compliance_runners.state_transition.evaluation.score_vectors``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, TYPE_CHECKING

from eth_consensus_specs.test.helpers.specs import spec_targets
from tests.generators.compliance_runners.runner import state_transition as replay
from tests.generators.compliance_runners.runner.discovery import gather_tests
from tests.generators.compliance_runners.runner.io import read_yaml
from tests.generators.compliance_runners.state_transition.catalog import (
    find_provider,
    import_target,
    PROVIDER_NAMES,
    PROVIDERS,
    shares_handler,
)

from .backend_config import BACKENDS
from .coverage_dsl import Cmp, Context, Observation, Report, score

if TYPE_CHECKING:
    from .declarations import DeclarationTarget as Target


# Scoring accepts a provider's catalog name or its module name.
TARGET_CHOICES = tuple(sorted({*PROVIDER_NAMES, *(p.module for p in PROVIDERS)}))


def load_observations(tests: list[Path], target: Target, preset: str) -> list[Observation]:
    spec = spec_targets[preset]["gloas"]
    provider = find_provider(target.name)
    filter_by_provider = shares_handler(provider)
    out = []
    for case in gather_tests(tests, kind="state_transition"):
        if case.handler != provider.handler or case.preset != preset or case.fork != "gloas":
            continue
        if filter_by_provider:
            dimensions_path = Path(case.test_dir) / "dimensions.yaml"
            if dimensions_path.exists():
                dimensions = read_yaml(dimensions_path)
                if dimensions.get("test_provider") != provider.name:
                    continue
        tc = replay.get_test_case(spec, Path(case.test_dir), case.handler)
        if provider.runner == "sanity" and provider.handler == "slots":
            operation = tc["slots"]
        elif provider.runner == "sanity":
            if not tc["blocks"]:
                raise ValueError(f"sanity/blocks vector has no blocks: {case.test_dir}")
            # The vector post-state records the outcome of the entire sequence.
            if len(tc["blocks"]) > 1:
                continue
            operation = tc["blocks"][0]
        else:
            operation = tc["operation"]
        obs = target.observation(Context(spec, tc["pre"], operation, tc["post"], tc["meta"]))
        obs["_case"] = str(case.test_dir)
        out.append(obs)
    if not out:
        raise ValueError(f"no {preset}/gloas vectors for {target.name} under {tests}")
    return out


def describe(target: Target) -> str:
    return target.review()


def _format(report: Report, max_uncovered: int) -> str:
    lines = [
        f"  {report.profile:<14} {report.covered:>5}/{report.total:<5} ({report.percent}%)",
    ]
    for item in report.uncovered[:max_uncovered]:
        lines.append(f"      missing    {item}")
    if len(report.uncovered) > max_uncovered:
        lines.append(f"      ... {len(report.uncovered) - max_uncovered} more")
    for item in report.unexpected:
        lines.append(f"      UNEXPECTED (pruned as infeasible, yet observed) {item}")
    for item in report.outcome_mismatches:
        lines.append(f"      OUTCOME MISMATCH {item}")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Score vectors with a target's coverage profiles")
    parser.add_argument("--tests", type=Path, nargs="+", required=True)
    parser.add_argument("--target", choices=TARGET_CHOICES, default="voluntary_exit")
    parser.add_argument("--preset", choices=("minimal", "mainnet"), default="minimal")
    parser.add_argument("--backend", choices=BACKENDS, help="default: target's declared backend")
    parser.add_argument("--solver", help="MiniZinc solver (default: target's declared solver)")
    parser.add_argument("--profile", action="append", help="default: every profile")
    parser.add_argument("--max-uncovered", type=int, default=10)
    parser.add_argument(
        "--describe",
        action="store_true",
        help="print the bound coverage specification and obligations",
    )
    parser.add_argument("--records", action="store_true", help="dump abstracted records")
    parser.add_argument("--json", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> dict:
    args = parse_args(argv)
    target: Target = import_target(args.target)
    target = target.for_spec(
        spec_targets[args.preset]["gloas"], backend=args.backend, solver=args.solver
    )
    if args.describe:
        print(describe(target))
    observations = load_observations(args.tests, target, args.preset)
    profiles = args.profile or list(target.profiles)
    unknown = set(profiles) - target.profiles.keys()
    if unknown:
        raise SystemExit(f"unknown profile(s) {sorted(unknown)}; have {sorted(target.profiles)}")

    result: dict[str, Any] = {
        "target": target.name,
        "preset": args.preset,
        "vectors": len(observations),
        "aspects": {a.name: [f.name for f in a.factors] for a in target.aspects},
        "comparison_granularities": {
            f.name: f.granularity for f in target.factors if isinstance(f, Cmp)
        },
    }
    print(f"{target.name}/{args.preset}: {len(observations)} vectors")
    records = [target.record(o) for o in observations]
    if args.records:
        for obs, rec in zip(observations, records, strict=True):
            print(f"  {Path(obs['_case']).name}: {rec}")
            if (result_summary := target.assertion_result(rec)) is not None:
                print(
                    f"    expected_accepted={result_summary.expected_accepted}; "
                    f"fault_count={result_summary.fault_count}; "
                    f"failed={result_summary.failed}; unknown={result_summary.unknown}"
                )
    reports = [score(target, records, target.profiles[p], profile=p) for p in profiles]
    result["profiles"] = [r.as_dict() for r in reports]
    for report in reports:
        print(_format(report, args.max_uncovered))
    if args.json:
        args.json.write_text(json.dumps(result, indent=2, default=str) + "\n")
    return result


if __name__ == "__main__":
    main()
