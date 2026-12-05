# ruff: noqa: N802  (test names carry the uppercase AC ID, QA-MASS design)
"""Tests for `evals/mass/bench.py`, the speed benchmark (QA-MASS-AC05)."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
BENCH_PATH = REPO / "evals" / "mass" / "bench.py"
SCHEMA_CHECK = REPO / "plugin" / "cli" / "tests" / "schema_check.py"


def load(name: str, path: Path) -> ModuleType:
    """Imports a module from its file."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


BENCH = load("mass_bench", BENCH_PATH)
SCHEMAS = load("bench_schema_check", SCHEMA_CHECK)


def tree_hash(root: Path) -> str:
    """One hash over every file path and its bytes."""
    h = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(str(path.relative_to(root)).encode() + b"\0" + path.read_bytes())
    return h.hexdigest()


class BenchAC05Test(unittest.TestCase):
    """QA-MASS-AC05: generated project, medians per command, slow is a warning."""

    def tmp(self) -> Path:
        """A temp folder removed after the test."""
        return Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_QA_MASS_AC05_generated_project_has_the_asked_size_and_is_deterministic(self) -> None:
        a, b = self.tmp(), self.tmp()
        BENCH.generate(a, specs=200, acs=7, tests=2000)
        BENCH.generate(b, specs=200, acs=7, tests=2000)
        self.assertEqual(tree_hash(a), tree_hash(b))
        specs = sorted((a / "specs" / "features").glob("*/spec.md"))
        self.assertEqual(len(specs), 200)
        self.assertEqual(specs[0].read_text().count("### BENCH-S001-AC"), 7)
        self.assertEqual(len(list((a / "tests").rglob("test_*.py"))), 2000)

    def test_QA_MASS_AC05_generated_project_validates_clean(self) -> None:
        root = self.tmp()
        BENCH.generate(root, specs=3, acs=7, tests=30)
        run = BENCH.RUNNER.run_specone(root, ["validate", "--require-tests"], "bench")
        payload = json.loads(run.stdout)
        self.assertEqual(payload["counts"]["errors"], 0, run.stdout)
        self.assertEqual(payload["counts"]["specs"], 3)

    def test_QA_MASS_AC05_median_and_slow_mark(self) -> None:
        self.assertEqual(BENCH.median_ms([0.3, 0.1, 0.2]), 200.0)
        times = {"validate": [0.1] * 5, "status": [0.31] * 5, "next": [0.3] * 5}
        rows = BENCH.summarize(times, limit_ms=300)
        self.assertEqual(
            [(r["command"], r["slow"]) for r in rows],
            [("specone validate", False), ("specone status", True), ("specone next", True)],
        )

    def test_QA_MASS_AC05_slow_is_a_warning_and_exits_0(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = BENCH.main(["--specs", "2", "--tests", "4", "--repeat", "5", "--limit-ms", "0"])
        self.assertEqual(code, 0)
        text = out.getvalue()
        for command in ("validate", "status", "context BENCH-S001", "next"):
            self.assertIn(f"specone {command}", text)
        self.assertIn("SLOW", text)
        self.assertIn("warning", text)

    def test_QA_MASS_AC05_json_report_matches_schema(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = BENCH.main(["--specs", "2", "--tests", "4", "--repeat", "2", "--json"])
        report: dict[str, Any] = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(SCHEMAS.check(report, SCHEMAS.load_schema("bench-run-1")), [])
        self.assertEqual([c["runs"] for c in report["commands"]], [2, 2, 2, 2])
        self.assertEqual(report["project"], {"specs": 2, "acs": 7, "tests": 4})

    def test_QA_MASS_AC05_a_crash_exits_1(self) -> None:
        crashed = BENCH.RUNNER.Run("bench", ("status",), 1, "", "Traceback: x", 0.1)
        out = io.StringIO()
        with (
            mock.patch.object(BENCH.RUNNER, "run_specone", return_value=crashed),
            contextlib.redirect_stdout(out),
        ):
            code = BENCH.main(["--specs", "1", "--tests", "1", "--repeat", "1"])
        self.assertEqual(code, 1)
        self.assertIn("CRASH", out.getvalue())


if __name__ == "__main__":
    unittest.main()
