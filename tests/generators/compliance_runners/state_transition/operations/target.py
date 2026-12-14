"""Isolate each Gloas operation loop and check rejection at its last element."""

from tests.generators.compliance_runners.state_transition.evaluation.declarations import (
    aspect,
    attribute,
    bind,
    Boolean,
    coverage_spec,
    dimension,
    exhaustive,
    Finite,
    fix,
    union,
)

from .observation import FIELDS, observe_attributes

operation = dimension(
    "operation_list", attribute("observed_list", Finite(("empty", *FIELDS, "other")))
)
size = dimension(
    "list_size", attribute("observed_size", Finite(("empty", "single", "full", "other")))
)
fault = dimension("zero_tail_signature", attribute("observed_zero_tail", Boolean()))
accepted = dimension("accepted", attribute("post_present", Boolean()))
INPUT = aspect("operations", operation, size, fault)
OUTCOME = aspect("outcome", accepted)
ALL = INPUT.exhaustive()
COVERAGE = coverage_spec(
    "process_operations",
    focus="Empty block and isolated operation lists with a signed or zero-signature final item",
    record="one block",
    aspects=(INPUT, OUTCOME),
    constraints=(
        operation != "other",
        size != "other",
        (operation == "empty") == (size == "empty"),
        (size != "empty") | ~fault,
        # Both Gloas presets allow exactly one attester slashing.
        (operation != "attester_slashings") | (size == "single"),
        accepted == ~fault,
    ),
    profiles={
        "smoke": union(
            fix(operation_list="empty", accepted=True),
            *(
                fix(operation_list=f, list_size="single", zero_tail_signature=True, accepted=False)
                for f in FIELDS
            ),
        ),
        "normal": ALL * fix(accepted=True),
        "exceptional": ALL * fix(accepted=False),
        "standard": union(ALL * fix(accepted=True), ALL * fix(list_size="single", accepted=False)),
        "max": exhaustive((*INPUT.declarations, *OUTCOME.declarations)),
    },
)

TARGET = bind(COVERAGE, observe_attributes=observe_attributes)
