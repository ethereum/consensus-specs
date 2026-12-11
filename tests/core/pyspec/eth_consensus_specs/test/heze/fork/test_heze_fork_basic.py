from eth_consensus_specs.test.context import (
    large_validator_set,
    low_balances,
    misc_balances,
    spec_test,
    with_custom_state,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import (
    GLOAS,
    HEZE,
    MINIMAL,
)
from eth_consensus_specs.test.helpers.heze.fork import (
    HEZE_FORK_TEST_META_TAGS,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    next_epoch_via_block,
)
from eth_consensus_specs.test.utils import with_meta_tags


@with_phases(phases=[GLOAS], other_phases=[HEZE])
@spec_test
@with_state
@with_meta_tags(HEZE_FORK_TEST_META_TAGS)
def test_fork_base_state(spec, phases, state):
    yield from run_fork_test(phases[HEZE], state)


@with_phases(phases=[GLOAS], other_phases=[HEZE])
@spec_test
@with_state
@with_meta_tags(HEZE_FORK_TEST_META_TAGS)
def test_fork_next_epoch(spec, phases, state):
    next_epoch(spec, state)
    yield from run_fork_test(phases[HEZE], state)


@with_phases(phases=[GLOAS], other_phases=[HEZE])
@spec_test
@with_state
@with_meta_tags(HEZE_FORK_TEST_META_TAGS)
def test_fork_next_epoch_with_block(spec, phases, state):
    next_epoch_via_block(spec, state)
    yield from run_fork_test(phases[HEZE], state)


@with_phases(phases=[GLOAS], other_phases=[HEZE])
@spec_test
@with_state
@with_meta_tags(HEZE_FORK_TEST_META_TAGS)
def test_fork_many_next_epoch(spec, phases, state):
    for _ in range(3):
        next_epoch(spec, state)
    yield from run_fork_test(phases[HEZE], state)


@with_phases(phases=[GLOAS], other_phases=[HEZE])
@with_custom_state(balances_fn=low_balances, threshold_fn=lambda spec: spec.config.EJECTION_BALANCE)
@spec_test
@with_meta_tags(HEZE_FORK_TEST_META_TAGS)
def test_fork_random_low_balances(spec, phases, state):
    yield from run_fork_test(phases[HEZE], state)


@with_phases(phases=[GLOAS], other_phases=[HEZE])
@with_custom_state(
    balances_fn=misc_balances, threshold_fn=lambda spec: spec.config.EJECTION_BALANCE
)
@spec_test
@with_meta_tags(HEZE_FORK_TEST_META_TAGS)
def test_fork_random_misc_balances(spec, phases, state):
    yield from run_fork_test(phases[HEZE], state)


@with_phases(phases=[GLOAS], other_phases=[HEZE])
@with_presets(
    [MINIMAL],
    reason="mainnet config leads to larger validator set than limit of public/private keys pre-generated",
)
@with_custom_state(
    balances_fn=large_validator_set, threshold_fn=lambda spec: spec.config.EJECTION_BALANCE
)
@spec_test
@with_meta_tags(HEZE_FORK_TEST_META_TAGS)
def test_fork_random_large_validator_set(spec, phases, state):
    yield from run_fork_test(phases[HEZE], state)


@with_phases(phases=[GLOAS], other_phases=[HEZE])
@spec_test
@with_state
@with_meta_tags(HEZE_FORK_TEST_META_TAGS)
def test_fork_unset_deposit_requests_start_index(spec, phases, state):
    # A network that starts at Fulu or later never sets the start index
    state.deposit_requests_start_index = spec.UNSET_DEPOSIT_REQUESTS_START_INDEX
    yield from run_fork_test(phases[HEZE], state)


@with_phases(phases=[GLOAS], other_phases=[HEZE])
@spec_test
@with_state
@with_meta_tags(HEZE_FORK_TEST_META_TAGS)
def test_fork_sets_default_sweep_threshold(spec, phases, state):
    address = b"\x11" * 20
    custom_threshold = (128).to_bytes(2, "little")
    state.validators[0].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + custom_threshold + b"\x00" * 9 + address
    )
    state.validators[1].withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + custom_threshold + b"\x00" * 9 + address
    )

    post_state = yield from run_fork_test(phases[HEZE], state)

    assert post_state.validators[0].withdrawal_credentials[1:3] == (2048).to_bytes(2, "little")
    assert post_state.validators[1].withdrawal_credentials[1:3] == custom_threshold
