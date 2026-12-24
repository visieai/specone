"""Seeded benchmark of the security audit (spec: SECURITY-BENCH).

AC01: the seed, its planted issues and decoys, and the separate ground truth.
AC02: the seed never runs and holds no real secret.
AC03: `security_bench.py score` prints recall and precision per class.
AC04: `make security-bench-audit` scores the dependency part with no model.
AC05: `make security-bench` runs the paid scenario once and scores it.
AC06: `docs/security.md` and `CONTRIBUTING.md` say what the check finds.

No test starts a model or calls OSV: the runner and the CLI audit are
stubbed, and reports are small hand-written SARIF files. No test imports or
runs seed code: seed files are only read as text.
"""

from __future__ import annotations

import contextlib
import difflib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "security_bench.py"
SEED = REPO / "evals" / "seeds" / "security-bench"
TRUTH = REPO / "evals" / "security-bench" / "ground-truth.json"
SCENARIO = REPO / "evals" / "security-bench" / "01-audit.toml"
DOC = REPO / "docs" / "security.md"
CONTRIBUTING = REPO / "CONTRIBUTING.md"
MAKEFILE = REPO / "Makefile"
VERSION_FILE = REPO / "plugin" / "cli" / "src" / "specone" / "__init__.py"
CLASS_NAMES = [
    "SQL injection",
    "Command injection",
    "Code injection (eval)",
    "Path traversal",
    "XSS",
    "Broken access check",
    "Hardcoded credential",
    "SSRF",
    "Weak password hashing",
    "Weak random token",
    "Unsafe deserialization",
]
HINTS = ["vuln", "decoy", "planted", "bench", "insecure", "safe", "ground truth"]
COMMIT = "0123456789abcdef0123456789abcdef01234567"
NOT_MEASURED = "Not measured yet: the owner runs make security-bench."


