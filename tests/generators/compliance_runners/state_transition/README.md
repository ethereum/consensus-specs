# State-transition compliance test generator

Generate Gloas reference-test vectors for the `minimal` and `mainnet` presets.
Each provider selects abstract cases for a coverage profile, materializes them
as concrete vectors, and checks the recorded coverage claims against the
serialized cases. The independent runner replays the vectors against the
executable consensus specification.

## Generate and replay a suite

The ETH1 data reset provider uses MiniZinc with Gecode. From the repository
root, generate a smoke suite in a fresh directory and replay it:

```sh
vectors=$(mktemp -d)
make comptests kind=state_transition handler=eth1_data_reset profile=smoke \
  threads=1 comptests_dir="$vectors"
uv run pytest tests/generators/compliance_runners/runner/test_run.py \
  --kind=state_transition --test-dir "$vectors"
```

Each generation run **replaces the selected handler's `pyspec_tests` directory**
under the chosen preset. Use separate output roots to keep different profiles or
seeds. For replaying multiple roots or selecting a slice of cases, see the
[runner guide](../runner/README.md).

## Generation options

Use `make comptests kind=state_transition` to build the executable specs and
generate vectors. With the specs already built, the Python module also supports
direct generation. Run
`uv run python -m tests.generators.compliance_runners.state_transition.run --help`
to list its options and handler names.

| Make variable   | Module option        | Default and meaning                                                                             |
| --------------- | -------------------- | ----------------------------------------------------------------------------------------------- |
| `handler`       | `--handler`          | `all`. Select a protocol handler to generate cases from all its providers.                      |
| `preset`        | `--preset`           | `minimal`. Use `mainnet` for mainnet constants.                                                 |
| `profile`       | `--profile`          | `standard`. Each provider declares its coverage plan.                                           |
| `seed`          | `--seed`             | `0`. Varies concrete choices reproducibly for the same abstract cases.                          |
| `comptests_dir` | `--comptests-output` | Make defaults to `../compliance-spec-tests/tests`. The module requires an explicit output root. |

Use `smoke` for a small representative suite, `normal` or `exceptional` for the
provider's routine or exceptional plan, and `max` for its largest plan. Some
providers define no exceptional cases. The aggregate withdrawals provider gives
`smoke` and `exceptional` the same coverage plan. For solver requirements, see
the
[backend defaults](evaluation/README.md#target-backend-defaults-and-benchmarks).

## Handlers

The [catalog](catalog.py) maps protocol handlers to providers and test formats.

- [Operations](../../../formats/operations/README.md) — `attestation`,
  `attester_slashing`, `block_header`, `bls_to_execution_change`,
  `builder_deposit_request`, `builder_exit_request`, `consolidation_request`,
  `deposit_request`, `execution_payload_bid`, `parent_execution_payload`,
  `payload_attestation`, `proposer_slashing`, `sync_aggregate`,
  `voluntary_exit`, `withdrawal_request`, `withdrawals`.
- [Epoch processing](../../../formats/epoch_processing/README.md) —
  `builder_pending_payments`, `effective_balance_updates`, `eth1_data_reset`,
  `historical_summaries_update`, `inactivity_updates`,
  `justification_and_finalization`, `participation_flag_updates`,
  `pending_consolidations`, `pending_deposits`, `proposer_lookahead`,
  `ptc_window`, `randao_mixes_reset`, `registry_updates`,
  `rewards_and_penalties`, `slashings`, `slashings_reset`,
  `sync_committee_updates`.
- Sanity — [`blocks`](../../../formats/sanity/blocks.md) exercises individual
  operation lists and dispatch across lists in signed blocks.
  [`slots`](../../../formats/sanity/slots.md) exercises slot processing.

## Output

```text
<output>/<preset>/gloas/<runner>/<handler>/pyspec_tests/case_XXXX/
```

Each case contains a pre-state (`pre.ssz_snappy`), its format-specific inputs,
and a manifest (`manifest.yaml`). Accepted cases include `post.ssz_snappy`. For
a no-op it matches the pre-state. Rejection cases omit the post-state. A case
can also supply runtime metadata (`meta.yaml`) or configuration overrides
(`config.yaml`).

Providers for the same handler share one numbered suite. For example,
`withdrawals` includes both aggregate and single-entry cases. The manifest uses
the handler name, while `dimensions.yaml` records the provider
(`test_provider`), seed, and claimed dimensions.

## Developing and evaluating providers

Start with the [test methodology](TEST_METHODOLOGY.md) for how cases are
selected, materialized, and observed. The
[declaration guide](evaluation/DECLARATIONS.md) walks through a provider's
`target.py` and `observation.py` and shows how to score the generated suite
against its profile. The [evaluation guide](evaluation/README.md) covers
pre-state invariant scans and focused spec code coverage.
