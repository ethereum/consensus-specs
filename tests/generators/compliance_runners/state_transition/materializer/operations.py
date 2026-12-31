"""Shared fixtures for signed Gloas operation blocks."""

from __future__ import annotations

from typing import Any, ClassVar, TYPE_CHECKING

from eth_consensus_specs.test.helpers.attestations import get_valid_attestation
from eth_consensus_specs.test.helpers.attester_slashings import (
    get_valid_attester_slashing_by_indices,
)
from eth_consensus_specs.test.helpers.block import build_empty_block
from eth_consensus_specs.test.helpers.bls_to_execution_changes import get_signed_address_change
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from eth_consensus_specs.test.helpers.payload_attestation import prepare_signed_payload_attestation
from eth_consensus_specs.test.helpers.proposer_slashings import get_valid_proposer_slashing
from eth_consensus_specs.test.helpers.voluntary_exits import prepare_signed_exits
from tests.generators.compliance_runners.state_transition.materializer import (
    materialize_operation_block,
    Materializer,
)

if TYPE_CHECKING:
    from tests.generators.compliance_runners.gen_base.gen_typing import TestCasePart


class OperationBlockMaterializer(Materializer):
    runner_name = "sanity"
    handler_name = "blocks"
    config_overrides: ClassVar[dict[str, Any]] = {"GLOAS_FORK_EPOCH": 0}

    def _genesis(self) -> Any:
        spec = self.spec
        return create_genesis_state(
            spec,
            validator_balances=[spec.MAX_EFFECTIVE_BALANCE] * 64,
            activation_threshold=spec.MAX_EFFECTIVE_BALANCE,
        )

    def _parent_state(self) -> Any:
        spec = self.spec
        pre = self._genesis()
        pre.slot = spec.Slot(
            int(spec.config.SHARD_COMMITTEE_PERIOD) * int(spec.SLOTS_PER_EPOCH) + 2
        )
        parent = build_empty_block(spec, pre, slot=int(pre.slot) + 1)
        spec.state_transition(pre, spec.SignedBeaconBlock(message=parent), validate_result=False)
        return pre

    def _operation(self, field, pre, block, index):
        spec = self.spec
        if field == "proposer_slashings":
            return get_valid_proposer_slashing(
                spec, pre, slashed_index=index, signed_1=True, signed_2=True
            )
        if field == "attester_slashings":
            return get_valid_attester_slashing_by_indices(
                spec, pre, [index], slot=int(pre.slot), signed_1=True, signed_2=True
            )
        if field == "attestations":
            return get_valid_attestation(spec, pre, slot=int(pre.slot), signed=True)
        if field == "voluntary_exits":
            return prepare_signed_exits(spec, pre, [index])[0]
        if field == "bls_to_execution_changes":
            return get_signed_address_change(spec, pre, validator_index=index)
        if field == "payload_attestations":
            return prepare_signed_payload_attestation(
                spec, pre, slot=int(pre.slot), beacon_block_root=block.parent_root
            )
        raise ValueError(f"unknown operation list: {field}")

    def _finish(
        self, pre, block, valid_block, claimed, description
    ) -> tuple[dict, list[TestCasePart]]:
        spec = self.spec
        signed_block, post = materialize_operation_block(spec, pre, block, valid_block=valid_block)

        meta = {
            "description": description,
            "bls_setting": 1,
            "blocks_count": 1,
            "claimed": claimed,
        }
        parts: list[TestCasePart] = [
            ("pre", "ssz", pre.encode_bytes()),
            ("blocks_0", "ssz", signed_block.encode_bytes()),
        ]
        if post is not None:
            parts.append(("post", "ssz", post.encode_bytes()))
        return meta, parts
