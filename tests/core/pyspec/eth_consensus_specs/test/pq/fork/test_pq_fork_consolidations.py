from eth_consensus_specs.test.context import spec_test, with_phases, with_state
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.fork import PQ_FORK_TEST_META_TAGS
from eth_consensus_specs.test.helpers.pq.registrations import get_registration_pq_data
from eth_consensus_specs.test.helpers.pq.upgrade import upgrade_to_pq
from eth_consensus_specs.test.utils import with_meta_tags

ADDRESS = b"\x22" * 20
ETH = 10**9


def prepare(spec, state, registered):
    """
    Give every validator compounding credentials and register those in
    ``registered`` for themselves.
    """
    for validator in state.validators:
        validator.withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )
    for index in registered:
        register(spec, state, index)


def register(spec, state, index, target=None, sweep_threshold=0):
    if target is None:
        target = index
        pq_data = get_registration_pq_data(xmss_pubkeys[index], get_vrf_root(index))
    else:
        pq_data = spec.Bytes80()
    state.validator_pq_registrations.append(
        spec.ValidatorPQRegistration(
            validator_index=index,
            pq_data=pq_data,
            target_index=target,
            sweep_threshold=sweep_threshold,
            slot=0,
        )
    )


def set_threshold(state, index, eth):
    next(
        r for r in state.validator_pq_registrations if r.validator_index == index
    ).sweep_threshold = eth


def set_balance(state, index, balance, effective_balance=None):
    state.balances[index] = balance
    if effective_balance is None:
        effective_balance = balance - balance % ETH
    state.validators[index].effective_balance = effective_balance


def queue(spec, state, source, target, exit_epoch):
    validator = state.validators[source]
    validator.exit_epoch = exit_epoch
    validator.withdrawable_epoch = exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    state.pending_consolidations.append(
        spec.PendingConsolidation(source_index=source, target_index=target)
    )


