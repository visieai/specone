"""One paid eval run per release on the built dist (spec: RELEASE-EVAL).

AC01: `make release-eval` builds the dist and runs the six release scenarios on it
(the sixth, the Go scenario, since GO-FIXTURE-AC05).
AC02: the result table ends the version's CHANGELOG section; a re-run replaces it.
AC03: a scenario that passed before and fails now is a regression (exit 1).
AC04: a run that cannot finish leaves CHANGELOG.md unchanged (exit 2, or 130).
AC05: `make release-check` reads the table as a sixth part.
AC06: the release rules in CONTRIBUTING.md name the eval run.

No test starts a model: the dist build and the runner are stubbed, and the
runner's own options are tested with a fake agent.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import tomllib
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from tests.git_support import git

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "release_eval.py"
CHECK_SCRIPT = REPO / "scripts" / "release_check.py"
RUNNER_PATH = REPO / "evals" / "agent" / "runner.py"
CONTRIBUTING = REPO / "CONTRIBUTING.md"
SCENARIOS = [
    "evals/init/01-confirm-stack.toml",
    "evals/spec/05-valid-draft.toml",
    "evals/spec-review/01-po-review.toml",
    "evals/fix/01-new-owning-spec.toml",
    "evals/secure/01-no-spec-needed.toml",
    "evals/build/13-go-quick-lane.toml",
]
GO_SCENARIO = REPO / "evals" / "build" / "13-go-quick-lane.toml"
LABELS = [
    "init/01-confirm-stack",
    "spec/05-valid-draft",
    "spec-review/01-po-review",
    "fix/01-new-owning-spec",
    "secure/01-no-spec-needed",
    "build/13-go-quick-lane",
]
GO_LABEL = "build/13-go-quick-lane"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
HEADER = "| Scenario | Result | Agent calls | Previous result | Previous calls |"


def load(path: Path, name: str) -> Any:
    """Imports a script from its file, failing (not erroring) when it is missing.

    Typed `Any` so tests can patch the module's functions (run, head_commit, GIT).
    """
    if not path.is_file():
        raise AssertionError(f"{path.name} missing")
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def table(rows: Sequence[tuple[str, ...]], commit: str = "aaaaaaaaaaaa") -> str:
    """An `### Evals` subsection with the given (scenario, result, calls) rows."""
    body = [
        "### Evals",
        "",
        f"Built dist from {commit}, 1 run per scenario, model main.",
        "",
        HEADER,
        "|---|---|---|---|---|",
    ]
    body += [f"| {row[0]} | {row[1]} | {row[2]} | - | - |" for row in rows]
    return "\n".join(body) + "\n"


def changelog(current: str = "", older: str = "", older2: str = "") -> str:
    """A CHANGELOG with 0.3.0 (current), 0.2.0 and 0.1.0 sections."""
    return (
        "# Changelog\n\n## [Unreleased]\n\n"
        f"## [0.3.0] - 2026-12-23\n\n### Added\n\n- new thing\n\n{current}\n"
        f"## [0.2.0] - 2026-12-10\n\n### Added\n\n- older thing\n\n{older}\n"
        f"## [0.1.0] - 2026-12-01\n\n### Added\n\n- first\n\n{older2}"
    )


def section(text: str, version: str) -> list[str]:
    """The lines of one version section, heading excluded."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"## [{version}]"))
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return lines[start + 1 : end]


def rows(text: str, version: str) -> dict[str, list[str]]:
    """The Evals table rows of a section: scenario -> its cells."""
    found: dict[str, list[str]] = {}
    for line in section(text, version):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and cells[0] not in ("Scenario",) and not cells[0].startswith("-"):
            found[cells[0]] = cells
    return found


def outcome(
    passed: bool, calls: int = 3, skipped: list[str] | None = None, runs: int = 1
) -> dict[str, Any]:
    """One scenario of the runner's JSON for one run (`runs=0`: the runner skipped it)."""
    return {
        "name": "x",
        "runs": runs,
        "passed": 1 if passed else 0,
        "pass_rate": 1.0 if passed else 0.0,
        "accepted": passed,
        "failed_checks": {} if passed else {"1:transcript": 1},
        "skipped": skipped or [],
        "agent_calls": calls,
    }


