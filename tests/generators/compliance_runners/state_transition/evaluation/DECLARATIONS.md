# Writing a coverage declaration

A provider's `target.py` describes what to observe and which combinations to
cover. Its `observation.py` extracts attributes from a decoded vector. Use this
guide to write the two together and check the resulting coverage obligations.
For the full path from an abstract case to a validated vector, see the
[test methodology](../TEST_METHODOLOGY.md).

## A complete target

ETH1 data reset has two inputs of interest. The next epoch determines whether
the voting period ends. The number of votes determines whether clearing the list
has an observable effect. One vector supplies one observation. Here is the
declaration and its observer together, using the same dimensions and profiles as
the [ETH1 reset target](../eth1_data_reset/target.py) and
[observer](../eth1_data_reset/observation.py).

```python
from eth_consensus_specs.test.helpers.specs import spec_targets
from tests.generators.compliance_runners.state_transition.evaluation import declarations as d

next_epoch = d.attribute("next_epoch", d.Integer(min=1))
vote_count = d.attribute("vote_count", d.Integer(min=0))
period = d.constant("epochs_per_eth1_voting_period", d.Integer(min=1))

reset = d.aspect(
    "reset",
    d.dimension("reset_remainder", d.modulo_boundary(next_epoch, period)),
    d.dimension("votes_nonempty", d.cmp5(vote_count, 0)),
)

coverage = d.coverage_spec(
    "eth1_data_reset",
    focus="process_eth1_data_reset: reset guard and vote-list occupancy",
    record="one vector",
    aspects=(reset,),
    profiles={
        "smoke": reset.each(),
        "normal": reset.exhaustive(),
        "standard": reset.exhaustive(),
        "max": reset.exhaustive(),
    },
)


def observe_attributes(ctx):
    return {
        "next_epoch": int(ctx.spec.get_current_epoch(ctx.pre)) + 1,
        "vote_count": len(ctx.pre.eth1_data_votes),
    }


TARGET = d.bind(
    coverage,
    observe_attributes=observe_attributes,
    constants={
        "epochs_per_eth1_voting_period": lambda spec: int(spec.EPOCHS_PER_ETH1_VOTING_PERIOD)
    },
)
```

On both supported presets, the period has four position buckets. A non-negative
vote count compared with zero has three reachable buckets: `EQ` (empty), `GT_1`
(one vote), and `GT_FAR` (two or more). Smoke requests each bucket individually,
giving **4 + 3 = 7 obligations**. Standard requests every pair, giving **4 × 3 =
12 obligations**. A single vector covers one position and one vote-count bucket.

## Map attributes to dimensions

Declare per-record inputs with `attribute` and preset or configuration values
with `constant`. The observer returns exactly the declared attribute keys. Use
`NA` for an unavailable attribute. A missing key is an adapter error. Supply a
getter to `bind` for each constant. Start from the target template when binding
a different spec.

| Mapping inside `dimension(name, ...)` | Coverage values                                                                                                |
| ------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| A Boolean or small finite expression  | Its exact values. Use `Finite(...)` for explicit categories.                                                   |
| `predicate(lhs, rhs, op="<=")`        | True or false for the comparison.                                                                              |
| `cmp3(lhs, rhs)`                      | `LT`, `EQ`, `GT`.                                                                                              |
| `cmp5(lhs, rhs)`                      | `LT_FAR`, `LT_1`, `EQ`, `GT_1`, `GT_FAR`. The near buckets are exactly one unit from equality.                 |
| `count(n)`                            | `ZERO`, `ONE`, `MANY` for a non-negative count.                                                                |
| `modulo_boundary(n, period)`          | `ZERO`, `ONE`, `INTERIOR`, `LAST` for remainders of a positive period. Small periods omit unreachable buckets. |

For comparisons, `op` controls predicate truth wherever another declaration
references the dimension. For example, `votes_nonempty` uses the default
`op=">"`, so both `GT_1` and `GT_FAR` satisfy it. To refer specifically to one
vote in a constraint, write
`coverage_value(reset.ref("votes_nonempty")) == "GT_1"`. Choose the granularity
once per dimension. All its profiles then score the same observed value
consistently.

Build expressions with DSL operations such as `&`, `|`, `~`, and `choose`. Use
`derived(name, expression)` to name a calculation shared by several dimensions.
The ETH1 observer reads the vote list from the pre-state because the handler can
clear it before the post-state is recorded.

## Conditions and constraints

| Declaration                               | Question it answers                                       | Effect                                                                                              |
| ----------------------------------------- | --------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `coverage_spec(..., applicable_when=...)` | Does this record contain the focus?                       | When false, every dimension in the observed record is `NA`.                                         |
| `dimension(..., when=...)`                | Under which assignments is this dimension active?         | The profile includes the active dimension with its prerequisites and omits it on inactive branches. |
| `dimension(..., available_when=...)`      | Can the observer recover this value from this vector?     | An unavailable value yields `NA`. The coverage obligation remains.                                  |
| `coverage_spec(..., constraints=(...,))`  | Which complete abstract assignments belong in the target? | A known-false constraint removes an assignment before profile obligations are projected.            |

