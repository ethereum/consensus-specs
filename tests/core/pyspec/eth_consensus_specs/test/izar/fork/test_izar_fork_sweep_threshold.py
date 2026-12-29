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
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential_with_balance,
)
from eth_consensus_specs.test.utils import with_meta_tags


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_sweep_threshold_below_effective_balance_raised(spec, phases, state):
    """
    A registered sweep threshold in range but below the validator's effective
    balance is raised to the effective balance.
    """
    index = 0
    effective_balance = 2 * spec.MIN_ACTIVATION_BALANCE
    set_compounding_withdrawal_credential_with_balance(
        spec, state, index, effective_balance=effective_balance
    )
    register_xmss_pubkeys(spec, state)
    threshold = spec.MIN_ACTIVATION_BALANCE + spec.EFFECTIVE_BALANCE_INCREMENT
    assert threshold < effective_balance
    state.validator_pq_registrations[index].sweep_threshold = (
        threshold // spec.EFFECTIVE_BALANCE_INCREMENT
    )
    post_state = yield from run_fork_test(phases[IZAR], state)

    assert post_state.validators[index].max_effective_balance == effective_balance
