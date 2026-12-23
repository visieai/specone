"""CI fetches only the previous release tag for the upgrade tests (CI-FETCH-TAGS).

`scripts/fetch_release_tag.py` is loaded from its file and called in-process;
the real-git cases use a temp bare `origin` and a depth-1 `--no-tags` clone.
"""

from __future__ import annotations

import contextlib
import functools
import importlib.util
import io
import re
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

from tests.git_support import REPO, commit_all, git, git_env
from tests.test_ci_tool_check import CI, job_block, steps

SCRIPT = REPO / "scripts" / "fetch_release_tag.py"
VERSION_FILE = "plugin/cli/src/specone/__init__.py"
FETCH_RUN = "run: python scripts/fetch_release_tag.py"
# CI-FETCH-TAGS-AC01 (amended by CI-SPEED-AC01): a pull request skips the step.
CODE_IF = "if: github.event_name != 'pull_request'"


def load_script() -> ModuleType:
    """Imports `scripts/fetch_release_tag.py` from its file."""
    if not SCRIPT.is_file():
        raise AssertionError("scripts/fetch_release_tag.py missing")
    spec = importlib.util.spec_from_file_location("specone_fetch_release_tag", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["specone_fetch_release_tag"] = module
    spec.loader.exec_module(module)
    return module


def write_version(repo: Path, version: str) -> None:
    path = repo / VERSION_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'"""specone."""\n\n__version__ = "{version}"\n', encoding="utf-8")


def call(module: ModuleType, root: Path, runner: Callable[..., Any]) -> tuple[int, str, str]:
    """Runs the script's `main` in-process; returns exit code, stdout, stderr."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = module.main([], root=root, runner=runner)
    return code, out.getvalue(), err.getvalue()


def make_clone(tmp: Path, version: str = "0.11.0") -> Path:
    """AC02's fixture: a bare `origin` with five annotated tags and a depth-1 clone."""
    work, bare, clone = tmp / "work", tmp / "origin.git", tmp / "clone"
    work.mkdir()
    git(work, "init", "-q")
    for tag in ("v0.9.0", "v0.10.0", "v0.11.0-rc1", "v0.12.0", "v1.x"):
        write_version(work, tag.lstrip("v"))
        commit_all(work, tag)
        git(work, "tag", "-a", tag, "-m", tag)
    write_version(work, version)
    commit_all(work, "head")
    git(tmp, "clone", "-q", "--bare", str(work), str(bare))
    git(tmp, "clone", "-q", "--depth", "1", "--no-tags", bare.as_uri(), str(clone))
    return clone


class Fake:
    """A `subprocess.run` stand-in that answers ls-remote and fetch by script."""

    def __init__(self, ls_remote: list[Any], fetch: list[Any] | None = None) -> None:
        self.answers = {"ls-remote": ls_remote, "fetch": fetch or []}
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(argv)
        if argv[1] == "rev-parse":
            return subprocess.CompletedProcess(argv, 0, "c" * 40 + "\n", "")
        answer = self.answers[argv[1]].pop(0)
        if isinstance(answer, BaseException):
            raise answer
        code, out, err = answer
        return subprocess.CompletedProcess(argv, code, out, err)


class WorkflowTest(unittest.TestCase):
    """CI-FETCH-TAGS-AC01."""

    def job_steps(self, job: str) -> list[list[str]]:
        found = steps(job_block(CI.read_text(encoding="utf-8"), job))
        self.assertTrue(found, f"no {job} job")
        return found

    def test_CI_FETCH_TAGS_AC01_checkouts_set_no_fetch_depth_or_tags(self) -> None:
        for job in ("check", "os-tests"):
            checkout = next(s for s in self.job_steps(job) if "actions/checkout@" in s[0])
            keys = [line for line in checkout if line.startswith(("fetch-depth", "fetch-tags"))]
            self.assertEqual(keys, [], job)

    def test_CI_FETCH_TAGS_AC01_fetch_step_between_setup_python_and_tests(self) -> None:
        for job, test_run in (("check", "make check"), ("os-tests", "scripts/par_tests.py")):
            with self.subTest(job=job):
                items = self.job_steps(job)

                def index(text: str, items: list[list[str]] = items) -> int:
                    return next(i for i, s in enumerate(items) if any(text in k for k in s))

                fetch = index(FETCH_RUN)
                self.assertLess(index("actions/setup-python@"), fetch)
                self.assertLess(fetch, index(test_run))
                if job == "os-tests":
                    self.assertIn(CODE_IF, items[fetch])

    def test_UPGRADE_TEST_AC04_every_workflow_job_running_tests_fetches_the_tag_first(
        self,
    ) -> None:
        # Any job in any workflow (release.yml too) that runs the CLI suite
        # needs the tag, or the upgrade tests fail closed in CI.
        checked = 0
        for path in sorted((REPO / ".github" / "workflows").glob("*.yml")):
            text = path.read_text(encoding="utf-8")
            jobs = re.findall(r"^  ([\w-]+):\s*$", text.split("\njobs:", 1)[-1], re.M)
            for job in jobs:
                items = steps(job_block(text, job))
                runs = [
                    i
                    for i, s in enumerate(items)
                    if any(re.search(r"run:.*(make check|par_tests\.py)", k) for k in s)
                ]
                if not runs:
                    continue
                checked += 1
                with self.subTest(workflow=path.name, job=job):
                    fetch = [i for i, s in enumerate(items) if any(FETCH_RUN in k for k in s)]
                    self.assertTrue(fetch and fetch[0] < runs[0], "no tag fetch before tests")
        self.assertGreaterEqual(checked, 3)


