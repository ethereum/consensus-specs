from eth_consensus_specs.test.helpers.forks import is_post_pq


def get_ptc_size(spec):
    if is_post_pq(spec):
        return spec.PTC_SIZE_PQ
    return spec.PTC_SIZE


def get_payload_timely_threshold(spec):
    if is_post_pq(spec):
        return get_ptc_size(spec) // 2
    return spec.PAYLOAD_TIMELY_THRESHOLD


def get_data_availability_timely_threshold(spec):
    if is_post_pq(spec):
        return get_ptc_size(spec) // 2
    return spec.DATA_AVAILABILITY_TIMELY_THRESHOLD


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
