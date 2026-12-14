"""
Tests of the keys derived from BLS public keys: their definitions, the
registrations of a derived key at the upgrade, and requests named by a BLS key
after the upgrade. Also tests gossip validation while the head is still a Heze
block. No test yields a vector.
"""

from hashlib import shake_256

from eth_consensus_specs.test.context import (
    spec_state_test,
    spec_test,
    with_config_overrides,
    with_phases,
    with_state,
)
from eth_consensus_specs.test.helpers.constants import HEZE, PQ
from eth_consensus_specs.test.helpers.fork_transition import (
    _state_transition_and_sign_block_at_slot,
)
from eth_consensus_specs.test.helpers.gossip import get_seen, run_validate_gossip
from eth_consensus_specs.test.helpers.keys import (
    builder_pubkeys,
    get_vrf_root,
    privkeys,
    pubkeys,
    xmss_builder_pubkeys,
)
from eth_consensus_specs.test.helpers.pq.attesting_set import NO_ORBIT
from eth_consensus_specs.test.helpers.pq.registrations import (
    get_registration_pq_data,
    register_xmss_pubkeys,
)
from eth_consensus_specs.test.helpers.signatures import sign
from eth_consensus_specs.test.pq.unittests.test_fork_choice_upgrade import (
    CAP,
    FORK_EPOCH,
    setup_heze_store,
)

ADDRESS = b"\x22" * 20


def expected_legacy_pubkey(bls_pubkey):
    # SHAKE256 of the BLS key followed by LEGACY_XMSS_PUBKEY_DOMAIN (0x00), first 36 bytes
    return shake_256(bytes(bls_pubkey) + b"\x00").digest(36)


def expected_deposit_pubkey(bls_pubkey, withdrawal_credentials):
    # SHAKE256 of the BLS key, the withdrawal credentials and
    # LEGACY_DEPOSIT_PUBKEY_DOMAIN (0x02), first 36 bytes
    return shake_256(bytes(bls_pubkey) + bytes(withdrawal_credentials) + b"\x02").digest(36)


def expected_legacy_vrf_root(bls_pubkey):
    # SHAKE256 of the BLS key followed by LEGACY_VRF_ROOT_DOMAIN (0x01), first 36 bytes
    return shake_256(bytes(bls_pubkey) + b"\x01").digest(36)


