from random import Random

from eth_consensus_specs.test.helpers.attestations import (
    get_max_attestations,
    get_valid_attestation,
)
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_max_attester_slashings,
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.block import (
    build_empty_block_for_next_slot,
)
from eth_consensus_specs.test.helpers.bls_to_execution_changes import get_signed_address_change
from eth_consensus_specs.test.helpers.deposits import build_deposit, deposit_from_context
from eth_consensus_specs.test.helpers.forks import (
    is_post_electra,
    is_post_fulu,
    is_post_gloas,
    is_post_heze,
    is_post_pq,
)
from eth_consensus_specs.test.helpers.keys import privkeys, pubkeys
from eth_consensus_specs.test.helpers.proposer_slashings import get_valid_proposer_slashing
from eth_consensus_specs.test.helpers.state import (
    advance_past_shard_committee_period,
    state_transition_and_sign_block,
)
from eth_consensus_specs.test.helpers.sync_committee import (
    compute_aggregate_sync_committee_signature,
    compute_committee_indices,
)
from eth_consensus_specs.test.helpers.voluntary_exits import prepare_signed_exits


def run_slash_and_exit(spec, state, slash_index, exit_index, valid=True):
    """
    Helper function to run a test that slashes and exits two validators
    """
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    advance_past_shard_committee_period(spec, state)

    yield "pre", state

    block = build_empty_block_for_next_slot(spec, state)

    proposer_slashing = get_valid_proposer_slashing(
        spec, state, slashed_index=slash_index, signed_1=True, signed_2=True
    )
    signed_exit = prepare_signed_exits(spec, state, [exit_index])[0]

    block.body.proposer_slashings.append(proposer_slashing)
    block.body.voluntary_exits.append(signed_exit)

    signed_block = state_transition_and_sign_block(spec, state, block, expect_fail=(not valid))

    yield "blocks", [signed_block]

    if not valid:
        yield "post", None
        return

    yield "post", state


def get_random_proposer_slashings(spec, state, rng):
    num_slashings = rng.randrange(1, spec.MAX_PROPOSER_SLASHINGS)
    active_indices = spec.get_active_validator_indices(state, spec.get_current_epoch(state)).copy()
    indices = [index for index in active_indices if not state.validators[index].slashed]
    slashings = [
        get_valid_proposer_slashing(
            spec,
            state,
            slashed_index=indices.pop(rng.randrange(len(indices))),
            signed_1=True,
            signed_2=True,
        )
        for _ in range(num_slashings)
    ]
    return slashings


def get_random_attester_slashings(spec, state, rng, slashed_indices=None):
    """
    Caller can supply ``slashed_indices`` if they are aware of other indices
    that will be slashed by other operations in the same block as the one that
    contains the output of this function.
    """
    if slashed_indices is None:
        slashed_indices = []
    sample_upper_bound = 4
    max_slashings = get_max_attester_slashings(spec)
    if is_post_pq(spec):
        # The state holds the attesting sets of three epochs, so the
        # committees of slots before the previous epoch do not draw
        first_slot = spec.compute_start_slot_at_epoch(spec.get_previous_epoch(state))
        # Each slashing carries up to two signatures per index, within the
        # block's attester slashing signature budget, and takes its own slot
        max_slashings = min(
            max_slashings,
            spec.MAX_ATTESTER_SLASHING_SIGNATURES_PER_BLOCK // (2 * (sample_upper_bound - 1)),
            state.slot - first_slot,
        )
    else:
        first_slot = state.slot - spec.SLOTS_PER_HISTORICAL_ROOT + 1
    num_slashings = rng.randint(0, max_slashings)
    active_indices = spec.get_active_validator_indices(state, spec.get_current_epoch(state)).copy()
    indices = [
        index
        for index in active_indices
        if (not state.validators[index].slashed and index not in slashed_indices)
    ]
    max_slashed_count = num_slashings * sample_upper_bound - 1
    if len(indices) < max_slashed_count:
        return []

    slot_range = list(range(first_slot, state.slot))
    slashings = [
        get_valid_attester_slashing_by_indices(
            spec,
            state,
            sorted(
                [
                    indices.pop(rng.randrange(len(indices)))
                    for _ in range(rng.randrange(1, sample_upper_bound))
                ]
            ),
            slot=slot_range.pop(rng.randrange(len(slot_range))),
            signed_1=True,
            signed_2=True,
        )
        for _ in range(num_slashings)
    ]
    return slashings


def get_random_attestations(spec, state, rng, num_attestations=None):
    if num_attestations is None:
        num_attestations = rng.randrange(1, get_max_attestations(spec))

    attestations = [
        get_valid_attestation(
            spec,
            state,
            slot=rng.randrange(state.slot - spec.SLOTS_PER_EPOCH + 1, state.slot),
            signed=True,
        )
        for _ in range(num_attestations)
    ]
    return attestations