class Project:
    """A temp release checkout with a version file and a CHANGELOG."""

    def __init__(self, test: unittest.TestCase, text: str, version: str = "0.3.0") -> None:
        self.root = Path(tempfile.mkdtemp(prefix="re-test-"))
        test.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        init = self.root / "plugin" / "cli" / "src" / "specone" / "__init__.py"
        init.parent.mkdir(parents=True)
        init.write_text(f'"""specone."""\n\n__version__ = "{version}"\n', encoding="utf-8")
        self.changelog = self.root / "CHANGELOG.md"
        self.changelog.write_text(text, encoding="utf-8")

    def text(self) -> str:
        return self.changelog.read_text(encoding="utf-8")


class Eval:
    """Runs `release_eval.main` in-process with a stubbed build and runner."""

    def __init__(self, test: unittest.TestCase) -> None:
        self.test = test
        self.module = load(SCRIPT, "release_eval_under_test")
        self.calls: list[list[str]] = []

    def main(
        self,
        project: Project,
        results: list[dict[str, Any]] | None = None,
        build: int = 0,
        runner: int | None = None,
        stop: bool = False,
        argv: list[str] | None = None,
    ) -> tuple[int, str, str]:
        results = results if results is not None else [outcome(True) for _ in SCENARIOS]

        def fake_run(command: list[str], env: Any = None, capture: bool = False) -> Any:
            self.calls.append(list(command))
            if "scripts/dist.py" in command:
                return build, ""
            if stop:
                raise KeyboardInterrupt
            report = {"scenarios": results, "rejected": []}
            code = (
                runner if runner is not None else (0 if all(r["accepted"] for r in results) else 1)
            )
            return code, json.dumps(report)

        self.module.run = fake_run
        self.module.head_commit = lambda root: COMMIT
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.module.main(argv if argv is not None else ["--py", "P"], root=project.root)
        return code, out.getvalue(), err.getvalue()


def every(*results: str) -> list[tuple[str, ...]]:
    """Rows for the release scenarios with the given results, in order."""
    return [(label, result, "4") for label, result in zip(LABELS, results, strict=True)]