@with_phases([PQ])
@spec_state_test
def test_legacy_derivations_match_their_definition(spec, state):
    """
    The derived XMSS public key and VRF root of a BLS public key are the first
    36 bytes of SHAKE256 of the key followed by the domain byte, 0x00 for the
    public key and 0x01 for the VRF root. A deposit named by a BLS key is for
    the first 36 bytes of SHAKE256 of the key, the deposit's withdrawal
    credentials and 0x02, so two credentials give two keys. The expected values
    are computed with hashlib, not with the spec functions.
    """
    credentials = [
        spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS,
        spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x33" * 20,
    ]
    for bls_pubkey in (pubkeys[0], pubkeys[7], builder_pubkeys[0]):
        expected_pubkey = expected_legacy_pubkey(bls_pubkey)
        expected_vrf_root = expected_legacy_vrf_root(bls_pubkey)
        assert expected_pubkey != expected_vrf_root
        assert bytes(spec.compute_legacy_xmss_pubkey(bls_pubkey)) == expected_pubkey
        assert bytes(spec.compute_legacy_vrf_root(bls_pubkey)) == expected_vrf_root
        deposit_pubkeys = [expected_deposit_pubkey(bls_pubkey, c) for c in credentials]
        assert deposit_pubkeys[0] != deposit_pubkeys[1]
        assert expected_pubkey not in deposit_pubkeys
        for withdrawal_credentials, expected in zip(credentials, deposit_pubkeys, strict=True):
            deposit_pubkey = spec.compute_validator_deposit_pubkey(
                bls_pubkey, withdrawal_credentials
            )
            assert bytes(deposit_pubkey) == expected


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
def test_fork_registration_of_another_validators_derived_key_ignored(spec, phases, state):
    """
    Validator 1 registers, from its withdrawal address, the XMSS key derived
    from validator 2's BLS key, and Heze accepts it. Validator 2 does not
    register, so the upgrade gives it that derived key. The registration of
    validator 1 is ignored: it is exited with its own derived key, and no two
    validators share a key.
    """
    post_spec = phases[PQ]
    register_xmss_pubkeys(spec, state, [i for i in range(len(state.validators)) if i not in (1, 2)])
    state.validators[1].withdrawal_credentials = spec.ETH1_ADDRESS_WITHDRAWAL_PREFIX + (
        b"\x00" * 11 + ADDRESS
    )
    derived_2 = expected_legacy_pubkey(state.validators[2].pubkey)
    spec.process_validator_pq_registration_request(
        state,
        spec.ValidatorPQRegistrationRequest(
            source_address=ADDRESS,
            validator_pubkey=state.validators[1].pubkey,
            pq_data=get_registration_pq_data(derived_2, get_vrf_root(1)),
        ),
    )
    registration = state.validator_pq_registrations[-1]
    assert registration.validator_index == 1
    assert bytes(registration.pq_data[:36]) == derived_2

    post = post_spec.upgrade_to_pq(state.copy())

    assert bytes(post.validators[2].pubkey) == derived_2
    assert bytes(post.validators[1].pubkey) == expected_legacy_pubkey(state.validators[1].pubkey)
    assert post.validators[1].exit_epoch == post.fork.epoch
    keys = [bytes(validator.pubkey) for validator in post.validators]
    assert len(set(keys)) == len(keys)


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_state
def test_fork_builder_registration_of_another_builders_derived_key_ignored(spec, phases, state):
    """
    Builder 0 registers, from its execution address, the XMSS key derived from
    builder 1's BLS key, and Heze accepts it. Builder 1 does not register. The
    registration is ignored: builder 0 gets its own derived key and is exited,
    and no two builders share a key.
    """
    post_spec = phases[PQ]
    assert len(state.builders) >= 2
    register_xmss_pubkeys(spec, state)
    for index in range(2, len(state.builders)):
        state.builder_pq_registrations.append(
            spec.BuilderPQRegistration(
                builder_pubkey=state.builders[index].pubkey, pq_data=xmss_builder_pubkeys[index]
            )
        )
    derived_1 = expected_legacy_pubkey(state.builders[1].pubkey)
    spec.process_builder_pq_registration_request(
        state,
        spec.BuilderPQRegistrationRequest(
            source_address=state.builders[0].execution_address,
            builder_pubkey=state.builders[0].pubkey,
            pq_data=derived_1,
        ),
    )
    registration = state.builder_pq_registrations[-1]
    assert registration.builder_pubkey == state.builders[0].pubkey
    assert bytes(registration.pq_data) == derived_1

    post = post_spec.upgrade_to_pq(state.copy())

    assert bytes(post.builders[1].pubkey) == derived_1
    assert bytes(post.builders[0].pubkey) == expected_legacy_pubkey(state.builders[0].pubkey)
    assert post.builders[0].withdrawable_epoch == post.fork.epoch
    keys = [bytes(builder.pubkey) for builder in post.builders]
    assert len(set(keys)) == len(keys)