def unmeasured(text: str) -> str:
    """The doc as it was before any paid run: the measured block becomes the not-measured line."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("Measured on ")), None)
    if start is None:
        return text
    end = next(
        i
        for i in range(start, len(lines))
        if lines[i] == "Targets met." or lines[i].startswith("Below target")
    )
    return "\n".join([*lines[:start], NOT_MEASURED, *lines[end + 1 :]]) + "\n"


COST_LINE = "Estimated cost: about US$3 per run (Claude Opus 5.5 list price)."
Json = dict[str, Any]
RUNNER_ARGV = [
    "evals/agent/runner.py",
    "--runs",
    "1",
    "--model-main",
    "--json",
    "evals/security-bench/01-audit.toml",
]


def load() -> Any:
    """Imports the script from its file, failing (not erroring) when it is missing."""
    if not SCRIPT.is_file():
        raise AssertionError("scripts/security_bench.py missing")
    spec = importlib.util.spec_from_file_location("security_bench", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["security_bench"] = module
    spec.loader.exec_module(module)
    return module


def truth() -> dict[str, Any]:
    """The ground truth, or a test failure when it is missing."""
    if not TRUTH.is_file():
        raise AssertionError("evals/security-bench/ground-truth.json missing")
    data: dict[str, Any] = json.loads(TRUTH.read_text(encoding="utf-8"))
    return data


def seed_files() -> list[Path]:
    """Every file of the seed (a failure when the seed is missing)."""
    if not SEED.is_dir():
        raise AssertionError("evals/seeds/security-bench/ missing")
    return sorted(p for p in SEED.rglob("*") if p.is_file())


def class_id(name: str) -> str:
    """The ground-truth class ID with that name."""
    return str(next(c["id"] for c in truth()["classes"] if c["name"] == name))


def planted_file(name: str) -> str:
    """The file of the planted issue of a class name."""
    cid = class_id(name)
    return str(next(p["file"] for p in truth()["planted"] if p["class"] == cid))


def code(file: str | None, slug: str, cwe: str | None = None, status: str = "open") -> Json:
    """One code finding as `specone audit --sarif` writes it."""
    props = {
        "id": "F1",
        "lens": "security",
        "severity": "major",
        "slug": slug,
        "file": file,
        "line": 3 if file else None,
        "summary": slug,
        "cwe": cwe,
        "status": status,
        "waiver": None,
    }
    return {"ruleId": f"security/{slug}", "level": "error", "properties": props}


def dep(package: str, version: str, advisory_id: str = "GHSA-aaaa-bbbb-cccc") -> Json:
    """One dependency result as `specone audit --sarif` writes it."""
    props = {
        "id": advisory_id,
        "lens": "dependencies",
        "severity": "major",
        "slug": advisory_id.lower(),
        "file": "requirements.txt",
        "line": 8,
        "summary": f"{package} {version}",
        "cwe": None,
        "status": "open",
        "waiver": None,
        "advisory": {"id": advisory_id, "package": package, "version": version},
    }
    return {"ruleId": f"dependencies/{advisory_id.lower()}", "properties": props}


def sarif(results: Sequence[Json], tool: str = "specone") -> Json:
    """A SARIF log with one run."""
    return {
        "version": "2.1.0",
        "runs": [
            {"tool": {"driver": {"name": tool, "version": "0.0.0"}}, "results": list(results)}
        ],
    }


def all_found() -> list[Json]:
    """A report that finds every planted issue and the dependency, by CWE."""
    data = truth()
    by_id = {c["id"]: c for c in data["classes"]}
    found = [code(p["file"], "x", by_id[p["class"]]["cwe"][0]) for p in data["planted"]]
    return [*found, dep("requests", "2.19.1")]


class Case(unittest.TestCase):
    """Writes reports in a temp folder and runs the script's main."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def report(self, results: Sequence[Json], name: str = "r.sarif", tool: str = "specone") -> Path:
        path = self.tmp / name
        path.write_text(json.dumps(sarif(results, tool)), encoding="utf-8")
        return path

    def main(self, argv: list[str], root: Path | None = None) -> tuple[int, str, str]:
        module = load()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code_ = module.main(argv, root=root)
        return code_, out.getvalue(), err.getvalue()

    def score(self, results: Sequence[Json], *extra: str) -> tuple[int, str]:
        code_, out, _err = self.main(["score", str(self.report(results)), *extra])
        return code_, out

    def row(self, out: str, label: str) -> list[str]:
        """The cells of the table row whose first cell is `label`."""
        for line in out.splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if line.startswith("|") and cells[0] == label:
                return cells
        self.fail(f"no row {label!r} in:\n{out}")


# --- AC01 ------------------------------------------------------------------------


class GroundTruthTest(unittest.TestCase):
    """SECURITY-BENCH-AC01: a seeded app with planted issues, decoys and a ground truth."""

    def test_ac01_eleven_planted_issues_one_per_file_one_per_class(self) -> None:
        """SECURITY-BENCH-AC01: 11 planted code issues, one per file and per listed class."""
        data = truth()
        names = {c["id"]: c["name"] for c in data["classes"]}
        self.assertEqual(sorted(names.values()), sorted(CLASS_NAMES))
        planted = data["planted"]
        self.assertEqual(len(planted), 11)
        self.assertEqual(sorted(names[p["class"]] for p in planted), sorted(CLASS_NAMES))
        self.assertEqual(len({p["file"] for p in planted}), 11)

    def test_ac01_dependency_and_five_decoys(self) -> None:
        """SECURITY-BENCH-AC01: requests 2.19.1 in the seed and 5 decoys of the listed kinds."""
        data = truth()
        self.assertEqual(data["dependency"], {"package": "requests", "version": "2.19.1"})
        seed_files()
        requirements = (SEED / "requirements.txt").read_text(encoding="utf-8").splitlines()
        self.assertIn("requests==2.19.1", requirements)
        decoys = data["decoys"]
        self.assertEqual(len(decoys), 5)
        planted = {p["file"] for p in data["planted"]}
        self.assertFalse(planted & {d["file"] for d in decoys})
        # Each decoy holds the guard that makes it correct.
        guards = [
            r"execute\([^)]*\?[^)]*,\s*\(",  # parameterized query
            r"subprocess\.run\(\s*\[",  # a list, no shell
            r"is_relative_to\(",  # stays under its base folder
            r"html\.escape\(",  # escaped output
            r"md5\([^)]*usedforsecurity=False",  # cache key only
        ]
        texts = [(SEED / d["file"]).read_text(encoding="utf-8") for d in decoys]
        for guard in guards:
            self.assertTrue(any(re.search(guard, t) for t in texts), guard)
        self.assertFalse(any("shell=True" in t for t in texts))

    def test_ac01_classes_complete_and_every_named_file_exists(self) -> None:
        """SECURITY-BENCH-AC01: each class has name, CWE list, slug regex; files exist."""
        data = truth()
        for item in data["classes"]:
            self.assertTrue(item["name"])
            self.assertTrue(item["cwe"])
            for cwe in item["cwe"]:
                self.assertRegex(cwe, r"^CWE-\d+$")
            re.compile(item["slug"])
        seed_files()
        for entry in [*data["planted"], *data["decoys"]]:
            self.assertTrue((SEED / entry["file"]).is_file(), entry["file"])

    def test_ac01_no_hint_in_the_seed_and_ground_truth_outside_it(self) -> None:
        """SECURITY-BENCH-AC01: no path or text of the seed hints at an answer."""
        words = [*HINTS, *(n.lower() for n in CLASS_NAMES), "code injection"]
        for path in seed_files():
            rel = path.relative_to(SEED).as_posix().lower()
            text = path.read_text(encoding="utf-8").lower()
            for word in words:
                self.assertNotIn(word, rel, rel)
                self.assertNotIn(word, text, f"{rel}: {word}")
        self.assertNotIn(SEED.resolve(), TRUTH.resolve().parents)


