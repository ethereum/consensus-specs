from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_configured_state_test,
    spec_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import PQ
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    advance_past_shard_committee_period,
    move_outside_attesting_set,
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


def get_heze_requests_root(spec, requests):
    """
    The root of ``requests`` as the Heze ``ExecutionRequests`` that the bid of a
    parent from before the fork commits to.
    """
    return spec.hash_tree_root(
        spec.heze.ExecutionRequests(
            deposits=requests.deposits,
            withdrawals=requests.withdrawals,
            consolidations=requests.consolidations,
            builder_deposits=requests.builder_deposits,
            builder_exits=requests.builder_exits,
            validator_pq_registrations=requests.validator_pq_registrations,
            builder_pq_registrations=requests.builder_pq_registrations,
        )
    )


def prepare_new_validator_deposit_requests(spec, state):
    return spec.DepositRequests(
        data=[
            prepare_deposit_request(
                spec, len(state.validators), spec.MIN_ACTIVATION_BALANCE, signed=True
            )
        ]
    )


def prepare_validator_pq_registration_requests(spec, state, validator_index):
    state.validators[validator_index].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    )
    return spec.ValidatorPQRegistrationRequests(
        data=[
            spec.ValidatorPQRegistrationRequest(
                source_address=ADDRESS,
                validator_pubkey=state.validators[validator_index].pubkey,
                pq_data=b"\x33" * 72,
            )
        ]
    )


@with_phases([PQ])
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


@with_phases([PQ])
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
    pre_registrations = list(state.validator_pq_registrations)

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert list(state.validator_pq_registrations) == pre_registrations
    assert spec.get_validator_xmss_pubkey(state, validator_index) == xmss_pubkeys[validator_index]


@with_phases([PQ])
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
                    validator_pubkey=state.validators[validator_index].pubkey,
                    pq_data=pq_data,
                )
            ]
        )
    )

    pre_registrations = list(state.validator_pq_registrations)
    pre_eligibility = state.validators[validator_index].activation_eligibility_epoch

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert list(state.validator_pq_registrations) == pre_registrations
    assert spec.get_validator_xmss_pubkey(state, validator_index) == spec.XMSSPubkey()
    assert state.validators[validator_index].activation_eligibility_epoch == pre_eligibility


@with_phases([PQ])
@spec_state_test
def test_parent_payload_builder_pq_registration_ignored(spec, state):
    builder_index = 0
    builder = state.builders[builder_index]
    requests = spec.ExecutionRequests(
        builder_pq_registrations=spec.BuilderPQRegistrationRequests(
            data=[
                spec.BuilderPQRegistrationRequest(
                    source_address=builder.execution_address,
                    builder_pubkey=builder.pubkey,
                    pq_data=b"\x33" * 36,
                )
            ]
        )
    )
    pre_registrations = list(state.builder_pq_registrations)
    pre_pubkey = spec.get_builder_xmss_pubkey(state, builder_index)

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert list(state.builder_pq_registrations) == pre_registrations
    assert spec.get_builder_xmss_pubkey(state, builder_index) == pre_pubkey


@with_phases([PQ])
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


@with_phases([PQ])
@spec_state_test
def test_max_voluntary_exit_requests(spec, state):
    requests = spec.ExecutionRequests(
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest()] * spec.MAX_VOLUNTARY_EXIT_REQUESTS_PER_PAYLOAD
        ),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)


@with_phases([PQ])
@spec_state_test
def test_parent_payload_validator_preregistration_request(spec, state):
    key_index = len(state.validators)
    request = spec.ValidatorPreregistrationRequest(
        pubkey=xmss_pubkeys[key_index],
        withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
        vrf_root=b"\x44" * 36,
    )
    requests = spec.ExecutionRequests(
        validator_preregistrations=spec.ValidatorPreregistrationRequests(data=[request]),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)

    assert spec.get_validator_preregistration(state, request.pubkey) is not None


