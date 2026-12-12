"""Tests for the quick-lane route size and its on-demand parts (spec: SKILL-TRIM)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from tests.flow_support import portable_skill_text

SKILLS = Path(__file__).resolve().parents[2] / "skills"
ROUTE = ("spec", "implement", "review", "verify", "done")
# Bytes of the five route SKILL.md files at v0.19.0 (`git show v0.19.0:<path>`).
V019_BYTES = 12693 + 16889 + 11721 + 12779 + 12832
# The route size when SKILL-TRIM was built; a later change may add up to 10%.
TRIMMED_BYTES = 51741
PARTS = {
    "implement": ("full-lane.md", "when-stuck.md"),
    "review": ("findings.md",),
    "verify": ("failures.md",),
    "done": ("change-note-rules.md",),
    "spec": ("build-exceptions.md",),
}


def route_bytes() -> int:
    """Sums the size of the route's SKILL.md files, without their parts."""
    return sum((SKILLS / name / "SKILL.md").stat().st_size for name in ROUTE)


class RouteSize(unittest.TestCase):
    def test_skill_trim_ac01_route_is_20_percent_smaller_than_v019(self) -> None:
        # SKILL-TRIM-AC01
        self.assertLessEqual(route_bytes(), V019_BYTES * 0.8)

    def test_skill_trim_ac01_route_does_not_grow_more_than_10_percent(self) -> None:
        # SKILL-TRIM-AC01
        self.assertLessEqual(route_bytes(), TRIMMED_BYTES * 1.1)


class PartsAreRead(unittest.TestCase):
    def test_skill_trim_ac02_each_skill_names_its_parts(self) -> None:
        # SKILL-TRIM-AC02
        for skill, parts in PARTS.items():
            text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
            for part in parts:
                self.assertTrue((SKILLS / skill / part).is_file(), part)
                self.assertIn(f"]({part})", text, f"{skill} never reads {part}")

    def test_skill_trim_ac02_parts_name_no_plugin_file_the_skill_lacks(self) -> None:
        # SKILL-TRIM-AC02
        # Portable copies add `references/` files only for names in SKILL.md.
        pattern = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/(?:agents|templates)/[\w.-]+")
        for skill, parts in PARTS.items():
            text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
            for part in parts:
                body = (SKILLS / skill / part).read_text(encoding="utf-8")
                for name in pattern.findall(body):
                    self.assertIn(name, text, f"{skill}/{part}: {name}")

    def test_skill_trim_ac02_portable_copies_keep_the_parts(self) -> None:
        # SKILL-TRIM-AC02
        for skill in PARTS:
            self.assertIn(f"specone-{skill}", portable_skill_text(skill))

    def test_skill_trim_ac02_a_part_heading_is_not_in_two_places(self) -> None:
        # SKILL-TRIM-AC02
        seen: dict[str, str] = {}
        for skill, parts in PARTS.items():
            for part in parts:
                for head in re.findall(r"^## (.+)$", (SKILLS / skill / part).read_text(), re.M):
                    key = f"{skill}:{head}"
                    self.assertNotIn(key, seen)
                    seen[key] = part


if __name__ == "__main__":
    unittest.main()