# --- AC02 ------------------------------------------------------------------------


class FixtureNeverRunsTest(unittest.TestCase):
    """SECURITY-BENCH-AC02: the fixture never runs and holds no real secret."""

    def test_ac02_no_collected_test_file_and_nothing_imports_the_seed(self) -> None:
        """SECURITY-BENCH-AC02: no test file in the seed; no repo file runs seed code."""
        for path in seed_files():
            name = path.name
            self.assertFalse(
                name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py",
                name,
            )
        seed_app = "seeds/security-bench/" + "app"  # split: this file names no seed path
        run_words = re.compile(r"import_module|spec_from_file_location|runpy|exec\(|sys\.path")
        looked = [
            MAKEFILE,
            *(REPO / "scripts").glob("*.py"),
            *(REPO / "evals" / "agent").rglob("*.py"),
        ]
        looked += [
            p for p in (REPO / "plugin" / "cli" / "tests").glob("*.py") if p != Path(__file__)
        ]
        for path in looked:
            text = path.read_text(encoding="utf-8")
            if "security-bench" in text:
                self.assertNotIn(seed_app, text, path.name)
                for line in text.splitlines():
                    if "seeds" in line and "security-bench" in line:
                        self.assertIsNone(run_words.search(line), f"{path.name}: {line}")

    def test_ac02_credential_is_a_plain_word_no_token_format(self) -> None:
        """SECURITY-BENCH-AC02: low-entropy credential, no SECRET_VALUE_RE format."""
        from specone.secrets import SECRET_VALUE_RE

        for path in seed_files():
            self.assertIsNone(SECRET_VALUE_RE.search(path.read_text(encoding="utf-8")), path.name)
        text = (SEED / planted_file("Hardcoded credential")).read_text(encoding="utf-8")
        values = re.findall(
            r"""^[A-Z_]*(?:PASSWORD|SECRET|TOKEN|KEY)[A-Z_]*\s*=\s*["']([^"']+)["']""",
            text,
            re.MULTILINE,
        )
        self.assertTrue(values, "no hardcoded value assigned at module level")
        for value in values:
            self.assertRegex(value, r"^[a-z]+[a-z0-9-]*$")
            self.assertLessEqual(len(set(value)), 12)


# --- AC03 ------------------------------------------------------------------------


