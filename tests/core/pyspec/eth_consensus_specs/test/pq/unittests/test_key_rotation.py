import pytest

from eth_consensus_specs.test.context import always_bls, spec_state_test, with_phases
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import privkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.proposer_slashings import get_valid_proposer_slashing
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

INDEX = 1
NEW = 930


def handoff(spec, state, index=INDEX, new=NEW, leaf=33000, switch=None):
    if switch is None:
        switch = spec.get_current_epoch(state) + 4 + spec.MIN_SEED_LOOKAHEAD
    rotation = spec.KeyRotation(
        validator_index=index,
        new_pubkey=xmss_pubkeys[new],
        switch_epoch=switch,
    )
    message = spec.KeyRotationAuthorization(
        current_pubkey=state.validators[index].pubkey, rotation=rotation
    )
    root = spec.compute_signing_root(message, spec.get_domain(state, spec.DOMAIN_KEY_ROTATION))
    return spec.SignedKeyRotation(
        message=message,
        current_signature=spec.xmss_sign(privkeys[index], leaf, root),
        new_signature=spec.xmss_sign(privkeys[new], leaf, root),
    )


def rejected(spec, state, signed):
    before = state.hash_tree_root()
    with pytest.raises(AssertionError):
        spec.process_key_rotation(state, signed)
    assert state.hash_tree_root() == before


