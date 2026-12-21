from eth_consensus_specs.test.context import (
    spec_state_test,
    with_gloas_and_later,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing,
)
from eth_consensus_specs.test.helpers.gossip import (
    get_filename,
    get_seen,
    get_store_from_state,
    run_validate_gossip,
)


def _assert_attester_slashing_ignored(spec, state, attester_slashing):
    yield "topic", "meta", "attester_slashing"
    yield "state", state

    store, signed_anchor = get_store_from_state(spec, state)
    yield get_filename(signed_anchor), signed_anchor
    yield "blocks", "meta", [{"block": get_filename(signed_anchor)}]

    seen = get_seen(spec)
    yield get_filename(attester_slashing), attester_slashing

    result, reason = run_validate_gossip(
        spec, seen=seen, store=store, attester_slashing=attester_slashing
    )
    assert result == "ignore"
    assert reason == "attester slashings are disabled"
    assert len(seen.attester_slashing_indices) == 0

    yield (
        "messages",
        "meta",
        [
            {
                "message": get_filename(attester_slashing),
                "expected": "ignore",
                "reason": reason,
            }
        ],
    )


@with_gloas_and_later
@spec_state_test
def test_gossip_attester_slashing__ignore_valid(spec, state):
    """
    Test that an attester slashing which was valid before Gloas is ignored.
    """
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    yield from _assert_attester_slashing_ignored(spec, state, attester_slashing)


@with_gloas_and_later
@spec_state_test
def test_gossip_attester_slashing__ignore_not_slashable_data(spec, state):
    """
    Test that an attester slashing which was rejected before Gloas is ignored,
    since the check for disabled attester slashings comes first.
    """
    attester_slashing = get_valid_attester_slashing(spec, state, signed_1=True, signed_2=True)
    attester_slashing.attestation_2.data = attester_slashing.attestation_1.data.copy()
    yield from _assert_attester_slashing_ignored(spec, state, attester_slashing)
