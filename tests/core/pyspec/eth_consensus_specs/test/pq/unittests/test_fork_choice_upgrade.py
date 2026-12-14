from eth_consensus_specs.test.context import (
    get_copy_of_spec,
    never_bls,
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import state_transition_with_full_block
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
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
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.pq.attestations import state_transition_with_attestations
from eth_consensus_specs.test.helpers.pq.attesting_set import NO_ORBIT
from eth_consensus_specs.test.helpers.pq.fork import (
    enable_cross_fork_dispatch,
)
from eth_consensus_specs.test.helpers.pq.registrations import (
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.signatures import sign

# Every validator registers, and the cap leaves the rest outside the core. It is at
# least the slots of an epoch on both presets, so that every slot has a committee
# member to draw the PTC from.
CAP = 32
FORK_EPOCH = 2


def setup_heze_store(spec, phases, state):
    post_spec = get_copy_of_spec(phases[PQ])
    enable_cross_fork_dispatch(spec, post_spec)
    register_xmss_pubkeys(spec, state)
    heze_store, genesis_block = get_genesis_forkchoice_store_and_block(spec, state)
    fields = {name: getattr(heze_store, name) for name in heze_store.__dataclass_fields__}
    store = post_spec.Store(**fields)
    fork_slot = post_spec.compute_start_slot_at_epoch(post_spec.config.PQ_FORK_EPOCH)
    store.time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    return post_spec, store, spec.hash_tree_root(genesis_block)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_fork_choice_weighs_lazily_upgraded_justified_state(spec, phases, state):
    """
    The justified checkpoint state of a store started before the upgrade stays
    a Heze state. ``get_checkpoint_state`` lazily advances its block state to
    the upgrade epoch and caches the PQ state under that epoch, so fork choice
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


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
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


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_fast_confirmation_helpers_across_the_upgrade(spec, phases, state):
    """
    With a Heze head block at the start of the upgrade epoch,
    ``get_pulled_up_head_state`` advances it to the upgrade epoch,
    ``get_slot_committee`` returns the Heze committee for pre-upgrade slots and
    the PQ committee for upgrade-epoch slots, and the FCR balance-source
    accessors return PQ states even while observed justified checkpoints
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
    expected_heze_members = {
        index
        for i in range(spec.get_committee_count_per_slot(heze_state, FORK_EPOCH - 1))
        for index in spec.get_beacon_committee(heze_state, pre_slot, i)
    }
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


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
@never_bls
def test_on_attester_slashing_with_pre_upgrade_justified_checkpoint(spec, phases, state):
    """
    During the upgrade epoch, ``store.justified_checkpoint.root`` is still a
    Heze block. ``on_attester_slashing`` verifies an XMSS slashing against the
    upgraded justified checkpoint state rather than the Heze block state.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    assert isinstance(store.block_states[root], spec.BeaconState)

    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    upgraded = post_spec.get_checkpoint_state(store, store.justified_checkpoint)
    culprit = post_spec.get_beacon_committee(upgraded, fork_slot, 0)[0]

    data_1 = post_spec.AttestationData(
        slot=fork_slot,
        index=0,
        beacon_block_root=root,
        source=store.justified_checkpoint,
        target=post_spec.Checkpoint(epoch=FORK_EPOCH, root=root),
    )
    data_2 = post_spec.AttestationData(
        slot=fork_slot,
        index=0,
        beacon_block_root=post_spec.Root(b"\x11" * 32),
        source=store.justified_checkpoint,
        target=post_spec.Checkpoint(epoch=FORK_EPOCH, root=root),
    )
    sig = post_spec.XMSSSignatures(data=[post_spec.XMSSSignature()])
    slashing = post_spec.AttesterSlashing(
        attestation_1=post_spec.IndexedAttestation(
            attesting_indices=[culprit], data=data_1, signature=sig
        ),
        attestation_2=post_spec.IndexedAttestation(
            attesting_indices=[culprit], data=data_2, signature=sig
        ),
    )
    post_spec.on_attester_slashing(store, slashing)
    assert culprit in store.equivocating_indices


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
@never_bls
def test_get_head_state_across_the_upgrade(spec, phases, state):
    """
    While the head block is still a Heze block, ``get_head_state`` advances it
    through ``get_checkpoint_state`` and caches the PQ state at
    ``(PQ_FORK_EPOCH, head_root)`` with ``PQ_FORK_VERSION`` and XMSS keys.
    Once a PQ block becomes head, ``get_head_state`` returns its stored block
    state directly.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    assert isinstance(store.block_states[root], spec.BeaconState)

    head_state = post_spec.get_head_state(store)
    assert isinstance(head_state, post_spec.BeaconState)
    assert head_state.fork.current_version == post_spec.config.PQ_FORK_VERSION
    assert post_spec.get_current_epoch(head_state) == FORK_EPOCH
    assert store.checkpoint_states[post_spec.Checkpoint(epoch=FORK_EPOCH, root=root)] is head_state
    assert post_spec.get_head_state(store) is head_state

    # Import a PQ block at fork_slot; get_head_state now returns its block state directly
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    chain_state = state.copy()
    spec.process_slots(chain_state, fork_slot)
    chain_state = post_spec.upgrade_to_pq(chain_state)
    signed = _state_transition_and_sign_block_at_slot(post_spec, chain_state)
    post_spec.on_block(store, signed)
    pq_root = signed.message.hash_tree_root()
    assert post_spec.get_head(store).root == pq_root
    assert post_spec.get_head_state(store) is store.block_states[pq_root]


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides(
    {
        **NO_ORBIT,
        "CORE_SIZE": CAP,
        "GLOAS_FORK_EPOCH": 0,
        "HEZE_FORK_EPOCH": 0,
        "PQ_FORK_EPOCH": FORK_EPOCH,
    }
)
@with_state
def test_payload_attestation_message_gossip_across_the_upgrade(spec, phases, state):
    """
    ``validate_payload_attestation_message_gossip`` rejects a pre-upgrade slot
    even inside the clock-disparity window of ``PQ_FORK_EPOCH``, and validates
    a PQ-slot message through ``get_head_state`` while the head is still Heze.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    fork_time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)

    # At start_slot(F), clock disparity still counts fork_slot - 1 as current,
    # so the pre-PQ check must reject it before any state lookup.
    assert post_spec.is_current_slot(store, post_spec.Slot(fork_slot - 1), fork_time_ms)
    pre_msg = post_spec.PayloadAttestationMessage(
        validator_index=post_spec.ValidatorIndex(0),
        data=post_spec.PayloadAttestationData(
            beacon_block_root=root,
            slot=post_spec.Slot(fork_slot - 1),
            payload_present=True,
            blob_data_available=True,
        ),
        signature=post_spec.XMSSSignature(),
    )
    result, reason = run_validate_gossip(
        post_spec,
        seen=get_seen(post_spec),
        store=store,
        payload_attestation_message=pre_msg,
        current_time_ms=fork_time_ms,
    )
    assert result == "reject"
    assert reason == "payload attestation's slot is pre-pq"

    # Import a Heze block at fork_slot - 1 and a sibling PQ block at fork_slot,
    # with core weight keeping the Heze block as head.
    heze_state = state.copy()
    spec.process_slots(heze_state, spec.Slot(fork_slot - 1))
    heze_signed = _state_transition_and_sign_block_at_slot(spec, heze_state)
    spec.on_block(store, heze_signed)
    heze_root = heze_signed.message.hash_tree_root()

    upgraded_heze = heze_state.copy()
    spec.process_slots(upgraded_heze, fork_slot)
    upgraded_heze = post_spec.upgrade_to_pq(upgraded_heze)
    core = list(post_spec.get_fork_choice_indices(upgraded_heze))
    for index in core[:3]:
        store.latest_messages[index] = post_spec.LatestMessage(
            slot=post_spec.Slot(fork_slot - 1), root=heze_root, payload_present=False
        )
    chain_state = state.copy()
    spec.process_slots(chain_state, fork_slot)
    chain_state = post_spec.upgrade_to_pq(chain_state)
    signed = _state_transition_and_sign_block_at_slot(post_spec, chain_state)
    post_spec.on_block(store, signed)
    pq_root = signed.message.hash_tree_root()
    assert post_spec.get_head(store).root == heze_root
    assert isinstance(store.block_states[heze_root], spec.BeaconState)
    cached_key = post_spec.Checkpoint(epoch=post_spec.Epoch(FORK_EPOCH), root=heze_root)
    assert cached_key not in store.checkpoint_states

    validator_index = post_spec.get_ptc(upgraded_heze, fork_slot)[0]
    data = post_spec.PayloadAttestationData(
        beacon_block_root=pq_root,
        slot=fork_slot,
        payload_present=True,
        blob_data_available=True,
    )
    domain = post_spec.get_domain(upgraded_heze, post_spec.DOMAIN_PTC_ATTESTER, FORK_EPOCH)
    signing_root = post_spec.compute_signing_root(data, domain)
    pq_msg = post_spec.PayloadAttestationMessage(
        validator_index=validator_index,
        data=data,
        signature=sign(post_spec, privkeys[validator_index], signing_root),
    )
    result, reason = run_validate_gossip(
        post_spec,
        seen=get_seen(post_spec),
        store=store,
        payload_attestation_message=pq_msg,
        current_time_ms=fork_time_ms,
    )
    assert result == "valid", reason
    assert cached_key in store.checkpoint_states


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_beacon_attestation_gossip_across_the_upgrade(spec, phases, state):
    """
    ``validate_beacon_attestation_gossip`` ignores a pre-upgrade target during
    the upgrade epoch without reading a Heze head state, and accepts a PQ
    target while the head is still a Heze block.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    fork_time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    assert isinstance(store.block_states[post_spec.get_head(store).root], spec.BeaconState)

    # F - 1 is the previous epoch during F, so it passes the epoch window check
    assert post_spec.is_current_or_previous_epoch(
        store, post_spec.Epoch(FORK_EPOCH - 1), fork_time_ms
    )
    pre_att = post_spec.SingleAttestation(
        committee_index=post_spec.CommitteeIndex(0),
        attester_index=post_spec.ValidatorIndex(0),
        data=post_spec.AttestationData(
            slot=post_spec.Slot(fork_slot - 1),
            index=0,
            beacon_block_root=root,
            source=store.justified_checkpoint,
            target=post_spec.Checkpoint(epoch=post_spec.Epoch(FORK_EPOCH - 1), root=root),
        ),
        signature=post_spec.XMSSSignature(),
    )
    result, reason = run_validate_gossip(
        post_spec,
        seen=get_seen(post_spec),
        store=store,
        attestation=pre_att,
        current_time_ms=fork_time_ms,
        subnet_id=post_spec.SubnetID(0),
        block_payload_statuses={},
    )
    assert result == "ignore"
    assert reason == "attestation epoch is before the PQ upgrade"

    # A PQ attestation for F validates against the Heze head processed to F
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
    pq_att = post_spec.SingleAttestation(
        committee_index=committee_index,
        attester_index=attester_index,
        data=data,
        signature=sign(post_spec, privkeys[attester_index], signing_root),
    )
    committees_per_slot = post_spec.get_committee_count_per_slot(upgraded, FORK_EPOCH)
    subnet_id = post_spec.compute_subnet_for_attestation(
        committees_per_slot, fork_slot, committee_index
    )
    result, reason = run_validate_gossip(
        post_spec,
        seen=get_seen(post_spec),
        store=store,
        attestation=pq_att,
        current_time_ms=fork_time_ms,
        subnet_id=subnet_id,
        block_payload_statuses={},
    )
    assert result == "valid", reason


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
@never_bls
def test_fast_confirmation_end_to_end_across_upgrade(spec, phases, state):
    """
    Fast confirmation runs across F-1, F and F+1 without rewriting the store:
    at the start of F+1, ``previous_epoch_observed_justified_checkpoint`` is
    still from F-1 while ``current_epoch_observed_justified_checkpoint`` has
    reached F, and both balance sources resolve to PQ states without error.
    """
    post_spec = get_copy_of_spec(phases[PQ])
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

    # Transition state to PQ at fork_slot
    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_pq(state)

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
