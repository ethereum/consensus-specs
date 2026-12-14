"""
Finality-gated PQ registrations at the upgrade, on real Heze chains. Registrations go through ``parent_execution_requests`` (so the
slot stamp comes from block processing), finality comes from attestations, and
branches are built from copies of a shared prefix.

Minimal preset, F = 6 (SLOTS_PER_EPOCH = 8). With full participation the chain
has finalized epoch 4 at the start of F, so the finalized slot is 32. The last
test runs on any preset: it upgrades at epoch 1, with genesis finalized.
"""

from eth_consensus_specs.test.context import (
    never_bls,
    spec_test,
    with_config_overrides,
    with_phases,
    with_presets,
    with_state,
)
from eth_consensus_specs.test.helpers.attestations import state_transition_with_full_block
from eth_consensus_specs.test.helpers.block import build_empty_block_for_next_slot
from eth_consensus_specs.test.helpers.constants import HEZE, MINIMAL, PQ
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys
from eth_consensus_specs.test.helpers.pq.registrations import (
    get_registration_pq_data,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.state import state_transition_and_sign_block
from eth_consensus_specs.test.helpers.withdrawals import set_parent_block_full

F = 6
ADDRESS = b"\x55" * 20


def key_data(k):
    return get_registration_pq_data(xmss_pubkeys[k], get_vrf_root(k))


def prepare(spec, state, late):
    """
    Register every validator at genesis except ``late``, which get execution
    credentials so they can register later through requests.
    """
    others = [i for i in range(len(state.validators)) if i not in late]
    register_xmss_pubkeys(spec, state, others)
    for i in late:
        state.validators[i].withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
        )


def request(spec, state, index, pq_data):
    return spec.ValidatorPQRegistrationRequest(
        source_address=ADDRESS,
        validator_pubkey=state.validators[index].pubkey,
        pq_data=pq_data,
    )


def next_block(spec, state, regs=(), attest=True):
    """
    Apply a block at the next slot. ``regs`` is a list of (index, pq_data)
    sent as the parent payload's requests, so they are processed in this
    block, at its slot.
    """
    block = None
    if regs:
        requests = spec.ExecutionRequests(
            validator_pq_registrations=spec.ValidatorPQRegistrationRequests(
                data=[request(spec, state, i, d) for i, d in regs]
            )
        )
        set_parent_block_full(spec, state)
        state.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(requests)
        block = build_empty_block_for_next_slot(spec, state)
        block.body.parent_execution_requests = requests
    if attest:
        return state_transition_with_full_block(
            spec, state, fill_cur_epoch=True, fill_prev_epoch=True, block=block
        )
    if block is None:
        block = build_empty_block_for_next_slot(spec, state)
    return state_transition_and_sign_block(spec, state, block)


def run_chain(spec, state, until_slot, regs_at=None, attest=True, blocks=None):
    """
    Build blocks up to and including ``until_slot``.
    """
    regs_at = regs_at or {}
    while state.slot < until_slot:
        slot = int(state.slot) + 1
        signed = next_block(spec, state, regs_at.get(slot, ()), attest=attest)
        if blocks is not None:
            blocks.append(signed.copy())
        for i, _ in regs_at.get(slot, ()):
            stamps = [r.slot for r in state.validator_pq_registrations if r.validator_index == i]
            # Every request here is valid, so it is stamped with this block's slot
            assert stamps == [slot], (i, slot, stamps)


def upgrade(spec, post_spec, state):
    pre = state.copy()
    spec.process_slots(pre, spec.compute_start_slot_at_epoch(F))
    finalized = int(pre.finalized_checkpoint.epoch)
    justified = int(pre.current_justified_checkpoint.epoch)
    return post_spec.upgrade_to_pq(pre), finalized, justified


def legacy(post_spec, state, i):
    return post_spec.compute_legacy_xmss_pubkey(state.validators[i].pubkey)


def assert_keyed(post, i, k):
    assert post.validators[i].pubkey == xmss_pubkeys[k], i


def assert_legacy(post_spec, pre, post, i):
    assert post.validators[i].pubkey == legacy(post_spec, pre, i), i
    assert post.validators[i].exit_epoch == F, i


