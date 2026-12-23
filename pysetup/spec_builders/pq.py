from pysetup.constants import PQ

from .base import BaseSpecBuilder


class PQSpecBuilder(BaseSpecBuilder):
    fork: str = PQ

    @classmethod
    def imports(cls, preset_name: str):
        return f"""
from eth_consensus_specs.izar import {preset_name} as izar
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
    def hardcoded_ssz_dep_constants(cls) -> dict[str, str]:
        return {
            "ATTESTING_SET_GINDEX_PQ": "GeneralizedIndex(11892)",
            "RANDAO_MIXES_GINDEX_PQ": "GeneralizedIndex(360)",
            "EXECUTION_BLOCK_HASH_GINDEX_PQ": "GeneralizedIndex(2856)",
            "FINALIZED_ROOT_GINDEX_PQ": "GeneralizedIndex(735)",
        }

    @classmethod
    def deprecate_presets(cls) -> set[str]:
        return {
            "MAX_ATTESTATIONS_ELECTRA",
        }

    @classmethod
    def deprecate_config_vars(cls) -> set[str]:
        return {
            "SUBNETS_PER_NODE",
        }

    @classmethod
    def deprecate_functions(cls) -> set[str]:
        return {
            "compute_on_chain_aggregate",
            "upgrade_to_izar",
        }