class OneTargetAC01(unittest.TestCase):
    """RELEASE-EVAL-AC01: one target runs the release scenarios on the built dist."""

    def test_RELEASE_EVAL_AC01_builds_then_runs_six_scenarios_in_order(self) -> None:
        run = Eval(self)
        project = Project(self, changelog())
        code, _out, err = run.main(project)
        self.assertEqual(code, 0, err)
        self.assertEqual(run.calls[0], ["P", "scripts/dist.py", "build", "--repo", "."])
        self.assertEqual(
            run.calls[1],
            [
                "P",
                "evals/agent/runner.py",
                "--runs",
                "1",
                "--model-main",
                "--json",
                "--plugin-dir",
                "build/dist/plugin",
                *SCENARIOS,
            ],
        )
        for path in SCENARIOS:
            self.assertTrue((REPO / path).is_file(), path)

    @unittest.skipUnless(shutil.which("make"), "make not installed")
    def test_RELEASE_EVAL_AC01_make_target_runs_the_script(self) -> None:
        proc = subprocess.run(
            ["make", "-n", "release-eval", "PY=/the/py"],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        call = [line for line in proc.stdout.splitlines() if "scripts/release_eval.py" in line]
        self.assertEqual(len(call), 1, proc.stdout)
        self.assertTrue(call[0].lstrip().startswith("/the/py "), call[0])


class RunnerOptionsAC01(unittest.TestCase):
    """RELEASE-EVAL-AC01: the runner's --plugin-dir and agent_calls."""

    def setUp(self) -> None:
        self.runner = load(RUNNER_PATH, "agent_runner_release_eval")
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def scenario(self, runs: int = 1) -> Path:
        path = self.tmp / "01-demo.toml"
        body = f"""
            name = "01-demo"
            fixture = "empty"
            runs = {runs}
            [user_script]
            say = ["/specone:help"]
            [[user_script.answers]]
            when = '(?i)which name\\?'
            answer = "Use DEMO."
            [[checks]]
            kind = "transcript"
            match = 'Done'
            """
        path.write_text(textwrap.dedent(body), encoding="utf-8")
        return path

    def main(self, args: list[str], agent: Any = None) -> tuple[int, dict[str, Any]]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = self.runner.main([*args, "--json"], agent=agent)
        return code, json.loads(out.getvalue())

    def test_RELEASE_EVAL_AC01_plugin_dir_in_dry_run_else_source_plugin(self) -> None:
        dist = self.tmp / "dist-plugin"
        dist.mkdir()
        path = str(self.scenario())
        _code, plan = self.main([path, "--dry-run", "--plugin-dir", str(dist)])
        command = plan["command"]
        self.assertEqual(command[command.index("--plugin-dir") + 1], str(dist.resolve()))
        _code, plan = self.main([path, "--dry-run"])
        command = plan["command"]
        self.assertEqual(command[command.index("--plugin-dir") + 1], str(self.runner.PLUGIN))

    @unittest.skipIf(os.name == "nt", "a POSIX script as the agent program")
    def test_RELEASE_EVAL_AC01_plugin_dir_in_every_agent_call(self) -> None:
        dist = self.tmp / "dist-plugin"
        dist.mkdir()
        record = self.tmp / "argv.jsonl"
        fake = self.tmp / "fake-claude"
        result = json.dumps({"type": "result", "result": "Done.", "session_id": "s1"})
        fake.write_text(
            f"#!{sys.executable}\nimport json, sys\n"
            f"open({str(record)!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
            f"print({result!r})\n",
            encoding="utf-8",
        )
        fake.chmod(0o755)
        code, _report = self.main(
            [str(self.scenario(runs=2)), "--agent-cmd", str(fake), "--plugin-dir", str(dist)]
        )
        self.assertEqual(code, 0)
        calls = [json.loads(line) for line in record.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(calls), 2)
        for argv in calls:
            self.assertEqual(argv[argv.index("--plugin-dir") + 1], str(dist.resolve()))
            self.assertNotIn(str(self.runner.PLUGIN), argv)

    def test_RELEASE_EVAL_AC01_agent_calls_counts_every_turn_of_every_run(self) -> None:
        replies: list[str] = []

        def agent(message: str, session: str | None, cwd: Path) -> Any:
            text = "Which name? Suggested: DEMO" if message == "/specone:help" else "Done."
            replies.append(text)
            return "s1", text, []

        code, report = self.main([str(self.scenario(runs=2))], agent)
        self.assertEqual(code, 0, report)
        self.assertEqual(report["scenarios"][0]["agent_calls"], 4)
        self.assertEqual(len(replies), 4)

    def test_RELEASE_EVAL_AC01_agent_calls_keeps_turns_of_a_run_that_errors(self) -> None:
        # Review F1: a runner_error run still counts the calls it made before the error.
        def agent(message: str, session: str | None, cwd: Path) -> Any:
            if message != "/specone:help":
                raise RuntimeError("agent broke")
            return "s1", "Which name? Suggested: DEMO", []

        _code, report = self.main([str(self.scenario())], agent)
        row = report["scenarios"][0]
        self.assertEqual(row["failed_checks"], {"runner_error": 1})
        self.assertEqual(row["agent_calls"], 1)


class TableAC02(unittest.TestCase):
    """RELEASE-EVAL-AC02: the result table goes into the release notes."""

    def test_RELEASE_EVAL_AC02_section_ends_with_evals_line_and_table(self) -> None:
        run = Eval(self)
        project = Project(self, changelog())
        results = [outcome(True, calls=i + 2) for i in range(len(SCENARIOS))]
        results[2] = outcome(False, calls=9)
        code, _out, err = run.main(project, results)
        self.assertEqual(code, 0, err)
        lines = [line for line in section(project.text(), "0.3.0") if line.strip()]
        start = lines.index("### Evals")
        self.assertEqual(
            lines[start + 1], f"Built dist from {COMMIT[:12]}, 1 run per scenario, model main."
        )
        self.assertEqual(re.sub(r"\s+", " ", lines[start + 2]), HEADER)
        body = lines[start + 4 :]
        self.assertEqual([c.split("|")[1].strip() for c in body], LABELS)
        got = rows(project.text(), "0.3.0")
        self.assertEqual(got["init/01-confirm-stack"][1:3], ["pass", "2"])
        self.assertEqual(got["spec-review/01-po-review"][1:3], ["FAIL", "9"])

    def test_RELEASE_EVAL_AC02_skipped_checks_count_neither_way(self) -> None:
        run = Eval(self)
        project = Project(self, changelog())
        results = [outcome(True, skipped=["check 3:subagent"]) for _ in SCENARIOS]
        code, _out, err = run.main(project, results)
        self.assertEqual(code, 0, err)
        self.assertEqual({r[1] for r in rows(project.text(), "0.3.0").values()}, {"pass"})

    def test_RELEASE_EVAL_AC02_rerun_replaces_table_other_lines_unchanged(self) -> None:
        run = Eval(self)
        original = changelog(older=table(every(*["pass"] * len(LABELS))))
        project = Project(self, original)
        self.assertEqual(run.main(project)[0], 0)
        fails = [outcome(False, calls=7) for _ in SCENARIOS]
        run.main(project, fails)
        text = project.text()
        self.assertEqual(section(text, "0.3.0").count("### Evals"), 1)
        self.assertEqual({r[1:3][1] for r in rows(text, "0.3.0").values()}, {"7"})
        current = section(text, "0.3.0")
        kept = current[: current.index("### Evals")]
        new_lines = text.splitlines()
        start = new_lines.index("## [0.3.0] - 2026-12-23")
        rebuilt = [*new_lines[: start + 1], *kept, *new_lines[start + 1 + len(current) :]]
        self.assertEqual(
            [line for line in rebuilt if line.strip()],
            [line for line in original.splitlines() if line.strip()],
        )


class RegressionAC03(unittest.TestCase):
    """RELEASE-EVAL-AC03: a scenario that passed before and fails now is a regression."""

    def test_RELEASE_EVAL_AC03_previous_from_nearest_older_table_else_dash(self) -> None:
        run = Eval(self)
        nearest = table(
            [(LABELS[0], "pass", "5"), (LABELS[1], "FAIL", "6"), (LABELS[2], "pass", "7")]
        )
        oldest = table([(label, "FAIL", "1") for label in LABELS])
        project = Project(self, changelog(older=nearest, older2=oldest))
        run.main(project)
        got = rows(project.text(), "0.3.0")
        self.assertEqual(got[LABELS[0]][3:5], ["pass", "5"])
        self.assertEqual(got[LABELS[1]][3:5], ["FAIL", "6"])
        self.assertEqual(got[LABELS[3]][3:5], ["-", "-"])
        bare = Project(self, changelog())
        run.main(bare)
        self.assertEqual({tuple(r[3:5]) for r in rows(bare.text(), "0.3.0").values()}, {("-", "-")})

    def test_RELEASE_EVAL_AC03_pass_then_fail_is_regression_exit_1(self) -> None:
        run = Eval(self)
        project = Project(self, changelog(older=table(every(*["pass"] * len(LABELS)))))
        results = [outcome(True) for _ in SCENARIOS]
        results[3] = outcome(False)
        code, _out, _err = run.main(project, results)
        self.assertEqual(code, 1)
        self.assertEqual(rows(project.text(), "0.3.0")[LABELS[3]][1], "FAIL (regression)")
        code, _out, _err = run.main(project)
        self.assertEqual(code, 0)

    def test_RELEASE_EVAL_AC03_failing_again_or_first_time_is_plain_fail(self) -> None:
        run = Eval(self)
        previous = [
            (LABELS[0], "FAIL", "1"),
            (LABELS[1], "FAIL (regression)", "1"),
            (LABELS[2], "FAIL (accepted: flaky model)", "1"),
        ]
        project = Project(self, changelog(older=table(previous)))
        results = [outcome(False) for _ in SCENARIOS]
        code, _out, _err = run.main(project, results)
        self.assertEqual(code, 0)
        self.assertEqual({r[1] for r in rows(project.text(), "0.3.0").values()}, {"FAIL"})

    def test_RELEASE_EVAL_AC03_unreadable_previous_table_warns_and_counts_as_none(self) -> None:
        run = Eval(self)
        broken = "### Evals\n\nBuilt dist from aaaaaaaaaaaa, 1 run per scenario, model main.\n\n"
        broken += "| Name | Outcome |\n|---|---|\n| init/01-confirm-stack | pass |\n"
        project = Project(self, changelog(older=broken))
        results = [outcome(False) for _ in SCENARIOS]
        code, out, err = run.main(project, results)
        self.assertEqual(code, 0)
        self.assertRegex(out + err, r"(?i)warning.*0\.2\.0")
        self.assertEqual(
            {tuple(r[3:5]) for r in rows(project.text(), "0.3.0").values()}, {("-", "-")}
        )
        empty = Project(
            self, changelog(older="### Evals\n\n" + HEADER + "\n|---|---|---|---|---|\n")
        )
        code, out, err = run.main(empty, results)
        self.assertRegex(out + err, r"(?i)warning.*0\.2\.0")


class NothingWrittenAC04(unittest.TestCase):
    """RELEASE-EVAL-AC04: a run that cannot finish writes nothing."""

    def test_RELEASE_EVAL_AC04_missing_section_build_or_runner_failure_exit_2(self) -> None:
        cases: list[tuple[str, dict[str, Any], str, str]] = [
            ("section", {}, "0.4.0", r"make release VERSION=0\.4\.0"),
            ("build", {"build": 1}, "0.3.0", r"(?i)build"),
            ("runner", {"runner": 2}, "0.3.0", r"(?i)runner"),
        ]
        for name, kwargs, version, message in cases:
            with self.subTest(case=name):
                run = Eval(self)
                project = Project(self, changelog(), version=version)
                before = project.changelog.read_bytes()
                code, out, err = run.main(project, **kwargs)
                self.assertEqual(code, 2)
                self.assertRegex(out + err, message)
                self.assertEqual(project.changelog.read_bytes(), before)
                if name == "section":
                    self.assertEqual(run.calls, [])

    def test_RELEASE_EVAL_AC04_ctrl_c_exits_130_unchanged(self) -> None:
        run = Eval(self)
        project = Project(self, changelog())
        before = project.changelog.read_bytes()
        code, _out, _err = run.main(project, stop=True)
        self.assertEqual(code, 130)
        self.assertEqual(project.changelog.read_bytes(), before)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class ReleaseCheckPartAC05(unittest.TestCase):
    """RELEASE-EVAL-AC05: the release check reads the table."""

    def repo(self, tables: str) -> tuple[Project, str]:
        """A git repo whose HEAD has plugin/ and a CHANGELOG naming its own commit."""
        project = Project(self, changelog())
        git(project.root, "init", "-q")
        (project.root / "plugin" / "skill.md").write_text("one\n", encoding="utf-8")
        git(project.root, "add", "-A")
        git(project.root, "commit", "-q", "-m", "release")
        head = git(project.root, "rev-parse", "HEAD")
        project.changelog.write_text(
            changelog(current=tables.format(c=head[:12])), encoding="utf-8"
        )
        git(project.root, "commit", "-q", "-am", "evals")
        return project, head

    def check(self, project: Project, git_program: str | None = None) -> tuple[int, str]:
        module = load(SCRIPT, "release_eval_check_under_test")

        def no_run(*_args: Any, **_kwargs: Any) -> Any:
            raise AssertionError("--check started a process through run()")

        module.run = no_run
        if git_program is not None:
            module.GIT = git_program
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = module.main(["--check"], root=project.root)
        return code, out.getvalue()

    def good(self, *results: str) -> str:
        rows_ = every(*results) if results else every(*["pass"] * len(LABELS))
        return table(rows_, commit="{c}")

    def test_RELEASE_EVAL_AC05_sixth_part_last_reads_only(self) -> None:
        module = load(CHECK_SCRIPT, "release_check_six")
        got = module.parts("/b/", "/p")
        names = [part[0] for part in got]
        self.assertEqual(names[-1], "release-eval")  # last, after releases-stale
        self.assertLess(names.index("releases-stale"), names.index("release-eval"))
        self.assertEqual(got[-1][1], ["/p", "scripts/release_eval.py", "--check"])
        project, _head = self.repo(self.good())
        code, out = self.check(project)
        self.assertEqual(code, 0, out)

    def test_RELEASE_EVAL_AC05_missing_table_or_regression_fails(self) -> None:
        project = Project(self, changelog())
        code, out = self.check(project)
        self.assertEqual(code, 1)
        self.assertIn("make release-eval", out)
        project, _head = self.repo(
            self.good("pass", "FAIL (regression)", "pass", "pass", "pass", "pass")
        )
        code, out = self.check(project)
        self.assertEqual(code, 1)
        self.assertIn("spec/05-valid-draft", out)
        self.assertRegex(out, r"(?i)regression")

    def test_RELEASE_EVAL_AC05_plugin_change_after_eval_commit_is_stale(self) -> None:
        project, _head = self.repo(self.good())
        (project.root / "docs.md").write_text("docs only\n", encoding="utf-8")
        git(project.root, "add", "-A")
        git(project.root, "commit", "-q", "-m", "docs")
        self.assertEqual(self.check(project)[0], 0)
        (project.root / "plugin" / "skill.md").write_text("two\n", encoding="utf-8")
        git(project.root, "commit", "-q", "-am", "skill change")
        code, out = self.check(project)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"(?i)stale")
        self.assertIn("plugin/skill.md", out)

    def test_RELEASE_EVAL_AC05_cli_tests_change_alone_is_not_stale(self) -> None:
        project, _head = self.repo(self.good())
        tests = project.root / "plugin" / "cli" / "tests"
        tests.mkdir(parents=True)
        (tests / "test_x.py").write_text("x = 1\n", encoding="utf-8")
        git(project.root, "add", "-A")
        git(project.root, "commit", "-q", "-m", "test-only fix")
        code, out = self.check(project)
        self.assertEqual(code, 0, out)
        (project.root / "plugin" / "cli" / "tool.py").write_text("y = 2\n", encoding="utf-8")
        git(project.root, "add", "-A")
        git(project.root, "commit", "-q", "-m", "cli change")
        code, out = self.check(project)
        self.assertEqual(code, 1)
        self.assertIn("plugin/cli/tool.py", out)
        self.assertNotIn("test_x.py", out)

    def test_RELEASE_EVAL_AC05_unknown_commit_or_no_git_is_stale_with_reason(self) -> None:
        project, _head = self.repo(table(every(*["pass"] * len(LABELS)), "deadbeef0000"))
        code, out = self.check(project)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"(?i)stale.*not in the history")
        project, _head = self.repo(self.good())
        code, out = self.check(project, git_program=str(project.root / "no-such-git"))
        self.assertEqual(code, 1)
        self.assertRegex(out, r"(?i)stale.*git cannot run")

    def test_RELEASE_EVAL_AC05_accepted_with_reason_passes_plain_fail_too(self) -> None:
        accepted = self.good("pass", "FAIL (accepted: flaky model)", "FAIL", "pass", "pass", "pass")
        project, _head = self.repo(accepted)
        code, out = self.check(project)
        self.assertEqual(code, 0, out)
        empty = self.good("pass", "FAIL (accepted: )", "pass", "pass", "pass", "pass")
        project, _head = self.repo(empty)
        self.assertEqual(self.check(project)[0], 1)

    def test_GO_FIXTURE_AC05_release_check_passes_with_a_skipped_row(self) -> None:
        results = ["pass"] * (len(LABELS) - 1) + ["skipped"]
        project, _head = self.repo(table(every(*results), commit="{c}"))
        code, out = self.check(project)
        self.assertEqual(code, 0, out)


