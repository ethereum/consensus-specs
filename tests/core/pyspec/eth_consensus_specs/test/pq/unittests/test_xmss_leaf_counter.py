from eth_consensus_specs.test.context import expect_assertion_error, spec_state_test, with_phases
from eth_consensus_specs.test.helpers.constants import PQ


@with_phases([PQ])
@spec_state_test
def test_leaf_counter_last_leaf(spec, state):
    last_leaf = spec.XMSS_KEY_LEAVES - 1
    counter = spec.XMSSLeafCounter(next_leaf_index=last_leaf)
    assert spec.get_next_xmss_leaf_index(counter) == last_leaf
    assert counter.next_leaf_index == spec.XMSS_KEY_LEAVES


@with_phases([PQ])
@spec_state_test
def test_leaf_counter_after_last_leaf(spec, state):
    counter = spec.XMSSLeafCounter(next_leaf_index=spec.XMSS_KEY_LEAVES - 1)
    spec.get_next_xmss_leaf_index(counter)
    expect_assertion_error(lambda: spec.get_next_xmss_leaf_index(counter))
