from eth_consensus_specs.test.context import (
    expect_assertion_error,
    spec_state_test,
    spec_test,
    with_eip8148_and_later,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import EIP8148, HEZE
from eth_consensus_specs.test.helpers.state import next_epoch

PARENT_BLOCK_HASH = b"\x42" * 32


def _withdrawal_request(spec):
    return spec.WithdrawalRequest(
        source_address=spec.ExecutionAddress(b"\x11" * 20),
        validator_pubkey=spec.BLSPubkey(b"\x22" * 48),
        amount=spec.Gwei(1_000_000_000),
    )


def _sweep_threshold_request(spec, state, index=0):
    return spec.SetSweepThresholdRequest(
        source_address=spec.ExecutionAddress(b"\x11" * 20),
        validator_pubkey=state.validators[index].pubkey,
        threshold=spec.Gwei(64_000_000_000),
    )


def _commit_parent_requests(spec, state, requests):
    bid = state.latest_execution_payload_bid
    bid.block_hash = spec.Hash32(PARENT_BLOCK_HASH)
    bid.execution_requests_root = spec.hash_tree_root(requests)


def _block_on_full_parent(spec, state, requests):
    block = spec.BeaconBlock(slot=state.slot)
    bid = block.body.signed_execution_payload_bid.message
    bid.parent_block_hash = state.latest_execution_payload_bid.block_hash
    block.body.parent_execution_requests = requests
    return block


def _upgrade_with_pre_fork_parent(spec, post_spec, state, requests):
    next_epoch(spec, state)
    _commit_parent_requests(spec, state, requests)
    post = post_spec.upgrade_to_eip8148(state)
    assert post_spec.compute_epoch_at_slot(post.latest_execution_payload_bid.slot) < post.fork.epoch
    return post


@with_phases(phases=[HEZE], other_phases=[EIP8148])
@spec_test
@with_state
def test_process_parent_execution_payload__pre_fork_parent_empty_requests(spec, phases, state):
    post_spec = phases[EIP8148]
    post = _upgrade_with_pre_fork_parent(spec, post_spec, state, spec.ExecutionRequests())
    requests = post_spec.ExecutionRequests()
    assert (
        post_spec.hash_tree_root(requests)
        != post.latest_execution_payload_bid.execution_requests_root
    )

    post_spec.process_parent_execution_payload(
        post, _block_on_full_parent(post_spec, post, requests)
    )

    assert post.latest_block_hash == PARENT_BLOCK_HASH


@with_phases(phases=[HEZE], other_phases=[EIP8148])
@spec_test
@with_state
def test_process_parent_execution_payload__pre_fork_parent_with_requests(spec, phases, state):
    post_spec = phases[EIP8148]
    pre_requests = spec.ExecutionRequests(
        withdrawals=spec.WithdrawalRequests.of(_withdrawal_request(spec))
    )
    post = _upgrade_with_pre_fork_parent(spec, post_spec, state, pre_requests)
    requests = post_spec.ExecutionRequests(
        withdrawals=post_spec.WithdrawalRequests.of(_withdrawal_request(post_spec))
    )

    post_spec.process_parent_execution_payload(
        post, _block_on_full_parent(post_spec, post, requests)
    )

    assert post.latest_block_hash == PARENT_BLOCK_HASH


@with_phases(phases=[HEZE], other_phases=[EIP8148])
@spec_test
@with_state
def test_process_parent_execution_payload__pre_fork_parent_pq_registrations(spec, phases, state):
    post_spec = phases[EIP8148]
    pre_requests = spec.ExecutionRequests(
        validator_pq_registrations=spec.ValidatorPQRegistrationRequests.of(
            spec.ValidatorPQRegistrationRequest()
        ),
        builder_pq_registrations=spec.BuilderPQRegistrationRequests.of(
            spec.BuilderPQRegistrationRequest()
        ),
    )
    post = _upgrade_with_pre_fork_parent(spec, post_spec, state, pre_requests)
    requests = post_spec.ExecutionRequests(
        validator_pq_registrations=post_spec.ValidatorPQRegistrationRequests.of(
            post_spec.ValidatorPQRegistrationRequest()
        ),
        builder_pq_registrations=post_spec.BuilderPQRegistrationRequests.of(
            post_spec.BuilderPQRegistrationRequest()
        ),
    )

    post_spec.process_parent_execution_payload(
        post, _block_on_full_parent(post_spec, post, requests)
    )

    assert post.latest_block_hash == PARENT_BLOCK_HASH


@with_phases(phases=[HEZE], other_phases=[EIP8148])
@spec_test
@with_state
def test_process_parent_execution_payload__pre_fork_parent_wrong_requests(spec, phases, state):
    post_spec = phases[EIP8148]
    post = _upgrade_with_pre_fork_parent(spec, post_spec, state, spec.ExecutionRequests())
    requests = post_spec.ExecutionRequests(
        withdrawals=post_spec.WithdrawalRequests.of(_withdrawal_request(post_spec))
    )
    block = _block_on_full_parent(post_spec, post, requests)

    expect_assertion_error(lambda: post_spec.process_parent_execution_payload(post, block))


@with_phases(phases=[HEZE], other_phases=[EIP8148])
@spec_test
@with_state
def test_process_parent_execution_payload__pre_fork_parent_sweep_thresholds(spec, phases, state):
    post_spec = phases[EIP8148]
    post = _upgrade_with_pre_fork_parent(spec, post_spec, state, spec.ExecutionRequests())
    requests = post_spec.ExecutionRequests(
        sweep_thresholds=post_spec.SweepThresholdRequests.of(
            _sweep_threshold_request(post_spec, post)
        )
    )
    block = _block_on_full_parent(post_spec, post, requests)

    expect_assertion_error(lambda: post_spec.process_parent_execution_payload(post, block))


@with_eip8148_and_later
@spec_state_test
def test_process_parent_execution_payload__post_fork_parent(spec, state):
    requests = spec.ExecutionRequests(
        sweep_thresholds=spec.SweepThresholdRequests.of(_sweep_threshold_request(spec, state))
    )
    _commit_parent_requests(spec, state, requests)

    spec.process_parent_execution_payload(state, _block_on_full_parent(spec, state, requests))

    assert state.latest_block_hash == PARENT_BLOCK_HASH


@with_eip8148_and_later
@spec_state_test
def test_process_parent_execution_payload__post_fork_parent_pre_fork_root(spec, state):
    requests = spec.ExecutionRequests()
    _commit_parent_requests(spec, state, requests)
    state.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(
        spec.heze.ExecutionRequests()
    )
    block = _block_on_full_parent(spec, state, requests)

    expect_assertion_error(lambda: spec.process_parent_execution_payload(state, block))
