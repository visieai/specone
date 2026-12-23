"""Tests for reusing a review when a change leaves the spec's files alone (spec: REVIEW-REUSE).

`findings scope` reuses a spec's last end review when no file changed since
it is under the spec's `code` or `tests` entries or in its own folder (AC01),
except for the cases AC02 names; the done guard accepts the same review
through the same rule (AC03).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tests.flow_support import spec_md, spec_rel, write_state
from tests.git_support import git
from tests.support import run_cli
from tests.test_hardening_batch import ReviewHelpers
from tests.test_workflow import SPEC

REUSE_TEXT = "no change to this spec's files since the last review; reuse its result"
NOTHING_TEXT = "nothing changed since the last review; reuse its result"
SECRET_NAME = ".env.local"  # noqa: S105 (a fake secret file name, as in HARDENING tests)


OTHER = "OTHER"


class ReuseCase(ReviewHelpers):
    """DEMO with `code` and `tests` entries, reviewed by both lenses at commit C.

    A second spec OTHER exists, and later commits are OTHER's by default: a
    commit with no spec scope keeps its files in DEMO's review (REVIEW-SKIP-AC01).
    """

    def branch(self) -> Path:
        root = super().branch()
        super().commit(root, {spec_rel(OTHER): spec_md(OTHER)}, f"docs({OTHER}): spec")
        return root

    def commit(
        self, root: Path, files: dict[str, str], message: str = f"feat({OTHER}): work"
    ) -> str:
        return super().commit(root, files, message)

    def reviewed_b(self, code: str = "[src/a.py]", tests: str | None = "[tests/t.py]") -> Path:
        """Writes the entries, commits, records both lenses and returns the root."""
        root = self.branch()
        extra = f"code: {code}\n" if code else ""
        extra += f"tests: {tests}\n" if tests else ""
        self.set_front(root, extra)
        self.commit(root, {"lib/c.py": "c = 1\n"}, "entries")
        self.add(root, [], lens="spec-compliance")
        self.add(root, [], lens="security")
        return root

    def set_front(self, root: Path, extra: str) -> None:
        path = root / spec_rel(SPEC)
        text = path.read_text("utf-8")
        path.write_text(text.replace("owner: tester\n", f"owner: tester\n{extra}", 1), "utf-8")

    def scope(self, root: Path, *extra: str) -> dict[str, Any]:
        code, payload = self.cli(root, "findings", "scope", SPEC, *extra)
        self.assertEqual(code, 0, payload)
        return payload

    def reuse(self, root: Path, *extra: str) -> bool:
        return bool(self.scope(root, *extra)["reuse"])

    def text(self, root: Path) -> str:
        _code, out, _err = run_cli(["findings", "scope", SPEC, "--root", str(root)])
        return str(out)

    def done_refusals(self, root: Path) -> list[str]:
        write_state(root, SPEC, state="verifying")
        _code, payload = self.cli(root, "state", "set", SPEC, "done")
        return [r["code"] for r in payload.get("refusals", [])]


class ReuseAC01Test(ReuseCase):
    """REVIEW-REUSE-AC01: reuse when the change is outside the spec's files."""

    def test_REVIEW_REUSE_AC01_committed_change_elsewhere_reuses(self) -> None:
        # REVIEW-REUSE-AC01: a committed change to a file the spec does not own.
        root = self.reviewed_b()
        self.commit(root, {"src/b.py": "y = 2\n"})
        payload = self.scope(root)
        self.assertIs(payload["reuse"], True, payload)
        self.assertNotIn("src/b.py", payload["changed_files"])  # another spec's file
        self.assertEqual(payload["left_out"], 1)
        self.assertIn(REUSE_TEXT, self.text(root))

    def test_REVIEW_REUSE_AC01_uncommitted_and_untracked_elsewhere_reuse(self) -> None:
        # REVIEW-REUSE-AC01: working-tree changes count as changes too.
        root = self.reviewed_b()
        (root / "src/b.py").write_text("y = 3\n", encoding="utf-8")
        (root / "lib/new.py").write_text("n = 1\n", encoding="utf-8")
        payload = self.scope(root)
        self.assertIs(payload["reuse"], True, payload)
        self.assertTrue({"src/b.py", "lib/new.py"} <= set(payload["changed_files"]))

    def test_REVIEW_REUSE_AC01_nothing_changed_keeps_old_text(self) -> None:
        # REVIEW-REUSE-AC01: with no change at all, the text is today's.
        root = self.reviewed_b()
        self.assertTrue(self.reuse(root))
        self.assertIn(NOTHING_TEXT, self.text(root))

    def test_REVIEW_REUSE_AC01_entry_matching(self) -> None:
        # REVIEW-REUSE-AC01: a path, a folder with or without `/`, a glob, and a
        # plain entry naming a folder that no longer exists.
        cases: list[tuple[str, dict[str, str], bool]] = [
            ("[src/pkg/]", {"src/pkg/x.py": "x = 2\n"}, False),
            ("[src/pkg]", {"src/pkg/x.py": "x = 2\n"}, False),
            ("[src/pkg]", {"src/pkgx.py": "x = 2\n"}, True),
            ('["src/*.py"]', {"src/b.py": "y = 2\n"}, False),
            ('["src/*.py"]', {"lib/c.py": "c = 2\n"}, True),
            ("[src/a.py]", {"src/a.py.bak": "x\n"}, True),
        ]
        for code, change, reuse in cases:
            with self.subTest(code=code, change=change):
                root = self.branch()
                self.commit(root, {"src/pkg/x.py": "x = 1\n", "src/pkgx.py": "x = 1\n"}, "pkg")
                self.set_front(root, f"code: {code}\n")
                self.commit(root, {"lib/c.py": "c = 1\n"}, "entries")
                self.add(root, [], lens="spec-compliance")
                self.add(root, [], lens="security")
                self.commit(root, change)
                self.assertIs(self.reuse(root), reuse)

    def test_REVIEW_REUSE_AC01_plain_entry_of_a_deleted_folder(self) -> None:
        # REVIEW-REUSE-AC01: `src/gone` matches `src/gone/x.py` though the folder is gone.
        root = self.branch()
        self.commit(root, {"src/gone/x.py": "x = 1\n"}, "gone")
        self.set_front(root, "code: [src/gone]\n")
        self.commit(root, {"lib/c.py": "c = 1\n"}, "entries")
        self.add(root, [], lens="spec-compliance")
        self.add(root, [], lens="security")
        git(root, "rm", "-q", "-r", "src/gone")
        git(root, "commit", "-q", "-m", "delete")
        self.assertFalse((root / "src/gone").exists())
        self.assertIs(self.reuse(root), False)

    def test_REVIEW_REUSE_AC01_case_sensitive(self) -> None:
        # REVIEW-REUSE-AC01: `SRC/A.py` does not match `src/a.py`.
        root = self.reviewed_b(code="[SRC/A.py]")
        self.commit(root, {"src/a.py": "x = 9\n"})
        self.assertIs(self.reuse(root), True)

    def test_REVIEW_REUSE_AC01_done_files_in_own_folder_do_not_count(self) -> None:
        # REVIEW-REUSE-AC01: pr.md, changes/*.md and a History edit of spec.md.
        root = self.reviewed_b()
        spec_path = root / spec_rel(SPEC)
        history = spec_path.read_text("utf-8") + "\n- 2026-12-22: Done.\n"
        self.commit(
            root,
            {
                spec_rel(SPEC, "pr.md"): "# PR\n",
                spec_rel(SPEC, "changes/2026-12-22-demo.md"): "# Change\n",
                spec_rel(SPEC): history,
                "src/b.py": "y = 2\n",
            },
        )
        self.assertIs(self.reuse(root), True)


