from eth_consensus_specs.test.context import (
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.fork import (
    PQ_FORK_TEST_META_TAGS,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.pq.registrations import (
    get_registration_pq_data,
)
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.utils import with_meta_tags

ADDRESS = b"\x22" * 20
ETH = 10**9
FINALIZED_EPOCH = 2


def finalize_at(spec, state, epoch):
    """
    Advance ``state`` two epochs past ``epoch`` and mark ``epoch`` finalized.
    """
    for _ in range(epoch + 2):
        next_epoch(spec, state)
    state.finalized_checkpoint = spec.Checkpoint(
        epoch=epoch, root=spec.get_block_root(state, epoch)
    )
    return spec.compute_start_slot_at_epoch(epoch)


def register(spec, state, index, slot, key_index=None):
    """
    Register for ``index`` the XMSS key of ``key_index`` at ``slot``.
    """
    if key_index is None:
        key_index = index
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=index,
            pq_data=get_registration_pq_data(xmss_pubkeys[key_index], get_vrf_root(key_index)),
            slot=slot,
        )
    )


def register_consolidation(spec, state, source, target, slot):
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=source,
            pq_data=spec.PQ_CONSOLIDATION_PREFIX + state.validators[target].pubkey,
            slot=slot,
        )
    )


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_drops_unfinalized_registrations(spec, phases, state):
    finalized_slot = finalize_at(spec, state, FINALIZED_EPOCH)
    for index in range(len(state.validators)):
        if index == 1:
            # At the finalized slot itself: finalized
            register(spec, state, index, finalized_slot)
        elif index == 2:
            # One slot later: not finalized
            register(spec, state, index, finalized_slot + 1)
        else:
            register(spec, state, index, finalized_slot - 1)

    post_spec = phases[PQ]
    post_state = yield from run_fork_test(post_spec, state)

    epoch = post_state.fork.epoch
    assert post_state.validators[1].pubkey == xmss_pubkeys[1]
    assert post_state.validators[1].exit_epoch == spec.FAR_FUTURE_EPOCH
    validator = post_state.validators[2]
    assert validator.pubkey == post_spec.compute_legacy_xmss_pubkey(state.validators[2].pubkey)
    assert validator.exit_epoch == epoch


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_unfinalized_consolidation_not_merged(spec, phases, state):
    for validator in state.validators:
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    finalized_slot = finalize_at(spec, state, FINALIZED_EPOCH)
    sources = (5, 7)
    late_target = 6
    for index in range(len(state.validators)):
        if index in sources:
            continue
        if index == late_target:
            register(spec, state, index, finalized_slot + 1)
        else:
            register(spec, state, index, finalized_slot)
    # 5's entry names a finalized target but is not finalized itself
    register_consolidation(spec, state, 5, 3, finalized_slot + 1)
    # 7's entry is finalized, but its target's registration is not
    register_consolidation(spec, state, 7, late_target, finalized_slot)
    balances = state.balances.copy()

    post_spec = phases[PQ]
    yield "pre", state
    post_state = post_spec.upgrade_to_pq(state.copy())
    yield "post", post_state

    epoch = post_state.fork.epoch
    # Nothing is merged: every balance stays where it was
    assert post_state.balances == balances
    assert post_state.validators[3].pubkey == xmss_pubkeys[3]
    assert post_state.validators[3].exit_epoch == spec.FAR_FUTURE_EPOCH
    # Both sources and the late target are unregistered and exited
    for index in (5, 6, 7):
        validator = post_state.validators[index]
        assert validator.pubkey == post_spec.compute_legacy_xmss_pubkey(
            state.validators[index].pubkey
        )
        assert validator.exit_epoch == epoch


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_branches_agreeing_on_finality_share_keys(spec, phases, state):
    """
    Two branches that split after the finalized checkpoint and register
    different keys, or change a key, before the upgrade give every index the
    same key after it.
    """
    finalized_slot = finalize_at(spec, state, FINALIZED_EPOCH)
    count = len(state.validators)
    for index in range(count):
        if index != 4:
            register(spec, state, index, finalized_slot)

    branch_a = state.copy()
    branch_b = state.copy()
    # 4 registers a different key on each branch
    register(spec, branch_a, 4, finalized_slot + 1, key_index=count)
    register(spec, branch_b, 4, finalized_slot + 1, key_index=count + 1)
    # 8 changes its key on one branch only
    for registration in branch_a.validator_pq_registrations:
        if registration.validator_index == 8:
            registration.pq_data = get_registration_pq_data(
                xmss_pubkeys[count + 2], get_vrf_root(count + 2)
            )
            registration.slot = finalized_slot + 2

    post_spec = phases[PQ]
    post_a = post_spec.upgrade_to_pq(branch_a.copy())
    post_b = yield from run_fork_test(post_spec, branch_b)

    keys_a = [validator.pubkey for validator in post_a.validators]
    keys_b = [validator.pubkey for validator in post_b.validators]
    for index in range(count):
        if index != 8:
            assert keys_a[index] == keys_b[index]
    # 4 is unregistered on both branches
    assert keys_a[4] == post_spec.compute_legacy_xmss_pubkey(state.validators[4].pubkey)
    # 8 keeps its finalized key on the branch that did not change it, and is
    # unregistered on the branch that did, so it has one usable key
    assert keys_b[8] == xmss_pubkeys[8]
    assert keys_a[8] == post_spec.compute_legacy_xmss_pubkey(state.validators[8].pubkey)
