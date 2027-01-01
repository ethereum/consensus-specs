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
    get_valid_attestations_at_slot,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block,
    build_empty_block_for_next_slot,
    sign_block,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.fork_transition import state_transition_across_slots
from eth_consensus_specs.test.helpers.gloas.bid import build_signed_bid
from eth_consensus_specs.test.helpers.izar.attestations import next_epoch_with_attestations
from eth_consensus_specs.test.helpers.izar.registrations import (
    register_builder_xmss_pubkeys,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.keys import (
    get_vrf_root,
    privkeys,
    pubkeys,
    xmss_builder_pubkeys,
    xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

ADDRESS = b"\x22" * 20


def _transition_to_izar_after_full_payload(spec, post_spec, state, fork_epoch, pre_tag, requests):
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
    state = post_spec.upgrade_to_izar(state)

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


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first Izar block can build on the full payload of the last
    Heze block, whose bid commits to the Heze ``ExecutionRequests`` root, and
    refunds its deposits to their execution withdrawal addresses.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"IZAR_FORK_EPOCH": fork_epoch}
    )
    register_xmss_pubkeys(spec, state)
    yield "pre", state

    deposits = _prepare_pre_fork_deposit_requests(spec, state)
    blocks, state = _transition_to_izar_after_full_payload(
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
    pre_pending_validator_deposits = state.pending_validator_deposits.copy()
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    assert state.latest_block_hash == post_spec.Hash32(b"\x42" * 32)
    # The withdrawal is included in the payload expected by this child.
    assert any(
        w.validator_index
        == post_spec.convert_builder_index_to_validator_index(
            post_spec.BUILDER_INDEX_DEPOSIT_REFUND
        )
        and w.address == deposits[0].withdrawal_credentials[12:]
        and w.amount == deposits[0].amount
        for w in state.payload_expected_withdrawals
    )
    assert state.pending_validator_deposits == pre_pending_validator_deposits

    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_with_pq_key_change(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that the first Izar block processes the PQ registration requests of the
    full payload of the last Heze block under Izar rules, so a request that would
    change the key of a validator registered in the state that the upgrade
    starts from is ignored.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"IZAR_FORK_EPOCH": fork_epoch}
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
                pq_data=new_pubkey + b"\x33" * 40,
            )
        ]
    )
    pre_fork_requests = spec.ExecutionRequests(
        deposits=deposits, validator_pq_registrations=registrations
    )
    blocks, state = _transition_to_izar_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, pre_fork_requests
    )
    assert state.validators[validator_index].pubkey == (xmss_pubkeys[validator_index])
    requests = post_spec.ExecutionRequests(
        deposits=_to_post_fork_deposit_requests(post_spec, deposits),
        validator_pq_registrations=registrations,
    )

    block = _build_block_on_full_parent(post_spec, state, requests)
    pre_pending_validator_deposits = state.pending_validator_deposits.copy()
    post_spec.process_block(state, block)
    block.state_root = state.hash_tree_root()
    blocks.append(post_tag(sign_block(post_spec, state, block)))

    assert state.latest_block_hash == post_spec.Hash32(b"\x42" * 32)
    # The withdrawal is included in the payload expected by this child.
    assert any(
        w.validator_index
        == post_spec.convert_builder_index_to_validator_index(
            post_spec.BUILDER_INDEX_DEPOSIT_REFUND
        )
        and w.address == deposits[0].withdrawal_credentials[12:]
        and w.amount == deposits[0].amount
        for w in state.payload_expected_withdrawals
    )
    assert state.pending_validator_deposits == pre_pending_validator_deposits
    assert state.validators[validator_index].pubkey == (xmss_pubkeys[validator_index])
    assert state.validators[validator_index].vrf_root != b"\x33" * 40

    yield "blocks", blocks
    yield "post", state


