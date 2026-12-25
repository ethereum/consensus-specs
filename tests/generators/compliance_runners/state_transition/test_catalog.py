"""The provider catalog is the single source of providers, handlers, and runners."""

from collections import Counter
from pathlib import Path

from eth_consensus_specs.gloas import minimal as spec
from tests.generators.compliance_runners.state_transition.catalog import (
    find_provider,
    HANDLERS,
    processor_for,
    PROVIDERS,
    RUNNER_BY_HANDLER,
)
from tests.generators.compliance_runners.state_transition.evaluation.cli import (
    group_definitions,
    resolve_group,
)

PACKAGE_DIR = Path(__file__).resolve().parent


def test_every_target_directory_is_cataloged():
    on_disk = {path.parent.name for path in PACKAGE_DIR.glob("*/target.py")}
    assert on_disk == {provider.module for provider in PROVIDERS}


def test_provider_lookup_is_unambiguous():
    names = Counter(provider.name for provider in PROVIDERS)
    modules = Counter(provider.module for provider in PROVIDERS)
    assert not [name for name, count in names.items() if count > 1]
    assert not [module for module, count in modules.items() if count > 1]
    for provider in PROVIDERS:
        assert find_provider(provider.name) is provider
        assert find_provider(provider.module) is provider


def test_each_handler_has_one_runner():
    for handler in HANDLERS:
        runners = {p.runner for p in PROVIDERS if p.handler == handler}
        assert runners == {RUNNER_BY_HANDLER[handler]}, handler


def test_every_handler_names_an_existing_processor():
    for handler in HANDLERS:
        assert callable(getattr(spec, processor_for(handler))), handler


def test_every_group_resolves_to_cataloged_handlers():
    definitions = group_definitions()
    assert set(resolve_group("all", definitions)) == set(HANDLERS)
    for name in definitions:
        assert resolve_group(name, definitions)
