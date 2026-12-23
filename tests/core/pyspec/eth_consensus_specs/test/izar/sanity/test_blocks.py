from eth_consensus_specs.test.context import (
    default_activation_threshold,
    expect_assertion_error,
    fork_epochs_at_genesis,
    large_validator_set,
    never_bls,
    single_phase,
    spec_configured_state_test,
    spec_state_test,
    spec_test,
    with_custom_state,
    with_izar_and_later,
    with_matching_spec_config,
    with_presets,
)
from eth_consensus_specs.test.helpers.attestations import build_attestation_data
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block_for_next_slot,
    sign_block,
    transition_unsigned_block,
)
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.izar.attestations import (
    next_epoch_with_attestations,
)
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    get_outside_core,
    move_core_to_orbit,
    move_outside_attesting_set,
    NO_CHURN,
    set_fork_in_past,
)
from eth_consensus_specs.test.helpers.keys import pubkeys
from eth_consensus_specs.test.helpers.state import next_slots, state_transition_and_sign_block

CAP = 60


@with_izar_and_later
@spec_configured_state_test(
    # No entry churn, so tied validators outside the core do not rotate in
    {
        **fork_epochs_at_genesis(HEZE),
        "CORE_SIZE": 32,
        "ORBIT_SIZE": 0,
        "IZAR_FORK_EPOCH": 2,
        **NO_CHURN,
    },
)
@never_bls
def test_outside_attesting_set_proposes_blocks(spec, state):
    """
    Blocks with full attestations over epochs after the fork, with a full core,
    no orbit, and the other validators, half the stake on the minimal preset,
    outside the attesting set: they are given slots, propose valid blocks, and
    stay outside it.
    """
    set_fork_in_past(spec, state)
    # The validators that the full core leaves out
    outside = get_outside_core(spec, state, spec.get_current_epoch(state))
    for index in outside:
        move_outside_attesting_set(spec, state, index)
    spec.process_slots(state, state.slot + spec.SLOTS_PER_EPOCH - state.slot % spec.SLOTS_PER_EPOCH)
    # Skip the epochs whose proposers were drawn before they left the set
    for _ in range(spec.MIN_SEED_LOOKAHEAD + 1):
        next_epoch_with_attestations(spec, state, fill_cur_epoch=True, fill_prev_epoch=True)

    yield "pre", state
    blocks = []
    for _ in range(2):
        blocks += next_epoch_with_attestations(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True
        )
    yield "blocks", blocks
    yield "post", state

    assert {block.message.proposer_index for block in blocks} & set(outside)
    attesting = spec.get_active_validator_indices(state, spec.get_current_epoch(state))
    assert not set(attesting) & set(outside)
    # The core is still full
    assert len(attesting) == spec.config.CORE_SIZE


# Attestations with set aggregation bits across committees and slots
#
# The minimal preset's 64 validators fill at most ``MAX_ATTESTATIONS_IZAR``
# attestations of 8 attesters each, no more than ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``,
# so these tests use a larger validator set, whose slots have 4 committees of 8.


def build_unsigned_attestation(spec, state, slot, set_bits):
    """
    An attestation for ``slot`` over every committee of the slot, with
    ``set_bits`` aggregation bits set, spread over the committees so that each
    has an attester, and a zero signature for each.
    """
    data = build_attestation_data(spec, state, slot, 0)
    committee_count = spec.get_committee_count_per_slot(state, spec.compute_epoch_at_slot(slot))
    sizes = [
        len(spec.get_beacon_committee(state, slot, spec.CommitteeIndex(index)))
        for index in range(committee_count)
    ]
    assert committee_count <= set_bits <= sum(sizes)
    # Set the first member of each committee, then the second, and so on
    positions = sorted(
        (position, index) for index, size in enumerate(sizes) for position in range(size)
    )[:set_bits]
    bits = [
        (position, index) in positions
        for index, size in enumerate(sizes)
        for position in range(size)
    ]
    return spec.Attestation(
        aggregation_bits=spec.AggregationBits(data=bits),
        data=data,
        signature=spec.XMSSSignatures(data=[spec.XMSSSignature()] * set_bits),
        committee_bits=spec.CommitteeBits(
            data=[index < committee_count for index in range(spec.MAX_COMMITTEES_PER_SLOT)]
        ),
    )


