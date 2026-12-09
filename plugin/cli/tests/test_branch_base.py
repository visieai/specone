"""BRANCH-BASE: a spec's branch is measured from where it started.

The five measures (the quick-lane file count, `findings scope`, `findings
scope --full`, the task-commit count and `map --fill`) start at the spec's
recorded `branch_base` while it is valid (AC02), and at the merge base with
`main` otherwise, as before (AC03). The fixtures write `branch_base` into the
spec's `state.json` directly, so they do not depend on `specone branch`
recording it (BRANCH-BASE-AC01).
"""

from __future__ import annotations

import contextlib
import json
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import read_state, spec_rel, write_state
from tests.git_support import git
from tests.support import run_cli
from tests.test_full_diff import FullDiffCase
from tests.test_workflow import SPEC

SETUP_FILES = {"setup/s1.py": "s = 1\n", "setup/s2.py": "s = 2\n", "setup/s3.py": "s = 3\n"}
OWN_FILES = {"src/n1.py": "n = 1\n", "src/n2.py": "n = 2\n"}
SPEC_FOLDER = spec_rel(SPEC, "x").rsplit("/", 1)[0] + "/"


def task_message(task: str) -> str:
    """A task commit message for DEMO (docs/spec-format.md)."""
    return f"feat({SPEC}): task {task}\n\nTask: {task}\n"


class BranchBaseCase(FullDiffCase):
    """DEMO in git: `setup` (unmerged) on `main`, then `feat/demo` on `setup`.

    Holds helpers only; the test classes below add the tests.
    """

    def setup_then_spec_branch(self) -> tuple[Path, str, str]:
        """Builds main, an unmerged setup branch and the spec's branch on it.

        The setup branch carries three files and a task commit for task 1;
        the spec's branch carries two files and a task commit for task 2.

        Returns:
            The root (on `feat/demo`), the merge base with main and the
            setup branch's tip (where the spec's branch started).
        """
        root = self.repo()
        main = git(root, "rev-parse", "HEAD")
        git(root, "checkout", "-q", "-b", "setup")
        start = self.commit(root, SETUP_FILES, task_message("1"))
        git(root, "checkout", "-q", "-b", "feat/demo")
        self.commit(root, OWN_FILES, task_message("2"))
        return root, main, start

    def set_base(self, root: Path, value: Any) -> None:
        """Writes the spec's state with `branch_base` (left out when None)."""
        fields: dict[str, Any] = {"state": "implementing", "lane": "quick"}
        if value is not None:
            fields["branch_base"] = value
        write_state(root, SPEC, **fields)

    def max_files(self, root: Path) -> Any:
        """The quick lane's `quick.max_files` actual count."""
        _code, payload = self.cli(root, "lane", SPEC, "quick", "--check")
        self.assertIn("limits", payload, payload)
        limit = next(x for x in payload["limits"] if x["limit"] == "quick.max_files")
        return limit["actual"]

    def scope_of(self, root: Path, *extra: str) -> tuple[str, str, list[str]]:
        """`findings scope DEMO`: base, base_from and the changed files outside the spec folder."""
        code, payload = self.cli(root, "findings", "scope", SPEC, *extra)
        self.assertEqual(code, 0, payload)
        files = [f for f in payload["changed_files"] if not f.startswith(SPEC_FOLDER)]
        return payload["base"], payload["base_from"], sorted(files)

    def tasks(self, root: Path) -> set[str]:
        """The task-commit count's tasks (`committed_tasks` without `since`)."""
        from specone.project import load_project
        from specone.spec import load_specs
        from specone.workflow import committed_tasks

        project = load_project(str(root))
        specs, _ = load_specs(project)
        spec = next(s for s in specs if str(s.id) == SPEC)
        return committed_tasks(project, spec)

    def fill(self, root: Path) -> tuple[int, dict[str, Any]]:
        """Runs `specone map --fill DEMO`, then restores spec.md.

        Returns:
            The exit code and the payload.
        """
        spec = root / spec_rel(SPEC)
        before = spec.read_bytes()
        with contextlib.chdir(root):
            code, out, _err = run_cli(["map", "--fill", SPEC, "--json"])
        spec.write_bytes(before)
        payload: dict[str, Any] = json.loads(out)
        return code, payload

    def filled(self, root: Path) -> list[str]:
        """The files `map --fill` adds."""
        code, payload = self.fill(root)
        self.assertEqual(code, 0, payload)
        added: list[str] = payload["fill"]["added"]
        return sorted(added)

    def measures(self, root: Path) -> dict[str, Any]:
        """All five measures, for comparing one setup with another."""
        return {
            "lane": self.max_files(root),
            "scope": self.scope_of(root),
            "full": self.scope_of(root, "--full"),
            "tasks": self.tasks(root),
            "fill": self.filled(root),
        }


