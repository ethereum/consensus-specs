from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_configured_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.attester_slashings import get_valid_attester_slashing
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block


@with_izar_and_later
@spec_configured_state_test(
    {
        "ATTESTER_SLASHINGS_DISABLED_EPOCH": 1,
        "IZAR_FORK_EPOCH": 2,
        "ATTESTER_SLASHINGS_ENABLED_EPOCH": 3,
    },
    activate_at_genesis=True,
)
def test_on_block_attester_slashings_disabled(spec, state):
    """
    A block with an attester slashing is invalid from
    ``ATTESTER_SLASHINGS_DISABLED_EPOCH`` until
    ``ATTESTER_SLASHINGS_ENABLED_EPOCH``, before or after the upgrade, though
    the store has reached the latter. It is valid on both sides of these epochs,
    and a block without one is valid in all of them.
    """
    slots_per_epoch = spec.SLOTS_PER_EPOCH
    upgrade_slot = spec.Slot(2 * slots_per_epoch)
    current_slot = spec.Slot(3 * slots_per_epoch)
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)

    for slot, attester_slashings, valid in (
        (slots_per_epoch - 1, [attester_slashing], True),
        (slots_per_epoch, [attester_slashing], False),
        (upgrade_slot - 1, [attester_slashing], False),
        (upgrade_slot, [attester_slashing], False),
        (current_slot - 1, [attester_slashing], False),
        (current_slot - 1, [], True),
        (current_slot, [attester_slashing], True),
    ):
        store = get_genesis_forkchoice_store(spec, state)
        spec.on_tick(store, spec.compute_time_at_slot_ms(store.genesis_time_ms, current_slot))

        block = build_empty_block(spec, state, slot=slot)
        block.body.attester_slashings = spec.AttesterSlashings(data=attester_slashings)
        signed_block = state_transition_and_sign_block(spec, state.copy(), block)
        block_root = signed_block.message.hash_tree_root()

        if valid:
            spec.on_block(store, signed_block)
        else:
            expect_assertion_error(
                lambda store=store, signed_block=signed_block: spec.on_block(store, signed_block)
            )
        assert (block_root in store.blocks) is valid
