from pysetup.constants import HEZE

from .base import BaseSpecBuilder


class HezeSpecBuilder(BaseSpecBuilder):
    fork: str = HEZE

    @classmethod
    def imports(cls, preset_name: str):
        return f"""
from eth_consensus_specs.gloas import {preset_name} as gloas
from eth_consensus_specs.utils.ssz.bytes import Bytes24, Bytes36, Bytes72
"""

    @classmethod
    def deprecate_containers(cls) -> set[str]:
        return {
            "Deposit",
            "DepositProof",
            "Deposits",
            "Eth1Block",
            "Eth1Data",
            "Eth1DataVotes",
        }

    @classmethod
    def deprecate_functions(cls) -> set[str]:
        return {
            "get_eth1_data",
            "initialize_ptc_window",
            "is_candidate_block",
            "onboard_builders_from_pending_deposits",
            "process_eth1_data",
            "process_eth1_data_reset",
            "upgrade_to_gloas",
            "voting_period_start_time",
        }
