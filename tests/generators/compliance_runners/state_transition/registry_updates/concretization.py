"""Concrete validator plans for registry-updates coverage cases."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from tests.generators.compliance_runners.state_transition.concretization import (
    ConcretizationStrategy,
)

if TYPE_CHECKING:
    from random import Random


VALIDATOR_COUNT = 64
REQUESTED_BRANCHES = (
    "queues_validator",
    "ejects_validator",
    "activates_validator",
    "leaves_validator_unchanged",
)


class ManualConcretizer:
    def concretize(self, abstract_case: Any, spec: Any, rng: Random) -> dict[str, Any]:
        enabled = [name for name in REQUESTED_BRANCHES if getattr(abstract_case, name)]
        # Keep the background validators active, including in ejection-only cases.
        background = (
            "leaves_validator_unchanged"
            if abstract_case.leaves_validator_unchanged
            else "ejects_validator"
        )
        branches = [background] * VALIDATOR_COUNT
        for index, name in zip(
            rng.sample(range(VALIDATOR_COUNT), len(enabled)), enabled, strict=True
        ):
            branches[index] = name
        return {"branches": branches}


STRATEGY = ConcretizationStrategy("manual", ManualConcretizer())