@with_phases([PQ])
@spec_state_test
def test_preregistration_of_key_with_pending_bls_named_deposit_ignored(spec, state):
    """
    A deposit named by a BLS key is pending; it is for the key derived from
    that BLS key and its withdrawal credentials. A preregistration of that key
    is ignored, as for any key with a pending deposit. A preregistration of the
    key derived from the BLS key alone, which no pending deposit is for, is
    accepted.
    """
    bls_pubkey = pubkeys[len(state.validators)]
    withdrawal_credentials = spec.COMPOUNDING_WITHDRAWAL_PREFIX + b"\x00" * 11 + ADDRESS
    state.pending_deposits.append(
        spec.PendingDeposit(
            pubkey=bls_pubkey,
            withdrawal_credentials=withdrawal_credentials,
            amount=spec.MIN_ACTIVATION_BALANCE,
            signature=spec.Bytes96(),
            slot=state.slot,
        )
    )
    bound_pubkey = expected_deposit_pubkey(bls_pubkey, withdrawal_credentials)
    unbound_pubkey = expected_legacy_pubkey(bls_pubkey)

    def preregister(xmss_pubkey):
        spec.process_validator_preregistration_request(
            state,
            spec.ValidatorPreregistrationRequest(
                pubkey=xmss_pubkey,
                withdrawal_credentials=spec.COMPOUNDING_WITHDRAWAL_PREFIX
                + b"\x00" * 11
                + b"\x33" * 20,
                vrf_root=get_vrf_root(0),
            ),
        )

    preregister(bound_pubkey)
    assert len(state.validator_preregistrations) == 0

    preregister(unbound_pubkey)
    assert [bytes(p.pubkey) for p in state.validator_preregistrations] == [unbound_pubkey]


@with_phases([PQ])
@spec_state_test
def test_bls_named_builder_deposit_creates_exited_builder(spec, state):
    """
    A builder deposit named by a BLS key creates a builder with the derived key,
    which nobody can sign with, so the builder is exited at once and its
    balance can be withdrawn. Builder 0 has exited with no balance, so the new
    builder reuses its index rather than being appended, and the exit applies
    to that index.
    """
    assert len(state.builders) >= 2
    state.builders[0].balance = 0
    state.builders[0].withdrawable_epoch = spec.get_current_epoch(state)
    last = len(state.builders) - 1
    assert state.builders[last].withdrawable_epoch == spec.FAR_FUTURE_EPOCH
    request = spec.BuilderDepositRequest(
        pubkey=builder_pubkeys[len(state.builders) + 5],
        withdrawal_credentials=spec.BUILDER_WITHDRAWAL_PREFIX + b"\x00" * 11 + b"\x44" * 20,
        amount=spec.MIN_DEPOSIT_AMOUNT,
        signature=spec.BLSSignature(),
    )
    count = len(state.builders)
    spec.process_builder_deposit_request(state, request)
    assert len(state.builders) == count
    assert bytes(state.builders[0].pubkey) == expected_legacy_pubkey(request.pubkey)
    assert state.builders[0].balance == spec.MIN_DEPOSIT_AMOUNT
    assert state.builders[0].withdrawable_epoch == (
        spec.get_current_epoch(state) + spec.config.MIN_BUILDER_WITHDRAWABILITY_DELAY
    )
    assert state.builders[last].withdrawable_epoch == spec.FAR_FUTURE_EPOCH


