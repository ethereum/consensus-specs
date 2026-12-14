from eth_consensus_specs.test.context import (
    always_bls,
    expect_assertion_error,
    ForkMeta,
    get_copy_of_spec,
    never_bls,
    spec_with_config_overrides,
    with_fork_metas,
)
from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_attestation_signature,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.fork_transition import state_transition_across_slots
from eth_consensus_specs.test.helpers.keys import get_vrf_root, privkeys, pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.attestations import next_epoch_with_attestations
from eth_consensus_specs.test.helpers.pq.registrations import (
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

ADDRESS = b"\x22" * 20


def _transition_to_pq_after_full_payload(spec, post_spec, state, fork_epoch, pre_tag, requests):
    """
    Build blocks up to the last pre-fork slot, whose bid commits to
    ``requests``, then upgrade the state at the fork slot. Return the pre-fork
    blocks and the post-fork state.
    """
    last_pre_fork_slot = spec.Uint64(fork_epoch) * spec.SLOTS_PER_EPOCH - 1
    blocks = [
        pre_tag(block)
        for block in state_transition_across_slots(spec, state, last_pre_fork_slot - 1)
    ]

    block = build_empty_block_for_next_slot(spec, state)
    bid = block.body.signed_execution_payload_bid.message
    bid.execution_requests_root = spec.hash_tree_root(requests)
    bid.block_hash = spec.Hash32(b"\x42" * 32)
    blocks.append(pre_tag(state_transition_and_sign_block(spec, state, block)))
    assert state.slot == last_pre_fork_slot

    spec.process_slots(state, state.slot + 1)
    state = post_spec.upgrade_to_pq(state)

    return blocks, state


def _prepare_pre_fork_deposit_requests(spec, state):
    return spec.DepositRequests(
        data=[
            prepare_deposit_request(
                spec, len(state.validators), spec.MIN_ACTIVATION_BALANCE, signed=True
            )
        ]
    )


def _to_post_fork_deposit_requests(post_spec, deposits):
    return post_spec.ssz_deserialize(post_spec.DepositRequests, post_spec.ssz_serialize(deposits))


def _build_block_on_full_parent(post_spec, state, requests):
    block = build_empty_block(post_spec, state, slot=state.slot)
    block.body.signed_execution_payload_bid.message.parent_block_hash = (
        state.latest_execution_payload_bid.block_hash
    )
    block.body.parent_execution_requests = requests
    return block


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first PQ block can build on the full payload of the last
    Heze block, whose bid commits to the Heze ``ExecutionRequests`` type, and
    ignores its deposit requests, which name BLS public keys.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    register_xmss_pubkeys(spec, state)
    yield "pre", state

    deposits = _prepare_pre_fork_deposit_requests(spec, state)
    blocks, state = _transition_to_pq_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, spec.ExecutionRequests(deposits=deposits)
    )
    requests = post_spec.ExecutionRequests(
        deposits=_to_post_fork_deposit_requests(post_spec, deposits)
    )
    assert (
        post_spec.hash_tree_root(requests)
        != state.latest_execution_payload_bid.execution_requests_root
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    pre_pending_deposits_len = len(state.pending_deposits)
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    assert state.latest_block_hash == post_spec.Hash32(b"\x42" * 32)
    # Its deposit request names a BLS public key, so it is ignored
    assert len(state.pending_deposits) == pre_pending_deposits_len

    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_with_pq_key_change(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first PQ block processes the PQ registration requests of the
    full payload of the last Heze block under PQ rules, so a request that would
    change the key of a validator registered in the state that the upgrade
    starts from is ignored.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    validator_index = 0
    state.validators[validator_index].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    register_xmss_pubkeys(spec, state)
    yield "pre", state

    deposits = _prepare_pre_fork_deposit_requests(spec, state)
    new_pubkey = xmss_pubkeys[len(state.validators)]
    registrations = spec.ValidatorPQRegistrationRequests(
        data=[
            spec.ValidatorPQRegistrationRequest(
                source_address=ADDRESS,
                validator_pubkey=state.validators[validator_index].pubkey,
                pq_data=new_pubkey + b"\x33" * 36,
            )
        ]
    )
    pre_fork_requests = spec.ExecutionRequests(
        deposits=deposits, validator_pq_registrations=registrations
    )
    blocks, state = _transition_to_pq_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, pre_fork_requests
    )
    assert state.validators[validator_index].pubkey == (xmss_pubkeys[validator_index])
    requests = post_spec.ExecutionRequests(
        deposits=_to_post_fork_deposit_requests(post_spec, deposits),
        validator_pq_registrations=registrations,
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    pre_pending_deposits_len = len(state.pending_deposits)
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    assert state.latest_block_hash == post_spec.Hash32(b"\x42" * 32)
    # Its deposit request names a BLS public key, so it is ignored
    assert len(state.pending_deposits) == pre_pending_deposits_len
    assert state.validators[validator_index].pubkey == (xmss_pubkeys[validator_index])
    assert state.validators[validator_index].vrf_root != b"\x33" * 36

    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_with_voluntary_exit(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first PQ block cannot add voluntary exit requests to the
    requests of a full pre-fork parent, since its bid does not commit to them.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    register_xmss_pubkeys(spec, state)
    yield "pre", state

    deposits = _prepare_pre_fork_deposit_requests(spec, state)
    blocks, state = _transition_to_pq_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, spec.ExecutionRequests(deposits=deposits)
    )
    requests = post_spec.ExecutionRequests(
        deposits=_to_post_fork_deposit_requests(post_spec, deposits),
        voluntary_exits=post_spec.VoluntaryExitRequests(
            data=[post_spec.VoluntaryExitRequest(pubkey=xmss_pubkeys[0])]
        ),
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    expect_assertion_error(lambda: post_spec.process_block(state, block))
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    yield "blocks", blocks
    yield "post", None


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
@never_bls
def test_transition_with_unregistered(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    """
    Blocks across the fork when some validators with an execution withdrawal
    address did not register: the upgrade exits them, as in EIP-8530, while
    the registered ones attest.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    count = len(state.validators)
    for index in range(count):
        state.validators[index].withdrawal_credentials = (
            spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    # The upgrade draws the proposers from the signers, so every block after it
    # has a proposer with a key
    unregistered = [count - 3, count - 2, count - 1]
    # Registered before the pre state, so that the vector replays
    register_xmss_pubkeys(spec, state, [i for i in range(count) if i not in unregistered])
    yield "pre", state

    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 1)]
    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_pq(state)
    for index in unregistered:
        assert state.validators[index].exit_epoch == fork_epoch
    pre_balances = [int(balance) for balance in state.balances]

    for fill_prev_epoch in (False, True):
        new_blocks = next_epoch_with_attestations(
            post_spec, state, fill_cur_epoch=True, fill_prev_epoch=fill_prev_epoch
        )
        blocks += [post_tag(block) for block in new_blocks]

    current_epoch = post_spec.get_current_epoch(state)
    for index in unregistered:
        assert not post_spec.is_active_validator(state.validators[index], current_epoch)
        assert int(state.balances[index]) == pre_balances[index]
    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_registration_ignored(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that a PQ registration request in the full payload of the last Heze
    block, for a validator that did not register, is ignored by the first PQ
    block: the upgrade exited the validator, and registration ends at it.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    validator_index = 0
    for validator in state.validators:
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    yield "pre", state

    key_index = len(state.validators)
    pq_data = xmss_pubkeys[key_index] + get_vrf_root(key_index)
    registrations = spec.ValidatorPQRegistrationRequests(
        data=[
            spec.ValidatorPQRegistrationRequest(
                source_address=ADDRESS,
                validator_pubkey=state.validators[validator_index].pubkey,
                pq_data=pq_data,
            )
        ]
    )
    blocks, state = _transition_to_pq_after_full_payload(
        spec,
        post_spec,
        state,
        fork_epoch,
        pre_tag,
        spec.ExecutionRequests(validator_pq_registrations=registrations),
    )
    # Not registered at the upgrade, so it is exited
    assert state.validators[validator_index].exit_epoch == fork_epoch
    legacy_pubkey = post_spec.compute_legacy_xmss_pubkey(pubkeys[validator_index])
    assert state.validators[validator_index].pubkey == legacy_pubkey

    block = _build_block_on_full_parent(
        post_spec, state, post_spec.ExecutionRequests(validator_pq_registrations=registrations)
    )
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    assert state.validators[validator_index].pubkey == legacy_pubkey

    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
@never_bls
def test_transition_merged_target_above_electra_cap_attests(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Blocks across the fork when two validators registered consolidation entries
    naming a third: the upgrade merges them into a target above ``MAX_EFFECTIVE_BALANCE_ELECTRA``, which
    attests and is paid from the first epoch after the fork.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    for validator in state.validators:
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    target, merged = 0, [1, 2]
    for index in [target] + merged:
        state.validators[index].effective_balance = 1000 * spec.EFFECTIVE_BALANCE_INCREMENT
        state.balances[index] = 1000 * spec.EFFECTIVE_BALANCE_INCREMENT
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i not in merged])
    for index in merged:
        state.validator_pq_registrations.append(
            spec.ValidatorPQRegistration(
                validator_index=index,
                pq_data=spec.PQ_CONSOLIDATION_PREFIX + state.validators[target].pubkey,
            )
        )
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 1)]
    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_pq(state)
    effective_balance = state.validators[target].effective_balance
    assert effective_balance > post_spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    assert target in post_spec.get_active_validator_indices(state, fork_epoch)
    pre_balance = state.balances[target]

    for fill_prev_epoch in (False, True):
        new_blocks = next_epoch_with_attestations(
            post_spec, state, fill_cur_epoch=True, fill_prev_epoch=fill_prev_epoch
        )
        blocks += [post_tag(block) for block in new_blocks]

    current_epoch = post_spec.get_current_epoch(state)
    assert target in post_spec.get_active_validator_indices(state, current_epoch)
    assert state.validators[target].effective_balance == effective_balance
    assert state.balances[target] > pre_balance
    for index in merged:
        assert state.balances[index] == 0
    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
@always_bls
def test_transition_invalid_attestation_targeting_epoch_before_upgrade(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    The first block of the upgrade epoch cannot include an attestation whose
    target is the epoch before the upgrade, even one validly signed by the
    members of a committee that Heze drew for that epoch: the upgrade empties
    that epoch's attesting set, so its committees are empty after it.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"PQ_FORK_EPOCH": fork_epoch}
    )
    register_xmss_pubkeys(spec, state)
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 1)]
    slot = state.slot
    data = build_attestation_data(spec, state, slot, 0)
    assert data.target.epoch == fork_epoch - 1
    committee = spec.get_beacon_committee(state, slot, spec.CommitteeIndex(0))
    assert len(committee) > 0

    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_pq(state)
    assert len(post_spec.get_beacon_committee(state, slot, post_spec.CommitteeIndex(0))) == 0

    post_data = post_spec.AttestationData.decode_bytes(data.encode_bytes())
    signature = [
        get_attestation_signature(post_spec, state, post_data, privkeys[index])
        for index in sorted(committee)
    ]
    attestation = post_spec.Attestation(
        aggregation_bits=post_spec.AggregationBits(data=[True] * len(committee)),
        data=post_data,
        signature=post_spec.XMSSSignatures(data=signature),
        committee_bits=post_spec.CommitteeBits(
            data=[index == 0 for index in range(post_spec.MAX_COMMITTEES_PER_SLOT)]
        ),
    )
    block = build_empty_block(post_spec, state, slot=state.slot)
    # Without the attestation the block is valid
    post_spec.process_block(state.copy(), block.copy())
    block.body.attestations.append(attestation)

    # A client that kept Heze's committee for the slot accepts the block, so
    # the vector carries that client's post-state root
    stale_state = state.copy()
    get_beacon_committee = post_spec.get_beacon_committee
    post_spec.get_beacon_committee = lambda state, committee_slot, index: (
        committee
        if committee_slot == slot and index == 0
        else get_beacon_committee(state, committee_slot, index)
    )
    try:
        post_spec.process_block(stale_state, block)
    finally:
        post_spec.get_beacon_committee = get_beacon_committee
    block.state_root = stale_state.hash_tree_root()

    expect_assertion_error(lambda: post_spec.process_block(state, block))
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    yield "blocks", blocks
    yield "post", None


@with_fork_metas(
    [ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)],
    earlier_forks_at_genesis=True,
)
def test_transition_earlier_forks_at_genesis(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    """
    With the earlier forks at genesis, both spec copies run Heze from epoch 0
    and PQ from the fork epoch, and the pre-state registers every validator.
    """
    assert spec.compute_fork_version(0) == spec.config.HEZE_FORK_VERSION
    assert post_spec.compute_fork_version(fork_epoch - 1) == post_spec.config.HEZE_FORK_VERSION
    assert post_spec.compute_fork_version(fork_epoch) == post_spec.config.PQ_FORK_VERSION
    assert len(state.validator_pq_registrations) == len(state.validators)
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 1)]
    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_pq(state)
    # The upgrade leaves the attesting set of the epoch before it empty, so the
    # first epoch's blocks carry votes of their own epoch only
    new_blocks = next_epoch_with_attestations(
        post_spec, state, fill_cur_epoch=True, fill_prev_epoch=False
    )
    blocks += [post_tag(block) for block in new_blocks]
    yield "blocks", blocks
    yield "post", state
