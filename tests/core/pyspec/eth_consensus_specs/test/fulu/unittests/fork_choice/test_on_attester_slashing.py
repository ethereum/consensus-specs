from eth_consensus_specs.test.context import (
    always_bls,
    spec_test,
    with_config_overrides,
    with_matching_spec_config,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import (
    FULU,
    GLOAS,
    MINIMAL,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    run_on_attester_slashing_with_pre_fork_justified_state,
)


@with_phases(phases=[FULU], other_phases=[GLOAS])
@spec_test
@with_config_overrides({"GLOAS_FORK_EPOCH": 3})
@with_state
@with_matching_spec_config(emitted_fork=GLOAS)
@with_presets([MINIMAL], reason="too slow")
@always_bls
def test_gloas_fork(spec, phases, state):
    run_on_attester_slashing_with_pre_fork_justified_state(spec, phases, state, GLOAS)
