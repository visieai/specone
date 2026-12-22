"""Tests for shared batch files at the at-HEAD check (spec: DONE-SHARED-FILES).

A commit of only shared batch notes (`docs/PROGRESS.md`, any spec's `pr.md`,
`changes/*.md`, `state.json`, `metrics.json`, and another spec's `spec.md`
with unchanged AC and test-field hashes) keeps a verify run and the end review
at HEAD (AC01). Every other file still makes them stale (AC02). Paths match
exactly, relative to the project root, with rename detection off (AC03).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tests.flow_support import spec_md, spec_rel, write_state
from tests.git_support import git
from tests.support import make_project
from tests.test_done_lean import PASS, SPEC_TEST, GitProject, proof_run
from tests.test_hardening_batch import ReviewHelpers
from tests.test_workflow import SPEC, path_to, verify_run

OTHER = "OTHER"
PROGRESS = "docs/PROGRESS.md"


def other_base() -> dict[str, str | None]:
    """The other spec's files and the batch notes as committed before the proof."""
    return {
        spec_rel(OTHER): spec_md(OTHER),
        spec_rel(OTHER, "design.md"): "# Design\n",
        spec_rel(OTHER, "pr.md"): "# OTHER\n",
        spec_rel(OTHER, "changes/a.md"): "# Change a\n",
        spec_rel(OTHER, "notes.txt"): "notes\n",
        PROGRESS: "# Progress\n",
        "docs/ROADMAP.md": "# Roadmap\n",
        "src/x.py": "x = 1\n",
    }


def shared_change() -> dict[str, str | None]:
    """A batch commit that changes only shared batch files (AC01)."""
    other = spec_md(OTHER, status="done") + "\n- 2026-12-22: Done.\n"
    return {
        PROGRESS: "# Progress\n\nSpec A done.\n",
        spec_rel(OTHER): other,
        spec_rel(OTHER, "pr.md"): "# OTHER\n\nSummary.\n",
        spec_rel(OTHER, "changes/2026-12-22-other.md"): "# Change\n",
        spec_rel(OTHER, "state.json"): '{"note": "x"}\n',
        spec_rel(OTHER, "metrics.json"): '{"turns": 2}\n',
    }


def commit_files(root: Path, files: dict[str, str | None], message: str = "batch") -> str:
    """Writes (or, for None, deletes) files, commits everything and returns HEAD."""
    for rel, text in files.items():
        path = root / rel
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", message)
    return git(root, "rev-parse", "HEAD").strip()


def rename(root: Path, old: str, new: str) -> str:
    """Moves a file with the same content (a rename git can detect) and commits."""
    (root / new).parent.mkdir(parents=True, exist_ok=True)
    git(root, "mv", old, new)
    git(root, "commit", "-q", "-m", "rename")
    return git(root, "rev-parse", "HEAD").strip()


# Commits beyond the shared ones that must make the proof stale (AC02).
OTHER_AC = spec_md(OTHER).replace("- **Then**", "- **Then** now", 1)
OTHER_TEST = spec_md(OTHER).replace("owner: tester\n", "owner: tester\ntest: make check\n", 1)
STALE: dict[str, dict[str, str | None]] = {
    "code": {"src/x.py": "x = 2\n"},
    "test": {"tests/test_new.py": "# covers nothing\n"},
    "roadmap": {"docs/ROADMAP.md": "# Roadmap\n\nmore\n"},
    "readme": {"README.md": "# Readme\n"},
    "progress-bak": {"docs/PROGRESS.md.bak": "old\n"},
    "nested-progress": {"docs/sub/PROGRESS.md": "# Sub\n"},
    "other-ac": {spec_rel(OTHER): OTHER_AC},
    "other-test-field": {spec_rel(OTHER): OTHER_TEST},
    "other-design": {spec_rel(OTHER, "design.md"): "# Design\n\nmore\n"},
    "other-file": {spec_rel(OTHER, "notes.txt"): "notes 2\n"},
    "nested-change": {spec_rel(OTHER, "changes/a/b.md"): "# Nested\n"},
    "non-md-change": {spec_rel(OTHER, "changes/b.txt"): "text\n"},
    "other-sarif": {spec_rel(OTHER, "review.sarif"): "{}\n"},
    "config": {".specone/config.toml": "# changed\n"},
}


