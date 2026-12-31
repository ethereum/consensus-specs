"""The genesis guard still runs inside a committee-backed epoch transition."""

from types import SimpleNamespace

from eth_consensus_specs.gloas import minimal as spec

from .materializer import RewardsAndPenaltiesMaterializer
from .target import TARGET


def test_rewards_guard_preserves_the_active_genesis_registry():
    materializer = RewardsAndPenaltiesMaterializer(spec)
    _, parts = materializer.materialize_solution(SimpleNamespace(after_genesis=False))
    states = {name: spec.BeaconState.decode_bytes(data) for name, _, data in parts}
    pre = states["pre"]
    assert pre == states["post"]
    assert spec.get_active_validator_indices(pre, spec.GENESIS_EPOCH)
    assert spec.get_active_validator_indices(pre, spec.GENESIS_EPOCH + 1)


def test_rewards_require_previous_epoch_eligible_validators_after_genesis():
    assert not TARGET.for_spec(spec).feasible(
        {"after_genesis": True, "has_eligible_validator": False}
    )