class StartAC02Test(BranchBaseCase):
    """BRANCH-BASE-AC02: measures start at the recorded start."""

    def test_BRANCH_BASE_AC02_lane_counts_only_own_files(self) -> None:
        # BRANCH-BASE-AC02: `lane --check` counts the spec's two files, not
        # the setup branch's three.
        root, _main, start = self.setup_then_spec_branch()
        self.set_base(root, start)
        self.assertEqual(read_state(root, SPEC)["branch_base"], start)
        self.assertEqual(self.max_files(root), 2)

    def test_BRANCH_BASE_AC02_lane_counts_from_another_branch(self) -> None:
        # BRANCH-BASE-AC02: run off the spec's branch, the count still uses
        # its recorded start (the branch ref is the tip).
        root, _main, start = self.setup_then_spec_branch()
        self.set_base(root, start)
        git(root, "checkout", "-q", "main")
        self.assertEqual(self.max_files(root), 2)

    def test_BRANCH_BASE_AC02_findings_scope_from_branch_base(self) -> None:
        # BRANCH-BASE-AC02: the review scope starts at branch_base.
        root, _main, start = self.setup_then_spec_branch()
        self.set_base(root, start)
        self.assertEqual(self.scope_of(root), (start, "branch_base", sorted(OWN_FILES)))

    def test_BRANCH_BASE_AC02_findings_scope_full_from_branch_base(self) -> None:
        # BRANCH-BASE-AC02: the whole-branch (verify) diff starts at branch_base.
        root, _main, start = self.setup_then_spec_branch()
        self.set_base(root, start)
        self.assertEqual(self.scope_of(root, "--full"), (start, "branch_base", sorted(OWN_FILES)))

    def test_BRANCH_BASE_AC02_task_count_only_own_commits(self) -> None:
        # BRANCH-BASE-AC02: the task-review guard's count (no `since`) sees
        # task 2 only; the setup branch's task 1 commit is not the spec's.
        root, _main, start = self.setup_then_spec_branch()
        self.set_base(root, start)
        self.assertEqual(self.tasks(root), {"2"})

    def test_BRANCH_BASE_AC02_map_fill_adds_only_own_files(self) -> None:
        # BRANCH-BASE-AC02: `map --fill` adds the spec's files only.
        root, _main, start = self.setup_then_spec_branch()
        self.set_base(root, start)
        self.assertEqual(self.filled(root), sorted(OWN_FILES))

    def test_BRANCH_BASE_AC02_map_fill_without_local_main(self) -> None:
        # BRANCH-BASE-AC02: with no local `main` branch, `map --fill` still
        # works from branch_base.
        root, _main, start = self.setup_then_spec_branch()
        self.set_base(root, start)
        git(root, "branch", "-q", "-D", "main")
        self.assertEqual(self.filled(root), sorted(OWN_FILES))


class FallbackAC03Test(BranchBaseCase):
    """BRANCH-BASE-AC03: without a valid start, main is used as before."""

    def merge_base_measures(self, root: Path, main: str) -> dict[str, Any]:
        """The measures with no branch_base, checked against today's merge-base results."""
        self.set_base(root, None)
        self.assertNotIn("branch_base", read_state(root, SPEC))
        found = self.measures(root)
        every = sorted({**SETUP_FILES, **OWN_FILES})
        self.assertEqual(found["lane"], 5)
        self.assertEqual(found["scope"], (main, "merge_base:main", every))
        self.assertEqual(found["full"], (main, "merge_base:main", every))
        self.assertEqual(found["tasks"], {"1", "2"})
        self.assertEqual(found["fill"], every)
        return found

    def test_BRANCH_BASE_AC03_no_branch_base_uses_merge_base(self) -> None:
        # BRANCH-BASE-AC03: an older spec without branch_base keeps the main measure.
        root, main, _start = self.setup_then_spec_branch()
        self.merge_base_measures(root, main)

    def test_BRANCH_BASE_AC03_malformed_branch_base_uses_merge_base(self) -> None:
        # BRANCH-BASE-AC03: a value without the commit format is ignored.
        root, main, start = self.setup_then_spec_branch()
        expected = self.merge_base_measures(root, main)
        for value in ("HEAD~1", start[:12], "--output=x", start.upper(), 42, ""):
            with self.subTest(branch_base=value):
                self.set_base(root, value)
                self.assertEqual(self.measures(root), expected)

    def test_BRANCH_BASE_AC03_non_ancestor_branch_base_uses_merge_base(self) -> None:
        # BRANCH-BASE-AC03: a commit that is not on the spec's branch is ignored.
        root, main, _start = self.setup_then_spec_branch()
        expected = self.merge_base_measures(root, main)
        git(root, "checkout", "-q", "-b", "elsewhere", "main")
        stray = self.commit(root, {"src/stray.py": "z = 1\n"}, "stray")
        git(root, "checkout", "-q", "feat/demo")
        self.set_base(root, stray)
        self.assertEqual(self.measures(root), expected)

    def test_BRANCH_BASE_AC03_base_older_than_merge_base_after_main_merged(self) -> None:
        # BRANCH-BASE-AC03: main is merged into the branch, so the merge base
        # moves past branch_base; the measure follows the newer merge base and
        # main's merged work stays out.
        root = self.repo()
        old_main = git(root, "rev-parse", "HEAD")
        git(root, "checkout", "-q", "-b", "feat/demo")
        self.commit(root, OWN_FILES, task_message("2"))
        git(root, "checkout", "-q", "main")
        self.commit(root, {"mainwork/m.py": "m = 1\n"}, task_message("1"))
        git(root, "checkout", "-q", "feat/demo")
        git(root, "merge", "-q", "--no-edit", "main")
        new_base = git(root, "merge-base", "HEAD", "main")
        self.assertNotEqual(new_base, old_main)

        self.set_base(root, None)
        expected = self.measures(root)
        self.assertEqual(expected["scope"], (new_base, "merge_base:main", sorted(OWN_FILES)))
        self.assertEqual(expected["fill"], sorted(OWN_FILES))
        self.assertEqual(expected["lane"], 2)

        self.set_base(root, old_main)
        self.assertEqual(self.measures(root), expected)