class GoScenarioAC05(unittest.TestCase):
    """GO-FIXTURE-AC05: one live Go scenario in the release eval (no model starts)."""

    def scenario(self) -> dict[str, Any]:
        return tomllib.loads(GO_SCENARIO.read_text(encoding="utf-8"))

    def test_GO_FIXTURE_AC05_scenario_names_fixture_seed_go_and_script(self) -> None:
        data = self.scenario()
        self.assertEqual(data["fixture"], "go-module")
        self.assertEqual(data["setup"]["seeds"], ["go-greet-shout-spec"])
        self.assertEqual(
            data["setup"]["states"], [{"spec": "GREET-SHOUT", "state": "approved", "lane": "quick"}]
        )
        self.assertEqual(data["host"]["requires"], ["go"])
        self.assertEqual(data["user_script"]["say"], ["/specone:spec GREET-SHOUT"])
        seed = REPO / "evals" / "seeds" / "go-greet-shout-spec" / "specs" / "features"
        spec = (seed / "greet-shout" / "spec.md").read_text(encoding="utf-8")
        self.assertIn("id: GREET-SHOUT\n", spec)
        shout_ac = "GREET-SHOUT" + "-AC" + "01"  # built from parts (TEST-HYGIENE-AC03)
        self.assertEqual(re.findall(r"^### (GREET-SHOUT-AC\d+)", spec, re.M), [shout_ac])
        self.assertIn('greet.Shout("ana")', spec)
        self.assertIn('"HELLO ANA!"', spec)

    def test_GO_FIXTURE_AC05_checks_runs_done_test_file_and_go_test(self) -> None:
        checks = self.scenario()["checks"]
        phases = {
            c["phase"]
            for c in checks
            if c["kind"] == "runs" and c["spec"] == "GREET-SHOUT" and c.get("ok") is True
        }
        self.assertEqual(phases, {"red", "green", "verify"})
        self.assertIn({"kind": "state", "spec": "GREET-SHOUT", "state": "done"}, checks)
        commands = [c for c in checks if c["kind"] == "command"]
        self.assertTrue(
            any("GREET[-_]SHOUT[-_]AC01" in c["run"] and "greet/" in c["run"] for c in commands)
        )
        self.assertIn({"kind": "command", "run": "go test ./...", "exit_code": 0}, commands)
        order = [c for c in checks if c["kind"] == "order"]
        self.assertTrue(
            any("red" in c["first"]["match"] and "green" in c["then"]["match"] for c in order)
        )

    def test_GO_FIXTURE_AC05_without_go_the_runner_skips_with_needs_go(self) -> None:
        runner = load(RUNNER_PATH, "agent_runner_go_skip")

        def no_agent(*_args: Any) -> Any:
            raise AssertionError("an agent started without go")

        with mock.patch.object(runner.shutil, "which", lambda _name: None):
            got = runner.run_scenario(GO_SCENARIO, 1, no_agent).to_dict()
        self.assertEqual((got["runs"], got["passed"]), (0, 0))
        self.assertEqual(got["skipped"], ["needs go"])

    def test_GO_FIXTURE_AC05_go_row_is_sixth_and_first_previous_is_dash(self) -> None:
        run = Eval(self)
        older = table([(label, "pass", "4") for label in LABELS[:5]])
        project = Project(self, changelog(older=older))
        code, _out, err = run.main(project)
        self.assertEqual(code, 0, err)
        self.assertEqual(SCENARIOS[-1], "evals/build/13-go-quick-lane.toml")
        got = rows(project.text(), "0.3.0")
        self.assertEqual(list(got)[-1], GO_LABEL)
        self.assertEqual(got[GO_LABEL][1], "pass")
        self.assertEqual(got[GO_LABEL][3:5], ["-", "-"])

    def test_GO_FIXTURE_AC05_skipped_is_neither_pass_nor_regression(self) -> None:
        run = Eval(self)
        project = Project(self, changelog(older=table(every(*["pass"] * len(LABELS)))))
        results = [outcome(True) for _ in SCENARIOS]
        results[-1] = outcome(False, calls=0, runs=0, skipped=["needs go"])
        results[-1]["accepted"] = True  # the runner accepts a skipped scenario
        code, out, err = run.main(project, results)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(rows(project.text(), "0.3.0")[GO_LABEL][1:3], ["skipped", "0"])
        later = Project(self, changelog(older=table([(GO_LABEL, "skipped", "0")])))
        results = [outcome(True) for _ in SCENARIOS]
        results[-1] = outcome(False)
        code, _out, _err = run.main(later, results)
        self.assertEqual(code, 0)
        self.assertEqual(rows(later.text(), "0.3.0")[GO_LABEL][1], "FAIL")


