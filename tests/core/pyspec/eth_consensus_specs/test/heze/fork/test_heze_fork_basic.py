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
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.heze.fork import (
    HEZE_FORK_TEST_META_TAGS,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.keys import pubkeys
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    next_epoch_via_block,
)
from eth_consensus_specs.test.helpers.withdrawals import prepare_pending_withdrawal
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
def test_fork_with_builder_payment_state(spec, phases, state):
    """
    The upgrade carries the builder payment, withdrawal and pending queue state
    unchanged, where the upgrade to Gloas initializes it and onboards builders
    from pending deposits.
    """
    for payment_index in (0, spec.SLOTS_PER_EPOCH + 1):
        state.builder_pending_payments[payment_index] = spec.BuilderPendingPayment(
            weight=spec.Gwei(payment_index + 1),
            withdrawal=spec.BuilderPendingWithdrawal(
                fee_recipient=spec.ExecutionAddress(b"\x11" * 20),
                amount=spec.Gwei(10**9 + payment_index),
                builder_index=spec.BuilderIndex(0),
            ),
            proposer_index=spec.ValidatorIndex(payment_index),
        )
    state.builder_pending_withdrawals.append(
        spec.BuilderPendingWithdrawal(
            fee_recipient=spec.ExecutionAddress(b"\x22" * 20),
            amount=spec.Gwei(2 * 10**9),
            builder_index=spec.BuilderIndex(2),
        )
    )
    state.payload_expected_withdrawals.append(
        spec.Withdrawal(
            index=spec.WithdrawalIndex(7),
            validator_index=spec.ValidatorIndex(3),
            address=spec.ExecutionAddress(b"\x33" * 20),
            amount=spec.Gwei(3 * 10**9),
        )
    )
    state.next_withdrawal_builder_index = spec.BuilderIndex(3)
    bid = state.latest_execution_payload_bid
    bid.block_hash = spec.Hash32(b"\x44" * 32)
    bid.value = spec.Gwei(4 * 10**9)
    bid.execution_requests_root = spec.Root(b"\x55" * 32)
    spec.initiate_builder_exit(state, spec.BuilderIndex(1))

    # Deposits for new pubkeys: Heze skips the BLS one when it is applied, and
    # the upgrade to Gloas would onboard the builder one
    for index, prefix in (
        (len(state.validators), spec.BLS_WITHDRAWAL_PREFIX),
        (len(state.validators) + 1, spec.BUILDER_WITHDRAWAL_PREFIX),
    ):
        state.pending_deposits.append(
            prepare_pending_deposit(
                spec,
                index,
                spec.MIN_ACTIVATION_BALANCE,
                withdrawal_credentials=prefix + spec.sha256(pubkeys[index])[1:],
                signed=True,
            )
        )
    prepare_pending_withdrawal(spec, state, 4)
    state.pending_consolidations.append(
        spec.PendingConsolidation(
            source_index=spec.ValidatorIndex(5), target_index=spec.ValidatorIndex(6)
        )
    )

    yield from run_fork_test(phases[HEZE], state)