@with_phases([PQ])
@spec_state_test
def test_parent_payload_deposit_before_preregistration(spec, state):
    """
    A deposit and a preregistration for the same new key in one payload, with
    different withdrawal credentials. Deposits are processed first, so the
    deposit is queued and the preregistration, whose key it now names, is
    ignored.
    """
    key_index = len(state.validators)
    deposit = spec.DepositRequest(
        pubkey=spec.XMSS_DEPOSIT_PREFIX + xmss_pubkeys[key_index],
        withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x33" * 20,
        amount=spec.MIN_ACTIVATION_BALANCE,
        signature=get_vrf_root(key_index) + b"\x00" * 60,
        index=0,
    )
    preregistration = spec.ValidatorPreregistrationRequest(
        pubkey=xmss_pubkeys[key_index],
        withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
        vrf_root=get_vrf_root(key_index),
    )
    requests = spec.ExecutionRequests(
        deposits=spec.DepositRequests(data=[deposit]),
        validator_preregistrations=spec.ValidatorPreregistrationRequests(data=[preregistration]),
    )

    yield from run_parent_execution_payload_processing(spec, state, requests)

    pending = state.pending_deposits[-1]
    assert pending.pubkey == deposit.pubkey
    assert pending.withdrawal_credentials == deposit.withdrawal_credentials
    assert spec.get_validator_preregistration(state, preregistration.pubkey) is None


@with_phases([PQ])
@spec_state_test
def test_invalid_post_fork_parent_committed_as_heze_type(spec, state):
    """
    The bid of a parent from after the fork commits to the PQ
    ``ExecutionRequests``, so the root of the Heze type does not match.
    """
    requests = spec.ExecutionRequests(
        withdrawals=spec.WithdrawalRequests(
            data=[
                spec.WithdrawalRequest(
                    source_address=ADDRESS,
                    validator_pubkey=state.validators[0].pubkey,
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


@with_phases([PQ])
@spec_configured_state_test({"PQ_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_pre_fork_parent_committed_as_heze_type(spec, state):
    """
    The bid of a full parent from before the fork commits to the Heze
    ``ExecutionRequests``. The parent's deposit requests are processed, but
    its registration requests are not: the keys are those of the upgraded
    state.
    """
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
    assert spec.get_validator_xmss_pubkey(state, validator_index) != b"\x33" * 36


@with_phases([PQ])
@spec_configured_state_test({"PQ_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_invalid_pre_fork_parent_committed_as_pq_type(spec, state):
    """
    The PQ root of a pre-fork parent's requests does not match its bid.
    """
    requests = spec.ExecutionRequests(deposits=prepare_new_validator_deposit_requests(spec, state))

    yield from run_parent_execution_payload_processing(spec, state, requests, valid=False)


@with_phases([PQ])
@spec_configured_state_test({"PQ_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_invalid_pre_fork_parent_voluntary_exit_request(spec, state):
    """
    A parent from before the fork cannot have voluntary exit requests, which
    the Heze type its bid commits to does not hold.
    """
    requests = spec.ExecutionRequests(
        voluntary_exits=spec.VoluntaryExitRequests(
            data=[spec.VoluntaryExitRequest(pubkey=xmss_pubkeys[0])]
        ),
    )

    yield from run_parent_execution_payload_processing(
        spec, state, requests, requests_root=get_heze_requests_root(spec, requests), valid=False
    )


@with_phases([PQ])
@spec_configured_state_test({"PQ_FORK_EPOCH": 1}, activate_at_genesis=True)
def test_invalid_pre_fork_parent_validator_preregistration_request(spec, state):
    """
    A parent from before the fork cannot have validator preregistration
    requests, which the Heze type its bid commits to does not hold.
    """
    requests = spec.ExecutionRequests(
        validator_preregistrations=spec.ValidatorPreregistrationRequests(
            data=[spec.ValidatorPreregistrationRequest(pubkey=xmss_pubkeys[len(state.validators)])]
        ),
    )

    yield from run_parent_execution_payload_processing(
        spec, state, requests, requests_root=get_heze_requests_root(spec, requests), valid=False
    )
