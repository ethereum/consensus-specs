from eth_consensus_specs.test.context import (
    default_activation_threshold,
    scaled_churn_balances_exceed_activation_exit_churn_limit,
    single_phase,
    spec_state_test,
    spec_test,
    with_custom_state,
    with_electra_and_later,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL
from eth_consensus_specs.test.helpers.deposits import get_placeholder_deposit_signature
from eth_consensus_specs.test.helpers.forks import is_post_eip8148, is_post_gloas
from eth_consensus_specs.test.helpers.keys import (
    get_deposit_pubkey,
    get_pubkey_from_request,
    get_request_pubkey,
)
from eth_consensus_specs.test.helpers.registry import get_balances, get_validators
from eth_consensus_specs.test.helpers.withdrawals import (
    set_compounding_withdrawal_credential,
    set_compounding_withdrawal_credential_with_balance,
    set_eth1_withdrawal_credential_with_balance,
)

#  ***********************
#  * CONSOLIDATION TESTS *
#  ***********************


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_basic_consolidation_in_current_consolidation_epoch(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    # Set earliest consolidation epoch to the expected exit epoch
    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch)
    state.earliest_consolidation_epoch = expected_exit_epoch
    consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    # Set the consolidation balance to consume equal to churn limit
    state.consolidation_balance_to_consume = consolidation_churn_limit

    yield from run_consolidation_processing(spec, state, consolidation)

    # Check consolidation churn is decremented correctly
    assert (
        state.consolidation_balance_to_consume
        == consolidation_churn_limit - spec.MIN_ACTIVATION_BALANCE
    )
    # Check exit epoch
    assert get_validators(spec, state)[source_index].exit_epoch == expected_exit_epoch


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_basic_consolidation_with_excess_target_balance(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    # Set earliest consolidation epoch to the expected exit epoch
    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch)
    state.earliest_consolidation_epoch = expected_exit_epoch
    consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    # Set the consolidation balance to consume equal to churn limit
    state.consolidation_balance_to_consume = consolidation_churn_limit

    # Add excess balance
    get_balances(spec, state)[target_index] = (
        get_balances(spec, state)[target_index] + spec.EFFECTIVE_BALANCE_INCREMENT
    )

    yield from run_consolidation_processing(spec, state, consolidation)

    # Check consolidation churn is decremented correctly
    assert (
        state.consolidation_balance_to_consume
        == consolidation_churn_limit - spec.MIN_ACTIVATION_BALANCE
    )
    # Check exit epoch
    assert get_validators(spec, state)[source_index].exit_epoch == expected_exit_epoch


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_basic_consolidation_in_new_consolidation_epoch(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    # Set consolidation balance to consume to some arbitrary nonzero value below the churn limit
    state.consolidation_balance_to_consume = spec.EFFECTIVE_BALANCE_INCREMENT
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    yield from run_consolidation_processing(spec, state, consolidation)

    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch)
    # Check consolidation churn is decremented correctly
    # consolidation_balance_to_consume is replenished to the churn limit since we move to a new consolidation epoch
    consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    assert (
        state.consolidation_balance_to_consume
        == consolidation_churn_limit - spec.MIN_ACTIVATION_BALANCE
    )
    # Check exit epochs
    assert get_validators(spec, state)[source_index].exit_epoch == expected_exit_epoch


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_basic_consolidation_with_preexisting_churn(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    # Set earliest consolidation epoch to the expected exit epoch
    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch)
    state.earliest_consolidation_epoch = expected_exit_epoch
    # Set some nonzero preexisting churn lower than churn limit and sufficient to process the consolidation
    preexisting_churn = 2 * spec.MIN_ACTIVATION_BALANCE
    state.consolidation_balance_to_consume = preexisting_churn

    yield from run_consolidation_processing(spec, state, consolidation)

    # Check consolidation churn is decremented correctly
    assert state.consolidation_balance_to_consume == preexisting_churn - spec.MIN_ACTIVATION_BALANCE
    # Check exit epoch
    assert get_validators(spec, state)[source_index].exit_epoch == expected_exit_epoch


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_basic_consolidation_with_insufficient_preexisting_churn(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    # Set earliest consolidation epoch to the first available epoch
    state.earliest_consolidation_epoch = spec.compute_activation_exit_epoch(current_epoch)
    # Set preexisting churn lower than required to process the consolidation
    preexisting_churn = spec.MIN_ACTIVATION_BALANCE - spec.EFFECTIVE_BALANCE_INCREMENT
    state.consolidation_balance_to_consume = preexisting_churn

    yield from run_consolidation_processing(spec, state, consolidation)

    # It takes one more epoch to process the consolidation due to insufficient churn
    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch) + 1
    # Check consolidation churn is decremented correctly
    consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    remainder = spec.MIN_ACTIVATION_BALANCE % preexisting_churn
    assert state.consolidation_balance_to_consume == consolidation_churn_limit - remainder
    # Check exit epoch
    assert get_validators(spec, state)[source_index].exit_epoch == expected_exit_epoch


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_basic_consolidation_with_compounding_credentials(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to compounding credentials
    source_address = b"\x22" * 20
    set_compounding_withdrawal_credential(spec, state, source_index, address=source_address)
    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    # Set the consolidation balance to consume equal to churn limit
    consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    state.consolidation_balance_to_consume = consolidation_churn_limit

    yield from run_consolidation_processing(spec, state, consolidation)

    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch)
    # Check consolidation churn is decremented correctly
    assert (
        state.consolidation_balance_to_consume
        == consolidation_churn_limit - spec.MIN_ACTIVATION_BALANCE
    )
    # Check exit epoch
    assert get_validators(spec, state)[source_index].exit_epoch == expected_exit_epoch


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_consolidation_churn_limit_balance(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    # Set source effective balance to consolidation churn limit
    consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    get_validators(spec, state)[source_index].effective_balance = consolidation_churn_limit
    # Churn limit increases due to higher total balance
    updated_consolidation_churn_limit = spec.get_consolidation_churn_limit(state)

    yield from run_consolidation_processing(spec, state, consolidation)

    # validator's effective balance fits into the churn, exit as soon as possible
    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch)
    # Check consolidation churn is decremented correctly
    assert (
        state.consolidation_balance_to_consume
        == updated_consolidation_churn_limit - consolidation_churn_limit
    )
    # Check exit epoch
    assert get_validators(spec, state)[source_index].exit_epoch == expected_exit_epoch


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_basic_consolidation_source_has_less_than_max_effective_balance(spec, state):
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH

    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)

    # Lower the source validator's effective balance
    source_effective_balance = spec.MAX_EFFECTIVE_BALANCE - spec.EFFECTIVE_BALANCE_INCREMENT
    get_validators(spec, state)[source_index].effective_balance = source_effective_balance

    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    # Set earliest consolidation epoch to the expected exit epoch
    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch)
    state.earliest_consolidation_epoch = expected_exit_epoch
    consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    # Set the consolidation balance to consume equal to churn limit
    state.consolidation_balance_to_consume = consolidation_churn_limit

    yield from run_consolidation_processing(spec, state, consolidation)

    # Check consolidation churn is decremented correctly
    assert (
        state.consolidation_balance_to_consume
        == consolidation_churn_limit - source_effective_balance
    )
    # Check exit epoch
    assert get_validators(spec, state)[source_index].exit_epoch == expected_exit_epoch


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_basic_consolidation_target_has_less_than_min_activation_effective_balance(spec, state):
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH

    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)

    # Lower the target validator's effective balance
    # This shouldn't prevent the consolidation from happening
    target_effective_balance = spec.MIN_ACTIVATION_BALANCE - spec.EFFECTIVE_BALANCE_INCREMENT
    get_validators(spec, state)[target_index].effective_balance = target_effective_balance

    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    # Set earliest consolidation epoch to the expected exit epoch
    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch)
    state.earliest_consolidation_epoch = expected_exit_epoch
    consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    # Set the consolidation balance to consume equal to churn limit
    state.consolidation_balance_to_consume = consolidation_churn_limit

    yield from run_consolidation_processing(spec, state, consolidation)

    # Check exit epoch
    assert get_validators(spec, state)[source_index].exit_epoch == expected_exit_epoch


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_consolidation_balance_larger_than_churn_limit(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    # Set source effective balance to 2 * consolidation churn limit
    consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    get_validators(spec, state)[source_index].effective_balance = 2 * consolidation_churn_limit

    # Consolidation churn limit increases due to higher total balance
    updated_consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    remainder = (
        get_validators(spec, state)[source_index].effective_balance
        % updated_consolidation_churn_limit
    )
    expected_balance = updated_consolidation_churn_limit - remainder

    yield from run_consolidation_processing(spec, state, consolidation)

    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch) + 1
    # Check consolidation churn is decremented correctly
    assert state.consolidation_balance_to_consume == expected_balance
    # Check exit epoch
    assert get_validators(spec, state)[source_index].exit_epoch == expected_exit_epoch


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_consolidation_balance_through_two_churn_epochs(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # This state has 256 validators each with 32 ETH in MINIMAL preset, 128 ETH consolidation churn
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with source address
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to compounding credentials
    set_compounding_withdrawal_credential(spec, state, target_index)

    # Set source balance higher to 3 * consolidation churn limit
    consolidation_churn_limit = spec.get_consolidation_churn_limit(state)
    get_validators(spec, state)[source_index].effective_balance = 3 * consolidation_churn_limit

    new_churn_limit = spec.get_consolidation_churn_limit(state)
    remainder = get_validators(spec, state)[source_index].effective_balance % new_churn_limit
    expected_balance = new_churn_limit - remainder

    yield from run_consolidation_processing(spec, state, consolidation)

    # when exiting a multiple of the churn limit greater than 1, an extra exit epoch is added
    expected_exit_epoch = spec.compute_activation_exit_epoch(current_epoch) + 2
    assert get_validators(spec, state)[0].exit_epoch == expected_exit_epoch
    # since the earliest exit epoch moves to a new one, consolidation balance is back to full
    assert state.consolidation_balance_to_consume == expected_balance


@with_electra_and_later
@spec_state_test
def test_basic_switch_to_compounding(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation from source to source
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
    )

    yield from run_switch_to_compounding_processing(spec, state, consolidation, success=True)


@with_electra_and_later
@spec_state_test
def test_switch_to_compounding_with_excess(spec, state):
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Add excess balance
    get_balances(spec, state)[source_index] = (
        get_balances(spec, state)[source_index] + spec.EFFECTIVE_BALANCE_INCREMENT
    )
    # Make consolidation from source to source
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
    )

    yield from run_switch_to_compounding_processing(spec, state, consolidation, success=True)