def get_random_deposits(spec, state, rng, num_deposits=None):
    if num_deposits is None:
        num_deposits = rng.randrange(1, spec.MAX_DEPOSITS)

    if num_deposits == 0:
        return [], b"\x00" * 32

    deposit_data_leaves = [spec.DepositData() for _ in range(len(state.validators))]
    deposits = []

    # First build deposit data leaves
    for i in range(num_deposits):
        index = len(state.validators) + i
        withdrawal_pubkey = pubkeys[((32 * 256) - 1 - index) % len(pubkeys)]
        withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(withdrawal_pubkey)[1:]
        _, root, deposit_data_leaves = build_deposit(
            spec,
            deposit_data_leaves,
            pubkeys[index],
            privkeys[index],
            spec.MAX_EFFECTIVE_BALANCE,
            withdrawal_credentials=withdrawal_credentials,
            signed=True,
        )

    # Then for that context, build deposits/proofs
    for i in range(num_deposits):
        index = len(state.validators) + i
        deposit, _, _ = deposit_from_context(spec, deposit_data_leaves, index)
        deposits.append(deposit)

    return deposits, root


def prepare_state_and_get_random_deposits(spec, state, rng, num_deposits=None):
    assert not is_post_heze(spec)
    deposits, root = get_random_deposits(spec, state, rng, num_deposits=num_deposits)
    state.eth1_data.deposit_root = root
    state.eth1_data.deposit_count += len(deposits)
    return deposits


def _eligible_for_exit(spec, state, index):
    validator = state.validators[index]

    not_slashed = not validator.slashed

    current_epoch = spec.get_current_epoch(state)
    activation_epoch = validator.activation_epoch
    active_for_long_enough = current_epoch >= activation_epoch + spec.config.SHARD_COMMITTEE_PERIOD

    not_exited = validator.exit_epoch == spec.FAR_FUTURE_EPOCH

    no_pending_withdrawals = True
    if is_post_electra(spec):
        no_pending_withdrawals = spec.get_pending_balance_to_withdraw(state, index) == 0

    return not_slashed and active_for_long_enough and not_exited and no_pending_withdrawals


def get_random_voluntary_exits(spec, state, to_be_slashed_indices, rng):
    num_exits = rng.randrange(1, spec.MAX_VOLUNTARY_EXITS)
    active_indices = set(
        spec.get_active_validator_indices(state, spec.get_current_epoch(state)).copy()
    )
    indices = {index for index in active_indices if _eligible_for_exit(spec, state, index)}
    eligible_indices = indices - to_be_slashed_indices
    indices_count = min(num_exits, len(eligible_indices))
    exit_indices = [eligible_indices.pop() for _ in range(indices_count)]
    return prepare_signed_exits(spec, state, exit_indices)


def get_random_sync_aggregate(
    spec, state, slot, block_root=None, fraction_participated=1.0, rng=None
):
    if rng is None:
        rng = Random(2099)
    committee_indices = compute_committee_indices(state, state.current_sync_committee)
    participant_count = int(len(committee_indices) * fraction_participated)
    participant_indices = rng.sample(range(len(committee_indices)), participant_count)
    participants = [committee_indices[index] for index in participant_indices]
    signature = compute_aggregate_sync_committee_signature(
        spec,
        state,
        slot,
        participants,
        block_root=block_root,
    )
    return spec.SyncAggregate(
        sync_committee_bits=spec.SyncCommitteeBits(
            data=[index in participant_indices for index in range(len(committee_indices))]
        ),
        sync_committee_signature=signature,
    )


def get_random_bls_to_execution_changes(spec, state, rng=None, num_address_changes=0):
    if rng is None:
        rng = Random(2188)
    bls_indices = [
        index
        for index, validator in enumerate(state.validators)
        if validator.withdrawal_credentials[:1] == spec.BLS_WITHDRAWAL_PREFIX
    ]
    assert len(bls_indices) > 0

    return [
        get_signed_address_change(spec, state, validator_index=validator_index)
        for validator_index in rng.sample(bls_indices, min(num_address_changes, len(bls_indices)))
    ]


def build_random_block_from_state_for_next_slot(spec, state, rng=None, deposits=None):
    if rng is None:
        rng = Random(2188)
    block = build_empty_block_for_next_slot(spec, state)
    proposer_slashings = get_random_proposer_slashings(spec, state, rng)
    block.body.proposer_slashings = spec.ProposerSlashings(data=proposer_slashings)
    slashed_indices = [
        slashing.signed_header_1.message.proposer_index for slashing in proposer_slashings
    ]
    block.body.attester_slashings = spec.AttesterSlashings(
        data=get_random_attester_slashings(spec, state, rng, slashed_indices)
    )
    block.body.attestations = spec.Attestations(data=get_random_attestations(spec, state, rng))
    if deposits:
        block.body.deposits = spec.Deposits(data=deposits)

    # Validators exit through execution requests after PQ
    if is_post_pq(spec):
        return block

    # cannot include to be slashed indices as exits
    slashed_indices = {
        slashing.signed_header_1.message.proposer_index
        for slashing in block.body.proposer_slashings
    }
    for attester_slashing in block.body.attester_slashings:
        slashed_indices = slashed_indices.union(attester_slashing.attestation_1.attesting_indices)
        slashed_indices = slashed_indices.union(attester_slashing.attestation_2.attesting_indices)
    block.body.voluntary_exits = spec.VoluntaryExits(
        data=get_random_voluntary_exits(spec, state, slashed_indices, rng)
    )

    return block