class NoReuseAC02Test(ReuseCase):
    """REVIEW-REUSE-AC02: no reuse when the spec's files or proof inputs change."""

    def test_REVIEW_REUSE_AC02_owned_or_folder_change(self) -> None:
        # REVIEW-REUSE-AC02: a change under `code`, under `tests`, or in the folder.
        for change in (
            {"src/a.py": "x = 2\n"},
            {"tests/t.py": "# changed\n"},
            {spec_rel(SPEC, "design.md"): "# Design\n\nmore\n"},
            {spec_rel(SPEC, "changes/notes.txt"): "text\n"},
            {".specone/config.toml": '[[apps]]\nname = "app"\npath = "."\ntest = "false"\n'},
        ):
            with self.subTest(change=list(change)):
                root = self.reviewed_b()
                self.commit(root, {"src/b.py": "y = 2\n", **change})
                self.assertIs(self.reuse(root), False)

    def test_REVIEW_REUSE_AC02_rename_reads_both_paths(self) -> None:
        # REVIEW-REUSE-AC02: a rename out of, or into, the spec's entries.
        for code, old, new in (
            ("[src/a.py]", "src/a.py", "lib/a.py"),
            ("[src/pkg/]", "lib/c.py", "src/pkg/c.py"),
        ):
            with self.subTest(old=old, new=new):
                root = self.reviewed_b(code=code)
                (root / new).parent.mkdir(parents=True, exist_ok=True)
                git(root, "mv", old, new)
                git(root, "commit", "-q", "-m", "rename")
                self.assertIs(self.reuse(root), False)

    def test_REVIEW_REUSE_AC02_secret_file_changed_renamed_or_copied(self) -> None:
        # REVIEW-REUSE-AC02: a secret file changed anywhere, renamed or copied voids reuse.
        for how in ("change", "rename", "copy"):
            with self.subTest(how=how):
                root = self.branch()
                self.commit(root, {f"deploy/{SECRET_NAME}": "TOKEN=x\n"}, "secret")
                self.set_front(root, "code: [src/a.py]\n")
                self.commit(root, {"lib/c.py": "c = 1\n"}, "entries")
                self.add(root, [], lens="spec-compliance")
                self.add(root, [], lens="security")
                if how == "change":
                    self.commit(root, {f"deploy/{SECRET_NAME}": "TOKEN=y\n"})
                elif how == "rename":
                    git(root, "mv", f"deploy/{SECRET_NAME}", "deploy/kept.txt")
                    git(root, "commit", "-q", "-m", "rename")
                else:
                    self.commit(root, {"deploy/kept.txt": "TOKEN=x\n"}, "copy")
                self.assertIs(self.reuse(root), False)

    def test_REVIEW_REUSE_AC02_entry_list_changed(self) -> None:
        # REVIEW-REUSE-AC02: `code` or `tests` differs from the one at C (ACs
        # unchanged). `tests` is a hashed test field, so it also reads as a
        # spec change; `code` is not.
        for old, new, spec_changed in (
            ("code: [src/a.py]", "code: [src/a.py, src/z.py]", False),
            ("tests: [tests/t.py]", "tests: [tests/t.py, tests/u.py]", True),
        ):
            with self.subTest(new=new):
                root = self.reviewed_b()
                path = root / spec_rel(SPEC)
                text = path.read_text("utf-8").replace(old, new)
                self.commit(root, {spec_rel(SPEC): text, "src/b.py": "y = 2\n"})
                self.assertIs(self.scope(root)["spec_changed"], spec_changed)
                self.assertIs(self.reuse(root), False)

    def test_REVIEW_REUSE_AC02_uncommitted_change_under_entry(self) -> None:
        # REVIEW-REUSE-AC02: an uncommitted change under an entry counts too.
        root = self.reviewed_b()
        self.commit(root, {"src/b.py": "y = 2\n"})
        (root / "tests").mkdir(parents=True, exist_ok=True)
        (root / "tests/t.py").write_text("# changed\n", encoding="utf-8")
        self.assertIs(self.reuse(root), False)

    def test_REVIEW_REUSE_AC02_ac_changed(self) -> None:
        # REVIEW-REUSE-AC02: B's ACs changed.
        root = self.reviewed_b()
        path = root / spec_rel(SPEC)
        text = path.read_text("utf-8").replace("- **Then**", "- **Then** now", 1)
        self.commit(root, {spec_rel(SPEC): text})
        self.assertIs(self.reuse(root), False)

    def test_REVIEW_REUSE_AC02_bad_entries(self) -> None:
        # REVIEW-REUSE-AC02: an empty, absolute or `..` entry turns reuse off.
        for code in ('[src/a.py, ""]', "[/abs/a.py]", "[../x.py]"):
            with self.subTest(code=code):
                root = self.reviewed_b(code=code)
                self.commit(root, {"src/b.py": "y = 2\n"})
                self.assertIs(self.reuse(root), False)

    def test_REVIEW_REUSE_AC02_no_last_review(self) -> None:
        # REVIEW-REUSE-AC02: there is no last review.
        root = self.branch()
        self.set_front(root, "code: [src/a.py]\n")
        self.commit(root, {"src/b.py": "y = 2\n"})
        self.assertIs(self.reuse(root), False)

    def test_REVIEW_REUSE_AC02_base_and_full_turn_reuse_off(self) -> None:
        # REVIEW-REUSE-AC02: `--base` and `--full` never reuse.
        root = self.reviewed_b()
        head = git(root, "rev-parse", "HEAD").strip()
        self.assertIs(self.reuse(root, "--base", head), False)
        self.commit(root, {"src/b.py": "y = 2\n"})
        self.assertIs(self.reuse(root, "--base", head), False)
        self.assertIs(self.reuse(root, "--full"), False)

    def test_REVIEW_REUSE_AC02_no_entries_reuse_by_kept_files(self) -> None:
        # REVIEW-REUSE-AC02 (amended by REVIEW-SKIP): no `code` and no `tests`:
        # another spec's change reuses, a commit with no scope does not.
        root = self.reviewed_b(code="", tests=None)
        self.assertIs(self.reuse(root), True)
        self.commit(root, {"src/b.py": "y = 2\n"})
        self.assertIs(self.reuse(root), True)
        self.commit(root, {"src/b.py": "y = 3\n"}, "work")
        self.assertIs(self.reuse(root), False)

    def test_REVIEW_REUSE_AC02_review_commit_gone(self) -> None:
        # REVIEW-REUSE-AC02: `git diff` from C fails (C no longer exists).
        root = self.reviewed_b()
        sarif_path = root / spec_rel(SPEC, "review.sarif")
        sarif = json.loads(sarif_path.read_text("utf-8"))
        props = sarif["runs"][0]["properties"]["last_review"]
        props["commit"] = "1" * 40
        props["lenses"] = {lens: "1" * 40 for lens in props.get("lenses", {})}
        sarif_path.write_text(json.dumps(sarif), encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "gone")
        self.assertIs(self.reuse(root), False)
        self.assertNotIn(REUSE_TEXT, self.text(root))


