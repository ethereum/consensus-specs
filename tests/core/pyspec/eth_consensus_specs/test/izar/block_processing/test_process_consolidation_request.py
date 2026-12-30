from eth_consensus_specs.test.context import (
    spec_configured_state_test,
    spec_state_test,
    with_izar_and_later,
    with_presets,
)
from eth_consensus_specs.test.helpers.constants import MINIMAL
from eth_consensus_specs.test.helpers.izar.attesting_set import (
    advance_past_shard_committee_period,
    move_half_of_core_to_orbit,
    move_outside_attesting_set,
)
from eth_consensus_specs.test.helpers.keys import pubkeys

ADDRESS = b"\x22" * 20
OTHER_ADDRESS = b"\x33" * 20
SOURCE_INDEX = 0
TARGET_INDEX = 1


def get_request_pubkey(spec, state, index):
    return spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey


def prepare_consolidation(spec, state, target_max_effective_balance_eth=2048):
    """
    Make the source old enough to consolidate, with ``ADDRESS`` as its
    execution address, and raise the target's sweep threshold so that it can
    take the source's balance. Return a request from ``ADDRESS`` naming the
    XMSS public keys of both.
    """
    advance_past_shard_committee_period(spec, state)
    state.validators[SOURCE_INDEX].execution_address = ADDRESS
    state.validators[TARGET_INDEX].max_effective_balance = spec.Gwei(
        target_max_effective_balance_eth * spec.EFFECTIVE_BALANCE_INCREMENT
    )
    assert spec.get_consolidation_churn_limit(state) > spec.MIN_ACTIVATION_BALANCE
    return spec.ConsolidationRequest(
        source_address=ADDRESS,
        source_pubkey=get_request_pubkey(spec, state, SOURCE_INDEX),
        target_pubkey=get_request_pubkey(spec, state, TARGET_INDEX),
    )


def run_consolidation_request_processing(spec, state, request, valid=True):
    """
    Run ``process_consolidation_request``, yielding the pre-state, the request
    and the post-state. If ``valid`` is false, expect the request to be
    ignored. Otherwise expect the source to exit into a pending consolidation
    to the target.
    """
    pre_state = state.copy()

    yield "pre", state
    yield "consolidation_request", request

    spec.process_consolidation_request(state, request)

    yield "post", state

    if not valid:
        assert state == pre_state
        return

    source = state.validators[SOURCE_INDEX]
    assert source.exit_epoch < spec.FAR_FUTURE_EPOCH
    assert (
        source.withdrawable_epoch
        == source.exit_epoch + spec.config.MIN_VALIDATOR_WITHDRAWABILITY_DELAY
    )
    assert list(state.pending_consolidations) == [
        *pre_state.pending_consolidations,
        spec.PendingConsolidation(source_index=SOURCE_INDEX, target_index=TARGET_INDEX),
    ]
    assert state.validators[TARGET_INDEX] == pre_state.validators[TARGET_INDEX]


@with_izar_and_later
@spec_state_test
def test_self_consolidation_is_ignored(spec, state):
    """
    A consolidation request whose source is its target is ignored: it neither
    changes the validator's sweep threshold nor exits it.
    """
    index = 0
    state.validators[index].execution_address = ADDRESS
    state.balances[index] = 3000 * spec.EFFECTIVE_BALANCE_INCREMENT
    pubkey = spec.XMSS_DEPOSIT_PREFIX + state.validators[index].pubkey
    request = spec.ConsolidationRequest(
        source_address=ADDRESS, source_pubkey=pubkey, target_pubkey=pubkey
    )
    pre_state = state.copy()

    yield "pre", state
    yield "consolidation_request", request
    spec.process_consolidation_request(state, request)
    yield "post", state

    assert state == pre_state


@with_izar_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@spec_state_test
def test_consolidation(spec, state):
    """
    A request from the source's execution address, naming the XMSS public keys
    of the source and of a target that can take its balance, exits the source
    into a pending consolidation.
    """
    request = prepare_consolidation(spec, state)

    yield from run_consolidation_request_processing(spec, state, request)


@with_izar_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@spec_state_test
def test_consolidation_outside_attesting_set(spec, state):
    """
    Validators outside the attesting set are active, so a consolidation of one
    into another is accepted.
    """
    request = prepare_consolidation(spec, state)
    for index in (SOURCE_INDEX, TARGET_INDEX):
        move_outside_attesting_set(spec, state, index)

    yield from run_consolidation_request_processing(spec, state, request)