For example, the inactivity loop observes **the first eligible validator when
the loop runs**. Its recovery-rate comparison is active only outside a leak. Its
score-change dimension needs a post-state. These are three distinct conditions
within one declaration. See the
[inactivity loop target](../inactivity_updates_loop/target.py).

Use acyclic dependencies on other dimensions for `when`. Use attributes and spec
constants for observation availability. Constraints operate on dimension
references and bound constants. An inactive reference has unknown value in a
constraint, so an expression that remains unknown leaves the assignment
eligible. Use `present(f)` when inclusion itself matters. Document any
restriction that deliberately narrows the fixture space. If feasibility needs a
concrete witness calculation, `feasible=` and `constant_feasibility=` can supply
additional checks.

## Profiles, witnesses, and assertions

An aspect groups related dimensions. A profile selects a formula over them:

- `aspect.each()` requests each value of each active dimension.
- `aspect.nwise(2)` requests feasible pairs. Activation prerequisites accompany
  the selected dimensions and do not count toward the requested strength.
- `aspect.exhaustive()` requests complete combinations within the aspect.
- `fix(name=value)` selects a specified assignment. Union (`|`) collects
  obligations from either plan. Product (`*`) combines compatible obligations
  that have a common feasible extension.

An obligation can specify only `votes_nonempty=GT_FAR`. A materializer needs a
**complete witness**, which also supplies a position in the voting period.
`profile.run()` enumerates obligations. `profile.generation_obligations()`
selects complete witnesses within the profile's constraints and fault limits.
The shared [generation adapter](../declaration_coverage.py) encodes inactive
dimensions as `"NA"` and supplies the selected cases to the materializer. An
omitted `exceptional` profile generates zero cases.

Use `assertion` for a check whose failure contributes a fault. Group the checks
with `assertion_set` and give it a separately observed acceptance dimension when
the vector format exposes the outcome. Set `complete=True` when the checks fully
determine acceptance in the focus. With the default `complete=False`, a known
failure predicts rejection, while passing the checks leaves room for a later
rejection.

For an assertion set named `checks`, `checks.normal(plan)` requires zero faults
and `checks.exceptional(plan, faults=1)` requires exactly one. The scope applies
both to generated witnesses and to observations credited during scoring.
Providers choose the semantics of their named profiles:

- The [operations target](../operations/target.py) pairs valid and rejected
  blocks in `max` for each operation list at size one and at its SSZ limit. Only
  the final operation's signature differs between the two block bodies. The
  target observes that signature and post-state presence independently. The
  [dispatch target](../operations_dispatch/target.py) covers interactions
  between lists and the effect of skipped slots.
- An external bid's point-at-infinity (`INF`) signature can coincide with
  another failed check. The bid target includes those two-fault cases in `max`
  and selects exactly one fault for `exceptional`. See the
  [bid target](../bid_processing/target.py).
- The `withdrawals` handler combines two providers. In the aggregate provider,
  `exceptional` and `smoke` use the same formula. Both include valid processing
  and the empty-parent no-op. See the
  [aggregate withdrawals target](../withdrawal_processing/target.py).

## Review and score a target

Continue in the same Python session and bind the target defined above to the
preset you want to review. This example explicitly uses the Python backend for
the small ETH1 model. Provider generation and scoring otherwise inherit the
backend selected by the target. See the
[backend defaults](README.md#target-backend-defaults-and-benchmarks).

```python
target = TARGET.for_spec(spec_targets["minimal"]["gloas"], backend="python")
print(target.review())
smoke = target.profiles["smoke"]
assert len(smoke.run()) == 7
assert len(target.profiles["standard"].run()) == 12
print(smoke.generation_obligations())
```

Generate a standard suite in a fresh directory and score the observed vectors
against both profiles:

```sh
vectors=$(mktemp -d)
python -m tests.generators.compliance_runners.state_transition.run \
  --handler eth1_data_reset --preset minimal --profile standard --comptests-output "$vectors"
python -m tests.generators.compliance_runners.state_transition.evaluation.score_vectors \
  --target eth1_data_reset --preset minimal --tests "$vectors" \
  --profile smoke --profile standard --records
```

Expect **7/7 smoke** and **12/12 standard**. The scorer reads the vectors
through the observer and abstracts them with `target.record(observation)`.
`--records` prints the resulting dimensions. Add `--json report.json` to inspect
the report fields:

- `uncovered` lists requested obligations missing from the observed records.
- `unexpected` lists observed projections the profile admits before feasibility
  filtering and excludes afterward. Inspect the vector, observer, and constraint
  to determine which accounts for the discrepancy.
- `outcome_mismatches` lists disagreements between assertion predictions and
  observed acceptance, including the record index. An outcome disagreement can
  occur even when the selected formula covers every requested obligation.
