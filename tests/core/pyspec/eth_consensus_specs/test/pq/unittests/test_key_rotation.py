import pytest

from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    spec_configured_state_test,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.keys import privkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.attesting_set import advance_past_shard_committee_period
from eth_consensus_specs.test.helpers.proposer_slashings import get_valid_proposer_slashing
from eth_consensus_specs.test.helpers.state import set_slot_without_processing
from eth_consensus_specs.test.helpers.withdrawals import set_parent_block_full

INDEX = 1
NEW = 930


def rotation_request(spec, state, index=INDEX, new=NEW):
    validator = state.validators[index]
    return spec.KeyRotationRequest(
        source_address=validator.execution_address,
        validator_pubkey=validator.pubkey,
        new_pubkey=xmss_pubkeys[new],
    )


def rotate(spec, state, index=INDEX, new=NEW):
    count = len(state.key_rotations)
    spec.process_key_rotation_request(state, rotation_request(spec, state, index, new))
    assert len(state.key_rotations) == count + 1
    return state.key_rotations[count]


def ignored(spec, state, request):
    before = state.hash_tree_root()
    spec.process_key_rotation_request(state, request)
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


def process_parent_requests(spec, state, requests, requests_root, valid=True):
    set_parent_block_full(spec, state)
    state.latest_execution_payload_bid.execution_requests_root = requests_root
    block = build_empty_block_for_next_slot(spec, state)
    block.body.parent_execution_requests = requests
    spec.process_slots(state, block.slot)
    if valid:
        spec.process_parent_execution_payload(state, block)
    else:
        expect_assertion_error(lambda: spec.process_parent_execution_payload(state, block))


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_request_and_duty_boundary(spec, state):
    requests = spec.ExecutionRequests(
        key_rotations=spec.KeyRotationRequests(data=[rotation_request(spec, state)])
    )
    before = state.copy()
    process_parent_requests(spec, state, requests, spec.hash_tree_root(requests))
    switch = spec.get_current_epoch(state) + 4 + spec.MIN_SEED_LOOKAHEAD
    rotation = spec.KeyRotation(
        validator_index=INDEX, new_pubkey=xmss_pubkeys[NEW], switch_epoch=switch
    )
    assert list(state.key_rotations) == [rotation]
    assert state.validators[INDEX] == before.validators[INDEX]
    assert state.balances[INDEX] == before.balances[INDEX]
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
    switch = rotate(spec, state).switch_epoch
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
    switch = rotate(spec, state).switch_epoch
    spec.process_slots(state, spec.compute_start_slot_at_epoch(switch + 1))
    spec.process_proposer_slashing(state, evidence)
    assert state.validators[INDEX].slashed


@with_phases([PQ])
@spec_state_test
def test_rotation_requires_execution_address_and_original_key(spec, state):
    request = rotation_request(spec, state)
    other = request.copy()
    other.source_address = b"\x42" * 20
    assert other.source_address != request.source_address
    ignored(spec, state, other)
    other = request.copy()
    other.validator_pubkey = xmss_pubkeys[NEW + 1]
    ignored(spec, state, other)
    rotate(spec, state)
    other = rotation_request(spec, state, new=NEW + 1)
    other.validator_pubkey = xmss_pubkeys[NEW]
    ignored(spec, state, other)


@with_phases([PQ])
@spec_state_test
def test_rotation_one_time_and_exclusive(spec, state):
    ignored(spec, state, rotation_request(spec, state, new=2))
    rotate(spec, state)
    ignored(spec, state, rotation_request(spec, state))
    ignored(spec, state, rotation_request(spec, state, new=NEW + 1))
    ignored(spec, state, rotation_request(spec, state, index=2))
    limit = spec.MAX_KEY_ROTATION_REQUESTS_PER_PAYLOAD
    with pytest.raises(ValueError, match=f"KeyRotationRequests holds at most {limit}"):
        spec.KeyRotationRequests(data=[rotation_request(spec, state)] * (limit + 1))


@with_phases([PQ])
@spec_state_test
def test_rotation_ignores_ineligible_and_reserved(spec, state):
    request = rotation_request(spec, state)
    for field, value in (("exit_epoch", 10), ("activation_epoch", 10)):
        other = state.copy()
        setattr(other.validators[INDEX], field, value)
        ignored(spec, other, request)
    empty = request.copy()
    empty.new_pubkey = spec.XMSSPubkey()
    ignored(spec, state, empty)
    other = state.copy()
    other.validator_preregistrations.append(
        spec.ValidatorPreregistration(pubkey=request.new_pubkey)
    )
    ignored(spec, other, request)
    other = state.copy()
    other.pending_deposits.append(
        spec.PendingDeposit(pubkey=spec.XMSS_DEPOSIT_PREFIX + request.new_pubkey)
    )
    ignored(spec, other, request)


