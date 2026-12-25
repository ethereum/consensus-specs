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
from eth_consensus_specs.test.helpers.keys import privkeys, pubkeys
from eth_consensus_specs.utils import bls

F = 6
FIRST, SECOND = b"\x01" + b"\x00" * 11 + b"\xa1" * 20, b"\x01" + b"\x00" * 11 + b"\xa2" * 20
EMPTY, BLS = b"\x00" * 32, b"\x00" + b"\x77" * 31


@pytest.fixture
def specs(request):
    preset = request.node.callspec.params["preset"]
    heze = importlib.import_module(f"eth_consensus_specs.heze.{preset}")
    izar = importlib.import_module(f"eth_consensus_specs.izar.{preset}")
    izar, _ = spec_with_config_overrides(get_copy_of_spec(izar), {"IZAR_FORK_EPOCH": F})
    return heze, izar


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
def test_pending_deposits_create_the_same_validators_on_all_branches(specs, deposits):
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
            slot=1,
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
        validators = [
            (validator.pubkey, validator.execution_address)
            for validator in list(state.validators)[count:]
        ]
        if expected is None:
            expected = validators
        assert validators == expected
    assert len(expected) > 0


def test_legacy_deposit_signature_check_matches_heze(specs):
    heze, izar = specs
    amount = heze.MIN_ACTIVATION_BALANCE
    message = heze.DepositMessage(pubkey=pubkeys[0], withdrawal_credentials=FIRST, amount=amount)
    domain = heze.compute_domain(heze.DOMAIN_DEPOSIT)
    root = heze.compute_signing_root(message, domain)
    signature = bls.Sign(privkeys[0], root)
    later_domain = heze.compute_domain(heze.DOMAIN_DEPOSIT, heze.config.HEZE_FORK_VERSION)
    infinity_pubkey, infinity = b"\xc0" + b"\x00" * 47, b"\xc0" + b"\x00" * 95

    cases = [
        (pubkeys[0], FIRST, amount, signature, True),
        # The signature covers the public key, the withdrawal credentials and the amount
        (pubkeys[1], FIRST, amount, signature, False),
        (pubkeys[0], SECOND, amount, signature, False),
        (pubkeys[0], FIRST, amount - 1, signature, False),
        # Signed by another key, over the padded root, or for the domain of one fork
        (pubkeys[0], FIRST, amount, bls.Sign(privkeys[1], root), False),
        (pubkeys[0], FIRST, amount, bls.Sign(privkeys[0], root + b"\x00" * 8), False),
        (
            pubkeys[0],
            FIRST,
            amount,
            bls.Sign(privkeys[0], heze.compute_signing_root(message, later_domain)),
            False,
        ),
        # Malformed public keys and signatures
        (b"\x11" * 48, FIRST, amount, signature, False),
        (b"\xff" * 48, FIRST, amount, signature, False),
        (infinity_pubkey, FIRST, amount, infinity, False),
        (pubkeys[0], FIRST, amount, b"\x00" * 96, False),
        (pubkeys[0], FIRST, amount, b"\x99" * 96, False),
        (pubkeys[0], FIRST, amount, infinity, False),
    ]
    for pubkey, credentials, value, signed, expected in cases:
        credentials, value = heze.Bytes32(credentials), heze.Gwei(value)
        assert expected == heze.is_valid_deposit_signature(
            heze.BLSPubkey(pubkey), credentials, value, heze.BLSSignature(signed)
        )
        assert expected == izar.is_valid_legacy_deposit_signature(
            izar.Bytes48(pubkey), credentials, value, izar.Bytes96(signed)
        )
