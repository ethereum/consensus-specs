"""Load the preset and fork configuration for a replay case."""

from pathlib import Path

from frozendict import deepfreeze

from eth_consensus_specs.test.context import get_copy_of_spec, spec_with_config_overrides
from eth_consensus_specs.test.helpers.specs import spec_targets

from .io import read_yaml


def load_spec(preset: str, fork: str, test_dir: Path, *, isolate: bool = False):
    """Apply case configuration and isolate callers that install case-specific hooks."""
    spec = spec_targets[preset][fork]
    config_path = test_dir / "config.yaml"
    if not config_path.exists():
        return get_copy_of_spec(spec) if isolate else spec
    overrides = read_yaml(config_path)
    if not isinstance(overrides, dict):
        raise ValueError("config.yaml must contain a configuration mapping")
    for name, default in spec.config._asdict().items():
        if name not in overrides:
            continue
        value = overrides[name]
        # YAML reads unquoted hex byte fields as integers, dropping leading zeros.
        if isinstance(default, bytes) and isinstance(value, int):
            value = value.to_bytes(len(default), "big")
        # Configuration schedules are immutable tuples of immutable records.
        overrides[name] = deepfreeze(value)
    spec, _ = spec_with_config_overrides(get_copy_of_spec(spec), overrides)
    return spec