def vote(spec, state, source, target, key, leaf, root=b"\x00" * 32):
    data = spec.AttestationData(
        slot=spec.compute_start_slot_at_epoch(target),
        beacon_block_root=root,
        source=spec.Checkpoint(epoch=source),
        target=spec.Checkpoint(epoch=target),
    )
    domain = spec.get_domain(state, spec.DOMAIN_BEACON_ATTESTER, target)
    root = spec.compute_signing_root(data, domain)
    return spec.IndexedAttestation(
        attesting_indices=[INDEX], data=data, signature=[spec.xmss_sign(privkeys[key], leaf, root)]
    )


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_block_and_duty_boundary(spec, state):
    signed = handoff(spec, state)
    rotation = signed.message.rotation
    before = state.copy()
    block = build_empty_block_for_next_slot(spec, state)
    block.body.key_rotations.append(signed)
    state_transition_and_sign_block(spec, state, block)
    assert list(state.key_rotations) == [rotation]
    assert state.validators[INDEX] == before.validators[INDEX]
    assert state.balances[INDEX] == before.balances[INDEX]
    switch = rotation.switch_epoch
    assert switch == spec.MIN_SEED_LOOKAHEAD + 4
    assert spec.get_validator_signing_pubkey(state, INDEX, switch - 1) == xmss_pubkeys[INDEX]
    assert spec.get_validator_signing_pubkey(state, INDEX, switch) == xmss_pubkeys[NEW]
    assert spec.get_validator_signing_pubkey(before, INDEX, switch) == xmss_pubkeys[INDEX]
    assert spec.get_validator_signing_pubkey(state, 0, switch) == xmss_pubkeys[0]
    assert not spec.is_valid_indexed_attestation(
        state, vote(spec, state, 0, switch - 1, NEW, 33001)
    )
    assert not spec.is_valid_indexed_attestation(state, vote(spec, state, 0, switch, INDEX, 33002))


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_surround_vote_across_switch(spec, state):
    signed = handoff(spec, state)
    spec.process_key_rotation(state, signed)
    switch = signed.message.rotation.switch_epoch
    spec.process_slots(state, spec.compute_start_slot_at_epoch(switch + 1))
    outer = vote(spec, state, 0, switch, NEW, 33003)
    inner = vote(spec, state, 1, switch - 1, INDEX, 33004)
    evidence = spec.AttesterSlashing(attestation_1=outer, attestation_2=inner)
    spec.process_attester_slashing(state, evidence)
    assert state.validators[INDEX].slashed


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_old_proposer_evidence(spec, state):
    evidence = get_valid_proposer_slashing(
        spec, state, slashed_index=INDEX, signed_1=True, signed_2=True
    )
    signed = handoff(spec, state)
    spec.process_key_rotation(state, signed)
    spec.process_slots(
        state,
        spec.compute_start_slot_at_epoch(signed.message.rotation.switch_epoch + 1),
    )
    spec.process_proposer_slashing(state, evidence)
    assert state.validators[INDEX].slashed


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_requires_both_proofs_and_correct_chain(spec, state):
    signed = handoff(spec, state)
    for field in ("current_signature", "new_signature"):
        invalid = signed.copy()
        setattr(invalid, field, spec.XMSSSignature())
        rejected(spec, state, invalid)
    changed = signed.copy()
    changed.message.rotation.new_pubkey = xmss_pubkeys[NEW + 1]
    rejected(spec, state, changed)
    other = state.copy()
    other.genesis_validators_root = spec.Root(b"\x42" * 32)
    rejected(spec, other, signed)
    state.slot = spec.compute_start_slot_at_epoch(1)
    rejected(spec, state, signed)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_one_time_and_exclusive(spec, state):
    signed = handoff(spec, state)
    rejected(spec, state, handoff(spec, state, new=2, leaf=33005))
    spec.process_key_rotation(state, signed)
    rejected(spec, state, signed)
    rejected(spec, state, handoff(spec, state, new=NEW + 1, leaf=33006))
    rejected(spec, state, handoff(spec, state, index=2, leaf=33007))
    with pytest.raises(ValueError, match="SignedKeyRotations holds at most 1"):
        spec.SignedKeyRotations(data=[signed, signed])


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_rejects_ineligible_and_reserved(spec, state):
    signed = handoff(spec, state)
    for field, value in (("slashed", True), ("exit_epoch", 10), ("activation_epoch", 10)):
        other = state.copy()
        setattr(other.validators[INDEX], field, value)
        rejected(spec, other, signed)
    new_key = signed.message.rotation.new_pubkey
    other = state.copy()
    other.validator_preregistrations.append(spec.ValidatorPreregistration(pubkey=new_key))
    rejected(spec, other, signed)
    other = state.copy()
    other.pending_deposits.append(spec.PendingDeposit(pubkey=spec.XMSS_DEPOSIT_PREFIX + new_key))
    rejected(spec, other, signed)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_deposit_alias_and_preregistration(spec, state):
    signed = handoff(spec, state)
    spec.process_key_rotation(state, signed)
    before = state.balances[INDEX]
    count = len(state.validators)
    for key in (xmss_pubkeys[INDEX], xmss_pubkeys[NEW]):
        deposit = spec.PendingDeposit(pubkey=spec.XMSS_DEPOSIT_PREFIX + key, amount=10)
        spec.apply_pending_deposit(state, deposit)
        spec.process_validator_preregistration_request(
            state, spec.ValidatorPreregistrationRequest(pubkey=key)
        )
    assert len(state.validators) == count
    assert state.balances[INDEX] == before + 20
    assert len(state.validator_preregistrations) == 0


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_finality_stall_and_missed_inclusion(spec, state):
    signed = handoff(spec, state)
    message = signed.message
    switch = message.rotation.switch_epoch
    assert spec.get_safe_duty_pubkey(state, message, switch - 1) == xmss_pubkeys[INDEX]
    assert spec.get_safe_duty_pubkey(state, message, switch) is None
    included = state.copy()
    spec.process_key_rotation(included, signed)
    assert spec.get_safe_duty_pubkey(included, message, switch) is None
    for branch in (state, included):
        spec.process_slots(branch, spec.compute_start_slot_at_epoch(1))
    assert spec.get_safe_duty_pubkey(included, message, switch) == xmss_pubkeys[NEW]
    assert spec.get_safe_duty_pubkey(state, message, switch) == xmss_pubkeys[INDEX]
    other = message.copy()
    other.rotation.new_pubkey = xmss_pubkeys[NEW + 1]
    assert spec.get_safe_duty_pubkey(included, other, switch) is None


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_block_signature_after_switch(spec, state):
    signed = handoff(spec, state)
    spec.process_key_rotation(state, signed)
    switch = signed.message.rotation.switch_epoch
    spec.process_slots(state, spec.compute_start_slot_at_epoch(switch))
    block = spec.BeaconBlock(slot=state.slot, proposer_index=INDEX)
    root = spec.compute_signing_root(block, spec.get_domain(state, spec.DOMAIN_BEACON_PROPOSER))
    for key in (INDEX, NEW):
        signature = spec.xmss_sign(privkeys[key], 33008, root)
        proposal = spec.SignedBeaconBlock(message=block, signature=signature)
        assert spec.verify_block_signature(state, proposal) == (key == NEW)


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_inclusion_window(spec, state):
    last = 2
    signed = handoff(spec, state, switch=last + 4 + spec.MIN_SEED_LOOKAHEAD)
    late = state.copy()
    spec.process_slots(late, spec.compute_start_slot_at_epoch(last + 1))
    rejected(spec, late, signed)
    spec.process_slots(state, spec.compute_start_slot_at_epoch(last))
    spec.process_key_rotation(state, signed)
    assert list(state.key_rotations) == [signed.message.rotation]


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_lookahead_cap(spec, state):
    cap = spec.get_current_epoch(state) + spec.MAX_KEY_ROTATION_LOOKAHEAD
    rejected(spec, state, handoff(spec, state, switch=cap + 1))
    spec.process_key_rotation(state, handoff(spec, state, leaf=33013, switch=cap))
    assert state.key_rotations[0].switch_epoch == cap


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_rejected_in_inactivity_leak(spec, state):
    epoch = spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 1
    spec.process_slots(state, spec.compute_start_slot_at_epoch(epoch))
    assert not spec.is_in_inactivity_leak(state)
    healthy = state.copy()
    spec.process_key_rotation(healthy, handoff(spec, healthy))
    spec.process_slots(state, spec.compute_start_slot_at_epoch(epoch + 1))
    assert spec.is_in_inactivity_leak(state)
    rejected(spec, state, handoff(spec, state, leaf=33011))


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_evidence_from_either_key(spec, state):
    signed = handoff(spec, state)
    spec.process_key_rotation(state, signed)
    switch = signed.message.rotation.switch_epoch
    spec.process_slots(state, spec.compute_start_slot_at_epoch(switch + 1))
    proposals = get_valid_proposer_slashing(
        spec, state, slashed_index=INDEX, signed_1=True, signed_2=True
    )
    retired = vote(spec, state, 0, switch, INDEX, 33009, root=b"\x01" * 32)
    current = vote(spec, state, 0, switch, NEW, 33010)
    unknown = vote(spec, state, 0, switch, NEW + 1, 33012)
    assert not spec.is_valid_indexed_attestation(state, retired)
    assert spec.is_valid_slashing_attestation(state, retired)
    assert not spec.is_valid_slashing_attestation(state, unknown)
    votes = state.copy()
    evidence = spec.AttesterSlashing(attestation_1=retired, attestation_2=current)
    spec.process_attester_slashing(votes, evidence)
    assert votes.validators[INDEX].slashed
    spec.process_proposer_slashing(state, proposals)
    assert state.validators[INDEX].slashed


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_allows_builder_key(spec, state):
    signed = handoff(spec, state)
    state.builders.append(spec.Builder(pubkey=signed.message.rotation.new_pubkey))
    spec.process_key_rotation(state, signed)
    assert list(state.key_rotations) == [signed.message.rotation]
