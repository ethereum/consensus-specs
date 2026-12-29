"""
Branches can apply the same pending deposit on different sides of the Izar
upgrade. A new validator must have the same index and public key on all of them.
These tests upgrade Heze states with the Izar spec and call its functions
directly, so they generate no reference vectors.
"""

import importlib

import pytest

from eth_consensus_specs.test.context import get_copy_of_spec, spec_with_config_overrides
from eth_consensus_specs.test.helpers.deposits import prepare_pending_deposit
from eth_consensus_specs.test.helpers.genesis import create_genesis_state

HEZE_EPOCH = 1
F = 6
FIRST, SECOND = b"\x01" + b"\x00" * 11 + b"\xa1" * 20, b"\x01" + b"\x00" * 11 + b"\xa2" * 20
EMPTY, BLS = b"\x00" * 32, b"\x00" + b"\x77" * 31


@pytest.fixture
def specs(request):
    preset = request.node.callspec.params["preset"]
    heze = importlib.import_module(f"eth_consensus_specs.heze.{preset}")
    izar = importlib.import_module(f"eth_consensus_specs.izar.{preset}")
    config = {"HEZE_FORK_EPOCH": HEZE_EPOCH}
    heze, _ = spec_with_config_overrides(get_copy_of_spec(heze), config)
    config = {**config, "IZAR_FORK_EPOCH": F}
    izar, _ = spec_with_config_overrides(get_copy_of_spec(izar), config)
    return heze, izar


@pytest.mark.parametrize("deposit_epoch", [HEZE_EPOCH - 1, HEZE_EPOCH])
@pytest.mark.parametrize(
    "deposits",
    [
        # Each deposit is a key, withdrawal credentials and whether it is signed
        [(0, FIRST, True)],
        [(0, FIRST, False), (1, FIRST, True)],
        [(0, SECOND, False), (0, FIRST, True), (1, FIRST, True)],
        [(0, FIRST, True), (0, SECOND, True), (1, FIRST, True)],
        [(0, FIRST, True), (0, EMPTY, False), (1, FIRST, True)],
        [(0, BLS, True), (1, FIRST, True)],
    ],
)
def test_pending_deposits_create_the_same_validators_on_all_branches(
    specs, deposits, deposit_epoch
):
    heze, izar = specs
    count = max(64, 4 * heze.SLOTS_PER_EPOCH)
    base = create_genesis_state(
        heze, [heze.MIN_ACTIVATION_BALANCE] * count, heze.MIN_ACTIVATION_BALANCE
    )
    for index in range(count):
        base.validator_pq_registrations.append(
            heze.ValidatorPQRegistration(
                validator_index=index,
                pq_data=(index + 1).to_bytes(2, "little") * 40,
                target_index=index,
                sweep_threshold=2048,
                slot=1,
            )
        )
    heze.process_slots(base, heze.compute_start_slot_at_epoch(F))
    base.finalized_checkpoint = heze.Checkpoint(epoch=F - 2, root=heze.Root())
    pending = [
        prepare_pending_deposit(
            heze,
            count + key,
            heze.EFFECTIVE_BALANCE_INCREMENT,
            withdrawal_credentials=credentials,
            signed=is_signed,
            slot=heze.compute_start_slot_at_epoch(deposit_epoch) + 1,
        )
        for key, credentials, is_signed in deposits
    ]

    expected = None
    # The branch applies the first ``split`` deposits before the upgrade
    for split in range(len(pending) + 1):
        pre = base.copy()
        for deposit in pending[:split]:
            heze.apply_pending_deposit(pre, deposit)
        for deposit in pending[split:]:
            pre.pending_deposits.append(deposit)
        state = izar.upgrade_to_izar(pre)
        izar.process_pending_deposits(state)
        new_validators = list(state.validators)[count:]
        validators = [(v.pubkey, v.execution_address) for v in new_validators]
        if expected is None:
            expected = validators
        assert validators == expected
        # Only a deposit from before Heze creates a validator with BLS credentials
        locked = [
            v
            for v in new_validators
            if not izar.is_fully_withdrawable_validator(v, izar.Gwei(1), izar.FAR_FUTURE_EPOCH)
        ]
        has_bls_deposit = any(credentials == BLS for _, credentials, _ in deposits)
        assert len(locked) == int(has_bls_deposit and deposit_epoch < HEZE_EPOCH)
        assert all(v.execution_address == izar.ExecutionAddress() for v in locked)
    assert len(expected) > 0