@with_fork_metas(
    [ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=4)],
    earlier_forks_at_genesis=True,
)
def test_transition_exited_builder_with_more_payments_than_a_payload_pays(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    A builder without a PQ registration withholds its payloads at the end of
    Heze, though their blocks have enough votes to be paid. It is exited at the
    upgrade with one more payment than a payload can pay, the largest one last.
    Over the next blocks, it pays all of them and gets the rest of its balance,
    and no more. A new builder gets an index of its own, as the balance of the
    exited one still covers the last payment.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"IZAR_FORK_EPOCH": fork_epoch}
    )
    builder_index = 0
    unit = spec.MIN_DEPOSIT_AMOUNT
    balance = 1000 * unit
    state.builders[builder_index].balance = balance
    builder_address = state.builders[builder_index].execution_address
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state, range(1, len(state.builders)))
    # Its placement in the builder list is finalized, so it is active
    state.finalized_checkpoint.epoch = state.builders[builder_index].deposit_epoch + 1
    state.slot = spec.compute_start_slot_at_epoch(state.finalized_checkpoint.epoch + 1)
    yield "pre", state

    limit = int(post_spec.MAX_WITHDRAWALS_PER_PAYLOAD) // 2
    amounts = [unit] * limit + [900 * unit]
    fee_recipients = [bytes([0x50 + i]) * 20 for i in range(len(amounts))]
    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    # Three blocks without a bid of the builder follow until the upgrade
    first_bid_slot = fork_slot - 3 - len(amounts)
    blocks = [
        pre_tag(block) for block in state_transition_across_slots(spec, state, first_bid_slot - 1)
    ]
    for i in range(len(amounts) + 1):
        block = build_empty_block_for_next_slot(spec, state)
        if i < len(amounts):
            block.body.signed_execution_payload_bid = build_signed_bid(
                spec,
                state,
                builder_index,
                block.slot,
                state.latest_block_hash,
                block.parent_root,
                fee_recipient=fee_recipients[i],
                value=amounts[i],
                block_hash=bytes([0x60 + i]) * 32,
            )
        if i > 0:
            block.body.attestations = spec.Attestations(
                data=get_valid_attestations_at_slot(state, spec, state.slot)
            )
        blocks.append(pre_tag(state_transition_and_sign_block(spec, state, block)))
    assert len(state.builder_pending_withdrawals) == 0

    last_blocks, state = _transition_to_izar_after_full_payload(
        spec, post_spec, state, fork_epoch, pre_tag, spec.ExecutionRequests()
    )
    blocks += last_blocks
    assert state.builders[builder_index].withdrawable_epoch == fork_epoch
    assert [w.amount for w in state.builder_pending_withdrawals] == amounts

    new_builder = post_spec.BuilderDepositRequest(
        pubkey=xmss_builder_pubkeys[len(state.builders)],
        execution_address=ADDRESS,
        amount=950 * unit,
    )
    new_builder_index = len(state.builders)
    requests = post_spec.ExecutionRequests()
    paid = []
    for i in range(3):
        if i > 0:
            post_spec.process_slots(state, state.slot + 1)
        block = _build_block_on_full_parent(post_spec, state, requests)
        # The new builder joins with the payload of the first Izar block
        requests = post_spec.ExecutionRequests()
        if i == 0:
            requests.builder_deposits = post_spec.BuilderDepositRequests.of(new_builder)
        bid = block.body.signed_execution_payload_bid.message
        bid.execution_requests_root = post_spec.hash_tree_root(requests)
        bid.block_hash = post_spec.Hash32(bytes([0x43 + i]) * 32)
        post_spec.process_block(state, block)
        block.state_root = state.hash_tree_root()
        blocks.append(post_tag(sign_block(post_spec, state, block)))
        paid += [
            (withdrawal.address, withdrawal.amount)
            for withdrawal in state.payload_expected_withdrawals
            if withdrawal.validator_index
            == post_spec.convert_builder_index_to_validator_index(builder_index)
        ]

    expected = [
        *zip(fee_recipients, amounts, strict=True),
        (builder_address, balance - sum(amounts)),
    ]
    assert sorted(paid) == sorted(expected)
    assert len(state.builder_pending_withdrawals) == 0
    assert state.builders[builder_index].balance == 0
    assert state.builders[new_builder_index].pubkey == new_builder.pubkey
    assert state.builders[new_builder_index].balance == new_builder.amount

    yield "blocks", blocks
    yield "post", state


