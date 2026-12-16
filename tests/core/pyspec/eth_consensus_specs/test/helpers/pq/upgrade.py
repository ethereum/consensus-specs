from eth_consensus_specs.test.context import get_copy_of_spec, spec_with_config_overrides
from eth_consensus_specs.test.helpers.constants import IZAR
from eth_consensus_specs.test.helpers.specs import spec_targets

_izar_specs = {}


def get_izar_spec(post_spec):
    """
    The Izar spec of the preset of ``post_spec``, under the config of
    ``post_spec``.
    """
    config = post_spec.config._asdict()
    key = repr(sorted(config.items()))
    if key not in _izar_specs:
        izar_spec = spec_targets[config["PRESET_BASE"]][IZAR]
        _izar_specs[key], _ = spec_with_config_overrides(get_copy_of_spec(izar_spec), config)
    return _izar_specs[key]


def upgrade_to_pq(post_spec, state):
    """
    Upgrade ``state`` to PQ with ``post_spec``. A Heze state is upgraded to
    Izar first, at the same epoch.
    """
    izar_spec = get_izar_spec(post_spec)
    if not isinstance(state, izar_spec.BeaconState):
        state = izar_spec.upgrade_to_izar(state)
    return post_spec.upgrade_to_pq(state)
