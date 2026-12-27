from eth_consensus_specs.test.context import (
    spec_test,
    with_config_overrides,
    with_matching_spec_config,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import get_attestation_signature
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR, MINIMAL
from eth_consensus_specs.test.helpers.fork_choice import get_block_file_name
from eth_consensus_specs.test.helpers.gossip import get_filename, get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.izar.attestations import (
    get_block_attestations_at_slot,
    get_proposal_state,
    get_single_attestations_at_slot,
)
from eth_consensus_specs.test.helpers.izar.upgrade_epoch import (
    add_blocks,
    build_heze_branches,
    build_izar_block,
    FORK_EPOCH,
    get_duties,
    get_izar_store,
    OVERRIDES,
    setup_slashing,
)
from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import get_payload_attestation_message_signature


def setup_branches(spec, phases, state, topic, with_izar_blocks):
    """
    Import two branches with different duties in the upgrade epoch. With
    ``with_izar_blocks``, both have a block in its first slot, and the first
    branch, which is the head, has one in the next slot too.

    Return the Izar spec, the store, and for each branch its state and the duties
    that Heze drew for the upgrade epoch.
    """
    yield "post_fork", "meta", IZAR
    yield "topic", "meta", topic
    operations = setup_slashing(spec, state)
    post_spec, store, signed_anchor = get_izar_store(spec, phases, state)
    yield "state", state
    yield get_filename(signed_anchor), signed_anchor
    blocks, branches = build_heze_branches(spec, state, operations=operations)
    fork_slot = spec.compute_start_slot_at_epoch(FORK_EPOCH)
    slots = range(fork_slot, fork_slot + 2)
    heze_duties = [get_duties(spec, branch, slots, post_spec.PTC_SIZE_IZAR) for branch in branches]
    yield from add_blocks(spec, store, blocks, [])

    if with_izar_blocks:
        changed, unchanged = branches
        izar_blocks = [
            build_izar_block(post_spec, unchanged, fork_slot, []),
            build_izar_block(post_spec, changed, fork_slot, []),
        ]
        votes = get_block_attestations_at_slot(
            post_spec, changed, get_proposal_state(post_spec, changed, fork_slot + 1), fork_slot
        )
        izar_blocks.append(build_izar_block(post_spec, changed, fork_slot + 1, votes))
        izar_blocks = [(signed_block, None) for signed_block in izar_blocks]
        yield from add_blocks(post_spec, store, izar_blocks, [])
        blocks += izar_blocks

    entries = [{"block": get_filename(signed_anchor)}]
    for signed_block, envelope in blocks:
        entries.append({"block": get_block_file_name(signed_block)})
        if envelope is not None:
            entries[-1]["payload"] = get_filename(envelope)
    yield "blocks", "meta", entries
    return post_spec, store, branches, heze_duties


def validate_messages(spec, store, slot, messages):
    """
    Validate ``messages``, each with its expected result and reason and the other
    arguments of the validation function, in ``slot``.
    """
    current_time_ms = spec.compute_time_at_slot_ms(store.genesis_time_ms, slot) + 500
    seen = get_seen(spec)
    entries = []
    for name, message, expected, expected_reason, kwargs in messages:
        yield get_filename(message), message
        result, reason = run_validate_gossip(
            spec,
            seen=seen,
            store=store,
            current_time_ms=current_time_ms,
            **{name: message},
            **kwargs,
        )
        assert (result, reason) == (expected, expected_reason)
        entry = {
            "current_time_ms": int(current_time_ms),
            "message": get_filename(message),
            "expected": result,
        }
        if "subnet_id" in kwargs:
            entry["subnet_id"] = int(kwargs["subnet_id"])
        if reason is not None:
            entry["reason"] = reason
        entries.append(entry)
    yield "messages", "meta", entries


def get_attestation_messages(spec, state, other_committees):
    """
    A vote for the head at the slot of ``state``, the head state, from a member of
    the head's committee that is in none of ``other_committees`` of that slot, and
    one from a member of the first of these that is not in the head's.
    """
    committee_count = spec.get_committee_count_per_slot(state, FORK_EPOCH)
    singles = get_single_attestations_at_slot(spec, state, state.slot)
    members = {single.attester_index for single in singles}
    others = {index for committee in other_committees for index in committee}
    valid = next(single for single in singles if single.attester_index not in others)
    invalid = valid.copy()
    invalid.attester_index = next(index for index in other_committees[0] if index not in members)
    invalid.signature = get_attestation_signature(
        spec, state, invalid.data, privkeys[invalid.attester_index]
    )
    subnet_id = spec.compute_subnet_for_attestation(
        committee_count, valid.data.slot, valid.committee_index
    )
    kwargs = {"subnet_id": subnet_id, "block_payload_statuses": {}}
    return [
        ("attestation", valid, "valid", None, kwargs),
        (
            "attestation",
            invalid,
            "reject",
            "attester is not a member of the committee",
            kwargs,
        ),
    ]


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_gossip_upgrade_epoch__beacon_block(spec, phases, state):
    """
    The first block of the upgrade epoch on each branch is valid, from the
    proposer that the upgrade draws on that branch.
    """
    post_spec, store, branches, heze_duties = yield from setup_branches(
        spec, phases, state, "beacon_block", with_izar_blocks=False
    )
    slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    signed_blocks = [build_izar_block(post_spec, branch, slot, []) for branch in branches]
    proposers = [signed_block.message.proposer_index for signed_block in signed_blocks]
    assert proposers[0] != proposers[1]
    for proposer, duties in zip(proposers, heze_duties, strict=True):
        assert proposer != duties["proposers"][0]
    messages = [
        ("signed_beacon_block", signed_block, "valid", None, {}) for signed_block in signed_blocks
    ]
    yield from validate_messages(post_spec, store, slot, messages)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_gossip_upgrade_epoch__beacon_attestation(spec, phases, state):
    """
    The committees of the upgrade epoch are those that the upgrade draws on the
    branch of the head, not on the branch whose Izar block came first.
    """
    post_spec, store, branches, heze_duties = yield from setup_branches(
        spec, phases, state, "beacon_attestation", with_izar_blocks=True
    )
    changed, unchanged = branches
    duties = get_duties(post_spec, unchanged, [changed.slot], post_spec.PTC_SIZE_IZAR)
    messages = get_attestation_messages(
        post_spec, changed, duties["committees"][0] + heze_duties[0]["committees"][1]
    )
    yield from validate_messages(post_spec, store, changed.slot, messages)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_gossip_upgrade_epoch__beacon_attestation_empty_first_slot(spec, phases, state):
    """
    The head is a Heze block in the first slot of the upgrade epoch. The
    committees are those that the upgrade draws from its state, not Heze's.
    """
    post_spec, store, branches, heze_duties = yield from setup_branches(
        spec, phases, state, "beacon_attestation", with_izar_blocks=False
    )
    head_state = store.block_states[post_spec.get_head(store).root]
    number = [branch.slot for branch in branches].index(head_state.slot)
    slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    post_spec.process_slots(branches[number], slot)
    messages = get_attestation_messages(
        post_spec, branches[number], heze_duties[number]["committees"][0]
    )
    yield from validate_messages(post_spec, store, slot, messages)


@with_phases(phases=[HEZE], other_phases=[IZAR])
@with_presets([MINIMAL], reason="too slow")
@spec_test
@with_config_overrides(OVERRIDES)
@with_state
@with_matching_spec_config(emitted_fork=IZAR)
def test_gossip_upgrade_epoch__payload_attestation_message(spec, phases, state):
    """
    The PTCs of the upgrade epoch are those that the upgrade draws on the branch
    of the head, not on the branch whose Izar block came first.
    """
    post_spec, store, branches, heze_duties = yield from setup_branches(
        spec, phases, state, "payload_attestation_message", with_izar_blocks=True
    )
    changed, unchanged = branches
    ptc = post_spec.get_ptc(changed, changed.slot)
    other_ptc = post_spec.get_ptc(unchanged, changed.slot)
    heze_ptc = heze_duties[0]["ptcs"][1]
    data = post_spec.PayloadAttestationData(
        beacon_block_root=post_spec.get_head(store).root,
        slot=changed.slot,
        payload_present=True,
        blob_data_available=True,
    )
    messages = []
    for index, expected, reason in (
        (next(i for i in ptc if i not in other_ptc and i not in heze_ptc), "valid", None),
        (
            next(i for i in other_ptc if i not in ptc),
            "reject",
            "validator is not in the payload timeliness committee",
        ),
    ):
        ptc_message = post_spec.PayloadAttestationMessage(validator_index=index, data=data)
        ptc_message.signature = get_payload_attestation_message_signature(
            post_spec, changed, ptc_message, privkeys[index]
        )
        messages.append(("payload_attestation_message", ptc_message, expected, reason, {}))
    yield from validate_messages(post_spec, store, changed.slot, messages)