class DoneGuardAC03Test(ReuseCase):
    """REVIEW-REUSE-AC03: the done guard accepts a reusable review."""

    def test_REVIEW_REUSE_AC03_change_elsewhere_passes_done_guard(self) -> None:
        # REVIEW-REUSE-AC03: same answer as `findings scope`.
        root = self.reviewed_b()
        self.commit(root, {"src/b.py": "y = 2\n"})
        self.assertTrue(self.reuse(root))
        self.assertTrue(self.at_head(root))
        self.assertNotIn("done_review_missing", self.done_refusals(root))

    def test_REVIEW_REUSE_AC03_owned_change_refused(self) -> None:
        # REVIEW-REUSE-AC03: every AC02 case inside git still refuses.
        for change in ({"src/a.py": "x = 2\n"}, {".specone/config.toml": "# changed\n"}):
            with self.subTest(change=list(change)):
                root = self.reviewed_b()
                self.commit(root, change)
                self.assertFalse(self.at_head(root))
                self.assertIn("done_review_missing", self.done_refusals(root))

    def test_REVIEW_REUSE_AC03_each_lens_from_its_own_commit(self) -> None:
        # REVIEW-REUSE-AC03: the rule holds from each lens's recorded commit.
        root = self.branch()
        self.set_front(root, "code: [src/a.py]\n")
        self.commit(root, {"lib/c.py": "c = 1\n"}, "entries")
        self.add(root, [], lens="spec-compliance")
        self.commit(root, {"src/a.py": "x = 2\n"})
        self.add(root, [], lens="security")
        self.commit(root, {"src/b.py": "y = 2\n"})
        self.assertFalse(self.at_head(root))

    def test_REVIEW_REUSE_AC03_one_lens_missing(self) -> None:
        # REVIEW-REUSE-AC03: both lenses must be recorded.
        root = self.branch()
        self.set_front(root, "code: [src/a.py]\n")
        self.commit(root, {"lib/c.py": "c = 1\n"}, "entries")
        self.add(root, [], lens="security")
        self.commit(root, {"src/b.py": "y = 2\n"})
        self.assertFalse(self.at_head(root))

    def test_REVIEW_REUSE_AC03_dirty_lens_refused(self) -> None:
        # REVIEW-REUSE-AC03: a lens in `dirty_lenses` does not count, even when
        # the later change is outside the spec's files.
        root = self.branch()
        self.set_front(root, "code: [src/a.py]\n")
        self.commit(root, {"lib/c.py": "c = 1\n"}, "entries")
        self.add(root, [], lens="spec-compliance")
        (root / "lib/c.py").write_text("c = 5\n", encoding="utf-8")
        self.add(root, [], lens="security")
        self.commit(root, {"lib/c.py": "c = 5\n"})
        self.assertFalse(self.at_head(root))

    def test_REVIEW_REUSE_AC03_uncommitted_feature_file_still_refused(self) -> None:
        # REVIEW-REUSE-AC03: CLI-WORKFLOW-AC03's dirty-tree refusal stays.
        root = self.reviewed_b()
        self.commit(root, {"src/b.py": "y = 2\n"})
        (root / "lib/c.py").write_text("c = 5\n", encoding="utf-8")
        refusals = self.done_refusals(root)
        self.assertIn("done_uncommitted", refusals)
        self.assertNotIn("done_review_missing", refusals)
