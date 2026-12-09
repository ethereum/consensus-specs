from eth_consensus_specs.test.context import (
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.pq.fork import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.reserve import NO_ORBIT

# Every validator registers, and the cap leaves the rest in the reserve. It is at
# least the slots of an epoch on both presets, so that every slot has a committee
# member to draw the PTC from.
CAP = 32
FORK_EPOCH = 2


def upgrade_checkpoint_states(post_spec, store):
    """
    Replace each checkpoint state from before the upgrade with its upgrade, as
    the PQ fork choice requires when the store reaches the upgrade epoch.
    """
    for checkpoint, checkpoint_state in store.checkpoint_states.items():
        if checkpoint_state.fork.current_version != post_spec.config.PQ_FORK_VERSION:
            store.checkpoint_states[checkpoint] = post_spec.upgrade_to_pq(checkpoint_state.copy())


def compute_target_checkpoint_state(spec, post_spec, block_state, target_epoch):
    """
    A target checkpoint state from a block state from before the upgrade:
    processed by Heze up to the upgrade or the target, upgraded there, then
    processed by PQ up to the target.
    """
    state = block_state.copy()
    upgrade_epoch = min(target_epoch, post_spec.config.PQ_FORK_EPOCH)
    upgrade_slot = spec.compute_start_slot_at_epoch(upgrade_epoch)
    if state.slot < upgrade_slot:
        spec.process_slots(state, upgrade_slot)
    state = post_spec.upgrade_to_pq(state)
    target_slot = post_spec.compute_start_slot_at_epoch(target_epoch)
    if state.slot < target_slot:
        post_spec.process_slots(state, target_slot)
    return state


def setup_heze_store(spec, state):
    register_xmss_pubkeys(spec, state)
    store, genesis_block = get_genesis_forkchoice_store_and_block(spec, state)
    return store, spec.hash_tree_root(genesis_block)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({**NO_ORBIT, "MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_fork_choice_weighs_upgraded_justified_state(spec, phases, state):
    """
    The justified checkpoint state of a store that ran the Heze fork choice has
    no attesting set. Once upgraded, the PQ fork choice weighs the votes of the
    attesting set the upgrade forms, and not those outside it.
    """
    post_spec = phases[PQ]
    store, root = setup_heze_store(spec, state)
    justified_state = store.checkpoint_states[store.justified_checkpoint]
    assert not hasattr(justified_state, "attesting_sets")

    upgrade_checkpoint_states(post_spec, store)

    justified_state = store.checkpoint_states[store.justified_checkpoint]
    epoch = post_spec.get_current_epoch(justified_state)
    attesting = list(post_spec.get_active_validator_indices(justified_state, epoch))
    assert len(attesting) == CAP
    assert post_spec.get_total_active_balance(justified_state) == sum(
        justified_state.validators[index].effective_balance for index in attesting
    )
    # Running it again changes nothing
    pre_root = justified_state.hash_tree_root()
    upgrade_checkpoint_states(post_spec, store)
    assert store.checkpoint_states[store.justified_checkpoint].hash_tree_root() == pre_root

    # One attesting validator and one of the reserve vote for the genesis block
    reserve = next(index for index in range(len(state.validators)) if index not in attesting)
    for index in (attesting[0], reserve):
        store.latest_messages[index] = post_spec.LatestMessage(
            slot=0, root=root, payload_present=False
        )
    node = post_spec.ForkChoiceNode(root=root, payload_status=post_spec.PAYLOAD_STATUS_PENDING)
    score = post_spec.get_attestation_score(store, node, justified_state)
    assert score == justified_state.validators[attesting[0]].effective_balance
    assert post_spec.get_head(store).root == root


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({**NO_ORBIT, "MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_target_checkpoint_states_across_the_upgrade(spec, phases, state):
    """
    Checkpoint states computed from a block state from before the upgrade, for
    epochs before, at and after the upgrade epoch, all have the attesting set
    the upgrade forms in their epoch. Attestations with a target before the
    upgrade epoch are ignored, so only targets from it on need committees.
    """
    post_spec = phases[PQ]
    store, root = setup_heze_store(spec, state)
    block_state = store.block_states[root]

    for target_epoch in (1, FORK_EPOCH, FORK_EPOCH + 1):
        target_state = compute_target_checkpoint_state(spec, post_spec, block_state, target_epoch)
        assert target_state.fork.current_version == post_spec.config.PQ_FORK_VERSION
        attesting = post_spec.get_active_validator_indices(target_state, target_epoch)
        assert len(attesting) == CAP
        if target_epoch >= FORK_EPOCH:
            slot = post_spec.compute_start_slot_at_epoch(target_epoch)
            committee = post_spec.get_beacon_committee(target_state, slot, 0)
            assert set(committee) <= set(attesting)


def upgrade_block_state(spec, post_spec, block_state):
    """
    A block state from before the upgrade, as fork choice reads it after the
    upgrade: processed by Heze up to the upgrade epoch and upgraded there.
    """
    state = block_state.copy()
    upgrade_slot = spec.compute_start_slot_at_epoch(post_spec.config.PQ_FORK_EPOCH)
    if state.slot < upgrade_slot:
        spec.process_slots(state, upgrade_slot)
    return post_spec.upgrade_to_pq(state)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_pre_upgrade_target_state_has_third_committees(spec, phases, state):
    """
    A checkpoint state of the epoch before the upgrade, upgraded in its own
    epoch, seats the attesting set from that epoch, so its committees for that
    epoch are neither Heze's nor the empty ones of the upgraded chain. This is
    why the PQ fork choice ignores attestations whose target is before the
    upgrade; the ignore rule itself is stated in prose and not tested here.
    """
    post_spec = phases[PQ]
    store, root = setup_heze_store(spec, state)
    block_state = store.block_states[root]
    target_epoch = FORK_EPOCH - 1
    slot = spec.compute_start_slot_at_epoch(target_epoch)

    heze_state = block_state.copy()
    spec.process_slots(heze_state, slot)
    heze_committee = list(spec.get_beacon_committee(heze_state, slot, 0))
    target_state = compute_target_checkpoint_state(spec, post_spec, block_state, target_epoch)
    upgraded_committee = list(post_spec.get_beacon_committee(target_state, slot, 0))
    chain_state = upgrade_block_state(spec, post_spec, block_state)
    chain_committee = list(post_spec.get_beacon_committee(chain_state, slot, 0))

    assert len(chain_committee) == 0
    assert len(upgraded_committee) > 0
    assert upgraded_committee != heze_committee


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_head_block_state_read_through_the_upgrade(spec, phases, state):
    """
    At the first slot after the upgrade the head is still a Heze block, whose
    state has no attesting set, so the PQ accessors that fast confirmation and
    the weak-head check use cannot read it. Processed by Heze up to the
    upgrade epoch and upgraded, it gives the committees of the upgrade epoch
    from the attesting set, and empty committees for the last Heze slot. Read
    the other way, upgraded at its own slot, it would seat the attesting set
    before the upgrade and give that slot members.
    """
    post_spec = phases[PQ]
    store, root = setup_heze_store(spec, state)
    head_state = store.block_states[root]
    slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    assert not hasattr(head_state, "attester_records")

    upgraded = upgrade_block_state(spec, post_spec, head_state)

    attesting = set(post_spec.get_active_validator_indices(upgraded, FORK_EPOCH))
    assert len(attesting) == CAP
    members = set()
    for index in range(post_spec.get_committee_count_per_slot(upgraded, FORK_EPOCH)):
        members |= set(post_spec.get_beacon_committee(upgraded, slot, index))
    assert len(members) > 0
    assert members <= attesting
    assert post_spec.get_total_active_balance(upgraded) == sum(
        upgraded.validators[index].effective_balance for index in attesting
    )
    last_heze_slot = slot - 1
    heze_epoch = post_spec.compute_epoch_at_slot(last_heze_slot)
    for index in range(post_spec.get_committee_count_per_slot(upgraded, heze_epoch)):
        assert len(post_spec.get_beacon_committee(upgraded, last_heze_slot, index)) == 0
    # The wrong reading, upgrading the head state at its own slot
    misread = post_spec.upgrade_to_pq(head_state.copy())
    post_spec.process_slots(misread, slot)
    assert len(post_spec.get_beacon_committee(misread, last_heze_slot, 0)) > 0
