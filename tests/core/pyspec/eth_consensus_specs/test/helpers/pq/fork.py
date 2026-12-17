import hashlib

from eth_consensus_specs.test.context import dump_skipping_message, get_copy_of_spec
from eth_consensus_specs.test.helpers.constants import (
    PQ,
)
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.forks import is_post_pq
from eth_consensus_specs.test.helpers.pq.registrations import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.upgrade import upgrade_to_pq

PQ_FORK_TEST_META_TAGS = {
    "fork": PQ,
}


def skip_waiting_validator_exited(spec):
    """
    Skip a test inherited from an earlier fork that makes a validator wait for
    activation and expects it to stay idle. After the PQ fork a validator that
    did not register is exited at the fork.
    """
    if is_post_pq(spec):
        dump_skipping_message("pq: a waiting validator that did not register is exited")


def skip_no_activations(spec):
    """
    Skip a test inherited from an earlier fork that expects validators to be
    to attest as soon as they are activated. After the PQ fork only the
    attesting set attests, which a validator joins only once its
    registration is finalized, by the entry budget into the core or in the
    orbit.
    """
    if is_post_pq(spec):
        dump_skipping_message("pq: activated validators join the attesting set later")


def skip_pq_registrations_ignored(spec):
    """
    Skip a test inherited from an earlier fork that expects PQ registration
    requests after the PQ fork to be processed. They are ignored, and the
    validators and builders keep the keys they registered before the fork.
    """
    if is_post_pq(spec):
        dump_skipping_message("pq: registration requests after the fork are ignored")


