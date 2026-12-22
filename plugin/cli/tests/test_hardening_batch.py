"""Tests for HARDENING: renamed secrets, test loaders, review at done, lane by branch.

The project review items A12-A15 and FULL-DIFF F5, built as one spec.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tests.flow_support import spec_rel, write_state
from tests.git_support import git
from tests.support import run_cli
from tests.test_full_diff import SECRET_LINE, FullDiffCase
from tests.test_workflow import SPEC


class RenamesAC01Test(FullDiffCase):
    """HARDENING-AC01: renamed secret files stay out of review diffs."""

    def renamed(self, *, commit: bool) -> Path:
        root = self.repo()
        self.commit(root, {".env.local": SECRET_LINE + "\n"}, "secret on main")
        git(root, "checkout", "-q", "-b", "feat/demo")
        git(root, "mv", ".env.local", "notes.txt")
        if commit:
            git(root, "commit", "-q", "-m", "rename")
        self.commit(root, {"src/a.py": "x = 9\n"}, "feat(DEMO): a\n\nTask: 1.1")
        return root

    def check(self, payload: dict[str, Any], root: Path) -> None:
        self.assertIn(".env.local", payload["secret_files"], payload)
        self.assertIn("notes.txt", payload["secret_files"], payload)
        if payload["diff_file"]:
            text = (root / payload["diff_file"]).read_text("utf-8")
            self.assertNotIn("sk-live-0123456789abcdef", text)

    def test_HARDENING_AC01_committed_rename_every_scope(self) -> None:
        # HARDENING-AC01
        root = self.renamed(commit=True)
        for args in ((), ("--full",), ("--base", "main")):
            with self.subTest(args=args):
                code, payload = self.cli(root, "findings", "scope", SPEC, *args)
                self.assertEqual(code, 0, payload)
                self.check(payload, root)

    def test_HARDENING_AC01_task_scope(self) -> None:
        # HARDENING-AC01: a task's own commits.
        root = self.repo()
        self.commit(root, {".env.local": SECRET_LINE + "\n"}, "secret on main")
        git(root, "checkout", "-q", "-b", "feat/demo")
        git(root, "mv", ".env.local", "notes.txt")
        (root / "src" / "a.py").write_text("x = 8\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "feat(DEMO): move\n\nTask: 1.1")
        code, payload = self.cli(root, "findings", "scope", SPEC, "--task", "1.1")
        self.assertEqual(code, 0, payload)
        self.check(payload, root)

    def test_HARDENING_AC01_staged_rename(self) -> None:
        # HARDENING-AC01: an uncommitted (staged) rename.
        root = self.repo()
        self.commit(root, {".env.local": SECRET_LINE + "\n"}, "secret on main")
        git(root, "checkout", "-q", "-b", "feat/demo")
        git(root, "mv", ".env.local", "notes.txt")
        code, payload = self.cli(root, "findings", "scope", SPEC, "--full")
        self.assertEqual(code, 0, payload)
        self.check(payload, root)


class CopiesAC01Test(RenamesAC01Test):
    """HARDENING-AC01: copies of an unchanged secret file, committed or staged."""

    def copied(self, *, commit: bool) -> Path:
        root = self.repo()
        self.commit(root, {".env.local": SECRET_LINE + "\n"}, "secret on main")
        git(root, "checkout", "-q", "-b", "feat/demo")
        (root / "notes.txt").write_text(SECRET_LINE + "\n", encoding="utf-8")
        git(root, "add", "notes.txt")
        if commit:
            git(root, "commit", "-q", "-m", "copy")
        return root

    def check_copy(self, payload: dict[str, Any], root: Path) -> None:
        self.assertIn("notes.txt", payload["secret_files"], payload)
        self.assertIn(".env.local", payload["secret_files"], payload)
        if payload["diff_file"]:
            text = (root / payload["diff_file"]).read_text("utf-8")
            self.assertNotIn("sk-live-0123456789abcdef", text)

    def test_HARDENING_AC01_committed_copy(self) -> None:
        # HARDENING-AC01
        root = self.copied(commit=True)
        for args in ((), ("--full",)):
            with self.subTest(args=args):
                code, payload = self.cli(root, "findings", "scope", SPEC, *args)
                self.assertEqual(code, 0, payload)
                self.check_copy(payload, root)

    def test_HARDENING_AC01_task_copy_and_empty_files(self) -> None:
        # HARDENING-AC01: a copy in a task's commits; an empty secret file never
        # makes an ordinary empty file look like a copy.
        root = self.repo()
        self.commit(root, {".env.local": SECRET_LINE + "\n", ".env.empty": ""}, "secrets")
        git(root, "checkout", "-q", "-b", "feat/demo")
        self.commit(
            root,
            {"notes.txt": SECRET_LINE + "\n", "src/__init__.py": ""},
            "feat(DEMO): copy\n\nTask: 1.1",
        )
        code, payload = self.cli(root, "findings", "scope", SPEC, "--task", "1.1")
        self.assertEqual(code, 0, payload)
        self.check_copy(payload, root)
        self.assertNotIn("src/__init__.py", payload["secret_files"])

    def test_HARDENING_AC01_staged_copy_and_rename_normal_scope(self) -> None:
        # HARDENING-AC01: uncommitted changes in the normal scope.
        root = self.copied(commit=False)
        code, payload = self.cli(root, "findings", "scope", SPEC)
        self.assertEqual(code, 0, payload)
        self.check_copy(payload, root)
        root = self.renamed(commit=False)
        code, payload = self.cli(root, "findings", "scope", SPEC)
        self.assertEqual(code, 0, payload)
        self.check(payload, root)


class UntrackedCopyAC01Test(FullDiffCase):
    """HARDENING-AC01: a copy of an ignored secret file."""

    def test_HARDENING_AC01_ignored_secret_copied(self) -> None:
        # HARDENING-AC01: the spec's own example, uncommitted.
        root = self.branch()
        (root / ".gitignore").write_text(".env\n", encoding="utf-8")
        git(root, "add", ".gitignore")
        git(root, "commit", "-q", "-m", "ignore")
        (root / ".env").write_text(SECRET_LINE + "\n", encoding="utf-8")
        (root / "notes.txt").write_text(SECRET_LINE + "\n", encoding="utf-8")
        for args in ((), ("--full",)):
            with self.subTest(args=args):
                code, payload = self.cli(root, "findings", "scope", SPEC, *args)
                self.assertEqual(code, 0, payload)
                self.assertIn("notes.txt", payload["secret_files"], payload)
                if payload["diff_file"]:
                    text = (root / payload["diff_file"]).read_text("utf-8")
                    self.assertNotIn("sk-live-0123456789abcdef", text)


class LoadersAC02Test(FullDiffCase):
    """HARDENING-AC02: ignored files a test runner loads are reported."""

    def implementing(self) -> Path:
        root = self.branch()
        write_state(root, SPEC, state="implementing")
        (root / ".gitignore").write_text(
            "conftest.py\n.venv/\ntests/__init__.py\n", encoding="utf-8"
        )
        git(root, "add", ".gitignore")
        git(root, "commit", "-q", "-m", "ignore")
        return root

    def test_HARDENING_AC02_ignored_loaders_listed(self) -> None:
        # HARDENING-AC02
        root = self.implementing()
        (root / "conftest.py").write_text("x = 1\n", encoding="utf-8")
        (root / "tests").mkdir(exist_ok=True)
        (root / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (root / ".venv" / "lib").mkdir(parents=True)
        (root / ".venv" / "lib" / "conftest.py").write_text("y = 1\n", encoding="utf-8")
        code, payload = self.cli(root, "testrun", SPEC, "--phase", "green", "--cmd", "true")
        self.assertEqual(code, 0, payload)
        run = payload["run"]
        self.assertEqual(sorted(run["ignored_loaders"]), ["conftest.py", "tests/__init__.py"])
        _code, out, _err = run_cli(
            ["testrun", SPEC, "--phase", "green", "--cmd", "true", "--root", str(root)]
        )
        self.assertIn("conftest.py", out)
        self.assertIn("ignored", out)

    def test_HARDENING_AC02_ignored_folder_loader(self) -> None:
        # HARDENING-AC02: an ignored folder other than a virtual environment,
        # node_modules or build output is looked into.
        root = self.implementing()
        (root / ".gitignore").write_text("local/\nnode_modules/\n", encoding="utf-8")
        git(root, "add", ".gitignore")
        git(root, "commit", "-q", "-m", "ignore folders")
        (root / "local").mkdir()
        (root / "local" / "conftest.py").write_text("x = 1\n", encoding="utf-8")
        (root / "node_modules" / "pkg").mkdir(parents=True)
        (root / "node_modules" / "pkg" / "jest.config.js").write_text("", encoding="utf-8")
        code, payload = self.cli(root, "testrun", SPEC, "--phase", "green", "--cmd", "true")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["run"]["ignored_loaders"], ["local/conftest.py"])
        (root / ".gitignore").write_text("local/\nnode_modules/\nout/\n", encoding="utf-8")
        git(root, "add", ".gitignore")
        git(root, "commit", "-q", "-m", "ignore out")
        (root / "out").mkdir()
        (root / "out" / "conftest.py").write_text("y = 1\n", encoding="utf-8")
        code, payload = self.cli(root, "testrun", SPEC, "--phase", "green", "--cmd", "true")
        self.assertIn("out/conftest.py", payload["run"]["ignored_loaders"])

    def test_HARDENING_AC02_none_without_loaders(self) -> None:
        # HARDENING-AC02
        root = self.implementing()
        code, payload = self.cli(root, "testrun", SPEC, "--phase", "green", "--cmd", "true")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["run"].get("ignored_loaders", []), [])


class ReviewHelpers(FullDiffCase):
    """Review helpers for HARDENING-AC03 and DONE-LEAN-AC01; defines no tests."""

    def reviewed(self) -> Path:
        root = self.branch()
        self.commit(root, {"src/a.py": "x = 4\n"})
        self.add(root, [], lens="spec-compliance")
        self.add(root, [], lens="security")
        self.assertTrue(self.at_head(root))
        return root

    def at_head(self, root: Path) -> bool:
        from specone.project import load_project
        from specone.state import find_spec
        from specone.workflow import review_at_head

        project = load_project(str(root))
        ok, _why = review_at_head(project, find_spec(project, SPEC))
        return ok

    def spec_changed(self, root: Path) -> bool:
        _code, payload = self.cli(root, "findings", "scope", SPEC)
        return bool(payload["spec_changed"])


class ReviewHashAC03Test(ReviewHelpers):
    """HARDENING-AC03: the done step's own edits keep the review current."""

    def test_HARDENING_AC03_history_edit_keeps_review(self) -> None:
        # HARDENING-AC03
        root = self.reviewed()
        sarif = json.loads((root / spec_rel(SPEC, "review.sarif")).read_text("utf-8"))
        self.assertIn("ac_sha256", sarif["runs"][0]["properties"]["last_review"])
        spec_path = root / spec_rel(SPEC)
        text = spec_path.read_text("utf-8")
        spec_path.write_text(text + "\n- 2026-12-07: Done.\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "done edits")
        self.assertTrue(self.at_head(root))
        self.assertFalse(self.spec_changed(root))

    def test_HARDENING_AC03_ac_edit_still_stale(self) -> None:
        # HARDENING-AC03
        root = self.reviewed()
        spec_path = root / spec_rel(SPEC)
        text = spec_path.read_text("utf-8")
        spec_path.write_text(text.replace("- **Then**", "- **Then** now", 1), encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "ac edit")
        self.assertFalse(self.at_head(root))
        self.assertTrue(self.spec_changed(root))


class ReviewHashMoreAC03Test(ReviewHelpers):
    """HARDENING-AC03: wrapped AC lines, test fields and older reviews."""

    def edit(self, root: Path, old: str, new: str) -> None:
        spec_path = root / spec_rel(SPEC)
        text = spec_path.read_text("utf-8")
        self.assertIn(old, text)
        spec_path.write_text(text.replace(old, new, 1), encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "edit")

    def test_HARDENING_AC03_test_field_edit_is_stale(self) -> None:
        # HARDENING-AC03
        root = self.reviewed()
        self.edit(root, "owner: tester\n", "owner: tester\ntest: make check\n")
        self.assertFalse(self.at_head(root))

    def test_HARDENING_AC03_wrapped_line_edit_is_stale(self) -> None:
        # HARDENING-AC03: a line inside an AC that does not start with a keyword.
        root = self.reviewed()
        spec_path = root / spec_rel(SPEC)
        text = spec_path.read_text("utf-8")
        marker = "- **Then**"
        index = text.index(marker)
        end = text.index("\n", index)
        spec_path.write_text(text[:end] + "\n  plus a wrapped line" + text[end:], encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "wrap")
        self.assertFalse(self.at_head(root))

    def test_HARDENING_AC03_heading_case_and_fenced_heading(self) -> None:
        # HARDENING-AC03: the section is found as the spec parser finds it.
        root = self.reviewed()
        self.edit(root, "## Acceptance criteria", "## Acceptance Criteria")
        self.assertTrue(self.at_head(root))  # a heading case change is not an AC change
        spec_path = root / spec_rel(SPEC)
        text = spec_path.read_text("utf-8")
        marker = "- **Then**"
        end = text.index("\n", text.index(marker))
        fence = "\n\n```\n## not a heading\n```\n"
        spec_path.write_text(text[:end] + fence + text[end:], encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "fence")
        self.assertFalse(self.at_head(root))
        text = spec_path.read_text("utf-8").replace("## not a heading", "## still not one")
        spec_path.write_text(text, encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "fence edit")
        self.assertFalse(self.at_head(root))

    def test_HARDENING_AC03_older_review_keeps_whole_file_check(self) -> None:
        # HARDENING-AC03: a review without ac_sha256.
        root = self.reviewed()
        sarif_path = root / spec_rel(SPEC, "review.sarif")
        sarif = json.loads(sarif_path.read_text("utf-8"))
        sarif["runs"][0]["properties"]["last_review"].pop("ac_sha256")
        sarif_path.write_text(json.dumps(sarif), encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "old review")
        spec_path = root / spec_rel(SPEC)
        spec_path.write_text(spec_path.read_text("utf-8") + "\n- note\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "history")
        self.assertFalse(self.at_head(root))


class DoneFilesAC01Test(ReviewHelpers):
    """DONE-LEAN-AC01: done-step files do not make the end review stale."""

    PATTERN = ".specone/knowledge/apps/app/patterns/demo.md"

    def done_files(self, root: Path) -> dict[str, str]:
        """The files the done step writes, with the spec's History edited."""
        spec_text = (root / spec_rel(SPEC)).read_text("utf-8")
        return {
            spec_rel(SPEC): spec_text + "\n- 2026-12-12: Done.\n",
            spec_rel(SPEC, "pr.md"): "# DEMO\n\nSummary.\n",
            spec_rel(SPEC, "changes/2026-12-12-demo.md"): "# Change\n",
            spec_rel(SPEC, "metrics.json"): '{"turns": 3}\n',
            self.PATTERN: "## How we demo\n",
        }

    def done_codes(self, root: Path) -> list[str]:
        """Requests `verifying -> done` and returns the refusal codes."""
        write_state(root, SPEC, state="verifying")
        _code, payload = self.cli(root, "state", "set", SPEC, "done")
        return [r["code"] for r in payload.get("refusals", [])]

    def test_DONE_LEAN_AC01_pr_md_commit_keeps_review(self) -> None:
        # DONE-LEAN-AC01
        root = self.reviewed()
        self.commit(root, {spec_rel(SPEC, "pr.md"): "# DEMO\n"}, "pr")
        self.assertTrue(self.at_head(root), "a pr.md commit made the review stale")

    def test_DONE_LEAN_AC01_change_note_commit_keeps_review(self) -> None:
        # DONE-LEAN-AC01
        root = self.reviewed()
        self.commit(root, {spec_rel(SPEC, "changes/x.md"): "# Change\n"}, "note")
        self.assertTrue(self.at_head(root), "a changes/x.md commit made the review stale")

    def test_DONE_LEAN_AC01_all_done_files_keep_review(self) -> None:
        # DONE-LEAN-AC01: spec History, pr.md, change note, state, metrics, pattern.
        root = self.reviewed()
        self.commit(root, self.done_files(root), "done files")
        write_state(root, SPEC, state="verifying")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "state")
        self.assertTrue(self.at_head(root), "done-step files made the review stale")

    def test_DONE_LEAN_AC01_done_move_has_no_review_refusal(self) -> None:
        # DONE-LEAN-AC01: the move to done does not raise done_review_missing.
        root = self.reviewed()
        self.commit(root, self.done_files(root), "done files")
        self.assertNotIn("done_review_missing", self.done_codes(root))

    def test_DONE_LEAN_AC01_records_and_pattern_keep_review(self) -> None:
        # DONE-LEAN-AC01: state, metrics and the pattern file (exempt before).
        root = self.reviewed()
        files = {spec_rel(SPEC, "metrics.json"): "{}\n", self.PATTERN: "## p\n"}
        self.commit(root, files, "records")
        write_state(root, SPEC, state="verifying")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "state")
        self.assertTrue(self.at_head(root))

    def test_DONE_LEAN_AC01_src_file_still_stale(self) -> None:
        # DONE-LEAN-AC01: any other changed file still makes the review stale.
        root = self.reviewed()
        files = self.done_files(root)
        files["src/b.py"] = "y = 9\n"
        self.commit(root, files, "done files and code")
        self.assertFalse(self.at_head(root))
        self.assertIn("done_review_missing", self.done_codes(root))

    def test_DONE_LEAN_AC01_ac_edit_with_pr_md_still_stale(self) -> None:
        # DONE-LEAN-AC01: a changed AC still makes the review stale.
        root = self.reviewed()
        files = self.done_files(root)
        files[spec_rel(SPEC)] = files[spec_rel(SPEC)].replace("- **Then**", "- **Then** now", 1)
        self.commit(root, files, "ac edit")
        self.assertFalse(self.at_head(root))

    def test_DONE_SHARED_FILES_AC02_other_spec_pr_md_follows_review_reuse(self) -> None:
        # DONE-SHARED-FILES-AC02: the end review follows REVIEW-REUSE-AC03
        # only; for a spec with no code or tests entries another spec's
        # pr.md is a change, so the review is stale.
        root = self.reviewed()
        self.commit(root, {spec_rel("OTHER", "pr.md"): "# OTHER\n"}, "other pr")
        self.assertFalse(self.at_head(root))

    def test_DONE_LEAN_AC01_non_md_change_file_still_stale(self) -> None:
        # DONE-LEAN-AC01: only changes/*.md is a done-step file.
        root = self.reviewed()
        self.commit(root, {spec_rel(SPEC, "changes/x.py"): "x = 1\n"}, "not a note")
        self.assertFalse(self.at_head(root))


class LaneBranchAC04Test(FullDiffCase):
    """HARDENING-AC04: the quick-lane count sees the spec's branch."""

    def test_HARDENING_AC04_branch_counted_from_main(self) -> None:
        # HARDENING-AC04
        root = self.branch()
        write_state(root, SPEC, state="implementing", lane="quick")
        self.commit(root, {"src/n1.py": "1\n", "src/n2.py": "2\n", "src/n3.py": "3\n"})
        on_branch = self.max_files(root)
        git(root, "checkout", "-q", "main")
        (root / "src" / "other.py").write_text("z = 1\n", encoding="utf-8")  # main's own work
        self.assertEqual(self.max_files(root), on_branch)
        self.assertEqual(on_branch, 3)

    def max_files(self, root: Path) -> int | None:
        _code, payload = self.cli(root, "lane", SPEC, "quick", "--check")
        limit = next(x for x in payload["limits"] if x["limit"] == "quick.max_files")
        actual = limit["actual"]
        return actual if isinstance(actual, int) else None
