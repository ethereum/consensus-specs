# Evaluating state-transition test suites

Use the invariant scan to check generated pre-states and the coverage evaluator
to see which Gloas spec branches a suite exercises. To measure a target's
declared coverage obligations, see the
[scoring guide](DECLARATIONS.md#review-and-score-a-target). To check expected
post-states and rejections against the spec, use the
[independent replay runner](../../runner/README.md).

Run the examples from the repository root with the project Python environment
active. Set `vectors` to your generated test root containing `minimal/`,
`mainnet/`, or both. The examples below use minimal ETH1 data reset vectors.

```sh
vectors=/path/to/generated/tests
work=$(mktemp -d)
evaluation=tests.generators.compliance_runners.state_transition.evaluation
```

## Checking pre-state invariants

```sh
python -m "$evaluation.invariant_scan" --test-dir "$vectors" \
  --preset minimal --provider eth1_data_reset --json "$work/invariants.json"
```

The scan checks state properties and handler entry conditions, including for
rejected operations. For example, an epoch-processing pre-state must be at the
last slot of its epoch. A clean scan establishes the checked conditions. Proving
reachability requires additional evidence such as a valid transition history.
The scan reads any Gloas state-transition vectors, including reference tests in
a `*/reftests` layout. Omit both filters to scan every case. `--provider`
selects the cases a provider claims in `dimensions.yaml`. See the
[implemented checks](invariant_scan.py).

Results give counts and one example path per violation, grouped by preset and
provider. Cases without `dimensions.yaml`, such as reference tests, are grouped
by runner and handler instead. Exit status is `0` for a clean scan, `1` for
violations, and `2` for input errors or an empty selection.

## Workflow

For focused code coverage, collect the spec slice and evaluate it with the same
group, preset, and work directory:

```sh
python -m "$evaluation.cli" collect --group eth1_data_reset --preset minimal --work-dir "$work"
python -m "$evaluation.cli" evaluate --group eth1_data_reset --preset minimal --work-dir "$work" \
  --tests "$vectors"
```

Use a handler name, a built-in group (`all` or `all_<runner>`, such as
`all_operations`), or a [named group](groups.yaml). For example,
`parent_execution_payload_plus_invoked` combines the parent payload and the
request handlers it calls. Supply vectors for every handler in the group.
Collection builds one slice from the group's root functions and their callees.
[Excluded helpers](exclusions.yaml) stay outside the coverage denominator. Each
exclusion needs a rationale and an independent coverage owner.

`evaluate` prints statement and branch coverage. Open
`$work/results/<preset>/<group>.json` for totals, vector counts, and the
`annotated_slice` path. In the annotation, `!` marks a missed executable line
and `>` marks an executed line. When interpreting a group containing
`sanity/blocks`, its vectors count toward the total, but their full-block replay
runs outside the instrumented `process_operations` slice.

## TARGET backend defaults and benchmarks

Generation and scoring inherit the target's backend. The shared default is
MiniZinc with Gecode, which requires the MiniZinc executable and solver. Some
targets select Python in `bind(..., backend="python")`. Use the scoring CLI's
`--backend` option or `TARGET.for_spec(spec, backend=...)` to override the
choice. See the [shared defaults](backend_config.py) and
[per-target defaults checked by tests](test_backend_defaults.py).

To compare generation and scoring on both backends for one target:

```sh
python -m "$evaluation.benchmark_backends" --providers eth1_data_reset --presets minimal \
  --profiles smoke --repeats 1 --output "$work/benchmark.json"
```

The benchmark checks that the backends agree on witnesses, obligations, and
scoring. The JSON records timings, solver calls, and peak memory for Python and
child processes separately. A Markdown summary is written alongside it. For the
full benchmark, supply only `--output`: the defaults cover a fixed set of 14
providers, both presets, and three repeats. Run benchmarks serially and keep
generated reports local.
