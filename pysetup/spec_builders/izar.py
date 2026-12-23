from pysetup.constants import IZAR

from .base import BaseSpecBuilder


class IzarSpecBuilder(BaseSpecBuilder):
    fork: str = IZAR

    @classmethod
    def imports(cls, preset_name: str):
        return f"""
from hashlib import shake_256 as shake256_hash

from eth_consensus_specs.heze import {preset_name} as heze
from eth_consensus_specs.utils import xmss
"""

    @classmethod
    def sundry_functions(cls) -> str:
        return """
def _registry_key(state):
    return (
        state.validators.hash_tree_root(),
        state.attesting_sets.hash_tree_root(),
    )

_get_total_active_stake = get_total_active_stake
get_total_active_stake = cache_this(
    lambda state: (_registry_key(state), compute_epoch_at_slot(state.slot)),
    _get_total_active_stake, lru_size=10)

get_total_active_balance = cache_this(
    lambda state: (_registry_key(state), compute_epoch_at_slot(state.slot)),
    _get_total_active_balance, lru_size=10)

get_base_reward = cache_this(
    lambda state, index, *args: (_registry_key(state), state.slot, index, *args),
    _get_base_reward, lru_size=2048)

get_committee_count_per_slot = cache_this(
    lambda state, epoch: (_registry_key(state), epoch),
    _get_committee_count_per_slot, lru_size=SLOTS_PER_EPOCH * 3)

get_active_validator_indices = cache_this(
    lambda state, epoch: (_registry_key(state), epoch),
    _get_active_validator_indices, lru_size=3)

get_beacon_committee = cache_this(
    lambda state, slot, index: (_registry_key(state), state.randao_mixes.hash_tree_root(), slot, index),
    _get_beacon_committee, lru_size=SLOTS_PER_EPOCH * MAX_COMMITTEES_PER_SLOT * 3)

get_attesting_indices = cache_this(
    lambda state, attestation: (
        state.randao_mixes.hash_tree_root(), _registry_key(state), attestation.hash_tree_root()
    ),
    _get_attesting_indices, lru_size=SLOTS_PER_EPOCH * MAX_COMMITTEES_PER_SLOT * 3)"""

    @classmethod
    def deprecate_constants(cls) -> set[str]:
        return {
            "BUILDER_WITHDRAWAL_PREFIX",
            "COMPOUNDING_WITHDRAWAL_PREFIX",
            "CURRENT_SYNC_COMMITTEE_GINDEX_GLOAS",
            "DOMAIN_AGGREGATE_AND_PROOF",
            "DOMAIN_BLS_TO_EXECUTION_CHANGE",
            "DOMAIN_CONTRIBUTION_AND_PROOF",
            "DOMAIN_SELECTION_PROOF",
            "DOMAIN_SYNC_COMMITTEE",
            "DOMAIN_SYNC_COMMITTEE_SELECTION_PROOF",
            "DOMAIN_VOLUNTARY_EXIT",
            "ETH1_ADDRESS_WITHDRAWAL_PREFIX",
            "G2_POINT_AT_INFINITY",
            "MAX_REQUEST_LIGHT_CLIENT_UPDATES",
            "NEXT_SYNC_COMMITTEE_GINDEX_GLOAS",
            "SYNC_COMMITTEE_SUBNET_COUNT",
            "SYNC_REWARD_WEIGHT",
            "TARGET_AGGREGATORS_PER_COMMITTEE",
            "TARGET_AGGREGATORS_PER_SYNC_SUBCOMMITTEE",
        }

    @classmethod
    def deprecate_presets(cls) -> set[str]:
        return {
            "EPOCHS_PER_SYNC_COMMITTEE_PERIOD",
            "MAX_ATTESTATIONS_ELECTRA",
            "MAX_ATTESTER_SLASHINGS_ELECTRA",
            "MAX_BLS_TO_EXECUTION_CHANGES",
            "MAX_PAYLOAD_ATTESTATIONS",
            "MAX_VOLUNTARY_EXITS",
            "MIN_SYNC_COMMITTEE_PARTICIPANTS",
            "PTC_SIZE",
            "SYNC_COMMITTEE_SIZE",
            "UPDATE_TIMEOUT",
        }

    @classmethod
    def deprecate_config_vars(cls) -> set[str]:
        return {
            "AGGREGATE_DUE_BPS_GLOAS",
            "CONTRIBUTION_DUE_BPS_GLOAS",
            "SUBNETS_PER_NODE",
            "SYNC_MESSAGE_DUE_BPS_GLOAS",
        }

    @classmethod
    def deprecate_containers(cls) -> set[str]:
        return {
            "AggregateAndProof",
            "BLSToExecutionChange",
            "BLSToExecutionChanges",
            "BuilderPQRegistration",
            "BuilderPQRegistrations",
            "ContributionAndProof",
            "CurrentSyncCommitteeBranch",
            "ExecutionBranch",
            "FinalityBranch",
            "IndexedPayloadAttestation",
            "LightClientBootstrap",
            "LightClientFinalityUpdate",
            "LightClientHeader",
            "LightClientOptimisticUpdate",
            "LightClientStore",
            "LightClientUpdate",
            "LightClientUpdates",
            "NextSyncCommitteeBranch",
            "PayloadAttestation",
            "PayloadAttestations",
            "PayloadTimelinessCommitteeBits",
            "PayloadTimelinessCommitteeIndices",
            "SignedAggregateAndProof",
            "SignedBLSToExecutionChange",
            "SignedContributionAndProof",
            "SignedVoluntaryExit",
            "SyncAggregate",
            "SyncAggregatorSelectionData",
            "SyncCommittee",
            "SyncCommitteeBits",
            "SyncCommitteeContribution",
            "SyncCommitteeMessage",
            "SyncCommitteePubkeys",
            "SyncSubcommitteeBits",
            "Syncnets",
            "ValidatorPQRegistration",
            "ValidatorPQRegistrations",
            "VoluntaryExit",
            "VoluntaryExits",
        }

    @classmethod
    def deprecate_functions(cls) -> set[str]:
        return {
            "add_builder_to_registry",
            "apply_light_client_update",
            "block_to_light_client_header",
            "bls_aggregate_signatures",
            "compute_on_chain_aggregate",
            "compute_subnets_for_sync_committee",
            "compute_sync_committee_period",
            "compute_sync_committee_period_at_slot",
            "create_light_client_bootstrap",
            "create_light_client_finality_update",
            "create_light_client_optimistic_update",
            "create_light_client_update",
            "current_sync_committee_gindex_at_slot",
            "eth_aggregate_pubkeys",
            "eth_fast_aggregate_verify",
            "finalized_root_gindex_at_slot",
            "get_aggregate_and_proof",
            "get_aggregate_and_proof_signature",
            "get_aggregate_due_ms",
            "get_aggregate_signature",
            "get_contribution_and_proof",
            "get_contribution_and_proof_signature",
            "get_contribution_due_ms",
            "get_epoch_signature",
            "get_index_for_new_builder",
            "get_indexed_payload_attestation",
            "get_lc_execution_root",
            "get_max_effective_balance",
            "get_next_sync_committee",
            "get_next_sync_committee_indices",
            "get_safety_threshold",
            "get_slot_signature",
            "get_sync_committee_message",
            "get_sync_committee_selection_proof",
            "get_sync_message_due_ms",
            "get_sync_subcommittee_pubkeys",
            "has_compounding_withdrawal_credential",
            "has_eth1_withdrawal_credential",
            "has_execution_withdrawal_credential",
            "initialize_light_client_store",
            "is_aggregator",
            "is_assigned_to_sync_committee",
            "is_better_update",
            "is_builder_withdrawal_credential",
            "is_compounding_withdrawal_credential",
            "is_finality_update",
            "is_full_validator_set_covered",
            "is_next_sync_committee_known",
            "is_non_strict_superset",
            "is_pending_validator",
            "is_sync_committee_aggregator",
            "is_sync_committee_update",
            "is_valid_builder_deposit_signature",
            "is_valid_deposit_signature",
            "is_valid_indexed_payload_attestation",
            "is_valid_light_client_header",
            "is_valid_normalized_merkle_branch",
            "is_valid_switch_to_compounding_request",
            "next_sync_committee_gindex_at_slot",
            "normalize_merkle_branch",
            "notify_ptc_messages",
            "process_bls_to_execution_change",
            "process_builder_deposit_request",
            "process_builder_pq_registration_request",
            "process_deposit_request",
            "process_light_client_finality_update",
            "process_light_client_optimistic_update",
            "process_light_client_store_force_update",
            "process_light_client_update",
            "process_payload_attestation",
            "process_sync_aggregate",
            "process_sync_committee_contributions",
            "process_sync_committee_updates",
            "process_validator_pq_registration_request",
            "process_voluntary_exit",
            "queue_excess_active_balance",
            "switch_to_compounding_validator",
            "upgrade_attestation_to_gloas",
            "upgrade_attester_slashing_to_gloas",
            "upgrade_indexed_attestation_to_gloas",
            "upgrade_lc_bootstrap_to_gloas",
            "upgrade_lc_finality_update_to_gloas",
            "upgrade_lc_header_to_gloas",
            "upgrade_lc_optimistic_update_to_gloas",
            "upgrade_lc_store_to_gloas",
            "upgrade_lc_update_to_gloas",
            "upgrade_to_heze",
            "validate_beacon_aggregate_and_proof_gossip",
            "validate_bls_to_execution_change_gossip",
            "validate_light_client_update",
            "validate_sync_committee_contribution_and_proof_gossip",
            "validate_sync_committee_message_gossip",
            "validate_voluntary_exit_gossip",
        }
