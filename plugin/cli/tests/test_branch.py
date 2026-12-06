"""`specone branch`: the spec's build branch (CLI-WORKFLOW-AC09)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import json_out, spec_md, spec_rel, write_state
from tests.git_support import commit_all, git

SPEC = "CART-TOTAL"


class BranchAC09Test(unittest.TestCase):
    """CLI-WORKFLOW-AC09: feat/ or fix/ branch, chosen and switched by the CLI."""

    def project(self, history: list[dict[str, Any]] | None = None) -> Path:
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        git(root, "init", "-q", "-b", "main")
        (root / ".specone").mkdir()
        (root / ".specone" / "config.toml").write_text('specs_dir = "specs/features"\n')
        spec = root / spec_rel(SPEC)
        spec.parent.mkdir(parents=True)
        spec.write_text(spec_md(SPEC), encoding="utf-8")
        write_state(root, SPEC, state="planned", history=history or [])
        commit_all(root, "init")
        return root

    def branch(self, root: Path, *extra: str) -> tuple[int, dict[str, Any]]:
        return json_out(["branch", SPEC, *extra, "--root", str(root)])

    def current(self, root: Path) -> str:
        return git(root, "branch", "--show-current")

    def test_CLI_WORKFLOW_AC09_new_feature_gets_feat_branch(self) -> None:
        root = self.project()
        (root / "notes.txt").write_text("mine\n")
        (root / spec_rel(SPEC, "design.md")).write_text("plan\n")
        code, dry = self.branch(root, "--dry-run")
        self.assertEqual(code, 0, dry)
        self.assertEqual((dry["branch"], dry["action"]), ("feat/cart-total", "create"))
        self.assertEqual(self.current(root), "main")
        code, out = self.branch(root)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.current(root), "feat/cart-total")
        self.assertEqual(out["user_paths"], ["notes.txt"])
        self.assertEqual(out["spec_paths"], [spec_rel(SPEC, "design.md")])
        self.assertTrue((root / "notes.txt").exists())
        code, again = self.branch(root)
        self.assertEqual(again["action"], "stay")

    def test_CLI_WORKFLOW_AC09_fix_note_gets_fix_branch(self) -> None:
        history = [
            {"from": "approved", "to": "done", "by": "a", "at": "1", "note": "done"},
            {"from": "done", "to": "draft", "by": "a", "at": "2", "note": "fix: total wrong"},
        ]
        code, out = self.branch(self.project(history), "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["branch"], "fix/cart-total")

    def test_CLI_WORKFLOW_AC09_fix_prefers_its_branch_when_both_exist(self) -> None:
        history = [
            {"from": "approved", "to": "done", "by": "a", "at": "1", "note": "done"},
            {"from": "done", "to": "draft", "by": "a", "at": "2", "note": "fix: total wrong"},
        ]
        root = self.project(history)
        git(root, "branch", "feat/cart-total")
        git(root, "branch", "fix/cart-total")
        code, out = self.branch(root, "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["branch"], "fix/cart-total")

    def test_CLI_WORKFLOW_AC09_existing_and_merged_branches(self) -> None:
        root = self.project()
        git(root, "branch", "specone/cart-total")  # an older specone branch, merged
        code, out = self.branch(root)
        self.assertEqual(code, 0, out)
        self.assertEqual((out["branch"], out["action"]), ("specone/cart-total", "reset"))
        git(root, "switch", "-q", "main")
        (root / "a.txt").write_text("x\n")
        commit_all(root, "main moves on")
        git(root, "switch", "-q", "specone/cart-total")
        (root / "b.txt").write_text("y\n")
        commit_all(root, "work on the branch")
        git(root, "switch", "-q", "main")
        code, out = self.branch(root)
        self.assertEqual((out["branch"], out["action"]), ("specone/cart-total", "switch"))

    def test_CLI_WORKFLOW_AC09_outside_git_exits_1(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / ".specone").mkdir()
        (root / ".specone" / "config.toml").write_text('specs_dir = "specs/features"\n')
        spec = root / spec_rel(SPEC)
        spec.parent.mkdir(parents=True)
        spec.write_text(spec_md(SPEC), encoding="utf-8")
        code, out = self.branch(root)
        self.assertEqual(code, 1, out)
        self.assertIn("git", out["error"])
