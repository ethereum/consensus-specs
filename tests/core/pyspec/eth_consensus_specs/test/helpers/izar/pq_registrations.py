from eth_consensus_specs.test.helpers.izar.attesting_set import ADDRESS
from eth_consensus_specs.test.helpers.keys import get_vrf_root, pubkeys, xmss_pubkeys


def prepare_validator_pq_registration_request(
    spec, validator_index, key_index=None, sweep_threshold=0
):
    """
    A registration request for the validator at ``validator_index``, naming its
    BLS public key and registering the XMSS public key and VRF root at
    ``key_index``.
    """
    if key_index is None:
        key_index = validator_index
    return spec.ValidatorPQRegistrationRequest(
        source_address=ADDRESS,
        validator_pubkey=pubkeys[validator_index],
        pq_data=xmss_pubkeys[key_index] + get_vrf_root(key_index),
        sweep_threshold=sweep_threshold,
    )
