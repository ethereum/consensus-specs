from eth_consensus_specs.test.context import (
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import (
    HEZE,
    PQ,
)
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_builder_pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.fork import (
    PQ_FORK_TEST_META_TAGS,
    register_builder_xmss_pubkeys,
    register_xmss_pubkeys,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.state import (
    next_epoch,
    next_epoch_via_block,
)
from eth_consensus_specs.test.utils import with_meta_tags


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_all_registered(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state)
    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    for index, validator in enumerate(post_state.validators):
        assert post_state.validators[index].pubkey == xmss_pubkeys[index]
        assert post_state.validators[index].vrf_root == get_vrf_root(index)
        assert validator.exit_epoch == post_spec.FAR_FUTURE_EPOCH
    assert len(post_state.builders) > 0
    for index, builder in enumerate(post_state.builders):
        assert post_state.builders[index].pubkey == xmss_builder_pubkeys[index]
        assert builder.withdrawable_epoch == post_spec.FAR_FUTURE_EPOCH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_builders_not_registered(spec, phases, state):
    """
    A builder that did not register keeps its balance and is exited, as in
    EIP-8530: it is withdrawable at the upgrade epoch.
    """
    register_xmss_pubkeys(spec, state)
    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    assert len(post_state.builders) > 0
    epoch = post_state.fork.epoch
    for index, builder in enumerate(post_state.builders):
        assert builder.balance == state.builders[index].balance
        assert builder.withdrawable_epoch == epoch
        assert post_state.builders[index].pubkey == post_spec.compute_legacy_xmss_pubkey(
            state.builders[index].pubkey
        )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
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
    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    assert post_state.builder_pending_payments[0] == post_spec.BuilderPendingPayment()
    assert post_state.builder_pending_payments[1] == post_spec.BuilderPendingPayment()
    assert list(post_state.builder_pending_withdrawals[-2:]) == [withdrawal, withdrawal]
    assert post_state.builders[0].withdrawable_epoch == post_state.fork.epoch


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_no_builders(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    state.builders = spec.Builders()
    post_state = yield from run_fork_test(phases[PQ], state)

    assert len(post_state.builders) == 0


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_builder_shares_validator_pubkey(spec, phases, state):
    """
    A builder and a validator with the same BLS public key keep their own
    XMSS public keys.
    """
    state.builders[0].pubkey = state.validators[0].pubkey
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state)
    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    assert post_state.validators[0].pubkey == xmss_pubkeys[0]
    assert post_state.builders[0].pubkey == xmss_builder_pubkeys[0]
    assert post_state.validators[0].exit_epoch == post_spec.FAR_FUTURE_EPOCH
    assert post_state.builders[0].withdrawable_epoch == post_spec.FAR_FUTURE_EPOCH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_no_registrations(spec, phases, state):
    # Only the last validators register, one for each slot's PTC
    signers = range(len(state.validators) - spec.SLOTS_PER_EPOCH, len(state.validators))
    register_xmss_pubkeys(spec, state, signers)

    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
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


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_partially_registered(spec, phases, state):
    registered_indices = range(0, len(state.validators), 2)
    register_xmss_pubkeys(spec, state, registered_indices)
    post_state = yield from run_fork_test(phases[PQ], state)

    post_spec = phases[PQ]
    epoch = post_state.fork.epoch
    for index, validator in enumerate(post_state.validators):
        is_registered = index in registered_indices
        assert post_spec.is_active_validator(validator, epoch) == is_registered


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_registrations_out_of_index_order(spec, phases, state):
    """
    Registrations made in an order other than that of the validator indices
    still give each validator its own key.
    """
    register_xmss_pubkeys(spec, state, reversed(range(len(state.validators))))
    post_state = yield from run_fork_test(phases[PQ], state)

    for index in range(len(post_state.validators)):
        assert post_state.validators[index].pubkey == xmss_pubkeys[index]
        assert post_state.validators[index].vrf_root == get_vrf_root(index)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_slashed_validator_not_registered(spec, phases, state):
    slashed_index = 0
    spec.slash_validator(state, slashed_index)
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    pre_withdrawable_epoch = state.validators[slashed_index].withdrawable_epoch
    post_state = yield from run_fork_test(phases[PQ], state)

    validator = post_state.validators[slashed_index]
    assert validator.slashed
    assert validator.exit_epoch == post_state.fork.epoch
    assert validator.withdrawable_epoch == pre_withdrawable_epoch


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_slashed_validator_not_registered_late_withdrawable(spec, phases, state):
    """
    A slashed validator that did not register keeps its withdrawable epoch even
    when it is later than the withdrawability delay of the other validators that
    did not register, as after a long exit queue.
    """
    post_spec = phases[PQ]
    delay = post_spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    slashed_index = 0
    state.earliest_exit_epoch = spec.get_current_epoch(state) + delay
    spec.slash_validator(state, slashed_index)
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    pre_withdrawable_epoch = state.validators[slashed_index].withdrawable_epoch
    assert pre_withdrawable_epoch > spec.get_current_epoch(state) + delay
    post_state = yield from run_fork_test(post_spec, state)

    validator = post_state.validators[slashed_index]
    assert validator.slashed
    assert validator.exit_epoch == post_state.fork.epoch
    assert validator.withdrawable_epoch == pre_withdrawable_epoch


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_exiting_validator_not_registered(spec, phases, state):
    exiting_index = 0
    spec.initiate_validator_exit(state, exiting_index)
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    pre_withdrawable_epoch = state.validators[exiting_index].withdrawable_epoch
    post_state = yield from run_fork_test(phases[PQ], state)

    # The validator was already due to become withdrawable before the delay ends
    validator = post_state.validators[exiting_index]
    assert validator.exit_epoch == post_state.fork.epoch
    assert validator.withdrawable_epoch == pre_withdrawable_epoch
    assert validator.withdrawable_epoch < (
        post_state.fork.epoch + phases[PQ].config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_pending_top_up_deposit(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    state.pending_deposits.append(
        prepare_pending_deposit(spec, 0, spec.EFFECTIVE_BALANCE_INCREMENT, signed=True)
    )
    yield from run_fork_test(phases[PQ], state)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_pending_top_up_deposit_not_registered(spec, phases, state):
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    state.pending_deposits.append(
        prepare_pending_deposit(spec, 0, spec.EFFECTIVE_BALANCE_INCREMENT, signed=True)
    )
    yield from run_fork_test(phases[PQ], state)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_pending_new_validator_deposit(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    new_index = len(state.validators)
    state.pending_deposits.append(
        prepare_pending_deposit(spec, new_index, spec.MIN_ACTIVATION_BALANCE, signed=True)
    )
    yield from run_fork_test(phases[PQ], state)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_pending_new_validator_deposits_other_credentials(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    new_index = len(state.validators)
    # A deposit with other withdrawal credentials comes first for the same key
    other_credentials = spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x66" * 20
    state.pending_deposits.append(
        prepare_pending_deposit(
            spec,
            new_index,
            spec.EFFECTIVE_BALANCE_INCREMENT,
            withdrawal_credentials=other_credentials,
        )
    )
    state.pending_deposits.append(
        prepare_pending_deposit(spec, new_index, spec.MIN_ACTIVATION_BALANCE, signed=True)
    )
    post_state = yield from run_fork_test(phases[PQ], state)

    # Each deposit is refunded to its own withdrawal credentials
    assert len(post_state.validators) == new_index + 2
    assert post_state.validators[new_index].withdrawal_credentials == other_credentials
    assert post_state.balances[new_index] == spec.EFFECTIVE_BALANCE_INCREMENT
    assert post_state.validators[new_index + 1].withdrawal_credentials != other_credentials
    assert post_state.balances[new_index + 1] == spec.MIN_ACTIVATION_BALANCE


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_pending_new_validator_deposits_same_credentials(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    new_index = len(state.validators)
    for amount in (spec.EFFECTIVE_BALANCE_INCREMENT, spec.MIN_ACTIVATION_BALANCE):
        state.pending_deposits.append(prepare_pending_deposit(spec, new_index, amount, signed=True))
    post_state = yield from run_fork_test(phases[PQ], state)

    # Both deposits are refunded through one validator
    assert len(post_state.validators) == new_index + 1
    assert post_state.balances[new_index] == (
        spec.EFFECTIVE_BALANCE_INCREMENT + spec.MIN_ACTIVATION_BALANCE
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_pending_new_validator_deposit_bls_credentials(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    new_index = len(state.validators)
    bls_credentials = spec.BLS_WITHDRAWAL_PREFIX + b"\x77" * 31
    state.pending_deposits.append(
        prepare_pending_deposit(
            spec,
            new_index,
            spec.MIN_ACTIVATION_BALANCE,
            withdrawal_credentials=bls_credentials,
        )
    )
    post_state = yield from run_fork_test(phases[PQ], state)

    # The deposit is skipped without a refund, as when it is processed
    assert len(post_state.validators) == new_index
    assert len(post_state.pending_deposits) == 0


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_pending_new_validator_deposit_xmss_pubkey(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    new_index = len(state.validators)
    deposit = prepare_pending_deposit(spec, new_index, spec.MIN_ACTIVATION_BALANCE)
    # It names the key that refunds the legacy deposit behind it
    legacy_deposit = prepare_pending_deposit(spec, new_index, spec.MIN_ACTIVATION_BALANCE)
    post_spec = phases[PQ]
    deposit.pubkey = post_spec.XMSS_DEPOSIT_PREFIX + post_spec.compute_legacy_refund_pubkey(
        legacy_deposit
    )
    deposit.withdrawal_credentials = (
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x66" * 20
    )
    state.pending_deposits.append(deposit)
    state.pending_deposits.append(legacy_deposit)
    post_state = yield from run_fork_test(post_spec, state)

    # The legacy deposit is refunded to its own withdrawal credentials, and the
    # other deposit stays pending behind the refund validator
    assert len(post_state.validators) == new_index + 1
    refund_validator = post_state.validators[new_index]
    assert refund_validator.withdrawal_credentials == legacy_deposit.withdrawal_credentials
    assert post_state.balances[new_index] == spec.MIN_ACTIVATION_BALANCE
    assert len(post_state.pending_deposits) == 1
    assert post_spec.compute_deposit_pubkey(post_state.pending_deposits[0].pubkey) == (
        refund_validator.pubkey
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_next_epoch(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    next_epoch(spec, state)
    yield from run_fork_test(phases[PQ], state)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_next_epoch_with_block(spec, phases, state):
    register_xmss_pubkeys(spec, state)
    next_epoch_via_block(spec, state)
    yield from run_fork_test(phases[PQ], state)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_ptc_window_matches_smaller_selection(spec, phases, state):
    """
    The cut PTC window holds the committees that the pre-fork rule draws with
    ``PTC_SIZE_PQ`` members.
    """
    register_xmss_pubkeys(spec, state)
    next_epoch(spec, state)
    post_spec = phases[PQ]
    assert post_spec.PTC_SIZE_PQ < spec.PTC_SIZE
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
            state, indices, seed, size=post_spec.PTC_SIZE_PQ, shuffle_indices=False
        )
        assert list(post_state.ptc_window[offset]) == list(expected)