class ReviewSide(ReviewHelpers):
    """Helpers: DEMO reviewed at commit C, with OTHER and the notes committed first."""

    def reviewed_c(self) -> Path:
        """Commits the base files, records both review lenses and returns the root."""
        root = self.branch()
        commit_files(root, other_base(), "base")
        self.add(root, [], lens="spec-compliance")
        self.add(root, [], lens="security")
        self.assertTrue(self.at_head(root))
        return root

    def done_refusals(self, root: Path) -> list[str]:
        """Requests `verifying -> done` and returns the refusal codes."""
        write_state(root, SPEC, state="verifying")
        _code, payload = self.cli(root, "state", "set", SPEC, "done")
        return [r["code"] for r in payload.get("refusals", [])]


class SharedKeepsReviewAC01Test(ReviewSide):
    """DONE-SHARED-FILES-AC01: shared batch files keep the end review at HEAD."""

    def test_DONE_SHARED_FILES_AC01_batch_commit_keeps_review(self) -> None:
        # DONE-SHARED-FILES-AC01: PROGRESS, another spec's done files, its
        # spec.md with only status and History changed, state and metrics.
        root = self.reviewed_c()
        commit_files(root, shared_change())
        self.assertTrue(self.at_head(root), "shared batch files made the review stale")
        self.assertNotIn("done_review_missing", self.done_refusals(root))

    def test_DONE_SHARED_FILES_AC01_added_deleted_and_renamed_shared_files(self) -> None:
        # DONE-SHARED-FILES-AC01: adds, deletes and shared-to-shared renames.
        cases: dict[str, Any] = {
            "added": {spec_rel(OTHER, "changes/new.md"): "# New\n"},
            "deleted": {spec_rel(OTHER, "pr.md"): None, PROGRESS: None},
            "renamed": (spec_rel(OTHER, "changes/a.md"), spec_rel(OTHER, "changes/b.md")),
        }
        for name, change in cases.items():
            with self.subTest(case=name):
                root = self.reviewed_c()
                if isinstance(change, tuple):
                    rename(root, *change)
                else:
                    commit_files(root, change)
                self.assertTrue(self.at_head(root), name)


class OtherFilesStaleAC02Test(ReviewSide):
    """DONE-SHARED-FILES-AC02: every other file still makes the review stale."""

    def test_DONE_SHARED_FILES_AC02_other_files_make_review_stale(self) -> None:
        # DONE-SHARED-FILES-AC02: the shared change plus one other file.
        for name, extra in STALE.items():
            with self.subTest(case=name):
                root = self.reviewed_c()
                commit_files(root, {**shared_change(), **extra})
                self.assertFalse(self.at_head(root), f"{name} kept the review current")

    def test_DONE_SHARED_FILES_AC02_done_raises_review_missing(self) -> None:
        # DONE-SHARED-FILES-AC02: the done move still raises done_review_missing.
        root = self.reviewed_c()
        commit_files(root, {**shared_change(), "src/x.py": "x = 3\n"})
        self.assertIn("done_review_missing", self.done_refusals(root))

    def test_DONE_SHARED_FILES_AC02_renames_across_the_shared_line(self) -> None:
        # DONE-SHARED-FILES-AC02: shared to other, and other to shared, even
        # with the user's diff.renames on.
        cases = (
            ("src/x.py", "docs/PROGRESS2.md", PROGRESS),
            (PROGRESS, "docs/other.md", None),
        )
        for old, new, then in cases:
            with self.subTest(old=old, new=new):
                root = self.reviewed_c()
                git(root, "config", "diff.renames", "true")
                if then is not None:  # free the shared path first, keeping the review fresh
                    commit_files(root, {PROGRESS: None})
                    self.assertTrue(self.at_head(root))
                    rename(root, old, then)
                else:
                    rename(root, old, new)
                self.assertFalse(self.at_head(root), f"rename {old} kept the review current")

    def test_DONE_SHARED_FILES_AC02_own_spec_ac_edit_still_stale(self) -> None:
        # DONE-SHARED-FILES-AC02: B's own spec.md counts only with unchanged ACs.
        root = self.reviewed_c()
        own = (root / spec_rel(SPEC)).read_text("utf-8").replace("- **Then**", "- **Then** x", 1)
        commit_files(root, {**shared_change(), spec_rel(SPEC): own})
        self.assertFalse(self.at_head(root))


