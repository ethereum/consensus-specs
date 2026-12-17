"""On-disk case format shared by materialization and validation.

This module must not import materializers, so validation and scoring can load
targets and observations without the materialization stack.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TYPE_CHECKING

import snappy

if TYPE_CHECKING:
    from pathlib import Path


SUITE_NAME = "pyspec_tests"
# Generators record their claims here; only cases with claims can be validated.
CLAIMS_FILE = "dimensions.yaml"


@dataclass
class Check:
    dimension: str
    claimed: Any
    actual: Any
    status: str


def check_dimensions(claimed: dict, actual: dict) -> list[Check]:
    return [
        Check(
            name,
            value,
            actual.get(name, "<none>"),
            "ok" if actual.get(name, "<none>") == value else "mismatch",
        )
        for name, value in claimed.items()
    ]


def decode(path: Path, sedes: Any) -> Any:
    return sedes.decode_bytes(snappy.decompress(path.read_bytes()))


def claimed_cases(test_dir: Path, runner: str, handler: str) -> list[Path]:
    """Return a handler's case directories that carry claims, in any suite."""
    pattern = f"**/{runner}/{handler}/*/case_*/{CLAIMS_FILE}"
    return sorted(path.parent for path in test_dir.glob(pattern))
