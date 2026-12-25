"""Registry-update fixtures need active validators for the surrounding epoch processor."""

from random import Random
from types import SimpleNamespace

from eth_consensus_specs.gloas import minimal as spec
from tests.generators.compliance_runners.state_transition.evaluation.coverage_dsl import Context

from .materializer import RegistryUpdatesMaterializer
from .target import TARGET


def test_registry_requires_an_active_branch():
    target = TARGET.for_spec(spec)
    assert not target.feasible({"has_validators": False})
    assert not target.feasible({"leaves_validator_unchanged": False, "ejects_validator": False})


def test_queue_and_activation_can_coexist_with_only_ejected_background_validators():
    materializer = RegistryUpdatesMaterializer(spec)
    materializer.rng = Random(0)
    witness = {
        "has_validators": True,
        "queues_validator": True,
        "activates_validator": True,
        "ejects_validator": True,
        "leaves_validator_unchanged": False,
    }
    _, parts = materializer.materialize_solution(SimpleNamespace(**witness))
    pre = spec.BeaconState.decode_bytes(parts[0][2])
    post = spec.BeaconState.decode_bytes(parts[1][2])
    assert TARGET.record(TARGET.observation(Context(spec, pre, None, post, {}))) == witness
    for epoch in (
        spec.get_previous_epoch(pre),
        spec.get_current_epoch(pre),
        spec.get_current_epoch(pre) + 1,
    ):
        assert len(spec.get_active_validator_indices(pre, epoch)) == len(pre.validators) - 2
