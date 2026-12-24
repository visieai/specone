"""Tests for shared batch files at the at-HEAD check (spec: DONE-SHARED-FILES).

A commit of only shared batch files (any spec's `pr.md`, `changes/*.md`,
`state.json`, `metrics.json`, and another spec's `spec.md` with unchanged AC
and test-field hashes) keeps a verify run at HEAD (AC01). Every other file,
docs included, still makes it stale, and the end review follows only
REVIEW-REUSE-AC03 (AC02). Paths match exactly, relative to the project root,
with rename detection off (AC03).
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
    "readme": {"README.md": "# Readme\n"},
    "progress": {PROGRESS: "# Progress\n\nSpec A done.\n"},
    "other-ac": {spec_rel(OTHER): OTHER_AC},
    "other-test-field": {spec_rel(OTHER): OTHER_TEST},
    "other-design": {spec_rel(OTHER, "design.md"): "# Design\n\nmore\n"},
    "other-file": {spec_rel(OTHER, "notes.txt"): "notes 2\n"},
    "nested-change": {spec_rel(OTHER, "changes/a/b.md"): "# Nested\n"},
    "non-md-change": {spec_rel(OTHER, "changes/b.txt"): "text\n"},
    # another spec's review.sarif is shared since the AC01 amend (2026-12-24)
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


class ReviewFollowsReuseAC02Test(ReviewSide):
    """DONE-SHARED-FILES-AC02: the end review follows REVIEW-REUSE-AC03 only."""

    def reuse(self, root: Path) -> bool:
        """`findings scope DEMO` reuse, the rule the done guard must share."""
        _code, payload = self.cli(root, "findings", "scope", SPEC)
        return bool(payload["reuse"])

    def with_entries(self) -> Path:
        """DEMO lists `src/a.py` as its code, reviewed at commit C."""
        root = self.branch()
        text = (root / spec_rel(SPEC)).read_text("utf-8")
        own = text.replace("owner: tester\n", "owner: tester\ncode: [src/a.py]\n", 1)
        commit_files(root, {**other_base(), spec_rel(SPEC): own, "src/a.py": "a = 1\n"}, "base")
        self.add(root, [], lens="spec-compliance")
        self.add(root, [], lens="security")
        self.assertTrue(self.at_head(root))
        return root

    def test_DONE_SHARED_FILES_AC02_shared_files_are_not_a_review_rule(self) -> None:
        # DONE-SHARED-FILES-AC02: the end review follows REVIEW-REUSE only, so
        # a commit of only shared batch files with no spec scope (a kept file,
        # REVIEW-SKIP-AC01) still raises done_review_missing.
        root = self.reviewed_c()
        commit_files(root, shared_change())
        self.assertFalse(self.at_head(root), "shared batch files kept the review current")
        self.assertFalse(self.reuse(root))
        self.assertIn("done_review_missing", self.done_refusals(root))

    def test_DONE_SHARED_FILES_AC02_done_guard_agrees_with_scope(self) -> None:
        # DONE-SHARED-FILES-AC02: with code entries, the done guard keeps the
        # review exactly when `findings scope` reuses it (REVIEW-REUSE-AC03).
        cases: dict[str, tuple[dict[str, str | None], bool]] = {
            "shared files": (shared_change(), True),
            "docs file": ({PROGRESS: "# Progress\n\nmore\n"}, True),
            "own code": ({"src/a.py": "a = 2\n"}, False),
            "config": ({".specone/config.toml": "# changed\n"}, False),
            "own folder": ({spec_rel(SPEC, "notes.txt"): "x\n"}, False),
        }
        for name, (change, kept) in cases.items():
            with self.subTest(case=name):
                root = self.with_entries()
                commit_files(root, change, f"chore({OTHER}): batch")  # another spec's commit
                self.assertEqual(self.reuse(root), kept, name)
                self.assertEqual(self.at_head(root), kept, name)

    def test_DONE_SHARED_FILES_AC02_own_done_files_keep_review(self) -> None:
        # DONE-SHARED-FILES-AC02: the spec's own done files still keep the
        # end review (DONE-LEAN-AC01), with or without entries.
        own: dict[str, str | None] = {
            spec_rel(SPEC, "pr.md"): "# DEMO\n",
            spec_rel(SPEC, "changes/x.md"): "# X\n",
        }
        for name, make in (("no entries", self.reviewed_c), ("entries", self.with_entries)):
            with self.subTest(case=name):
                root = make()
                commit_files(root, own)
                self.assertTrue(self.at_head(root), name)

    def test_DONE_SHARED_FILES_AC02_own_spec_ac_edit_still_stale(self) -> None:
        # DONE-SHARED-FILES-AC02: B's own spec.md counts only with unchanged ACs.
        root = self.with_entries()
        own = (root / spec_rel(SPEC)).read_text("utf-8").replace("- **Then**", "- **Then** x", 1)
        commit_files(root, {spec_rel(SPEC): own})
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

    def test_DONE_SHARED_FILES_AC01_added_deleted_and_renamed_shared_files(self) -> None:
        # DONE-SHARED-FILES-AC01: adds, deletes and shared-to-shared renames.
        cases: dict[str, Any] = {
            "added": {spec_rel(OTHER, "changes/new.md"): "# New\n"},
            "deleted": {spec_rel(OTHER, "pr.md"): None},
            "renamed": (spec_rel(OTHER, "changes/a.md"), spec_rel(OTHER, "changes/b.md")),
        }
        for name, change in cases.items():
            with self.subTest(case=name):
                root, c = self.base()
                self.verifying(root, [proof_run("verify", PASS, c)])
                if isinstance(change, tuple):
                    rename(root, *change)
                else:
                    commit_files(root, change)
                _code, payload = self.skip_proven(root)
                self.assertEqual(payload.get("skipped"), "proven", name)

    def test_DONE_SHARED_FILES_AC01_own_done_files_keep_verify(self) -> None:
        # DONE-SHARED-FILES-AC01: the spec's own pr.md and change note too.
        root, c = self.base()
        self.verifying(root, [proof_run("verify", PASS, c)])
        own = {spec_rel(SPEC, "pr.md"): "# DEMO\n", spec_rel(SPEC, "changes/x.md"): "# X\n"}
        commit_files(root, {**shared_change(), **own})
        _code, payload = self.skip_proven(root)
        self.assertEqual(payload.get("skipped"), "proven", payload)

    def test_DONE_SHARED_FILES_AC01_other_review_sarif_keeps_verify(self) -> None:
        # DONE-SHARED-FILES-AC01 (amended 2026-12-24): another spec's review.sarif
        # is a shared batch file, so specs reviewed one after another stay proven.
        root, c = self.base()
        self.verifying(root, [proof_run("verify", PASS, c)])
        commit_files(root, {spec_rel(OTHER, "review.sarif"): '{"version": "2.1.0"}\n'})
        _code, payload = self.skip_proven(root)
        self.assertEqual(payload.get("skipped"), "proven", payload)
        self.assertNotIn(
            "done_verify_missing",
            self.done_codes({spec_rel(OTHER, "review.sarif"): '{"version": "2.1.0"}\n'}),
        )

    def test_DONE_SHARED_FILES_AC01_done_has_no_verify_refusal(self) -> None:
        # DONE-SHARED-FILES-AC01: no done_verify_missing after shared files.
        self.assertNotIn("done_verify_missing", self.done_codes({}))


class OtherFilesStaleVerifyAC02Test(VerifySide):
    """DONE-SHARED-FILES-AC02: every other file still makes the verify run stale."""

    def test_DONE_SHARED_FILES_AC02_skip_proven_runs_again(self) -> None:
        # DONE-SHARED-FILES-AC02: each other file with the shared change: the test runs.
        for name in STALE:
            with self.subTest(case=name):
                root, c = self.base()
                self.verifying(root, [proof_run("verify", PASS, c)])
                commit_files(root, {**shared_change(), **STALE[name]})
                code, payload = self.skip_proven(root)
                self.assertEqual(code, 0, payload)
                self.assertNotIn("skipped", payload)

    def test_DONE_SHARED_FILES_AC02_renames_across_the_shared_line(self) -> None:
        # DONE-SHARED-FILES-AC02: shared to other, and other to shared, even
        # with the user's diff.renames on.
        pr = spec_rel(OTHER, "pr.md")
        for old, new in (("src/x.py", pr), (pr, "docs/other.md")):
            with self.subTest(old=old, new=new):
                root, c = self.base()
                git(root, "config", "diff.renames", "true")
                self.verifying(root, [proof_run("verify", PASS, c)])
                if new == pr:  # free the shared path first
                    commit_files(root, {pr: None})
                rename(root, old, new)
                _code, payload = self.skip_proven(root)
                self.assertNotIn("skipped", payload, f"rename {old} kept the verify run")

    def test_DONE_SHARED_FILES_AC02_own_spec_md_does_not_keep_verify(self) -> None:
        # DONE-SHARED-FILES-AC02: B's own spec.md counts only for the review.
        root, c = self.base()
        self.verifying(root, [proof_run("verify", PASS, c)])
        own = (root / spec_rel(SPEC)).read_text("utf-8") + "\n- 2026-12-22: Done.\n"
        commit_files(root, {**shared_change(), spec_rel(SPEC): own})
        _code, payload = self.skip_proven(root)
        self.assertNotIn("skipped", payload)

    def test_DONE_SHARED_FILES_AC02_done_raises_verify_missing(self) -> None:
        # DONE-SHARED-FILES-AC02: a docs file with the shared change: done_verify_missing.
        self.assertIn("done_verify_missing", self.done_codes(STALE["progress"]))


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
            spec_rel(OTHER, "pr.md"): True,
            spec_rel(OTHER, "changes/y.md"): True,
            PROGRESS: False,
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
        # DONE-SHARED-FILES-AC03: a pr.md one folder below the project's
        # specs_dir counts; the same path deeper in the project does not.
        pr = spec_rel(OTHER, "pr.md")
        for rel, expected in ((f"app/{pr}", True), (f"app/x/{pr}", False)):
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
        commit_files(root, {spec_rel(OTHER, "pr.md"): "# P\n"})
        for commit in ("HEAD~1", "--output=x", None, "0" * 40):
            with self.subTest(commit=commit):
                self.assertFalse(self.fresh(root, commit))
