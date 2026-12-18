"""
Pin which stake total each reader uses across the PQ upgrade, on a chain where
the totals differ. PQ reads four totals:

- all active stake, ``get_total_active_stake``: the base reward,
  ``get_base_reward_per_increment``;
- the current epoch's attesting set, ``get_total_active_balance`` over the
  modified ``get_active_validator_indices``: churn,
  ``get_consolidation_churn_limit`` and ``get_core_entry_churn_limit`` among
  them, and the builder quorum, ``get_builder_payment_quorum_threshold``;
- the previous epoch's attesting set: the flag rewards,
  ``get_flag_index_deltas``;
- the current epoch's core, ``get_total_core_balance``: justification,
  ``process_justification_and_finalization``.

A client that keeps one cached total diverges from the spec only on a chain
where they differ.
"""

from eth_consensus_specs.test.context import (
    config_fork_epoch_overrides,
    ForkMeta,
    get_copy_of_spec,
    never_bls,
    spec_with_config_overrides,
    with_fork_metas,
)
from eth_consensus_specs.test.helpers.attestations import build_attestation_data
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.fork_transition import state_transition_across_slots
from eth_consensus_specs.test.helpers.pq.attestations import (
    get_single_attestations,
    next_epoch_with_attestations,
    state_transition_with_attestations,
)
from eth_consensus_specs.test.helpers.pq.registrations import (
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.pq.upgrade import upgrade_to_pq
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block

ADDRESS = b"\x22" * 20


def set_stake(spec, state, index, eth):
    validator = state.validators[index]
    validator.withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    validator.effective_balance = eth * spec.EFFECTIVE_BALANCE_INCREMENT
    state.balances[index] = eth * spec.EFFECTIVE_BALANCE_INCREMENT


def with_stake_raised(spec, state, indices):
    """
    A copy of ``state`` in which the validators at ``indices`` hold four times
    ``MAX_EFFECTIVE_BALANCE_ELECTRA``. No validator can hold that much, but the
    copy is only read, and the raise is large enough to survive the rounding of
    each reader on both presets.
    """
    raised = state.copy()
    for index in indices:
        raised.validators[index].effective_balance = 4 * spec.MAX_EFFECTIVE_BALANCE_ELECTRA
    return raised


def next_block_with_votes_of(spec, state, participants):
    """
    Apply a block for the next slot that includes the votes of the members of
    ``participants`` in the committees of the current slot.
    """
    data = build_attestation_data(spec, state, state.slot, 0)
    singles = []
    for committee_index in range(
        spec.get_committee_count_per_slot(state, spec.get_current_epoch(state))
    ):
        singles += get_single_attestations(
            spec, state, data, spec.CommitteeIndex(committee_index), participants
        )
    block = build_empty_block_for_next_slot(spec, state)
    block.body.attestations = spec.Attestations(
        data=spec.compute_block_attestations(state, singles, [])
    )
    return state_transition_and_sign_block(spec, state, block)


@with_fork_metas([ForkMeta(pre_fork_name=HEZE, post_fork_name=PQ, fork_epoch=2)])
@never_bls
def test_transition_stake_totals(state, fork_epoch, spec, post_spec, pre_tag, post_tag):
    """
    Half the validators, plus two, hold 2,048 ETH and the others between 1,024
    and 2,016 ETH. The core is half the validators and the orbit a sixteenth,
    so the core, the attesting set and all active stake differ, and the two
    2,048 ETH validators left out of the core wait to enter it on churn. The
    whole attesting set attests in the upgrade epoch F; in F + 1, only enough
    of the core attests for a third of it to be missing from the attesting
    set's total but not from the core's. At the end of F + 1:

    - the base reward moves with stake outside the attesting set;
    - churn and the builder quorum move with the orbit's stake, not with
      stake outside the attesting set;
    - a core validator earns exactly its flag shares of its base reward,
      since all of F's attesting set attested, though F + 1's set holds
      another stake;
    - F + 1 is justified, as its core attesters hold two thirds of the core
      but not of the attesting set.
    """
    count = len(state.validators)
    overrides = {
        **config_fork_epoch_overrides(spec, state),
        "IZAR_FORK_EPOCH": fork_epoch,
        "PQ_FORK_EPOCH": fork_epoch,
        "CORE_SIZE": count // 2,
        "ORBIT_SIZE": count // 16,
    }
    spec, _ = spec_with_config_overrides(get_copy_of_spec(spec), overrides)
    post_spec, config = spec_with_config_overrides(get_copy_of_spec(post_spec), overrides)
    yield "config", "cfg", config

    heavy = count // 2 + 2
    for index in range(count):
        # The lighter stakes spread over 1,024 to 2,016 ETH in 32 ETH steps
        light = 1024 + (index * index % 31) * 32
        set_stake(spec, state, index, 2048 if index < heavy else light)
    register_xmss_pubkeys(spec, state)
    yield "pre", state

    fork_slot = spec.compute_start_slot_at_epoch(fork_epoch)
    blocks = [pre_tag(block) for block in state_transition_across_slots(spec, state, fork_slot - 1)]
    spec.process_slots(state, fork_slot)
    state = upgrade_to_pq(post_spec, state)

    # Epoch F: the whole attesting set attests, each slot in the next one
    new_blocks = next_epoch_with_attestations(
        post_spec, state, fill_cur_epoch=True, fill_prev_epoch=False
    )
    blocks += [post_tag(block) for block in new_blocks]

    # Epoch F + 1: core validators attest, slot by slot, until they hold two
    # thirds of the core; their votes are all included before the epoch ends
    epoch = post_spec.get_current_epoch(state)
    assert epoch == fork_epoch + 1
    core = set(post_spec.get_attesting_set(state, epoch).core)
    core_total_target = post_spec.get_total_core_balance(state)
    participants = set()
    attested = 0
    for slot in range(state.slot, state.slot + post_spec.SLOTS_PER_EPOCH - 1):
        for committee_index in range(post_spec.get_committee_count_per_slot(state, epoch)):
            for index in post_spec.get_beacon_committee(state, slot, committee_index):
                if (
                    index in core
                    and index not in participants
                    and 3 * attested < 2 * core_total_target
                ):
                    participants.add(index)
                    attested += state.validators[index].effective_balance
    while state.slot < post_spec.compute_start_slot_at_epoch(epoch + 1) - 1:
        blocks.append(post_tag(next_block_with_votes_of(post_spec, state, participants)))

    # The last slot of F + 1: the totals differ
    previous_epoch = fork_epoch
    assert not post_spec.is_in_inactivity_leak(state)
    attesting = set(post_spec.get_active_validator_indices(state, epoch))
    previous_attesting = set(post_spec.get_active_validator_indices(state, previous_epoch))
    orbit = list(post_spec.get_attesting_set(state, epoch).orbit)
    outside = set(post_spec.get_attesting_candidates(state, epoch)) - attesting
    assert len(orbit) > 0
    assert len(outside) > 0
    total_core = post_spec.get_total_core_balance(state)
    total_attesting = post_spec.get_total_active_balance(state)
    total_previous = post_spec.get_total_balance(state, previous_attesting)
    total_all = post_spec.get_total_active_stake(state)
    assert total_core < total_attesting < total_all
    assert len({total_core, total_attesting, total_previous, total_all}) == 4

    # The base reward reads all active stake
    raised_outside = with_stake_raised(post_spec, state, outside)
    base_reward_per_increment = post_spec.get_base_reward_per_increment(state)
    assert post_spec.get_base_reward_per_increment(raised_outside) != base_reward_per_increment
    # Churn and the builder quorum read the attesting set
    raised_orbit = with_stake_raised(post_spec, state, orbit)
    for reader in (
        post_spec.get_consolidation_churn_limit,
        post_spec.get_builder_payment_quorum_threshold,
    ):
        assert reader(raised_outside) == reader(state)
        assert reader(raised_orbit) != reader(state)
    # Core entry churn is the exit churn, which mainnet's floor holds here
    for raised in (state, raised_outside, raised_orbit):
        assert post_spec.get_core_entry_churn_limit(raised) == post_spec.get_exit_churn_limit(
            raised
        )

    # Flag rewards: every validator of F's attesting set took every flag
    for flag_index in range(len(post_spec.PARTICIPATION_FLAG_WEIGHTS)):
        assert (
            set(post_spec.get_unslashed_participating_indices(state, flag_index, previous_epoch))
            == previous_attesting
        )
    measured = min(core)
    base_reward = post_spec.get_base_reward(state, measured)
    flag_shares = sum(
        base_reward * weight // post_spec.WEIGHT_DENOMINATOR
        for weight in post_spec.PARTICIPATION_FLAG_WEIGHTS_IZAR
    )

    # Justification: F + 1's core attesters hold two thirds of the core, but
    # not of the attesting set
    current_core_attesters = (
        set(
            post_spec.get_unslashed_participating_indices(
                state, post_spec.TIMELY_TARGET_FLAG_INDEX, epoch
            )
        )
        & core
    )
    attested = post_spec.get_total_balance(state, current_core_attesters)
    assert 3 * attested >= 2 * total_core
    assert 3 * attested < 2 * total_attesting

    # The end of F + 1
    after = state.copy()
    post_spec.process_slots(after, after.slot + 1)
    assert after.balances[measured] - state.balances[measured] == flag_shares
    assert after.current_justified_checkpoint.epoch == epoch
    # The core entrant waits, so the vector carries the entry churn
    assert after.core_entry_balance > 0

    block = state_transition_with_attestations(
        post_spec, state, fill_cur_epoch=True, fill_prev_epoch=False
    )
    blocks.append(post_tag(block))
    assert state.current_justified_checkpoint.epoch == epoch

    yield "blocks", blocks
    yield "post", state
