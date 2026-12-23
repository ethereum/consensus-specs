from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    advance_past_shard_committee_period,
    move_outside_attesting_set,
)
from eth_consensus_specs.test.helpers.keys import (
    builder_pubkeys,
    get_vrf_root,
    pubkeys,
    xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.withdrawals import set_parent_block_full

ADDRESS = b"\x22" * 20


def run_parent_execution_payload_processing(spec, state, requests, requests_root=None, valid=True):
    """
    Commit ``requests``, or ``requests_root`` if given, to a full parent and
    process ``requests`` through the next block.
    """
    set_parent_block_full(spec, state)
    if requests_root is None:
        requests_root = spec.hash_tree_root(requests)
    state.latest_execution_payload_bid.execution_requests_root = requests_root

    block = build_empty_block_for_next_slot(spec, state)
    block.body.parent_execution_requests = requests
    spec.process_slots(state, block.slot)

    yield "pre", state
    yield "block", block

    if not valid:
        expect_assertion_error(lambda: spec.process_parent_execution_payload(state, block))
        yield "post", None
        return

    spec.process_parent_execution_payload(state, block)
    yield "post", state


def advance_to_last_pre_fork_slot(spec, state):
    """
    Advance to the last slot before the fork, so that the next block is the
    first of the fork and its parent is from before it. The test yields no
    state from before the fork, so each state it yields is of the fork that the
    config schedules at its slot.
    """
    fork_epoch = spec.config.IZAR_FORK_EPOCH
    state.fork = spec.Fork(
        previous_version=spec.config.HEZE_FORK_VERSION,
        current_version=spec.config.IZAR_FORK_VERSION,
        epoch=fork_epoch,
    )
    spec.process_slots(state, spec.compute_start_slot_at_epoch(fork_epoch) - 1)
    assert spec.compute_epoch_at_slot(state.latest_execution_payload_bid.slot) < fork_epoch


def get_heze_requests_root(spec, requests):
    """
    The root of ``requests`` as the Heze ``ExecutionRequests`` that the bid of a
    parent from before the fork commits to.
    """
    return spec.compute_pre_fork_execution_requests_root(requests)


def prepare_new_validator_deposit_requests(spec, state):
    return spec.DepositRequests(
        data=[
            prepare_deposit_request(
                spec, len(state.validators), spec.MIN_ACTIVATION_BALANCE, signed=True
            )
        ]
    )


def prepare_validator_pq_registration_requests(spec, state, validator_index):
    state.validators[validator_index].execution_address = ADDRESS
    return spec.ValidatorPQRegistrationRequests(
        data=[
            spec.ValidatorPQRegistrationRequest(
                source_address=ADDRESS,
                validator_pubkey=pubkeys[validator_index],
                pq_data=b"\x33" * 80,
            )
        ]
    )


@with_izar_and_later
@spec_state_test
def test_parent_payload_deposit_processed(spec, state):
    """
    A deposit request from a payload after the fork is processed: it adds a
    pending deposit.
    """
    deposits = prepare_new_validator_deposit_requests(spec, state)
    requests = spec.ExecutionRequests(deposits=deposits)
    pre_pending_deposits = list(state.pending_deposits)

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert len(state.pending_deposits) == len(pre_pending_deposits) + len(deposits)


@with_izar_and_later
@spec_state_test
def test_parent_payload_registered_validator_keeps_key(spec, state):
    """
    A registration request from a payload after the fork for a validator that
    registered before it is ignored: the validator keeps its key.
    """
    validator_index = 0
    requests = spec.ExecutionRequests(
        validator_pq_registrations=prepare_validator_pq_registration_requests(
            spec, state, validator_index
        )
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.validators[validator_index].pubkey == xmss_pubkeys[validator_index]


@with_izar_and_later
@spec_state_test
def test_parent_payload_late_registration_ignored(spec, state):
    """
    A registration request from a payload after the fork is ignored, even for a
    validator that did not register: registration ends at the upgrade.
    """
    validator_index = 5
    move_outside_attesting_set(spec, state, validator_index, registered=False)
    key_index = len(state.validators)
    pq_data = xmss_pubkeys[key_index] + get_vrf_root(key_index)
    requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
            data=[
                spec.ValidatorPQRegistrationRequest(
                    source_address=ADDRESS,
                    validator_pubkey=pubkeys[validator_index],
                    pq_data=pq_data,
                )
            ]
        )
    )

    pre_pubkey = state.validators[validator_index].pubkey
    pre_eligibility = state.validators[validator_index].activation_eligibility_epoch

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.validators[validator_index].pubkey == pre_pubkey
    assert state.validators[validator_index].activation_eligibility_epoch == pre_eligibility