def skip_exit_keeps_registration(spec):
    """
    Skip a test inherited from an earlier fork that expects an exit or a
    consolidation to remove a PQ registration. From PQ onwards the registration
    holds the key that the validator or builder signs with, so it stays.
    """
    if is_post_pq(spec):
        dump_skipping_message("pq: an exit keeps the registration")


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

    post_state = upgrade_to_pq(post_spec, pre_state.copy())

    # Every field but the fork, the validators, their balances, the queues
    # that the upgrade consolidates from, the proposer lookahead and the PTC
    # window is kept, and the sync committees are removed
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
        "deposit_balance_to_consume",
        "pending_partial_withdrawals",
        "next_withdrawal_builder_index",
        "execution_payload_availability",
        "latest_execution_payload_bid",
        "payload_expected_withdrawals",
    ]
    for field in stable_fields:
        assert getattr(pre_state, field) == getattr(post_state, field), field
    # A builder without a finalized registration is exited, its payments that
    # reached the quorum are paid and its other pending payments cleared
    epoch = post_spec.get_current_epoch(post_state)
    finalized_slot = post_spec.compute_start_slot_at_epoch(pre_state.finalized_checkpoint.epoch)
    builder_keys = {
        r.builder_pubkey: r.pq_data
        for r in pre_state.builder_pq_registrations
        if r.slot <= finalized_slot
    }
    registered_builders = set(builder_keys)
    for pre_builder, post_builder in zip(pre_state.builders, post_state.builders, strict=True):
        assert post_builder.balance == pre_builder.balance
        assert post_builder.execution_address == pre_builder.execution_address
        # The builder takes the key it registered, or one derived from its BLS
        # public key, and is exited if it did not register
        if pre_builder.pubkey in registered_builders:
            assert post_builder.pubkey == builder_keys[pre_builder.pubkey]
            assert post_builder.withdrawable_epoch == pre_builder.withdrawable_epoch
        else:
            assert post_builder.pubkey == post_spec.compute_legacy_xmss_pubkey(pre_builder.pubkey)
            assert post_builder.withdrawable_epoch == min(pre_builder.withdrawable_epoch, epoch)
    paid = []
    for pre_payment, post_payment in zip(
        pre_state.builder_pending_payments, post_state.builder_pending_payments, strict=True
    ):
        if pre_payment.withdrawal.amount == 0:
            assert post_payment == pre_payment
            continue
        builder = pre_state.builders[pre_payment.withdrawal.builder_index]
        if builder.pubkey in registered_builders:
            assert post_payment == pre_payment
        else:
            assert post_payment == post_spec.BuilderPendingPayment()
            if pre_payment.weight >= quorum_of(post_spec, pre_state):
                paid.append(pre_payment.withdrawal)
    assert list(post_state.builder_pending_withdrawals) == (
        list(pre_state.builder_pending_withdrawals) + paid
    )
    # The exit and consolidation queues are carried
    assert post_state.earliest_exit_epoch == pre_state.earliest_exit_epoch
    assert post_state.exit_balance_to_consume == pre_state.exit_balance_to_consume
    assert post_state.earliest_consolidation_epoch == pre_state.earliest_consolidation_epoch
    assert post_state.consolidation_balance_to_consume == (
        pre_state.consolidation_balance_to_consume
    )
    # Pending deposits for existing validators are renamed to their XMSS keys,
    # and the others that name an XMSS key are removed
    pre_pubkeys = [validator.pubkey for validator in pre_state.validators]
    kept_deposits = [
        deposit
        for deposit in pre_state.pending_deposits
        if deposit.pubkey in pre_pubkeys or post_spec.is_legacy_pubkey(deposit.pubkey)
    ]
    for pre_deposit, post_deposit in zip(kept_deposits, post_state.pending_deposits, strict=True):
        if pre_deposit.pubkey in pre_pubkeys:
            index = pre_pubkeys.index(pre_deposit.pubkey)
            assert post_deposit.pubkey == (
                post_spec.XMSS_DEPOSIT_PREFIX + post_state.validators[index].pubkey
            )
        else:
            assert post_deposit.pubkey == pre_deposit.pubkey
        assert post_deposit.amount == pre_deposit.amount
    assert not hasattr(post_state, "validator_pq_registrations")
    assert not hasattr(post_state, "builder_pq_registrations")
    # Every proposer of the upgrade epoch and the next is registered and active
    # then
    epoch = post_spec.get_current_epoch(post_state)
    for i, proposer_index in enumerate(post_state.proposer_lookahead):
        proposer_epoch = post_spec.Epoch(epoch + i // int(post_spec.SLOTS_PER_EPOCH))
        validator = post_state.validators[proposer_index]
        assert validator.pubkey != post_spec.compute_legacy_xmss_pubkey(
            pre_state.validators[proposer_index].pubkey
        )
        assert post_spec.is_active_validator(validator, proposer_epoch)
    assert not hasattr(post_state, "current_sync_committee")
    assert not hasattr(post_state, "next_sync_committee")
    # The preregistrations start empty
    assert len(post_state.validator_preregistrations) == 0

    # Registered validators that are active form the core up to the cap, by
    # effective balance, largest first, ties by the epoch's tie-break (see
    # ``core_tie_rank``), and the orbit is
    # drawn from the others. Every validator without a finalized registration
    # is exited.
    finalized_slot = post_spec.compute_start_slot_at_epoch(pre_state.finalized_checkpoint.epoch)
    legacy_pubkeys = [
        post_spec.compute_legacy_xmss_pubkey(validator.pubkey) for validator in pre_state.validators
    ]
    registrations = {
        int(registration.validator_index): registration
        for registration in pre_state.validator_pq_registrations
        if registration.slot <= finalized_slot
        and registration.target_index == registration.validator_index
        and registration.pq_data[:40] not in legacy_pubkeys
    }
    registered = {index: registration.pq_data for index, registration in registrations.items()}
    fork_epoch = post_state.fork.epoch

    def is_active(validator):
        return validator.activation_epoch <= fork_epoch < validator.exit_epoch

    def is_candidate(index):
        # Active after the fork; no registered validator is slashed
        return is_active(post_state.validators[index])

    def get_signers(epoch):
        ranked = sorted(
            (index for index in registered if is_candidate(index)),
            key=lambda index: (
                -int(post_state.validators[index].effective_balance),
                core_tie_rank(post_spec, post_state, epoch, index),
                index,
            ),
        )
        return ranked[: int(post_spec.config.CORE_SIZE)]

    ranked_signers = get_signers(fork_epoch)
    signers = set(ranked_signers)
    assert len(post_state.validators) == len(pre_state.validators)
    assert sum(post_state.balances) == sum(pre_state.balances)
    consolidated = set()
    for index, (pre_validator, post_validator) in enumerate(
        zip(pre_state.validators, post_state.validators, strict=True)
    ):
        # The execution address is that of execution withdrawal credentials,
        # and the maximum effective balance that of the credentials, or the one
        # registered if in range, never below the effective balance
        assert post_validator.version == 0
        credentials = pre_validator.withdrawal_credentials
        if credentials[:1] in (b"\x01", b"\x02"):
            assert post_validator.execution_address == credentials[12:]
        else:
            assert post_validator.execution_address == post_spec.ExecutionAddress()
        if credentials[:1] == b"\x02":
            max_effective_balance = post_spec.MAX_EFFECTIVE_BALANCE_ELECTRA
        else:
            max_effective_balance = post_spec.MIN_ACTIVATION_BALANCE
        if index in registrations:
            threshold = int(registrations[index].sweep_threshold) * int(
                post_spec.EFFECTIVE_BALANCE_INCREMENT
            )
            if not (
                post_spec.MIN_ACTIVATION_BALANCE
                <= threshold
                <= post_spec.MAX_EFFECTIVE_BALANCE_IZAR
            ):
                threshold = max_effective_balance
            assert post_validator.max_effective_balance == max(
                threshold, post_validator.effective_balance
            )
        else:
            assert post_validator.max_effective_balance == max_effective_balance
        # A validator that the upgrade consolidates from moves its balance into
        # a registered one, which counts it at once
        if post_state.balances[index] < pre_state.balances[index]:
            assert index not in registered
            assert post_state.balances[index] == 0
            assert post_validator.effective_balance == 0
            assert post_validator.withdrawable_epoch == fork_epoch
            consolidated.add(index)
        elif post_state.balances[index] > pre_state.balances[index]:
            assert index in registered
            balance = post_state.balances[index]
            assert post_validator.effective_balance == min(
                balance - balance % post_spec.EFFECTIVE_BALANCE_INCREMENT,
                post_spec.MAX_EFFECTIVE_BALANCE_IZAR,
            )
        else:
            assert post_validator.effective_balance == pre_validator.effective_balance
        assert post_validator.slashed == pre_validator.slashed
        # Its XMSS public key and VRF root are those it registered, if it did,
        # and otherwise derived from its BLS public key
        if index in registered:
            assert post_validator.pubkey == registered[index][:40]
            assert post_validator.vrf_root == registered[index][40:]
        else:
            assert post_validator.pubkey == post_spec.compute_legacy_xmss_pubkey(
                pre_validator.pubkey
            )
            assert post_validator.vrf_root == post_spec.compute_legacy_vrf_root(
                pre_validator.pubkey
            )
        # Only the signers are in the core, from the fork, so no validator
        # attests in the epoch before it
        assert (index in post_spec.get_attesting_set(post_state, fork_epoch).core) == (
            index in signers
        )
        if fork_epoch > 0:
            assert index not in post_spec.get_active_validator_indices(post_state, fork_epoch - 1)
        assert post_validator.activation_eligibility_epoch == (
            pre_validator.activation_eligibility_epoch
        )
        if index in registered:
            # Unchanged: one that was waiting keeps waiting
            assert post_validator.activation_epoch == pre_validator.activation_epoch
            assert post_validator.exit_epoch == pre_validator.exit_epoch
            assert post_validator.withdrawable_epoch == pre_validator.withdrawable_epoch
        else:
            assert post_validator.activation_epoch == pre_validator.activation_epoch
            # Exited at the fork, and withdrawable after the delay unless due
            # sooner, slashed or consolidated
            assert post_validator.exit_epoch == min(pre_validator.exit_epoch, fork_epoch)
            if pre_validator.slashed and index not in consolidated:
                assert post_validator.withdrawable_epoch == pre_validator.withdrawable_epoch
            elif index not in consolidated:
                assert post_validator.withdrawable_epoch == min(
                    pre_validator.withdrawable_epoch,
                    fork_epoch + post_spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY,
                )

    # A pending consolidation that the upgrade applied leaves the queue
    assert list(post_state.pending_consolidations) == [
        pending_consolidation
        for pending_consolidation in pre_state.pending_consolidations
        if pending_consolidation.source_index not in consolidated
    ]

    # The cores of the fork epoch and the next are the signers still candidates
    # then, in the fork epoch's rank order (the next epoch keeps the fork
    # epoch's core), and their orbits are drawn from the other active
    # registered validators
    for epoch in (fork_epoch, fork_epoch + 1):
        attesting_set = post_spec.get_attesting_set(post_state, epoch)
        epoch_signers = signers & set(post_spec.get_attesting_candidates(post_state, epoch))
        assert [int(index) for index in attesting_set.core] == [
            index for index in ranked_signers if index in epoch_signers
        ]
        others = {
            index
            for index in registered
            if index not in epoch_signers
            and index in post_spec.get_attesting_candidates(post_state, epoch)
        }
        assert attesting_set.orbit_candidate_count == len(others)
        assert set(attesting_set.orbit) <= others
        assert len(attesting_set.orbit) == min(len(others), post_spec.config.ORBIT_SIZE)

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

    # The Heze state is upgraded through Izar at the same epoch
    assert post_state.fork.previous_version == post_spec.config.IZAR_FORK_VERSION
    assert post_state.fork.current_version == post_spec.config.PQ_FORK_VERSION
    assert post_state.fork.epoch == post_spec.get_current_epoch(post_state)

    yield "post", post_state

    return post_state


def core_tie_rank(spec, state, epoch, index):
    """
    The core-entry tie-break of the validator at ``index`` for ``epoch``,
    lowest first: the first 8 bytes of SHA-256 of the epoch's orbit seed and
    the index, little-endian.
    """
    seed = bytes(spec.get_seed(state, epoch, spec.DOMAIN_ORBIT))
    digest = hashlib.sha256(seed + int(index).to_bytes(8, "little")).digest()
    return int.from_bytes(digest[:8], "little")


def enable_cross_fork_dispatch(pre_spec, post_spec):
    """
    Give a copy of ``post_spec`` polymorphic dispatch across the Heze -> PQ
    boundary for state-transition and committee helpers, matching how clients
    dispatch by fork.
    """
    fork_slot = post_spec.compute_start_slot_at_epoch(post_spec.config.PQ_FORK_EPOCH)
    post_process_slots = post_spec.process_slots
    post_state_transition = post_spec.state_transition
    post_process_justification = post_spec.process_justification_and_finalization
    post_verify_envelope = post_spec.verify_execution_payload_envelope
    post_committee_count = post_spec.get_committee_count_per_slot
    post_beacon_committee = post_spec.get_beacon_committee

    def process_slots(state, slot):
        if isinstance(state, pre_spec.BeaconState):
            if slot < fork_slot:
                pre_spec.process_slots(state, slot)
                return
            if state.slot < fork_slot:
                pre_spec.process_slots(state, fork_slot)
            upgraded = upgrade_to_pq(post_spec, state)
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

    def verify_execution_payload_envelope(state, signed_envelope, execution_engine):
        if isinstance(state, pre_spec.BeaconState):
            pre_spec.verify_execution_payload_envelope(
                state, signed_envelope, pre_spec.EXECUTION_ENGINE
            )
            return
        post_verify_envelope(state, signed_envelope, execution_engine)

    def get_committee_count_per_slot(state, epoch):
        if isinstance(state, pre_spec.BeaconState):
            return pre_spec.get_committee_count_per_slot(state, epoch)
        return post_committee_count(state, epoch)

    def get_beacon_committee(state, slot, index):
        if isinstance(state, pre_spec.BeaconState):
            return pre_spec.get_beacon_committee(state, slot, index)
        return post_beacon_committee(state, slot, index)

    post_spec.process_slots = process_slots
    post_spec.state_transition = state_transition
    post_spec.process_justification_and_finalization = process_justification_and_finalization
    post_spec.verify_execution_payload_envelope = verify_execution_payload_envelope
    post_spec.get_committee_count_per_slot = get_committee_count_per_slot
    post_spec.get_beacon_committee = get_beacon_committee


def setup_heze_store(spec, phases, state):
    """
    Register every validator, then start a Heze store from genesis in PQ's
    store type, ticked to the upgrade slot. Return the PQ spec, with dispatch
    across the upgrade, the store and the genesis block root.
    """
    post_spec = get_copy_of_spec(phases[PQ])
    enable_cross_fork_dispatch(spec, post_spec)
    register_xmss_pubkeys(spec, state)
    heze_store, genesis_block = get_genesis_forkchoice_store_and_block(spec, state)
    fields = {name: getattr(heze_store, name) for name in heze_store.__dataclass_fields__}
    store = post_spec.Store(**fields)
    fork_slot = post_spec.compute_start_slot_at_epoch(post_spec.config.PQ_FORK_EPOCH)
    store.time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    return post_spec, store, spec.hash_tree_root(genesis_block)