def sign_block_over_limit(spec, state, block, limit_name, raised_limit):
    """
    Sign ``block``, which breaks the per-block signature limit ``limit_name``,
    with the state root it has when that limit is ``raised_limit``, and check
    that the spec rejects it. A client that skips or loosens the limit then
    accepts the block and fails the vector, rather than rejecting it for its
    state root.
    """
    limit = getattr(spec, limit_name)
    post = state.copy()
    setattr(spec, limit_name, raised_limit)
    try:
        transition_unsigned_block(spec, post, block)
    finally:
        setattr(spec, limit_name, limit)
    block.state_root = post.hash_tree_root()
    signed_block = sign_block(spec, post, block)
    expect_assertion_error(lambda: spec.state_transition(state.copy(), signed_block))
    return signed_block


def run_block_with_attestation_bits(spec, state, set_bits_per_slot, valid=True):
    """
    Apply a block with one attestation for each of the slots before it, the
    attestation for the ``i``-th slot back with ``set_bits_per_slot[i]`` set
    bits.
    """
    next_slots(spec, state, len(set_bits_per_slot))
    block = build_empty_block_for_next_slot(spec, state)
    for offset, set_bits in enumerate(set_bits_per_slot):
        block.body.attestations.append(
            build_unsigned_attestation(spec, state, state.slot - offset, set_bits)
        )
    total_bits = sum(len(attestation.aggregation_bits) for attestation in block.body.attestations)
    set_bits = sum(set_bits_per_slot)
    assert len(block.body.attestations) <= spec.MAX_ATTESTATIONS_IZAR
    assert total_bits > spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK

    yield "pre", state
    if valid:
        signed_block = state_transition_and_sign_block(spec, state, block)
    else:
        signed_block = sign_block_over_limit(
            spec, state, block, "MAX_ATTESTATION_SIGNATURES_PER_BLOCK", set_bits
        )
    yield "blocks", [signed_block]
    yield "post", state if valid else None
    return set_bits


