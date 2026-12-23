from types import SimpleNamespace

import pytest

from eth_consensus_specs.phase0 import minimal as spec
from eth_consensus_specs.test.helpers.genesis import create_genesis_state

from .instantiators.helpers import (
    attest_to_slot,
    FCTestData,
    make_events,
    ProtocolMessage,
)


@pytest.mark.parametrize(
    ("slot_1", "slot_2", "expected_slot"),
    [(8, 17, 18), (17, 8, 18), (8, 8, 9)],
)
def test_make_events_attester_slashing(slot_1, slot_2, expected_slot):
    # Exercise scheduling only, without validating the slashing or its signatures.
    slashing = spec.AttesterSlashing(
        attestation_1=spec.IndexedAttestation(data=spec.AttestationData(slot=slot_1)),
        attestation_2=spec.IndexedAttestation(data=spec.AttestationData(slot=slot_2)),
    )
    block = spec.SignedBeaconBlock(message=spec.BeaconBlock(slot=expected_slot - 1))
    test_data = FCTestData(
        meta={},
        anchor_block=None,
        anchor_state=SimpleNamespace(genesis_time=100, slot=0),
        blocks=[ProtocolMessage(block)],
        slashings=[ProtocolMessage(slashing)],
    )

    events = make_events(spec, test_data)

    assert [event for event in events if event[0] != "tick"] == [
        ("block", block, True),
        ("attester_slashing", slashing, True),
    ]
    assert events[-2:] == [
        ("tick", spec.compute_time_at_slot(100, expected_slot), None),
        ("attester_slashing", slashing, True),
    ]


def test_attest_to_slot_with_only_validator_zero_participating():
    state = create_genesis_state(
        spec,
        [spec.MAX_EFFECTIVE_BALANCE] * 64,
        spec.MAX_EFFECTIVE_BALANCE,
    )
    slot = next(
        slot
        for slot in range(int(spec.SLOTS_PER_EPOCH))
        if any(
            0 in spec.get_beacon_committee(state, slot, index)
            for index in range(int(spec.get_committee_count_per_slot(state, spec.GENESIS_EPOCH)))
        )
    )
    state.slot = slot

    attestations = attest_to_slot(
        spec,
        state,
        slot,
        lambda committee: {0} & set(committee),
    )

    assert len(attestations) == 1
    assert spec.get_attesting_indices(state, attestations[0]) == {0}
