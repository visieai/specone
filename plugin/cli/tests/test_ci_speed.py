"""CI-SPEED: quick pull request checks, full OS tests in the merge queue.

Reads `.github/workflows/ci.yml` and `CONTRIBUTING.md` as text (no YAML
library), like the other CI tests; expressions are evaluated with the small
model in test_ci_docs_fast.py, so the tests check which runner, steps and
commands each event gets. `scripts/par_tests.py` is loaded from its file.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.support import rmtree_force
from tests.test_ci_cache import matrix_entries, sub_block
from tests.test_ci_docs_fast import evaluate
from tests.test_ci_fast import ci_text, on_block, on_events, run_lines, suite_step, top_block
from tests.test_ci_hygiene import job_keys, step_if
from tests.test_ci_tool_check import job_block, steps
from tests.test_ci_windows_fast import project
from tests.test_test_fast import SCRIPTS, load

REPO = Path(__file__).resolve().parents[3]
CONTRIBUTING = REPO / "CONTRIBUTING.md"
TESTS = Path(__file__).resolve().parent
STEP_IF = "github.event_name != 'pull_request'"
OS_ENTRIES = [
    {"os": "macos-latest"},
    {"os": "windows-latest", "shard": "1"},
    {"os": "windows-latest", "shard": "2"},
]
REQUIRED = {
    "check (3.11)",
    "check (3.15)",
    "mass",
    "os-tests (macos-latest)",
    "os-tests (windows-latest, 1)",
    "os-tests (windows-latest, 2)",
}
EXPR = re.compile(r"\$\{\{(.*?)\}\}")
FORMAT = re.compile(r"format\('((?:[^']|'')*)',\s*([\w.-]+)\)")


def context(event: str, entry: dict[str, str] | None = None, **extra: str) -> dict[str, str]:
    """The expression contexts of one run: event, matrix entry and github values."""
    entry = entry or {}
    return {
        "github.event_name": event,
        "matrix.os": entry.get("os", ""),
        "matrix.shard": entry.get("shard", ""),
        "github.workflow": "ci",
        "github.run_id": extra.get("run_id", "9000000001"),
        "github.event.pull_request.number": extra.get("number", ""),
    }


def render(text: str, ctx: dict[str, str]) -> str:
    """Replaces each `${{ }}` in a value with its result; `format('..{0}..', x)` is supported."""

    def one(found: re.Match[str]) -> str:
        expr = FORMAT.sub(
            lambda f: "'" + f.group(1).replace("{0}", ctx.get(f.group(2), "")) + "'",
            found.group(1),
        )
        value = evaluate(expr, ctx)
        if isinstance(value, bool):
            return "true" if value else "false"
        return value

    return " ".join(EXPR.sub(one, text).split())


def field(block: list[str], key: str) -> str:
    """The one job-level `key:` value of a job block."""
    found = [k.split(":", 1)[1].strip() for k in job_keys(block) if k.startswith(f"{key}:")]
    if len(found) != 1:
        raise AssertionError(f"needs one {key}: {found}")
    return found[0]


def comments(lines: list[str]) -> str:
    """The comment text of a block, joined and lower-cased."""
    return " ".join(
        line.strip().lstrip("#").strip() for line in lines if line.strip().startswith("#")
    ).lower()


class FastPullRequestTest(unittest.TestCase):
    """CI-SPEED-AC01: a pull request runs only the fast checks."""

    def setUp(self) -> None:
        self.text = ci_text()

    def test_CI_SPEED_AC01_triggers_kept_and_check_has_no_event_condition(self) -> None:
        # CI-SPEED-AC01 (amended): pull_request to main, merge_group and a manual
        # workflow_dispatch (GUARD-WINDOWS-AC03).
        self.assertEqual(
            sorted(on_events(self.text)), ["merge_group", "pull_request", "workflow_dispatch"]
        )
        self.assertRegex(
            "\n".join(on_block(self.text)), r"pull_request:\s*\n\s+branches:\s*\[main\]"
        )
        block = job_block(self.text, "check")
        self.assertTrue(block, "no check job")
        code = [line for line in block if not line.strip().startswith("#")]
        self.assertFalse(any("github.event_name" in line for line in code), "check reads the event")
        self.assertFalse(any(k.startswith(("if:", "needs:")) for k in job_keys(block)))

    def test_CI_SPEED_AC01_runners_by_event_and_jobs_always_report(self) -> None:
        os_block = job_block(self.text, "os-tests")
        mass = job_block(self.text, "mass")
        for entry in OS_ENTRIES:
            with self.subTest(entry=entry):
                runs_on = field(os_block, "runs-on")
                self.assertEqual(render(runs_on, context("pull_request", entry)), "ubuntu-latest")
                for event in ("merge_group", "push"):
                    self.assertEqual(render(runs_on, context(event, entry)), entry["os"])
        for event in ("pull_request", "merge_group"):
            self.assertEqual(render(field(mass, "runs-on"), context(event)), "ubuntu-latest")
        for name, block in (("os-tests", os_block), ("mass", mass)):
            with self.subTest(job=name):
                keys = job_keys(block)
                self.assertFalse(any(k.startswith(("needs:", "if:")) for k in keys), keys)

    def test_CI_SPEED_AC01_steps_after_checkout_skip_only_on_pull_request(self) -> None:
        for job in ("os-tests", "mass"):
            items = steps(job_block(self.text, job))
            self.assertTrue(items and items[0][0].startswith("uses: actions/checkout@"), job)
            self.assertIsNone(step_if(items[0]), f"{job}: checkout must always run")
            self.assertGreater(len(items), 1, f"{job} has no steps after checkout")
            for step in items[1:]:
                with self.subTest(job=job, step=step[0]):
                    cond = step_if(step)
                    self.assertEqual(" ".join((cond or "").split()), STEP_IF)
                    self.assertFalse(evaluate(cond or "", context("pull_request")))
                    for event in ("merge_group", "push", "workflow_dispatch", ""):
                        self.assertTrue(evaluate(cond or "", context(event)), event)

    def test_CI_SPEED_AC01_no_changes_job_or_script(self) -> None:
        self.assertEqual(job_block(self.text, "changes"), [], "the changes job is still there")
        self.assertNotIn("needs.changes", self.text)
        self.assertFalse((SCRIPTS / "ci_changes.py").exists(), "scripts/ci_changes.py still exists")
        users = [
            p.name
            for p in TESTS.glob("test_*.py")
            if p.name != Path(__file__).name
            and 'load("ci_changes")' in p.read_text(encoding="utf-8")
        ]
        self.assertEqual(users, [], "tests still load ci_changes")


class RequiredChecksTest(unittest.TestCase):
    """CI-SPEED-AC02: the required checks report on both events."""

    def setUp(self) -> None:
        self.text = ci_text()

    def check_names(self) -> list[str]:
        names = []
        for job in ("check", "mass", "os-tests"):
            block = job_block(self.text, job)
            self.assertFalse(any(k.startswith("name:") for k in job_keys(block)), job)
            for entry in matrix_entries(block):
                names.append(f"{job} ({', '.join(entry.values())})" if entry else job)
        return names

    def test_CI_SPEED_AC02_each_required_name_from_one_entry(self) -> None:
        names = self.check_names()
        self.assertEqual(sorted(names), sorted(REQUIRED), "check names differ")
        self.assertEqual(matrix_entries(job_block(self.text, "os-tests")), OS_ENTRIES)
        for job in ("check", "os-tests"):
            matrix = sub_block(job_block(self.text, job), "matrix")
            joined = "\n".join(matrix)
            self.assertNotIn("exclude", joined, job)
            self.assertNotIn("github.", joined, f"{job}: the matrix depends on the event")

    def test_CI_SPEED_AC02_merge_queue_entries_run_on_their_os(self) -> None:
        runs_on = field(job_block(self.text, "os-tests"), "runs-on")
        got = [render(runs_on, context("merge_group", e)) for e in OS_ENTRIES]
        self.assertEqual(got, ["macos-latest", "windows-latest", "windows-latest"])


class ShardTest(unittest.TestCase):
    """CI-SPEED-AC03: the Windows tests split over 2 runners."""

    def setUp(self) -> None:
        self.mod = load("par_tests")
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CI", None)
        os.environ.pop("SPECONE_TEST_JOBS", None)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(rmtree_force, self.tmp)
        sizes = {f"test_m{i}": 100 + 50 * i for i in range(7)}
        self.a = project(self.tmp, "a", dict(list(sizes.items())[:4]))
        self.b = project(self.tmp, "b", dict(list(sizes.items())[4:]))
        self.seen: list[tuple[str, str]] = []

    def fake(self, project_dir: Path, module: str, coverage: bool) -> object:
        self.seen.append((project_dir.name, module))
        return self.mod.Outcome(project_dir, module, 0, "Ran 1 test\n")

    def run_main(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        self.seen = []
        with (
            mock.patch.object(self.mod, "run_module", self.fake),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            try:
                code = self.mod.main([*args, str(self.a), str(self.b)])
            except SystemExit as exit_:
                code = exit_.code if isinstance(exit_.code, int) else 1
        return code, out.getvalue(), err.getvalue()

    def test_CI_SPEED_AC03_shards_are_disjoint_positions_of_the_work_list(self) -> None:
        work = [(p.name, m) for p, m in self.mod.work_list([self.a, self.b])]
        for n in (2, 3):
            union: list[tuple[str, str]] = []
            for k in range(1, n + 1):
                with self.subTest(shard=f"{k}/{n}"):
                    code, _, _ = self.run_main("--jobs", "1", "--shard", f"{k}/{n}")
                    self.assertEqual(code, 0)
                    want = [w for i, w in enumerate(work) if i % n == k - 1]
                    self.assertEqual(self.seen, want)
                    union += self.seen
            self.assertEqual(sorted(union), sorted(work), "shards do not cover the list once")

    def test_CI_SPEED_AC03_no_shard_runs_all_and_summary_names_the_shard(self) -> None:
        code, out, _ = self.run_main("--jobs", "1")
        self.assertEqual(code, 0)
        self.assertEqual(len(self.seen), 7)
        self.assertNotIn("shard", out)
        os.environ["SPECONE_TEST_JOBS"] = "3"
        code, out, _ = self.run_main("--shard", "2/2")
        self.assertEqual(code, 0)
        self.assertEqual(len(self.seen), 3)
        self.assertRegex(out, r"OK: 3 modules, 3 tests, 3 workers.*shard 2/2")

    def test_CI_SPEED_AC03_bad_value_or_empty_shard_exits_2_before_tests(self) -> None:
        for value in ("0/2", "3/2", "1/0", "a/b", "1", "1/2/3", "-1/2", " ", "1.0/2", "\u0661/2"):
            with self.subTest(value=value):
                code, _, err = self.run_main(f"--shard={value}")
                self.assertEqual(code, 2)
                self.assertIn("--shard", err)
                self.assertIn(repr(value), err)
                self.assertEqual(self.seen, [])
        code, _, err = self.run_main("--shard", "8/8")
        self.assertEqual(code, 2)
        self.assertIn("--shard", err)
        self.assertIn("8/8", err)
        self.assertEqual(self.seen, [])

    def test_CI_SPEED_AC03_ci_test_step_commands_per_entry(self) -> None:
        step = suite_step(job_block(ci_text(), "os-tests"))
        lines = [line for line in run_lines(step) if "scripts/par_tests.py" in line]
        self.assertEqual(len(lines), 1, lines)
        want = {
            "macos-latest": "python scripts/par_tests.py plugin/cli review",
            "1": "python scripts/par_tests.py --jobs 8 --shard 1/2 plugin/cli review",
            "2": "python scripts/par_tests.py --jobs 8 --shard 2/2 plugin/cli review",
        }
        for entry in OS_ENTRIES:
            with self.subTest(entry=entry):
                got = render(lines[0], context("merge_group", entry))
                self.assertEqual(got, want[entry.get("shard", entry["os"])])


class ConcurrencyTest(unittest.TestCase):
    """CI-SPEED-AC04: older pull request runs are cancelled."""

    def setUp(self) -> None:
        self.block = top_block(ci_text(), "concurrency")
        self.assertTrue(self.block, "no workflow-level concurrency")

    def value(self, key: str) -> str:
        found = [line.strip() for line in self.block if line.strip().startswith(f"{key}:")]
        self.assertEqual(len(found), 1, self.block)
        return found[0].split(":", 1)[1].strip()

    def test_CI_SPEED_AC04_group_per_pull_request_else_per_run(self) -> None:
        group = self.value("group")
        pr = render(group, context("pull_request", number="42", run_id="111"))
        self.assertEqual(pr, render(group, context("pull_request", number="42", run_id="222")))
        self.assertTrue(pr.startswith("ci") and pr.endswith("42"), pr)
        self.assertNotEqual(pr, render(group, context("pull_request", number="43")))
        one = render(group, context("merge_group", run_id="111"))
        two = render(group, context("merge_group", run_id="222"))
        self.assertNotEqual(one, two, "merge-queue runs share a group")
        self.assertTrue(one.startswith("ci") and one.endswith("111"), one)

    def test_CI_SPEED_AC04_cancel_only_pull_request_runs(self) -> None:
        cancel = self.value("cancel-in-progress")
        self.assertEqual(render(cancel, context("pull_request", number="1")), "true")
        for event in ("merge_group", "push", ""):
            self.assertEqual(render(cancel, context(event)), "false", event)


class DocsTest(unittest.TestCase):
    """CI-SPEED-AC05: the docs say where each check runs."""

    WORDS = ("pull request", "lint", "type", "linux", "merge queue", "macos", "windows")
    QUEUE = ("2 shards", "fixture", "tool check", "benchmark")

    def test_CI_SPEED_AC05_job_comments_and_contributing_say_where(self) -> None:
        text = ci_text()
        sources = {
            "os-tests": comments(job_block(text, "os-tests")),
            "mass": comments(job_block(text, "mass")),
            "CONTRIBUTING.md": " ".join(CONTRIBUTING.read_text(encoding="utf-8").split()).lower(),
        }
        for name, body in sources.items():
            with self.subTest(source=name):
                for word in (*self.WORDS, *self.QUEUE, "ci-speed"):
                    self.assertIn(word, body, f"{name} does not say {word!r}")

    def test_CI_SPEED_AC05_contributing_names_the_required_check_swap(self) -> None:
        body = " ".join(CONTRIBUTING.read_text(encoding="utf-8").split())
        for name in (
            "`os-tests (windows-latest)`",
            "`os-tests (windows-latest, 1)`",
            "`os-tests (windows-latest, 2)`",
        ):
            self.assertIn(name, body)
        self.assertIn("branch protection", body.lower())
        self.assertIn("main", body)


if __name__ == "__main__":
    unittest.main()