@with_izar_and_later
@with_presets([MINIMAL], reason="sized to the minimal preset's signature limit")
@spec_test
@with_custom_state(balances_fn=large_validator_set, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
@never_bls
def test_attestation_signatures_at_limit(spec, state):
    """
    A block with exactly ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK`` set
    aggregation bits, spread over several attestations with more bits in all,
    is valid.
    """
    per_slot = [31, 31, 31, 31, 4]
    assert sum(per_slot) == spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    yield from run_block_with_attestation_bits(spec, state, per_slot)


@with_izar_and_later
@with_presets([MINIMAL], reason="sized to the minimal preset's signature limit")
@spec_test
@with_custom_state(balances_fn=large_validator_set, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
@never_bls
def test_invalid_attestation_signatures_over_limit(spec, state):
    """
    A block with one set aggregation bit more than
    ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``, spread over several attestations
    each far below it, is invalid.
    """
    per_slot = [31, 31, 31, 31, 5]
    assert sum(per_slot) == spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK + 1
    yield from run_block_with_attestation_bits(spec, state, per_slot, valid=False)


def run_block_with_attestations_and_slashings(
    spec, state, set_bits_per_slot, slashing_count, valid=True
):
    """
    Apply a block with one attestation for each of the slots before it, the
    attestation for the ``i``-th slot back with ``set_bits_per_slot[i]`` set
    bits, and ``slashing_count`` attester slashings of one validator each.
    """
    next_slots(spec, state, len(set_bits_per_slot))
    block = build_empty_block_for_next_slot(spec, state)
    for offset, set_bits in enumerate(set_bits_per_slot):
        block.body.attestations.append(
            build_unsigned_attestation(spec, state, state.slot - offset, set_bits)
        )
    for index in range(slashing_count):
        block.body.attester_slashings.append(
            get_valid_attester_slashing_by_indices(
                spec, state, [index], signed_1=True, signed_2=True
            )
        )
    set_bits = sum(set_bits_per_slot)
    # An attester slashing of one validator carries two signatures
    slashing_signatures = 2 * slashing_count
    # The bits alone are within the limit and the slashings within theirs, so
    # only their sum can make the block invalid
    assert set_bits <= spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    assert slashing_signatures <= spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK
    assert len(block.body.attestations) <= spec.MAX_ATTESTATIONS_IZAR
    assert len(block.body.attester_slashings) <= spec.MAX_ATTESTER_SLASHINGS_IZAR

    yield "pre", state
    if valid:
        signed_block = state_transition_and_sign_block(spec, state, block)
    else:
        signed_block = sign_block_over_limit(
            spec,
            state,
            block,
            "MAX_ATTESTATION_SIGNATURES_PER_BLOCK",
            set_bits + slashing_signatures,
        )
    yield "blocks", [signed_block]
    yield "post", state if valid else None


@with_izar_and_later
@with_presets([MINIMAL], reason="sized to the minimal preset's signature limit")
@spec_test
@with_custom_state(balances_fn=large_validator_set, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
@never_bls
def test_attestation_and_slashing_signatures_at_limit(spec, state):
    """
    A block whose attestations and attester slashings together carry exactly
    ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK`` signatures, with the bits alone
    below it and the slashing signatures at
    ``MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK``, is valid.
    """
    per_slot = [31, 29, 4]
    slashing_count = int(spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK) // 2
    assert sum(per_slot) + 2 * slashing_count == spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    assert sum(per_slot) < spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    assert 2 * slashing_count == spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK
    yield from run_block_with_attestations_and_slashings(spec, state, per_slot, slashing_count)
    for index in range(slashing_count):
        assert state.validators[index].slashed


@with_izar_and_later
@with_presets([MINIMAL], reason="sized to the minimal preset's signature limit")
@spec_test
@with_custom_state(balances_fn=large_validator_set, threshold_fn=default_activation_threshold)
@single_phase
@with_matching_spec_config()
@never_bls
def test_invalid_attestation_and_slashing_signatures_over_limit(spec, state):
    """
    A block whose aggregation bits alone are below
    ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK`` and whose attester-slashing
    signatures are at ``MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK`` is invalid
    when their sum is one more than ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``.
    A client that leaves the slashing signatures out of the sum accepts the
    block and fails the vector, rather than rejecting it for its state root.
    """
    per_slot = [31, 30, 4]
    slashing_count = int(spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK) // 2
    assert sum(per_slot) + 2 * slashing_count == spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK + 1
    assert sum(per_slot) <= spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    assert 2 * slashing_count == spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK
    yield from run_block_with_attestations_and_slashings(
        spec, state, per_slot, slashing_count, valid=False
    )


@with_izar_and_later
@spec_state_test
def test_legacy_deposit_then_blocks(spec, state):
    """
    A pending deposit names a new validator by a BLS public key. The epoch
    transition in the first block creates the validator and exits it at once,
    and the next block is processed with it in the state.
    """
    index = len(state.validators)
    deposit = prepare_pending_deposit(spec, index, 64 * spec.EFFECTIVE_BALANCE_INCREMENT)
    deposit.pubkey = pubkeys[index]
    state.pending_deposits.append(deposit)
    # Move to the last slot of the epoch, so the next block crosses into the next
    slot = state.slot + spec.SLOTS_PER_EPOCH - (state.slot % spec.SLOTS_PER_EPOCH) - 1
    next_slots(spec, state, slot - state.slot)
    epoch = spec.get_current_epoch(state)

    yield "pre", state

    blocks = []
    for _ in range(2):
        block = build_empty_block_for_next_slot(spec, state)
        blocks.append(state_transition_and_sign_block(spec, state, block))

    yield "blocks", blocks
    yield "post", state

    assert len(state.validators) == index + 1
    assert state.validators[index].pubkey == spec.compute_deposit_pubkey(
        deposit.pubkey, deposit.withdrawal_credentials
    )
    assert state.validators[index].exit_epoch == epoch
    assert state.balances[index] == deposit.amount


def run_block_with_attester_slashings(spec, state, indices_per_slashing, valid=True):
    """
    Apply a block with one attester slashing for each list of indices in
    ``indices_per_slashing``, each slashing those validators.
    """
    block = build_empty_block_for_next_slot(spec, state)
    for indices in indices_per_slashing:
        block.body.attester_slashings.append(
            get_valid_attester_slashing_by_indices(
                spec, state, indices, signed_1=True, signed_2=True
            )
        )
    yield "pre", state
    if valid:
        signed_block = state_transition_and_sign_block(spec, state, block)
    else:
        signed_block = sign_block_over_limit(
            spec,
            state,
            block,
            "MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK",
            spec.get_attester_slashing_signature_count(block.body),
        )
    yield "blocks", [signed_block]
    yield "post", state if valid else None


@with_izar_and_later
@spec_state_test
@never_bls
def test_attester_slashings_of_one_validator_at_count_limit(spec, state):
    """
    ``MAX_ATTESTER_SLASHINGS_IZAR`` attester slashings of one validator each, as
    validators that signed different data give, share one block, with
    ``MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK`` signatures in all.
    """
    count = int(spec.MAX_ATTESTER_SLASHINGS_IZAR)
    assert 2 * count == spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK
    yield from run_block_with_attester_slashings(spec, state, [[i] for i in range(count)])
    for index in range(count):
        assert state.validators[index].slashed


@with_izar_and_later
@spec_state_test
@never_bls
def test_invalid_attester_slashing_signatures_over_limit(spec, state):
    """
    Attester slashings with two signatures more than
    ``MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK`` in all make the block
    invalid, though the block is within ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``.
    """
    count = int(spec.MAX_ATTESTER_SLASHINGS_IZAR)
    indices = [[i] for i in range(count - 1)] + [[count - 1, count]]
    signatures = sum(2 * len(group) for group in indices)
    assert signatures == spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK + 2
    assert signatures <= spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    yield from run_block_with_attester_slashings(spec, state, indices, valid=False)


@with_izar_and_later
@spec_state_test
@never_bls
def test_invalid_attester_slashing_signatures_one_over_limit(spec, state):
    """
    Attester slashings with one signature more than
    ``MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK`` make the block invalid. The
    last slashing has one index in its first attestation and two in its
    second, so the total is odd. The block carries the state root it would
    have if the limit were one higher, so a client that allows one signature
    too many accepts it and fails the vector, rather than rejecting it for its
    state root.
    """
    limit = int(spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK)
    count = limit // 2 - 1
    block = build_empty_block_for_next_slot(spec, state)
    for index in range(count):
        block.body.attester_slashings.append(
            get_valid_attester_slashing_by_indices(
                spec, state, [index], signed_1=True, signed_2=True
            )
        )
    block.body.attester_slashings.append(
        get_valid_attester_slashing_by_indices(
            spec, state, [count], [count, count + 1], signed_1=True, signed_2=True
        )
    )
    assert spec.get_attester_slashing_signature_count(block.body) == limit + 1
    assert spec.get_attestation_signature_count(block.body) <= (
        spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    )
    signed_block = sign_block_over_limit(
        spec, state, block, "MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK", limit + 1
    )

    yield "pre", state
    yield "blocks", [signed_block]
    yield "post", None


def run_block_with_orbit_signatures(spec, state, orbit_per_slot, valid=True):
    """
    Apply a block with an attestation of every member of the committees of
    each of the slots before it, after moving the first ``orbit_per_slot[i]``
    members of the committees of the ``i``-th slot back from the core to the
    orbit.
    """
    next_slots(spec, state, len(orbit_per_slot))
    epoch = spec.get_current_epoch(state)
    committee_count = spec.get_committee_count_per_slot(state, epoch)
    members_per_slot = []
    for offset in range(len(orbit_per_slot)):
        slot = state.slot - offset
        assert spec.compute_epoch_at_slot(slot) == epoch
        members_per_slot.append(
            [
                index
                for committee_index in range(committee_count)
                for index in spec.get_beacon_committee(
                    state, slot, spec.CommitteeIndex(committee_index)
                )
            ]
        )
    orbit = [
        index
        for members, count in zip(members_per_slot, orbit_per_slot, strict=True)
        for index in members[:count]
    ]
    assert len(set(orbit)) == len(orbit) == sum(orbit_per_slot)
    move_core_to_orbit(spec, state, orbit)

    block = build_empty_block_for_next_slot(spec, state)
    for offset, members in enumerate(members_per_slot):
        block.body.attestations.append(
            build_unsigned_attestation(spec, state, state.slot - offset, len(members))
        )
    orbit_signatures = sum(orbit_per_slot)
    assert spec.get_orbit_attestation_signature_count(state, block.body) == orbit_signatures
    assert spec.get_attestation_signature_count(block.body) <= (
        spec.MAX_ATTESTATION_SIGNATURES_PER_BLOCK
    )

    yield "pre", state
    if valid:
        signed_block = state_transition_and_sign_block(spec, state, block)
    else:
        signed_block = sign_block_over_limit(
            spec, state, block, "MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK", orbit_signatures
        )
    yield "blocks", [signed_block]
    yield "post", state if valid else None


@with_izar_and_later
@with_presets([MINIMAL], reason="sized to the minimal preset's orbit signature limit")
@spec_state_test
@never_bls
def test_orbit_attestation_signatures_at_limit(spec, state):
    """
    A block whose attestations carry exactly
    ``MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK`` signatures of the orbit is
    valid.
    """
    orbit_per_slot = [8, 8]
    assert sum(orbit_per_slot) == spec.MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK
    yield from run_block_with_orbit_signatures(spec, state, orbit_per_slot)


@with_izar_and_later
@with_presets([MINIMAL], reason="sized to the minimal preset's orbit signature limit")
@spec_state_test
@never_bls
def test_invalid_orbit_attestation_signatures_over_limit(spec, state):
    """
    A block whose attestations carry one signature of the orbit more than
    ``MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK`` is invalid, though it is
    within ``MAX_ATTESTATION_SIGNATURES_PER_BLOCK``.
    """
    orbit_per_slot = [8, 8, 1]
    assert sum(orbit_per_slot) == spec.MAX_ORBIT_ATTESTATION_SIGNATURES_PER_BLOCK + 1
    yield from run_block_with_orbit_signatures(spec, state, orbit_per_slot, valid=False)
