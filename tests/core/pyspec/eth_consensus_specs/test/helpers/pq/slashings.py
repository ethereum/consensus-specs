from eth_consensus_specs.test.helpers.keys import privkeys
from eth_consensus_specs.test.helpers.signatures import sign


def get_double_vote_slashing(spec, state, index, slot, source, target, block_root):
    """
    An attester slashing of the validator at ``index``: two attestations of
    ``slot`` with the same source and target, one for ``block_root`` and one
    for another block, each signed by the validator alone under the domain
    ``state`` gives the target epoch.
    """
    domain = spec.get_domain(state, spec.DOMAIN_BEACON_ATTESTER, target.epoch)

    def indexed(root):
        data = spec.AttestationData(
            slot=slot, index=0, beacon_block_root=root, source=source, target=target
        )
        signature = sign(spec, privkeys[index], spec.compute_signing_root(data, domain))
        return spec.IndexedAttestation(
            attesting_indices=[index], data=data, signature=spec.XMSSSignatures(data=[signature])
        )

    return spec.AttesterSlashing(
        attestation_1=indexed(block_root), attestation_2=indexed(spec.Root(b"\x11" * 32))
    )


def get_double_proposal_slashing(spec, state, index, slot, parent_root):
    """
    A proposer slashing of the validator at ``index``: two headers of ``slot``
    on ``parent_root`` with different bodies, signed by the validator under the
    domain ``state`` gives the slot's epoch.
    """
    epoch = spec.compute_epoch_at_slot(slot)
    domain = spec.get_domain(state, spec.DOMAIN_BEACON_PROPOSER, epoch)

    def signed_header(body_root):
        header = spec.BeaconBlockHeader(
            slot=slot,
            proposer_index=index,
            parent_root=parent_root,
            state_root=spec.Root(b"\x22" * 32),
            body_root=body_root,
        )
        signature = sign(spec, privkeys[index], spec.compute_signing_root(header, domain))
        return spec.SignedBeaconBlockHeader(message=header, signature=signature)

    return spec.ProposerSlashing(
        signed_header_1=signed_header(spec.Root(b"\x01" * 32)),
        signed_header_2=signed_header(spec.Root(b"\x02" * 32)),
    )
