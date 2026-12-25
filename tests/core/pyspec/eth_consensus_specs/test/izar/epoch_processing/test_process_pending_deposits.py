from eth_consensus_specs.test.context import spec_state_test, with_izar_and_later
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.keys import get_vrf_root, xmss_pubkeys


def run_process_pending_deposits(spec, state):
    yield from run_epoch_processing_with(spec, state, "process_pending_deposits")


@with_izar_and_later
@spec_state_test
def test_pending_deposit_creates_validator_without_churn(spec, state):
    index = len(state.validators)
    amount = spec.get_activation_churn_limit(state) + spec.MIN_ACTIVATION_BALANCE
    state.pending_deposits.append(prepare_pending_deposit(spec, index, amount))

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    validator = state.validators[index]
    assert validator.pubkey == xmss_pubkeys[index]
    assert validator.vrf_root == get_vrf_root(index)
    assert validator.effective_balance == amount
    assert validator.exit_epoch == spec.FAR_FUTURE_EPOCH
    assert spec.is_eligible_for_activation_queue(validator)
    assert state.balances[index] == amount
    assert len(state.pending_deposits) == 0


@with_izar_and_later
@spec_state_test
def test_pending_deposits_over_limit(spec, state):
    pre_validator_count = len(state.validators)
    limit = spec.MAX_PENDING_DEPOSITS_PER_EPOCH_IZAR
    deposits = [
        prepare_pending_deposit(spec, pre_validator_count + i, spec.MIN_ACTIVATION_BALANCE)
        for i in range(limit + 1)
    ]
    state.pending_deposits = spec.PendingDeposits(data=deposits)

    yield from run_process_pending_deposits(spec, state)

    new_pubkeys = [validator.pubkey for validator in state.validators][pre_validator_count:]
    assert new_pubkeys == [deposit.pubkey[8:] for deposit in deposits[:limit]]
    assert list(state.pending_deposits) == deposits[limit:]


@with_izar_and_later
@spec_state_test
def test_pending_deposit_not_finalized(spec, state):
    index = len(state.validators)
    finalized_slot = spec.compute_start_slot_at_epoch(state.finalized_checkpoint.epoch)
    deposits = [
        prepare_pending_deposit(spec, index + i, spec.MIN_ACTIVATION_BALANCE, slot=slot)
        for i, slot in enumerate((finalized_slot, finalized_slot + 1))
    ]
    state.pending_deposits = spec.PendingDeposits(data=deposits)

    yield from run_process_pending_deposits(spec, state)

    assert len(state.validators) == index + 1
    assert list(state.pending_deposits) == deposits[1:]


@with_izar_and_later
@spec_state_test
def test_pending_deposit_with_sweep_threshold_above_maximum(spec, state):
    index = len(state.validators)
    # The largest sweep threshold that a registration request can set
    credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\xff" * 2 + b"\x00" * 9 + b"\x22" * 20
    deposit = prepare_pending_deposit(
        spec, index, spec.MIN_ACTIVATION_BALANCE, withdrawal_credentials=credentials
    )
    state.pending_deposits.append(deposit)

    yield from run_process_pending_deposits(spec, state)

    assert state.validators[index].max_effective_balance == spec.MAX_EFFECTIVE_BALANCE_IZAR
