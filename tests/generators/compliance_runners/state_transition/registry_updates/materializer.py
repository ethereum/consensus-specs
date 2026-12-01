"""Materialize ``process_registry_updates`` epoch vectors."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_to
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from tests.generators.compliance_runners.state_transition.materializer import (
    ConcretizingMaterializer,
)

from .concretization import STRATEGY
from .target import TARGET

if TYPE_CHECKING:
    from tests.generators.compliance_runners.gen_base.gen_typing import TestCasePart


class RegistryUpdatesMaterializer(ConcretizingMaterializer):
    runner_name = "epoch_processing"
    handler_name = "registry_updates"
    strategy = STRATEGY

    def materialize_concrete_attributes(
        self, solution: Any, attributes: dict[str, Any]
    ) -> tuple[dict, list[TestCasePart]]:
        spec = self.spec
        branches = attributes["branches"]
        pending = {"queues_validator", "activates_validator"}
        pre = create_genesis_state(
            spec,
            validator_balances=[
                0 if branch in pending else spec.MAX_EFFECTIVE_BALANCE for branch in branches
            ],
            activation_threshold=spec.MIN_ACTIVATION_BALANCE,
        )
        spec.process_slots(pre, spec.Slot(3 * spec.SLOTS_PER_EPOCH - 1))
        for index, branch in enumerate(branches):
            validator = pre.validators[index]
            if branch in pending:
                validator.effective_balance = spec.MIN_ACTIVATION_BALANCE
                pre.balances[index] = spec.MIN_ACTIVATION_BALANCE
                if branch == "activates_validator":
                    validator.activation_eligibility_epoch = pre.finalized_checkpoint.epoch
            elif branch == "ejects_validator":
                validator.effective_balance = spec.Gwei(spec.config.EJECTION_BALANCE)
                pre.balances[index] = validator.effective_balance
        run_epoch_processing_to(spec, pre, "process_registry_updates")
        post = pre.copy()
        spec.process_registry_updates(post)
        claimed = self.claimed_record(TARGET, solution)
        return {"description": "process_registry_updates", "claimed": claimed}, [
            ("pre", "ssz", pre.encode_bytes()),
            ("post", "ssz", post.encode_bytes()),
        ]


MATERIALIZER = RegistryUpdatesMaterializer
