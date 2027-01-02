from eth_consensus_specs.test.context import (
    expect_assertion_error,
    get_copy_of_spec,
    never_bls,
    spec_test,
    with_config_overrides,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import (
    get_valid_attestation,
    state_transition_with_full_block,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.execution_payload import (
    commit_bid_to_execution_payload,
    sign_execution_payload_envelope,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    get_genesis_forkchoice_store_and_block,
    on_tick_and_append_step,
)
from eth_consensus_specs.test.helpers.fork_transition import (
    _state_transition_and_sign_block_at_slot,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_seen,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.izar.attestations import state_transition_with_attestations
from eth_consensus_specs.test.helpers.izar.attesting_set import NO_ORBIT
from eth_consensus_specs.test.helpers.izar.fork import (
    enable_cross_fork_dispatch,
    setup_heze_store,
)
from eth_consensus_specs.test.helpers.izar.registrations import (
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import sign
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

# Every validator registers, and the cap leaves the rest outside the core. It is at
# least the slots of an epoch, so that every slot has a committee member to draw
# the PTC from.
CAP = 32
FORK_EPOCH = 2


def add_late_heze_block(spec, post_spec, store, state, slot):
    """
    Build a Heze block at ``slot`` on ``state``, and import it with the Izar
    spec into a store that has already reached the upgrade.
    """
    block = build_empty_block(spec, state, slot=slot)
    signed = state_transition_and_sign_block(spec, state, block)
    post_spec.on_block(store, signed)
    return signed.message.hash_tree_root()


def import_block(spec, store, signed):
    """
    Tick ``store`` to the slot of ``signed``, if it is not there yet, and import
    the block and its attestations.
    """
    time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, signed.message.slot)
    if time_ms > store.time_ms:
        on_tick_and_append_step(spec, store, time_ms, [])
    spec.on_block(store, signed)
    for attestation in signed.message.body.attestations:
        spec.on_attestation(store, attestation, is_from_block=True)


def get_slot_members(spec, state, slot):
    epoch = spec.compute_epoch_at_slot(slot)
    return {
        member
        for index in range(spec.get_committee_count_per_slot(state, epoch))
        for member in spec.get_beacon_committee(state, slot, index)
    }


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_fork_choice_weighs_lazily_upgraded_justified_state(spec, phases, state):
    """
    The justified checkpoint state of a store started before the upgrade stays
    a Heze state. ``get_checkpoint_state`` lazily advances its block state to
    the upgrade epoch and caches the Izar state under that epoch, so fork choice
    weighs the upgrade core with an exact 40% proposer boost and leaves
    pre-upgrade store entries untouched.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    pre_justified = store.checkpoint_states[store.justified_checkpoint]
    assert isinstance(pre_justified, spec.BeaconState)
    assert not hasattr(pre_justified, "attesting_sets")

    upgraded = post_spec.get_checkpoint_state(store, store.justified_checkpoint)
    assert isinstance(upgraded, post_spec.BeaconState)
    assert post_spec.get_current_epoch(upgraded) == FORK_EPOCH

    # Pre-upgrade entries are not overwritten; the upgrade is cached under FORK_EPOCH
    assert isinstance(store.block_states[root], spec.BeaconState)
    assert isinstance(store.checkpoint_states[store.justified_checkpoint], spec.BeaconState)
    cached_key = post_spec.Checkpoint(epoch=FORK_EPOCH, root=root)
    assert store.checkpoint_states[cached_key] == upgraded
    assert post_spec.get_checkpoint_state(store, store.justified_checkpoint) is upgraded

    core = list(post_spec.get_fork_choice_indices(upgraded))
    assert len(core) == CAP
    core_total = sum(int(upgraded.validators[index].effective_balance) for index in core)
    expected_boost = (
        core_total // int(post_spec.SLOTS_PER_EPOCH) * post_spec.config.PROPOSER_SCORE_BOOST // 100
    )
    assert post_spec.get_proposer_score(store) == expected_boost

    # One core validator and one outside the core vote for the anchor block
    outside = next(index for index in range(len(state.validators)) if index not in core)
    for index in (core[0], outside):
        store.latest_messages[index] = post_spec.LatestMessage(
            slot=0, root=root, payload_present=False
        )
    node = post_spec.ForkChoiceNode(root=root, payload_status=post_spec.PAYLOAD_STATUS_PENDING)
    assert post_spec.get_weight(store, node) == upgraded.validators[core[0]].effective_balance
    assert post_spec.get_head(store).root == root
    assert post_spec.is_head_weak(store, root) is (
        upgraded.validators[core[0]].effective_balance
        < post_spec.calculate_committee_fraction(
            upgraded, post_spec.config.REORG_HEAD_WEIGHT_THRESHOLD
        )
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_target_checkpoint_states_across_the_upgrade(spec, phases, state):
    """
    ``store_target_checkpoint_state`` advances a pre-upgrade block state across
    the upgrade for targets at and after the upgrade epoch, and
    ``get_checkpoint_state`` maps pre-upgrade checkpoints to the upgrade epoch
    whose previous-epoch committees are empty (no synthetic pre-upgrade sets).
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)

    pre_target = post_spec.Checkpoint(epoch=FORK_EPOCH - 1, root=root)
    pre_upgraded = post_spec.get_checkpoint_state(store, pre_target)
    assert post_spec.get_current_epoch(pre_upgraded) == FORK_EPOCH
    pre_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH - 1)
    assert len(post_spec.get_beacon_committee(pre_upgraded, pre_slot, 0)) == 0

    for target_epoch in (FORK_EPOCH, FORK_EPOCH + 1):
        target = post_spec.Checkpoint(epoch=target_epoch, root=root)
        post_spec.store_target_checkpoint_state(store, target)
        target_state = store.checkpoint_states[target]
        assert isinstance(target_state, post_spec.BeaconState)
        assert post_spec.get_current_epoch(target_state) == target_epoch
        attesting = post_spec.get_active_validator_indices(target_state, target_epoch)
        assert len(attesting) == CAP
        slot = post_spec.compute_start_slot_at_epoch(target_epoch)
        committee = post_spec.get_beacon_committee(target_state, slot, 0)
        assert len(committee) > 0
        assert set(committee) <= set(attesting)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_fast_confirmation_helpers_across_the_upgrade(spec, phases, state):
    """
    With a Heze head block at the start of the upgrade epoch,
    ``get_pulled_up_head_state`` advances it to the upgrade epoch,
    ``get_slot_committee`` returns the Heze committee for pre-upgrade slots and
    the Izar committee for upgrade-epoch slots, and the FCR balance-source
    accessors return Izar states even while observed justified checkpoints
    precede the upgrade.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)

    pulled = post_spec.get_pulled_up_head_state(store)
    assert isinstance(pulled, post_spec.BeaconState)
    assert post_spec.get_current_epoch(pulled) == FORK_EPOCH
    assert isinstance(store.block_states[root], spec.BeaconState)

    pre_slot = post_spec.Slot(fork_slot - 1)
    heze_state = store.block_states[root].copy()
    spec.process_slots(heze_state, spec.compute_start_slot_at_epoch(FORK_EPOCH - 1))
    expected_heze_members = get_slot_members(spec, heze_state, pre_slot)
    assert post_spec.get_slot_committee(store, pre_slot) == expected_heze_members
    assert len(expected_heze_members) > 0
    fork_members = post_spec.get_slot_committee(store, fork_slot)
    assert len(fork_members) > 0
    assert fork_members <= set(post_spec.get_active_validator_indices(pulled, FORK_EPOCH))

    fcr_store = post_spec.get_fast_confirmation_store(store)
    prev_source = post_spec.get_previous_balance_source(fcr_store)
    curr_source = post_spec.get_current_balance_source(fcr_store)
    assert isinstance(prev_source, post_spec.BeaconState)
    assert isinstance(curr_source, post_spec.BeaconState)
    assert post_spec.get_current_epoch(prev_source) == FORK_EPOCH
    assert post_spec.get_current_epoch(curr_source) == FORK_EPOCH


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
@never_bls
def test_get_head_state_across_the_upgrade(spec, phases, state):
    """
    While the head block is still a Heze block, ``get_head_state`` advances it
    through ``get_checkpoint_state`` and caches the Izar state at
    ``(IZAR_FORK_EPOCH, head_root)`` with ``IZAR_FORK_VERSION`` and XMSS keys.
    Once an Izar block becomes head, ``get_head_state`` returns its stored block
    state directly.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    assert isinstance(store.block_states[root], spec.BeaconState)

    head_state = post_spec.get_head_state(store)
    assert isinstance(head_state, post_spec.BeaconState)
    assert head_state.fork.current_version == post_spec.config.IZAR_FORK_VERSION
    assert post_spec.get_current_epoch(head_state) == FORK_EPOCH
    assert store.checkpoint_states[post_spec.Checkpoint(epoch=FORK_EPOCH, root=root)] is head_state
    assert post_spec.get_head_state(store) is head_state

    # Import an Izar block at fork_slot; get_head_state now returns its block state directly
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    chain_state = state.copy()
    spec.process_slots(chain_state, fork_slot)
    chain_state = post_spec.upgrade_to_izar(chain_state)
    signed = _state_transition_and_sign_block_at_slot(post_spec, chain_state)
    post_spec.on_block(store, signed)
    izar_root = signed.message.hash_tree_root()
    assert post_spec.get_head(store).root == izar_root
    assert post_spec.get_head_state(store) is store.block_states[izar_root]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(
    {
        **NO_ORBIT,
        "CORE_SIZE": CAP,
        "GLOAS_FORK_EPOCH": 0,
        "HEZE_FORK_EPOCH": 0,
        "IZAR_FORK_EPOCH": FORK_EPOCH,
    }
)
@with_state
def test_payload_attestation_message_gossip_with_heze_head(spec, phases, state):
    """
    ``validate_payload_attestation_message_gossip`` validates a message for an
    Izar block with that block's state while the head is still a Heze block.
    """
    post_spec, store, _ = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    fork_time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)

    # Import a Heze block at fork_slot - 1 and a sibling Izar block at fork_slot,
    # with core weight keeping the Heze block as head.
    heze_state = state.copy()
    spec.process_slots(heze_state, spec.Slot(fork_slot - 1))
    heze_signed = _state_transition_and_sign_block_at_slot(spec, heze_state)
    spec.on_block(store, heze_signed)
    heze_root = heze_signed.message.hash_tree_root()

    upgraded_heze = heze_state.copy()
    spec.process_slots(upgraded_heze, fork_slot)
    upgraded_heze = post_spec.upgrade_to_izar(upgraded_heze)
    core = list(post_spec.get_fork_choice_indices(upgraded_heze))
    for index in core[:3]:
        store.latest_messages[index] = post_spec.LatestMessage(
            slot=post_spec.Slot(fork_slot - 1), root=heze_root, payload_present=False
        )
    chain_state = state.copy()
    spec.process_slots(chain_state, fork_slot)
    chain_state = post_spec.upgrade_to_izar(chain_state)
    signed = _state_transition_and_sign_block_at_slot(post_spec, chain_state)
    post_spec.on_block(store, signed)
    izar_root = signed.message.hash_tree_root()
    assert post_spec.get_head(store).root == heze_root
    assert isinstance(store.block_states[heze_root], spec.BeaconState)

    validator_index = post_spec.get_ptc(chain_state, fork_slot)[0]
    data = post_spec.PayloadAttestationData(
        beacon_block_root=izar_root,
        slot=fork_slot,
        payload_present=True,
        blob_data_available=True,
    )
    domain = post_spec.get_domain(chain_state, post_spec.DOMAIN_PTC_ATTESTER, FORK_EPOCH)
    signing_root = post_spec.compute_signing_root(data, domain)
    izar_msg = post_spec.PayloadAttestationMessage(
        validator_index=validator_index,
        data=data,
        signature=sign(post_spec, privkeys[validator_index], signing_root),
    )
    result, reason = run_validate_gossip(
        post_spec,
        seen=get_seen(post_spec),
        store=store,
        payload_attestation_message=izar_msg,
        current_time_ms=fork_time_ms,
    )
    assert result == "valid", reason


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_beacon_attestation_gossip_for_heze_block(spec, phases, state):
    """
    ``validate_beacon_attestation_gossip`` accepts an attestation of the upgrade
    epoch that votes for a Heze block, both while that block is the head and
    once an Izar block is.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    fork_time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    assert isinstance(store.block_states[post_spec.get_head(store).root], spec.BeaconState)

    # An Izar attestation for F validates against the Heze block's state processed to F
    upgraded = post_spec.get_checkpoint_state(store, store.justified_checkpoint)
    committee_index = post_spec.CommitteeIndex(0)
    attester_index = post_spec.get_beacon_committee(upgraded, fork_slot, committee_index)[0]
    data = post_spec.AttestationData(
        slot=fork_slot,
        index=0,
        beacon_block_root=root,
        source=store.justified_checkpoint,
        target=post_spec.Checkpoint(epoch=post_spec.Epoch(FORK_EPOCH), root=root),
    )
    domain = post_spec.get_domain(upgraded, post_spec.DOMAIN_BEACON_ATTESTER, FORK_EPOCH)
    signing_root = post_spec.compute_signing_root(data, domain)
    izar_att = post_spec.SingleAttestation(
        committee_index=committee_index,
        attester_index=attester_index,
        data=data,
        signature=sign(post_spec, privkeys[attester_index], signing_root),
    )
    committees_per_slot = post_spec.get_committee_count_per_slot(upgraded, FORK_EPOCH)
    subnet_id = post_spec.compute_subnet_for_attestation(
        committees_per_slot, fork_slot, committee_index
    )

    def validate():
        return run_validate_gossip(
            post_spec,
            seen=get_seen(post_spec),
            store=store,
            attestation=izar_att,
            current_time_ms=fork_time_ms,
            subnet_id=subnet_id,
            block_payload_statuses={},
        )

    result, reason = validate()
    assert result == "valid", reason

    chain_state = state.copy()
    spec.process_slots(chain_state, fork_slot)
    chain_state = post_spec.upgrade_to_izar(chain_state)
    signed = _state_transition_and_sign_block_at_slot(post_spec, chain_state)
    post_spec.on_block(store, signed)
    assert post_spec.get_head(store).root == signed.message.hash_tree_root()
    result, reason = validate()
    assert result == "valid", reason
    assert isinstance(store.block_states[root], spec.BeaconState)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
@never_bls
def test_fast_confirmation_end_to_end_across_upgrade(spec, phases, state):
    """
    Fast confirmation runs across F-1, F and F+1 without rewriting the store:
    at the start of F+1, ``previous_epoch_observed_justified_checkpoint`` is
    still from F-1 while ``current_epoch_observed_justified_checkpoint`` has
    reached F, and both balance sources resolve to Izar states without error.
    """
    post_spec = get_copy_of_spec(phases[IZAR])
    enable_cross_fork_dispatch(spec, post_spec)
    register_xmss_pubkeys(spec, state)
    heze_store, _ = get_genesis_forkchoice_store_and_block(spec, state)
    fields = {name: getattr(heze_store, name) for name in heze_store.__dataclass_fields__}
    store = post_spec.Store(**fields)
    fork_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH)

    while state.slot < fork_slot - 1:
        signed = state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
        time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, signed.message.slot)
        on_tick_and_append_step(spec, store, time_ms, [])
        spec.on_block(store, signed)
        for att in signed.message.body.attestations:
            spec.on_attestation(store, att, is_from_block=True)

    # Transition state to Izar at fork_slot
    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_izar(state)

    # Start FCR store at the end of F-1 and step through F and into F+1
    fcr_store = post_spec.get_fast_confirmation_store(store)
    fcr_store.previous_epoch_greatest_unrealized_checkpoint = store.unrealized_justified_checkpoint
    fcr_store.current_epoch_observed_justified_checkpoint = store.justified_checkpoint
    fcr_store.previous_epoch_observed_justified_checkpoint = store.justified_checkpoint

    for offset in range(spec.SLOTS_PER_EPOCH + 2):
        slot = post_spec.Slot(fork_slot + offset)
        time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, slot)
        on_tick_and_append_step(post_spec, store, time_ms, [])
        if offset == 0:
            signed = _state_transition_and_sign_block_at_slot(post_spec, state)
        else:
            block = build_empty_block(post_spec, state, slot=slot)
            signed = state_transition_with_attestations(
                post_spec, state, fill_cur_epoch=True, fill_prev_epoch=(offset > 1), block=block
            )
        post_spec.on_block(store, signed)
        for att in signed.message.body.attestations:
            post_spec.on_attestation(store, att, is_from_block=True)
        post_spec.on_fast_confirmation(fcr_store)

        if offset == spec.SLOTS_PER_EPOCH:
            # Start of F+1: previous observed justified is still pre-upgrade (F-1)
            assert fcr_store.previous_epoch_observed_justified_checkpoint.epoch < FORK_EPOCH
            assert fcr_store.current_epoch_observed_justified_checkpoint.epoch >= FORK_EPOCH
            assert isinstance(
                post_spec.get_previous_balance_source(fcr_store), post_spec.BeaconState
            )
            assert isinstance(
                post_spec.get_current_balance_source(fcr_store), post_spec.BeaconState
            )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
@never_bls
def test_on_attestation_ignores_votes_from_before_the_upgrade(spec, phases, state):
    """
    A vote of the last Heze slot can only be applied from the first Izar slot
    on. Heze still accepts it then, and Izar does not.
    """
    post_spec, store, _ = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    add_late_heze_block(spec, post_spec, store, state, fork_slot - 1)

    vote = get_valid_attestation(spec, state, slot=state.slot, signed=False)
    spec.validate_on_attestation(store, vote, is_from_block=False)

    attestation = post_spec.Attestation(
        aggregation_bits=list(vote.aggregation_bits),
        data=vote.data,
        committee_bits=vote.committee_bits,
        signature=post_spec.XMSSSignatures(
            data=[post_spec.XMSSSignature() for _ in vote.aggregation_bits]
        ),
    )
    expect_assertion_error(
        lambda: post_spec.validate_on_attestation(store, attestation, is_from_block=False)
    )
    expect_assertion_error(lambda: post_spec.on_attestation(store, attestation))
    assert len(store.latest_messages) == 0


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
@never_bls
def test_is_head_weak_counts_equivocations_in_heze_committees(spec, phases, state):
    """
    ``is_head_weak`` of a Heze head counts the equivocating members of its Heze
    committees that are in the core, and no other equivocating validator.
    """
    post_spec, store, _ = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    head_root = add_late_heze_block(spec, post_spec, store, state, fork_slot - 1)
    assert post_spec.get_head(store).root == head_root

    justified_state = post_spec.get_checkpoint_state(store, store.justified_checkpoint)
    core = post_spec.get_fork_choice_indices(justified_state)
    members = get_slot_members(spec, state, state.slot)

    for equivocating_indices, is_weak in (
        (core - members, True),
        (members - core, True),
        (members & core, False),
    ):
        assert len(equivocating_indices) > 0
        store.equivocating_indices = equivocating_indices
        assert post_spec.is_head_weak(store, head_root) is is_weak


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
@never_bls
def test_is_one_confirmed_weighs_heze_committees(spec, phases, state):
    """
    Fast confirmation weighs the votes for a Heze block against the members of
    its Heze committees that are in the core, so it is confirmed once all of
    them vote for it, and the votes of the other members do not help.
    """
    post_spec, store, _ = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    add_late_heze_block(spec, post_spec, store, state, fork_slot - 2)
    root = add_late_heze_block(spec, post_spec, store, state, fork_slot - 1)

    balance_source = post_spec.get_checkpoint_state(store, store.justified_checkpoint)
    core = post_spec.get_fork_choice_indices(balance_source)
    members = get_slot_members(spec, state, state.slot)
    voters = sorted(members & core)
    assert len(voters) > 1
    assert len(members - core) > 0

    message = post_spec.LatestMessage(slot=state.slot, root=root, payload_present=False)
    store.latest_messages = dict.fromkeys(members - {voters[0]}, message)
    assert not post_spec.is_one_confirmed(store, balance_source, root)
    store.latest_messages = dict.fromkeys(voters, message)
    assert post_spec.is_one_confirmed(store, balance_source, root)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(
    {
        **NO_ORBIT,
        "CORE_SIZE": CAP,
        "GLOAS_FORK_EPOCH": 0,
        "HEZE_FORK_EPOCH": 0,
        "IZAR_FORK_EPOCH": 4,
    }
)
@with_state
@never_bls
def test_pending_deposit_applied_on_one_branch_is_refunded_on_the_other(spec, phases, state):
    """
    Heze applies a pending deposit once its slot is finalized, and the upgrade
    refunds the deposits still pending. A deposit included before two branches
    split is applied before the upgrade on a branch that finalizes its slot,
    and refunded on one that does not, so the branches have different
    validators at the next index. Fork choice follows the refunding branch once
    it justifies an Izar checkpoint.
    """
    post_spec = get_copy_of_spec(phases[IZAR])
    enable_cross_fork_dispatch(spec, post_spec)
    register_xmss_pubkeys(spec, state)
    heze_store, _ = get_genesis_forkchoice_store_and_block(spec, state)
    fields = {name: getattr(heze_store, name) for name in heze_store.__dataclass_fields__}
    store = post_spec.Store(**fields)
    fork_epoch = post_spec.config.IZAR_FORK_EPOCH
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)

    # A deposit for a new validator, included in epoch 1. Its bid commits to
    # the request, which the next block delivers.
    index = len(state.validators)
    deposit = prepare_deposit_request(spec, index, spec.MIN_ACTIVATION_BALANCE, signed=True)
    requests = spec.ExecutionRequests(deposits=spec.DepositRequests(data=[deposit]))
    while state.slot < spec.SLOTS_PER_EPOCH:
        import_block(
            spec,
            store,
            state_transition_with_full_block(
                spec, state, fill_cur_epoch=True, fill_prev_epoch=True
            ),
        )
    block = build_empty_block_for_next_slot(spec, state)
    block.body.signed_execution_payload_bid.message.execution_requests_root = spec.hash_tree_root(
        requests
    )
    envelope = commit_bid_to_execution_payload(spec, state, block, execution_requests=requests)
    signed = state_transition_with_full_block(
        spec, state, fill_cur_epoch=True, fill_prev_epoch=True, block=block
    )
    import_block(spec, store, signed)
    envelope.beacon_block_root = signed.message.hash_tree_root()
    spec.on_execution_payload_envelope(
        store, sign_execution_payload_envelope(spec, state, signed, envelope)
    )
    block = build_empty_block_for_next_slot(spec, state)
    block.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = requests
    import_block(
        spec,
        store,
        state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True, block=block
        ),
    )
    assert [pending.pubkey for pending in state.pending_deposits] == [deposit.pubkey]

    # The branches share the chain up to the first block of epoch 3, where
    # epoch 2 is justified and no epoch is finalized yet
    split_slot = spec.compute_start_slot_at_epoch(3)
    while state.slot < split_slot:
        import_block(
            spec,
            store,
            state_transition_with_full_block(
                spec, state, fill_cur_epoch=True, fill_prev_epoch=True
            ),
        )
    assert state.current_justified_checkpoint.epoch == 2
    assert state.finalized_checkpoint.epoch == 0
    assert len(state.pending_deposits) == 1

    # Branch A has no votes in epoch 3, branch B has all of them
    state_a, state_b = state.copy(), state.copy()
    while state_a.slot < fork_slot - 1:
        block = build_empty_block_for_next_slot(spec, state_a)
        import_block(spec, store, state_transition_and_sign_block(spec, state_a, block))
    while state_b.slot < fork_slot - 1:
        signed = state_transition_with_full_block(
            spec, state_b, fill_cur_epoch=True, fill_prev_epoch=True
        )
        import_block(spec, store, signed)
    assert spec.get_head(store).root == signed.message.hash_tree_root()

    # At the end of epoch 3, B finalizes epoch 2, after the deposit's slot, so
    # Heze applies the deposit and adds its validator. A finalizes no epoch, so
    # the deposit is pending at the upgrade, which refunds it.
    spec.process_slots(state_b, fork_slot)
    assert state_b.current_justified_checkpoint.epoch == 3
    assert state_b.finalized_checkpoint.epoch == 2
    assert len(state_b.validators) == index + 1
    assert state_b.validators[index].pubkey == deposit.pubkey
    state_b = post_spec.upgrade_to_izar(state_b)
    assert len(state_b.validators) == index + 1

    spec.process_slots(state_a, fork_slot)
    assert state_a.finalized_checkpoint.epoch == 0
    assert len(state_a.validators) == index
    state_a = post_spec.upgrade_to_izar(state_a)
    assert len(state_a.validators) == index
    assert state_a.builder_pending_withdrawals[-1] == post_spec.BuilderPendingWithdrawal(
        fee_recipient=deposit.withdrawal_credentials[12:],
        amount=deposit.amount,
        builder_index=post_spec.BUILDER_INDEX_DEPOSIT_REFUND,
    )

    # A justifies the upgrade epoch, later than epoch 3 that B justified, so
    # fork choice switches to A
    import_block(post_spec, store, _state_transition_and_sign_block_at_slot(post_spec, state_a))
    while state_a.slot < fork_slot + spec.SLOTS_PER_EPOCH:
        signed = state_transition_with_attestations(
            post_spec, state_a, fill_cur_epoch=True, fill_prev_epoch=False
        )
        import_block(post_spec, store, signed)
    assert state_a.current_justified_checkpoint.epoch == fork_epoch
    assert store.justified_checkpoint == state_a.current_justified_checkpoint
    assert post_spec.get_head(store).root == signed.message.hash_tree_root()
