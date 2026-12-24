"""The docs name Go as covered end to end (spec: GO-FIXTURE).

AC06: the fixture list, the README's Quick start, the release rules in
CONTRIBUTING.md and the eval seed table name the Go fixtures, the Go
scenario and its seed. Whitespace is normalised, so line wrapping never
fails a test.
"""

from __future__ import annotations

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def text(*parts: str) -> str:
    """A repository file's text with every run of whitespace made one space."""
    return " ".join(REPO.joinpath(*parts).read_text(encoding="utf-8").split())


def table_row(doc: str, first_cell: str) -> str:
    """The table line of a Markdown file whose first cell is `first_cell`."""
    for line in REPO.joinpath(doc).read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.lstrip().startswith("|") and cells[0] == first_cell:
            return line
    return ""


class DocsNameGoAC06(unittest.TestCase):
    """GO-FIXTURE-AC06: the docs name Go as covered."""

    def test_GO_FIXTURE_AC06_fixture_list_has_one_row_per_go_fixture(self) -> None:
        for name in ("go-module", "go-workspace"):
            with self.subTest(fixture=name):
                row = table_row("evals/mass/fixtures/README.md", f"`{name}`")
                cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
                self.assertEqual(len(cells), 3, row)
                self.assertTrue(all(cells), row)

    def test_GO_FIXTURE_AC06_quick_start_says_python_node_and_go_tested_in_ci(self) -> None:
        readme = text("README.md")
        quick = readme[readme.index("## Quick start") :]
        quick = quick[: quick.index(" ## ")]
        self.assertRegex(
            quick,
            r"Python, Node and Go projects are each tested end to end in CI on fixture projects",
        )

    def test_GO_FIXTURE_AC06_contributing_six_scenarios_and_seed_row(self) -> None:
        contributing = text("CONTRIBUTING.md")
        bullet = contributing[contributing.index("run `make release-eval`") :][:400]
        self.assertRegex(bullet, r"\bsix\b[^.]*scenarios")
        self.assertNotRegex(bullet, r"\bfive\b")
        self.assertIn("GREET-SHOUT", table_row("evals/README.md", "`go-greet-shout-spec`"))


if __name__ == "__main__":
    unittest.main()
