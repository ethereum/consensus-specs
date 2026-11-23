from pysetup.constants import EIP8453

from .base import BaseSpecBuilder


class EIP8453SpecBuilder(BaseSpecBuilder):
    fork: str = EIP8453

    @classmethod
    def imports(cls, preset_name: str):
        return f"""
from dataclasses import replace
from typing import cast

from eth_consensus_specs.pq import {preset_name} as pq
"""

    @classmethod
    def sundry_functions(cls) -> str:
        return """
_get_upgraded_state = get_upgraded_state
_get_upgraded_pq_state = cache_this(
    lambda state: (state.hash_tree_root(), repr(config), repr(pq.config)),
    _get_upgraded_state, lru_size=64)


def get_upgraded_state(state: pq.BeaconState | BeaconState) -> BeaconState:
    if isinstance(state, pq.BeaconState):
        return _get_upgraded_pq_state(state).copy()
    return state
"""

    @classmethod
    def deprecate_constants(cls) -> set[str]:
        return {
            "FINALIZED_ROOT_GINDEX_GLOAS",
        }

    @classmethod
    def deprecate_config_vars(cls) -> set[str]:
        return {
            "AGGREGATE_DUE_BPS_PQ",
            "AGGREGATION_CUTOFF_BPS",
            "AGGREGATOR_DELAY_BPS",
            "X_MAX_COMMITTEE_COUNT_PER_SLOT",
        }

    @classmethod
    def deprecate_containers(cls) -> set[str]:
        return {
            "AggregateAndProof",
            "CommitteeBits",
            "LatestMessage",
            "SignedAggregateAndProof",
        }

    @classmethod
    def deprecate_functions(cls) -> set[str]:
        return {
            "calculate_committee_fraction",
            "compute_adversarial_weight",
            "compute_builder_pending_payments",
            "compute_builder_pending_withdrawals",
            "compute_builders",
            "compute_committee_weight_between_slots",
            "compute_empty_slot_support_discount",
            "compute_honest_ffg_support_for_current_target",
            "compute_on_chain_aggregate",
            "compute_pending_deposits",
            "compute_proposer_score",
            "compute_pulled_up_tip",
            "compute_safety_threshold",
            "compute_validators",
            "filter_node_tree",
            "find_latest_confirmed_descendant",
            "get_adversarial_weight",
            "get_aggregate_and_proof",
            "get_aggregate_and_proof_signature",
            "get_aggregate_due_ms",
            "get_aggregation_cutoff_ms",
            "get_attestation_participation_flag_indices",
            "get_attestation_score",
            "get_beacon_committee",
            "get_builder_payment_quorum_threshold",
            "get_builder_pq_registrations",
            "get_checkpoint_block",
            "get_checkpoint_for_block",
            "get_committee_assignment",
            "get_committee_count_per_slot",
            "get_current_balance_source",
            "get_current_target",
            "get_current_target_score",
            "get_equivocation_score",
            "get_fast_confirmation_store",
            "get_finality_delay",
            "get_filtered_node_tree",
            "get_flag_index_deltas",
            "get_inactivity_penalty_deltas",
            "get_latest_block_slot",
            "get_latest_confirmed",
            "get_latest_message_epoch",
            "get_node_support_between_slots",
            "get_previous_balance_source",
            "get_proposer_head",
            "get_proposer_score",
            "get_pulled_up_head_state",
            "get_restart_resilient_confirmed_root",
            "get_slot_committee",
            "get_support_discount",
            "get_supported_node",
            "get_unslashed_participating_indices",
            "get_validator_pq_registrations",
            "get_voting_source",
            "get_weight",
            "is_aggregator",
            "is_attestation_same_slot",
            "is_confirmed_chain_safe",
            "is_in_inactivity_leak",
            "is_ffg_competitive",
            "is_finalization_ok",
            "is_head_late",
            "is_head_weak",
            "is_one_confirmed",
            "is_parent_strong",
            "is_proposer_equivocation",
            "is_proposing_on_time",
            "on_attestation",
            "on_attester_slashing",
            "on_fast_confirmation",
            "on_inclusion_list",
            "on_tick_per_slot",
            "process_justification_and_finalization",
            "process_participation_flag_updates",
            "process_rewards_and_penalties",
            "record_block_timeliness",
            "should_apply_proposer_boost",
            "should_broadcast_aggregate",
            "store_target_checkpoint_state",
            "update_checkpoints",
            "update_fast_confirmation_variables",
            "update_latest_messages",
            "update_proposer_boost_root",
            "update_unrealized_checkpoints",
            "upgrade_to_heze",
            "upgrade_to_pq",
            "validate_attester_slashing_gossip",
            "validate_beacon_aggregate_and_proof_gossip",
            "validate_beacon_attestation_gossip",
            "validate_execution_payload_envelope_gossip",
            "validate_inclusion_list_gossip",
            "validate_on_attestation",
            "validate_target_epoch_against_current_time",
            "verify_attestation_payload_status",
            "weigh_justification_and_finalization",
            "will_current_target_be_justified",
            "will_no_conflicting_checkpoint_be_justified",
        }
