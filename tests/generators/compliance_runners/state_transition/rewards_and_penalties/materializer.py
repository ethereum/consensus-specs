"""Materialize ``process_rewards_and_penalties`` epoch vectors."""

from __future__ import annotations

from typing import Any, TYPE_CHECKING

from eth_consensus_specs.test.helpers.epoch_processing import run_epoch_processing_to
from eth_consensus_specs.test.helpers.genesis import create_genesis_state
from tests.generators.compliance_runners.state_transition.materializer import Materializer

from .target import TARGET

if TYPE_CHECKING:
    from tests.generators.compliance_runners.gen_base.gen_typing import TestCasePart


class RewardsAndPenaltiesMaterializer(Materializer):
    runner_name = "epoch_processing"
    handler_name = "rewards_and_penalties"

    def materialize_solution(self, solution: Any) -> tuple[dict, list[TestCasePart]]:
        spec = self.spec
        count = 64
        pre = create_genesis_state(
            spec,
            validator_balances=[spec.MAX_EFFECTIVE_BALANCE] * count,
            activation_threshold=spec.MAX_EFFECTIVE_BALANCE,
        )
        after_genesis = solution.after_genesis
        if after_genesis:
            leaking = solution.in_inactivity_leak
            epoch = spec.MIN_EPOCHS_TO_INACTIVITY_PENALTY + 2 if leaking else 1
            spec.process_slots(pre, spec.compute_start_slot_at_epoch(spec.Epoch(epoch + 1)) - 1)
            all_flags = spec.ParticipationFlags((1 << len(spec.PARTICIPATION_FLAG_WEIGHTS)) - 1)
            missed_flags = spec.ParticipationFlags(0)
            if leaking and not solution.has_inactivity_penalty:
                # A timely target avoids the inactivity penalty even when source was late.
                missed_flags = spec.ParticipationFlags(1 << int(spec.TIMELY_TARGET_FLAG_INDEX))
            reward_index = self.rng.randrange(count) if solution.has_flag_reward else None
            for index in range(count):
                pre.previous_epoch_participation[index] = (
                    missed_flags
                    if solution.has_flag_penalty and index != reward_index
                    else all_flags
                )
                if solution.has_inactivity_penalty:
                    pre.inactivity_scores[index] = int(spec.config.INACTIVITY_SCORE_BIAS) * 8
                else:
                    pre.inactivity_scores[index] = 0
        run_epoch_processing_to(spec, pre, "process_rewards_and_penalties")
        post = pre.copy()
        spec.process_rewards_and_penalties(post)
        claimed = self.claimed_record(TARGET, solution)
        return {"description": "process_rewards_and_penalties", "claimed": claimed}, [
            ("pre", "ssz", pre.encode_bytes()),
            ("post", "ssz", post.encode_bytes()),
        ]


MATERIALIZER = RewardsAndPenaltiesMaterializer