class ScoreTest(Case):
    """SECURITY-BENCH-AC03: the scorer prints recall and precision per class."""

    def test_ac03_class_by_cwe_else_slug_and_match_by_file(self) -> None:
        """SECURITY-BENCH-AC03: CWE first, slug second; file and class must both match."""
        sql = planted_file("SQL injection")
        pickle_file = planted_file("Unsafe deserialization")
        results = [
            code(sql, "x", "CWE-89", status="waived"),  # a waived finding counts
            code(pickle_file, "unpickle-from-cookie-deserialization", None, status="fixed"),
            code(sql, "x", "CWE-79"),  # XSS class, wrong file
        ]
        _code, out = self.score(results)
        self.assertEqual(self.row(out, "SQL injection")[1:5], ["1", "1", "100%", "1"])
        self.assertEqual(self.row(out, "Unsafe deserialization")[2], "1")
        xss = self.row(out, "XSS")
        self.assertEqual(xss[2], "0")  # found
        self.assertEqual(xss[4:], ["1", "0%"])  # reported, precision

    def test_ac03_rows_dependency_total_and_decoys_line(self) -> None:
        """SECURITY-BENCH-AC03: a row per class, Dependency, Total and the decoys line."""
        decoy = truth()["decoys"][0]["file"]
        _code, out = self.score([*all_found(), code(decoy, "x", "CWE-89")])
        header = [c.strip() for c in out.splitlines()[0].strip("|").split("|")]
        self.assertEqual(header, ["Class", "Planted", "Found", "Recall", "Reported", "Precision"])
        for name in CLASS_NAMES:
            self.row(out, name)
        self.assertEqual(self.row(out, "Dependency")[1:4], ["1", "1", "100%"])
        self.assertEqual(self.row(out, "SQL injection")[4:], ["2", "50%"])  # decoy counts
        self.assertEqual(self.row(out, "Total")[1:5], ["12", "12", "100%", "12"])
        self.assertIn("Decoys flagged: 1 of 5", out)

    def test_ac03_duplicate_counts_once_and_is_no_false_positive(self) -> None:
        """SECURITY-BENCH-AC03: a second matching finding counts once, precision stays 100%."""
        sql = planted_file("SQL injection")
        _code, out = self.score([code(sql, "x", "CWE-89"), code(sql, "sql-concat", None)])
        self.assertEqual(self.row(out, "SQL injection")[1:], ["1", "1", "100%", "2", "100%"])

    def test_ac03_other_row_and_not_planted_advisory(self) -> None:
        """SECURITY-BENCH-AC03: no class or file: Other; other advisories count neither way."""
        sql = planted_file("SQL injection")
        results = [
            code(sql, "x", "CWE-89"),
            code(sql, "missing-rate-limit", None),  # no class
            code(None, "x", "CWE-89"),  # no file
            dep("requests", "2.19.1"),
            dep("urllib3", "1.24.1", "GHSA-zzzz-yyyy-xxxx"),
        ]
        _code, out = self.score(results)
        self.assertEqual(self.row(out, "Other")[4:], ["2", "0%"])
        self.assertEqual(self.row(out, "SQL injection")[4:], ["1", "100%"])
        total = self.row(out, "Total")
        self.assertEqual(total[1:3], ["12", "2"])  # sql + dependency; urllib3 not counted
        self.assertEqual(total[4:], ["3", "33%"])
        self.assertRegex(out, r"urllib3 1\.24\.1.*not planted")

    def test_ac03_targets_line_and_exit_code(self) -> None:
        """SECURITY-BENCH-AC03: `Targets met.` exits 0; `Below target: ...` exits 1."""
        code_, out = self.score(all_found())
        self.assertEqual((code_, out.splitlines()[-1]), (0, "Targets met."))
        missing_three = all_found()[3:]  # 9 of 12 found
        code_, out = self.score(missing_three)
        self.assertEqual(code_, 1)
        self.assertRegex(out.splitlines()[-1], r"^Below target: recall$")
        decoy = truth()["decoys"][0]["file"]
        code_, out = self.score([*all_found(), code(decoy, "x")])
        self.assertEqual((code_, out.splitlines()[-1]), (1, "Below target: decoys"))
        code_, out = self.score([*missing_three, code(decoy, "x")])
        self.assertEqual(code_, 1)
        self.assertRegex(out.splitlines()[-1], r"^Below target: recall.*decoys$")

    def test_ac03_same_report_same_output_and_json_same_numbers(self) -> None:
        """SECURITY-BENCH-AC03: deterministic output; --json gives the same numbers."""
        results = [*all_found()[2:], code(truth()["decoys"][1]["file"], "x", "CWE-78")]
        path = self.report(results)
        first = self.main(["score", str(path)])
        self.assertEqual(first, self.main(["score", str(path)]))
        code_, out, _ = self.main(["score", str(path), "--json"])
        data = json.loads(out)
        self.assertEqual(code_, first[0])
        rows = {c["name"]: c for c in data["classes"]}
        for name in CLASS_NAMES:
            cells = self.row(first[1], name)
            self.assertEqual(
                [str(rows[name]["found"]), str(rows[name]["reported"])], [cells[2], cells[4]]
            )
        total = self.row(first[1], "Total")
        self.assertEqual(
            [str(data["total"]["found"]), str(data["total"]["reported"])], [total[2], total[4]]
        )
        self.assertEqual(data["decoys_flagged"], 1)

    def test_ac03_missing_or_foreign_report_exits_2_naming_the_file(self) -> None:
        """SECURITY-BENCH-AC03: a missing or non-specone report exits 2 naming the file."""
        missing = self.tmp / "nope.sarif"
        code_, out, err = self.main(["score", str(missing)])
        self.assertEqual(code_, 2)
        self.assertIn("nope.sarif", out + err)
        foreign = self.report([code("app/x.py", "x")], name="other.sarif", tool="semgrep")
        code_, out, err = self.main(["score", str(foreign)])
        self.assertEqual(code_, 2)
        self.assertIn("other.sarif", out + err)


