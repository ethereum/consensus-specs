from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_attester_slashing_with_targets,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store_and_block
from eth_consensus_specs.test.helpers.gloas.proposer_preferences import (
    build_signed_proposer_preferences,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_fork_schedule,
    get_seen,
    run_validate_gossip,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import get_payload_attestation_message_signature
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

# The gossip checks at the upgrade that no ``gossip_validation`` vector can test
# on its own: their messages refer to blocks from before the upgrade, which that
# format cannot hold. The blocks here are of Izar from genesis.


def import_blocks(spec, store, state, slot):
    """
    Import an empty block in each slot from the slot of ``state`` to ``slot``.
    """
    while state.slot < slot:
        block = build_empty_block_for_next_slot(spec, state)
        signed_block = state_transition_and_sign_block(spec, state, block)
        spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, block.slot))
        spec.on_block(store, signed_block)


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_payload_attestation_message_gossip__reject_slot_before_upgrade(spec, state):
    """
    A payload attestation message for the last slot before the upgrade is
    rejected at the start of the upgrade epoch, when the clock disparity still
    counts that slot as current.
    """
    store, _ = get_genesis_forkchoice_store_and_block(spec, state)
    fork_slot = spec.compute_start_slot_at_epoch(spec.config.IZAR_FORK_EPOCH)
    import_blocks(spec, store, state, fork_slot - 1)
    message = spec.PayloadAttestationMessage(
        validator_index=spec.get_ptc(state, state.slot)[0],
        data=spec.PayloadAttestationData(
            beacon_block_root=spec.get_head(store).root,
            slot=state.slot,
            payload_present=True,
            blob_data_available=True,
        ),
    )
    message.signature = get_payload_attestation_message_signature(
        spec, state, message, privkeys[message.validator_index]
    )
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    assert spec.is_current_slot(store, state.slot, current_time_ms)

    result, reason = run_validate_gossip(
        spec,
        seen=get_seen(spec),
        store=store,
        payload_attestation_message=message,
        current_time_ms=current_time_ms,
    )

    assert result == "reject"
    assert reason == "payload attestation's slot is pre-izar"


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_proposer_preferences_gossip__ignore_upgrade_epoch(spec, state):
    """
    Proposer preferences for a slot of the upgrade epoch, whose proposers the
    upgrade draws again, are ignored. Those for the epoch after it are valid.
    """
    store, _ = get_genesis_forkchoice_store_and_block(spec, state)
    seen = get_seen(spec)
    fork_epoch = spec.config.IZAR_FORK_EPOCH
    for proposal_epoch, expected in (
        (fork_epoch, ("ignore", "proposal epoch is the upgrade epoch")),
        (fork_epoch + 1, ("valid", None)),
    ):
        # The proposers of the epoch are known in the epoch before it
        proposal_slot = spec.compute_start_slot_at_epoch(proposal_epoch)
        import_blocks(spec, store, state, proposal_slot - spec.SLOTS_PER_EPOCH + 1)
        signed_preferences = build_signed_proposer_preferences(
            spec,
            state,
            proposal_slot=proposal_slot,
            validator_index=state.proposer_lookahead[spec.SLOTS_PER_EPOCH],
        )

        result = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            signed_proposer_preferences=signed_preferences,
            current_time_ms=store.time_ms,
        )

        assert result == expected


@with_izar_and_later
@spec_state_test
def test_attester_slashing_gossip__ignore_future_fork_target(spec, state):
    """
    An attester slashing is ignored when either of its attestations targets a
    fork of the schedule that has not yet activated, and valid when both target
    the epoch before it. No vector can test this until a fork follows Izar.
    """
    store, _ = get_genesis_forkchoice_store_and_block(spec, state)
    seen = get_seen(spec)
    schedule = {**get_fork_schedule(spec), spec.Version("0xffffffff"): spec.Epoch(2)}
    ignored = ("ignore", "attester slashing targets a future fork")
    for targets, expected in (
        ((2, 1), ignored),
        ((1, 2), ignored),
        ((1, 1), ("valid", None)),
    ):
        attester_slashing = get_attester_slashing_with_targets(spec, state, targets)
        result = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            attester_slashing=attester_slashing,
            fork_schedule=schedule,
            current_time_ms=store.time_ms,
        )
        assert result == expected
