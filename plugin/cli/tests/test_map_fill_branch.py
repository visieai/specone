"""MAP-FILL-BRANCH: `map --fill` uses a spec branch only when it holds the current base tip.

Each fixture is a real git repository: DEMO's spec on `main`, the spec's
work (`src/b.py`, `tests/test_b.py`) on a spec branch. An "old" branch is one
made before `main` moved on, so the current `main` tip is not in it.
"""

from __future__ import annotations

import contextlib
import json
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import write_state
from tests.git_support import commit_all, git
from tests.support import run_cli
from tests.test_map import MapCase, spec_file, spec_text

WORK = {"src/b.py": "b = 1\n", "tests/test_b.py": "def test_b():\n    pass\n"}
ADDED = ["src/b.py", "tests/test_b.py"]
OLD_REASON = "{branch} is not based on the current {base}"
UNRELATED_REASON = "{branch} has no merge base with {base}"


def files_bytes(root: Path) -> dict[str, bytes]:
    """Every file outside `.git` with its bytes."""
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and ".git" not in p.relative_to(root).parts
    }


class FillBranchCase(MapCase):
    """Helpers: repositories with fresh and old spec branches."""

    def repo(self) -> tuple[Path, str]:
        """DEMO on `main` (plus `src/c.py`), one commit.

        Returns:
            The root (on `main`) and the first commit.
        """
        root = self.project(
            {
                spec_file("DEMO"): spec_text("DEMO", [(1, "One")], code=["src/a.py"]),
                "src/a.py": "a = 0\n",
                "src/c.py": "c = 0\n",
            }
        )
        git(root, "init", "-q", "-b", "main")
        return root, commit_all(root, "main")

    def write(self, root: Path, files: dict[str, str]) -> None:
        """Writes files under the root."""
        for rel, text in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def spec_branch(self, root: Path, name: str, start: str = "main") -> str:
        """Makes `name` from `start` with the spec's work; returns to `main`.

        Returns:
            The branch tip.
        """
        git(root, "checkout", "-q", "-b", name, start)
        self.write(root, WORK)
        tip = commit_all(root, "work")
        git(root, "checkout", "-q", "main")
        return tip

    def move_main(self, root: Path, rel: str = "docs/m.md") -> str:
        """Adds a commit to `main` (another spec's merged work); returns it."""
        git(root, "checkout", "-q", "main")
        self.write(root, {rel: "moved\n"})
        return commit_all(root, "main moved")

    def old_branch(self, name: str = "feat/demo") -> tuple[Path, str]:
        """A spec branch made from `main` before `main` moved on.

        Returns:
            The root (on `main`) and the commit the branch was made from.
        """
        root, first = self.repo()
        self.spec_branch(root, name)
        self.move_main(root)
        return root, first

    def fill(self, root: Path) -> tuple[int, dict[str, Any]]:
        """Runs `specone map --fill DEMO --json` in the project."""
        with contextlib.chdir(root):
            code, out, _err = run_cli(["map", "--fill", "DEMO", "--json"])
        payload: dict[str, Any] = json.loads(out)
        return code, payload

    def refused(self, root: Path) -> str:
        """Runs `--fill`, checks it exits 1 and writes nothing; returns the message."""
        # METRICS-SINCE-AC04: an old-branch refusal may add a `fill_refused`
        # entry to the spec's `metrics.json` (taking its git-ignored lock
        # file); every other file keeps its bytes.
        metrics = f"{spec_file('DEMO').rsplit('/', 1)[0]}/metrics.json"
        lock = ".specone/state/DEMO.metrics.json.lock"
        before = {k: v for k, v in files_bytes(root).items() if k not in (metrics, lock)}
        code, payload = self.fill(root)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        after = {k: v for k, v in files_bytes(root).items() if k not in (metrics, lock)}
        self.assertEqual(after, before)
        message: str = payload["error"]
        return message

    def assert_fix_at_end(self, message: str, base: str) -> None:
        """The message ends with the fix: rebase then fill again, or delete the branch."""
        tail = message[message.index(f"git rebase {base}") :]
        self.assertLess(tail.index(f"git rebase {base}"), tail.index("specone map --fill DEMO"))
        self.assertTrue(message.rstrip(" .`").endswith("delete the branch"), message)

    def filled(self, root: Path) -> dict[str, Any]:
        """Runs `--fill`, checks exit 0, and returns the `fill` object."""
        code, payload = self.fill(root)
        self.assertEqual(code, 0, payload)
        result: dict[str, Any] = payload["fill"]
        return result


