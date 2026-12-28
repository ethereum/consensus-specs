from types import SimpleNamespace

import pytest

from eth_consensus_specs.electra import minimal as electra_spec
from eth_consensus_specs.fulu import minimal as fulu_spec
from eth_consensus_specs.gloas import minimal as gloas_spec
from eth_consensus_specs.phase0 import minimal as spec
from eth_consensus_specs.test.context import (
    default_activation_threshold,
    default_balances,
    get_copy_of_spec,
    spec_with_config_overrides,
)
from eth_consensus_specs.test.helpers.attester_slashings import get_valid_attester_slashing
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.state import next_slot
from eth_consensus_specs.utils import bls

from .instantiators.helpers import (
    attest_to_slot,
    FCTestData,
    make_events,
    produce_block,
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


@pytest.mark.parametrize(
    ("fork_spec", "disabled_epoch", "expected_included"),
    [
        (electra_spec, 0, True),
        (fulu_spec, 0, False),
        (fulu_spec, 1, True),
        (gloas_spec, 0, False),
        (gloas_spec, 1, True),
    ],
)
def test_produce_block_attester_slashing(monkeypatch, fork_spec, disabled_epoch, expected_included):
    # The blocks of the generator have no valid signatures
    monkeypatch.setattr(bls, "bls_active", False)
    fork_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(fork_spec), {"ATTESTER_SLASHINGS_DISABLED_EPOCH": disabled_epoch}
    )
    state = create_genesis_state(
        fork_spec, default_balances(fork_spec), default_activation_threshold(fork_spec)
    )
    attester_slashing = get_valid_attester_slashing(fork_spec, state, signed_1=True, signed_2=True)
    next_slot(fork_spec, state)

    signed_block, _, _, not_included_attester_slashings, _ = produce_block(
        fork_spec, state, [], [attester_slashing]
    )

    included_attester_slashings = list(signed_block.message.body.attester_slashings)
    if expected_included:
        assert included_attester_slashings == [attester_slashing]
        assert not_included_attester_slashings == []
    else:
        assert included_attester_slashings == []
        assert not_included_attester_slashings == [attester_slashing]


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