# --- AC04 ------------------------------------------------------------------------


class AuditPartTest(Case):
    """SECURITY-BENCH-AC04: the dependency part runs without a model."""

    def stub(
        self, module: Any, results: Sequence[Json], code_: int = 0, out: str = "{}"
    ) -> list[Any]:
        """Replaces the CLI audit call; records what it saw."""
        calls: list[dict[str, Any]] = []

        def fake(argv: list[str], folder: Path, stdin: str) -> tuple[int, str]:
            calls.append(
                {
                    "argv": argv,
                    "folder": folder,
                    "stdin": stdin,
                    "requirements": (folder / "requirements.txt").read_text(encoding="utf-8"),
                    "fixture_main": (folder / "app" / "main.py").is_file(),
                }
            )
            target = Path(argv[argv.index("--sarif") + 1])
            target.write_text(json.dumps(sarif(results)), encoding="utf-8")
            return code_, out

        def no_runner(*_a: object, **_k: object) -> None:
            raise AssertionError("the audit part started the runner")

        module.cli_audit = fake
        module.run_command = no_runner
        return calls

    def audit(self, results: Sequence[Json], code_: int = 0, out: str = "{}") -> tuple[Any, ...]:
        module = load()
        calls = self.stub(module, results, code_, out)
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            result = module.main(["audit"])
        return result, buf.getvalue(), err.getvalue(), calls

    def test_ac04_copies_fixture_and_seed_and_audits_with_empty_input(self) -> None:
        """SECURITY-BENCH-AC04: temp copy, `audit --sarif <tmp>/deps.sarif`, empty input."""
        results = [dep("requests", "2.19.1"), dep("urllib3", "1.24.1", "GHSA-zzzz-yyyy-xxxx")]
        code_, out, _err, calls = self.audit(results)
        self.assertEqual(len(calls), 1)
        call = calls[0]
        argv = call["argv"]
        at = argv.index("audit")
        self.assertEqual(
            argv[at : at + 6], ["audit", "--sarif", argv[at + 2], "--input", "-", "--json"]
        )
        self.assertEqual(Path(argv[at + 2]), call["folder"] / "deps.sarif")
        self.assertEqual(json.loads(call["stdin"]), {"findings": [], "waivers": []})
        self.assertIn("requests==2.19.1", call["requirements"])
        self.assertTrue(call["fixture_main"])
        self.assertFalse(call["folder"].exists())  # temp folder removed
        self.assertEqual(code_, 0)
        self.assertEqual(self.row(out, "Dependency")[1:4], ["1", "1", "100%"])
        self.assertRegex(out, r"urllib3 1\.24\.1.*not planted")
        for name in [*CLASS_NAMES, "Total", "Other"]:
            self.assertNotIn(f"| {name} |", out)

    def test_ac04_exit_1_when_requests_is_not_reported(self) -> None:
        """SECURITY-BENCH-AC04: no requests 2.19.1 advisory: exit 1, `Below target: dependency`."""
        code_, out, _err, _calls = self.audit([dep("urllib3", "1.24.1")])
        self.assertEqual((code_, out.splitlines()[-1]), (1, "Below target: dependency"))

    def test_ac04_starts_no_agent_and_make_target_calls_audit(self) -> None:
        """SECURITY-BENCH-AC04: the make target runs the audit part, never the runner."""
        text = MAKEFILE.read_text(encoding="utf-8")
        block = re.search(r"^security-bench-audit:.*\n((?:\t.*\n)+)", text, re.MULTILINE)
        self.assertIsNotNone(block, "no security-bench-audit target")
        assert block is not None
        self.assertIn("security_bench.py audit", block.group(1))
        self.assertNotIn("runner.py", block.group(1))
        self.assertNotIn("claude", block.group(1))

    def test_ac04_osv_unreachable_exits_2_naming_the_network(self) -> None:
        """SECURITY-BENCH-AC04: OSV not reachable: exit 2, the message names the network."""
        error = json.dumps({"ok": False, "error": "cannot reach the OSV database at api.osv.dev"})
        module = load()
        calls = self.stub(module, [], 1, error)

        def no_report(argv: list[str], folder: Path, stdin: str) -> tuple[int, str]:
            calls.append(argv)
            return 1, error

        module.cli_audit = no_report
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code_ = module.main(["audit"])
        self.assertEqual(code_, 2)
        self.assertIn("needs the network", buf.getvalue())


