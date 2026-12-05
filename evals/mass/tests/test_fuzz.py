# ruff: noqa: N802  (test names carry the uppercase AC ID, QA-MASS design)
"""Tests for `evals/mass/fuzz.py`, the spec parser fuzz (QA-MASS-AC03).

A fake `specone` package in a temp folder misbehaves on purpose, so each kind
of crash is seen; one small run uses the real CLI.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

REPO = Path(__file__).resolve().parents[3]
FUZZ_PATH = REPO / "evals" / "mass" / "fuzz.py"
SCHEMA_CHECK = REPO / "plugin" / "cli" / "tests" / "schema_check.py"


def load(name: str, path: Path) -> ModuleType:
    """Imports a module from its file."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


FUZZ = load("mass_fuzz", FUZZ_PATH)
SCHEMAS = load("fuzz_schema_check", SCHEMA_CHECK)

_FAKE_MAIN = '''
"""A fake specone CLI for the fuzz tests; behaviour picked by the spec text."""

import json
import sys
from pathlib import Path

argv = sys.argv[1:]
root = Path(argv[argv.index("--root") + 1])
text = (root / "specs" / "features" / "fuzz" / "spec.md").read_bytes()
if b"FAKE_BOOM" in text:
    raise RuntimeError("parser blew up")
if b"FAKE_EXIT2" in text:
    print(json.dumps({"schema": "specone.error/1", "ok": False, "error": "x"}))
    sys.exit(2)
if b"FAKE_OTHER" in text:
    print(json.dumps({"schema": "specone.error/1", "ok": False, "error": "x"}))
    sys.exit(1)
print(json.dumps({"schema": "specone.validate/1", "ok": True, "issues": [],
                  "counts": {"errors": 0, "warnings": 0, "specs": 1}}))
'''


def fake_cli(tmp: Path) -> Path:
    """Writes the fake `specone` package and returns its source folder."""
    pkg = tmp / "fakesrc" / "specone"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "__main__.py").write_text(textwrap.dedent(_FAKE_MAIN), encoding="utf-8")
    return pkg.parent


class FuzzAC03Test(unittest.TestCase):
    """QA-MASS-AC03: validate never crashes on real or broken spec files."""

    def tmp(self) -> Path:
        """A temp folder removed after the test."""
        return Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_QA_MASS_AC03_cases_are_deterministic_for_a_seed(self) -> None:
        first = FUZZ.make_cases(seed=7, count=30)
        again = FUZZ.make_cases(seed=7, count=30)
        other = FUZZ.make_cases(seed=8, count=30)
        self.assertEqual([(c.name, c.data) for c in first], [(c.name, c.data) for c in again])
        self.assertNotEqual([c.data for c in first], [c.data for c in other])
        self.assertEqual(len(first), len(FUZZ.fixed_cases()) + 30)

    def test_QA_MASS_AC03_broken_kinds_from_the_ac_are_present(self) -> None:
        cases = {c.name: c.data for c in FUZZ.fixed_cases()}
        self.assertEqual(cases["empty"], b"")
        self.assertTrue(cases["cut-front-matter"].startswith(b"---\n"))
        self.assertNotIn(b"\n---\n", cases["cut-front-matter"][3:])
        with self.assertRaises(UnicodeDecodeError):
            cases["invalid-utf8"].decode("utf-8")
        self.assertGreaterEqual(len(cases["very-large"]), 5_000_000)

    def test_QA_MASS_AC03_real_specs_are_seeds_and_secrets_are_skipped(self) -> None:
        corpus = self.tmp() / "other-repo"
        (corpus / "specs" / "001-login").mkdir(parents=True)
        (corpus / "specs" / "001-login" / "spec.md").write_text("# Login\nSEEDTEXT\n")
        (corpus / "specs" / ".env").write_text("NOT-A-REAL-SECRET")
        (corpus / "specs" / "credentials.md").write_text("NOT-A-REAL-SECRET")
        (corpus / "README.md").write_text("outside specs")
        found = FUZZ.corpus_files([corpus])
        self.assertIn(corpus / "specs" / "001-login" / "spec.md", found)
        self.assertNotIn(corpus / "specs" / "credentials.md", found)
        self.assertNotIn(corpus / "README.md", found)
        cases = FUZZ.make_cases(seed=1, count=1000, corpus=[corpus])
        self.assertTrue(any(b"SEEDTEXT" in c.data for c in cases))
        self.assertFalse(any(b"NOT-A-REAL-SECRET" in c.data for c in cases))
        # This repo's own specs are always seeds.
        self.assertTrue(any(b"## Acceptance criteria" in c.data for c in cases))

    def test_QA_MASS_AC03_traceback_exit_2_and_wrong_schema_are_failures(self) -> None:
        tmp = self.tmp()
        src = fake_cli(tmp)
        cases = [
            FUZZ.Case("ok", b"fine"),
            FUZZ.Case("boom", b"FAKE_BOOM"),
            FUZZ.Case("exit2", b"FAKE_EXIT2"),
            FUZZ.Case("other", b"FAKE_OTHER"),
        ]
        failures = FUZZ.run_fuzz(cases, cli_src=src, jobs=2)
        reasons = {f.case: f.reason for f in failures}
        self.assertEqual(sorted(reasons), ["boom", "exit2", "other"])
        self.assertIn("traceback", reasons["boom"])
        self.assertIn("exit code 2", reasons["exit2"])
        self.assertIn("specone.error/1", reasons["other"])

    def test_QA_MASS_AC03_main_exits_1_and_saves_failing_input(self) -> None:
        tmp = self.tmp()
        src = fake_cli(tmp)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = FUZZ.main(
                ["--cases", "0", "--json", "--save", str(tmp / "saved")],
                cli_src=src,
                extra=[FUZZ.Case("boom", b"FAKE_BOOM")],
            )
        self.assertEqual(code, 1)
        report = json.loads(out.getvalue())
        self.assertEqual(SCHEMAS.check(report, SCHEMAS.load_schema("fuzz-run-1")), [])
        self.assertFalse(report["ok"])
        self.assertEqual([f["case"] for f in report["failures"]], ["boom"])
        self.assertEqual((tmp / "saved" / "boom.md").read_bytes(), b"FAKE_BOOM")

    def test_QA_MASS_AC03_real_cli_never_crashes_on_a_small_run(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = FUZZ.main(["--seed", "3", "--cases", "12", "--json"])
        report: dict[str, Any] = json.loads(out.getvalue())
        self.assertEqual(report["failures"], [])
        self.assertEqual(code, 0)
        self.assertEqual(report["cases"], len(FUZZ.fixed_cases()) + 12)
        self.assertEqual(SCHEMAS.check(report, SCHEMAS.load_schema("fuzz-run-1")), [])


if __name__ == "__main__":
    unittest.main()
