"""PATTERN-PATHS: pattern entries name the files they apply to."""

from __future__ import annotations

import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from specone import knowledge, secrets, validate
from tests.schema_check import check, load_schema
from tests.test_knowledge import PATTERNS, KnowledgeCase

REPO = Path(__file__).resolve().parents[3]
# SKILL-TRIM: the done skill's app-item rules live in its knowledge.md part.
COPIES = (
    "plugin/skills/done/knowledge.md",
    "plugin/agents/knowledge-curator.md",
    "plugin/cli/src/specone/templates/skills/specone-done/knowledge.md",
    "plugin/cli/src/specone/templates/skills/specone-done/references/knowledge-curator.md",
    "plugin/cli/src/specone/templates/skills/specone-init/references/knowledge-curator.md",
)


class BroadPathsAC01Test(KnowledgeCase):
    """PATTERN-PATHS-AC01: a whole-tree pattern glob is warned about."""

    def broad(self, root: Path) -> list[dict[str, Any]]:
        _code, payload = self.cli(root, "validate")
        self.assertEqual(check(payload, load_schema("validate-1")), [], payload)
        return [i for i in payload["issues"] if i["code"] == "pattern_paths_broad"]

    def files(self, count: int) -> dict[str, str | bytes]:
        return {f"src/wide/m{n}.py": "x\n" for n in range(count)}

    def test_PATTERN_PATHS_AC01_wide_glob_warns_with_file_line_count(self) -> None:
        text = (
            "# Patterns\n\n"
            "## Wide\n\n- Use: `src/wide/m0.py:1`\n- Paths: `src/wide/**/*.py`\n\n"
            "## Narrow\n\n- Use: `src/wide/m0.py:1`\n- Paths: `src/wide/m1.py`\n"
        )
        root = self.project({PATTERNS: text, **self.files(11)})
        found = self.broad(root)
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0]["severity"], "warning")
        self.assertEqual((found[0]["file"], found[0]["line"]), (PATTERNS, 3))
        self.assertIn("11", found[0]["message"])

    def test_PATTERN_PATHS_AC01_ten_files_is_fine(self) -> None:
        text = "## Ten\n\n- Use: `src/wide/m0.py:1`\n- Paths: `src/wide/**`\n"
        root = self.project({PATTERNS: text, **self.files(10)})
        self.assertEqual(self.broad(root), [])

    def test_PATTERN_PATHS_AC01_files_walked_once_for_many_entries(self) -> None:
        text = "".join(
            f"## E{n}\n\n- Use: `src/wide/m0.py:1`\n- Paths: `src/wide/**`\n\n" for n in range(5)
        )
        root = self.project({PATTERNS: text, **self.files(12)})
        # PATTERN-PATHS-AC01: count project walks wherever they happen.
        walked = mock.Mock(side_effect=secrets.walk_files)
        with (
            mock.patch.object(knowledge, "walk_files", walked),
            mock.patch.object(validate, "walk_files", walked),
        ):
            found = self.broad(root)
        self.assertEqual(len(found), 5)
        project_walks = [c for c in walked.call_args_list if c.args[0] == root]
        self.assertEqual(len(project_walks), 1, walked.call_args_list)


class NarrowTextAC02Test(unittest.TestCase):
    """PATTERN-PATHS-AC02: the done step writes narrow paths."""

    def test_PATTERN_PATHS_AC02_every_copy_says_narrow(self) -> None:
        for rel in COPIES:
            text = " ".join((REPO / rel).read_text(encoding="utf-8").split())
            self.assertIn("never a whole folder tree", text, rel)


if __name__ == "__main__":
    unittest.main()
