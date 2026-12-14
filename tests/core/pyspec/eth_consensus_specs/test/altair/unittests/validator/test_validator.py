import random
from collections import defaultdict

from eth_consensus_specs.test.context import (
    always_bls,
    spec_state_test,
    with_all_phases_from_except,
    with_presets,
)
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.constants import (
    ALTAIR,
    MAINNET,
    MINIMAL,
    PQ,
)
from eth_consensus_specs.test.helpers.keys import privkeys, pubkey_to_privkey, pubkeys
from eth_consensus_specs.test.helpers.state import transition_to
from eth_consensus_specs.test.helpers.sync_committee import compute_sync_committee_signature
from eth_consensus_specs.utils import bls

rng = random.Random(1337)


def ensure_assignments_in_sync_committee(spec, state, epoch, sync_committee, active_pubkeys):
    assert len(sync_committee.pubkeys) >= 3
    some_pubkeys = rng.sample(list(sync_committee.pubkeys), 3)
    for pubkey in some_pubkeys:
        validator_index = list(active_pubkeys).index(pubkey)
        assert spec.is_assigned_to_sync_committee(state, epoch, validator_index)


@with_all_phases_from_except(ALTAIR, [PQ])
@spec_state_test
def test_is_assigned_to_sync_committee(spec, state):
    epoch = spec.get_current_epoch(state)
    validator_indices = spec.get_active_validator_indices(state, epoch)
    validator_count = len(validator_indices)

    query_epoch = epoch + 1
    next_query_epoch = query_epoch + spec.EPOCHS_PER_SYNC_COMMITTEE_PERIOD
    active_pubkeys = [state.validators[index].pubkey for index in validator_indices]

    ensure_assignments_in_sync_committee(
        spec, state, query_epoch, state.current_sync_committee, active_pubkeys
    )
    ensure_assignments_in_sync_committee(
        spec, state, next_query_epoch, state.next_sync_committee, active_pubkeys
    )

    sync_committee_pubkeys = set(
        list(state.current_sync_committee.pubkeys) + list(state.next_sync_committee.pubkeys)
    )
    disqualified_pubkeys = set(
        filter(lambda key: key not in sync_committee_pubkeys, active_pubkeys)
    )
    # NOTE: only check `disqualified_pubkeys` if SYNC_COMMITTEE_SIZE < validator count
    if disqualified_pubkeys:
        sample_size = 3
        assert validator_count >= sample_size
        some_pubkeys = rng.sample(sorted(disqualified_pubkeys), sample_size)
        for pubkey in some_pubkeys:
            validator_index = list(active_pubkeys).index(pubkey)
            is_current = spec.is_assigned_to_sync_committee(state, query_epoch, validator_index)
            is_next = spec.is_assigned_to_sync_committee(state, next_query_epoch, validator_index)
            is_current_or_next = is_current or is_next
            assert not is_current_or_next


def _get_sync_committee_signature(
    spec,
    state,
    target_slot,
    target_block_root,
    subcommittee_index,
    index_in_subcommittee,
):
    subcommittee_size = spec.SYNC_COMMITTEE_SIZE // spec.SYNC_COMMITTEE_SUBNET_COUNT
    sync_committee_index = subcommittee_index * subcommittee_size + index_in_subcommittee
    pubkey = state.current_sync_committee.pubkeys[sync_committee_index]
    privkey = pubkey_to_privkey[pubkey]

    return compute_sync_committee_signature(
        spec, state, target_slot, privkey, block_root=target_block_root
    )