def run_test_full_random_operations(spec, state, rng=None):
    if rng is None:
        rng = Random(2080)
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for exit
    advance_past_shard_committee_period(spec, state)

    num_deposits = None
    if is_post_fulu(spec):
        num_deposits = 0

    # prepare state for deposits before building block
    deposits = []
    if not is_post_heze(spec):
        deposits = prepare_state_and_get_random_deposits(
            spec, state, rng, num_deposits=num_deposits
        )
    block = build_random_block_from_state_for_next_slot(spec, state, rng, deposits=deposits)

    yield "pre", state

    signed_block = state_transition_and_sign_block(spec, state, block)

    yield "blocks", [signed_block]
    yield "post", state


def get_random_execution_requests(spec, state, rng):
    deposits = get_random_deposit_requests(spec, state, rng)
    withdrawals = get_random_withdrawal_requests(spec, state, rng)
    consolidations = get_random_consolidation_requests(spec, state, rng)

    execution_requests = spec.ExecutionRequests(
        deposits=spec.DepositRequests(data=deposits),
        withdrawals=spec.WithdrawalRequests(data=withdrawals),
        consolidations=spec.ConsolidationRequests(data=consolidations),
    )

    return execution_requests


def get_random_deposit_requests(spec, state, rng, num_deposits=None):
    if num_deposits is None:
        if is_post_gloas(spec):
            # Starting in Gloas, this limitation is removed in the consensus layer
            # and is now controlled by the gas limit on the execution layer.
            # Set this to reasonably high arbitrary limit.
            num_deposits = rng.randint(0, 40_000)
        else:
            num_deposits = rng.randint(0, spec.MAX_DEPOSIT_REQUESTS_PER_PAYLOAD)

    deposit_data_leaves = [spec.DepositData() for _ in range(len(state.validators))]

    deposit_requests = []
    for _ in range(num_deposits):
        index = rng.randrange(0, num_deposits)
        withdrawal_pubkey = pubkeys[index]
        withdrawal_credentials = spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(withdrawal_pubkey)[1:]
        deposit, _, _ = build_deposit(
            spec,
            deposit_data_leaves,
            pubkeys[index],
            privkeys[index],
            rng.randint(spec.EFFECTIVE_BALANCE_INCREMENT, 2 * spec.MAX_EFFECTIVE_BALANCE_ELECTRA),
            withdrawal_credentials=withdrawal_credentials,
            signed=True,
        )
        deposit_requests.append(
            spec.DepositRequest(
                pubkey=deposit.data.pubkey,
                withdrawal_credentials=deposit.data.withdrawal_credentials,
                amount=deposit.data.amount,
                signature=deposit.data.signature,
                index=rng.randrange(0, 2**64),
            )
        )

    return deposit_requests


def get_random_withdrawal_requests(spec, state, rng, num_withdrawals=None):
    if num_withdrawals is None:
        num_withdrawals = rng.randint(0, spec.MAX_WITHDRAWAL_REQUESTS_PER_PAYLOAD)

    current_epoch = spec.get_current_epoch(state)
    active_validator_indices = spec.get_active_validator_indices(state, current_epoch)

    withdrawal_requests = []
    for _ in range(num_withdrawals):
        if not active_validator_indices:
            break

        address = rng.getrandbits(160).to_bytes(20, "big")
        validator_index = rng.choice(active_validator_indices)
        validator = state.validators[validator_index]
        validator_balance = state.balances[validator_index]
        withdrawal_requests.append(
            spec.WithdrawalRequest(
                source_address=address,
                validator_pubkey=validator.pubkey,
                amount=rng.randint(0, validator_balance),
            )
        )

    return withdrawal_requests


def get_random_consolidation_requests(spec, state, rng, num_consolidations=None):
    if num_consolidations is None:
        num_consolidations = rng.randint(0, spec.MAX_CONSOLIDATION_REQUESTS_PER_PAYLOAD)

    current_epoch = spec.get_current_epoch(state)
    active_validator_indices = spec.get_active_validator_indices(state, current_epoch)

    consolidation_requests = []
    for _ in range(num_consolidations):
        source_address = rng.getrandbits(160).to_bytes(20, "big")
        source_index = rng.choice(active_validator_indices)
        target_index = rng.choice(active_validator_indices)
        source_validator = state.validators[source_index]
        target_validator = state.validators[target_index]
        consolidation_requests.append(
            spec.ConsolidationRequest(
                source_address=source_address,
                source_pubkey=source_validator.pubkey,
                target_pubkey=target_validator.pubkey,
            )
        )

    return consolidation_requests
