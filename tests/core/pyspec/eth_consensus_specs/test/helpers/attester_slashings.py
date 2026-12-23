from eth_consensus_specs.test.helpers.attestations import (
    build_attestation_data,
    get_valid_attestation,
    sign_attestation,
    sign_indexed_attestation,
)
from eth_consensus_specs.test.helpers.forks import is_post_electra, is_post_gloas, is_post_izar


def get_valid_attester_slashing(
    spec, state, slot=None, signed_1=False, signed_2=False, filter_participant_set=None
):
    attestation_1 = get_valid_attestation(
        spec, state, slot=slot, signed=signed_1, filter_participant_set=filter_participant_set
    )

    attestation_2 = attestation_1.copy()
    attestation_2.data.target.root = b"\x01" * 32

    if signed_2:
        sign_attestation(spec, state, attestation_2)

    return spec.AttesterSlashing(
        attestation_1=spec.get_indexed_attestation(state, attestation_1),
        attestation_2=spec.get_indexed_attestation(state, attestation_2),
    )


def get_attester_slashing_with_targets(spec, state, target_epochs):
    slashing = get_valid_attester_slashing(spec, state)
    for attestation, epoch in zip(
        (slashing.attestation_1, slashing.attestation_2), target_epochs, strict=True
    ):
        attestation.data.slot = spec.compute_start_slot_at_epoch(epoch)
        attestation.data.target.epoch = epoch
        sign_indexed_attestation(spec, state, attestation)
        assert spec.is_valid_indexed_attestation(state, attestation)
    return spec.AttesterSlashing.decode_bytes(slashing.encode_bytes())


def get_valid_attester_slashing_by_indices(
    spec, state, indices_1, indices_2=None, slot=None, signed_1=False, signed_2=False
):
    if indices_2 is None:
        indices_2 = indices_1

    assert indices_1 == sorted(indices_1)
    assert indices_2 == sorted(indices_2)

    if (
        is_post_izar(spec)
        and slot is not None
        and spec.compute_epoch_at_slot(slot) < spec.get_previous_epoch(state)
    ):
        # From Izar a slashing reads no committee, and the state holds no
        # attesting set to draw one from before the previous epoch, so the
        # attestations are built from their data alone
        data_1 = build_attestation_data(spec, state, slot, 0)
        data_2 = data_1.copy()
        data_2.target.root = b"\x01" * 32
        attester_slashing = spec.AttesterSlashing(
            attestation_1=spec.IndexedAttestation(data=data_1),
            attestation_2=spec.IndexedAttestation(data=data_2),
        )
    else:
        attester_slashing = get_valid_attester_slashing(spec, state, slot=slot)

    attester_slashing.attestation_1.attesting_indices = spec.AttestingIndices(data=indices_1)
    attester_slashing.attestation_2.attesting_indices = spec.AttestingIndices(data=indices_2)

    if signed_1:
        sign_indexed_attestation(spec, state, attester_slashing.attestation_1)
    if signed_2:
        sign_indexed_attestation(spec, state, attester_slashing.attestation_2)

    return attester_slashing


def get_indexed_attestation_participants(spec, indexed_att):
    """
    Wrapper around index-attestation to return the list of participant indices, regardless of spec phase.
    """
    return list(indexed_att.attesting_indices)


def get_attestation_1_data(spec, att_slashing):
    return att_slashing.attestation_1.data


def get_attestation_2_data(spec, att_slashing):
    return att_slashing.attestation_2.data


def get_max_attester_slashings(spec):
    if is_post_izar(spec):
        return spec.MAX_ATTESTER_SLASHINGS_IZAR
    if is_post_electra(spec):
        return spec.MAX_ATTESTER_SLASHINGS_ELECTRA
    else:
        return spec.MAX_ATTESTER_SLASHINGS


def needs_upgrade_to_gloas(spec, new_spec):
    return is_post_gloas(new_spec) and not is_post_gloas(spec)


def check_indexed_attestation_equal(spec, new_spec, data, upgraded):
    assert list(data.attesting_indices) == list(upgraded.attesting_indices)
    assert data.data == upgraded.data
    assert data.signature == upgraded.signature


def check_attester_slashing_equal(spec, new_spec, data, upgraded):
    check_indexed_attestation_equal(spec, new_spec, data.attestation_1, upgraded.attestation_1)
    check_indexed_attestation_equal(spec, new_spec, data.attestation_2, upgraded.attestation_2)


def upgrade_attester_slashing_to_new_spec(spec, new_spec, data):
    upgraded = data

    if needs_upgrade_to_gloas(spec, new_spec):
        upgraded = new_spec.upgrade_attester_slashing_to_gloas(upgraded)
        check_attester_slashing_equal(spec, new_spec, data, upgraded)

    return upgraded
