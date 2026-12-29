"""
Two branches can process the same deposits at different times, before or after
the Izar upgrade. As long as neither finalizes a block that conflicts with the
other, no validator index has a different public key or execution address on the
two branches, and no public key has a different index. PQ registrations are
assumed to have stopped at a cutoff that both branches finalized before they
split, and withdrawal credentials to have a 0x00, 0x01 or 0x02 prefix.

These tests run Heze states through the upgrade with both specs, so they
generate no reference vectors.
"""

import importlib
from copy import copy
from functools import cache
from random import Random

import pytest

from eth_consensus_specs.test.context import get_copy_of_spec, spec_with_config_overrides
from eth_consensus_specs.test.helpers.deposits import prepare_deposit_request
from eth_consensus_specs.test.helpers.genesis import create_genesis_state

# The first deposits are from before Heze
HEZE_EPOCH = 3
F = 6
# Both branches share all blocks up to the middle of this epoch
SPLIT_EPOCH = F - 2
COUNT = 64
REGISTERED = 48
FIRST = b"\x01" + b"\x00" * 11 + b"\xa1" * 20
SECOND = b"\x02" + b"\x00" * 11 + b"\xa2" * 20
BLS = b"\x00" * 12 + b"\xa3" * 20


@pytest.fixture
def specs(request):
    if request.node.callspec.params["preset"] != "minimal":
        pytest.skip("too slow")
    heze = importlib.import_module("eth_consensus_specs.heze.minimal")
    izar = importlib.import_module("eth_consensus_specs.izar.minimal")
    config = {"HEZE_FORK_EPOCH": HEZE_EPOCH}
    heze, _ = spec_with_config_overrides(get_copy_of_spec(heze), config)
    config = {**config, "IZAR_FORK_EPOCH": F}
    izar, _ = spec_with_config_overrides(get_copy_of_spec(izar), config)
    return heze, izar


@cache
def get_deposit(spec, key, withdrawal_credentials, eth, signed):
    return prepare_deposit_request(
        spec,
        key,
        eth * spec.EFFECTIVE_BALANCE_INCREMENT,
        withdrawal_credentials=withdrawal_credentials,
        signed=signed,
    )


class Branch:
    def __init__(self, heze, izar):
        self.heze, self.izar, self.spec = heze, izar, heze
        balances = [heze.MIN_ACTIVATION_BALANCE] * COUNT
        self.state = create_genesis_state(heze, balances, heze.MIN_ACTIVATION_BALANCE)
        for index in range(REGISTERED):
            self.state.validator_pq_registrations.append(
                heze.ValidatorPQRegistration(
                    validator_index=index,
                    pq_data=(index + 1).to_bytes(2, "little") * 40,
                    target_index=index,
                    sweep_threshold=2048,
                    slot=1,
                )
            )
        # Finalize the registrations
        self.advance_to_epoch(2)
        self.finalize(1)

    def copy(self):
        branch = copy(self)
        branch.state = self.state.copy()
        return branch

    def advance_to(self, slot):
        fork_slot = self.heze.compute_start_slot_at_epoch(F)
        if self.spec is self.heze and slot >= fork_slot:
            self.heze.process_slots(self.state, fork_slot)
            self.state = self.izar.upgrade_to_izar(self.state)
            self.spec = self.izar
        if self.state.slot < slot:
            self.spec.process_slots(self.state, slot)

    def advance_to_epoch(self, epoch):
        self.advance_to(self.heze.compute_start_slot_at_epoch(epoch))

    def finalize(self, epoch):
        self.state.finalized_checkpoint = self.spec.Checkpoint(epoch=epoch)

    def process_deposits(self, deposits):
        """
        Process the next block, whose parent has ``deposits`` in its payload.
        """
        self.advance_to(self.state.slot + 1)
        requests = self.spec.ExecutionRequests(
            deposits=self.spec.DepositRequests(
                data=[get_deposit(self.spec, *deposit) for deposit in deposits]
            )
        )
        self.spec.apply_parent_execution_payload(self.state, requests)

    def get_validators(self):
        """
        The public key and execution address of each validator, which before the
        upgrade are the ones that it will get there.
        """
        if self.spec is self.izar:
            return [(v.pubkey, v.execution_address) for v in self.state.validators]
        validators = [
            (
                v.pubkey[:40],
                v.withdrawal_credentials[12:]
                if self.spec.has_execution_withdrawal_credential(v)
                else self.izar.ExecutionAddress(),
            )
            for v in self.state.validators
        ]
        for registration in self.state.validator_pq_registrations:
            _, address = validators[registration.validator_index]
            validators[registration.validator_index] = (registration.pq_data[:40], address)
        return validators


