#!/usr/bin/env python3
"""Speed benchmark for the everyday commands (QA-MASS-AC05).

Generates a project with 200 specs of 7 ACs each and 2,000 test files (the
same bytes for the same arguments), then runs `specone validate`, `specone
status`, `specone context BENCH-S001` and `specone next` 5 times each, every run
in its own `python -m specone ... --json` subprocess, and reports the median
time per command. A median at or over 300 ms (D0023) is marked slow: a
warning, not a failure. Only a crash (as `evals/mass/runner.py` defines it)
makes the run exit 1. No network.

Usage:
    python3 evals/mass/bench.py [--specs 200] [--acs 7] [--tests 2000] [--repeat 5]
                                [--limit-ms 300] [--json]
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import statistics
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

RUNNER_PATH = Path(__file__).resolve().parent / "runner.py"
CONFIG = """\
autonomy = "balanced"
specs_dir = "specs/features"

[[apps]]
name = "bench"
path = "."
kind = "backend-api"
"""


def _load_runner() -> ModuleType:
    """Imports `evals/mass/runner.py` (subprocess runs and crash checks)."""
    name = "specone_mass_runner"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, RUNNER_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {RUNNER_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


RUNNER = _load_runner()


def spec_id(n: int) -> str:
    """The ID of the n-th generated spec, from 1: `BENCH-S001`."""
    return f"BENCH-S{n:03d}"


def _spec_text(n: int, acs: int) -> str:
    """One generated spec in the approved shape."""
    sid = spec_id(n)
    blocks = "".join(
        f"### {sid}-AC{a:02d}: Rule {a} of feature {n}\n\n"
        f"- **Given** a user with {a} saved items\n"
        f"- **When** the user opens list {n}\n"
        f"- **Then** the list shows {a} items in saved order\n\n"
        for a in range(1, acs + 1)
    )
    return (
        f"---\nid: {sid}\ntitle: Feature {n}\nstatus: draft\nowner: bench\napp: bench\n"
        f"code: [src/feature_{n:03d}.py]\ntests: [tests/bench_{n:03d}/]\ndepends_on: []\n"
        f"last_reviewed: 2026-12-01\n---\n\n# Feature {n}\n\n## Purpose\n\n"
        f"Users see list {n}. Generated for the speed benchmark.\n\n"
        "## Users and scenarios\n\n- A user opens a list.\n\n"
        "## Requirements\n\n- When the user opens a list, the system shall show the items.\n\n"
        f"## Acceptance criteria\n\n{blocks}"
        "## Constraints and non-goals\n\n- None.\n\n## Glossary\n\n## Open questions\n\n"
        "## History\n\n- 2026-12-01: Created.\n"
    )


def generate(root: Path, specs: int = 200, acs: int = 7, tests: int = 2000) -> None:
    """Writes the benchmark project into `root`.

    Test files are spread evenly over the specs; each names one AC of its
    spec, so every AC is covered when there are at least as many test files
    as ACs.

    Args:
        root: An empty folder.
        specs: The number of specs.
        acs: ACs per spec.
        tests: Test files in all.
    """
    (root / ".specone").mkdir(parents=True, exist_ok=True)
    (root / ".specone" / "config.toml").write_text(CONFIG, encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    for n in range(1, specs + 1):
        folder = root / "specs" / "features" / f"bench-s{n:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "spec.md").write_text(_spec_text(n, acs), encoding="utf-8")
        (root / "src" / f"feature_{n:03d}.py").write_text(f"VALUE = {n}\n", encoding="utf-8")
    for t in range(tests):
        n = t % specs + 1
        k = t // specs
        ac = k % acs + 1
        sid = spec_id(n).replace("-", "_")
        folder = root / "tests" / f"bench_{n:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"test_{k:03d}.py").write_text(
            f'"""Generated test {t}."""\n\n\ndef test_{sid}_AC{ac:02d}_case_{k}():\n'
            f"    assert {n} > 0\n",
            encoding="utf-8",
        )


COMMANDS: tuple[tuple[str, ...], ...] = (
    ("validate",),
    ("status",),
    ("context", spec_id(1)),
    ("next",),
)


def median_ms(seconds: Sequence[float]) -> float:
    """The median of run times in seconds, in milliseconds (1 decimal)."""
    return round(statistics.median(seconds) * 1000, 1)


def summarize(times: dict[str, list[float]], limit_ms: float) -> list[dict[str, Any]]:
    """One row per command: runs, median and the slow mark.

    Args:
        times: Command (argv joined by spaces) mapped to run times in seconds.
        limit_ms: A median at or over this is slow.

    Returns:
        Rows in the order of `times`.
    """
    rows = []
    for command, runs in times.items():
        med = median_ms(runs)
        rows.append(
            {
                "command": f"specone {command}",
                "runs": len(runs),
                "median_ms": med,
                "slow": med >= limit_ms,
            }
        )
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    """Generates the project, times the commands and prints the report.

    Args:
        argv: The arguments (default `sys.argv[1:]`).

    Returns:
        0 when nothing crashed (slow is only a warning), 1 on a crash.
    """
    parser = argparse.ArgumentParser(description="Speed benchmark (QA-MASS-AC05).")
    parser.add_argument("--specs", type=int, default=200)
    parser.add_argument("--acs", type=int, default=7)
    parser.add_argument("--tests", type=int, default=2000)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--limit-ms", type=float, default=300.0)
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)
    crashes: list[str] = []
    times: dict[str, list[float]] = {}
    with tempfile.TemporaryDirectory(prefix="specone-bench-") as tmp:
        root = Path(tmp) / "bench"
        generate(root, args.specs, args.acs, args.tests)
        for argv_cmd in COMMANDS:
            label = " ".join(argv_cmd)
            times[label] = []
            for _ in range(args.repeat):
                run = RUNNER.run_specone(root, list(argv_cmd), "bench")
                times[label].append(run.seconds)
                crashes += [f"specone {label}: {r}" for r in RUNNER.crash_reasons(run)]
    rows = summarize(times, args.limit_ms)
    if args.json:
        report = {
            "schema": "specone.bench-run/1",
            "ok": not crashes,
            "limit_ms": args.limit_ms,
            "project": {"specs": args.specs, "acs": args.acs, "tests": args.tests},
            "commands": rows,
            "crashes": crashes,
        }
        print(json.dumps(report, indent=2))
    else:
        print(
            f"bench: {args.specs} specs x {args.acs} ACs, {args.tests} test files, "
            f"{args.repeat} runs each, limit {args.limit_ms:g} ms"
        )
        for row in rows:
            mark = "SLOW" if row["slow"] else "ok  "
            print(f"{mark} {row['command']}: median {row['median_ms']} ms")
        for line in crashes:
            print(f"CRASH {line}")
        slow = [r["command"] for r in rows if r["slow"]]
        if slow:
            print(
                f"warning: {len(slow)} command(s) at or over {args.limit_ms:g} ms "
                f"(D0023): {', '.join(slow)}"
            )
    return 1 if crashes else 0


if __name__ == "__main__":
    sys.exit(main())
