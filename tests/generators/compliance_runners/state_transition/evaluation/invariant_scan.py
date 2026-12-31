"""Check state invariants and handler entry conditions in Gloas pre-states."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from itertools import pairwise
from pathlib import Path

from tests.generators.compliance_runners.runner.discovery import gather_tests
from tests.generators.compliance_runners.runner.io import read_yaml
from tests.generators.compliance_runners.runner.state_transition import decode_file, load_spec
from tests.generators.compliance_runners.state_transition.case_format import CLAIMS_FILE
from tests.generators.compliance_runners.state_transition.catalog import PROVIDERS


def entry_condition_violations(spec, state, runner, *, handler=None):
    """Check the point at which the runner enters the state transition."""
    if runner == "epoch_processing":
        if state.slot % spec.SLOTS_PER_EPOCH != spec.SLOTS_PER_EPOCH - 1:
            yield "epoch_handler_off_boundary"
        # process_slots calls process_slot before entering process_epoch.
        index = state.slot % spec.SLOTS_PER_HISTORICAL_ROOT
        block_root = state.block_roots[index]
        if state.state_roots[index] == spec.Root() or block_root == spec.Root():
            yield "epoch_slot_roots_missing"
        if block_root != spec.Root() and block_root != spec.hash_tree_root(
            state.latest_block_header
        ):
            yield "epoch_block_root_mismatch"
    if runner == "sanity" and state.slot < spec.SLOTS_PER_HISTORICAL_ROOT:
        # process_slot has yet to write this index for the first time.
        if (
            state.state_roots[state.slot] != spec.Root()
            or state.block_roots[state.slot] != spec.Root()
        ):
            yield "first_lap_destination_populated"
    if runner == "operations" and handler == "builder_exit_request":
        # apply_parent_execution_payload settles the parent payment before requests.
        parent_slot = state.latest_block_header.slot
        parent_epoch = spec.compute_epoch_at_slot(parent_slot)
        payment_index = parent_slot % spec.SLOTS_PER_EPOCH
        if parent_epoch == spec.get_current_epoch(state):
            payment_index += spec.SLOTS_PER_EPOCH
        elif parent_epoch != spec.get_previous_epoch(state):
            # An older parent's payment has already left the ring.
            return
        if state.builder_pending_payments[payment_index] != spec.BuilderPendingPayment.empty():
            yield "builder_exit_parent_payment_unsettled"


def state_invariant_violations(spec, state):
    """Check properties of a Gloas BeaconState independently of the handler."""
    epoch = spec.get_current_epoch(state)
    validator_count = len(state.validators)
    increment = spec.EFFECTIVE_BALANCE_INCREMENT

    if state.finalized_checkpoint.epoch > epoch:
        yield "future_finalized_epoch"
    if state.finalized_checkpoint.epoch > state.current_justified_checkpoint.epoch:
        yield "finalized_ahead_of_justified"

    parallel_lists = (
        state.balances,
        state.inactivity_scores,
        state.previous_epoch_participation,
        state.current_epoch_participation,
    )
    if any(len(values) != validator_count for values in parallel_lists):
        yield "parallel_validator_list_lengths"
    if any(v.slashed and v.exit_epoch == spec.FAR_FUTURE_EPOCH for v in state.validators):
        yield "slashed_without_exit"
    if any(v.withdrawable_epoch < v.exit_epoch for v in state.validators):
        yield "withdrawable_before_exit"
    if any(v.activation_eligibility_epoch > v.activation_epoch for v in state.validators):
        yield "eligible_after_activation"
    if any(v.effective_balance % increment for v in state.validators):
        yield "fractional_effective_increment"
    if any(amount % increment for amount in state.slashings):
        yield "fractional_slashings_increment"

    if any(builder.deposit_epoch > epoch for builder in state.builders):
        yield "future_builder_deposit"
    # Exit and post-exit top-up both schedule withdrawal at the current epoch
    # plus the configured delay. Use ints so an early withdrawal cannot underflow.
    delay = int(spec.config.MIN_BUILDER_WITHDRAWABILITY_DELAY)
    schedules = [
        (int(builder.deposit_epoch), int(builder.withdrawable_epoch) - delay)
        for builder in state.builders
        if builder.withdrawable_epoch != spec.FAR_FUTURE_EPOCH
    ]
    finalized_epoch = int(state.finalized_checkpoint.epoch)
    if any(deposit >= finalized_epoch for deposit, _ in schedules):
        yield "builder_exit_without_finalized_deposit"
    # Blocks first see non-genesis finality in epoch GENESIS_EPOCH + 4.
    # At block entry, finality then trails the current epoch by at least two.
    earliest_exit_epoch = max(int(state.fork.epoch), int(spec.GENESIS_EPOCH) + 4)
    if any(scheduled < max(earliest_exit_epoch, deposit + 3) for deposit, scheduled in schedules):
        yield "builder_withdrawal_epoch_too_early"
    if any(scheduled > int(epoch) for _, scheduled in schedules):
        yield "builder_withdrawal_epoch_too_late"
    payments = state.builder_pending_payments
    if any(p.weight and not p.withdrawal.amount for p in payments):
        yield "positive_weight_without_bid"
    if any(p.weight % increment for p in payments):
        yield "fractional_payment_weight"
    builder_count = len(state.builders)
    if any(
        p.withdrawal.amount and p.withdrawal.builder_index >= builder_count for p in payments
    ) or any(
        w.amount and w.builder_index >= builder_count for w in state.builder_pending_withdrawals
    ):
        yield "missing_payment_builder"

    if any(
        a.withdrawable_epoch > b.withdrawable_epoch
        for a, b in pairwise(state.pending_partial_withdrawals)
    ):
        yield "partial_queue_unordered"
    sources = [entry.source_index for entry in state.pending_consolidations]
    if len(set(sources)) != len(sources):
        yield "duplicate_consolidation_source"
    if any(
        i >= validator_count or state.validators[i].exit_epoch == spec.FAR_FUTURE_EPOCH
        for i in sources
    ):
        yield "queued_consolidation_without_exit"

    registered = {v.pubkey for v in state.validators}
    committees = (state.current_sync_committee, state.next_sync_committee)
    if any(pubkey not in registered for committee in committees for pubkey in committee.pubkeys):
        yield "unregistered_sync_pubkey"


@dataclass
class ProviderReport:
    scanned: int = 0
    failed: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    examples: dict[str, str] = field(default_factory=dict)


def case_source(case) -> str:
    """Name the provider that claims a case, or ``<runner>/<handler>`` without claims."""
    claims = case.test_dir / CLAIMS_FILE
    if not claims.is_file():
        return f"{case.runner}/{case.handler}"
    name = read_yaml(claims)["test_provider"]
    names = {
        entry.name
        for entry in PROVIDERS
        if (entry.runner, entry.handler) == (case.runner, case.handler)
    }
    if name not in names:
        raise ValueError(f"unexpected provider {name!r} for {case.handler}")
    return name


def scan(root: Path, *, provider=None, preset=None):
    """Scan Gloas state-transition pre-states in any supported vector layout.

    Cases claimed through dimensions.yaml are reported under their provider;
    other vectors, such as reference tests, under their runner and handler.
    """
    reports = defaultdict(ProviderReport)
    errors = {}

    def record_error(path: Path, exc: Exception) -> None:
        errors[str(path.relative_to(root))] = f"{type(exc).__name__}: {exc}"

    for case in gather_tests(root, kind="state_transition", on_error=record_error):
        if case.fork != "gloas" or (preset and case.preset != preset):
            continue
        relative = str(case.test_dir.relative_to(root))
        try:
            source = case_source(case)
            if provider and provider != source:
                continue
            spec = load_spec(case.preset, "gloas", case.test_dir)
            state = decode_file(spec, case.test_dir, "pre", spec.BeaconState)
        except Exception as exc:
            errors[relative] = f"{type(exc).__name__}: {exc}"
            continue

        faults = [
            *entry_condition_violations(spec, state, case.runner, handler=case.handler),
            *state_invariant_violations(spec, state),
        ]
        report = reports[f"{case.preset}/{source}"]
        report.scanned += 1
        report.failed += bool(faults)
        for fault in faults:
            report.counts[fault] = report.counts.get(fault, 0) + 1
            report.examples.setdefault(fault, relative)
    return dict(reports), errors


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--test-dir",
        type=Path,
        required=True,
        help="vector root: preset directories or a directory of */reftests",
    )
    parser.add_argument(
        "--provider",
        choices=sorted(p.name for p in PROVIDERS),
        help="only cases this provider claims in dimensions.yaml",
    )
    parser.add_argument("--preset", choices=("minimal", "mainnet"))
    parser.add_argument(
        "--json", type=Path, help="write counts, first example paths and input errors as JSON"
    )
    args = parser.parse_args(argv)

    reports, errors = scan(args.test_dir, provider=args.provider, preset=args.preset)
    for name, report in sorted(reports.items()):
        print(f"{name}: {report.failed}/{report.scanned} pre-states with violations")
        for fault, count in sorted(report.counts.items()):
            print(f"  {fault}: {count}  ({report.examples[fault]})")
    for path, message in errors.items():
        print(f"{path}: {message}", file=sys.stderr)

    scanned = sum(report.scanned for report in reports.values())
    failed = sum(report.failed for report in reports.values())
    print(f"Scanned {scanned} pre-states; {failed} with violations; {len(errors)} input errors.")
    if args.json:
        result = {
            "scanned": scanned,
            "failed": failed,
            "providers": {name: asdict(report) for name, report in reports.items()},
            "errors": errors,
        }
        args.json.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    if not scanned and not errors:
        print(f"No matching Gloas state-transition cases under {args.test_dir}", file=sys.stderr)
    if errors or not scanned:
        return 2
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
