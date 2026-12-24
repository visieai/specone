"""Tests that the default review diff holds only the spec's own files (spec: REVIEW-SCOPE).

`findings scope` without `--task` and `--full` keeps a changed file when it
belongs to the spec under review or to no spec (AC02) and leaves out, and
counts, files changed only by other specs' commits (AC01). `--task` and
`--full` stay as they are (AC03).
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import portable_skill_text, spec_md, spec_rel
from tests.git_support import git, git_env
from tests.support import run_cli
from tests.test_findings_close import finding
from tests.test_full_diff import FullDiffCase
from tests.test_workflow import SPEC

OTHER = "OTHER"
LEFT_OUT_TEXT = "file(s) left out: changed only by other specs' commits"
SECRET_NAME = ".env.local"  # noqa: S105 (a fake secret file name, as in HARDENING tests)


class ScopeCase(FullDiffCase):
    """DEMO on `feat/demo`, with a second spec OTHER added by its own commit."""

    def two_specs(self) -> Path:
        root = self.branch()
        self.commit(root, {spec_rel(OTHER): spec_md(OTHER)}, f"docs({OTHER}): spec")
        return root

    def scope(self, root: Path, *extra: str) -> dict[str, Any]:
        code, payload = self.cli(root, "findings", "scope", SPEC, *extra)
        self.assertEqual(code, 0, payload)
        return payload

    def text(self, root: Path, *extra: str) -> str:
        _code, out, _err = run_cli(["findings", "scope", SPEC, *extra, "--root", str(root)])
        return str(out)

    def diff(self, root: Path, payload: dict[str, Any]) -> str:
        return (root / str(payload["diff_file"])).read_text("utf-8")


class KeepAC01Test(ScopeCase):
    """REVIEW-SCOPE-AC01: the default review diff keeps only the spec's files."""

    def test_REVIEW_SCOPE_AC01_other_specs_files_left_out_and_counted(self) -> None:
        # REVIEW-SCOPE-AC01: changed_files, diff_file and left_out, with and without --base.
        root = self.two_specs()
        self.commit(root, {"src/b.py": "y = 'other'\n"}, f"feat({OTHER}): b")
        self.commit(root, {"src/c.py": "c = 'mine'\n"}, f"feat({SPEC}): c")
        for extra in ((), ("--base", "main")):
            with self.subTest(extra=extra):
                payload = self.scope(root, *extra)
                self.assertIn("src/c.py", payload["changed_files"])
                self.assertNotIn("src/b.py", payload["changed_files"])
                self.assertEqual(payload["left_out"], 2)  # src/b.py and OTHER's spec.md
                diff = self.diff(root, payload)
                self.assertIn("'mine'", diff)
                self.assertNotIn("'other'", diff)

    def test_REVIEW_SCOPE_AC01_text_line_only_above_zero(self) -> None:
        # REVIEW-SCOPE-AC01: the text line names the count, and is absent at 0.
        root = self.two_specs()
        self.commit(root, {"src/b.py": "y = 2\n"}, f"feat({OTHER}): b")
        self.assertIn(f"2 {LEFT_OUT_TEXT}", self.text(root))
        (root / "src/new.py").write_text("n = 1\n", encoding="utf-8")
        self.assertNotIn(LEFT_OUT_TEXT, self.text(root, "--base", "HEAD"))

    def test_REVIEW_SCOPE_AC01_secret_files_listed_kept_or_not(self) -> None:
        # REVIEW-SCOPE-AC01: a secret file changed only by another spec is still listed.
        root = self.two_specs()
        self.commit(root, {SECRET_NAME: "TOKEN=x\n"}, f"feat({OTHER}): env")
        payload = self.scope(root)
        self.assertIn(SECRET_NAME, payload["secret_files"])
        self.assertNotIn(SECRET_NAME, payload["changed_files"])

    def test_REVIEW_SCOPE_AC01_zero_left_out_same_as_before(self) -> None:
        # REVIEW-SCOPE-AC01: with nothing left out, every changed file is listed.
        root = self.branch()
        self.commit(root, {"src/b.py": "y = 2\n"}, "work")
        payload = self.scope(root)
        self.assertEqual(payload["left_out"], 0)
        self.assertEqual(payload["changed_files"], ["src/b.py"])
        self.assert_schema(payload, "findings-scope-1")


