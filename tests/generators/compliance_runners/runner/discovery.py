"""Discover supported vector formats independently of their generators."""

from pathlib import Path
from typing import NamedTuple

from eth_consensus_specs.test.helpers.specs import spec_targets

from .io import read_yaml

RUNNER_KINDS = {
    "operations": "state_transition",
    "epoch_processing": "state_transition",
    "sanity": "state_transition",
    "fork_choice": "fork_choice",
    "fork_choice_compliance": "fork_choice",
}


class VectorCase(NamedTuple):
    preset: str
    fork: str
    runner: str
    handler: str
    suite: str
    test_dir: Path

    @property
    def kind(self):
        return RUNNER_KINDS[self.runner]

    @property
    def id(self):
        return "::".join((*self[:5], self.test_dir.name))


def _subdirectories(path: Path, on_error) -> list[Path]:
    try:
        return sorted(child for child in path.iterdir() if child.is_dir())
    except FileNotFoundError:
        return []
    except OSError as exc:
        if on_error is not None:
            on_error(path, exc)
        return []


def _case_directories(fork_dir: Path, on_error):
    """Yield ``(runner, handler, suite, case_dir)`` under one preset/fork directory."""
    for runner_dir in _subdirectories(fork_dir, on_error):
        for handler_dir in _subdirectories(runner_dir, on_error):
            for suite_dir in _subdirectories(handler_dir, on_error):
                for case_dir in _subdirectories(suite_dir, on_error):
                    yield runner_dir.name, handler_dir.name, suite_dir.name, case_dir


def gather_tests(tests_dir, *, kind=None, on_error=None):
    """Yield the vector cases under ``tests_dir`` in a stable order.

    ``on_error(path, exc)`` is called for each directory that exists but cannot be
    read; without it, such directories are skipped silently.
    """
    if kind not in (None, "state_transition", "fork_choice"):
        raise ValueError(f"Unknown vector kind: {kind}")
    if isinstance(tests_dir, (list, tuple)):
        for path in tests_dir:
            yield from gather_tests(path, kind=kind, on_error=on_error)
        return

    tests_path = Path(tests_dir)
    roots = (
        [tests_path]
        if any((tests_path / preset).is_dir() for preset in spec_targets)
        else sorted(tests_path.glob("*/reftests"))
    )
    for root in roots:
        for preset in sorted(spec_targets):
            for fork in sorted(spec_targets[preset]):
                for runner, handler, suite, directory in _case_directories(
                    root / preset / fork, on_error
                ):
                    manifest_path = directory / "manifest.yaml"
                    if manifest_path.exists():
                        manifest = read_yaml(manifest_path)
                        runner, handler, suite = (
                            manifest[key] for key in ("runner", "handler", "suite")
                        )
                    case_kind = RUNNER_KINDS.get(runner)
                    if case_kind is None or (kind is not None and case_kind != kind):
                        continue
                    yield VectorCase(preset, fork, runner, handler, suite, directory)


def select_tests(tests, start=None, limit=None):
    if start is not None:
        tests = tests[start:]
    if limit is not None:
        tests = tests[:limit]
    return tests