class ScriptTest(unittest.TestCase):
    """CI-FETCH-TAGS-AC02 and AC03."""

    def setUp(self) -> None:
        self.mod = load_script()
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        write_version(self.tmp, "0.11.0")

    def test_CI_FETCH_TAGS_AC02_fetches_only_the_previous_tag_with_its_files(self) -> None:
        clone = make_clone(self.tmp)
        env = git_env()
        runner = functools.partial(subprocess.run, env=env)
        code, out, err = call(self.mod, clone, runner)
        self.assertEqual((code, out), (0, "fetched v0.10.0\n"), err)
        self.assertEqual(git(clone, "tag", "--list", env=env), "v0.10.0")
        git(clone, "archive", "-o", str(self.tmp / "a.tar"), "v0.10.0", "plugin/cli/src", env=env)

    def test_CI_FETCH_TAGS_AC02_rule_uses_peeled_commit_skips_head_and_caps_version(self) -> None:
        listing = (
            "t1\trefs/tags/v0.9.0\nc1\trefs/tags/v0.9.0^{}\n"
            "t2\trefs/tags/v0.10.0\nhead\trefs/tags/v0.10.0^{}\n"
            "t4\trefs/tags/v0.12.0\nc4\trefs/tags/v0.12.0^{}\n"
        )
        tags = self.mod.remote_tags(listing)
        self.assertEqual(tags, {"v0.9.0": "c1", "v0.10.0": "head", "v0.12.0": "c4"})
        self.assertEqual(self.mod.pick(tags, "0.11.0", "head"), "v0.9.0")
        self.assertEqual(self.mod.pick(tags, "0.12.0", "head"), "v0.12.0")

    def test_CI_FETCH_TAGS_AC03_no_fitting_tag_prints_and_fetches_nothing(self) -> None:
        fake = Fake([(0, "c\trefs/tags/v0.11.0-rc1\nd\trefs/tags/v1.x\n", "")])
        code, out, _ = call(self.mod, self.tmp, fake)
        self.assertEqual((code, out), (0, "no previous v* release tag on origin\n"))
        self.assertNotIn("fetch", [argv[1] for argv in fake.calls])

    def test_CI_FETCH_TAGS_AC03_missing_git_exits_1(self) -> None:
        code, _, err = call(self.mod, self.tmp, Fake([FileNotFoundError("git")]))
        self.assertEqual(code, 1)
        self.assertIn("git not found", err)

    def test_CI_FETCH_TAGS_AC03_failures_retry_3_times_then_name_step_tag_stderr(self) -> None:
        fail = (128, "", "fatal: unable to access 'https://x-token:s3cret@example.invalid/'")
        fake = Fake([fail, fail, fail])
        pause = self.enterContext(mock.patch.object(self.mod, "pause", create=True))
        code, _, err = call(self.mod, self.tmp, fake)
        self.assertEqual((code, len(fake.calls)), (1, 4))  # rev-parse + 3 ls-remote
        # a short pause between attempts, none after the last
        self.assertEqual([c.args for c in pause.call_args_list], [(5,), (5,)])
        self.assertIn("ls-remote failed after 3 attempts: fatal: unable to access", err)
        self.assertNotIn("s3cret", err)

        timeout = subprocess.TimeoutExpired(["git"], 60)
        fake = Fake([(0, "c1\trefs/tags/v0.10.0\n", "")], [timeout, fail, fail])
        code, _, err = call(self.mod, self.tmp, fake)
        self.assertEqual(code, 1)
        self.assertIn("fetch failed after 3 attempts for v0.10.0: fatal:", err)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