class VerifySide(GitProject):
    """Helpers: DEMO in verifying with a clean passing run at commit C."""

    def base(self, command: str = PASS) -> tuple[Path, str]:
        """Commits DEMO, OTHER and the notes; returns the root and commit C."""
        root, _first = self.committed(command)
        return root, commit_files(root, other_base(), "base")

    def verifying(self, root: Path, runs: list[dict[str, Any]]) -> None:
        """Writes DEMO in verifying with some runs."""
        write_state(root, SPEC, state="verifying", history=path_to("verifying"), runs=runs)

    def skip_proven(self, root: Path) -> tuple[int, dict[str, Any]]:
        """Runs `testrun DEMO --phase verify --cmd <PASS> --skip-proven`."""
        return self.cli(root, "testrun", SPEC, "--phase", "verify", "--cmd", PASS, "--skip-proven")

    def done_codes(self, extra: dict[str, str | None]) -> list[str]:
        """Proves DEMO at C, commits the shared change plus `extra`, requests done."""
        root, c = self.base(SPEC_TEST)
        self.ready_for_done(root)
        check_ok = {**verify_run("make check"), "commit": c, "dirty": False}
        self.set_runs(root, [check_ok, proof_run("green", SPEC_TEST, c)])
        commit_files(root, {**shared_change(), **extra})
        _code, payload = self.move(root, SPEC, "done")
        return [r["code"] for r in payload.get("refusals", [])]


class SharedKeepsVerifyAC01Test(VerifySide):
    """DONE-SHARED-FILES-AC01: shared batch files keep the verify run at HEAD."""

    def test_DONE_SHARED_FILES_AC01_skip_proven_after_batch_commit(self) -> None:
        # DONE-SHARED-FILES-AC01: skipped "proven" with the run at C.
        for phase in ("green", "verify"):
            with self.subTest(phase=phase):
                root, c = self.base()
                runs = [proof_run(phase, PASS, c)]
                self.verifying(root, runs)
                commit_files(root, shared_change())
                code, payload = self.skip_proven(root)
                self.assertEqual(code, 0, payload)
                self.assertEqual(payload.get("skipped"), "proven", payload)
                self.assertEqual(payload["proof"].get("commit"), c, payload)

    def test_DONE_SHARED_FILES_AC01_own_done_files_keep_verify(self) -> None:
        # DONE-SHARED-FILES-AC01: the spec's own pr.md and change note too.
        root, c = self.base()
        self.verifying(root, [proof_run("verify", PASS, c)])
        own = {spec_rel(SPEC, "pr.md"): "# DEMO\n", spec_rel(SPEC, "changes/x.md"): "# X\n"}
        commit_files(root, {**shared_change(), **own})
        _code, payload = self.skip_proven(root)
        self.assertEqual(payload.get("skipped"), "proven", payload)

    def test_DONE_SHARED_FILES_AC01_done_has_no_verify_refusal(self) -> None:
        # DONE-SHARED-FILES-AC01: neither done_verify_missing nor done_review_missing.
        codes = self.done_codes({})
        self.assertNotIn("done_verify_missing", codes)
        self.assertNotIn("done_review_missing", codes)


