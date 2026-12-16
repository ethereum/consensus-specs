from eth_consensus_specs.test.context import (
    default_activation_threshold,
    single_phase,
    spec_test,
    with_custom_state,
    with_matching_spec_config,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.payload_attestation import (
    ptc_size_balances,
    setup_verified_parent_with_distinct_ptc,
)


@with_phases([PQ])
@spec_test
@with_custom_state(balances_fn=ptc_size_balances, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
def test_pre_fork_votes_use_their_committee_threshold(spec, state):
    """
    The last block before the fork has a vote list of ``PTC_SIZE`` positions.
    More than ``PTC_SIZE_IZAR // 2`` but at most ``PTC_SIZE // 2`` votes against
    the payload do not make it untimely, so the payload is timely and not both.
    """
    store, block_root, _, _ = yield from setup_verified_parent_with_distinct_ptc(spec, state)

    against = spec.PTC_SIZE_IZAR // 2 + 1
    assert against <= spec.heze.PTC_SIZE // 2
    votes = [False] * against + [True] * (spec.heze.PTC_SIZE - against)
    store.payload_timeliness_vote[block_root] = list(votes)
    store.payload_data_availability_vote[block_root] = list(votes)

    assert spec.payload_timeliness(store, block_root, timely=True)
    assert not spec.payload_timeliness(store, block_root, timely=False)
    assert spec.payload_data_availability(store, block_root, available=True)
    assert not spec.payload_data_availability(store, block_root, available=False)