@with_electra_and_later
@spec_state_test
def test_switch_to_compounding_with_pending_consolidations_at_limit(spec, state):
    state.pending_consolidations = spec.PendingConsolidations(
        data=[spec.PendingConsolidation(source_index=0, target_index=1)]
        * spec.PENDING_CONSOLIDATIONS_LIMIT
    )

    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]

    # Set source to eth1 credentials
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Add excess balance
    get_balances(spec, state)[source_index] = (
        get_balances(spec, state)[source_index] + spec.EFFECTIVE_BALANCE_INCREMENT
    )
    # Make consolidation from source to source
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
    )

    yield from run_switch_to_compounding_processing(spec, state, consolidation, success=True)


# Tests that should fail


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_same_source_target(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH

    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    # Set source and target to be the same
    target_index = source_index
    source_address = b"\x22" * 20
    # Make source/target a compounding validator (0x02) so this request isn't a
    # valid switch to compounding request. To be a valid switch to compounding
    # request, the source validator must be an eth1 validator (0x01).
    set_compounding_withdrawal_credential_with_balance(
        spec, state, target_index, address=source_address
    )
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_exceed_pending_consolidations_limit(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH

    state.pending_consolidations = spec.PendingConsolidations(
        data=[spec.PendingConsolidation(source_index=0, target_index=1)]
        * spec.PENDING_CONSOLIDATIONS_LIMIT
    )

    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # Check the return condition
    assert len(state.pending_consolidations) == spec.PENDING_CONSOLIDATIONS_LIMIT

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@spec_state_test
@single_phase
def test_incorrect_not_enough_consolidation_churn_available(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH

    state.pending_consolidations = spec.PendingConsolidations.of(
        spec.PendingConsolidation(source_index=0, target_index=1)
    )

    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    if is_post_gloas(spec):
        # Gloas's CONSOLIDATION_CHURN_LIMIT_QUOTIENT yields a churn that exceeds
        # MIN_ACTIVATION_BALANCE in default state — zero out other validators' effective
        # balance so total active balance drops low enough to trigger the spec's
        # churn-insufficient early return. The target's compounding-balance set above
        # alone produces enough churn to defeat the precondition, so reset it too.
        get_validators(spec, state)[target_index].effective_balance = spec.MIN_ACTIVATION_BALANCE
        for i in range(len(state.validators)):
            if i not in (source_index, target_index):
                get_validators(spec, state)[i].effective_balance = 0

    # Check the return condition
    assert spec.get_consolidation_churn_limit(state) <= spec.MIN_ACTIVATION_BALANCE

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_exited_source(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # exit source
    spec.initiate_validator_exit(state, source_index)

    # Check the return condition
    assert get_validators(spec, state)[source_index].exit_epoch != spec.FAR_FUTURE_EPOCH

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_exited_target(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)
    # exit target
    spec.initiate_validator_exit(state, 1)

    # Check the return condition
    assert get_validators(spec, state)[target_index].exit_epoch != spec.FAR_FUTURE_EPOCH

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_inactive_source(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # set source validator as not yet activated
    get_validators(spec, state)[source_index].activation_epoch = spec.FAR_FUTURE_EPOCH

    # Check the return condition
    assert not spec.is_active_validator(get_validators(spec, state)[source_index], current_epoch)

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_inactive_target(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # set target validator as not yet activated
    get_validators(spec, state)[1].activation_epoch = spec.FAR_FUTURE_EPOCH

    # Check the return condition
    assert not spec.is_active_validator(get_validators(spec, state)[target_index], current_epoch)

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_no_source_execution_withdrawal_credential(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up a correct consolidation, but source does not have
    # an execution withdrawal credential
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # Check the return condition
    assert not spec.has_execution_withdrawal_credential(get_validators(spec, state)[source_index])

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_target_with_bls_credential(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up a correct consolidation, but target does not have
    # an execution withdrawal credential
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Check the return condition
    assert not spec.has_execution_withdrawal_credential(get_validators(spec, state)[target_index])

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_source_with_bls_credential(spec, state):
    # Move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH

    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # Ensure that source validator has BLS-type withdrawal credentials
    assert (
        get_validators(spec, state)[source_index].withdrawal_credentials[:1]
        == spec.BLS_WITHDRAWAL_PREFIX
    )

    # An attacker could create a new validator with BLS withdrawal credentials where the last twenty
    # bytes of the BLS pubkey are hardcoded to an address that they control. To be clear, the source
    # address field in consolidation requests cannot be set to an arbitrary value.
    source_address = get_validators(spec, state)[source_index].withdrawal_credentials[-20:]

    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_target_with_eth1_credential(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )

    # Set target to eth1 credentials
    set_eth1_withdrawal_credential_with_balance(spec, state, target_index)

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_source_address(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with different source address
    consolidation = spec.ConsolidationRequest(
        source_address=b"\x33" * 20,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # Check the return condition
    assert (
        get_validators(spec, state)[source_index].withdrawal_credentials[12:]
        != consolidation.source_address
    )

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_source_pubkey_is_target_pubkey(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with different source pubkey
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        # Use the target's pubkey instead
        source_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)
    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_unknown_source_pubkey(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with different source pubkey
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=b"\x00" * 48,
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # Check the return condition
    assert state.validators[source_index].pubkey != get_pubkey_from_request(
        spec, consolidation.source_pubkey
    )

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_unknown_target_pubkey(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with different target pubkey
    consolidation = spec.ConsolidationRequest(
        source_address=b"\x33" * 20,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=b"\x00" * 48,
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # Check the return condition
    assert state.validators[target_index].pubkey != get_pubkey_from_request(
        spec, consolidation.target_pubkey
    )

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_source_has_pending_withdrawal(spec, state):
    # move state forward SHARD_COMMITTEE_PERIOD epochs to allow for consolidation
    state.slot += spec.Uint64(spec.config.SHARD_COMMITTEE_PERIOD) * spec.SLOTS_PER_EPOCH
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    excess_balance = spec.EFFECTIVE_BALANCE_INCREMENT // 4
    set_eth1_withdrawal_credential_with_balance(
        spec,
        state,
        source_index,
        address=source_address,
        effective_balance=spec.MIN_ACTIVATION_BALANCE,
        balance=spec.MIN_ACTIVATION_BALANCE + excess_balance,
    )
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # Create pending withdrawal
    pending_withdrawal = spec.PendingPartialWithdrawal(
        validator_index=0, amount=excess_balance, withdrawable_epoch=current_epoch
    )
    state.pending_partial_withdrawals.append(pending_withdrawal)

    # Check the return condition
    assert spec.get_pending_balance_to_withdraw(state, source_index) > 0

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@with_custom_state(
    balances_fn=scaled_churn_balances_exceed_activation_exit_churn_limit,
    threshold_fn=default_activation_threshold,
)
@spec_test
@single_phase
def test_incorrect_source_not_active_long_enough(spec, state):
    # Set up an otherwise correct consolidation
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    target_index = spec.get_active_validator_indices(state, current_epoch)[1]
    source_address = b"\x22" * 20
    excess_balance = spec.EFFECTIVE_BALANCE_INCREMENT // 4
    set_eth1_withdrawal_credential_with_balance(
        spec,
        state,
        source_index,
        address=source_address,
        effective_balance=spec.MIN_ACTIVATION_BALANCE,
        balance=spec.MIN_ACTIVATION_BALANCE + excess_balance,
    )
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[target_index].pubkey),
    )
    set_compounding_withdrawal_credential_with_balance(spec, state, target_index)

    # Check the return condition
    assert (
        current_epoch
        < get_validators(spec, state)[source_index].activation_epoch
        + spec.config.SHARD_COMMITTEE_PERIOD
    )

    yield from run_consolidation_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@spec_state_test
def test_switch_to_compounding_exited_source(spec, state):
    # Set up an otherwise correct request
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
    )

    # Initiate exit for source
    spec.initiate_validator_exit(state, source_index)

    # Check the return condition
    assert get_validators(spec, state)[source_index].exit_epoch != spec.FAR_FUTURE_EPOCH

    yield from run_switch_to_compounding_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@spec_state_test
def test_switch_to_compounding_inactive_source(spec, state):
    # Set up an otherwise correct request
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
    )

    # Set source validator as not yet activated
    get_validators(spec, state)[source_index].activation_epoch = spec.FAR_FUTURE_EPOCH

    # Check the return condition
    assert not spec.is_active_validator(get_validators(spec, state)[source_index], current_epoch)

    yield from run_switch_to_compounding_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@spec_state_test
def test_switch_to_compounding_source_bls_withdrawal_credential(spec, state):
    # Set up a correct request, but source does have
    # a bls withdrawal credential
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    consolidation = spec.ConsolidationRequest(
        source_address=get_validators(spec, state)[source_index].withdrawal_credentials[12:],
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
    )

    # Check the return condition
    assert not spec.has_eth1_withdrawal_credential(get_validators(spec, state)[source_index])

    yield from run_switch_to_compounding_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@spec_state_test
def test_switch_to_compounding_source_compounding_withdrawal_credential(spec, state):
    # Set up a correct request, but source does have
    # a compounding withdrawal credential and excess balance
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    source_address = b"\x22" * 20
    set_compounding_withdrawal_credential(spec, state, source_index, address=source_address)
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
    )
    get_balances(spec, state)[source_index] = (
        spec.MIN_ACTIVATION_BALANCE + spec.EFFECTIVE_BALANCE_INCREMENT
    )

    # Check the return condition
    assert not spec.has_eth1_withdrawal_credential(get_validators(spec, state)[source_index])

    yield from run_switch_to_compounding_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@spec_state_test
def test_switch_to_compounding_not_authorized(spec, state):
    # Set up an otherwise correct request
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make request with different source address
    consolidation = spec.ConsolidationRequest(
        source_address=b"\x33" * 20,
        source_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
        target_pubkey=get_request_pubkey(spec, state.validators[source_index].pubkey),
    )

    # Check the return condition
    assert (
        get_validators(spec, state)[source_index].withdrawal_credentials[12:]
        != consolidation.source_address
    )

    yield from run_switch_to_compounding_processing(spec, state, consolidation, success=False)


@with_electra_and_later
@spec_state_test
def test_switch_to_compounding_unknown_source_pubkey(spec, state):
    # Set up an otherwise correct request
    current_epoch = spec.get_current_epoch(state)
    source_index = spec.get_active_validator_indices(state, current_epoch)[0]
    source_address = b"\x22" * 20
    set_eth1_withdrawal_credential_with_balance(spec, state, source_index, address=source_address)
    # Make consolidation with different source pubkey
    consolidation = spec.ConsolidationRequest(
        source_address=source_address,
        source_pubkey=b"\x00" * 48,
        target_pubkey=b"\x00" * 48,
    )

    # Check the return condition
    assert state.validators[source_index].pubkey != get_pubkey_from_request(
        spec, consolidation.source_pubkey
    )

    yield from run_switch_to_compounding_processing(spec, state, consolidation, success=False)


def run_consolidation_processing(spec, state, consolidation, success=True):
    """
    Run ``process_consolidation``, yielding:
      - pre-state ('pre')
      - consolidation_request ('consolidation_request')
      - post-state ('post').
    If ``success == False``, ``process_consolidation_request`` would return without any state change.
    """
    if success:
        validator_pubkeys = [v.pubkey for v in state.validators]
        source_index = spec.ValidatorIndex(
            validator_pubkeys.index(get_pubkey_from_request(spec, consolidation.source_pubkey))
        )
        target_index = spec.ValidatorIndex(
            validator_pubkeys.index(get_pubkey_from_request(spec, consolidation.target_pubkey))
        )
        source_validator = get_validators(spec, state)[source_index]
        target_validator = get_validators(spec, state)[target_index]
        pre_exit_epoch_source = source_validator.exit_epoch
        pre_exit_epoch_target = target_validator.exit_epoch
        pre_pending_consolidations = state.pending_consolidations.copy()
        pre_source_balance = get_balances(spec, state)[source_index]
        pre_target_balance = get_balances(spec, state)[target_index]
    else:
        pre_state = state.copy()

    yield "pre", state
    yield "consolidation_request", consolidation

    spec.process_consolidation_request(state, consolidation)

    yield "post", state

    if success:
        # Check source has execution credentials
        assert spec.has_execution_withdrawal_credential(source_validator)
        # Check target has compounding credentials
        assert spec.has_compounding_withdrawal_credential(get_validators(spec, state)[target_index])
        # Check source address in the consolidation fits the withdrawal credentials
        assert source_validator.withdrawal_credentials[12:] == consolidation.source_address
        # Check source and target are not the same
        assert source_index != target_index
        # Check source and target were not exiting
        assert pre_exit_epoch_source == spec.FAR_FUTURE_EPOCH
        assert pre_exit_epoch_target == spec.FAR_FUTURE_EPOCH
        # Check source is now exiting
        assert get_validators(spec, state)[source_index].exit_epoch < spec.FAR_FUTURE_EPOCH
        # Check that the exit epoch matches earliest_consolidation_epoch
        assert (
            get_validators(spec, state)[source_index].exit_epoch
            == state.earliest_consolidation_epoch
        )
        # Check that the withdrawable_epoch is set correctly
        assert get_validators(spec, state)[source_index].withdrawable_epoch == (
            get_validators(spec, state)[source_index].exit_epoch
            + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
        )
        # Check that the correct consolidation has been appended
        expected_new_pending_consolidation = spec.PendingConsolidation(
            source_index=source_index,
            target_index=target_index,
        )
        assert list(state.pending_consolidations) == list(
            pre_pending_consolidations + [expected_new_pending_consolidation]
        )
        # Check no balance move happened
        assert get_balances(spec, state)[source_index] == pre_source_balance
        assert get_balances(spec, state)[target_index] == pre_target_balance
    else:
        assert pre_state == state


def run_switch_to_compounding_processing(spec, state, consolidation, success=True):
    """
    Run ``process_consolidation``, yielding:
      - pre-state ('pre')
      - consolidation_request ('consolidation_request')
      - post-state ('post').
    If ``success == False``, ``process_consolidation_request`` would return without any state change.
    """
    if success:
        validator_pubkeys = [v.pubkey for v in state.validators]
        source_index = spec.ValidatorIndex(
            validator_pubkeys.index(get_pubkey_from_request(spec, consolidation.source_pubkey))
        )
        target_index = spec.ValidatorIndex(
            validator_pubkeys.index(get_pubkey_from_request(spec, consolidation.target_pubkey))
        )
        source_validator = get_validators(spec, state)[source_index]
        pre_pending_consolidations = state.pending_consolidations.copy()
        pre_withdrawal_credentials = source_validator.withdrawal_credentials
        pre_balance = get_balances(spec, state)[source_index]
    else:
        pre_state = state.copy()

    yield "pre", state
    yield "consolidation_request", consolidation

    spec.process_consolidation_request(state, consolidation)

    yield "post", state

    if success:
        # Check that source and target are same
        assert source_index == target_index
        # Check that the credentials before the switch are of ETH1 type
        assert pre_withdrawal_credentials[:1] == spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX
        # Check source address in the consolidation fits the withdrawal credentials
        assert (
            get_validators(spec, state)[source_index].withdrawal_credentials[12:]
            == consolidation.source_address
        )
        # Check that the source has switched to compounding
        post_withdrawal_credentials = (
            spec.COMPOUNDING_WITHDRAWAL_PREFIX + pre_withdrawal_credentials[1:]
        )
        if is_post_eip8148(spec):
            post_validator = spec.Validator(withdrawal_credentials=post_withdrawal_credentials)
            spec.set_sweep_threshold(post_validator, spec.MAX_EFFECTIVE_BALANCE_ELECTRA)
            post_withdrawal_credentials = post_validator.withdrawal_credentials
        assert (
            get_validators(spec, state)[source_index].withdrawal_credentials
            == post_withdrawal_credentials
        )
        # Check excess balance is queued
        assert get_balances(spec, state)[source_index] == spec.MIN_ACTIVATION_BALANCE
        if pre_balance > spec.MIN_ACTIVATION_BALANCE:
            assert len(state.pending_deposits) == 1
            pending_deposit = state.pending_deposits[0]
            assert get_deposit_pubkey(spec, pending_deposit.pubkey) == source_validator.pubkey
            assert pending_deposit.withdrawal_credentials == post_withdrawal_credentials
            assert pending_deposit.amount == (pre_balance - spec.MIN_ACTIVATION_BALANCE)
            assert pending_deposit.signature == get_placeholder_deposit_signature(spec)
            assert pending_deposit.slot == spec.GENESIS_SLOT
        # Check no consolidation has been initiated
        assert get_validators(spec, state)[source_index].exit_epoch == spec.FAR_FUTURE_EPOCH
        assert list(state.pending_consolidations) == list(pre_pending_consolidations)
    else:
        assert pre_state == state
