from eth_consensus_specs.test.context import (
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.izar.fork import (
    IZAR_FORK_TEST_META_TAGS,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.izar.registrations import (
    get_registration_pq_data,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_builder_pubkeys, xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.utils import with_meta_tags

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
            target_index=index,
            slot=slot,
        )
    )


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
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

    post_spec = phases[IZAR]
    post_state = yield from run_fork_test(post_spec, state)

    epoch = post_state.fork.epoch
    assert post_state.validators[1].pubkey == xmss_pubkeys[1]
    assert post_state.validators[1].exit_epoch == spec.FAR_FUTURE_EPOCH
    validator = post_state.validators[2]
    assert validator.pubkey == post_spec.compute_legacy_xmss_pubkey(state.validators[2].pubkey)
    assert validator.exit_epoch == epoch


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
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

    post_spec = phases[IZAR]
    post_a = post_spec.upgrade_to_izar(branch_a.copy())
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


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_keeps_unfinalized_builder_registrations(spec, phases, state):
    """
    A builder takes the XMSS key of its latest registration even if it was
    written after the finalized slot. A builder that has initiated an exit
    gets the key derived from its BLS public key, even though it registered,
    and keeps its withdrawable epoch.
    """
    assert len(state.builders) >= 3
    finalized_slot = finalize_at(spec, state, FINALIZED_EPOCH)
    # Every validator registers at genesis, which is finalized
    register_xmss_pubkeys(spec, state)
    for index in range(len(state.builders)):
        slot = finalized_slot + 1 if index == 2 else finalized_slot - 1
        state.builder_pq_registrations.append(
            spec.BuilderPQRegistration(
                builder_pubkey=state.builders[index].pubkey,
                pq_data=xmss_builder_pubkeys[index],
                slot=slot,
            )
        )
    spec.initiate_builder_exit(state, 1)
    withdrawable_epoch = state.builders[1].withdrawable_epoch
    assert withdrawable_epoch != spec.FAR_FUTURE_EPOCH
    assert state.builders[2].withdrawable_epoch == spec.FAR_FUTURE_EPOCH

    post_spec = phases[IZAR]
    post_state = yield from run_fork_test(post_spec, state)

    assert post_state.builders[2].pubkey == xmss_builder_pubkeys[2]
    assert post_state.builders[2].withdrawable_epoch == spec.FAR_FUTURE_EPOCH
    builder = post_state.builders[1]
    assert builder.pubkey == post_spec.compute_legacy_xmss_pubkey(state.builders[1].pubkey)
    assert builder.withdrawable_epoch == withdrawable_epoch