class OtherFilesStaleVerifyAC02Test(VerifySide):
    """DONE-SHARED-FILES-AC02: every other file still makes the verify run stale."""

    def test_DONE_SHARED_FILES_AC02_skip_proven_runs_again(self) -> None:
        # DONE-SHARED-FILES-AC02: a code file or another doc: the test runs.
        for name in ("code", "roadmap", "other-ac", "config"):
            with self.subTest(case=name):
                root, c = self.base()
                self.verifying(root, [proof_run("verify", PASS, c)])
                commit_files(root, {**shared_change(), **STALE[name]})
                code, payload = self.skip_proven(root)
                self.assertEqual(code, 0, payload)
                self.assertNotIn("skipped", payload)

    def test_DONE_SHARED_FILES_AC02_own_spec_md_does_not_keep_verify(self) -> None:
        # DONE-SHARED-FILES-AC02: B's own spec.md counts only for the review.
        root, c = self.base()
        self.verifying(root, [proof_run("verify", PASS, c)])
        own = (root / spec_rel(SPEC)).read_text("utf-8") + "\n- 2026-12-22: Done.\n"
        commit_files(root, {**shared_change(), spec_rel(SPEC): own})
        _code, payload = self.skip_proven(root)
        self.assertNotIn("skipped", payload)

    def test_DONE_SHARED_FILES_AC02_done_raises_both_refusals(self) -> None:
        # DONE-SHARED-FILES-AC02: done_verify_missing and done_review_missing.
        codes = self.done_codes({"src/x.py": "x = 9\n"})
        self.assertIn("done_verify_missing", codes)
        self.assertIn("done_review_missing", codes)


class ExactPathsAC03Test(ReviewSide):
    """DONE-SHARED-FILES-AC03: exact, case-sensitive paths from the project root."""

    def fresh(self, root: Path, commit: object) -> bool:
        """Calls `unchanged_since` for DEMO from `commit` to HEAD (verify side)."""
        from specone.project import load_project
        from specone.state import find_spec
        from specone.workflow import unchanged_since

        project = load_project(str(root))
        head = git(root, "rev-parse", "HEAD").strip()
        return unchanged_since(project, find_spec(project, SPEC), commit, head)

    def test_DONE_SHARED_FILES_AC03_exact_paths_only(self) -> None:
        # DONE-SHARED-FILES-AC03: case and depth must match exactly.
        cases = {
            PROGRESS: True,
            "docs/progress.md": False,
            "docs/PROGRESS.MD": False,
            "PROGRESS.md": False,
            spec_rel(OTHER, "PR.md"): False,
            spec_rel(OTHER, "changes/X.MD"): False,
            "specs/features/pr.md": False,
            "specs/features/a/b/pr.md": False,
            "specs/features/a/b/changes/c.md": False,
            "specs/pr.md": False,
        }
        for rel, expected in cases.items():
            with self.subTest(path=rel):
                root = self.branch()
                c = commit_files(root, {"src/x.py": "x = 1\n"}, "base")
                commit_files(root, {rel: "# changed\n"})
                self.assertEqual(self.fresh(root, c), expected, rel)

    def test_DONE_SHARED_FILES_AC03_project_in_a_sub_folder(self) -> None:
        # DONE-SHARED-FILES-AC03: docs/PROGRESS.md of the project root counts;
        # the same name deeper in the project does not.
        for rel, expected in (("app/docs/PROGRESS.md", True), ("app/x/docs/PROGRESS.md", False)):
            with self.subTest(path=rel):
                top = self.tmp()
                root = make_project(top / "app", {spec_rel(SPEC): spec_md(SPEC)})
                git(top, "init", "-q", "-b", "main")
                c = commit_files(top, {"app/src/x.py": "x = 1\n"}, "base")
                commit_files(top, {rel: "# changed\n"})
                self.assertEqual(self.fresh(root, c), expected, rel)

    def test_DONE_SHARED_FILES_AC03_bad_commit_or_failed_diff_is_stale(self) -> None:
        # DONE-SHARED-FILES-AC03: not a commit ID, or git diff fails.
        root = self.branch()
        commit_files(root, {PROGRESS: "# P\n"})
        for commit in ("HEAD~1", "--output=x", None, "0" * 40):
            with self.subTest(commit=commit):
                self.assertFalse(self.fresh(root, commit))
