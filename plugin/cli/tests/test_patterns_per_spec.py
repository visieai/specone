"""Tests for per-spec pattern files (spec: PATTERNS-PER-SPEC).

AC IDs of fixture specs are built from parts (`flow_support.ac_ids`) so that
tracing this repository does not count them as mentions of real ACs.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import spec_md, spec_rel, with_parts
from tests.schema_check import check, load_schema
from tests.test_knowledge import KnowledgeCase
from tests.test_plugin_files import normalize

REPO = Path(__file__).resolve().parents[3]
SKILL = REPO / "plugin" / "skills" / "done" / "SKILL.md"

SPEC = "DEMO"
CONFIG = '[[apps]]\nname = "api"\npath = "services/api"\ntest = "pytest -q"\n'
COMMON = ".specone/knowledge/common"
APP = ".specone/knowledge/apps/api"


def entry(title: str, use: str) -> str:
    """Builds one pattern entry in the `## ` format.

    Args:
        title: The heading text.
        use: The canonical file of the entry.

    Returns:
        The entry text.
    """
    return f"## {title}\n\n- Use: `{use}:1`\n\n<!-- source: {use}:1, updated: 2026-12-09 -->\n"


class PerSpecFileAC01Test(KnowledgeCase):
    """PATTERNS-PER-SPEC-AC01: patterns in a per-spec file are used."""

    def context(self, files: dict[str, str | bytes]) -> dict[str, Any]:
        """Runs `specone context DEMO` on a project of the app `api`.

        Args:
            files: The knowledge and source files.

        Returns:
            The context payload.
        """
        spec = spec_md(SPEC, app="api")
        root = self.project({spec_rel(SPEC): spec, "src/a.py": "a = 1\n", **files}, CONFIG)
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("context-1")), [], payload)
        return payload

    def test_PATTERNS_PER_SPEC_AC01_both_files_listed_with_file_and_line(self) -> None:
        old = f"{APP}/patterns.md"
        new = f"{APP}/patterns/other-spec.md"
        first = f"{APP}/patterns/first-spec.md"
        payload = self.context(
            {
                old: "# Patterns\n\n" + entry("Old way", "src/a.py"),
                new: "# Patterns: OTHER-SPEC\n\n" + entry("New way", "src/a.py"),
                first: entry("First way", "src/a.py"),
            }
        )
        found = sorted((p["title"], p["file"], p["line"]) for p in payload["patterns"])
        self.assertEqual(
            found,
            [("First way", first, 1), ("New way", new, 3), ("Old way", old, 3)],
        )

    def test_PATTERNS_PER_SPEC_AC01_other_md_files_not_read_as_patterns(self) -> None:
        payload = self.context(
            {
                f"{APP}/lessons.md": entry("Lesson", "src/a.py"),
                f"{APP}/patterns/sub/nested.md": entry("Nested", "src/a.py"),
                f"{APP}/patterns/notes.txt": entry("Text file", "src/a.py"),
                f"{APP}/other/patterns-like.md": entry("Elsewhere", "src/a.py"),
                f"{COMMON}/style/patterns/x.md": entry("Deep", "src/a.py"),
                f"{COMMON}/patterns/common-spec.md": entry("Common folder", "src/a.py"),
                f"{APP}/patterns/own.md": entry("Own", "src/a.py"),
            }
        )
        self.assertEqual([p["title"] for p in payload["patterns"]], ["Own"])
        paths = [row["path"] for row in payload["knowledge"]]
        self.assertIn(f"{APP}/lessons.md", paths)
        self.assertIn(f"{APP}/patterns/sub/nested.md", paths)

    def test_PATTERNS_PER_SPEC_AC01_per_spec_file_not_sent_whole(self) -> None:
        new = f"{APP}/patterns/other-spec.md"
        payload = self.context({new: entry("New way", "src/a.py")})
        paths = [row["path"] for row in payload["files"] + payload["knowledge"]]
        self.assertNotIn(new, paths)


class DoneSkillAC02Test(unittest.TestCase):
    """PATTERNS-PER-SPEC-AC02: the done step writes a per-spec file."""

    def test_PATTERNS_PER_SPEC_AC02_skill_writes_per_spec_file(self) -> None:
        # SKILL-TRIM: the app-item rules sit in the skill's knowledge.md part.
        portable = REPO / "plugin/cli/src/specone/templates/skills/specone-done/SKILL.md"
        texts = {"plugin": with_parts(SKILL), "portable": with_parts(portable)}
        for name, text in texts.items():
            flat = normalize(text)
            with self.subTest(skill=name):
                self.assertIn("`patterns/<spec-id-lower>.md`", flat)
                self.assertIn("never edit the app's `patterns.md`", flat)
                self.assertNotIn("into the app's `patterns.md`", flat)
                self.assertNotIn("a re-run rewrites the file", flat)


if __name__ == "__main__":
    unittest.main()