class RulesAC02Test(ScopeCase):
    """REVIEW-SCOPE-AC02: which changed files are kept."""

    def kept(self, root: Path, rel: str) -> bool:
        return rel in self.scope(root)["changed_files"]

    def test_REVIEW_SCOPE_AC02_each_rule_keeps_a_file(self) -> None:
        # REVIEW-SCOPE-AC02: each mark keeps a file another spec's commit also changed.
        def entry(root: Path) -> None:
            path = root / spec_rel(SPEC)
            text = path.read_text("utf-8").replace(
                "owner: tester\n", "owner: tester\ncode: [lib/]\n"
            )
            self.commit(root, {spec_rel(SPEC): text, "lib/x.py": "x = 2\n"}, f"feat({OTHER}): x")

        def folder(root: Path) -> None:
            self.commit(root, {spec_rel(SPEC, "notes.txt"): "n\n"}, f"feat({OTHER}): x")

        def names_ac(root: Path) -> None:
            self.commit(root, {"lib/x.py": f"# {SPEC}_AC02\n"}, f"feat({OTHER}): x")

        def own_commit(root: Path) -> None:
            self.commit(root, {"lib/x.py": "x = 2\n"}, f"feat({OTHER}): x")
            self.commit(root, {"lib/x.py": "x = 3\n"}, f"fix({OTHER.lower()}, {SPEC.lower()}): x")

        def no_scope(root: Path) -> None:
            self.commit(root, {"lib/x.py": "x = 2\n"}, f"feat({OTHER}): x")
            self.commit(root, {"lib/x.py": "x = 3\n"}, "chore: x")

        def unknown_scope(root: Path) -> None:
            self.commit(root, {"lib/x.py": "x = 2\n"}, "feat(NOT-A-SPEC): x")

        def uncommitted(root: Path) -> None:
            self.commit(root, {"lib/x.py": "x = 2\n"}, f"feat({OTHER}): x")
            (root / "lib/x.py").write_text("x = 3\n", encoding="utf-8")

        def config(root: Path) -> None:
            text = (root / ".specone/config.toml").read_text("utf-8") + "\n# note\n"
            self.commit(root, {".specone/config.toml": text}, f"feat({OTHER}): x")

        def open_finding(root: Path) -> None:
            self.add(root, [finding(file="lib/x.py", line=1, evidence="x = 1")])
            self.commit(root, {"lib/x.py": "x = 2\n"}, f"feat({OTHER}): x")

        cases = {
            "entry": (entry, "lib/x.py"),
            "folder": (folder, spec_rel(SPEC, "notes.txt")),
            "names_ac": (names_ac, "lib/x.py"),
            "own_commit": (own_commit, "lib/x.py"),
            "no_scope": (no_scope, "lib/x.py"),
            "unknown_scope": (unknown_scope, "lib/x.py"),
            "uncommitted": (uncommitted, "lib/x.py"),
            "config": (config, ".specone/config.toml"),
            "open_finding": (open_finding, "lib/x.py"),
        }
        for name, (change, rel) in cases.items():
            with self.subTest(rule=name):
                root = self.two_specs()
                self.commit(root, {"lib/x.py": "x = 1\n"}, "chore: lib")
                git(root, "branch", "-f", "main", "HEAD")  # the review starts here
                change(root)
                self.assertTrue(self.kept(root, rel))

    def test_REVIEW_SCOPE_AC02_merge_conflict_fix_kept(self) -> None:
        # REVIEW-SCOPE-AC02: a merge's own conflict resolution is kept.
        root = self.two_specs()
        self.commit(root, {"lib/x.py": "x = 1\n"}, f"feat({OTHER}): x")
        git(root, "branch", "-f", "main", "HEAD")
        git(root, "checkout", "-q", "-b", "side")
        self.commit(root, {"lib/x.py": "x = 'side'\n"}, f"feat({OTHER}): side")
        git(root, "checkout", "-q", "feat/demo")
        self.commit(root, {"lib/x.py": "x = 'demo'\n"}, f"feat({OTHER}): demo")
        merge = ["git", "merge", "-q", "side", "--no-edit"]
        subprocess.run(merge, cwd=root, env=git_env(), capture_output=True, check=False)
        (root / "lib/x.py").write_text("x = 'fixed'\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", f"chore({OTHER}): merge side")
        self.assertTrue(self.kept(root, "lib/x.py"))

    def test_REVIEW_SCOPE_AC02_large_file_naming_ac_not_read(self) -> None:
        # REVIEW-SCOPE-AC02: a file over 8 MB counts as naming no AC ID.
        root = self.two_specs()
        big = f"# {SPEC}-AC01\n" + "x" * (8 * 1024 * 1024 + 10) + "\n"
        self.commit(root, {"lib/big.txt": big}, f"feat({OTHER}): big")
        self.assertFalse(self.kept(root, "lib/big.txt"))

    def test_REVIEW_SCOPE_AC02_git_failure_keeps_everything(self) -> None:
        # REVIEW-SCOPE-AC02: when a git call of the check fails, nothing is left out.
        from specone import secrets

        real = secrets.git

        def failing_log(root: Path, *args: str) -> bytes | None:
            return None if "log" in args else real(root, *args)

        root = self.two_specs()
        self.commit(root, {"src/b.py": "y = 2\n"}, f"feat({OTHER}): b")
        with mock.patch.object(secrets, "git", failing_log):
            payload = self.scope(root)
        self.assertEqual(payload["left_out"], 0)
        self.assertIn("src/b.py", payload["changed_files"])


