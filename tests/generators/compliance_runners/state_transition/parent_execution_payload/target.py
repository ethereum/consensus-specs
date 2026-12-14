"""Coverage declaration for Gloas ``process_parent_execution_payload``."""

from itertools import combinations

from tests.generators.compliance_runners.state_transition.evaluation.declarations import (
    aspect,
    attribute,
    bind,
    Boolean,
    choose,
    coverage_spec,
    dimension,
    exhaustive,
    Finite,
    fix,
    Integer,
    union,
)

from .observation import observe_attributes

revealed_input = attribute("observed_parent_payload_revealed", Boolean())
empty_input = attribute("observed_requests_empty", Boolean())
root_input = attribute("observed_requests_root_matches", Boolean())
deposit_input = attribute("observed_deposit_count", Integer(min=0))
settlement_input = attribute(
    "observed_payment_settlement", Finite(("CURRENT_EPOCH", "PREVIOUS_EPOCH", "EVICTED"))
)
value_input = attribute("observed_payment_value", Integer(min=0))
accepted_input = attribute("observed_accepted", Boolean())
effect_input = attribute("observed_state_effected", Boolean())
appended_input = attribute("observed_payment_withdrawal_appended", Boolean())
cleared_input = attribute("observed_payment_slot_cleared", Boolean())

revealed = dimension("parent_payload_revealed", revealed_input)
empty = dimension("requests_empty", empty_input)
root = dimension("requests_root_matches", root_input)
deposits = dimension("deposits_nonempty", deposit_input > 0)
settlement = dimension("payment_settlement", settlement_input)
nonzero = dimension("payment_value_nonzero", value_input > 0)
accepted = dimension("accepted", accepted_input)
effect = dimension("state_effected", effect_input)
appended = dimension("payment_withdrawal_appended", appended_input)
cleared = dimension("payment_slot_cleared", cleared_input)


def terminal_outcome(revealed, empty, root, settlement, nonzero):
    return choose(
        (
            ~revealed,
            choose(empty, "EMPTY_PARENT_NOOP", no="REJECT_NONEMPTY_REQUESTS_FOR_EMPTY_PARENT"),
        ),
        (~root, "REJECT_REQUESTS_ROOT"),
        (
            settlement == "CURRENT_EPOCH",
            choose(nonzero, "APPLY_CURRENT_WITH_WITHDRAWAL", no="APPLY_CURRENT_NO_WITHDRAWAL"),
        ),
        (
            settlement == "PREVIOUS_EPOCH",
            choose(nonzero, "APPLY_PREVIOUS_WITH_WITHDRAWAL", no="APPLY_PREVIOUS_NO_WITHDRAWAL"),
        ),
        choose(nonzero, "APPLY_EVICTED_WITH_WITHDRAWAL", no="APPLY_EVICTED_NO_WITHDRAWAL"),
    )


outcome = dimension(
    "outcome",
    terminal_outcome(
        revealed_input,
        empty_input,
        root_input,
        settlement_input,
        value_input > 0,
    ),
)
DELIVERY = aspect("parent_delivery", revealed, empty, root)
SHAPE = aspect("request_shape", deposits)
PAYMENT = aspect("payment", settlement, nonzero)
OUTCOME = aspect("outcome", outcome, accepted, effect, appended, cleared)
INPUT_ASPECTS = (DELIVERY, SHAPE, PAYMENT)
ASPECTS = (*INPUT_ASPECTS, OUTCOME)
FACTORS = tuple(f for a in ASPECTS for f in a.declarations)

NORMAL_SCOPE = union(
    fix(parent_payload_revealed=False, requests_empty=True),
    fix(parent_payload_revealed=True, requests_root_matches=True),
)
NORMAL = union(
    *(a.exhaustive() * b.exhaustive() * NORMAL_SCOPE for a, b in combinations(INPUT_ASPECTS, 2)),
    OUTCOME.exhaustive() * NORMAL_SCOPE,
)
SINGLE_FAULT = union(
    fix(parent_payload_revealed=False, requests_empty=False),
    fix(parent_payload_revealed=True, requests_root_matches=False),
)
EXCEPTIONAL = DELIVERY.exhaustive() * OUTCOME.exhaustive() * SINGLE_FAULT
APPLIED = revealed & root
COVERAGE = coverage_spec(
    "parent_execution_payload",
    focus="process_parent_execution_payload: delivery, request dispatch, payment settlement, and effects",
    record="one operation",
    aspects=ASPECTS,
    constraints=(
        # The fixture populates all request lists together.
        empty == ~deposits,
        outcome == terminal_outcome(revealed, empty, root, settlement, nonzero),
        accepted == (APPLIED | (~revealed & empty)),
        effect == APPLIED,
        appended == (APPLIED & nonzero),
        cleared == (APPLIED & (settlement != "EVICTED")),
    ),
    profiles={
        "smoke": exhaustive((outcome,)),
        "normal": NORMAL,
        "exceptional": EXCEPTIONAL,
        "standard": union(NORMAL, EXCEPTIONAL),
        "max": exhaustive(FACTORS),
    },
)

TARGET = bind(COVERAGE, observe_attributes=observe_attributes)
