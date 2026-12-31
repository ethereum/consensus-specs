"""Recover isolated operation-list fixtures from the signed block and post-state."""

FIELDS = (
    "proposer_slashings",
    "attester_slashings",
    "attestations",
    "voluntary_exits",
    "bls_to_execution_changes",
    "payload_attestations",
)


def signature_owner(field, operation):
    if field == "proposer_slashings":
        return operation.signed_header_2
    if field == "attester_slashings":
        return operation.attestation_2
    return operation


def observe_attributes(ctx):
    body = ctx.operation.message.body
    fields = [field for field in FIELDS if getattr(body, field)]
    field = "empty"
    size = "empty"
    fault = False
    if len(fields) > 1:
        field = "other"
    elif fields:
        field = fields[0]
        items = getattr(body, field)
        size = "single" if len(items) == 1 else "full" if len(items) == items.LIMIT else "other"
        zero = ctx.spec.BLSSignature()
        if any(signature_owner(field, item).signature == zero for item in items[:-1]):
            size = "other"
        fault = signature_owner(field, items[-1]).signature == zero
    return {
        "observed_list": field,
        "observed_size": size,
        "observed_zero_tail": fault,
        "post_present": ctx.post is not None,
    }
