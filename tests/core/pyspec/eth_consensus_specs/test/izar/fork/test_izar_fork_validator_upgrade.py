from eth_consensus_specs.test.context import (
    always_bls,
    spec_test,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.bls_to_execution_changes import get_signed_address_change
from eth_consensus_specs.test.helpers.constants import (
    HEZE,
    IZAR,
)
from eth_consensus_specs.test.helpers.izar.fork import (
    IZAR_FORK_TEST_META_TAGS,
    run_fork_test,
)
from eth_consensus_specs.test.helpers.izar.registrations import register_xmss_pubkeys
from eth_consensus_specs.test.helpers.state import next_epoch
from eth_consensus_specs.test.utils import with_meta_tags


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_unregistered_validator_withdrawable_at_fork_epoch(spec, phases, state):
    """
    A validator that did not register and becomes withdrawable exactly at the
    upgrade epoch is not yet withdrawable, so it waits for the withdrawability
    delay. Its earlier exit epoch is kept.
    """
    exited_index = 0
    register_xmss_pubkeys(spec, state, range(1, len(state.validators)))
    next_epoch(spec, state)
    next_epoch(spec, state)
    current_epoch = spec.get_current_epoch(state)
    state.validators[exited_index].exit_epoch = current_epoch - 1
    state.validators[exited_index].withdrawable_epoch = current_epoch
    post_state = yield from run_fork_test(phases[IZAR], state)

    validator = post_state.validators[exited_index]
    delayed_epoch = (
        post_state.fork.epoch + phases[IZAR].config.UNREGISTERED_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert validator.exit_epoch == current_epoch - 1
    assert validator.withdrawable_epoch == delayed_epoch


@with_phases(phases=[HEZE], other_phases=[IZAR])
@spec_test
@with_state
@always_bls
@with_meta_tags(IZAR_FORK_TEST_META_TAGS)
def test_fork_preserves_presigned_withdrawal_change(spec, phases, state):
    index = 1
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i != index])
    signed = get_signed_address_change(spec, state, validator_index=index)
    key = signed.message.from_bls_pubkey
    state.validators[index].withdrawal_credentials = (
        spec.BLS_WITHDRAWAL_PREFIX + spec.sha256(key)[1:]
    )
    # A different prefix with the same suffix cannot become a recovery credential.
    state.validators[2].withdrawal_credentials = b"\xff" + spec.sha256(key)[1:]
    post_spec = phases[IZAR]
    post = yield from run_fork_test(post_spec, state)

    # Exercise the first Izar block's operation path on a copy of the fork vector.
    recovered = post.copy()
    body = post_spec.BeaconBlockBody()
    body.bls_to_execution_changes.append(signed)
    post_spec.process_operations(recovered, body, state.slot)
    validator = recovered.validators[index]
    assert validator.execution_address == signed.message.to_execution_address
    assert validator.exit_epoch == post.validators[index].exit_epoch == post.fork.epoch
    assert validator.withdrawable_epoch == post.validators[index].withdrawable_epoch
    assert not post_spec.is_fully_withdrawable_validator(
        validator, recovered.balances[index], validator.withdrawable_epoch - 1
    )
    assert post_spec.is_fully_withdrawable_validator(
        validator, recovered.balances[index], validator.withdrawable_epoch
    )
