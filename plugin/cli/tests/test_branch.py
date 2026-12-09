"""`specone branch`: the spec's build branch (CLI-WORKFLOW-AC09, BRANCH-BASE-AC01)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import json_out, read_state, spec_md, spec_rel, write_state
from tests.git_support import commit_all, git
from tests.schema_check import check, load_schema

SPEC = "CART-TOTAL"


class _BranchProject(unittest.TestCase):
    """A temp git project with one spec, shared by the branch tests."""

    def project(
        self,
        history: list[dict[str, Any]] | None = None,
        *,
        commit: bool = True,
        **fields: Any,
    ) -> Path:
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        git(root, "init", "-q", "-b", "main")
        (root / ".specone").mkdir()
        (root / ".specone" / "config.toml").write_text('specs_dir = "specs/features"\n')
        spec = root / spec_rel(SPEC)
        spec.parent.mkdir(parents=True)
        spec.write_text(spec_md(SPEC), encoding="utf-8")
        write_state(root, SPEC, state="planned", history=history or [], **fields)
        if commit:
            commit_all(root, "init")
        return root

    def branch(self, root: Path, *extra: str) -> tuple[int, dict[str, Any]]:
        return json_out(["branch", SPEC, *extra, "--root", str(root)])

    def current(self, root: Path) -> str:
        return git(root, "branch", "--show-current")


class BranchAC09Test(_BranchProject):
    """CLI-WORKFLOW-AC09: feat/ or fix/ branch, chosen and switched by the CLI."""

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


class BranchBaseAC01Test(_BranchProject):
    """BRANCH-BASE-AC01: create and reset record the commit the branch started from."""

    def head(self, root: Path) -> str:
        return git(root, "rev-parse", "HEAD")

    def stored(self, root: Path) -> Any:
        return read_state(root, SPEC).get("branch_base")

    def test_BRANCH_BASE_AC01_create_records_full_head_hash(self) -> None:
        root = self.project()
        start = self.head(root)
        self.assertEqual(len(start), 40)
        code, out = self.branch(root)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["action"], "create")
        self.assertEqual(self.current(root), "feat/cart-total")
        self.assertEqual(self.stored(root), start, "state.json lacks branch_base")
        self.assertEqual(out.get("branch_base"), start, "output lacks branch_base")

    def test_BRANCH_BASE_AC01_reset_records_head_at_that_moment(self) -> None:
        root = self.project(branch_base="0" * 40)
        git(root, "branch", "specone/cart-total")  # an older, merged branch
        (root / "a.txt").write_text("main moves on\n")
        start = commit_all(root, "main moves on")
        code, out = self.branch(root)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["action"], "reset")
        self.assertEqual(self.stored(root), start, "reset did not record the current HEAD")
        self.assertEqual(out.get("branch_base"), start)

    def test_BRANCH_BASE_AC01_dry_run_records_nothing(self) -> None:
        root = self.project()
        before = read_state(root, SPEC)
        code, out = self.branch(root, "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["action"], "create")
        self.assertEqual(read_state(root, SPEC), before)
        self.assertNotIn("branch_base", read_state(root, SPEC))
        self.assertIn("branch_base", out, "output lacks branch_base")
        self.assertIsNone(out["branch_base"])

    def test_BRANCH_BASE_AC01_switch_and_stay_keep_stored_value(self) -> None:
        root = self.project()
        code, out = self.branch(root)
        self.assertEqual(code, 0, out)
        start = self.head(root)
        self.assertEqual(self.stored(root), start, "create did not record branch_base")
        commit_all(root, "state with branch_base")
        (root / "b.txt").write_text("work\n")
        commit_all(root, "work on the branch")
        code, out = self.branch(root)
        self.assertEqual((code, out["action"]), (0, "stay"), out)
        self.assertEqual(self.stored(root), start)
        self.assertEqual(out.get("branch_base"), start)
        git(root, "switch", "-q", "main")
        (root / "c.txt").write_text("main\n")
        commit_all(root, "main moves on")
        code, out = self.branch(root)
        self.assertEqual((code, out["action"]), (0, "switch"), out)
        self.assertEqual(self.stored(root), start)
        self.assertEqual(out.get("branch_base"), start)

    def test_BRANCH_BASE_AC01_switch_keeps_missing_value_missing(self) -> None:
        root = self.project()
        git(root, "branch", "feat/cart-total")
        git(root, "switch", "-q", "feat/cart-total")
        (root / "b.txt").write_text("work\n")
        commit_all(root, "work on the branch")
        git(root, "switch", "-q", "main")
        code, out = self.branch(root)
        self.assertEqual((code, out["action"]), (0, "switch"), out)
        self.assertNotIn("branch_base", read_state(root, SPEC))
        self.assertIn("branch_base", out, "output lacks branch_base")
        self.assertIsNone(out["branch_base"])
        code, out = self.branch(root)
        self.assertEqual((code, out["action"]), (0, "stay"), out)
        self.assertNotIn("branch_base", read_state(root, SPEC))
        self.assertIsNone(out.get("branch_base", "absent"))

    def test_BRANCH_BASE_AC01_unborn_head_records_nothing(self) -> None:
        root = self.project(commit=False)
        code, out = self.branch(root)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["action"], "create")
        self.assertEqual(self.current(root), "feat/cart-total")
        self.assertNotIn("branch_base", read_state(root, SPEC))
        self.assertIn("branch_base", out, "output lacks branch_base")
        self.assertIsNone(out["branch_base"])

    def test_BRANCH_BASE_AC01_output_and_state_match_schemas(self) -> None:
        root = self.project()
        code, out = self.branch(root)
        self.assertEqual(code, 0, out)
        self.assertIn("branch_base", out, "output lacks branch_base")
        self.assertEqual(check(out, load_schema("branch-1")), [], out)
        code, dry = self.branch(root, "--dry-run")
        self.assertEqual(code, 0, dry)
        self.assertEqual(check(dry, load_schema("branch-1")), [], dry)
        code, state = json_out(["state", "get", SPEC, "--root", str(root)])
        self.assertEqual(code, 0, state)
        self.assertEqual(state.get("branch_base"), self.head(root), "state get lacks branch_base")
        self.assertEqual(check(state, load_schema("state-1")), [], state)
