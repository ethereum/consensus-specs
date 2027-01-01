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
    cleared, as in EIP-8530. One below the quorum is only cleared, unless it is
    for the latest block, which the next block can still settle.
    """
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state, range(1, len(state.builders)))
    withdrawal = spec.BuilderPendingWithdrawal(
        fee_recipient=spec.ExecutionAddress(b"\x42" * 20),
        amount=spec.EFFECTIVE_BALANCE_INCREMENT,
        builder_index=0,
    )
    latest = state.latest_block_header.slot % spec.SLOTS_PER_EPOCH
    paid, cleared = (latest + 1) % spec.SLOTS_PER_EPOCH, (latest + 2) % spec.SLOTS_PER_EPOCH
    state.builder_pending_payments[paid] = spec.BuilderPendingPayment(
        weight=spec.get_builder_payment_quorum_threshold(state),
        withdrawal=withdrawal,
    )
    state.builder_pending_withdrawals.append(withdrawal)
    unpaid = spec.BuilderPendingPayment(weight=0, withdrawal=withdrawal)
    # Below the quorum: cleared, not paid
    state.builder_pending_payments[cleared] = unpaid
    # Below the quorum, for the latest block: kept, not paid
    state.builder_pending_payments[latest] = unpaid
    post_state = yield from run_fork_test(phases[IZAR], state)

    post_spec = phases[IZAR]
    assert post_state.builder_pending_payments[paid] == post_spec.BuilderPendingPayment()
    assert post_state.builder_pending_payments[cleared] == post_spec.BuilderPendingPayment()
    assert post_state.builder_pending_payments[latest] == unpaid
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
    state.deposit_balance_to_consume = spec.EFFECTIVE_BALANCE_INCREMENT
    state.builder_pending_withdrawals.append(
        spec.BuilderPendingWithdrawal(
            builder_index=0,
            fee_recipient=spec.ExecutionAddress(b"\x42" * 20),
            amount=spec.MIN_DEPOSIT_AMOUNT,
        )
    )
    state.pending_deposits.append(
        prepare_pending_deposit(spec, 0, spec.EFFECTIVE_BALANCE_INCREMENT, signed=True)
    )
    post_spec = phases[IZAR]
    post_state = yield from run_fork_test(post_spec, state)
    assert len(post_state.validators) == len(state.validators)
    assert post_state.balances[0] == state.balances[0]
    refund = post_state.builder_pending_withdrawals[-1]
    assert refund.fee_recipient == state.pending_deposits[0].withdrawal_credentials[12:]
    assert refund.amount == spec.EFFECTIVE_BALANCE_INCREMENT


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_top_up_refunded_to_validator(spec, phases, state):
    """
    A top-up is refunded to the execution address of its validator, whatever
    its own withdrawal credentials are. They are only used if the validator has
    no execution address.
    """
    register_xmss_pubkeys(spec, state)
    own, other = b"\x0a" * 20, b"\x0b" * 20
    prefix = spec.COMPOUNDING_WITHDRAWAL_PREFIX + bytes(11)
    state.validators[0].withdrawal_credentials = prefix + own
    state.validators[1].withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + bytes(31)
    amounts = [i * spec.EFFECTIVE_BALANCE_INCREMENT for i in range(1, 5)]
    for index, credentials, amount in zip(
        (0, 0, 1, 1), (bytes(32), prefix + other) * 2, amounts, strict=True
    ):
        state.pending_deposits.append(
            prepare_pending_deposit(spec, index, amount, withdrawal_credentials=credentials)
        )

    post_state = yield from run_fork_test(phases[IZAR], state)

    assert [(w.fee_recipient, w.amount) for w in post_state.builder_pending_withdrawals] == [
        (own, amounts[0]),
        (own, amounts[1]),
        (other, amounts[3]),
    ]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_bls_withdrawal_credentials(spec, phases, state):
    """
    No refund is emitted for BLS withdrawal credentials, both for an
    existing validator and for a new one.
    """
    register_xmss_pubkeys(spec, state)
    for index in (0, len(state.validators)):
        state.pending_deposits.append(
            prepare_pending_deposit(
                spec,
                index,
                spec.MIN_ACTIVATION_BALANCE,
                withdrawal_credentials=spec.BLS_WITHDRAWAL_PREFIX + bytes(31),
                signed=True,
            )
        )
    post_state = yield from run_fork_test(phases[IZAR], state)
    assert all(
        w.builder_index != phases[IZAR].BUILDER_INDEX_DEPOSIT_REFUND
        for w in post_state.builder_pending_withdrawals
    )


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
def test_fork_pending_new_validator_deposit(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    new_index = len(state.validators)
    state.pending_deposits.append(
        prepare_pending_deposit(spec, new_index, spec.MIN_ACTIVATION_BALANCE, signed=True)
    )
    yield from run_fork_test(phases[IZAR], state)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_pending_new_validator_deposit_xmss_pubkey(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    post_spec = phases[IZAR]
    new_index = len(state.validators)
    # Nonzero credential padding does not affect the refund address or amount.
    credentials = spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + bytes([64, 0]) + bytes(9) + b"\x05" * 20
    legacy_deposit = prepare_pending_deposit(
        spec,
        new_index,
        spec.MIN_ACTIVATION_BALANCE,
        withdrawal_credentials=credentials,
        signed=True,
    )
    # Both recipient addresses are honored, regardless of the pubkey encoding.
    deposit = prepare_pending_deposit(spec, new_index, spec.EFFECTIVE_BALANCE_INCREMENT)
    deposit.pubkey = post_spec.XMSS_DEPOSIT_PREFIX + bytes(40)
    deposit.withdrawal_credentials = spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + bytes(11) + b"\x66" * 20
    state.pending_deposits.append(deposit)
    state.pending_deposits.append(legacy_deposit)
    post_state = yield from run_fork_test(post_spec, state)
    assert len(post_state.validators) == new_index
    assert [w.fee_recipient for w in post_state.builder_pending_withdrawals[-2:]] == [
        deposit.withdrawal_credentials[12:],
        legacy_deposit.withdrawal_credentials[12:],
    ]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_legacy_vrf_root_zero(spec, phases, state):
    unregistered_index = 0
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    post_spec = phases[IZAR]
    post_state = yield from run_fork_test(post_spec, state)
    assert post_state.validators[unregistered_index].vrf_root == post_spec.VRFRoot()


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_validator_versions(spec, phases, state):
    """
    A validator that did not register gets the version that matches its
    withdrawal credentials, which is the BLS version if their prefix is unknown,
    even if the prefix equals the PQ version. One that registered gets the PQ
    version.
    """
    post_spec = phases[IZAR]
    expected_versions = {
        b"\x00": post_spec.BLS_VALIDATOR_VERSION,
        b"\x01": post_spec.ETH1_VALIDATOR_VERSION,
        b"\x02": post_spec.COMPOUNDING_VALIDATOR_VERSION,
        b"\x03": post_spec.BLS_VALIDATOR_VERSION,
    }
    count = len(expected_versions)
    register_xmss_pubkeys(spec, state, range(count, len(state.validators)))
    for index, prefix in enumerate(expected_versions):
        credentials = prefix + b"\x00" * 11 + b"\x11" * 20
        state.validators[index].withdrawal_credentials = credentials

    post_state = yield from run_fork_test(post_spec, state)

    versions = [validator.version for validator in post_state.validators]
    assert versions[:count] == list(expected_versions.values())
    assert set(versions[count:]) == {post_spec.PQ_VALIDATOR_VERSION}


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
