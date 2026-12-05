from eth_consensus_specs.test.context import expect_assertion_error, spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ

# The last slot whose leaves all fit in a key
LAST_SLOT = 335540223


@with_phases([PQ])
@spec_state_test
def test_leaf_index_at_last_slot(spec, state):
    leaf_offset = spec.XMSS_LEAVES_PER_SLOT - 1
    leaf_index = spec.compute_xmss_leaf_index(spec.Slot(LAST_SLOT), leaf_offset)
    assert leaf_index == spec.XMSS_KEY_LEAVES - 1


@with_phases([PQ])
@spec_state_test
def test_leaf_index_after_last_slot(spec, state):
    expect_assertion_error(
        lambda: spec.compute_xmss_leaf_index(spec.Slot(LAST_SLOT + 1), spec.Uint64(0))
    )
