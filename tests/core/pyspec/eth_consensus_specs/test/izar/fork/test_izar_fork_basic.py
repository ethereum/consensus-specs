from eth_consensus_specs.test.context import (
    default_activation_threshold,
    default_balances_electra,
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
    HEZE,
    IZAR,
    MINIMAL,
)
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.izar.fork import (
    IZAR_FORK_TEST_META_TAGS,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.izar.registrations import (
    register_builder_xmss_pubkeys,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_builder_pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    next_epoch_via_block,
)
from eth_consensus_specs.test.utils import with_meta_tags


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_many_next_epoch(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    for _ in range(3):
        next_epoch(spec, state)
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_custom_state(balances_fn=low_balances, threshold_fn=lambda spec: spec.config.EJECTION_BALANCE)
@spec_test
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_random_low_balances(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_custom_state(
    balances_fn=misc_balances, threshold_fn=lambda spec: spec.config.EJECTION_BALANCE
)
@spec_test
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_random_misc_balances(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets(
    [MINIMAL],
    reason="mainnet config leads to larger validator set than limit of public/private keys pre-generated",
)
@with_custom_state(
    balances_fn=large_validator_set, threshold_fn=lambda spec: spec.config.EJECTION_BALANCE
)
@spec_test
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_random_large_validator_set(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_all_registered(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state)
    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    for index, validator in enumerate(post_state.validators):
        assert post_state.validators[index].pubkey == xmss_pubkeys[index]
        assert post_state.validators[index].vrf_root == get_vrf_root(index)
        assert validator.exit_epoch == post_spec.FAR_FUTURE_EPOCH
    assert len(post_state.builders) > 0
    for index, builder in enumerate(post_state.builders):
        assert post_state.builders[index].pubkey == xmss_builder_pubkeys[index]
        assert builder.withdrawable_epoch == post_spec.FAR_FUTURE_EPOCH


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_builders_not_registered(spec, phases, state):
    """
    A builder that did not register keeps its balance and is exited, as in
    EIP-8530: it is withdrawable at the upgrade epoch.
    """
    register_xmss_pubkeys(spec, state)
    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    assert len(post_state.builders) > 0
    epoch = post_state.fork.epoch
    for index, builder in enumerate(post_state.builders):
        assert builder.balance == state.builders[index].balance
        assert builder.withdrawable_epoch == epoch
        assert post_state.builders[index].pubkey == post_spec.compute_legacy_xmss_pubkey(
            state.builders[index].pubkey
        )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_unregistered_builder_payment_paid(spec, phases, state):
    """
    A settled payment of a builder that did not register is kept, and its
    pending payment that reached the quorum is paid as a withdrawal and
    cleared, as in EIP-8530; one below the quorum is only cleared.
    """
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state, range(1, len(state.builders)))
    withdrawal = spec.BuilderPendingWithdrawal(
        fee_recipient=spec.ExecutionAddress(b"\x42" * 20),
        amount=spec.EFFECTIVE_BALANCE_INCREMENT,
        builder_index=0,
    )
    state.builder_pending_payments[0] = spec.BuilderPendingPayment(
        weight=spec.get_builder_payment_quorum_threshold(state),
        withdrawal=withdrawal,
    )
    state.builder_pending_withdrawals.append(withdrawal)
    # Below the quorum: cleared, not paid
    state.builder_pending_payments[1] = spec.BuilderPendingPayment(weight=0, withdrawal=withdrawal)
    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    assert post_state.builder_pending_payments[0] == post_spec.BuilderPendingPayment()
    assert post_state.builder_pending_payments[1] == post_spec.BuilderPendingPayment()
    assert list(post_state.builder_pending_withdrawals[-2:]) == [withdrawal, withdrawal]
    assert post_state.builders[0].withdrawable_epoch == post_state.fork.epoch


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_registered_builder_payments_kept(spec, phases, state):
    """
    The pending payments of a builder that registered stay in their slots with
    their weight, and none is paid at the upgrade, whether it reached the
    quorum or not. That of a builder that did not register, between them, is
    cleared.
    """
    register_xmss_pubkeys(spec, state)
    registered, unregistered = 0, 1
    register_builder_xmss_pubkeys(spec, state, [registered])
    quorum = spec.get_builder_payment_quorum_threshold(state)
    # The payments of the last slots before the upgrade
    first = spec.SLOTS_PER_EPOCH - 4
    for offset, (builder_index, weight) in enumerate(
        [(registered, quorum), (unregistered, 0), (registered, quorum - 1), (registered, 0)]
    ):
        state.builder_pending_payments[first + offset] = spec.BuilderPendingPayment(
            weight=weight,
            withdrawal=spec.BuilderPendingWithdrawal(
                fee_recipient=spec.ExecutionAddress(b"\x42" * 20),
                amount=(offset + 1) * spec.EFFECTIVE_BALANCE_INCREMENT,
                builder_index=builder_index,
            ),
        )
    pre_payments = list(state.builder_pending_payments)
    pre_withdrawals = list(state.builder_pending_withdrawals)
    post_state = yield from run_fork_test(phases[IZAR], state)

    pre_payments[first + 1] = phases[IZAR].BuilderPendingPayment()
    assert list(post_state.builder_pending_payments) == pre_payments
    assert list(post_state.builder_pending_withdrawals) == pre_withdrawals


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_no_builders(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    state.builders = spec.Builders()
    post_state = yield from run_fork_test(phases[IZAR], state)

    assert len(post_state.builders) == 0


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_builder_shares_validator_pubkey(spec, phases, state):
    """
    A builder and a validator with the same BLS public key keep their own
    XMSS public keys.
    """
    state.builders[0].pubkey = state.validators[0].pubkey
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state)
    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    assert post_state.validators[0].pubkey == xmss_pubkeys[0]
    assert post_state.builders[0].pubkey == xmss_builder_pubkeys[0]
    assert post_state.validators[0].exit_epoch == post_spec.FAR_FUTURE_EPOCH
    assert post_state.builders[0].withdrawable_epoch == post_spec.FAR_FUTURE_EPOCH


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_no_registrations(spec, phases, state):
    # Only the last validators register, one for each slot's PTC
    signers = range(len(state.validators) - spec.SLOTS_PER_EPOCH, len(state.validators))
    register_xmss_pubkeys(spec, state, signers)

    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    epoch = post_spec.get_current_epoch(post_state)
    for index, validator in enumerate(post_state.validators):
        if index in signers:
            continue
        assert index not in post_spec.get_active_validator_indices(post_state, epoch)
        assert validator.exit_epoch == epoch
        assert validator.withdrawable_epoch == (
            epoch + post_spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
        )
        assert post_state.validators[index].pubkey == post_spec.compute_legacy_xmss_pubkey(
            state.validators[index].pubkey
        )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_partially_registered(spec, phases, state):
    registered_indices = range(0, len(state.validators), 2)
    register_xmss_pubkeys(spec, state, registered_indices)
    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    epoch = post_state.fork.epoch
    for index, validator in enumerate(post_state.validators):
        is_registered = index in registered_indices
        assert post_spec.is_active_validator(validator, epoch) == is_registered


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_registrations_out_of_index_order(spec, phases, state):
    """
    Registrations made in an order other than that of the validator indices
    still give each validator its own key.
    """
    register_xmss_pubkeys(spec, state, reversed(range(len(state.validators))))
    post_state = yield from run_fork_test(phases[IZAR], state)

    for index in range(len(post_state.validators)):
        assert post_state.validators[index].pubkey == xmss_pubkeys[index]
        assert post_state.validators[index].vrf_root == get_vrf_root(index)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_slashed_validator_not_registered(spec, phases, state):
    slashed_index = 0
    spec.slash_validator(state, slashed_index)
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    pre_exit_epoch = state.validators[slashed_index].exit_epoch
    pre_withdrawable_epoch = state.validators[slashed_index].withdrawable_epoch
    post_state = yield from run_fork_test(phases[IZAR], state)

    # The slashed validator keeps its exit and withdrawable epochs, so that its
    # slashing penalty is applied on schedule
    validator = post_state.validators[slashed_index]
    assert validator.slashed
    assert validator.exit_epoch == pre_exit_epoch
    assert validator.withdrawable_epoch == pre_withdrawable_epoch


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_slashed_validator_not_registered_late_withdrawable(spec, phases, state):
    """
    A slashed validator that did not register keeps its exit and withdrawable
    epochs even when they are later than the withdrawability delay of the other
    validators that did not register, as after a long exit queue.
    """
    post_spec = phases[IZAR]
    delay = post_spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    slashed_index = 0
    state.earliest_exit_epoch = spec.get_current_epoch(state) + delay
    spec.slash_validator(state, slashed_index)
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    pre_exit_epoch = state.validators[slashed_index].exit_epoch
    pre_withdrawable_epoch = state.validators[slashed_index].withdrawable_epoch
    assert pre_withdrawable_epoch > spec.get_current_epoch(state) + delay
    post_state = yield from run_fork_test(post_spec, state)

    validator = post_state.validators[slashed_index]
    assert validator.slashed
    assert validator.exit_epoch == pre_exit_epoch
    assert validator.withdrawable_epoch == pre_withdrawable_epoch


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_exiting_validator_not_registered(spec, phases, state):
    exiting_index = 0
    spec.initiate_validator_exit(state, exiting_index)
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    pre_withdrawable_epoch = state.validators[exiting_index].withdrawable_epoch
    post_state = yield from run_fork_test(phases[IZAR], state)

    # The exit is brought forward to the fork, and the validator, which was due
    # to become withdrawable before the delay ends, waits for the delay
    validator = post_state.validators[exiting_index]
    delayed_epoch = (
        post_state.fork.epoch + phases[IZAR].config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert pre_withdrawable_epoch < delayed_epoch
    assert validator.exit_epoch == post_state.fork.epoch
    assert validator.withdrawable_epoch == delayed_epoch


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_top_up_deposit(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    state.pending_deposits.append(
        prepare_pending_deposit(spec, 0, spec.EFFECTIVE_BALANCE_INCREMENT, signed=True)
    )
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_top_up_deposit_not_registered(spec, phases, state):
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    state.pending_deposits.append(
        prepare_pending_deposit(spec, 0, spec.EFFECTIVE_BALANCE_INCREMENT, signed=True)
    )
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_top_up_deposits_not_postponed(spec, phases, state):
    slashed, exiting, compounding = 1, 2, 3
    register_xmss_pubkeys(spec, state)
    spec.slash_validator(state, slashed)
    spec.initiate_validator_exit(state, exiting)
    state.validators[compounding].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x66" * 20
    )
    state.deposit_balance_to_consume = spec.EFFECTIVE_BALANCE_INCREMENT
    amounts = {
        slashed: spec.MIN_ACTIVATION_BALANCE,
        exiting: spec.MIN_ACTIVATION_BALANCE,
        compounding: spec.get_activation_churn_limit(state) + spec.MIN_ACTIVATION_BALANCE,
    }
    for index, amount in amounts.items():
        # Not finalized
        deposit = prepare_pending_deposit(spec, index, amount, slot=state.slot + 1)
        state.pending_deposits.append(deposit)
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_new_validator_deposits(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    new_index = len(state.validators)
    first = spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x66" * 20
    second = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x77" * 20
    without_address = spec.BLS_WITHDRAWAL_PREFIX + b"\x88" * 31
    amount = spec.MIN_ACTIVATION_BALANCE
    # The deposits are for the same BLS public key and have no valid signature
    for credentials in (first, second, without_address, first):
        state.pending_deposits.append(
            prepare_pending_deposit(spec, new_index, amount, withdrawal_credentials=credentials)
        )

    post_state = yield from run_fork_test(phases[IZAR], state)

    assert list(post_state.balances)[new_index:] == [2 * amount, amount]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_top_up_deposit_with_bls_credentials(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    credentials = spec.BLS_WITHDRAWAL_PREFIX + b"\x88" * 31
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    state.pending_deposits.append(
        prepare_pending_deposit(spec, 0, amount, withdrawal_credentials=credentials)
    )
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_top_up_deposits_over_epoch_limit(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    for index in range(spec.MAX_PENDING_DEPOSITS_PER_EPOCH + 1):
        state.pending_deposits.append(
            prepare_pending_deposit(spec, index, spec.EFFECTIVE_BALANCE_INCREMENT)
        )
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_custom_state(default_balances_electra, default_activation_threshold)
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_top_up_deposits_after_consolidation(spec, phases, state):
    source, target = 0, 1
    register_xmss_pubkeys(spec, state)
    state.validator_pq_registrations[target].sweep_threshold = 8192
    spec.initiate_validator_consolidation(state, source, target)
    amount = spec.EFFECTIVE_BALANCE_INCREMENT
    for index in (source, target):
        state.pending_deposits.append(prepare_pending_deposit(spec, index, amount))

    post_state = yield from run_fork_test(phases[IZAR], state)

    # The source keeps its top-up, since the consolidation is applied first
    assert post_state.balances[source] == amount


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_new_validator_deposits_with_same_credentials(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    next_epoch(spec, state)
    new_index = len(state.validators)
    credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x66" * 20
    amounts = [spec.MIN_ACTIVATION_BALANCE, spec.EFFECTIVE_BALANCE_INCREMENT]
    for offset, amount in enumerate(amounts):
        # Not finalized
        state.pending_deposits.append(
            prepare_pending_deposit(
                spec,
                new_index + offset,
                amount,
                withdrawal_credentials=credentials,
                slot=state.slot,
            )
        )

    post_state = yield from run_fork_test(phases[IZAR], state)

    assert list(post_state.balances)[new_index:] == amounts


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_new_validator_deposit_with_unknown_credentials(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    new_index = len(state.validators)
    credentials = b"\x03" + b"\x00" * 11 + b"\x66" * 20
    amount = spec.MIN_ACTIVATION_BALANCE
    state.pending_deposits.append(
        prepare_pending_deposit(spec, new_index, amount, withdrawal_credentials=credentials)
    )

    post_state = yield from run_fork_test(phases[IZAR], state)

    assert post_state.validators[new_index].execution_address == b"\x66" * 20


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_next_epoch(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    next_epoch(spec, state)
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_next_epoch_with_block(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    next_epoch_via_block(spec, state)
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_ptc_window_matches_smaller_selection(spec, phases, state):
    """
    The cut PTC window holds, for the epoch before the upgrade, the committees
    that the pre-fork rule draws with ``PTC_SIZE_IZAR`` members.
    """
    register_xmss_pubkeys(spec, state)
    next_epoch(spec, state)
    post_spec = phases[IZAR]
    assert post_spec.PTC_SIZE_IZAR < spec.PTC_SIZE
    post_state = yield from run_fork_test(post_spec, state)

    # The entries of the epoch before the upgrade are cut from Heze's draw
    epoch = spec.get_current_epoch(state) - 1
    start_slot = spec.compute_start_slot_at_epoch(epoch)
    for offset in range(spec.SLOTS_PER_EPOCH):
        slot = spec.Slot(start_slot + offset)
        seed = spec.sha256(
            spec.get_seed(state, epoch, spec.DOMAIN_PTC_ATTESTER) + spec.uint_to_bytes(slot)
        )
        indices = []
        for index in range(spec.get_committee_count_per_slot(state, epoch)):
            indices.extend(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index)))
        expected = spec.compute_balance_weighted_selection(
            state, indices, seed, size=post_spec.PTC_SIZE_IZAR, shuffle_indices=False
        )
        assert list(post_state.ptc_window[offset]) == list(expected)
