from eth_consensus_specs.test.context import (
    always_bls,
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing,
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attester_slashing,
    setup_one_block_store,
    tick_store_to_slot,
)


@with_izar_and_later
@spec_configured_state_test(
    {
        "ATTESTER_SLASHINGS_DISABLED_EPOCH": 0,
        "ATTESTER_SLASHINGS_ENABLED_EPOCH": 1,
    },
    activate_at_genesis=True,
)
def test_on_attester_slashing_when_enabled_again(spec, state):
    """
    Test that on_attester_slashing rejects an attester slashing in the last slot
    before ``ATTESTER_SLASHINGS_ENABLED_EPOCH`` and accepts it in the next, though
    its attestations are from before that epoch.
    """
    store, _, block_state, _, test_steps = yield from setup_one_block_store(spec, state)

    attester_slashing = get_valid_attester_slashing(spec, block_state, signed_1=True, signed_2=True)
    enabled_slot = spec.compute_start_slot_at_epoch(spec.Epoch(1))

    for slot, valid in ((enabled_slot - 1, False), (enabled_slot, True)):
        tick_store_to_slot(spec, store, slot, test_steps)
        assert len(store.equivocating_indices) == 0
        yield from add_attester_slashing(spec, store, attester_slashing, test_steps, valid=valid)
    assert store.equivocating_indices == set(attester_slashing.attestation_1.attesting_indices)
    yield "steps", test_steps


@with_izar_and_later
@spec_state_test
@always_bls
def test_on_attester_slashing_records_shared_indices(spec, state):
    """
    Test that on_attester_slashing records only the indices that both
    attestations share, and rejects an attester slashing with data that is not
    slashable or with a signature of attestation_2 that does not verify.
    """
    store, _, block_state, _, test_steps = yield from setup_one_block_store(spec, state)

    def get_attester_slashing():
        return get_valid_attester_slashing_by_indices(
            spec, block_state, [1, 2], [2, 3], signed_1=True, signed_2=True
        )

    not_slashable = get_attester_slashing()
    not_slashable.attestation_2 = not_slashable.attestation_1.copy()
    wrong_signature = get_attester_slashing()
    wrong_signature.attestation_2.signature = wrong_signature.attestation_1.signature.copy()

    for attester_slashing in (not_slashable, wrong_signature):
        yield from add_attester_slashing(spec, store, attester_slashing, test_steps, valid=False)
    yield from add_attester_slashing(spec, store, get_attester_slashing(), test_steps)
    assert store.equivocating_indices == {2}
    yield "steps", test_steps
