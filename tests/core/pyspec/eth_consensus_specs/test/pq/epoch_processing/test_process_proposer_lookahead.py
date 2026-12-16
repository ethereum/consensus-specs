from eth_consensus_specs.test.context import (
    fork_epochs_at_genesis,
    spec_configured_state_test,
    with_phases,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_with
from eth_consensus_specs.test.helpers.pq.attesting_set import (
    get_core,
    move_outside_attesting_set,
    NO_ORBIT,
    set_fork_in_past,
)

# Minimal genesis has 64 validators; the core leaves room outside it
CAP = 60


@with_phases([PQ])
@spec_configured_state_test(
    {
        **fork_epochs_at_genesis(HEZE),
        **NO_ORBIT,
        "CORE_SIZE": CAP,
        "IZAR_FORK_EPOCH": 2,
        "PQ_FORK_EPOCH": 2,
    }
)
def test_proposers_exclude_slashed(spec, state):
    """
    The proposers of the epoch the lookahead adds are drawn from the attesting
    candidates: the active validators that are not slashed, whether in the
    attesting set or not. Validator 4 is slashed, so it is not a candidate. The
    added proposers are exactly that draw, so a draw that also counts 4 fails
    even when it does not pick 4.
    """
    outside = (1, 2, 3, 4)
    # Holding the least from genesis on, they are left out of a full core (on
    # the minimal preset, they are the only ones), and they do not rotate into it
    for index in outside:
        state.validators[index].effective_balance = 31 * spec.EFFECTIVE_BALANCE_INCREMENT
        state.balances[index] = 31 * spec.EFFECTIVE_BALANCE_INCREMENT
    set_fork_in_past(spec, state)
    for index in outside:
        move_outside_attesting_set(spec, state, index)
    assert len(get_core(spec, state, spec.get_current_epoch(state))) == spec.config.CORE_SIZE
    state.validators[4].slashed = True

    yield from run_epoch_processing_with(spec, state, "process_proposer_lookahead")

    added = state.proposer_lookahead[-spec.SLOTS_PER_EPOCH :]
    # Epoch processing runs before the slot advances, so the added epoch is
    # MIN_SEED_LOOKAHEAD + 1 after the current one
    epoch = spec.get_current_epoch(state) + spec.MIN_SEED_LOOKAHEAD + 1
    assert 4 not in spec.get_attesting_candidates(state, epoch)
    assert {1, 2, 3} <= set(spec.get_attesting_candidates(state, epoch))
    assert 4 not in added
    assert all(not state.validators[index].slashed for index in added)
    # The candidates listed from the registry, not through the spec's helper
    candidates = [
        spec.ValidatorIndex(index)
        for index, validator in enumerate(state.validators)
        if spec.is_active_validator(validator, epoch) and not validator.slashed
    ]
    seed = spec.get_seed(state, epoch, spec.DOMAIN_BEACON_PROPOSER)
    assert list(added) == list(spec.compute_proposer_indices(state, epoch, seed, candidates))
