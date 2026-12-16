"""Registry and orchestration for state-transition test providers."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from types import SimpleNamespace
from typing import Any, TYPE_CHECKING

from ruamel.yaml import YAML

from tests.generators.compliance_runners.runner.formats import OPERATION_INPUTS
from tests.generators.compliance_runners.runner.state_transition import load_spec

from .case_format import SUITE_NAME
from .catalog import HANDLERS, Provider, PROVIDERS, RUNNERS

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


PROFILES = ("smoke", "normal", "exceptional", "standard", "max")
_YAML = YAML(typ="safe")


@dataclass(frozen=True)
class LoadedTarget:
    """A provider's coverage side: its target plus profile and validation adapters."""

    TARGET: Any
    build_profile: Callable
    recover: Callable
    validate_case: Callable


def _catalog_provider(name: str) -> Provider:
    provider = next((p for p in PROVIDERS if name in (p.name, p.module)), None)
    if provider is None:
        raise ValueError(f"unknown provider: {name}")
    return provider


def load_target(name: str, *, spec=None) -> LoadedTarget:
    """Load a catalog provider's target by its name or module.

    This never imports a materializer. ``spec`` supplies the default for direct
    recovery/validation calls. Generation and on-disk validation continue to use
    their explicitly selected preset.
    """
    from .declaration_coverage import coverage_profiles  # noqa: PLC0415
    from .declaration_validation import target_validator  # noqa: PLC0415

    provider = _catalog_provider(name)
    target = import_module(f".{provider.module}.target", __package__).TARGET
    if spec is None:
        spec = import_module("eth_consensus_specs.gloas.minimal")
    if provider.runner == "sanity":
        operation_name, operation_type = (
            ("blocks_0", "SignedBeaconBlock") if provider.handler == "blocks" else ("slots", None)
        )
    else:
        operation_name, operation_type = OPERATION_INPUTS.get(provider.handler, (None, None))
    recover, validate_case = target_validator(
        target,
        operation_name=operation_name,
        operation_type=operation_type,
        spec=lambda: spec,
        require_post=provider.require_post,
    )
    return LoadedTarget(target, coverage_profiles(target), recover, validate_case)


def load_materializer(name: str) -> Any:
    """Load the materializer class for a catalog provider's name or module."""
    provider = _catalog_provider(name)
    module = provider.materializer_module or provider.module
    return import_module(f".{module}.materializer", __package__).MATERIALIZER


RUNNER_BY_HANDLER = {
    handler: runner for runner, handlers in RUNNERS.items() for handler in handlers
}


def _spec_for_case(case_dir: Path) -> Any:
    """Load the preset encoded by a generated case's directory layout."""
    for parent in case_dir.parents:
        if parent.name in ("minimal", "mainnet"):
            return load_spec(parent.name, "gloas", case_dir)
    raise ValueError(f"could not determine preset for case: {case_dir}")


def validate_cases(
    test_dir: Path,
    handler: str,
    validate_case: Any | dict[str, Any],
    selected_cases: set[str] | None = None,
) -> int:
    """Run a handler validator over its materialized reference-test cases."""
    phase = RUNNER_BY_HANDLER[handler]
    case_dirs = sorted(test_dir.glob(f"**/{phase}/{handler}/{SUITE_NAME}/case_*"))
    if selected_cases is not None:
        case_dirs = [case_dir for case_dir in case_dirs if case_dir.name in selected_cases]
    if not case_dirs:
        suffix = " matching the requested cases" if selected_cases is not None else ""
        print(f"No cases found under {test_dir}{suffix}")
        return 1

    total_mm = total_err = 0
    for case_dir in case_dirs:
        case_spec = _spec_for_case(case_dir)
        dimensions = _YAML.load((case_dir / "dimensions.yaml").read_text())
        test_provider = dimensions.get("test_provider")
        if isinstance(validate_case, dict):
            if test_provider not in validate_case:
                print(f"{case_dir.name}: FAIL  [unknown test provider {test_provider!r}]")
                total_err += 1
                continue
            case_validate = validate_case[test_provider]
        else:
            case_validate = validate_case
        checks = case_validate.for_spec(case_spec, case_dir)
        mismatches = [check for check in checks if check.status == "mismatch"]
        total_mm += len(mismatches)
        status = "OK" if not mismatches else "FAIL"
        outcome = next((check.claimed for check in checks if check.dimension == "outcome"), None)
        if outcome is None:
            accepted = next(
                (check.claimed for check in checks if check.dimension == "accepted"), None
            )
            outcome = "ACCEPT" if accepted is True else "REJECT" if accepted is False else "?"
        print(f"{case_dir.name}: {status}  [{outcome}]")
        for check in mismatches:
            print(f"    dim {check.dimension}: claimed={check.claimed!r} actual={check.actual!r}")

    print()
    if total_mm or total_err:
        print(f"FAILED: {total_mm} dimension mismatch(es), {total_err} provider error(s)")
        return 1
    print(f"PASSED: {len(case_dirs)} cases, all dimensions consistent")
    return 0