@with_phases([PQ])
@spec_state_test
def test_rotation_ignored_in_inactivity_leak(spec, state):
    epoch = spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 1
    spec.process_slots(state, spec.compute_start_slot_at_epoch(epoch))
    assert not spec.is_in_inactivity_leak(state)
    rotate(spec, state.copy())
    spec.process_slots(state, spec.compute_start_slot_at_epoch(epoch + 1))
    assert spec.is_in_inactivity_leak(state)
    ignored(spec, state, rotation_request(spec, state))


@with_phases([PQ])
@spec_state_test
def test_rotation_deposit_alias_and_preregistration(spec, state):
    rotate(spec, state)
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
def test_rotation_safe_duty_pubkey(spec, state):
    margin = 4 + spec.MIN_SEED_LOOKAHEAD
    assert spec.get_safe_duty_pubkey(state, INDEX, margin - 1) == xmss_pubkeys[INDEX]
    assert spec.get_safe_duty_pubkey(state, INDEX, margin) is None
    recorded = state.copy()
    switch = rotate(spec, recorded).switch_epoch
    assert switch == margin
    assert spec.get_safe_duty_pubkey(recorded, INDEX, switch - 1) == xmss_pubkeys[INDEX]
    assert spec.get_safe_duty_pubkey(recorded, INDEX, switch) == xmss_pubkeys[NEW]
    assert spec.get_safe_duty_pubkey(recorded, 0, switch) is None
    spec.process_slots(state, spec.compute_start_slot_at_epoch(1))
    assert spec.get_safe_duty_pubkey(state, INDEX, margin) == xmss_pubkeys[INDEX]
    assert spec.get_safe_duty_pubkey(state, INDEX, margin + 1) is None


@with_phases([PQ])
@spec_state_test
@always_bls
def test_rotation_block_signature_after_switch(spec, state):
    switch = rotate(spec, state).switch_epoch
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
def test_rotation_evidence_from_either_key(spec, state):
    switch = rotate(spec, state).switch_epoch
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
def test_rotation_original_key_retires(spec, state):
    switch = rotate(spec, state).switch_epoch
    retirement = switch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    retired = vote(spec, state, 0, switch - 1, INDEX, 33013)
    current = vote(spec, state, 0, switch, NEW, 33014)
    state.slot = spec.compute_start_slot_at_epoch(retirement) - 1
    assert spec.is_valid_slashing_attestation(state, retired)
    assert spec.is_valid_slashing_attestation(state, current)
    state.slot += 1
    assert not spec.is_valid_slashing_attestation(state, retired)
    assert spec.is_valid_slashing_attestation(state, current)
    assert spec.get_validator_slashing_pubkeys(state, INDEX) == [xmss_pubkeys[NEW]]


@with_phases([PQ])
@spec_state_test
def test_rotation_exit_follows_signing_key(spec, state):
    advance_past_shard_committee_period(spec, state)
    state.finalized_checkpoint.epoch = spec.get_current_epoch(state) - 1
    switch = rotate(spec, state).switch_epoch
    old = spec.VoluntaryExitRequest(pubkey=xmss_pubkeys[INDEX])
    new = spec.VoluntaryExitRequest(pubkey=xmss_pubkeys[NEW])
    for epoch, signer in ((switch - 1, old), (switch, new)):
        set_slot_without_processing(spec, state, spec.compute_start_slot_at_epoch(epoch))
        for request in (old, new):
            attempt = state.copy()
            spec.process_voluntary_exit_request(attempt, request)
            exited = attempt.validators[INDEX].exit_epoch != spec.FAR_FUTURE_EPOCH
            assert exited == (request == signer)


@with_phases([PQ])
@spec_state_test
def test_rotation_request_list_round_trip(spec, state):
    requests = spec.ExecutionRequests(
        key_rotations=spec.KeyRotationRequests(data=[rotation_request(spec, state)])
    )
    encoded = spec.get_execution_requests_list(requests)
    assert encoded == [spec.KEY_ROTATION_REQUEST_TYPE + spec.ssz_serialize(requests.key_rotations)]
    assert spec.get_execution_requests(encoded) == requests


@with_phases([PQ])
@spec_configured_state_test({"PQ_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_rotation_parent_from_izar_commits_to_izar_type(spec, state):
    requests = spec.ExecutionRequests()
    izar_root = spec.compute_izar_execution_requests_root(requests)
    assert izar_root == spec.izar.ExecutionRequests().hash_tree_root()
    assert izar_root != spec.hash_tree_root(requests)
    pq_root = spec.hash_tree_root(requests)
    process_parent_requests(spec, state.copy(), requests, pq_root, valid=False)
    process_parent_requests(spec, state.copy(), requests, izar_root)
    requests.key_rotations.append(rotation_request(spec, state))
    process_parent_requests(spec, state, requests, izar_root, valid=False)
