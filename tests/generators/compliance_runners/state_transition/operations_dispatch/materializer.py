"""Materialize block vectors that exercise Gloas operation dispatch."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from eth_consensus_specs.test.helpers.attestations import get_valid_attestation, sign_attestation
from eth_consensus_specs.test.helpers.block import apply_empty_block, build_empty_block
from eth_consensus_specs.test.helpers.payload_attestation import prepare_signed_payload_attestation
from eth_consensus_specs.test.helpers.state import next_slots
from tests.generators.compliance_runners.state_transition.aspects_helpers.entity_reference import (
    distinct_indices,
)
from tests.generators.compliance_runners.state_transition.materializer.operations import (
    OperationBlockMaterializer,
)
from tests.generators.compliance_runners.state_transition.validation_helpers import bls_enabled

from .target import TARGET

if TYPE_CHECKING:
    from tests.generators.compliance_runners.gen_base.gen_typing import TestCasePart


class OperationsDispatchMaterializer(OperationBlockMaterializer):
    def _missed_slot_state(self) -> Any:
        spec = self.spec
        pre = self._genesis()
        for slot in (1, 2, 3):
            apply_empty_block(spec, pre, slot)
        next_slots(spec, pre, 1)  # Slot 4 has no block; the parent block is at slot 3.
        pre.execution_payload_availability[3] = spec.Boolean(1)
        pre.execution_payload_availability[4] = spec.Boolean(0)
        return pre

    def _populate(self, scenario: str, pre: Any, block: Any) -> None:
        spec, body = self.spec, block.body
        if scenario == "all_lists":
            fields = (
                "proposer_slashings",
                "proposer_slashings",
                "attester_slashings",
                "attestations",
                "voluntary_exits",
                "bls_to_execution_changes",
                "payload_attestations",
            )
            indices = distinct_indices(self.rng, len(pre.validators), len(fields))
            for field, index in zip(fields, indices, strict=True):
                getattr(body, field).append(self._operation(field, pre, block, index))
        elif scenario == "slash_before_exit":
            shared_index = self.rng.randrange(len(pre.validators))
            for field in ("proposer_slashings", "voluntary_exits"):
                getattr(body, field).append(self._operation(field, pre, block, shared_index))
        elif scenario == "invalid_payload_attestation":
            mismatched_root = bytearray(self.rng.getrandbits(256).to_bytes(32, "big"))
            if mismatched_root == bytes(block.parent_root):
                mismatched_root[0] ^= 1
            body.payload_attestations.append(
                prepare_signed_payload_attestation(
                    spec,
                    pre,
                    slot=int(pre.slot),
                    beacon_block_root=spec.Root(bytes(mismatched_root)),
                )
            )
        elif scenario in ("parent_slot_matches", "parent_slot_mismatches"):
            advanced = pre.copy()
            spec.process_slots(advanced, spec.Slot(5))
            attestation = get_valid_attestation(
                spec,
                advanced,
                slot=4,
                beacon_block_root=spec.get_block_root_at_slot(advanced, spec.Slot(4)),
            )
            attestation.data.index = spec.CommitteeIndex(
                1 if scenario == "parent_slot_matches" else 0
            )
            sign_attestation(spec, advanced, attestation)
            body.attestations.append(attestation)
        else:
            raise ValueError(f"unknown dispatch scenario: {scenario}")

    @bls_enabled()
    def materialize_solution(self, solution: Any) -> tuple[dict, list[TestCasePart]]:
        spec = self.spec
        scenario = solution.scenario
        pre = (
            self._missed_slot_state()
            if scenario.startswith("parent_slot_")
            else self._parent_state()
        )
        block = build_empty_block(spec, pre, slot=int(pre.slot) + 1)
        self._populate(scenario, pre, block)
        valid_block = None
        if scenario == "slash_before_exit":
            valid_block = block.copy()
            valid_block.body.voluntary_exits.pop()
        elif scenario == "invalid_payload_attestation":
            valid_block = block.copy()
            valid_block.body.payload_attestations.pop()
        return self._finish(
            pre,
            block,
            valid_block,
            self.claimed_record(TARGET, solution),
            f"process_operations dispatch: {scenario}",
        )


MATERIALIZER = OperationsDispatchMaterializer
