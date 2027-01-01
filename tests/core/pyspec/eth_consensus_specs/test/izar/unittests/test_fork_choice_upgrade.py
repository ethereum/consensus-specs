from eth_consensus_specs.test.context import (
    always_bls,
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
    get_valid_attestations_at_slot,
    state_transition_with_full_block,
)
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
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


def add_late_heze_block(spec, post_spec, store, state, slot, attestations=()):
    """
    Build a Heze block at ``slot`` on ``state``, and import it with the Izar
    spec into a store that has already reached the upgrade.
    """
    block = build_empty_block(spec, state, slot=slot)
    block.body.attestations = spec.Attestations(data=list(attestations))
    signed = state_transition_and_sign_block(spec, state, block)
    post_spec.on_block(store, signed)
    return signed.message.hash_tree_root()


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
@always_bls
def test_on_attestation_applies_votes_from_before_the_upgrade(spec, phases, state):
    """
    A vote of the last Heze slot can only be applied from the first Izar slot
    on. It is checked against the Heze state of its target, even if fork choice
    has already advanced that block to the upgrade. It is applied until the end
    of the upgrade epoch.
    """
    post_spec, store, _ = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    head_root = add_late_heze_block(spec, post_spec, store, state, fork_slot - 1)
    vote = get_valid_attestation(spec, state, slot=state.slot, signed=True)
    assert vote.data.beacon_block_root == head_root
    target = vote.data.target
    assert target.epoch == FORK_EPOCH - 1
    post_spec.get_checkpoint_state(store, target)

    invalid_vote = vote.copy()
    invalid_vote.signature = get_valid_attestation(
        spec, state, slot=state.slot - 1, signed=True
    ).signature
    expect_assertion_error(lambda: post_spec.on_attestation(store, invalid_vote))
    assert len(store.latest_messages) == 0

    message = post_spec.LatestMessage(slot=state.slot, root=head_root, payload_present=False)
    expected_messages = dict.fromkeys(spec.get_attesting_indices(state, vote), message)
    last_slot = fork_slot + post_spec.SLOTS_PER_EPOCH - 1
    for slot in (fork_slot, last_slot):
        store.latest_messages = {}
        store.time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, slot)
        post_spec.on_attestation(store, vote)
        assert store.latest_messages == expected_messages
    assert isinstance(store.checkpoint_states[target], spec.BeaconState)

    store.latest_messages = {}
    store.time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, last_slot + 1)
    expect_assertion_error(lambda: post_spec.on_attestation(store, vote))
    assert len(store.latest_messages) == 0


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
@always_bls
def test_on_attestation_applies_votes_from_late_heze_block(spec, phases, state):
    """
    The votes in a Heze block are applied when the block is imported, also after
    the upgrade epoch.
    """
    post_spec, store, _ = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    next_epoch_slot = fork_slot + post_spec.SLOTS_PER_EPOCH
    store.time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, next_epoch_slot)
    voted_root = add_late_heze_block(spec, post_spec, store, state, fork_slot - 2)
    vote = get_valid_attestation(spec, state, slot=state.slot, signed=True)
    voters = spec.get_attesting_indices(state, vote)
    root = add_late_heze_block(spec, post_spec, store, state, fork_slot - 1, [vote])

    for block_vote in store.blocks[root].body.attestations:
        expect_assertion_error(lambda vote=block_vote: post_spec.on_attestation(store, vote))
        post_spec.on_attestation(store, block_vote, is_from_block=True)
    message = post_spec.LatestMessage(slot=fork_slot - 2, root=voted_root, payload_present=False)
    assert store.latest_messages == dict.fromkeys(voters, message)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
@never_bls
def test_get_head_counts_votes_for_the_last_heze_block(spec, phases, state):
    """
    The votes of the last Heze slot keep its block the head when the first Izar
    block does not build on it, and still count after the upgrade epoch.
    """
    post_spec, store, _ = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    izar_state = state.copy()
    spec.process_slots(izar_state, fork_slot)
    izar_state = post_spec.upgrade_to_izar(izar_state)
    heze_root = add_late_heze_block(spec, post_spec, store, state, fork_slot - 1)

    signed_block = _state_transition_and_sign_block_at_slot(post_spec, izar_state)
    post_spec.on_block(store, signed_block)
    izar_root = signed_block.message.hash_tree_root()
    assert store.proposer_boost_root == izar_root
    assert post_spec.get_head(store).root == izar_root

    for vote in get_valid_attestations_at_slot(state, spec, state.slot):
        post_spec.on_attestation(store, vote)
    assert post_spec.get_head(store).root == heze_root

    node = post_spec.ForkChoiceNode(root=heze_root, payload_status=post_spec.PAYLOAD_STATUS_PENDING)
    weight = post_spec.get_weight(store, node)
    assert weight > 0
    next_epoch_slot = fork_slot + post_spec.SLOTS_PER_EPOCH
    time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, next_epoch_slot)
    post_spec.on_tick(store, time_ms)
    assert post_spec.get_weight(store, node) == weight
    assert post_spec.get_head(store).root == heze_root


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides({**NO_ORBIT, "CORE_SIZE": CAP, "IZAR_FORK_EPOCH": FORK_EPOCH})
@with_state
@never_bls
def test_on_attestation_keeps_newer_votes_across_the_upgrade(spec, phases, state):
    """
    A vote of the upgrade epoch replaces the same validator's vote from before
    the upgrade, and a vote from a late Heze block does not replace it.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    heze_root = add_late_heze_block(spec, post_spec, store, state, fork_slot - 2)
    heze_vote = get_valid_attestation(spec, state, slot=state.slot)
    post_spec.on_attestation(store, heze_vote)
    heze_voters = set(store.latest_messages)

    # Every member of the core votes for the root in the upgrade epoch
    last_slot = fork_slot + post_spec.SLOTS_PER_EPOCH - 1
    izar_state = post_spec.get_checkpoint_state(store, store.justified_checkpoint).copy()
    post_spec.process_slots(izar_state, last_slot)
    time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, last_slot + 1)
    post_spec.on_tick(store, time_ms)
    for slot in range(fork_slot, last_slot + 1):
        for vote in get_valid_attestations_at_slot(izar_state, post_spec, slot):
            post_spec.on_attestation(store, vote)
    core = post_spec.get_fork_choice_indices(izar_state)
    assert 0 < len(heze_voters & core) < len(heze_voters)

    late_root = add_late_heze_block(spec, post_spec, store, state, fork_slot - 1, [heze_vote])
    for vote in store.blocks[late_root].body.attestations:
        post_spec.on_attestation(store, vote, is_from_block=True)
    for index in heze_voters:
        expected_root = root if index in core else heze_root
        assert store.latest_messages[index].root == expected_root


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