class ModesAC03Test(ScopeCase):
    """REVIEW-SCOPE-AC03: other review modes stay as they are."""

    def test_REVIEW_SCOPE_AC03_task_and_full_list_every_file(self) -> None:
        # REVIEW-SCOPE-AC03: --task and --full keep every changed file, left_out 0.
        root = self.two_specs()
        self.commit(root, {"src/b.py": "y = 2\n"}, f"feat({OTHER}): b")
        self.commit(root, {"src/c.py": "c = 2\n"}, f"feat({SPEC}): c\n\nTask: 1.2")
        full = self.scope(root, "--full")
        self.assertIn("src/b.py", full["changed_files"])
        self.assertEqual(full["left_out"], 0)
        task = self.scope(root, "--task", "1.2")
        self.assertEqual(task["changed_files"], ["src/c.py"])
        self.assertEqual(task["left_out"], 0)

    def test_REVIEW_SCOPE_AC03_base_and_open_findings_unchanged(self) -> None:
        # REVIEW-SCOPE-AC03: base, base_from and open_findings are as before.
        root = self.two_specs()
        self.add(root, [finding(severity="minor")])
        self.commit(root, {"src/b.py": "y = 2\n"}, f"feat({OTHER}): b")
        payload = self.scope(root)
        self.assertEqual(payload["base_from"], "last_review")
        self.assertEqual([f["slug"] for f in payload["open_findings"]], ["bad-check"])

    def test_REVIEW_SCOPE_AC03_review_skill_tells_left_out(self) -> None:
        # REVIEW-SCOPE-AC03: the skill and its placed copy tell the left_out count.
        skill = Path(__file__).resolve().parents[2] / "skills" / "review" / "SKILL.md"
        for text in (skill.read_text("utf-8"), portable_skill_text("review")):
            self.assertIn("`left_out`", text)