@with_izar_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@spec_state_test
def test_consolidation_to_target_sweep_threshold_plus_increment(spec, state):
    """
    A consolidation is accepted when the source and target balances add up to
    exactly one increment above the target's sweep threshold.
    """
    request = prepare_consolidation(spec, state, target_max_effective_balance_eth=48)
    target = state.validators[TARGET_INDEX]
    state.balances[TARGET_INDEX] = (
        target.max_effective_balance
        + spec.EFFECTIVE_BALANCE_INCREMENT
        - state.balances[SOURCE_INDEX]
    )

    yield from run_consolidation_request_processing(spec, state, request)


@with_izar_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@spec_state_test
def test_consolidation_over_target_sweep_threshold_ignored(spec, state):
    """
    A consolidation is ignored when the source and target balances add up to
    more than one increment above the target's sweep threshold.
    """
    request = prepare_consolidation(spec, state, target_max_effective_balance_eth=48)
    target = state.validators[TARGET_INDEX]
    state.balances[TARGET_INDEX] = (
        target.max_effective_balance
        + spec.EFFECTIVE_BALANCE_INCREMENT
        - state.balances[SOURCE_INDEX]
        + 1
    )

    yield from run_consolidation_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@spec_state_test
def test_consolidation_to_target_at_min_activation_balance_ignored(spec, state):
    """
    A consolidation into a target whose sweep threshold is
    ``MIN_ACTIVATION_BALANCE`` is ignored when both hold that balance.
    """
    request = prepare_consolidation(spec, state)
    state.validators[TARGET_INDEX].max_effective_balance = spec.MIN_ACTIVATION_BALANCE
    assert state.balances[SOURCE_INDEX] == spec.MIN_ACTIVATION_BALANCE
    assert state.balances[TARGET_INDEX] == spec.MIN_ACTIVATION_BALANCE

    yield from run_consolidation_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@spec_state_test
def test_consolidation_from_target_address_ignored(spec, state):
    """
    A consolidation is authorized by the source's execution address, not the
    target's.
    """
    request = prepare_consolidation(spec, state)
    state.validators[TARGET_INDEX].execution_address = OTHER_ADDRESS
    request.source_address = OTHER_ADDRESS

    yield from run_consolidation_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@spec_state_test
def test_consolidation_bls_source_pubkey_ignored(spec, state):
    """
    A request that names the source by its BLS public key names no validator.
    """
    request = prepare_consolidation(spec, state)
    request.source_pubkey = pubkeys[SOURCE_INDEX]

    yield from run_consolidation_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@spec_state_test
def test_consolidation_bls_target_pubkey_ignored(spec, state):
    """
    A request that names the target by its BLS public key names no validator.
    """
    request = prepare_consolidation(spec, state)
    request.target_pubkey = pubkeys[TARGET_INDEX]

    yield from run_consolidation_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@with_presets([MINIMAL], "need sufficient consolidation churn limit")
@spec_state_test
def test_consolidation_xmss_pubkey_with_nonzero_prefix_ignored(spec, state):
    """
    A request that names the source's XMSS public key after a prefix other than
    ``XMSS_DEPOSIT_PREFIX`` is read as a BLS public key, and names no validator.
    """
    request = prepare_consolidation(spec, state)
    request.source_pubkey = b"\x01" + bytes(request.source_pubkey)[1:]

    yield from run_consolidation_request_processing(spec, state, request, valid=False)


@with_izar_and_later
@spec_configured_state_test({"CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 16})
def test_consolidation_churn_is_share_of_core_stake(spec, state):
    """
    A consolidation uses churn that is a share of the stake of the core alone.
    """
    request = prepare_consolidation(spec, state)
    churn = move_half_of_core_to_orbit(spec, state) // 16
    source_balance = state.validators[SOURCE_INDEX].effective_balance
    assert churn > source_balance

    yield from run_consolidation_request_processing(spec, state, request)

    assert state.consolidation_balance_to_consume == churn - source_balance


@with_izar_and_later
@spec_configured_state_test({"CONSOLIDATION_CHURN_LIMIT_QUOTIENT": 32})
@with_presets([MINIMAL], "a larger core has sufficient consolidation churn")
def test_consolidation_ignored_with_small_core(spec, state):
    """
    A consolidation is ignored if the stake of the core gives too little churn,
    though the stake of the attesting set would give enough.
    """
    request = prepare_consolidation(spec, state)
    move_half_of_core_to_orbit(spec, state)

    yield from run_consolidation_request_processing(spec, state, request, valid=False)
