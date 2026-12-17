# State-transition test methodology

A coverage target describes which situations a test suite should exercise. We
use the same target in two directions. For generation, we select abstract cases
and build concrete vectors that realize them. For measurement, we observe
concrete vectors and determine which target obligations they satisfy. This lets
us score a compatible suite even if it came from another generator.

## Define the focus and the record

Choose the specification behavior under study (the **focus**) and what counts as
one observation (the **record**). A Gloas handler can have several targets. For
example, the outer inactivity-update target uses one record per vector to
describe the genesis guard, the eligible validator set, and changes across the
set. A second target examines the arithmetic of one loop iteration. Its record
describes the first eligible validator when the loop runs. See the
[outer target](inactivity_updates/target.py) and the
[loop-body target](inactivity_updates_loop/target.py).

## Declare coverage

Define the target in the [Coverage DSL](evaluation/DECLARATIONS.md). The
[ETH1 data reset target](eth1_data_reset/target.py) illustrates the parts:

- **Attributes** are values the observer can extract from a vector. Here they
  are the next epoch and the number of votes in the pre-state. The voting period
  is a constant bound from the selected spec.
- **Coverage dimensions** map attributes to small, enumerable domains. The
  target classifies the next epoch's position in the voting period as `ZERO`,
  `ONE`, `INTERIOR`, or `LAST`. It compares the vote count with zero, yielding
  `EQ` for no votes, `GT_1` for one, and `GT_FAR` for two or more.
- **Coverage aspects** group related dimensions. The `reset` aspect groups the
  period position and vote count because together they distinguish clearing a
  populated list from leaving it intact or clearing an empty list.
- **Profiles** specify which values or combinations to cover. Here `smoke`
  requests each value of each dimension, while `standard` requests all feasible
  combinations of the two. A larger target can request n-wise combinations
  within or across aspects.

**Constraints** restrict which complete assignments a target admits. Document
whether a restriction follows from the protocol or deliberately narrows the
fixtures. For example, the [bid target](bid_processing/target.py) generates bids
for existing external builders and self-builds. Within that scope, a bid that
the protocol rejects can be a feasible test case.

A dimension can be conditional. A builder balance comparison applies only when
the relevant builder exists. An applicable input check can still be observed
when an earlier check rejects the operation. An effect that needs a post-state,
on the other hand, is unavailable when the vector omits it. The declaration
records these conditions so the scorer can interpret the observation.

## Select, materialize, and observe cases

A **coverage obligation** can be partial. For example, one smoke obligation is
simply that the vote count falls in `GT_FAR`. Generation selects a complete
**abstract case** that satisfies the constraints and supplies every active
dimension. A single case can satisfy several obligations.

A **materializer** builds the pre-state, any operation or other input, and the
expected result in the handler's test format. It can build these directly or
split the work into **concretization**, which chooses construction values for
the abstract case, and **vector construction**, which builds the consensus
objects from those values. Construction values can include inputs such as
signing keys that the observer never needs.

For the abstract case `reset_remainder=ZERO, votes_nonempty=GT_FAR`, the ETH1
concretizer chooses the end of a voting period and a count from two through
four. The materializer includes that many votes, advances to the handler entry
point, and runs the reset to obtain the expected post-state. The observer reads
the epoch and counts the votes in the decoded **pre-state**, where the list is
still populated. See the [concretizer](eth1_data_reset/concretization.py),
[materializer](eth1_data_reset/materializer.py), and
[observer](eth1_data_reset/observation.py).

For a fixed target and spec configuration, the correctness criterion is:

```text
abstract(observe(materialize(case, seed))) == case
```

The equality is over coverage dimensions. The generator records the selected
assignment in `dimensions.yaml` under `claimed`. After materialization it
decodes the vector, recovers dimensions independently, and checks the recorded
claims. The current generator writes one vector per selected case per run.
Repeating a run with different seeds can sample several concrete witnesses for
the same case. For example, two and four votes both realize `GT_FAR`. Use
separate output roots to retain samples from different runs.

## Validate vectors and evaluate suites

Each check answers a different question:

- **Semantic coverage.** Which profile obligations did the concrete suite
  satisfy? The scorer compares obligations with the dimensions recovered from
  the vectors. It reports missing obligations, unexpected projections, and
  applicable assertion-outcome mismatches. Scoring is a separate step from the
  generator's per-case claim check. See the
  [coverage scorer](evaluation/score_vectors.py).
- **State properties.** Could this pre-state occur at the handler entry point?
  The standalone invariant scan checks selected necessary conditions, including
  on vectors whose operation should be rejected. For example, a finalized
  checkpoint in a future epoch exposes an unreachable state. An epoch-processing
  vector at the wrong slot exposes an invalid handler entry point. A clean scan
  establishes only the properties checked. Establishing reachability in general
  requires additional evidence, such as a valid transition history. See the
  [invariant scan](evaluation/invariant_scan.py).
- **Consensus-spec replay.** Does the executable consensus-layer specification
  produce the expected result? The independent runner decodes the serialized
  inputs, applies the case's preset, fork, and configuration, and executes the
  transition. It compares an accepted transition with the expected post-state or
  checks for the expected rejection. An accepted no-op has an unchanged
  post-state. Replay uses the vector format independently of the generator's
  coverage claims. See the [runner](../runner/README.md).
- **Focused code coverage.** Which spec statements and branches did the suite
  exercise? The evaluator collects a Python-spec slice for a handler or group,
  excludes designated shared helpers, and measures execution in that slice. A
  missed branch can reveal a condition absent from the target even when the
  suite satisfies every declared obligation. Review the annotated slice to
  decide whether to refine the focus, dimensions, profile, or fixtures. One
  limitation is that `sanity/blocks` uses full-block replay outside the
  instrumented slice, so its vectors do not measure the sliced
  `process_operations` body. See the
  [evaluation workflow](evaluation/README.md#workflow).
