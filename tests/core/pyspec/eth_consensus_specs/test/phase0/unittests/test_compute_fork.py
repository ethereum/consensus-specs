from eth_consensus_specs.test.context import (
    single_phase,
    spec_state_test,
    spec_test,
    with_all_phases,
    with_config_overrides,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import GLOAS
from eth_consensus_specs.test.helpers.forks import get_fork_version, get_previous_fork_version


@with_all_phases
@spec_state_test
def test_compute_fork_co_scheduled_at_genesis(spec, state):
    fork = spec.compute_fork(spec.Epoch(0))
    assert fork.previous_version == get_previous_fork_version(spec, spec.fork)
    assert fork.current_version == get_fork_version(spec, spec.fork)
    assert fork.epoch == spec.GENESIS_EPOCH
    assert spec.compute_fork_version(spec.Epoch(0)) == fork.current_version


@with_phases([GLOAS])
@spec_test
@single_phase
@with_config_overrides({"FULU_FORK_EPOCH": 4, "GLOAS_FORK_EPOCH": 4})
def test_compute_fork_co_scheduled_predecessor(spec):
    fork = spec.compute_fork(spec.Epoch(4))
    assert fork.previous_version == spec.config.FULU_FORK_VERSION
    assert fork.current_version == spec.config.GLOAS_FORK_VERSION
    assert fork.epoch == 4
    assert spec.compute_fork_version(spec.Epoch(4)) == fork.current_version