def discover_handlers(test_dir: Path) -> list[str]:
    candidates = []
    for phase in ("operations", "epoch_processing", "sanity"):
        for handler in HANDLERS:
            if list(test_dir.glob(f"**/{phase}/{handler}/**/case_*")):
                candidates.append((phase, handler))
    if not candidates:
        raise ValueError(f"could not discover a state-transition handler under {test_dir}")
    return [handler for _, handler in candidates]


def providers_for(handler: str) -> tuple[Provider, ...]:
    """Return all providers registered for ``handler``."""
    providers = tuple(provider for provider in PROVIDERS if provider.handler == handler)
    if not providers:
        raise ValueError(f"no providers registered for handler: {handler}")
    return providers


def _materialize_provider(
    provider: Provider,
    profile: str,
    output_dir: Path,
    case_offset: int,
    clean: bool,
    spec: Any,
    preset_name: str,
    seed: int,
) -> tuple[Any, int, str]:
    module = load_target(provider.name)
    materializer = load_materializer(provider.name)(spec, preset_name=preset_name, seed=seed)
    chosen = module.build_profile(profile, spec=materializer.spec)
    reps = [SimpleNamespace(**record) for record in chosen]
    materializer.test_provider = provider.name
    if materializer.runner_name != provider.runner or materializer.handler_name != provider.handler:
        raise ValueError(f"provider metadata does not match materializer: {provider.name}")
    generated = materializer.materialize_reps(
        output_dir, reps, case_offset=case_offset, clean=clean
    )
    return module.validate_case, generated, materializer.fork_name


def materialize_handler(
    handler: str,
    profile: str,
    output_dir: Path,
    spec: Any | None = None,
    preset_name: str = "minimal",
    seed: int = 0,
) -> int:
    """Materialize and validate all providers registered for ``handler``."""
    if profile not in PROFILES:
        raise ValueError(f"unknown profile: {profile}")
    if spec is None:
        spec = import_module(f"eth_consensus_specs.gloas.{preset_name}")
    providers = providers_for(handler)
    case_offset = 0
    for provider_index, provider in enumerate(providers):
        print(f"Materializing '{profile}' test vectors for '{handler}' from '{provider.name}'")
        validate_case, generated, fork_name = _materialize_provider(
            provider,
            profile,
            output_dir,
            case_offset,
            clean=provider_index == 0,
            spec=spec,
            preset_name=preset_name,
            seed=seed,
        )
        selected_cases = {
            f"case_{index:04d}" for index in range(case_offset, case_offset + generated)
        }
        case_offset += generated
        if generated:
            print(f"Validating cases from '{provider.name}'")
            generated_preset_dir = output_dir / preset_name / fork_name
            if validate_cases(
                generated_preset_dir, handler, validate_case, selected_cases=selected_cases
            ):
                raise RuntimeError(f"validation failed for provider: {provider.name}")
    return case_offset


def validate_handler(
    test_dir: Path,
    handler: str,
    selected_cases: set[str] | None = None,
) -> int:
    """Validate all providers registered for ``handler``."""
    validators = {}
    for provider in providers_for(handler):
        validators[provider.name] = load_target(provider.name).validate_case
    return validate_cases(test_dir, handler, validators, selected_cases)


def run(
    handler: str,
    comptests_output: Path,
    profile: str = "standard",
    preset_name: str = "minimal",
    seed: int | None = None,
) -> int:
    spec = import_module(f"eth_consensus_specs.gloas.{preset_name}")
    handlers = HANDLERS if handler == "all" else (handler,)
    seed = seed if seed is not None else 0
    for current_handler in handlers:
        materialize_handler(current_handler, profile, comptests_output, spec, preset_name, seed)
    return 0