def usable(post_spec, pre, post, i):
    return post.validators[i].pubkey != legacy(post_spec, pre, i)


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="slot arithmetic assumes the minimal preset")
@spec_test
@with_config_overrides({"HEZE_FORK_EPOCH": 0})
@with_state
@never_bls
def test_registration_boundary_on_a_real_chain(spec, phases, state):
    """
    One chain to F. Registrations in blocks at slots 31 and 32 count (32 is the
    finalized checkpoint's slot); 33, 40 and 47 do not.
    """
    post_spec = phases[PQ]
    count = len(state.validators)
    late = {1: 31, 2: 32, 3: 33, 4: 40, 5: 47}
    prepare(spec, state, list(late))
    regs_at = {}
    for i, slot in late.items():
        regs_at.setdefault(slot, []).append((i, key_data(count + i)))
    run_chain(spec, state, spec.compute_start_slot_at_epoch(F) - 1, regs_at)

    post, finalized, justified = upgrade(spec, post_spec, state)
    assert (finalized, justified) == (4, 5)
    assert_keyed(post, 1, count + 1)
    assert_keyed(post, 2, count + 2)
    for i in (3, 4, 5):
        assert_legacy(post_spec, state, post, i)


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="slot arithmetic assumes the minimal preset")
@spec_test
@with_config_overrides({"HEZE_FORK_EPOCH": 0})
@with_state
@never_bls
def test_orphaned_and_competing_registrations(spec, phases, state):
    """
    Branches A and B share the chain to slot 36 and both finalize epoch 4.
    On A only: 1 registers K, 2 overwrites its slot-20 key. On B only: 3
    registers the same K that 1 registered on A. 4 registers K4 on A and K5
    on B. Every index then has the same key on both branches, or a usable
    key on at most one of them.
    """
    post_spec = phases[PQ]
    count = len(state.validators)
    prepare(spec, state, [1, 2, 3, 4])
    run_chain(spec, state, 36, {20: [(2, key_data(count + 2))]})
    a = state.copy()
    b = state.copy()
    run_chain(
        spec,
        a,
        47,
        {
            38: [(1, key_data(count + 10))],
            39: [(2, key_data(count + 12))],
            40: [(4, key_data(count + 14))],
        },
    )
    run_chain(spec, b, 47, {38: [(3, key_data(count + 10))], 40: [(4, key_data(count + 15))]})

    post_a, fin_a, _ = upgrade(spec, post_spec, a)
    post_b, fin_b, _ = upgrade(spec, post_spec, b)
    assert fin_a == fin_b == 4
    for i in (1, 3, 4):
        assert_legacy(post_spec, state, post_a, i)
        assert_legacy(post_spec, state, post_b, i)
    # 2's finalized key survives on B; A's later overwrite exits it there
    assert_legacy(post_spec, state, post_a, 2)
    assert_keyed(post_b, 2, count + 2)
    for i in range(count):
        if usable(post_spec, state, post_a, i) and usable(post_spec, state, post_b, i):
            assert post_a.validators[i].pubkey == post_b.validators[i].pubkey, i


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="slot arithmetic assumes the minimal preset")
@spec_test
@with_config_overrides({"HEZE_FORK_EPOCH": 0})
@with_state
@never_bls
def test_branches_differ_in_finalized_depth(spec, phases, state):
    """
    A and B share the chain to slot 40. A attests through epoch 5 and has
    finalized 4 at F; B has no attestations after the split and has finalized
    only 3. 1 registered at slot 30 and 2 overwrote at slot 30 the key it
    registered at slot 10, both in the shared prefix. A counts both, B counts
    neither: one usable key against the legacy key, never two usable keys.
    """
    post_spec = phases[PQ]
    count = len(state.validators)
    prepare(spec, state, [1, 2])
    run_chain(
        spec,
        state,
        40,
        {10: [(2, key_data(count + 2))], 30: [(1, key_data(count + 1)), (2, key_data(count + 12))]},
    )
    a = state.copy()
    b = state.copy()
    run_chain(spec, a, 47)
    run_chain(spec, b, 47, attest=False)

    post_a, fin_a, _ = upgrade(spec, post_spec, a)
    post_b, fin_b, _ = upgrade(spec, post_spec, b)
    assert (fin_a, fin_b) == (4, 3)
    assert_keyed(post_a, 1, count + 1)
    assert_keyed(post_a, 2, count + 12)
    assert_legacy(post_spec, state, post_b, 1)
    assert_legacy(post_spec, state, post_b, 2)
    for i in range(count):
        if usable(post_spec, state, post_a, i) and usable(post_spec, state, post_b, i):
            assert post_a.validators[i].pubkey == post_b.validators[i].pubkey, i


