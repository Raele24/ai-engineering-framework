#!/usr/bin/env python3
"""Deterministic local test runner for the AI Engineering Framework.

Runs all Python standard-library unittest suites grouped coherently by Baseline
and M9 Tiers A-D, reporting explicit passed/failed/errored/skipped/blocked counts
and preserving runtime-verification boundaries without external dependencies.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import sys
import time
import unittest
from typing import Dict, Iterator, List, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
for _path in (str(REPO_ROOT), str(SCRIPT_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import platform_capabilities  # noqa: E402


@dataclass(frozen=True)
class SuiteSpec:
    suite_id: str
    tier: str
    target: str
    description: str


SUITE_CATALOG: Sequence[SuiteSpec] = (
    SuiteSpec(
        suite_id="baseline_core",
        tier="BASELINE",
        target="tests.test_framework",
        description="Core framework parser, inventory, sync, validation, BM25, and bootstrap basics",
    ),
    SuiteSpec(
        suite_id="baseline_m7",
        tier="BASELINE",
        target="tests.test_m7_hardening",
        description="M7 consumer validation modes, pack filtering, link rewrite, stack templates, SDK preflight",
    ),
    SuiteSpec(
        suite_id="baseline_skill_sources",
        tier="BASELINE",
        target="tests.test_skill_sources",
        description="Official skills identical to their pinned originals, in the framework and in consumer projects",
    ),
    SuiteSpec(
        suite_id="baseline_consumer_hygiene",
        tier="BASELINE",
        target="tests.test_consumer_hygiene",
        description="Git state, .gitignore, exit codes, notices and review diff in consumer projects",
    ),
    SuiteSpec(
        suite_id="tier_a_capabilities",
        tier="A",
        target="tests.test_m9_capabilities",
        description="Tier A: Canonical platform capability model, state vocabulary, and upstream registry parity",
    ),
    SuiteSpec(
        suite_id="tier_a_contracts",
        tier="A",
        target="tests.test_m9_agent_platform_contracts",
        description="Tier A: Agent frontmatter, tool ID mapping, Antigravity hooks, TOML/JSON settings, adapter contracts",
    ),
    SuiteSpec(
        suite_id="tier_b_bootstrap_matrix",
        tier="B",
        target="tests.test_m9_projection_lifecycle",
        description="Tier B: Native skill projection matrix, Lockfile v2 & v0.3.0 migration, pruning, security guards",
    ),
    SuiteSpec(
        suite_id="tier_c_consumer_validation",
        tier="C",
        target="tests.test_m9_isolation_operations.TestM9ConsumerValidation",
        description="Tier C: Consumer isolation, host-global INFO reporting, ERROR/WARNING/INFO classification, exit codes",
    ),
    SuiteSpec(
        suite_id="tier_d_operational_reliability",
        tier="D",
        target="tests.test_m9_isolation_operations.TestM9OperationalReliability",
        description="Tier D: HTTP/dev-server readiness, port conflicts, PID-scoped cleanup, Windows PowerShell 5.1 reliability",
    ),
    SuiteSpec(
        suite_id="tier_e_custom_composition",
        tier="E",
        target="tests.test_m10_custom_composition",
        description="Tier E: Inline overlay composition, custom skills/agents, disabled toggles, standalone compose, brownfield import",
    ),
)

TIER_FILTER_MAP: Dict[str, set[str]] = {
    "ALL": {"BASELINE", "A", "B", "C", "D", "E"},
    "BASELINE": {"BASELINE"},
    "A": {"A"},
    "B": {"B"},
    "C": {"C"},
    "D": {"D"},
    "E": {"E"},
}


def _collect_runtime_boundary_summary() -> List[Dict[str, str]]:
    model = platform_capabilities.load_platform_capabilities()
    host_notes = {
        "antigravity": "LIVE_E2E_VERIFIED (reference runtime)",
        "codex": "PARTIAL_LIVE_VERIFIED (Windows OS sandbox setup external)",
        "claude-code": "NOT_RUN_ON_THIS_HOST (requires Claude Pro/Max/Ultra auth)",
        "copilot": "NOT_RUN_ON_THIS_HOST (requires Copilot CLI / VS Code extension auth)",
        "gemini-cli": "NOT_RUN_ON_THIS_HOST (requires eligible Gemini tier)",
    }
    rows: List[Dict[str, str]] = []
    for pid in model["platform_ids"]:
        plat = platform_capabilities.get_platform(model, pid)
        status = str(plat["runtime_status"])
        execution = host_notes.get(pid, "NOT_RUN_ON_THIS_HOST")
        rows.append(
            {
                "platform": pid,
                "contracts": "SUPPORTED & VALIDATED",
                "capability_runtime_status": status,
                "offline_suite_execution": execution,
            }
        )
    return rows


def complete_catalog(tests_dir: Path = REPO_ROOT / "tests") -> List[SuiteSpec]:
    """Return the catalog plus one baseline suite for every test file it does not name, so that none is left out."""
    named = {".".join(spec.target.split(".")[:2]) for spec in SUITE_CATALOG}
    missing = [p.stem for p in sorted(tests_dir.glob("test_*.py")) if f"tests.{p.stem}" not in named]
    return [*SUITE_CATALOG, *(SuiteSpec(f"baseline_{m[5:]}", "BASELINE", f"tests.{m}", "") for m in missing)]


def _test_ids(target: str) -> List[str]:
    def walk(suite: unittest.TestSuite) -> Iterator[str]:
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                yield from walk(item)
            else:
                yield item.id()

    loader = unittest.TestLoader()
    ids = list(walk(loader.loadTestsFromName(target)))
    return [target] if loader.errors else ids  # a file that cannot be imported runs whole, and reports its error


def _run_target(target: str, verbose: bool = False) -> Dict[str, object]:
    """Run one test, or a whole module, and return plain data that can cross a process boundary."""
    stream, printed = io.StringIO(), io.StringIO()
    start = time.monotonic()
    with redirect_stdout(printed), redirect_stderr(printed):
        suite = unittest.TestLoader().loadTestsFromName(target)
        result = unittest.TextTestRunner(stream=stream, verbosity=2 if verbose else 1).run(suite)
    problems = list(result.failures) + list(result.errors)
    if result.unexpectedSuccesses:
        problems += [(t, "unexpected success") for t in result.unexpectedSuccesses]
    return {
        "total": result.testsRun,
        "failed": len(result.failures) + len(result.unexpectedSuccesses),
        "errored": len(result.errors),
        "skipped": len(result.skipped),
        "elapsed_seconds": time.monotonic() - start,
        "ok": result.wasSuccessful(),
        "skipped_details": [{"test": str(t), "reason": reason} for t, reason in result.skipped],
        "failure_details": [{"test": str(t), "traceback": tb} for t, tb in problems],
        "raw_output": stream.getvalue(),
    }


def _silence_worker() -> None:
    """Drop what the commands started by the tests print, so that it never mixes with the report."""
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)


def _summarize(spec: SuiteSpec, parts: List[Dict[str, object]]) -> Dict[str, object]:
    counts = {key: sum(int(p[key]) for p in parts) for key in ("total", "failed", "errored", "skipped")}  # type: ignore[call-overload]
    return {
        "suite_id": spec.suite_id,
        "tier": spec.tier,
        "target": spec.target,
        "description": spec.description,
        **counts,
        "passed": max(0, counts["total"] - counts["failed"] - counts["errored"] - counts["skipped"]),
        "blocked": 0,
        "elapsed_seconds": round(sum(float(p["elapsed_seconds"]) for p in parts), 3),  # type: ignore[arg-type]
        "status": "PASS" if all(p["ok"] for p in parts) else "FAIL",
        "skipped_details": [d for p in parts for d in p["skipped_details"]],  # type: ignore[attr-defined]
        "failure_details": [d for p in parts for d in p["failure_details"]],  # type: ignore[attr-defined]
        "raw_output": "".join(str(p["raw_output"]) for p in parts),
    }


def run_suites(specs: Sequence[SuiteSpec], jobs: int, verbose: bool = False) -> List[Dict[str, object]]:
    """Run the suites one test at a time on several processes; the tests share no files, only the read-only repository."""
    if jobs <= 1:
        return [_summarize(spec, [_run_target(spec.target, verbose)]) for spec in specs]
    with ProcessPoolExecutor(max_workers=jobs, initializer=_silence_worker) as pool:
        pending = [(spec, [pool.submit(_run_target, tid, verbose) for tid in _test_ids(spec.target)]) for spec in specs]
        return [_summarize(spec, [f.result() for f in futures]) for spec, futures in pending]


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run deterministic AI Engineering Framework tests by tier.")
    parser.add_argument(
        "--tier",
        type=str,
        default="all",
        choices=["all", "baseline", "A", "B", "C", "D", "E", "a", "b", "c", "d", "e"],
        help="Run all tiers or filter by baseline/A/B/C/D/E",
    )
    parser.add_argument("--json", action="store_true", help="Emit structured JSON summary")
    parser.add_argument("--verbose", action="store_true", help="Print detailed unittest output per suite")
    parser.add_argument(
        "--fail-on-skip",
        action="store_true",
        help="Treat any skipped test as non-zero failure",
    )
    parser.add_argument(
        "--jobs", type=int, default=min(12, os.cpu_count() or 1), help="Parallel processes (default: one per CPU, at most 12; 1 = serial)"
    )
    args = parser.parse_args(argv)

    allowed_tiers = TIER_FILTER_MAP[args.tier.upper()]
    selected = [s for s in complete_catalog() if s.tier in allowed_tiers]

    start = time.monotonic()
    suite_results = run_suites(selected, args.jobs, verbose=args.verbose)
    wall_seconds = round(time.monotonic() - start, 1)
    tier_totals: Dict[str, Dict[str, int]] = {}
    for res in suite_results:
        bucket = tier_totals.setdefault(
            str(res["tier"]),
            {"total": 0, "passed": 0, "failed": 0, "errored": 0, "skipped": 0, "blocked": 0},
        )
        for key in bucket:
            bucket[key] += int(res[key])  # type: ignore[arg-type]

    totals = {
        "total": sum(int(r["total"]) for r in suite_results),
        "passed": sum(int(r["passed"]) for r in suite_results),
        "failed": sum(int(r["failed"]) for r in suite_results),
        "errored": sum(int(r["errored"]) for r in suite_results),
        "skipped": sum(int(r["skipped"]) for r in suite_results),
        "blocked": sum(int(r["blocked"]) for r in suite_results),
        "elapsed_seconds": wall_seconds,
    }
    runtime_boundaries = _collect_runtime_boundary_summary()
    overall_ok = totals["failed"] == 0 and totals["errored"] == 0 and (
        not args.fail_on_skip or totals["skipped"] == 0
    )

    payload = {
        "status": "PASS" if overall_ok else "FAIL",
        "tier_filter": args.tier.upper(),
        "totals": totals,
        "by_tier": tier_totals,
        "suites": [
            {k: v for k, v in r.items() if k != "raw_output"}
            for r in suite_results
        ],
        "runtime_verification_boundaries": runtime_boundaries,
    }

    if args.json:
        print(json.dumps(payload, indent=2))
        return 0 if overall_ok else 1

    print("=== AI Engineering Framework Automated Test Runner ===")
    for r in suite_results:
        print(
            f"  [{r['status']}] Tier {r['tier']} | {r['suite_id']} ({r['target']}): "
            f"{r['passed']}/{r['total']} passed, {r['failed']} failed, {r['errored']} error, "
            f"{r['skipped']} skipped ({r['elapsed_seconds']}s)"
        )
        if args.verbose:
            print(r["raw_output"])
        for skip_item in r["skipped_details"]:  # type: ignore[attr-defined]
            print(f"      SKIPPED: {skip_item['test']} -> {skip_item['reason']}")
        for fail_item in r["failure_details"]:  # type: ignore[attr-defined]
            print(f"      FAILURE: {fail_item['test']}\n{fail_item['traceback']}")

    print("\n--- Summary by Tier ---")
    for tier_name, b in tier_totals.items():
        print(
            f"  Tier {tier_name}: total={b['total']}, passed={b['passed']}, "
            f"failed={b['failed']}, errored={b['errored']}, skipped={b['skipped']}, blocked={b['blocked']}"
        )

    print(
        f"\nOVERALL: {payload['status']} | total={totals['total']}, passed={totals['passed']}, "
        f"failed={totals['failed']}, errored={totals['errored']}, skipped={totals['skipped']} "
        f"({totals['elapsed_seconds']}s, {max(1, args.jobs)} job(s))"
    )
    return 0 if overall_ok else 1


if __name__ == "__main__":
    sys.exit(main())