def assert_same_validators(branches):
    """
    Check the claim, and return how many validators only one branch has.
    """
    first, second = sorted((branch.get_validators() for branch in branches), key=len)
    assert second[: len(first)] == first
    assert len({pubkey for pubkey, _ in second}) == len(second)
    return len(second) - len(first)


def test_deposit_in_last_payload_before_upgrade(specs):
    """
    A payload from before the upgrade has a deposit for a new validator. Only
    the branch whose next block is also before the upgrade processes it.
    """
    branch = Branch(*specs)
    fork_slot = branch.heze.compute_start_slot_at_epoch(F)
    branch.advance_to_epoch(SPLIT_EPOCH)
    branch.process_deposits([(COUNT, FIRST, 1, True)])
    branch.advance_to(fork_slot - 2)
    before, after = branch.copy(), branch.copy()
    before.process_deposits([(COUNT + 1, FIRST, 1, True)])
    after.advance_to(fork_slot - 1)
    after.process_deposits([(COUNT + 1, FIRST, 1, True)])
    assert before.spec is before.heze
    assert after.spec is after.izar

    # Finality of the shared blocks creates the first validator on both
    for branch in (before, after):
        branch.advance_to_epoch(F + 1)
        branch.finalize(F - 1)
        branch.advance_to_epoch(F + 2)
        assert len(branch.state.validators) == COUNT + 1
    assert assert_same_validators((before, after)) == 0

    # The second one exists only once a branch finalizes the block before the upgrade
    before.finalize(F)
    for branch in (before, after):
        branch.advance_to_epoch(F + 3)
    assert assert_same_validators((before, after)) == 1


def run_random_branches(specs, seed):
    """
    Check random deposits, exits and finality on two branches after each epoch,
    and return how often only one of the branches had some validator.
    """
    rng = Random(seed)

    def get_random_deposits():
        return [
            (
                rng.choice(
                    [rng.randrange(COUNT), COUNT + rng.randrange(24), COUNT + rng.randrange(24)]
                ),
                rng.choice([FIRST, FIRST, SECOND, SECOND, BLS]),
                rng.choice([1, 1, 32, 100]),
                rng.random() < 0.7,
            )
            for _ in range(rng.randrange(4))
        ]

    branch = Branch(*specs)
    split_slot = branch.heze.compute_start_slot_at_epoch(SPLIT_EPOCH) + rng.randrange(1, 8)
    while branch.state.slot < split_slot:
        branch.process_deposits(get_random_deposits())

    branches = (branch, branch.copy())
    # Only the first branch finalizes blocks that the other does not have
    last_finalized_epochs = (F + 4, SPLIT_EPOCH)
    differences = 0
    for epoch in range(SPLIT_EPOCH + 1, F + 5):
        for branch, last_finalized_epoch in zip(branches, last_finalized_epochs, strict=True):
            for _ in range(rng.randrange(3)):
                branch.process_deposits(get_random_deposits())
            if rng.random() < 0.5:
                branch.spec.initiate_validator_exit(branch.state, rng.randrange(COUNT))
            branch.advance_to_epoch(epoch)
            finalized_epoch = branch.state.finalized_checkpoint.epoch
            latest = min(epoch - 1, last_finalized_epoch)
            if finalized_epoch < latest:
                branch.finalize(rng.randrange(finalized_epoch, latest + 1))
        differences += assert_same_validators(branches) > 0
    return differences


def test_random_deposits(specs):
    # Some of the runs must create a validator on one branch before the other
    assert sum(run_random_branches(specs, seed) for seed in range(8)) > 0
