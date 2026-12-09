from eth_consensus_specs.test.context import (
    _with_config_overrides_emit,
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.fork import (
    PQ_FORK_TEST_META_TAGS,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.utils import with_meta_tags

CAP = 32
ADDRESS = b"\x22" * 20
ETH = 10**9


def set_compounding_credentials(spec, state):
    for validator in state.validators:
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )


def set_balance(state, index, eth):
    state.validators[index].effective_balance = eth * ETH
    state.balances[index] = eth * ETH


def register_shared_key(spec, state, index, key_index):
    """
    Register for ``index`` the XMSS public key of ``key_index``, with its own
    VRF root.
    """
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=index,
            pq_data=xmss_pubkeys[key_index] + get_vrf_root(index),
        )
    )


def run_upgrade(post_spec, state):
    yield "pre", state
    post_state = post_spec.upgrade_to_pq(state.copy())
    yield "post", post_state
    return post_state


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@_with_config_overrides_emit({"MAX_ACTIVE_VALIDATORS": CAP}, emitted_fork=PQ)
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merges_validators_sharing_a_key(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 3, 1000)
    set_balance(state, 5, 1500)
    set_balance(state, 9, 700)
    # Not merged, at the old cap
    set_balance(state, 10, 2048)
    # A consolidation into 5 and a partial withdrawal from 9 are queued
    spec.initiate_validator_consolidation(state, 40, 5)
    state.pending_partial_withdrawals.append(
        spec.PendingPartialWithdrawal(validator_index=9, amount=10 * ETH, withdrawable_epoch=7)
    )
    register_xmss_pubkeys(
        spec, state, [i for i in range(len(state.validators)) if i not in (5, 9, 40)]
    )
    register_shared_key(spec, state, 5, 3)
    register_shared_key(spec, state, 9, 3)
    total_balance = sum(state.balances)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    assert sum(post_state.balances) == total_balance
    # 3 takes the balances of 5 and 9, above the old cap, and attests
    assert post_state.balances[3] == 3200 * ETH
    assert post_state.validators[3].effective_balance == 3200 * ETH
    assert post_spec.get_max_effective_balance(post_state.validators[3]) == 8192 * ETH
    # The cap is stored in bytes 1 and 2 of the credentials, the address kept
    credentials = post_state.validators[3].withdrawal_credentials
    assert credentials[1:3] == (8192).to_bytes(2, "little")
    assert credentials[12:] == ADDRESS
    assert 3 in post_spec.get_attester_indices(post_state)
    assert post_spec.get_effective_balance_cap(post_state, 3) == 8192 * ETH
    assert post_spec.get_validator_xmss_pubkey(post_state, 3) == xmss_pubkeys[3]
    assert post_spec.get_validator_vrf_root(post_state, 3) == get_vrf_root(3)
    # 5 and 9 are exited with nothing, hold no key, and never propose
    for index in (5, 9):
        validator = post_state.validators[index]
        assert post_state.balances[index] == 0
        assert validator.effective_balance == 0
        assert validator.exit_epoch == validator.withdrawable_epoch == epoch
        assert post_spec.get_validator_xmss_pubkey(post_state, index) == post_spec.XMSSPubkey()
        assert index not in post_spec.get_attester_indices(post_state)
        assert not post_spec.is_reserve_validator(post_state, index, epoch)
        assert index not in post_state.proposer_lookahead
    pubkeys = [registration.pq_data[:32] for registration in post_state.validator_pq_registrations]
    assert pubkeys.count(xmss_pubkeys[3]) == 1
    # The queued consolidation and withdrawal now name 3
    assert post_state.pending_consolidations[0].source_index == 40
    assert post_state.pending_consolidations[0].target_index == 3
    assert post_state.pending_partial_withdrawals[0].validator_index == 3
    # A validator that was not merged keeps the old cap, and so its sweep
    assert post_spec.get_max_effective_balance(post_state.validators[10]) == 2048 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_above_cap(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 0, 6000)
    set_balance(state, 1, 6000)
    register_xmss_pubkeys(spec, state, range(2, len(state.validators)))
    register_shared_key(spec, state, 1, 0)
    register_shared_key(spec, state, 0, 0)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    # The lowest index is the target, whatever the order of the registrations,
    # and the balance above the cap stays on it for the sweep
    assert post_state.balances[0] == 12000 * ETH
    assert post_state.validators[0].effective_balance == 8192 * ETH
    assert post_state.balances[1] == 0


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_target_is_active(spec, phases, state):
    set_compounding_credentials(spec, state)
    # 2 is waiting for activation, 7 is active
    state.validators[2].activation_epoch = spec.FAR_FUTURE_EPOCH
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 7])
    register_shared_key(spec, state, 7, 2)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    epoch = post_state.fork.epoch
    assert post_state.balances[7] == 64 * ETH
    assert post_state.validators[7].effective_balance == 64 * ETH
    # Not above the default cap, so its credentials are unchanged
    assert (
        post_state.validators[7].withdrawal_credentials
        == state.validators[7].withdrawal_credentials
    )
    assert 7 in post_spec.get_attester_indices(post_state)
    assert post_spec.get_validator_xmss_pubkey(post_state, 7) == xmss_pubkeys[2]
    assert post_spec.get_validator_vrf_root(post_state, 7) == get_vrf_root(7)
    assert post_state.balances[2] == 0
    assert post_state.validators[2].exit_epoch == epoch
    assert post_spec.get_validator_xmss_pubkey(post_state, 2) == post_spec.XMSSPubkey()


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_merge_to_exactly_electra_cap(spec, phases, state):
    set_compounding_credentials(spec, state)
    set_balance(state, 0, 1024)
    set_balance(state, 1, 1024)
    register_xmss_pubkeys(spec, state, range(2, len(state.validators)))
    register_shared_key(spec, state, 0, 0)
    register_shared_key(spec, state, 1, 0)

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    target = post_state.validators[0]
    assert target.effective_balance == 2048 * ETH
    # Not above the default cap, so the credentials are not rewritten
    assert target.withdrawal_credentials == state.validators[0].withdrawal_credentials
    assert post_spec.get_max_effective_balance(target) == 2048 * ETH


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_deposit_to_merged_validator(spec, phases, state):
    set_compounding_credentials(spec, state)
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != 5])
    register_shared_key(spec, state, 5, 3)
    amount = 10 * ETH
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=state.validators[5].pubkey,
            withdrawal_credentials=state.validators[5].withdrawal_credentials,
            amount=amount,
            slot=spec.GENESIS_SLOT,
        )
    )

    post_spec = phases[PQ]
    post_state = yield from run_upgrade(post_spec, state)

    target_balance = post_state.balances[3]
    post_spec.process_pending_deposits(post_state)

    # The deposit tops up the merged validator, not the target, and the sweep
    # can withdraw it at once
    assert post_state.balances[5] == amount
    assert post_state.balances[3] == target_balance
    assert post_spec.is_fully_withdrawable_validator(
        post_state.validators[5], post_state.balances[5], post_spec.get_current_epoch(post_state)
    )