def run_upgrade(post_spec, state):
    yield "pre", state
    post_state = upgrade_to_pq(post_spec, state.copy())
    yield "post", post_state
    return post_state


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
@with_meta_tags(PQ_FORK_TEST_META_TAGS)
def test_fork_consolidations_fill_fixed_threshold(spec, phases, state):
    """
    Registered and pending consolidations fill their target up to its sweep
    threshold, fixed before any of them, and leave the rest on the source.
    """
    state.slot = 2 * spec.SLOTS_PER_EPOCH
    epoch = spec.get_current_epoch(state)
    post_spec = phases[PQ]
    delay = post_spec.config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    late = epoch + delay + 10
    sources = [1, 2, 4, 6, 8, 10, 12, 14, 16, 17, 19, 21, 23, 24]
    prepare(spec, state, [i for i in range(len(state.validators)) if i not in sources])
    # 1 and 2 into 0, at 96 ETH: 1 moves all, 2 fills the rest and keeps 16 ETH
    set_threshold(state, 0, 96)
    set_balance(state, 0, 32 * ETH)
    set_balance(state, 1, 40 * ETH)
    set_balance(state, 2, 40 * ETH)
    register(spec, state, 1, target=0)
    register(spec, state, 2, target=0)
    # 4 into 3, whose balance already reaches its 64 ETH threshold
    set_threshold(state, 3, 64)
    set_balance(state, 3, 64 * ETH + ETH // 2, 64 * ETH)
    set_balance(state, 4, 32 * ETH)
    register(spec, state, 4, target=3)
    # 6 into 5: room is measured against the balance, 31.5 ETH
    set_threshold(state, 5, 64)
    set_balance(state, 5, 32 * ETH + ETH // 2, 32 * ETH)
    set_balance(state, 6, 40 * ETH)
    register(spec, state, 6, target=5)
    # 12 into 11, registered at 33 ETH below its 40 ETH effective balance: the
    # threshold is 40 ETH, and the target's effective balance does not fall
    set_threshold(state, 11, 33)
    set_balance(state, 11, 40 * ETH - ETH // 10, 40 * ETH)
    set_balance(state, 12, ETH // 20, 0)
    register(spec, state, 12, target=11)
    # 14 into 13 has not activated
    set_balance(state, 14, 32 * ETH)
    state.validators[14].activation_epoch = spec.FAR_FUTURE_EPOCH
    register(spec, state, 14, target=13)
    # 19 into 18 activates at the upgrade epoch and merges; 21 into 20 a
    # epoch later and does not
    for source, target, activation_epoch in ((19, 18, epoch), (21, 20, epoch + 1)):
        set_balance(state, source, 32 * ETH)
        state.validators[source].activation_epoch = activation_epoch
        register(spec, state, source, target=target)
    # 23 into 22 fills it to the 8192 ETH maximum and keeps 1 ETH
    set_threshold(state, 22, 8192)
    set_balance(state, 22, 8161 * ETH)
    set_balance(state, 23, 32 * ETH)
    register(spec, state, 23, target=22)
    # Pending: 8 into 7 at 48 ETH keeps 16 ETH; 10 into 9 moves all; 16 into 15,
    # full at 32 ETH, stays queued; slashed 17 into 9 stays queued
    set_threshold(state, 7, 48)
    set_balance(state, 7, 32 * ETH)
    set_balance(state, 15, 32 * ETH)
    set_threshold(state, 15, 32)
    for source, target in ((8, 7), (10, 9), (16, 15), (17, 9)):
        set_balance(state, source, 32 * ETH)
        queue(spec, state, source, target, late)
    state.validators[17].slashed = True
    # 24 into 9 had already exited before the upgrade and keeps its exit epoch
    set_balance(state, 24, 32 * ETH)
    queue(spec, state, 24, 9, epoch - 1)
    total = sum(state.balances)

    post_state = yield from run_upgrade(post_spec, state)

    assert sum(post_state.balances) == total
    validators = post_state.validators
    # (index, balance, effective balance, sweep threshold); targets
    for index, balance, effective_balance, threshold in [
        (0, 96 * ETH, 96 * ETH, 96 * ETH),
        (3, 64 * ETH + ETH // 2, 64 * ETH, 64 * ETH),
        (5, 64 * ETH, 64 * ETH, 64 * ETH),
        (7, 48 * ETH, 48 * ETH, 48 * ETH),
        (9, 96 * ETH, 96 * ETH, post_spec.MAX_EFFECTIVE_BALANCE_ELECTRA),
        (11, 40 * ETH - ETH // 20, 40 * ETH, 40 * ETH),
        (13, 32 * ETH, 32 * ETH, post_spec.MAX_EFFECTIVE_BALANCE_ELECTRA),
        (15, 32 * ETH, 32 * ETH, 32 * ETH),
        (18, 64 * ETH, 64 * ETH, post_spec.MAX_EFFECTIVE_BALANCE_ELECTRA),
        (20, 32 * ETH, 32 * ETH, post_spec.MAX_EFFECTIVE_BALANCE_ELECTRA),
        (22, 8192 * ETH, 8192 * ETH, 8192 * ETH),
    ]:
        assert post_state.balances[index] == balance
        assert validators[index].effective_balance == effective_balance
        assert validators[index].sweep_threshold == threshold
        assert validators[index].exit_epoch == post_spec.FAR_FUTURE_EPOCH
    # (index, balance, effective balance, withdrawable epoch); sources
    for index, balance, effective_balance, withdrawable_epoch in [
        (1, 0, 0, epoch),
        (2, 16 * ETH, 16 * ETH, epoch + delay),
        (4, 32 * ETH, 32 * ETH, epoch + delay),
        (6, 8 * ETH + ETH // 2, 8 * ETH, epoch + delay),
        (12, 0, 0, epoch),
        (14, 32 * ETH, 32 * ETH, epoch + delay),
        (8, 16 * ETH, 16 * ETH, epoch + delay),
        (10, 0, 0, epoch),
        (19, 0, 0, epoch),
        (21, 32 * ETH, 32 * ETH, epoch + delay),
        (23, ETH, ETH, epoch + delay),
        (24, 0, 0, epoch),
    ]:
        assert post_state.balances[index] == balance
        assert validators[index].effective_balance == effective_balance
        assert validators[index].exit_epoch <= epoch
        assert validators[index].withdrawable_epoch == withdrawable_epoch
    assert validators[24].exit_epoch == epoch - 1
    # Applied pending consolidations leave the queue; the others stay
    assert [
        (int(p.source_index), int(p.target_index)) for p in post_state.pending_consolidations
    ] == [
        (16, 15),
        (17, 9),
    ]
