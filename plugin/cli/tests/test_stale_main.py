"""STALE-MAIN: a spec's branch is measured from the remote main when the local main is behind.

Fixtures are real temporary git repositories: a bare `origin` and a clone
whose local `main` (or `master`) is moved to the case under test. No
`branch_base` is recorded unless the test sets it.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from tests.git_support import git
from tests.test_branch_base import OWN_FILES, SETUP_FILES, BranchBaseCase, task_message

EVERY = sorted({**SETUP_FILES, **OWN_FILES})


class StaleMainCase(BranchBaseCase):
    """Builds origin, the clone and the spec's branch on `origin/<name>`."""

    def build(self, name: str = "main", local: str = "behind") -> tuple[Path, str, str]:
        """A clone on `feat/demo`, made from `origin/<name>`.

        Args:
            name: The default branch name (`main` or `master`).
            local: Where the local branch is: `behind`, `equal`, `ahead`
                or `diverged` from `origin/<name>`.

        Returns:
            The root, `origin/<name>`'s old tip (the setup branch's start)
            and its new tip (where the spec's branch started).
        """
        root = self.repo()
        if name != "main":
            git(root, "branch", "-m", "main", name)
        old = git(root, "rev-parse", "HEAD").strip()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        origin = Path(tmp.name) / "origin.git"
        git(Path(tmp.name), "init", "-q", "--bare", str(origin))
        git(root, "remote", "add", "origin", str(origin))
        git(root, "push", "-q", "origin", name)
        new = self.commit(root, SETUP_FILES, task_message("1"))
        git(root, "push", "-q", "origin", name)
        git(root, "checkout", "-q", "-b", "feat/demo")
        self.commit(root, OWN_FILES, "own")
        if local == "behind":
            git(root, "update-ref", f"refs/heads/{name}", old)
        elif local == "ahead":
            git(root, "checkout", "-q", name)
            self.commit(root, {"src/extra.py": "e = 1\n"}, "extra")
            git(root, "checkout", "-q", "feat/demo")
        elif local == "diverged":
            git(root, "checkout", "-q", "-b", "tmp", old)
            diverged = self.commit(root, {"src/div.py": "d = 1\n"}, "div")
            git(root, "checkout", "-q", "feat/demo")
            git(root, "update-ref", f"refs/heads/{name}", diverged)
            git(root, "branch", "-q", "-D", "tmp")
        self.set_base(root, None)
        return root, old, new


class BehindAC01Test(StaleMainCase):
    """STALE-MAIN-AC01: a local branch behind the remote one is not used."""

    def check_all(self, name: str) -> None:
        root, _old, new = self.build(name)
        source = f"merge_base:origin/{name}"
        own = sorted(OWN_FILES)
        self.assertEqual(self.max_files(root), 2)
        self.assertEqual(self.scope_of(root), (new, source, own))
        self.assertEqual(self.scope_of(root, "--full"), (new, source, own))
        self.assertEqual(self.filled(root), own)

    def test_STALE_MAIN_AC01_main_behind_origin_main(self) -> None:
        # STALE-MAIN-AC01
        self.check_all("main")

    def test_STALE_MAIN_AC01_master_behind_origin_master(self) -> None:
        # STALE-MAIN-AC01: the same for master
        self.check_all("master")

    def test_STALE_MAIN_AC01_task_count_ignores_setup_commits(self) -> None:
        # STALE-MAIN-AC01: committed tasks start at the remote merge base too
        root, _old, new = self.build()
        git(root, "commit", "-q", "--amend", "-m", task_message("2"))
        self.assertEqual(self.tasks(root), {"2"})
        self.assertEqual(self.scope_of(root)[0], new)


class UnchangedAC02Test(StaleMainCase):
    """STALE-MAIN-AC02: every other case is as before."""

    def test_STALE_MAIN_AC02_equal_ahead_diverged_use_local_main(self) -> None:
        # STALE-MAIN-AC02
        for local in ("equal", "ahead", "diverged"):
            with self.subTest(local=local):
                root, old, new = self.build(local=local)
                base, source, _files = self.scope_of(root)
                self.assertEqual(source, "merge_base:main")
                expected = old if local == "diverged" else new
                self.assertEqual(base, expected)

    def test_STALE_MAIN_AC02_no_origin_uses_local_main(self) -> None:
        # STALE-MAIN-AC02
        root, main, _start = self.setup_then_spec_branch()
        self.set_base(root, None)
        self.assertEqual(self.scope_of(root), (main, "merge_base:main", EVERY))

    def test_STALE_MAIN_AC02_recorded_branch_base_wins_when_behind(self) -> None:
        # STALE-MAIN-AC02
        root, _old, new = self.build()
        self.set_base(root, new)
        self.assertEqual(self.scope_of(root), (new, "branch_base", sorted(OWN_FILES)))