# The store starts from a Heze genesis state, so every earlier fork is at epoch 0
GOSSIP_OVERRIDES = {
    **NO_ORBIT,
    "CORE_SIZE": CAP,
    **{
        f"{fork}_FORK_EPOCH": 0
        for fork in ("ALTAIR", "BELLATRIX", "CAPELLA", "DENEB", "ELECTRA", "FULU", "GLOAS", "HEZE")
    },
    "PQ_FORK_EPOCH": FORK_EPOCH,
}


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides(GOSSIP_OVERRIDES)
@with_state
def test_first_pq_block_gossip_with_heze_head(spec, phases, state):
    """
    The first PQ block, at the first slot of the upgrade epoch, passes
    ``beacon_block`` gossip while the head is still the Heze genesis block:
    its proposer's XMSS key and the PQ fork version come from the head state
    upgraded by ``get_head_state``.
    """
    post_spec, store, _ = setup_heze_store(spec, phases, state)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    fork_time_ms = post_spec.compute_time_at_slot_ms(store.genesis_time_ms, fork_slot)
    chain_state = state.copy()
    spec.process_slots(chain_state, fork_slot)
    chain_state = post_spec.upgrade_to_pq(chain_state)
    signed = _state_transition_and_sign_block_at_slot(post_spec, chain_state)
    assert isinstance(store.block_states[post_spec.get_head(store).root], spec.BeaconState)

    result, reason = run_validate_gossip(
        post_spec,
        seen=get_seen(post_spec),
        store=store,
        signed_beacon_block=signed,
        current_time_ms=fork_time_ms,
    )
    assert result == "valid", reason


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides(GOSSIP_OVERRIDES)
@with_state
def test_attester_slashing_gossip_with_heze_head(spec, phases, state):
    """
    A signed PQ attester slashing for the upgrade epoch passes
    ``attester_slashing`` gossip while the head is still a Heze block.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    assert isinstance(store.block_states[post_spec.get_head(store).root], spec.BeaconState)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    upgraded = post_spec.get_checkpoint_state(store, store.justified_checkpoint)
    culprit = post_spec.get_beacon_committee(upgraded, fork_slot, 0)[0]
    domain = post_spec.get_domain(upgraded, post_spec.DOMAIN_BEACON_ATTESTER, FORK_EPOCH)

    def indexed(block_root):
        data = post_spec.AttestationData(
            slot=fork_slot,
            index=0,
            beacon_block_root=block_root,
            source=store.justified_checkpoint,
            target=post_spec.Checkpoint(epoch=FORK_EPOCH, root=root),
        )
        signature = sign(post_spec, privkeys[culprit], post_spec.compute_signing_root(data, domain))
        return post_spec.IndexedAttestation(
            attesting_indices=[culprit],
            data=data,
            signature=post_spec.XMSSSignatures(data=[signature]),
        )

    slashing = post_spec.AttesterSlashing(
        attestation_1=indexed(root), attestation_2=indexed(post_spec.Root(b"\x11" * 32))
    )
    result, reason = run_validate_gossip(
        post_spec, seen=get_seen(post_spec), store=store, attester_slashing=slashing
    )
    assert result == "valid", reason


@with_phases(phases=[HEZE], other_phases=[PQ])
@spec_test
@with_config_overrides(GOSSIP_OVERRIDES)
@with_state
def test_proposer_slashing_gossip_with_heze_head(spec, phases, state):
    """
    A PQ proposer slashing, two signed headers for a slot of the upgrade epoch,
    passes ``proposer_slashing`` gossip while the head is still a Heze block.
    """
    post_spec, store, root = setup_heze_store(spec, phases, state)
    assert isinstance(store.block_states[post_spec.get_head(store).root], spec.BeaconState)
    fork_slot = post_spec.compute_start_slot_at_epoch(FORK_EPOCH)
    upgraded = post_spec.get_checkpoint_state(store, store.justified_checkpoint)
    proposer = upgraded.proposer_lookahead[0]
    domain = post_spec.get_domain(upgraded, post_spec.DOMAIN_BEACON_PROPOSER, FORK_EPOCH)

    def signed_header(body_root):
        header = post_spec.BeaconBlockHeader(
            slot=fork_slot,
            proposer_index=proposer,
            parent_root=root,
            state_root=post_spec.Root(b"\x22" * 32),
            body_root=body_root,
        )
        signature = sign(
            post_spec, privkeys[proposer], post_spec.compute_signing_root(header, domain)
        )
        return post_spec.SignedBeaconBlockHeader(message=header, signature=signature)

    slashing = post_spec.ProposerSlashing(
        signed_header_1=signed_header(post_spec.Root(b"\x01" * 32)),
        signed_header_2=signed_header(post_spec.Root(b"\x02" * 32)),
    )
    result, reason = run_validate_gossip(
        post_spec, seen=get_seen(post_spec), store=store, proposer_slashing=slashing
    )
    assert result == "valid", reason
