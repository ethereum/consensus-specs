from eth_consensus_specs.test.context import (
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.pq.fork import register_xmss_pubkeys

# Minimal genesis has 64 validators; half of them register and a cap of 16 cuts
# the registered ones, so the attesting set differs from the Heze active set
CAP = 16
FORK_EPOCH = 2


def setup_heze_store(spec, state):
    register_xmss_pubkeys(spec, state, range(0, len(state.validators), 2))
    store, genesis_block = get_genesis_forkchoice_store_and_block(spec, state)
    return store, spec.hash_tree_root(genesis_block)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides({"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_fork_choice_weighs_upgraded_justified_state(spec, phases, state):
    """
    The justified checkpoint state of a store that ran the Heze fork choice has
    no attesting set. Once upgraded, the PQ fork choice weighs the votes of the
    attesting set the upgrade forms, and not those of the reserve.
    """
    post_spec = phases[PQ]
    store, root = setup_heze_store(spec, state)
    justified_state = store.checkpoint_states[store.justified_checkpoint]
    assert not hasattr(justified_state, "attester_records")

    post_spec.upgrade_checkpoint_states(store)

    justified_state = store.checkpoint_states[store.justified_checkpoint]
    epoch = post_spec.get_current_epoch(justified_state)
    attesting = list(post_spec.get_active_validator_indices(justified_state, epoch))
    assert len(attesting) == CAP
    assert post_spec.get_total_active_balance(justified_state) == sum(
        justified_state.validators[index].effective_balance for index in attesting
    )
    # Running it again changes nothing
    pre_root = justified_state.hash_tree_root()
    post_spec.upgrade_checkpoint_states(store)
    assert store.checkpoint_states[store.justified_checkpoint].hash_tree_root() == pre_root

    # One attesting validator and one of the reserve vote for the genesis block
    reserve = next(index for index in range(len(state.validators)) if index % 2 == 1)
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
@with_config_overrides({"MAX_ACTIVE_VALIDATORS": CAP, "PQ_FORK_EPOCH": FORK_EPOCH})
@with_state
def test_store_target_checkpoint_state_upgrades_across_the_upgrade(spec, phases, state):
    """
    A target checkpoint state computed from a block state from before the
    upgrade is processed by Heze up to the upgrade or the target, whichever is
    earlier, and upgraded there, and then processed by PQ up to the target.
    """
    post_spec = phases[PQ]
    store, root = setup_heze_store(spec, state)
    genesis_state = store.block_states[root]

    for target_epoch in (1, FORK_EPOCH, FORK_EPOCH + 1):
        target = post_spec.Checkpoint(epoch=target_epoch, root=root)
        post_spec.store_target_checkpoint_state(store, target)
        target_state = store.checkpoint_states[target]
        assert target_state.fork.current_version == post_spec.config.PQ_FORK_VERSION
        assert target_state.slot == post_spec.compute_start_slot_at_epoch(target_epoch)

        expected = genesis_state.copy()
        upgrade_epoch = min(target_epoch, FORK_EPOCH)
        spec.process_slots(expected, spec.compute_start_slot_at_epoch(upgrade_epoch))
        expected = post_spec.upgrade_to_pq(expected)
        if upgrade_epoch < target_epoch:
            post_spec.process_slots(expected, post_spec.compute_start_slot_at_epoch(target_epoch))
        assert target_state.hash_tree_root() == expected.hash_tree_root()
        assert len(post_spec.get_active_validator_indices(target_state, target_epoch)) == CAP
