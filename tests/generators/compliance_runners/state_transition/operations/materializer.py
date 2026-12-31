"""Build signed Gloas blocks with one operation list at a time."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.block import build_empty_block
from tests.generators.compliance_runners.state_transition.aspects_helpers.entity_reference import (
    distinct_indices,
)
from tests.generators.compliance_runners.state_transition.materializer.operations import (
    OperationBlockMaterializer,
)
from tests.generators.compliance_runners.state_transition.validation_helpers import bls_enabled

from .observation import signature_owner
from .target import TARGET

if TYPE_CHECKING:
    from tests.generators.compliance_runners.gen_base.gen_typing import TestCasePart


class OperationsMaterializer(OperationBlockMaterializer):
    def _rng_for_solution(self, solution):
        # Pair positive and negative cases with identical validators and graffiti.
        return super()._rng_for_solution((solution.operation_list, solution.list_size))

    def _fill_attestations(self, pre, items):
        # Committees in one epoch are disjoint. Walk back from the parent so
        # each entry adds a new participant even on small mainnet committees.
        spec = self.spec
        start = spec.compute_start_slot_at_epoch(spec.get_current_epoch(pre))
        for slot in range(int(pre.slot), int(start) - 1, -1):
            for validator in spec.get_beacon_committee(pre, spec.Slot(slot), 0):
                items.append(
                    get_valid_attestation(
                        spec,
                        pre,
                        slot=slot,
                        signed=True,
                        filter_participant_set={validator}.intersection,
                    )
                )
                if len(items) == items.LIMIT:
                    return
        raise ValueError("insufficient distinct attesters to fill the list")

    @bls_enabled()
    def materialize_solution(self, solution: Any) -> tuple[dict, list[TestCasePart]]:
        spec = self.spec
        pre = self._parent_state()
        block = build_empty_block(spec, pre, slot=int(pre.slot) + 1)
        block.body.graffiti = spec.Bytes32(self.rng.getrandbits(256).to_bytes(32, "big"))
        field = solution.operation_list
        valid_block = None
        if field != "empty":
            items = getattr(block.body, field)
            count = 1 if solution.list_size == "single" else int(items.LIMIT)
            if field == "attestations" and solution.list_size == "full":
                self._fill_attestations(pre, items)
            else:
                for index in distinct_indices(self.rng, len(pre.validators), count):
                    items.append(self._operation(field, pre, block, index))
            if solution.zero_tail_signature:
                # Preserve the effects of every valid item when computing the fallback root.
                valid_block = block.copy()
                getattr(valid_block.body, field).pop()
                signature_owner(field, items[-1]).signature = spec.BLSSignature()

        status = "zero final signature" if solution.zero_tail_signature else "valid"
        return self._finish(
            pre,
            block,
            valid_block,
            self.claimed_record(TARGET, solution),
            f"process_operations: {field} ({solution.list_size}, {status})",
        )


MATERIALIZER = OperationsMaterializer