@with_all_phases_from_except(ALTAIR, [PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_state_test
@always_bls
def test_process_sync_committee_contributions(spec, state):
    # skip over slots at genesis
    transition_to(spec, state, state.slot + 3)

    # build a block and attempt to assemble a sync aggregate
    # from some sync committee contributions
    block = build_empty_block(spec, state)
    previous_slot = state.slot - 1
    target_block_root = spec.get_block_root_at_slot(state, previous_slot)
    aggregation_bits = spec.SyncSubcommitteeBits()
    aggregation_index = 0
    aggregation_bits[aggregation_index] = True

    contributions = [
        spec.SyncCommitteeContribution(
            slot=block.slot,
            beacon_block_root=target_block_root,
            subcommittee_index=i,
            aggregation_bits=spec.SyncSubcommitteeBits(data=aggregation_bits),
            signature=_get_sync_committee_signature(
                spec, state, previous_slot, target_block_root, i, aggregation_index
            ),
        )
        for i in range(spec.SYNC_COMMITTEE_SUBNET_COUNT)
    ]

    # ensure the block has an empty sync aggregate...
    empty_sync_aggregate = spec.SyncAggregate()
    empty_sync_aggregate.sync_committee_signature = spec.G2_POINT_AT_INFINITY
    assert block.body.sync_aggregate == empty_sync_aggregate
    spec.process_sync_committee_contributions(block, set(contributions))

    # and that after processing, it is no longer empty
    assert len(block.body.sync_aggregate.sync_committee_bits) != 0
    assert block.body.sync_aggregate.sync_committee_signature != spec.G2_POINT_AT_INFINITY
    # moreover, ensure the sync aggregate is valid if the block is accepted
    spec.process_block(state, block)


@with_all_phases_from_except(ALTAIR, [PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_state_test
@always_bls
def test_process_sync_committee_contributions_cancelling_participants(spec, state):
    # skip over slots at genesis
    transition_to(spec, state, state.slot + 3)

    block = build_empty_block(spec, state)
    previous_slot = state.slot - 1
    target_block_root = spec.get_block_root_at_slot(state, previous_slot)
    aggregation_bits = spec.SyncSubcommitteeBits()
    aggregation_bits[0] = True
    signature = _get_sync_committee_signature(spec, state, previous_slot, target_block_root, 0, 0)

    contributions = [
        spec.SyncCommitteeContribution(
            slot=block.slot,
            beacon_block_root=target_block_root,
            subcommittee_index=subcommittee_index,
            aggregation_bits=aggregation_bits,
            signature=contribution_signature,
        )
        for subcommittee_index, contribution_signature in [
            (0, signature),
            (1, bls.G2_to_bytes96(bls.neg(bls.bytes96_to_G2(signature)))),
        ]
    ]

    spec.process_sync_committee_contributions(block, set(contributions))

    assert not any(block.body.sync_aggregate.sync_committee_bits)
    assert block.body.sync_aggregate.sync_committee_signature == spec.G2_POINT_AT_INFINITY
    spec.process_block(state, block)


@with_all_phases_from_except(ALTAIR, [PQ])
@spec_state_test
@always_bls
def test_get_sync_committee_message(spec, state):
    validator_index = 0
    block = spec.BeaconBlock(state_root=state.hash_tree_root())
    block_root = spec.Root(block.hash_tree_root())
    sync_committee_message = spec.get_sync_committee_message(
        state=state,
        block_root=block_root,
        validator_index=validator_index,
        privkey=privkeys[validator_index],
    )
    assert sync_committee_message.slot == state.slot
    assert sync_committee_message.beacon_block_root == block_root
    assert sync_committee_message.validator_index == validator_index
    epoch = spec.get_current_epoch(state)
    domain = spec.get_domain(state, spec.DOMAIN_SYNC_COMMITTEE, epoch)
    signing_root = spec.compute_signing_root(block_root, domain)
    signature = bls.Sign(privkeys[validator_index], signing_root)
    assert sync_committee_message.signature == signature


def _validator_index_for_pubkey(state, pubkey):
    return [v.pubkey for v in state.validators].index(pubkey)


def _subnet_for_sync_committee_index(spec, i):
    return i // (spec.SYNC_COMMITTEE_SIZE // spec.SYNC_COMMITTEE_SUBNET_COUNT)


def _get_expected_subnets_by_pubkey(sync_committee_members):
    # Build deduplicated set for each pubkey
    expected_subnets_by_pubkey = defaultdict(set)
    for subnet, pubkey in sync_committee_members:
        expected_subnets_by_pubkey[pubkey].add(subnet)
    return expected_subnets_by_pubkey


@with_all_phases_from_except(ALTAIR, [PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_state_test
def test_compute_subnets_for_sync_committee(state, spec):
    # Transition to the head of the next period
    transition_to(
        spec, state, spec.SLOTS_PER_EPOCH * spec.Uint64(spec.EPOCHS_PER_SYNC_COMMITTEE_PERIOD)
    )

    next_slot_epoch = spec.compute_epoch_at_slot(state.slot + 1)
    assert spec.compute_sync_committee_period(
        spec.get_current_epoch(state)
    ) == spec.compute_sync_committee_period(next_slot_epoch)
    some_sync_committee_members = [
        (
            _subnet_for_sync_committee_index(spec, i),
            pubkey,
        )
        # use current_sync_committee
        for i, pubkey in enumerate(state.current_sync_committee.pubkeys)
    ]
    expected_subnets_by_pubkey = _get_expected_subnets_by_pubkey(some_sync_committee_members)

    for _, pubkey in some_sync_committee_members:
        validator_index = _validator_index_for_pubkey(state, pubkey)
        subnets = spec.compute_subnets_for_sync_committee(state, state.slot, validator_index)
        expected_subnets = expected_subnets_by_pubkey[pubkey]
        assert subnets == expected_subnets


@with_all_phases_from_except(ALTAIR, [PQ])
@with_presets([MINIMAL], reason="too slow")
@spec_state_test
def test_compute_subnets_for_sync_committee_slot_period_boundary(state, spec):
    # Transition to the end of the period
    transition_to(
        spec, state, spec.SLOTS_PER_EPOCH * spec.Uint64(spec.EPOCHS_PER_SYNC_COMMITTEE_PERIOD) - 1
    )

    next_slot_epoch = spec.compute_epoch_at_slot(state.slot + 1)
    assert spec.compute_sync_committee_period(
        spec.get_current_epoch(state)
    ) != spec.compute_sync_committee_period(next_slot_epoch)
    some_sync_committee_members = [
        (
            _subnet_for_sync_committee_index(spec, i),
            pubkey,
        )
        # use next_sync_committee
        for i, pubkey in enumerate(state.next_sync_committee.pubkeys)
    ]
    expected_subnets_by_pubkey = _get_expected_subnets_by_pubkey(some_sync_committee_members)

    for _, pubkey in some_sync_committee_members:
        validator_index = _validator_index_for_pubkey(state, pubkey)
        subnets = spec.compute_subnets_for_sync_committee(state, state.slot, validator_index)
        expected_subnets = expected_subnets_by_pubkey[pubkey]
        assert subnets == expected_subnets


@with_all_phases_from_except(ALTAIR, [PQ])
@with_presets([MINIMAL], reason="too slow to reach the second period boundary")
@spec_state_test
def test_compute_subnets_for_sync_committee_message_slot_with_stale_head(state, spec):
    period_length = spec.Uint64(spec.EPOCHS_PER_SYNC_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    message_slot = 2 * period_length - 1
    transition_to(spec, state, message_slot - 1)
    assert state.current_sync_committee != state.next_sync_committee

    message_committee = state.next_sync_committee.copy()
    expected_subnets = _get_expected_subnets_by_pubkey(
        (
            (_subnet_for_sync_committee_index(spec, index), pubkey)
            for index, pubkey in enumerate(message_committee.pubkeys)
        )
    )
    for validator_index, validator in enumerate(state.validators):
        assert (
            spec.compute_subnets_for_sync_committee(state, message_slot, validator_index)
            == expected_subnets[validator.pubkey]
        )

    transition_to(spec, state, message_slot + 1)
    assert state.current_sync_committee == message_committee
    for validator_index, validator in enumerate(state.validators):
        assert (
            spec.compute_subnets_for_sync_committee(state, message_slot, validator_index)
            == expected_subnets[validator.pubkey]
        )


@with_all_phases_from_except(ALTAIR, [PQ])
@spec_state_test
@always_bls
def test_get_sync_committee_selection_proof(spec, state):
    slot = 1
    subcommittee_index = 0
    privkey = privkeys[1]
    sync_committee_selection_proof = spec.get_sync_committee_selection_proof(
        state,
        slot,
        subcommittee_index,
        privkey,
    )

    domain = spec.get_domain(
        state, spec.DOMAIN_SYNC_COMMITTEE_SELECTION_PROOF, spec.compute_epoch_at_slot(slot)
    )
    signing_data = spec.SyncAggregatorSelectionData(
        slot=slot,
        subcommittee_index=subcommittee_index,
    )
    signing_root = spec.compute_signing_root(signing_data, domain)
    pubkey = pubkeys[1]
    assert bls.Verify(pubkey, signing_root, sync_committee_selection_proof)


# Not PQ: PQ has no sync committee, so it defines no `is_sync_committee_aggregator`
@with_all_phases_from_except(ALTAIR, [PQ])
@spec_state_test
@with_presets([MAINNET], reason="to test against the mainnet SYNC_COMMITTEE_SIZE")
def test_is_sync_committee_aggregator(spec, state):
    sample_count = int(spec.SYNC_COMMITTEE_SIZE // spec.SYNC_COMMITTEE_SUBNET_COUNT) * 100
    is_aggregator_count = 0
    for i in range(sample_count):
        signature = spec.sha256(i.to_bytes(32, byteorder="little"))
        if spec.is_sync_committee_aggregator(signature):
            is_aggregator_count += 1

    # Accept ~10% deviation
    target_count = int(spec.TARGET_AGGREGATORS_PER_SYNC_SUBCOMMITTEE) * 100
    assert target_count * 0.9 <= is_aggregator_count <= target_count * 1.1


@with_all_phases_from_except(ALTAIR, [PQ])
@spec_state_test
def test_get_contribution_and_proof(spec, state):
    aggregator_index = 10
    privkey = privkeys[3]
    contribution = spec.SyncCommitteeContribution(
        slot=10,
        beacon_block_root=b"\x12" * 32,
        subcommittee_index=1,
        aggregation_bits=spec.SyncSubcommitteeBits(),
        signature=b"\x32" * 96,
    )
    selection_proof = spec.get_sync_committee_selection_proof(
        state,
        contribution.slot,
        contribution.subcommittee_index,
        privkey,
    )
    contribution_and_proof = spec.get_contribution_and_proof(
        state,
        aggregator_index,
        contribution,
        privkey,
    )
    assert contribution_and_proof == spec.ContributionAndProof(
        aggregator_index=aggregator_index,
        contribution=contribution,
        selection_proof=selection_proof,
    )


@with_all_phases_from_except(ALTAIR, [PQ])
@spec_state_test
@always_bls
def test_get_contribution_and_proof_signature(spec, state):
    privkey = privkeys[3]
    pubkey = pubkeys[3]

    contribution_and_proof = spec.ContributionAndProof(
        aggregator_index=10,
        contribution=spec.SyncCommitteeContribution(
            slot=10,
            beacon_block_root=b"\x12" * 32,
            subcommittee_index=1,
            aggregation_bits=spec.SyncSubcommitteeBits(),
            signature=b"\x34" * 96,
        ),
        selection_proof=b"\x56" * 96,
    )
    contribution_and_proof_signature = spec.get_contribution_and_proof_signature(
        state,
        contribution_and_proof,
        privkey,
    )
    contribution = contribution_and_proof.contribution
    domain = spec.get_domain(
        state, spec.DOMAIN_CONTRIBUTION_AND_PROOF, spec.compute_epoch_at_slot(contribution.slot)
    )
    signing_root = spec.compute_signing_root(contribution_and_proof, domain)
    assert bls.Verify(pubkey, signing_root, contribution_and_proof_signature)