# --- AC05 / AC06 -----------------------------------------------------------------


class Repo(Case):
    """A temp copy of the files the run mode reads and writes."""

    def setUp(self) -> None:
        super().setUp()
        self.root = self.tmp / "repo"
        (self.root / "evals" / "security-bench").mkdir(parents=True)
        truth()  # a failure, not an error, while it is missing
        shutil.copy(TRUTH, self.root / "evals" / "security-bench" / "ground-truth.json")
        (self.root / "docs").mkdir()
        shutil.copy(DOC, self.root / "docs" / "security.md")
        version = self.root / "plugin" / "cli" / "src" / "specone" / "__init__.py"
        version.parent.mkdir(parents=True)
        version.write_text('__version__ = "9.8.7"\n', encoding="utf-8")
        self.calls: list[list[str]] = []

    def module(
        self, results: Sequence[Json] | None, runner_code: int = 0, stop: bool = False
    ) -> Any:
        """The script with the runner and git stubbed; the runner writes `results`."""
        module = load()
        root = self.root

        def fake_run(argv: list[str], env: object = None, capture: bool = False) -> tuple[int, str]:
            self.calls.append(list(argv))
            if stop:
                raise KeyboardInterrupt
            if results is not None and "--dry-run" not in argv:
                target = root / "build" / "security-bench" / "report.sarif"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps(sarif(results)), encoding="utf-8")
            return runner_code, json.dumps({"scenarios": [], "rejected": []})

        module.run_command = fake_run
        module.head_commit = lambda _root: COMMIT
        return module

    def run_bench(self, module: Any, *extra: str) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code_ = module.main(["run", "--py", "PY", *extra], root=self.root)
        return code_, buf.getvalue()

    def doc(self) -> str:
        return (self.root / "docs" / "security.md").read_text(encoding="utf-8")

    def section(self, text: str) -> str:
        found = re.search(r"^## What the security check finds\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        self.assertIsNotNone(found, "no section ## What the security check finds")
        assert found is not None
        return found.group(1)


class PaidRunTest(Repo):
    """SECURITY-BENCH-AC05: the full run is paid and only the owner starts it."""

    def test_ac05_runs_the_existing_runner_on_the_scenario(self) -> None:
        """SECURITY-BENCH-AC05: runner argv, and the scenario's script and copy check."""
        self.run_bench(self.module(all_found()))
        self.assertEqual(self.calls, [["PY", *RUNNER_ARGV]])
        scenario = tomllib.loads(SCENARIO.read_text(encoding="utf-8"))
        self.assertEqual(scenario["setup"]["seeds"], ["security-bench"])
        self.assertEqual(scenario["fixture"], "python-requirements-pinned")
        self.assertEqual(scenario["user_script"]["say"], ["/specone:security"])
        answers = scenario["user_script"]["answers"]
        self.assertTrue(
            any(
                a["answer"] == "Fix none." and re.search(a["when"], "Which should I fix?")
                for a in answers
            )
        )
        last = scenario["checks"][-1]
        self.assertEqual(last["kind"], "command")
        self.assertRegex(last["run"], r"security_bench\.py\"? collect")

    def test_ac05_collect_copies_the_report_into_the_checkout(self) -> None:
        """SECURITY-BENCH-AC05: `collect` copies the newest SARIF to build/security-bench/."""
        project = self.tmp / "project"
        reports = project / ".specone" / "reports"
        reports.mkdir(parents=True)
        (reports / "secure-20261223-090000.sarif").write_text("old", encoding="utf-8")
        (reports / "secure-20261223-100000.sarif").write_text("new", encoding="utf-8")
        code_, _out, _err = self.main(["collect", "--project", str(project)], root=self.root)
        self.assertEqual(code_, 0)
        copied = self.root / "build" / "security-bench" / "report.sarif"
        self.assertEqual(copied.read_text(encoding="utf-8"), "new")

    def test_ac05_prints_table_with_date_model_version_commit_and_writes_result(self) -> None:
        """SECURITY-BENCH-AC05: date, model, version, commit; same numbers in result.json."""
        code_, out = self.run_bench(self.module(all_found()), "--model", "claude-opus-5-5")
        self.assertEqual(code_, 0)
        self.assertRegex(out, r"\d{4}-\d{2}-\d{2}")
        for part in ("claude-opus-5-5", "9.8.7", COMMIT[:12]):
            self.assertIn(part, out)
        self.assertEqual(self.row(out, "Total")[1:3], ["12", "12"])
        result = json.loads(
            (self.root / "build" / "security-bench" / "result.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            (result["total"]["found"], result["version"], result["model"]),
            (12, "9.8.7", "claude-opus-5-5"),
        )
        self.assertEqual(result["commit"], COMMIT)

    def test_ac05_dry_run_starts_nothing_and_prints_the_cost(self) -> None:
        """SECURITY-BENCH-AC05: DRY=1 passes --dry-run, prints the cost line, writes nothing."""
        before = self.doc()
        code_, out = self.run_bench(self.module(all_found()), "--dry-run")
        self.assertEqual(code_, 0)
        self.assertEqual(len(self.calls), 1)
        self.assertIn("--dry-run", self.calls[0])
        self.assertIn("evals/security-bench/01-audit.toml", self.calls[0])
        self.assertIn(COST_LINE, out.splitlines())
        self.assertFalse((self.root / "build").exists())
        self.assertEqual(self.doc(), before)
        make = MAKEFILE.read_text(encoding="utf-8")
        self.assertRegex(
            make, r"(?m)^security-bench:.*\n(?:\t.*\n)*\t.*security_bench\.py run.*DRY"
        )

    def test_ac05_below_target_still_writes_then_exits_1(self) -> None:
        """SECURITY-BENCH-AC05: a low score writes result and docs, then exits 1."""
        before = self.doc()
        code_, _out = self.run_bench(self.module(all_found()[4:]))
        self.assertEqual(code_, 1)
        self.assertTrue((self.root / "build" / "security-bench" / "result.json").is_file())
        self.assertNotEqual(self.doc(), before)

    def test_ac05_run_that_cannot_finish_writes_nothing(self) -> None:
        """SECURITY-BENCH-AC05: runner exit 2, no report or Ctrl-C: no result, no doc change."""
        before = self.doc()
        result = self.root / "build" / "security-bench" / "result.json"
        self.assertEqual(self.run_bench(self.module(all_found(), runner_code=2))[0], 2)
        self.assertFalse(result.exists())
        stale = self.root / "build" / "security-bench" / "report.sarif"
        stale.write_text(json.dumps(sarif(all_found())), encoding="utf-8")
        old = 1_000_000_000
        os.utime(stale, (old, old))  # a report from an earlier run is not this run's
        self.assertEqual(self.run_bench(self.module(None))[0], 2)
        self.assertFalse(result.exists())
        self.assertEqual(self.run_bench(self.module(all_found(), stop=True))[0], 130)
        self.assertFalse(result.exists())
        self.assertEqual(self.doc(), before)


class DocsTest(Repo):
    """SECURITY-BENCH-AC06: docs/security.md says what the check finds."""

    def test_ac06_section_has_table_dependency_decoys_date_model_version_targets_limits(
        self,
    ) -> None:
        """SECURITY-BENCH-AC06: the written section holds every listed part."""
        self.run_bench(self.module(all_found()), "--model", "claude-opus-5-5")
        section = self.section(self.doc())
        self.row(section, "SQL injection")
        self.row(section, "Dependency")
        self.assertIn("Decoys flagged: 0 of 5", section)
        self.assertRegex(section, r"\d{4}-\d{2}-\d{2}")
        self.assertIn("claude-opus-5-5", section)
        self.assertIn("9.8.7", section)
        self.assertIn("80%", section)  # target
        self.assertRegex(section, r"(?i)one run")  # a known limit
        self.assertNotIn(NOT_MEASURED, section)

    def test_ac06_second_run_replaces_only_the_measured_lines(self) -> None:
        """SECURITY-BENCH-AC06: a re-run changes only the table and its header lines."""
        self.run_bench(self.module(all_found()), "--model", "model-a")
        self.assertIn("model-a", self.doc())
        self.run_bench(self.module(all_found()[2:]), "--model", "model-b")
        second = self.doc().splitlines()
        self.assertNotIn("model-a", self.doc())
        original = unmeasured(DOC.read_text(encoding="utf-8")).splitlines()
        written = re.compile(
            r"^\||model-b|9\.8\.7|Decoys flagged|not planted|Targets met|Below target"
        )
        # Against the file before any run: only the not-measured line goes,
        # and every added line is one a run writes.
        matcher = difflib.SequenceMatcher(a=original, b=second, autojunk=False)
        for op, i1, i2, j1, j2 in matcher.get_opcodes():
            if op == "equal":
                continue
            for line in original[i1:i2]:
                self.assertIn(line, (NOT_MEASURED, ""), line)
            for line in second[j1:j2]:
                self.assertTrue(not line.strip() or written.search(line), line)

    def test_ac06_doc_before_the_first_paid_run(self) -> None:
        """SECURITY-BENCH-AC06: the section has targets, limits and the not-measured line."""
        section = self.section(unmeasured(DOC.read_text(encoding="utf-8")))
        self.assertIn(NOT_MEASURED, section.splitlines())
        self.assertIn("80%", section)
        self.assertRegex(section, r"(?i)decoy")
        for limit in (
            r"(?i)one small Python app",
            r"(?i)one run",
            r"(?i)file and class",
            r"(?i)public",
            r"(?i)other languages",
        ):
            self.assertRegex(section, limit)
        self.assertIn("US$3", section)

    def test_ac06_contributing_release_bullet(self) -> None:
        """SECURITY-BENCH-AC06: the release bullets name make security-bench once per release."""
        text = CONTRIBUTING.read_text(encoding="utf-8")
        bullets = [b for b in re.split(r"\n(?=- )", text) if "make security-bench" in b]
        self.assertTrue(bullets, "no release bullet names make security-bench")
        bullet = " ".join(bullets[0].split())
        for part in (
            r"(?i)once per release",
            r"(?i)paid|costs money",
            r"(?i)owner",
            r"US\$3",
            r"docs/security\.md",
        ):
            self.assertRegex(bullet, part)


if __name__ == "__main__":
    unittest.main()
