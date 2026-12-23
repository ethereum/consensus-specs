from eth_consensus_specs.test.helpers.forks import is_post_izar


def get_ptc_size(spec):
    if is_post_izar(spec):
        return spec.PTC_SIZE_IZAR
    return spec.PTC_SIZE


def get_payload_timely_threshold(spec):
    return get_ptc_size(spec) // spec.PAYLOAD_TIMELY_THRESHOLD_DENOMINATOR


def get_data_availability_timely_threshold(spec):
    return get_ptc_size(spec) // spec.DATA_AVAILABILITY_THRESHOLD_DENOMINATOR


def initialize_ptc_window(spec, state):
    empty_previous_epoch = [
        spec.PayloadTimelinessCommittee(
            data=[spec.ValidatorIndex(0) for _ in range(get_ptc_size(spec))]
        )
        for _ in range(spec.SLOTS_PER_EPOCH)
    ]
    ptcs = []
    current_epoch = spec.get_current_epoch(state)
    for e in range(1 + spec.MIN_SEED_LOOKAHEAD):
        epoch = spec.Epoch(current_epoch + e)
        start_slot = spec.compute_start_slot_at_epoch(epoch)
        ptcs += [
            spec.compute_ptc(state, spec.Slot(start_slot + i)) for i in range(spec.SLOTS_PER_EPOCH)
        ]
    return spec.PayloadTimelinessCommitteeWindow(data=empty_previous_epoch + ptcs)
