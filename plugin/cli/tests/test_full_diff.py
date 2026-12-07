"""Tests for FULL-DIFF: `specone findings scope <ID> --full` for verify's spec sync.

The CLI writes the whole branch's diff without secret files, so the verify
skill never builds a raw `git diff` itself.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import spec_rel, write_state
from tests.git_support import git, git_env
from tests.test_findings_close import CloseCase, finding
from tests.test_workflow import SPEC

REPO = Path(__file__).resolve().parents[3]
VERIFY = (
    REPO / "plugin" / "skills" / "verify" / "SKILL.md",
    REPO / "plugin/cli/src/specone/templates/skills/specone-verify/SKILL.md",
)
SECRET_LINE = "TOKEN=sk-live-0123456789abcdef"  # noqa: S105 (a fake value)


class FullDiffCase(CloseCase):
    """DEMO in git on `feat/demo`, branched from `main`."""

    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.dict(os.environ, git_env(), clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def branch(self) -> Path:
        root = self.repo()
        git(root, "checkout", "-q", "-b", "feat/demo")
        return root

    def commit(self, root: Path, files: dict[str, str], message: str = "work") -> str:
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", message)
        return git(root, "rev-parse", "HEAD").strip()

    def full(self, root: Path, *extra: str) -> tuple[int, dict[str, Any]]:
        return self.cli(root, "findings", "scope", SPEC, "--full", *extra)


class BaseAC01Test(FullDiffCase):
    """FULL-DIFF-AC01: the whole-branch base."""

    def test_FULL_DIFF_AC01_merge_base_even_after_a_review(self) -> None:
        # FULL-DIFF-AC01
        root = self.branch()
        main = git(root, "rev-parse", "main").strip()
        self.commit(root, {"src/a.py": "x = 2\n"})
        self.add(root, [finding(severity="minor")])  # a recorded review
        self.commit(root, {"src/c.py": "c = 1\n"})
        code, _ = self.cli(root, "findings", "scope", SPEC)  # writes the review's diff
        self.assertEqual(code, 0)
        self.commit(root, {"src/b.py": "y = 2\n"})
        sarif = (root / spec_rel(SPEC, "review.sarif")).read_bytes()
        review_diff = root / ".specone" / "state" / f"{SPEC}.review.diff"
        before = review_diff.read_bytes() if review_diff.exists() else None
        code, payload = self.full(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["base"], main)
        self.assertEqual(payload["base_from"], "merge_base:main")
        self.assertIs(payload["reuse"], False)
        self.assertIn("src/a.py", payload["changed_files"])
        self.assertIn("src/b.py", payload["changed_files"])
        self.assertEqual((root / spec_rel(SPEC, "review.sarif")).read_bytes(), sarif)
        self.assertIsNotNone(before)
        after = review_diff.read_bytes() if review_diff.exists() else None
        self.assertEqual(after, before)

    def test_FULL_DIFF_AC01_red_run_fallback_off_branch(self) -> None:
        # FULL-DIFF-AC01: off the spec's branch, the first matched red run's commit.
        root = self.repo()
        git(root, "checkout", "-q", "-b", "other")
        red = self.commit(root, {"src/a.py": "x = 3\n"})
        run = {
            "phase": "red",
            "command": "true",
            "cwd": ".",
            "exit_code": 1,
            "timed_out": False,
            "matched": True,
            "commit": red,
            "dirty": False,
            "duration_s": 0.1,
            "started_at": "2026-12-07T00:00:00Z",
            "output_tail": "",
            "move_index": 0,
        }
        write_state(root, SPEC, state="implementing", runs=[run])
        self.commit(root, {"src/b.py": "y = 3\n"})
        code, payload = self.full(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual((payload["base"], payload["base_from"]), (red, "first_red_run"))


class FallbackAC01Test(FullDiffCase):
    """FULL-DIFF-AC01: the red-run fallback on the spec's branch, and the help text."""

    def test_FULL_DIFF_AC01_no_merge_base_on_branch(self) -> None:
        # FULL-DIFF-AC01: on the spec's branch with no main or master, the first
        # matched red run's commit.
        root = self.repo()
        git(root, "checkout", "-q", "-b", "feat/demo")
        git(root, "branch", "-q", "-D", "main")
        red = self.commit(root, {"src/a.py": "x = 5\n"})
        run = {
            "phase": "red",
            "command": "true",
            "cwd": ".",
            "exit_code": 1,
            "timed_out": False,
            "matched": True,
            "commit": red,
            "dirty": False,
            "duration_s": 0.1,
            "started_at": "2026-12-07T00:00:00Z",
            "output_tail": "",
            "move_index": 0,
        }
        write_state(root, SPEC, state="implementing", runs=[run])
        code, payload = self.full(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual((payload["base"], payload["base_from"]), (red, "first_red_run"))

    def test_FULL_DIFF_AC01_help_names_the_base_rules(self) -> None:
        # FULL-DIFF-AC01, AC03: the option's help states the base order and the error.
        from tests.flow_support import run_cli

        _code, out, _err = run_cli(["findings", "scope", "--help"])
        text = " ".join(out.split())
        for needle in ("last review is ignored", "first matched red run", "exits 1"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


class SecretsAC02Test(FullDiffCase):
    """FULL-DIFF-AC02: the diff leaves out secret files."""

    def test_FULL_DIFF_AC02_no_secret_lines_config_masked(self) -> None:
        # FULL-DIFF-AC02
        root = self.branch()
        config = (root / ".specone" / "config.toml").read_text("utf-8")
        self.commit(
            root,
            {
                "src/a.py": "x = 4\n",
                ".env.local": SECRET_LINE + "\n",
                spec_rel(SPEC, "notes.md"): "spec folder file\n",
                ".specone/config.toml": config + f'\n[env]\napi_key = "{SECRET_LINE}"\n',
                ".specone/knowledge/apps/app/notes.md": "knowledge\n",
            },
        )
        (root / "src" / "untracked.py").write_text("z = 1\n", encoding="utf-8")
        code, payload = self.full(root)
        self.assertEqual(code, 0, payload)
        changed = payload["changed_files"]
        self.assertIn("src/a.py", changed)
        self.assertIn("src/untracked.py", changed)
        self.assertIn(".env.local", changed)
        self.assertIn(".specone/config.toml", changed)
        self.assertNotIn(spec_rel(SPEC, "notes.md"), changed)
        self.assertNotIn(".specone/knowledge/apps/app/notes.md", changed)
        self.assertEqual(payload["secret_files"], [".env.local"])
        self.assertEqual(payload["diff_file"], f".specone/state/{SPEC}.full.review.diff")
        text = (root / payload["diff_file"]).read_text("utf-8")
        self.assertNotIn("sk-live-0123456789abcdef", text)
        self.assertIn("src/a.py", text)
        self.assertIn(".specone/config.toml", text)

    def test_FULL_DIFF_AC02_nothing_to_show(self) -> None:
        # FULL-DIFF-AC02: only a secret file changed: no diff file.
        root = self.branch()
        stale = root / ".specone" / "state" / f"{SPEC}.full.review.diff"
        stale.parent.mkdir(parents=True, exist_ok=True)
        stale.write_text("old\n", encoding="utf-8")
        self.commit(root, {".env.local": SECRET_LINE + "\n"})
        code, payload = self.full(root)
        self.assertEqual(code, 0, payload)
        self.assertIsNone(payload["diff_file"])
        self.assertFalse(stale.exists())


class ErrorsAC03Test(FullDiffCase):
    """FULL-DIFF-AC03: no base, or a wrong option."""

    def test_FULL_DIFF_AC03_no_base(self) -> None:
        # FULL-DIFF-AC03
        root = self.repo()
        git(root, "checkout", "-q", "-b", "other")
        code, payload = self.full(root)
        self.assertEqual(code, 1, payload)
        self.assertIn(
            "no base for a full diff: no merge base with main or master and no matched red run",
            json.dumps(payload),
        )
        self.assertFalse((root / ".specone" / "state" / f"{SPEC}.full.review.diff").exists())

    def test_FULL_DIFF_AC03_option_conflicts(self) -> None:
        # FULL-DIFF-AC03
        root = self.branch()
        for extra in (("--base", "main"), ("--task", "1.1")):
            with self.subTest(extra=extra):
                code, payload = self.full(root, *extra)
                self.assertEqual(code, 2, payload)
                text = json.dumps(payload)
                self.assertIn("--full", text)
                self.assertIn(extra[0], text)
                full_diff = root / ".specone" / "state" / f"{SPEC}.full.review.diff"
                self.assertFalse(full_diff.exists())


class VerifyAC04Test(FullDiffCase):
    """FULL-DIFF-AC04: verify uses it."""

    def test_FULL_DIFF_AC04_spec_sync_uses_full(self) -> None:
        # FULL-DIFF-AC04
        for path in VERIFY:
            with self.subTest(path=str(path)):
                text = " ".join(path.read_text("utf-8").split())
                self.assertIn("`specone findings scope <ID> --full --json`", text)
                self.assertIn("`diff_file`", text)
                self.assertIn('"no code change found for the ACs"', text)
                self.assertIsNone(re.search(r"`git diff [^`]*`", text), text)
