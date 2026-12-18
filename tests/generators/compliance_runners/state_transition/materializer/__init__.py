"""Shared helpers for materializing state-transition test vectors."""

from __future__ import annotations

import hashlib
import json
import random
import shutil
from enum import Enum
from typing import Any, ClassVar, TYPE_CHECKING

from eth_consensus_specs.test.context import get_copy_of_spec, spec_with_config_overrides
from eth_consensus_specs.test.helpers.block import sign_block
from eth_consensus_specs.test.utils.dumper import Dumper
from tests.generators.compliance_runners.gen_base.gen_typing import (
    TestCase,
    TestCasePart,
    TestCaseResult,
)
from tests.generators.compliance_runners.gen_base.output import dump_test_case_result
from tests.generators.compliance_runners.state_transition.case_format import SUITE_NAME
from tests.generators.compliance_runners.state_transition.concretization import (
    ConcretizationStrategy,
    concretize,
)
from tests.generators.compliance_runners.state_transition.declaration_coverage import (
    materializer_record,
)

if TYPE_CHECKING:
    from pathlib import Path


def materialize_operation_block(spec, pre, block, *, valid_block=None):
    """Transition and sign a block, omitting the post-state on rejection."""
    post = pre.copy()
    try:
        spec.state_transition(post, spec.SignedBeaconBlock(message=block), validate_result=False)
    except (AssertionError, IndexError):
        if valid_block is not None:
            # Compute the root a client would get by skipping the invalid operations.
            # The header must still commit to the body that the client received.
            post = pre.copy()
            spec.state_transition(
                post, spec.SignedBeaconBlock(message=valid_block), validate_result=False
            )
            post.latest_block_header.body_root = block.body.hash_tree_root()
            block.state_root = post.hash_tree_root()
        post = None
    else:
        block.state_root = post.hash_tree_root()
    return sign_block(spec, pre, block, proposer_index=block.proposer_index), post


class Materializer:
    config_overrides: ClassVar[dict[str, Any]] = {}
    spec: Any
    fork_name: str
    preset_name: str
    runner_name: str
    handler_name: str
    test_provider: str
    rng: random.Random

    def __init__(
        self,
        spec: Any,
        fork_name: str = "gloas",
        preset_name: str = "minimal",
        seed: int = 0,
    ) -> None:
        self.case_config = None
        if self.config_overrides:
            spec, self.case_config = spec_with_config_overrides(
                get_copy_of_spec(spec), self.config_overrides
            )
        self.spec = spec
        self.fork_name = fork_name
        self.preset_name = preset_name
        self.seed = seed

    @classmethod
    def _solution_identity(cls, value: Any) -> Any:
        """Return a canonical, JSON-compatible identity for a model solution.

        Solutions are normally ``SimpleNamespace`` instances created from a
        coverage record, but this also supports nested containers used by
        materializers directly. The identity excludes the generated case
        number so reordering representatives cannot change materialization.
        """
        if value is None or isinstance(value, (bool, int, float, str)):
            return value
        if isinstance(value, Enum):
            return value.name
        if isinstance(value, bytes):
            return {"bytes": value.hex()}
        if isinstance(value, dict):
            return {
                str(key): cls._solution_identity(item)
                for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
            }
        if isinstance(value, (list, tuple)):
            return [cls._solution_identity(item) for item in value]
        if isinstance(value, set):
            return sorted(
                (cls._solution_identity(item) for item in value),
                key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":")),
            )
        if hasattr(value, "__dict__"):
            return {
                str(key): cls._solution_identity(item)
                for key, item in sorted(vars(value).items())
                if not key.startswith("_")
            }
        raise TypeError(f"Cannot derive a stable identity for solution value: {value!r}")

    def _rng_for_solution(self, solution: Any) -> random.Random:
        """Return an RNG keyed by the semantic model solution.

        The seed deliberately excludes the emitted ``case_####`` name so
        providers may add, remove, or reorder representatives safely.
        """
        solution_identity = json.dumps(
            self._solution_identity(solution), sort_keys=True, separators=(",", ":")
        )
        identity = ":".join(
            (
                str(self.seed),
                self.preset_name,
                self.fork_name,
                self.runner_name,
                self.handler_name,
                self.test_provider,
                solution_identity,
            )
        )
        derived_seed = int.from_bytes(hashlib.sha256(identity.encode()).digest()[:16], "big")
        return random.Random(derived_seed)

    def materialize_solution(self, solution: Any) -> tuple[dict, list[TestCasePart]]:
        raise NotImplementedError("Subclasses must implement this method")

    def claimed_record(self, target, solution: Any) -> dict[str, Any]:
        """Encode TARGET dimensions and assertion counts from a complete witness."""
        bound = target.for_spec(self.spec)
        record = materializer_record(bound, vars(solution))
        summary = bound.assertion_result({k: v for k, v in record.items() if v != "NA"})
        if summary is not None:
            if summary.fault_count is None:
                raise ValueError(f"materializer witness has unknown assertions: {summary.unknown}")
            record["fault_count"] = summary.fault_count
        return record

    def write_case(self, dumper: Dumper, output_dir: Path, index: int, solution: Any) -> None:
        case_name = f"case_{index:04d}"
        self.rng = self._rng_for_solution(solution)
        meta, parts = self.materialize_solution(solution)
        if self.case_config is not None:
            parts.append(("config", "cfg", self.case_config))
        claimed = meta.pop("claimed")
        # Some reference-test runners reject the optional debug field.
        meta.pop("description", None)
        test_case = TestCase(
            fork_name=self.fork_name,
            preset_name=self.preset_name,
            runner_name=self.runner_name,
            handler_name=self.handler_name,
            suite_name=SUITE_NAME,
            case_name=case_name,
        )
        test_case.set_output_dir(str(output_dir))
        result = TestCaseResult(test_case=test_case, meta=meta, case_parts=parts)
        dump_test_case_result(result, dumper)
        dimensions = {
            "case": result.test_case.case_name,
            "test_provider": self.test_provider,
            "claimed": claimed,
        }
        dimensions["seed"] = self.seed
        dumper.dump_data(
            result.test_case.dir,
            "dimensions",
            dimensions,
        )

    def materialize_reps(
        self,
        output_dir: Path,
        representatives: list[Any],
        *,
        case_offset: int = 0,
        clean: bool = True,
    ) -> int:
        """Write representatives into a reference-test directory."""
        suite_dir = (
            output_dir
            / self.preset_name
            / self.fork_name
            / self.runner_name
            / self.handler_name
            / SUITE_NAME
        )
        if clean and suite_dir.exists():
            shutil.rmtree(suite_dir)
        dumper = Dumper()
        for index, solution in enumerate(representatives):
            self.write_case(dumper, output_dir, case_offset + index, solution)
        print(f"Generated {len(representatives)} test cases in {output_dir}")
        return len(representatives)


class ConcretizingMaterializer(Materializer):
    """Materializer that concretizes an abstract case before building it."""

    strategy: ConcretizationStrategy

    def materialize_solution(self, abstract_case: Any) -> tuple[dict, list[TestCasePart]]:
        attributes = concretize(self.strategy, abstract_case, self.spec, self.rng)
        return self.materialize_concrete_attributes(abstract_case, attributes)

    def materialize_concrete_attributes(
        self, abstract_case: Any, attributes: dict[str, Any]
    ) -> tuple[dict, list[TestCasePart]]:
        raise NotImplementedError(f"{type(self).__name__} must materialize concrete attributes")