class OldBranchAC01Test(FillBranchCase):
    """MAP-FILL-BRANCH-AC01: an old branch adds nothing."""

    def check_refused(self, root: Path) -> None:
        message = self.refused(root)
        self.assertIn(OLD_REASON.format(branch="feat/demo", base="main"), message)
        self.assert_fix_at_end(message, "main")

    def test_MAP_FILL_BRANCH_AC01_old_branch_refused_from_main(self) -> None:
        root, _first = self.old_branch()
        self.check_refused(root)

    def test_MAP_FILL_BRANCH_AC01_old_branch_refused_from_another_branch(self) -> None:
        root, _first = self.old_branch()
        git(root, "checkout", "-q", "-b", "other")
        self.check_refused(root)

    def test_MAP_FILL_BRANCH_AC01_old_branch_refused_when_checked_out(self) -> None:
        root, _first = self.old_branch()
        git(root, "checkout", "-q", "feat/demo")
        self.write(root, {"src/c.py": "c = 1\n"})  # a working-tree change
        self.check_refused(root)

    def test_MAP_FILL_BRANCH_AC01_old_branch_refused_with_detached_head(self) -> None:
        root, _first = self.old_branch()
        git(root, "checkout", "-q", "--detach", "feat/demo")
        self.check_refused(root)

    def test_MAP_FILL_BRANCH_AC01_old_branch_refused_with_old_origin_too(self) -> None:
        # Neither the local main tip nor the origin/main tip is in the branch.
        root, _first = self.old_branch()
        git(root, "update-ref", "refs/remotes/origin/main", "main")
        self.check_refused(root)


class BaseAC02Test(FillBranchCase):
    """MAP-FILL-BRANCH-AC02: which base the check uses."""

    def test_MAP_FILL_BRANCH_AC02_origin_tip_in_branch_passes(self) -> None:
        # The local main moved on, but origin/main is in the branch: it passes.
        root, first = self.repo()
        self.spec_branch(root, "feat/demo")
        git(root, "update-ref", "refs/remotes/origin/main", first)
        self.move_main(root)
        fill = self.filled(root)
        self.assertEqual((fill["branch"], fill["added"]), ("feat/demo", ADDED))

    def test_MAP_FILL_BRANCH_AC02_missing_origin_checks_local_tip(self) -> None:
        # No origin/main: only the local tip is checked, and it is not in the branch.
        root, _first = self.old_branch()
        self.assertIn(OLD_REASON.format(branch="feat/demo", base="main"), self.refused(root))

    def test_MAP_FILL_BRANCH_AC02_unrelated_main_uses_master(self) -> None:
        # `main` shares no history with the branch, so `master` is the base.
        root, _first = self.repo()
        git(root, "branch", "-q", "-m", "main", "master")
        git(root, "checkout", "-q", "-b", "feat/demo")
        self.write(root, WORK)
        commit_all(root, "work")
        git(root, "checkout", "-q", "--orphan", "main")
        commit_all(root, "unrelated main")
        git(root, "checkout", "-q", "master")
        self.write(root, {"docs/m.md": "moved\n"})
        commit_all(root, "master moved")
        message = self.refused(root)
        self.assertIn(OLD_REASON.format(branch="feat/demo", base="master"), message)
        self.assert_fix_at_end(message, "master")
        git(root, "checkout", "-q", "feat/demo")
        git(root, "rebase", "-q", "master")
        git(root, "checkout", "-q", "master")
        fill = self.filled(root)
        self.assertEqual((fill["branch"], fill["added"]), ("feat/demo", ADDED))

    def test_MAP_FILL_BRANCH_AC02_branch_base_does_not_let_old_branch_through(self) -> None:
        root, first = self.old_branch()
        write_state(root, "DEMO", state="implementing", lane="full", branch_base=first)
        message = self.refused(root)
        self.assertIn(OLD_REASON.format(branch="feat/demo", base="main"), message)

    def test_MAP_FILL_BRANCH_AC02_no_main_no_master_fills_from_branch_base(self) -> None:
        root, first = self.repo()
        self.spec_branch(root, "feat/demo")
        git(root, "checkout", "-q", "feat/demo")
        git(root, "branch", "-q", "-D", "main")
        write_state(root, "DEMO", state="implementing", lane="full", branch_base=first)
        fill = self.filled(root)
        self.assertEqual((fill["branch"], fill["added"]), ("feat/demo", ADDED))

    def test_MAP_FILL_BRANCH_AC02_no_main_no_master_no_branch_base_exit_1(self) -> None:
        root, _first = self.repo()
        self.spec_branch(root, "feat/demo")
        git(root, "checkout", "-q", "feat/demo")
        git(root, "branch", "-q", "-D", "main")
        message = self.refused(root)
        self.assertIn("no merge base between feat/demo and main or master", message)