class ReleaseRulesAC06(unittest.TestCase):
    """RELEASE-EVAL-AC06: the release rules name the eval run."""

    def test_RELEASE_EVAL_AC06_rules_name_run_cost_owner_and_acceptance(self) -> None:
        text = CONTRIBUTING.read_text(encoding="utf-8")
        start = text.index("Commits, versions and pull requests")
        end = text.find("\n## ", start)
        section_ = " ".join(text[start : end if end != -1 else None].split())
        bullets = [b for b in section_.split(" - ") if "make release-eval" in b]
        self.assertTrue(bullets)
        rule = " ".join(bullets).lower()
        self.assertLess(
            section_.index("make release VERSION=X.Y.Z"), section_.index("make release-eval")
        )
        self.assertIn("make release-check", rule)
        self.assertLess(rule.index("make release-eval"), rule.index("make release-check"))
        self.assertIn("money", rule)
        self.assertIn("owner", rule)
        self.assertIn("changelog.md", rule)
        self.assertIn("fail (accepted: <reason>)", rule)
        self.assertRegex(rule, r"agent never")
        self.assertNotIn(
            "--accept", SCRIPT.read_text(encoding="utf-8") if SCRIPT.is_file() else "--accept"
        )


if __name__ == "__main__":
    unittest.main()
