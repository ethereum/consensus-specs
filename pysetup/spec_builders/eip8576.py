from pysetup.constants import EIP8576

from .base import BaseSpecBuilder


class EIP8576SpecBuilder(BaseSpecBuilder):
    fork: str = EIP8576

    @classmethod
    def imports(cls, preset_name: str):
        return f"""
from eth_consensus_specs.izar import {preset_name} as izar
"""

    @classmethod
    def hardcoded_ssz_dep_constants(cls) -> dict[str, str]:
        return {
            "ATTESTING_SET_GINDEX_IZAR": "GeneralizedIndex(11884)",
            "RANDAO_MIXES_GINDEX_IZAR": "GeneralizedIndex(360)",
            "EXECUTION_BLOCK_HASH_GINDEX_IZAR": "GeneralizedIndex(2856)",
            "FINALIZED_ROOT_GINDEX_IZAR": "GeneralizedIndex(735)",
        }