@with_fork_metas(
    [ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=4)],
    earlier_forks_at_genesis=True,
)
def test_transition_exited_builder_with_payment_behind_refunds(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    The last Heze block has a full payload of a builder without a PQ
    registration, and the first Izar epoch has no blocks. The payment is then
    queued by the next block, behind more refunds than a payload can pay. The
    exited builder still pays it from its own balance and gets only the rest.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"IZAR_FORK_EPOCH": fork_epoch}
    )
    builder_index = 0
    unit = spec.MIN_DEPOSIT_AMOUNT
    balance, payment = 1000 * unit, 900 * unit
    state.builders[builder_index].balance = balance
    builder_address = state.builders[builder_index].execution_address
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state, range(1, len(state.builders)))
    # Its placement in the builder list is finalized, so it is active
    state.finalized_checkpoint.epoch = state.builders[builder_index].deposit_epoch + 1
    state.slot = spec.compute_start_slot_at_epoch(state.finalized_checkpoint.epoch + 1)
    limit = int(post_spec.MAX_WITHDRAWALS_PER_PAYLOAD) // 2
    # They are not finalized before the upgrade, so Heze does not process them
    for i in range(limit):
        state.pending_deposits.append(
            spec.PendingDeposit(
                pubkey=pubkeys[len(state.validators) + i],
                withdrawal_credentials=spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + bytes(11) + ADDRESS,
                amount=unit,
                slot=state.slot,
            )
        )
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 2)]
    block = build_empty_block_for_next_slot(spec, state)
    block.body.signed_execution_payload_bid = build_signed_bid(
        spec,
        state,
        builder_index,
        block.slot,
        state.latest_block_hash,
        block.parent_root,
        fee_recipient=b"\x50" * 20,
        value=payment,
        block_hash=b"\x42" * 32,
    )
    blocks.append(pre_tag(state_transition_and_sign_block(spec, state, block)))

    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_izar(state)
    assert state.builders[builder_index].withdrawable_epoch == fork_epoch
    assert len(state.builder_pending_withdrawals) == limit

    post_spec.process_slots(state, fork_slot + post_spec.SLOTS_PER_EPOCH)
    paid = []
    for i in range(2):
        if i > 0:
            post_spec.process_slots(state, state.slot + 1)
        block = _build_block_on_full_parent(post_spec, state, post_spec.ExecutionRequests())
        block.body.signed_execution_payload_bid.message.block_hash = bytes([0x43 + i]) * 32
        post_spec.process_block(state, block)
        block.state_root = state.hash_tree_root()
        blocks.append(post_tag(sign_block(post_spec, state, block)))
        paid += [
            (withdrawal.address, withdrawal.amount)
            for withdrawal in state.payload_expected_withdrawals
            if withdrawal.validator_index
            == post_spec.convert_builder_index_to_validator_index(builder_index)
        ]

    assert paid == [(builder_address, balance - payment), (b"\x50" * 20, payment)]
    assert len(state.builder_pending_withdrawals) == 0
    assert state.builders[builder_index].balance == 0

    yield "blocks", blocks
    yield "post", state


