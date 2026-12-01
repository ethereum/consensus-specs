# Shared compliance runner tools

- [`coverage_model.Factor`](coverage_model.py) describes how to derive a
  coverage dimension from a typed expression over observed attributes. For
  declaring targets, profiles, and assertions, see the
  [declaration guide](../state_transition/evaluation/DECLARATIONS.md).
- [`conditional_factors.Factor`](conditional_factors.py) declares a finite
  domain and its activation prerequisites. Use it with `Model` to enumerate
  valid configurations, project coverage obligations, or find witnesses.

## Conditional factors

A configuration is a frozenset of active `(name, value)` pairs. In this model,
builder activity has a value only when a builder is present. Selecting activity
alone includes the prerequisite in every resulting obligation:

```python
from tests.generators.compliance_runners.tools.conditional_factors import Factor, Model

model = Model(
    [
        Factor("has_builder", (False, True)),
        Factor("active", (False, True), requires=(("has_builder", True),)),
    ]
)
rows = model.configurations()
assert frozenset({("has_builder", False)}) in rows
assert model.project(["active"], strength=1, configurations=rows) == {
    frozenset({("has_builder", True), ("active", False)}),
    frozenset({("has_builder", True), ("active", True)}),
}
assert not model.has_completion({"has_builder": False, "active": True})
```

Use `requires` for a single allowed parent value and `allowed` for a set of
allowed parent values. All prerequisites must hold, and dependencies must be
acyclic. Use `Model(..., forbidden=...)` to exclude combinations of active
values.

| Method                                                        | When to use it                                                                                                                                                                                               |
| ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `project(selected, strength, configurations)`                 | Extract obligations from already validated rows. Strength counts selected active factors. Each obligation also carries their recursive prerequisites.                                                        |
| `complete(obligations, configurations=None, preference=None)` | Choose a deterministic full witness for each obligation. Supply filtered rows to keep witnesses within a scope, or a preference key to rank them. An obligation with no valid extension raises `ValueError`. |
| `has_completion(fixed)`                                       | Test whether one partial assignment has a valid extension. It searches only relevant factors and stops at the first witness.                                                                                 |

`nwise` and `exhaustive` enumerate configurations and project them in one call.
Pass `complete=True` to obtain witnesses. Standalone enumeration defaults to
Python and also supports `backend="minizinc"` with Gecode. `model.to_minizinc()`
exports the full configuration model before projection.
