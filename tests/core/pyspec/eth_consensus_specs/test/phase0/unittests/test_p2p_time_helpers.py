from eth_consensus_specs.test.context import spec_state_test, with_all_phases
from eth_consensus_specs.test.helpers.fork_choice import get_genesis_forkchoice_store


def get_store_and_time_before_genesis(spec, state):
    """
    Return a store with a non-zero genesis time, and the latest time at which a
    clock ahead by ``MAXIMUM_GOSSIP_CLOCK_DISPARITY`` is still before genesis.
    """
    state.genesis_time = spec.Uint64(1000)
    store = get_genesis_forkchoice_store(spec, state)
    current_time_ms = store.genesis_time_ms - spec.config.MAXIMUM_GOSSIP_CLOCK_DISPARITY - 1
    return store, current_time_ms


@with_all_phases
@spec_state_test
def test_is_future_slot_before_genesis(spec, state):
    store, current_time_ms = get_store_and_time_before_genesis(spec, state)
    assert spec.is_future_slot(store, spec.GENESIS_SLOT, current_time_ms)
    assert not spec.is_future_slot(store, spec.GENESIS_SLOT, current_time_ms + 1)


@with_all_phases
@spec_state_test
def test_is_future_epoch_before_genesis(spec, state):
    store, current_time_ms = get_store_and_time_before_genesis(spec, state)
    assert spec.is_future_epoch(store, spec.GENESIS_EPOCH, current_time_ms)
    assert not spec.is_future_epoch(store, spec.GENESIS_EPOCH, current_time_ms + 1)
