from eth_consensus_specs.test.context import spec_test, with_phases, with_state
from eth_consensus_specs.test.helpers.constants import HEZE, IZAR
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.izar.registrations import (
    get_registration_pq_data,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
def test_late_registrations_on_two_branches(spec, phases, state):
    """
    Two branches upgrade with different pending deposits, and the same validator
    then registers a different XMSS public key on each. Neither branch creates a
    validator with a registered key until it finalizes a checkpoint after the
    upgrade, so an index cannot have two such keys unless both branches finalize.
    """
    post_spec = phases[IZAR]
    count = len(state.validators)
    address = b"\x22" * 20
    state.validators[0].withdrawal_credentials = (
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + address
    )
    register_xmss_pubkeys(spec, state, range(1, count))
    other_state = state.copy()
    other_state.pending_deposits.append(
        prepare_pending_deposit(spec, count, spec.MIN_ACTIVATION_BALANCE)
    )

    post_states = [post_spec.upgrade_to_izar(state), post_spec.upgrade_to_izar(other_state)]
    # The other branch gives the next index to a key that nobody can sign with
    assert [len(post_state.validators) for post_state in post_states] == [count, count + 1]
    assert post_states[1].validators[count].pubkey not in xmss_pubkeys

    for branch, post_state in enumerate(post_states):
        fork_epoch = post_state.fork.epoch
        new_index = len(post_state.validators)
        key_index = count + branch
        post_state.slot += 1
        request = post_spec.ValidatorPQRegistrationRequest(
            source_address=address,
            validator_pubkey=pubkeys[0],
            pq_data=get_registration_pq_data(xmss_pubkeys[key_index], get_vrf_root(key_index)),
            sweep_threshold=32,
        )
        post_spec.process_validator_pq_registration_request(post_state, request)

        post_state.finalized_checkpoint.epoch = fork_epoch
        post_spec.process_pending_deposits(post_state)
        assert len(post_state.validators) == new_index

        post_state.finalized_checkpoint.epoch = fork_epoch + 1
        post_spec.process_pending_deposits(post_state)
        assert post_state.validators[new_index].pubkey == xmss_pubkeys[key_index]