@with_izar_and_later
@spec_state_test
def test_parent_payload_builder_pq_registration_ignored(spec, state):
    builder_index = 0
    builder = state.builders[builder_index]
    requests = spec.ExecutionRequests(
        builder_pq_registrations=spec.BuilderPQRegistrationRequests(
            data=[
                spec.BuilderPQRegistrationRequest(
                    source_address=builder.execution_address,
                    builder_pubkey=builder_pubkeys[builder_index],
                    pq_data=b"\x33" * 40,
                )
            ]
        )
    )
    pre_pubkey = state.builders[builder_index].pubkey

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.builders[builder_index].pubkey == pre_pubkey


@with_izar_and_later
@spec_state_test
def test_parent_payload_voluntary_exit_request(spec, state):
    advance_past_shard_committee_period(spec, state)
    validator_index = 0
    requests = spec.ExecutionRequests(
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest(pubkey=xmss_pubkeys[validator_index])]
        ),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert state.validators[validator_index].exit_epoch < spec.FAR_FUTURE_EPOCH


@with_izar_and_later
@spec_state_test
def test_max_voluntary_exit_requests(spec, state):
    requests = spec.ExecutionRequests(
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest()] * spec.MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD
        ),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)


@with_izar_and_later
@spec_state_test
def test_invalid_post_fork_parent_committed_as_heze_type(spec, state):
    """
    The bid of a parent from after the fork commits to the Izar
    ``ExecutionRequests``, so the root of the Heze type does not match.
    """
    requests = spec.ExecutionRequests(
        withdrawals=spec.WithdrawalRequests(
            data=[
                spec.WithdrawalRequest(
                    source_address=ADDRESS,
                    validator_pubkey=spec.XMSS_DEPOSIT_PREFIX + state.validators[0].pubkey,
                    amount=spec.FULL_EXIT_REQUEST_AMOUNT,
                )
            ]
        )
    )
    heze_root = get_heze_requests_root(spec, requests)
    assert heze_root != spec.hash_tree_root(requests)

    yield from run_parent_execution_payload_processing(
        spec, state, requests, requests_root=heze_root, valid=False
    )


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_pre_fork_parent_committed_as_heze_type(spec, state):
    """
    The bid of a full parent from before the fork commits to the Heze
    ``ExecutionRequests``. The parent's deposit requests are processed, but
    its registration requests are not: the keys are those of the upgraded
    state.
    """
    advance_to_last_pre_fork_slot(spec, state)
    validator_index = 0
    requests = spec.ExecutionRequests(
        deposits=prepare_new_validator_deposit_requests(spec, state),
        validator_pq_registrations=prepare_validator_pq_registration_requests(
            spec, state, validator_index
        ),
    )
    pre_pending_deposits = len(state.pending_deposits)
    heze_root = get_heze_requests_root(spec, requests)
    assert heze_root != spec.hash_tree_root(requests)

    yield from run_parent_execution_payload_processing(
        spec, state, requests, requests_root=heze_root
    )

    assert len(state.pending_deposits) == pre_pending_deposits + 1
    assert state.validators[validator_index].pubkey != b"\x33" * 40


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_invalid_pre_fork_parent_committed_as_izar_type(spec, state):
    """
    The Izar root of a pre-fork parent's requests does not match its bid.
    """
    advance_to_last_pre_fork_slot(spec, state)
    requests = spec.ExecutionRequests(deposits=prepare_new_validator_deposit_requests(spec, state))

    yield from run_parent_execution_payload_processing(spec, state, requests, valid=False)


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_invalid_pre_fork_parent_voluntary_exit_request(spec, state):
    """
    A parent from before the fork cannot have voluntary exit requests, which
    the Heze type its bid commits to does not hold.
    """
    advance_to_last_pre_fork_slot(spec, state)
    requests = spec.ExecutionRequests(
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest(pubkey=xmss_pubkeys[0])]
        ),
    )

    yield from run_parent_execution_payload_processing(
        spec, state, requests, requests_root=get_heze_requests_root(spec, requests), valid=False
    )


@with_izar_and_later
@spec_configured_state_test({"IZAR_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_invalid_pre_fork_parent_sweep_threshold_request(spec, state):
    """
    A parent from before the fork cannot have sweep threshold requests, which
    the Heze type its bid commits to does not hold.
    """
    advance_to_last_pre_fork_slot(spec, state)
    requests = spec.ExecutionRequests(
        sweep_thresholds=spec.SweepThresholdRequests(
            data=[spec.SetSweepThresholdRequest(validator_pubkey=xmss_pubkeys[0])]
        ),
    )

    yield from run_parent_execution_payload_processing(
        spec, state, requests, requests_root=get_heze_requests_root(spec, requests), valid=False
    )
