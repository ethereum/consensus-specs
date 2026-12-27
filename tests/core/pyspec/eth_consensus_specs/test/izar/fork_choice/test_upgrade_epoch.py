from eth_consensus_specs.test.context import (
    spec_test,
    with_config_overrides,
    with_matching_spec_config,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.fork_choice import (
    add_attestations,
    add_payload_attestation_message,
    add_payload_vote_checks,
    output_store_checks,
    tick_and_add_block,
    tick_store_to_slot,
)
from eth_consensus_specs.test.helpers.izar.attestations import (
    get_block_attestations_at_slot,
    get_proposal_state,
)
from eth_consensus_specs.test.helpers.izar.registrations import get_registration_pq_data
from eth_consensus_specs.test.helpers.izar.upgrade_epoch import (
    add_blocks,
    ADDRESS,
    build_heze_branches,
    build_izar_block,
    CHANGED,
    DUTIES,
    FORK_EPOCH,
    get_duties,
    get_izar_store,
    OVERRIDES,
    setup_slashing,
    setup_validators,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, privkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.signatures import get_payload_attestation_message_signature
from eth_consensus_specs.test.helpers.voluntary_exits import prepare_signed_exits


def add_ptc_votes(spec, store, state, root, steps):
    """
    Add the vote of each member of the PTC of the block at ``root``, whose
    post-state is ``state``.
    """
    data = spec.PayloadAttestationData(
        beacon_block_root=root, slot=state.slot, payload_present=True, blob_data_available=True
    )
    for index in sorted(set(spec.get_ptc(state, state.slot))):
        ptc_message = spec.PayloadAttestationMessage(validator_index=index, data=data)
        ptc_message.signature = get_payload_attestation_message_signature(
            spec, state, ptc_message, privkeys[index]
        )
        yield from add_payload_attestation_message(spec, store, ptc_message, steps)
    add_payload_vote_checks(store, root, steps)


def run_upgrade_epoch(
    spec, phases, state, different=DUTIES, first_slot_empty=False, **branch_kwargs
):
    """
    Import the two branches of ``build_heze_branches``, then blocks of the upgrade
    epoch and the next on both, with the votes of their own committees and PTCs.
    The fourth slot of the upgrade epoch is empty: only votes of a later slot than
    their block give weight to a leaf.

    ``different`` are the duties of the upgrade epoch that must differ between the
    branches. All duties must differ from those that Heze drew for that epoch.
    """
    yield "post_fork", "meta", IZAR
    post_spec, store, signed_anchor = get_izar_store(spec, phases, state)
    yield "anchor_state", state
    yield "anchor_block", signed_anchor.message
    steps = []
    blocks, branches = build_heze_branches(spec, state, **branch_kwargs)
    yield from add_blocks(spec, store, blocks, steps)

    fork_slot = int(spec.compute_start_slot_at_epoch(FORK_EPOCH))
    next_epoch_slot = fork_slot + int(spec.SLOTS_PER_EPOCH)
    empty_slots = {fork_slot + 3} | ({fork_slot} if first_slot_empty else set())
    slots = range(fork_slot, fork_slot + 4)
    ptc_size = post_spec.PTC_SIZE_IZAR
    heze_duties = [get_duties(spec, branch, slots, ptc_size) for branch in branches]
    votes = ([], [])
    # The last block is of the first branch, and the one before it of the other
    tips = [signed_block.message.hash_tree_root() for signed_block, _ in blocks[:-3:-1]]
    for slot in (*slots, next_epoch_slot, next_epoch_slot + 1):
        tick_store_to_slot(post_spec, store, slot, steps)
        for attestations in votes:
            yield from add_attestations(post_spec, store, attestations, steps)
        output_store_checks(post_spec, store, steps, with_viable_for_head_weights=True)
        if slot - 1 in empty_slots or slot == next_epoch_slot:
            leaves = steps[-1]["checks"]["viable_for_head_roots_and_weights"]
            assert all(leaf["weight"] > 0 for leaf in leaves)
        if slot in empty_slots:
            for branch in branches:
                post_spec.process_slots(branch, slot)
        else:
            # The block that does not build on the head comes first
            first = 1 - tips.index(post_spec.get_head(store).root)
            for number in (first, 1 - first):
                branch = branches[number]
                signed_block = build_izar_block(post_spec, branch, slot, votes[number])
                yield from tick_and_add_block(post_spec, store, signed_block, steps)
                tips[number] = signed_block.message.hash_tree_root()
                yield from add_ptc_votes(post_spec, store, branch, tips[number], steps)
            if slot in slots:
                # The boost depends on the last block that the branches share
                assert store.proposer_boost_root == tips[first]
        if slot == fork_slot:
            duties = [get_duties(post_spec, branch, slots, ptc_size) for branch in branches]
            for kind in DUTIES:
                assert (duties[0][kind] != duties[1][kind]) == (kind in different), kind
                assert duties[0][kind] != heze_duties[0][kind], kind
                assert duties[1][kind] != heze_duties[1][kind], kind
        # The justified state is one that the upgrade changes
        assert store.justified_checkpoint.epoch < FORK_EPOCH
        votes = [
            get_block_attestations_at_slot(
                post_spec, branch, get_proposal_state(post_spec, branch, slot + 1), slot
            )
            for branch in branches
        ]
    yield "steps", steps


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_upgrade_epoch_slashing(spec, phases, state):
    """
    A core member is slashed in the last epoch before the upgrade.
    """
    operations = setup_slashing(spec, state)
    yield from run_upgrade_epoch(spec, phases, state, operations=operations)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_upgrade_epoch_empty_first_slot(spec, phases, state):
    """
    A core member is slashed in the last epoch before the upgrade, and the first
    slot of the upgrade epoch is empty. The target of every vote of the epoch is a
    Heze block.
    """
    operations = setup_slashing(spec, state)
    yield from run_upgrade_epoch(spec, phases, state, first_slot_empty=True, operations=operations)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_upgrade_epoch_exit(spec, phases, state):
    """
    A core member that initiates an exit in the last epoch before the upgrade is
    not in the core. It is still active, so the proposers do not change.
    """
    setup_validators(spec, state, {CHANGED: 48})
    (signed_exit,) = prepare_signed_exits(spec, state, [CHANGED])
    yield from run_upgrade_epoch(
        spec,
        phases,
        state,
        different=("committees", "ptcs"),
        operations={"voluntary_exits": signed_exit},
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_upgrade_epoch_consolidation(spec, phases, state):
    """
    A core member requests a consolidation in the last epoch before the upgrade,
    which moves its balance to a validator outside the core.
    """
    target = 44
    setup_validators(spec, state, {CHANGED: 48, target: 32})
    consolidation = spec.ConsolidationRequest(
        source_address=ADDRESS,
        source_pubkey=state.validators[CHANGED].pubkey,
        target_pubkey=state.validators[target].pubkey,
    )
    requests = spec.ExecutionRequests(
        consolidations=spec.ConsolidationRequests(data=[consolidation])
    )
    yield from run_upgrade_epoch(
        spec, phases, state, different=("committees", "ptcs"), requests=requests
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_upgrade_epoch_registration_overwrite(spec, phases, state):
    """
    A core member registers another key in the last epoch before the upgrade. The
    new registration is not finalized, so the upgrade exits the validator.
    """
    setup_validators(spec, state, {CHANGED: 48})
    key_index = len(state.validators)
    registration = spec.ValidatorPQRegistrationRequest(
        source_address=ADDRESS,
        validator_pubkey=state.validators[CHANGED].pubkey,
        pq_data=get_registration_pq_data(xmss_pubkeys[key_index], get_vrf_root(key_index)),
    )
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(data=[registration])
    )
    yield from run_upgrade_epoch(spec, phases, state, requests=requests)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_upgrade_epoch_balance_loss(spec, phases, state):
    """
    A withdrawal of 8 ETH in the last epoch before the upgrade moves a validator
    out of the core.
    """
    setup_validators(spec, state, {CHANGED: 44})
    state.pending_partial_withdrawals.append(
        spec.PendingPartialWithdrawal(
            validator_index=CHANGED,
            amount=8 * spec.EFFECTIVE_BALANCE_INCREMENT,
            withdrawable_epoch=FORK_EPOCH - 1,
        )
    )
    yield from run_upgrade_epoch(spec, phases, state, different=("committees", "ptcs"))


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_upgrade_epoch_balance_gain(spec, phases, state):
    """
    A deposit of 64 ETH, credited at the end of the last epoch before the upgrade
    because its slot is finalized, moves a validator into the core.
    """
    setup_validators(spec, state, {CHANGED: 32})
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=state.validators[CHANGED].pubkey,
            withdrawal_credentials=state.validators[CHANGED].withdrawal_credentials,
            amount=64 * spec.EFFECTIVE_BALANCE_INCREMENT,
            signature=spec.bls.G2_POINT_AT_INFINITY,
            slot=1,
        )
    )
    yield from run_upgrade_epoch(
        spec, phases, state, different=("committees", "ptcs"), finalize=True
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_upgrade_epoch_finalized_registration(spec, phases, state):
    """
    The registration of a core member is finalized in the last epoch before the
    upgrade. On the other branch it is not, so the upgrade exits the validator.
    """
    setup_validators(spec, state, {CHANGED: 48})
    for registration in state.validator_pq_registrations:
        if registration.validator_index == CHANGED:
            registration.slot = spec.Slot(1)
    yield from run_upgrade_epoch(spec, phases, state, finalize=True)
