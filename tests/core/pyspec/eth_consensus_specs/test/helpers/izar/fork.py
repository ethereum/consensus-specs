import hashlib

from eth_consensus_specs.test.context import get_copy_of_spec
from eth_consensus_specs.test.helpers.constants import (
    IZAR,
)
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.izar.registrations import register_xmss_pubkeys

IZAR_FORK_TEST_META_TAGS = {
    "fork": IZAR,
}


def quorum_of(post_spec, pre_state):
    # The quorum the upgrade reads from the Heze state: a slot's share of
    # active stake, as Heze counts it
    total = sum(
        int(validator.effective_balance)
        for validator in pre_state.validators
        if validator.activation_epoch
        <= post_spec.compute_epoch_at_slot(pre_state.slot)
        < validator.exit_epoch
    )
    total = max(int(post_spec.EFFECTIVE_BALANCE_INCREMENT), total)
    per_slot = total // int(post_spec.SLOTS_PER_EPOCH)
    return (
        per_slot
        * int(post_spec.BUILDER_PAYMENT_THRESHOLD_NUMERATOR)
        // int(post_spec.BUILDER_PAYMENT_THRESHOLD_DENOMINATOR)
    )


def run_fork_test(post_spec, pre_state):
    yield "pre", pre_state

    post_state = post_spec.upgrade_to_izar(pre_state.copy())

    # Every field but the fork, the validators, their balances, the queues
    # that the upgrade consolidates from or filters, the proposer lookahead and
    # the PTC window is kept, and the sync committees are removed
    stable_fields = [
        "genesis_time",
        "genesis_validators_root",
        "slot",
        "latest_block_header",
        "block_roots",
        "state_roots",
        "historical_roots",
        "randao_mixes",
        "slashings",
        "previous_epoch_participation",
        "current_epoch_participation",
        "justification_bits",
        "previous_justified_checkpoint",
        "current_justified_checkpoint",
        "finalized_checkpoint",
        "inactivity_scores",
        "latest_block_hash",
        "next_withdrawal_index",
        "next_withdrawal_validator_index",
        "historical_summaries",
        "next_withdrawal_builder_index",
        "execution_payload_availability",
        "latest_execution_payload_bid",
        "payload_expected_withdrawals",
    ]
    for field in stable_fields:
        assert getattr(pre_state, field) == getattr(post_state, field), field
    assert not hasattr(post_state, "current_sync_committee")
    assert not hasattr(post_state, "next_sync_committee")
    assert not hasattr(post_state, "validator_pq_registrations")
    assert not hasattr(post_state, "builder_pq_registrations")

    fork_epoch = post_spec.get_current_epoch(post_state)
    finalized_slot = post_spec.compute_start_slot_at_epoch(pre_state.finalized_checkpoint.epoch)

    # A builder that has not initiated an exit takes the key of its latest
    # registration, finalized or not. Any other builder takes a key derived
    # from its BLS public key and is exited, its payments that reached the
    # quorum are paid and its other pending payments cleared.
    builder_keys = {
        registration.builder_pubkey: registration.pq_data
        for registration in pre_state.builder_pq_registrations
        if any(
            builder.pubkey == registration.builder_pubkey
            and builder.withdrawable_epoch == post_spec.FAR_FUTURE_EPOCH
            for builder in pre_state.builders
        )
    }
    for pre_builder, post_builder in zip(pre_state.builders, post_state.builders, strict=True):
        assert post_builder.balance == pre_builder.balance
        assert post_builder.execution_address == pre_builder.execution_address
        if pre_builder.pubkey in builder_keys:
            assert post_builder.pubkey == builder_keys[pre_builder.pubkey]
            assert post_builder.withdrawable_epoch == pre_builder.withdrawable_epoch
        else:
            assert post_builder.pubkey == post_spec.compute_legacy_xmss_pubkey(pre_builder.pubkey)
            assert post_builder.withdrawable_epoch == min(
                pre_builder.withdrawable_epoch, fork_epoch
            )
    paid = []
    for pre_payment, post_payment in zip(
        pre_state.builder_pending_payments, post_state.builder_pending_payments, strict=True
    ):
        if pre_payment.withdrawal.amount == 0:
            assert post_payment == pre_payment
            continue
        builder = pre_state.builders[pre_payment.withdrawal.builder_index]
        if builder.pubkey in builder_keys:
            assert post_payment == pre_payment
        else:
            assert post_payment == post_spec.BuilderPendingPayment()
            if pre_payment.weight >= quorum_of(post_spec, pre_state):
                paid.append(pre_payment.withdrawal)
    # A top-up is refunded to the validator, if that has an execution address
    validator_prefixes = (
        post_spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX,
        post_spec.COMPOUNDING_WITHDRAWAL_PREFIX,
    )
    validator_credentials = {
        validator.pubkey: validator.withdrawal_credentials
        for validator in pre_state.validators
        if validator.withdrawal_credentials[:1] in validator_prefixes
    }
    refunds = []
    for deposit in pre_state.pending_deposits:
        credentials = validator_credentials.get(deposit.pubkey, deposit.withdrawal_credentials)
        if credentials[:1] in (*validator_prefixes, post_spec.BUILDER_WITHDRAWAL_PREFIX):
            refunds.append(
                post_spec.BuilderPendingWithdrawal(
                    fee_recipient=credentials[12:],
                    amount=deposit.amount,
                    builder_index=post_spec.BUILDER_INDEX_DEPOSIT_REFUND,
                )
            )
    assert list(post_state.builder_pending_withdrawals) == (
        list(pre_state.builder_pending_withdrawals) + paid + refunds
    )

    # The exit and consolidation queues are carried
    assert post_state.earliest_exit_epoch == pre_state.earliest_exit_epoch
    assert post_state.exit_balance_to_consume == pre_state.exit_balance_to_consume
    assert post_state.earliest_consolidation_epoch == pre_state.earliest_consolidation_epoch
    assert post_state.consolidation_balance_to_consume == (
        pre_state.consolidation_balance_to_consume
    )

    # A validator with a finalized registration for itself takes the keys it
    # registered. Any other validator is a legacy validator: it takes keys
    # derived from its BLS public key and is exited.
    registrations = {
        int(registration.validator_index): registration
        for registration in pre_state.validator_pq_registrations
        if registration.slot <= finalized_slot
        and registration.target_index == registration.validator_index
    }

    assert not hasattr(post_state, "pending_deposits")
    assert len(post_state.pending_validator_deposits) == 0
    assert post_state.deposit_balance_to_consume == 0

    # Pending partial withdrawals of legacy validators are discarded
    assert list(post_state.pending_partial_withdrawals) == [
        withdrawal
        for withdrawal in pre_state.pending_partial_withdrawals
        if int(withdrawal.validator_index) in registrations
    ]

    # The maximum effective balance is that of the credentials, or the one
    # registered if in range, never below the effective balance
    max_effective_balances = []
    for index, validator in enumerate(pre_state.validators):
        if validator.withdrawal_credentials[:1] == b"\x02":
            max_effective_balance = post_spec.MAX_EFFECTIVE_BALANCE_ELECTRA
        else:
            max_effective_balance = post_spec.MIN_ACTIVATION_BALANCE
        if index in registrations:
            threshold = int(registrations[index].sweep_threshold) * int(
                post_spec.EFFECTIVE_BALANCE_INCREMENT
            )
            if (
                post_spec.MIN_ACTIVATION_BALANCE
                <= threshold
                <= post_spec.MAX_EFFECTIVE_BALANCE_IZAR
            ):
                max_effective_balance = threshold
            max_effective_balance = max(max_effective_balance, validator.effective_balance)
        max_effective_balances.append(max_effective_balance)

    # Pending consolidations, then the finalized consolidations via
    # registration of sources that have not initiated an exit, move as much of
    # the source's unlocked balance as fits below the target's maximum
    # effective balance, if the source is activated and not slashed and the
    # target is registered and not exiting. No pending consolidation survives.
    consolidations = [
        (int(consolidation.source_index), int(consolidation.target_index))
        for consolidation in pre_state.pending_consolidations
    ] + [
        (int(registration.validator_index), int(registration.target_index))
        for registration in pre_state.validator_pq_registrations
        if registration.slot <= finalized_slot
        and registration.target_index != registration.validator_index
        and pre_state.validators[registration.validator_index].exit_epoch
        == post_spec.FAR_FUTURE_EPOCH
    ]
    balances = [int(balance) for balance in pre_state.balances]
    for source_index, target_index in consolidations:
        source = pre_state.validators[source_index]
        target = pre_state.validators[target_index]
        if source.activation_epoch > fork_epoch or source.slashed:
            continue
        if target.exit_epoch != post_spec.FAR_FUTURE_EPOCH or target_index not in registrations:
            continue
        capacity = max(0, int(max_effective_balances[target_index]) - balances[target_index])
        locked = sum(
            int(withdrawal.amount)
            for withdrawal in pre_state.pending_partial_withdrawals
            if withdrawal.validator_index == source_index
        )
        amount = min(capacity, max(0, balances[source_index] - locked))
        balances[source_index] -= amount
        balances[target_index] += amount
    assert [int(balance) for balance in post_state.balances] == balances
    assert len(post_state.pending_consolidations) == 0

    increment = int(post_spec.EFFECTIVE_BALANCE_INCREMENT)
    hysteresis_increment = increment // int(post_spec.HYSTERESIS_QUOTIENT)
    downward_threshold = hysteresis_increment * int(post_spec.HYSTERESIS_DOWNWARD_MULTIPLIER)
    upward_threshold = hysteresis_increment * int(post_spec.HYSTERESIS_UPWARD_MULTIPLIER)
    assert len(post_state.validators) == len(pre_state.validators)
    for index, (pre_validator, post_validator) in enumerate(
        zip(pre_state.validators, post_state.validators, strict=True)
    ):
        # The execution address is that of execution withdrawal credentials
        credentials = pre_validator.withdrawal_credentials
        if credentials[:1] in (b"\x01", b"\x02"):
            assert post_validator.execution_address == credentials[12:]
        else:
            assert post_validator.execution_address == post_spec.ExecutionAddress()
        assert post_validator.max_effective_balance == max_effective_balances[index]

        # Effective balances are updated, with hysteresis, after the
        # consolidations
        balance = balances[index]
        effective_balance = int(pre_validator.effective_balance)
        if (
            balance + downward_threshold < effective_balance
            or effective_balance + upward_threshold < balance
        ):
            effective_balance = min(
                balance - balance % increment, int(max_effective_balances[index])
            )
        assert post_validator.effective_balance == effective_balance
        assert post_validator.slashed == pre_validator.slashed

        # Its XMSS public key and VRF root are those it registered, if it did,
        # and otherwise its XMSS public key is derived from its BLS public key
        # and its VRF root is zero. Its version is that of a PQ validator if it
        # registered, and otherwise matches its withdrawal credentials
        if index in registrations:
            assert post_validator.version == post_spec.PQ_VALIDATOR_VERSION
            pq_data = registrations[index].pq_data
            assert post_validator.pubkey == pq_data[:40]
            assert post_validator.vrf_root == pq_data[40:]
        else:
            if credentials[:1] == b"\x02":
                assert post_validator.version == post_spec.COMPOUNDING_VALIDATOR_VERSION
            elif credentials[:1] == b"\x01":
                assert post_validator.version == post_spec.ETH1_VALIDATOR_VERSION
            else:
                assert post_validator.version == post_spec.BLS_VALIDATOR_VERSION
            assert post_validator.pubkey == post_spec.compute_legacy_xmss_pubkey(
                pre_validator.pubkey
            )
            assert post_validator.vrf_root == post_spec.VRFRoot()

        assert post_validator.activation_eligibility_epoch == (
            pre_validator.activation_eligibility_epoch
        )
        assert post_validator.activation_epoch == pre_validator.activation_epoch
        if (
            index in registrations
            or pre_validator.slashed
            or pre_validator.withdrawable_epoch < fork_epoch
        ):
            # Unchanged: a registered validator that was waiting keeps
            # waiting, and a slashed one keeps its slashing schedule
            assert post_validator.exit_epoch == pre_validator.exit_epoch
            assert post_validator.withdrawable_epoch == pre_validator.withdrawable_epoch
        else:
            # Exited at the fork, and withdrawable after the delay
            delayed_epoch = (
                fork_epoch + post_spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
            )
            assert post_validator.exit_epoch == min(pre_validator.exit_epoch, fork_epoch)
            assert post_validator.withdrawable_epoch == delayed_epoch

    # Every proposer of the upgrade epoch and the next is registered and active
    # then
    for i, proposer_index in enumerate(post_state.proposer_lookahead):
        proposer_epoch = post_spec.Epoch(fork_epoch + i // int(post_spec.SLOTS_PER_EPOCH))
        assert int(proposer_index) in registrations
        assert post_spec.is_active_validator(post_state.validators[proposer_index], proposer_epoch)

    # No validator attests in the epoch before the fork
    if fork_epoch > 0:
        assert len(post_spec.get_active_validator_indices(post_state, fork_epoch - 1)) == 0

    # The core of the fork epoch is its largest candidates that are not
    # exiting, up to the cap, by effective balance, largest first, ties by the
    # tie-break of ``INITIAL_CORE_SEED_EPOCH``, or of the fork epoch if that is
    # earlier (see ``core_tie_rank``), sorted by validator index, and the next
    # epoch keeps it. The orbit of each epoch is drawn from the other
    # candidates.
    seed_epoch = min(fork_epoch, post_spec.config.INITIAL_CORE_SEED_EPOCH)

    def get_candidates(epoch):
        return [
            index
            for index, validator in enumerate(post_state.validators)
            if validator.activation_epoch <= epoch < validator.exit_epoch and not validator.slashed
        ]

    core = sorted(
        (
            index
            for index in get_candidates(fork_epoch)
            if post_state.validators[index].exit_epoch == post_spec.FAR_FUTURE_EPOCH
        ),
        key=lambda index: (
            -int(post_state.validators[index].effective_balance),
            core_tie_rank(post_spec, post_state, seed_epoch, index),
            index,
        ),
    )[: int(post_spec.config.CORE_SIZE)]
    assert all(index in registrations for index in core)
    for epoch in (fork_epoch, fork_epoch + 1):
        attesting_set = post_spec.get_attesting_set(post_state, epoch)
        assert [int(index) for index in attesting_set.core] == sorted(core)
        others = {index for index in get_candidates(epoch) if index not in core}
        assert attesting_set.orbit_candidate_count == len(others)
        assert set(attesting_set.orbit) <= others
        assert len(attesting_set.orbit) == min(len(others), post_spec.config.ORBIT_SIZE)
        orbit = post_spec.compute_orbit_indices(post_state, epoch, sorted(others))
        assert list(attesting_set.orbit) == list(orbit)

    # The epoch before the upgrade keeps the first members of each committee;
    # the upgrade epoch and the next are drawn from the upgraded state
    assert len(post_state.ptc_window) == len(pre_state.ptc_window)
    slots_per_epoch = int(post_spec.SLOTS_PER_EPOCH)
    for pre_ptc, post_ptc in zip(
        pre_state.ptc_window[:slots_per_epoch], post_state.ptc_window[:slots_per_epoch], strict=True
    ):
        assert list(post_ptc) == list(pre_ptc)[: post_spec.PTC_SIZE_IZAR]
    start_slot = post_spec.compute_start_slot_at_epoch(fork_epoch)
    for offset in range(slots_per_epoch, len(post_state.ptc_window)):
        slot = start_slot + offset - slots_per_epoch
        assert post_state.ptc_window[offset] == post_spec.compute_ptc(post_state, slot)

    assert post_state.fork.previous_version == pre_state.fork.current_version
    assert post_state.fork.current_version == post_spec.config.IZAR_FORK_VERSION
    assert post_state.fork.epoch == fork_epoch

    yield "post", post_state

    return post_state


def advance_to_fork(spec, state):
    """
    From genesis, advance to the first slot of the fork epoch, with the fork and
    the attesting set of the epoch before it as the upgrade leaves them.
    """
    assert state.slot == spec.GENESIS_SLOT
    fork_epoch = spec.config.IZAR_FORK_EPOCH
    spec.process_slots(state, spec.compute_start_slot_at_epoch(fork_epoch))
    state.fork = spec.Fork(
        previous_version=spec.config.HEZE_FORK_VERSION,
        current_version=spec.config.IZAR_FORK_VERSION,
        epoch=fork_epoch,
    )
    previous_epoch = fork_epoch - 1
    state.attesting_sets[previous_epoch % spec.ATTESTING_SET_EPOCHS] = spec.AttestingSet(
        epoch=previous_epoch
    )


def core_tie_rank(spec, state, epoch, index):
    """
    The core-entry tie-break of the validator at ``index`` with the orbit seed
    of ``epoch``, lowest first: the first 8 bytes of SHA-256 of the seed and the
    index, little-endian.
    """
    seed = bytes(spec.get_seed(state, epoch, spec.DOMAIN_ORBIT))
    digest = hashlib.sha256(seed + int(index).to_bytes(8, "little")).digest()
    return int.from_bytes(digest[:8], "little")


def enable_cross_fork_dispatch(pre_spec, post_spec):
    """
    Give a copy of ``post_spec`` polymorphic dispatch across the Heze -> Izar
    boundary for state-transition, committee and attestation helpers, matching
    how clients dispatch by fork.
    """
    fork_slot = post_spec.compute_start_slot_at_epoch(post_spec.config.IZAR_FORK_EPOCH)
    post_process_slots = post_spec.process_slots
    post_state_transition = post_spec.state_transition
    post_process_justification = post_spec.process_justification_and_finalization
    post_committee_count = post_spec.get_committee_count_per_slot
    post_beacon_committee = post_spec.get_beacon_committee
    post_indexed_attestation = post_spec.get_indexed_attestation
    post_is_valid_indexed_attestation = post_spec.is_valid_indexed_attestation

    def process_slots(state, slot):
        if isinstance(state, pre_spec.BeaconState):
            if slot < fork_slot:
                pre_spec.process_slots(state, slot)
                return
            if state.slot < fork_slot:
                pre_spec.process_slots(state, fork_slot)
            upgraded = post_spec.upgrade_to_izar(state)
            state.__class__ = type(upgraded)
            state.__dict__.clear()
            state.__dict__.update(upgraded.__dict__)
            object.__setattr__(
                state, "__pydantic_fields_set__", set(upgraded.__pydantic_fields_set__)
            )
            object.__setattr__(state, "_root_memo", None)
            object.__setattr__(state, "_version", 0)
            if state.slot < slot:
                post_process_slots(state, slot)
            return
        post_process_slots(state, slot)

    def state_transition(state, signed_block, validate_result=True):
        if signed_block.message.slot < fork_slot:
            pre_spec.state_transition(state, signed_block, validate_result=validate_result)
            return
        post_state_transition(state, signed_block, validate_result=validate_result)

    def process_justification_and_finalization(state):
        if isinstance(state, pre_spec.BeaconState):
            pre_spec.process_justification_and_finalization(state)
            return
        post_process_justification(state)

    def get_committee_count_per_slot(state, epoch):
        if isinstance(state, pre_spec.BeaconState):
            return pre_spec.get_committee_count_per_slot(state, epoch)
        return post_committee_count(state, epoch)

    def get_beacon_committee(state, slot, index):
        if isinstance(state, pre_spec.BeaconState):
            return pre_spec.get_beacon_committee(state, slot, index)
        return post_beacon_committee(state, slot, index)

    def get_indexed_attestation(state, attestation):
        if isinstance(state, pre_spec.BeaconState):
            return pre_spec.get_indexed_attestation(state, attestation)
        return post_indexed_attestation(state, attestation)

    def is_valid_indexed_attestation(state, indexed_attestation):
        if isinstance(state, pre_spec.BeaconState):
            return pre_spec.is_valid_indexed_attestation(state, indexed_attestation)
        return post_is_valid_indexed_attestation(state, indexed_attestation)

    post_spec.process_slots = process_slots
    post_spec.state_transition = state_transition
    post_spec.process_justification_and_finalization = process_justification_and_finalization
    post_spec.get_committee_count_per_slot = get_committee_count_per_slot
    post_spec.get_beacon_committee = get_beacon_committee
    post_spec.get_indexed_attestation = get_indexed_attestation
    post_spec.is_valid_indexed_attestation = is_valid_indexed_attestation


def setup_heze_store(spec, phases, state):
    """
    Register every validator, then start a Heze store from genesis in Izar's
    store type, ticked to the upgrade slot. Return the Izar spec, with dispatch
    across the upgrade, the store and the genesis block root.
    """
    post_spec = get_copy_of_spec(phases[IZAR])
    enable_cross_fork_dispatch(spec, post_spec)
    register_xmss_pubkeys(spec, state)
    heze_store, genesis_block = get_genesis_forkchoice_store_and_block(spec, state)
    fields = {name: getattr(heze_store, name) for name in heze_store.__dataclass_fields__}
    store = post_spec.Store(**fields)
    fork_slot = post_spec.compute_start_slot_at_epoch(post_spec.config.IZAR_FORK_EPOCH)
    store.time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    return post_spec, store, spec.hash_tree_root(genesis_block)