class FreshAC03Test(FillBranchCase):
    """MAP-FILL-BRANCH-AC03: a fresh branch fills as CLI-MAP-AC05 does today."""

    def check_fills(self, root: Path, branch: str = "feat/demo") -> None:
        before = (root / spec_file("DEMO")).read_text(encoding="utf-8")
        fill = self.filled(root)
        self.assertEqual(fill["branch"], branch)
        self.assertEqual(fill["added"], ADDED)
        self.assertEqual((fill["code"], fill["tests"]), (["src/b.py"], ["tests/test_b.py"]))
        self.assertEqual(fill["tests_left_out"], [])
        self.assertEqual(
            (root / spec_file("DEMO")).read_text(encoding="utf-8"),
            before.replace("code: [src/a.py]", "code: [src/a.py, src/b.py]").replace(
                "tests: []", "tests: [tests/test_b.py]"
            ),
        )

    def test_MAP_FILL_BRANCH_AC03_made_from_base_each_prefix(self) -> None:
        for prefix in ("feat", "fix", "specone"):
            with self.subTest(prefix=prefix):
                root, _first = self.repo()
                self.spec_branch(root, f"{prefix}/demo")
                self.check_fills(root, f"{prefix}/demo")

    def test_MAP_FILL_BRANCH_AC03_rebased_on_base(self) -> None:
        root, _first = self.old_branch()
        git(root, "checkout", "-q", "feat/demo")
        git(root, "rebase", "-q", "main")
        git(root, "checkout", "-q", "main")
        self.check_fills(root)

    def test_MAP_FILL_BRANCH_AC03_base_merged_into_branch(self) -> None:
        root, _first = self.old_branch()
        git(root, "checkout", "-q", "feat/demo")
        git(root, "merge", "-q", "--no-edit", "main")
        self.check_fills(root)

    def test_MAP_FILL_BRANCH_AC03_built_on_batch_branch(self) -> None:
        root, _first = self.repo()
        git(root, "checkout", "-q", "-b", "batch")
        self.write(root, {"other/x.py": "x = 1\n"})
        commit_all(root, "other spec")
        git(root, "checkout", "-q", "main")
        self.spec_branch(root, "feat/demo", "batch")
        fill = self.filled(root)
        self.assertEqual(fill["branch"], "feat/demo")
        self.assertIn("src/b.py", fill["added"])

    def test_MAP_FILL_BRANCH_AC03_local_main_behind_origin(self) -> None:
        # A fetch-only user: local main is behind origin/main; the branch is from local main.
        root, _first = self.repo()
        self.move_main(root)
        git(root, "update-ref", "refs/remotes/origin/main", "main")
        git(root, "reset", "-q", "--hard", "HEAD~1")
        self.spec_branch(root, "feat/demo")
        self.check_fills(root)

    def test_MAP_FILL_BRANCH_AC03_checked_out_with_working_tree_change(self) -> None:
        root, _first = self.repo()
        self.spec_branch(root, "feat/demo")
        git(root, "checkout", "-q", "feat/demo")
        self.write(root, {"src/c.py": "c = 1\n"})
        fill = self.filled(root)
        self.assertEqual(fill["added"], ["src/b.py", "src/c.py", "tests/test_b.py"])

    def test_MAP_FILL_BRANCH_AC03_detached_head_counts_commits_only(self) -> None:
        root, _first = self.repo()
        self.spec_branch(root, "feat/demo")
        git(root, "checkout", "-q", "--detach", "feat/demo")
        self.write(root, {"src/c.py": "c = 1\n"})
        self.assertEqual(self.filled(root)["added"], ADDED)

    def test_MAP_FILL_BRANCH_AC03_equal_to_base_adds_nothing(self) -> None:
        root, _first = self.repo()
        git(root, "branch", "feat/demo", "main")
        before = files_bytes(root)
        fill = self.filled(root)
        self.assertEqual((fill["branch"], fill["added"]), ("feat/demo", []))
        self.assertEqual(files_bytes(root), before)


class FirstUsableAC04Test(FillBranchCase):
    """MAP-FILL-BRANCH-AC04: the first usable branch is taken."""

    def test_MAP_FILL_BRANCH_AC04_skips_old_feat_for_fresh_fix(self) -> None:
        root, _first = self.old_branch("feat/demo")
        self.spec_branch(root, "fix/demo")
        fill = self.filled(root)
        self.assertEqual((fill["branch"], fill["added"]), ("fix/demo", ADDED))

    def test_MAP_FILL_BRANCH_AC04_first_in_order_when_both_fresh(self) -> None:
        root, _first = self.repo()
        self.spec_branch(root, "specone/demo")
        self.spec_branch(root, "feat/demo")
        self.assertEqual(self.filled(root)["branch"], "feat/demo")

    def test_MAP_FILL_BRANCH_AC04_none_usable_names_every_branch_in_order(self) -> None:
        root, _first = self.old_branch("feat/demo")
        git(root, "checkout", "-q", "--orphan", "specone/demo")
        self.write(root, WORK)
        commit_all(root, "unrelated")
        git(root, "checkout", "-q", "main")
        message = self.refused(root)
        old = OLD_REASON.format(branch="feat/demo", base="main")
        unrelated = UNRELATED_REASON.format(branch="specone/demo", base="main")
        self.assertIn(old, message)
        self.assertIn(unrelated, message)
        self.assertLess(message.index(old), message.index(unrelated))
        self.assertNotIn("fix/demo", message)
        self.assert_fix_at_end(message, "main")

    def test_MAP_FILL_BRANCH_AC04_no_branch_message(self) -> None:
        root, _first = self.repo()
        self.assertIn("no branch feat/demo", self.refused(root))


if __name__ == "__main__":
    unittest.main()