DEMO_AC = "DEMO" + "-AC" + "01"  # built from parts: not a real AC (TEST-HYGIENE-AC03)
TEST_FILES = {"tests/test_own.py": f"# {DEMO_AC}\n"}
LATER_FILES = {"src/n3.py": "n = 3\n"}
AFTER_FILES = {"src/n4.py": "n = 4\n"}


def red_run(commit: str) -> dict[str, Any]:
    """A matched red run recorded at `commit`."""
    return {
        "phase": "red",
        "command": "true",
        "cwd": ".",
        "exit_code": 1,
        "timed_out": False,
        "matched": True,
        "commit": commit,
        "dirty": False,
        "duration_s": 0.1,
        "started_at": "2026-12-09T00:00:00Z",
        "output_tail": "",
        "move_index": 0,
    }


class RedRunValidityAC03Test(BranchBaseCase):
    """BRANCH-BASE-AC03 (review F5): a start after the first red run is not valid."""

    def test_BRANCH_BASE_AC03_branch_base_after_first_red_run_uses_merge_base(self) -> None:
        # BRANCH-BASE-AC03, review F5 (security): a branch_base that is not an
        # ancestor of (or equal to) the first matched red run's commit would
        # hide the spec's own tests and code, so every measure falls back to
        # the merge base with main; a start before the red run still wins.
        root, main, start = self.setup_then_spec_branch()
        red = self.commit(root, TEST_FILES, "tests")
        later = self.commit(root, LATER_FILES, "later")
        self.commit(root, AFTER_FILES, "after")
        every = sorted({**SETUP_FILES, **OWN_FILES, **TEST_FILES, **LATER_FILES, **AFTER_FILES})

        write_state(
            root, SPEC, state="implementing", lane="quick", branch_base=later, runs=[red_run(red)]
        )
        self.assertEqual(self.scope_of(root), (main, "merge_base:main", every))
        self.assertEqual(self.scope_of(root, "--full"), (main, "merge_base:main", every))
        self.assertEqual(self.max_files(root), len(every))
        self.assertEqual(self.tasks(root), {"1", "2"})
        self.assertEqual(self.filled(root), every)

        own = sorted({**OWN_FILES, **TEST_FILES, **LATER_FILES, **AFTER_FILES})
        write_state(
            root, SPEC, state="implementing", lane="quick", branch_base=start, runs=[red_run(red)]
        )
        self.assertEqual(self.scope_of(root), (start, "branch_base", own))


class ReviewBaseAC02Test(BranchBaseCase):
    """BRANCH-BASE-AC02 and Constraints (review F4): the REVIEW-BASE comparison uses branch_base."""

    def test_BRANCH_BASE_AC02_last_review_older_than_branch_base_starts_at_branch_base(
        self,
    ) -> None:
        # BRANCH-BASE-AC02, Constraints, review F4: a last review strictly
        # older than a valid branch_base makes the review start at branch_base.
        root = self.repo()
        git(root, "checkout", "-q", "-b", "setup")
        reviewed = self.commit(root, {"setup/s1.py": "s = 1\n"}, "setup one")
        self.set_base(root, None)
        self.add(root, [], lens="spec-compliance")
        start = self.commit(root, {"setup/s2.py": "s = 2\n"}, "setup two")
        git(root, "checkout", "-q", "-b", "feat/demo")
        self.commit(root, OWN_FILES, task_message("2"))
        state = read_state(root, SPEC)
        state["branch_base"] = start
        write_state(root, SPEC, **state)

        code, payload = self.cli(root, "findings", "scope", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["last_review"]["commit"], reviewed)
        self.assertEqual((payload["base"], payload["base_from"]), (start, "branch_base"))
        files = [f for f in payload["changed_files"] if not f.startswith(SPEC_FOLDER)]
        self.assertEqual(sorted(files), sorted(OWN_FILES))


if __name__ == "__main__":
    unittest.main()
