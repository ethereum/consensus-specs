from eth_consensus_specs.test.context import (
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import (
    HEZE,
    IZAR,
)
from eth_consensus_specs.test.helpers.izar.fork import (
    IZAR_FORK_TEST_META_TAGS,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.izar.registrations import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.utils import with_meta_tags


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_unregistered_validator_withdrawable_at_fork_epoch(spec, phases, state):
    """
    A validator that did not register and becomes withdrawable exactly at the
    upgrade epoch is not yet withdrawable, so it waits for the withdrawability
    delay. Its earlier exit epoch is kept.
    """
    exited_index = 0
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    next_epoch(spec, state)
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    state.validators[exited_index].exit_epoch = current_epoch - 1
    state.validators[exited_index].withdrawable_epoch = current_epoch
    post_state = yield from run_fork_test(phases[IZAR], state)

    validator = post_state.validators[exited_index]
    delayed_epoch = (
        post_state.fork.epoch + phases[IZAR].config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert validator.exit_epoch == current_epoch - 1
    assert validator.withdrawable_epoch == delayed_epoch
