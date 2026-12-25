"""Coverage observation abstractions and scoring.

Vector loading and the scoring CLI live in ``score_vectors.py``.

Author specifications with ``declarations.py``; expression trees and conditional
factor enumeration live in the shared state-transition tools.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from .declarations import BoundFormula as Formula, DeclarationTarget as Target


# --- attributes ---------------------------------------------------------------


class _NA:
    def __repr__(self) -> str:
        return "NA"

    def __bool__(self) -> bool:
        raise TypeError("NA has no truth value")


NA = _NA()
Observation = dict[str, Any]

GRANULARITIES = ("predicate", "cmp3", "cmp5")
_OPS: dict[str, Callable[[int], bool]] = {
    "<": lambda d: d < 0,
    "<=": lambda d: d <= 0,
    "==": lambda d: d == 0,
    "!=": lambda d: d != 0,
    ">=": lambda d: d >= 0,
    ">": lambda d: d > 0,
}
_CMP_REPRESENTATIVE = {
    "LT": -1,
    "LT_FAR": -2,
    "LT_1": -1,
    "EQ": 0,
    "GT": 1,
    "GT_1": 1,
    "GT_FAR": 2,
}


# --- factors ------------------------------------------------------------------


@dataclass(frozen=True)
class Factor:
    """A coverage dimension. Its raw observation is stored under ``name``."""

    name: str
    description: str = ""

    def domain(self) -> tuple:
        raise NotImplementedError

    def abstract(self, raw: Any) -> Any:
        raise NotImplementedError

    def value(self, obs: Observation) -> Any:
        raw = obs.get(self.name, NA)
        return NA if raw is NA else self.abstract(raw)

    def holds(self, value: Any) -> bool | None:
        """Truth of the underlying spec predicate for an abstract value, if any."""
        return None


@dataclass(frozen=True)
class Pred(Factor):
    values: tuple = (True, False)

    def domain(self) -> tuple:
        return self.values

    def abstract(self, raw: Any) -> Any:
        return bool(raw)

    def holds(self, value: Any) -> bool | None:
        return bool(value)


@dataclass(frozen=True)
class Cmp(Factor):
    """``lhs op rhs``, observed as the integer ``lhs - rhs``."""

    op: str = ""
    granularity: str = "predicate"
    bounds: tuple = (None, None)

    def __post_init__(self):
        if self.granularity not in GRANULARITIES:
            raise ValueError(f"unknown granularity {self.granularity!r}")

    def domain(self) -> tuple:
        lo, hi = self.bounds
        intervals = {
            "LT_FAR": (None, -2),
            "LT_1": (-1, -1),
            "EQ": (0, 0),
            "GT_1": (1, 1),
            "GT_FAR": (2, None),
            "LT": (None, -1),
            "GT": (1, None),
        }
        buckets = {
            "cmp3": ("LT", "EQ", "GT"),
            "cmp5": ("LT_FAR", "LT_1", "EQ", "GT_1", "GT_FAR"),
        }

        def intersects(value):
            a, b = intervals[value]
            return not (
                (hi is not None and a is not None and hi < a)
                or (lo is not None and b is not None and lo > b)
            )

        if self.granularity == "predicate":
            possible = {
                _OPS[self.op](_CMP_REPRESENTATIVE[v]) for v in buckets["cmp5"] if intersects(v)
            }
            return tuple(v for v in (True, False) if v in possible)
        return tuple(v for v in buckets[self.granularity] if intersects(v))

    def abstract(self, raw: Any) -> Any:
        delta = int(raw)
        g = self.granularity
        if g == "predicate":
            return _OPS[self.op](delta)
        if g == "cmp3":
            return "LT" if delta < 0 else "EQ" if delta == 0 else "GT"
        if delta < -1:
            return "LT_FAR"
        if delta > 1:
            return "GT_FAR"
        return {-1: "LT_1", 0: "EQ", 1: "GT_1"}[delta]

    def holds(self, value: Any) -> bool | None:
        if self.granularity == "predicate":
            return bool(value)
        return _OPS[self.op](_CMP_REPRESENTATIVE[value])

    def far(self, value: Any) -> bool | None:
        """Whether ``value`` denotes ``|lhs - rhs| > 1``; None if unknowable."""
        g = self.granularity
        if g == "predicate":
            return None
        if g == "cmp3":
            return None if value != "EQ" else False
        return value in ("LT_FAR", "GT_FAR")


@dataclass(frozen=True)
class Enum(Factor):
    values: tuple = ()

    def domain(self) -> tuple:
        return self.values

    def abstract(self, raw: Any) -> Any:
        if raw not in self.values:
            raise ValueError(f"{self.name}: {raw!r} not in {self.values}")
        return raw


Assignment = dict[str, Any]
Obligation = frozenset[tuple[str, Any]]
Feasible = Callable[[Assignment], bool]


def _merge(a: Obligation, b: Obligation) -> Obligation | None:
    da, db = dict(a), dict(b)
    for k, v in db.items():
        if k in da and da[k] != v:
            return None
    return frozenset({**da, **db}.items())


def rules(*fns: Feasible) -> Feasible:
    """Conjoin feasibility rules."""

    def feasible(assignment: Assignment) -> bool:
        return all(fn(assignment) for fn in fns)

    return feasible


# --- targets ------------------------------------------------------------------


@dataclass
class Context:
    spec: Any
    pre: Any
    operation: Any
    post: Any
    meta: dict


# --- scoring ------------------------------------------------------------------


@dataclass
class Report:
    profile: str
    comparison_granularities: dict[str, str]
    total: int
    covered: int
    uncovered: list[dict] = field(default_factory=list)
    unexpected: list[dict] = field(default_factory=list)
    outcome_mismatches: list[dict] = field(default_factory=list)

    @property
    def percent(self) -> float | None:
        return round(100 * self.covered / self.total, 2) if self.total else None

    def as_dict(self) -> dict:
        return {
            "profile": self.profile,
            "comparison_granularities": self.comparison_granularities,
            "total": self.total,
            "covered": self.covered,
            "percent": self.percent,
            "uncovered": self.uncovered,
            "unexpected": self.unexpected,
            "outcome_mismatches": self.outcome_mismatches,
        }


def _sorted(obligations: Iterable[Obligation]) -> list[dict]:
    return [dict(sorted(o)) for o in sorted(obligations, key=lambda o: repr(sorted(o)))]


def score(
    target: Target,
    records: Sequence[dict[str, Any]],
    formula: Formula,
    profile: str = "",
) -> Report:
    if target._bound_spec is None:
        raise ValueError("bind the target with for_spec(spec) before scoring")
    wanted = formula.run()
    covered = formula.covered(records)
    unexpected = formula.covered(records, filtered=False) - wanted
    assertions = target.definition.assertions
    mismatches = [
        {
            "record": i,
            "observed_accepted": r[assertions.observed.name],
            "expected_accepted": assertions.evaluate(r, target.bound_constants).expected_accepted,
        }
        for i, r in enumerate(records)
        if assertions is not None and not assertions.agrees(r, target.bound_constants)
    ]
    return Report(
        profile=profile,
        comparison_granularities={
            f.name: f.granularity for f in target.factors if isinstance(f, Cmp)
        },
        total=len(wanted),
        covered=len(covered),
        uncovered=_sorted(wanted - covered),
        unexpected=_sorted(unexpected),
        outcome_mismatches=mismatches,
    )