@with_phases(phases=[HEZE], other_phases=[PQ])
@with_presets([MINIMAL], reason="slot arithmetic assumes the minimal preset")
@spec_test
@with_config_overrides({"HEZE_FORK_EPOCH": 0})
@with_state
@never_bls
def test_checkpoint_synced_nodes_agree(spec, phases, state):
    """
    Node X runs from genesis. Node Y starts from X's state at the epoch-5
    checkpoint (slot 40, whose own finalized epoch is 3) and replays X's
    blocks with full validation. Node Z starts from the last Heze block's
    state and crosses the upgrade as ``get_checkpoint_state`` does. All three
    produce the same upgraded state, so the registration set at F does not
    depend on where a node started.
    """
    post_spec = phases[PQ]
    count = len(state.validators)
    prepare(spec, state, [1, 2, 3])
    regs_at = {30: [(1, key_data(count + 1))], 33: [(2, key_data(count + 2))]}
    run_chain(spec, state, 40, regs_at)
    anchor = state.copy()
    assert int(anchor.finalized_checkpoint.epoch) == 3
    blocks = []
    run_chain(spec, state, 47, {44: [(3, key_data(count + 3))]}, blocks=blocks)

    post_x, fin, _ = upgrade(spec, post_spec, state)
    assert fin == 4
    y = anchor
    for signed in blocks:
        requests = signed.message.body.parent_execution_requests
        if len(requests.validator_pq_registrations) > 0:
            # The same full parent payload X's chain was given
            set_parent_block_full(spec, y)
            y.latest_execution_payload_bid.execution_requests_root = spec.hash_tree_root(requests)
        spec.state_transition(y, signed, validate_result=True)
    post_y, _, _ = upgrade(spec, post_spec, y)
    z = state.copy()
    post_z, _, _ = upgrade(spec, post_spec, z)
    assert post_x.hash_tree_root() == post_y.hash_tree_root() == post_z.hash_tree_root()
    assert_keyed(post_x, 1, count + 1)
    assert_legacy(post_spec, state, post_x, 2)
    assert_legacy(post_spec, state, post_x, 3)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides(
    {
        "ALTAIR_FORK_EPOCH": 0,
        "BELLATRIX_FORK_EPOCH": 0,
        "CAPELLA_FORK_EPOCH": 0,
        "DENEB_FORK_EPOCH": 0,
        "ELECTRA_FORK_EPOCH": 0,
        "FULU_FORK_EPOCH": 0,
        "GLOAS_FORK_EPOCH": 0,
        "HEZE_FORK_EPOCH": 0,
        "PQ_FORK_EPOCH": 1,
    }
)
@with_state
@never_bls
def test_registration_in_block_after_finalized_slot_on_any_preset(spec, phases, state):
    """
    1 registers in the first block, at slot 1, whose parent is the genesis
    block, and the chain upgrades at epoch 1 (``PQ_FORK_EPOCH``, every earlier
    fork at genesis) with only genesis finalized. The registration is stamped
    with its own block's slot, not its parent's or genesis's, so it is not
    finalized and 1 gets the legacy key; the others, registered at genesis,
    keep theirs.
    """
    post_spec = phases[PQ]
    count = len(state.validators)
    prepare(spec, state, [1])
    assert state.latest_block_header.slot == spec.GENESIS_SLOT
    next_block(spec, state, [(1, key_data(count + 1))], attest=False)
    assert [
        (registration.pq_data, registration.slot)
        for registration in state.validator_pq_registrations
        if registration.validator_index == 1
    ] == [(key_data(count + 1), spec.GENESIS_SLOT + 1)]
    fork_epoch = post_spec.config.PQ_FORK_EPOCH
    spec.process_slots(state, spec.compute_start_slot_at_epoch(fork_epoch))
    assert state.finalized_checkpoint.epoch == spec.GENESIS_EPOCH

    post = post_spec.upgrade_to_pq(state.copy())
    assert post.validators[1].pubkey == legacy(post_spec, state, 1)
    assert post.validators[1].exit_epoch == fork_epoch
    for i in (0, 2):
        assert_keyed(post, i, i)