@with_fork_metas(
    [ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=4)],
    earlier_forks_at_genesis=True,
)
def test_transition_exited_builder_pays_last_pre_fork_payload(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    The last Heze block has a full payload of a builder without a PQ
    registration, and the first Izar block builds on it. The payment has no
    votes at the upgrade, so the upgrade keeps it and that block settles it.
    The exited builder pays it from its own balance and gets only the rest.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"IZAR_FORK_EPOCH": fork_epoch}
    )
    builder_index = 0
    unit = spec.MIN_DEPOSIT_AMOUNT
    balance, payment = 1000 * unit, 900 * unit
    state.builders[builder_index].balance = balance
    builder_address = state.builders[builder_index].execution_address
    register_xmss_pubkeys(spec, state)
    register_builder_xmss_pubkeys(spec, state, range(1, len(state.builders)))
    # Its placement in the builder list is finalized, so it is active
    state.finalized_checkpoint.epoch = state.builders[builder_index].deposit_epoch + 1
    state.slot = spec.compute_start_slot_at_epoch(state.finalized_checkpoint.epoch + 1)
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 2)]
    block = build_empty_block_for_next_slot(spec, state)
    block.body.signed_execution_payload_bid = build_signed_bid(
        spec,
        state,
        builder_index,
        block.slot,
        state.latest_block_hash,
        block.parent_root,
        fee_recipient=b"\x50" * 20,
        value=payment,
        block_hash=b"\x42" * 32,
    )
    blocks.append(pre_tag(state_transition_and_sign_block(spec, state, block)))

    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_izar(state)
    assert state.builders[builder_index].withdrawable_epoch == fork_epoch
    assert len(state.builder_pending_withdrawals) == 0

    paid = []
    for i in range(2):
        if i > 0:
            post_spec.process_slots(state, state.slot + 1)
        block = _build_block_on_full_parent(post_spec, state, post_spec.ExecutionRequests())
        block.body.signed_execution_payload_bid.message.block_hash = bytes([0x43 + i]) * 32
        post_spec.process_block(state, block)
        block.state_root = state.hash_tree_root()
        blocks.append(post_tag(sign_block(post_spec, state, block)))
        paid += [
            (withdrawal.address, withdrawal.amount)
            for withdrawal in state.payload_expected_withdrawals
            if withdrawal.validator_index
            == post_spec.convert_builder_index_to_validator_index(builder_index)
        ]

    assert sorted(paid) == sorted([(b"\x50" * 20, payment), (builder_address, balance - payment)])
    assert len(state.builder_pending_withdrawals) == 0
    assert state.builders[builder_index].balance == 0

    yield "blocks", blocks
    yield "post", state


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=2)])
@never_bls
def test_transition_with_unregistered(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    """
    Blocks across the fork when some validators with an execution withdrawal
    address did not register: the upgrade exits them, as in EIP-8530, while
    the registered ones attest.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"IZAR_FORK_EPOCH": fork_epoch}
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
    state = post_spec.upgrade_to_izar(state)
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


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=2)])
def test_transition_full_last_pre_fork_payload_registration_ignored(
    state, fork_epoch, spec, post_spec, pre_tag, post_tag
):
    """
    Test that a PQ registration request in the full payload of the last Heze
    block, for a validator that did not register, is ignored by the first Izar
    block: the upgrade exited the validator, and registration ends at it.
    """
    post_spec, _ = spec_with_config_overrides(
        get_copy_of_spec(post_spec), {"IZAR_FORK_EPOCH": fork_epoch}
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
    blocks, state = _transition_to_izar_after_full_payload(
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


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=2)])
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
        get_copy_of_spec(post_spec), {"IZAR_FORK_EPOCH": fork_epoch}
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
    state = post_spec.upgrade_to_izar(state)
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
    [ForkMeta(pre_fork_name=HEZE, post_fork_name=IZAR, fork_epoch=2)],
    earlier_forks_at_genesis=True,
)
def test_transition_earlier_forks_at_genesis(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    """
    With the earlier forks at genesis, both spec copies run Heze from epoch 0
    and Izar from the fork epoch, and the pre-state registers every validator.
    """
    assert spec.compute_fork_version(0) == spec.config.HEZE_FORK_VERSION
    assert post_spec.compute_fork_version(fork_epoch - 1) == post_spec.config.HEZE_FORK_VERSION
    assert post_spec.compute_fork_version(fork_epoch) == post_spec.config.IZAR_FORK_VERSION
    assert len(state.validator_pq_registrations) == len(state.validators)
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 1)]
    spec.process_slots(state, fork_slot)
    state = post_spec.upgrade_to_izar(state)
    # The upgrade leaves the attesting set of the epoch before it empty, so the
    # first epoch's blocks carry votes of their own epoch only
    new_blocks = next_epoch_with_attestations(
        post_spec, state, fill_cur_epoch=True, fill_prev_epoch=False
    )
    blocks += [post_tag(block) for block in new_blocks]
    yield "blocks", blocks
    yield "post", state
