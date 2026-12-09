"""APPROVE-BY-DEFAULT: every shown approve command is the short form.

`specone approve <ID>` takes the approver's name from git, so no place that
shows the approve command may make `--by` look required. An optional
`[--by NAME]` in a usage line is fine. The exit-2 message for a missing git
name keeps its `--by "Your Name"` example (APPROVE-BY-DEFAULT-AC01), so that
one string is left out of the scan.
"""

from __future__ import annotations

import ast
import re
import tempfile
import unittest
from pathlib import Path

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SOURCE = CLI_DIR / "src" / "specone"
PORTABLE = SOURCE / "templates" / "skills"

PYTHON_FILES = (SOURCE / "approve.py", SOURCE / "state.py", SOURCE / "context.py")
MARKDOWN_FILES = (
    REPO / "plugin" / "skills" / "spec" / "review-and-approval.md",
    REPO / "plugin" / "skills" / "fix" / "SKILL.md",
    PORTABLE / "specone-spec" / "review-and-approval.md",
    PORTABLE / "specone-fix" / "SKILL.md",
    REPO / "README.md",
    REPO / "docs" / "guide.md",
    REPO / "docs" / "troubleshooting.md",
    REPO / "docs" / "cli-json.md",
)

APPROVE = re.compile(r"specone approve\s+(?P<rest>[^`\n]*)")
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
OPTIONAL = re.compile(r"\[[^\]]*\]")
MISSING_NAME_EXAMPLE = '--by "Your Name"'  # APPROVE-BY-DEFAULT-AC01: kept on exit 2


def python_strings(path: Path) -> list[str]:
    """Every string literal in a Python file, f-string fields shown as `{}`."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.append(node.value)
        elif isinstance(node, ast.JoinedStr):
            parts = [part.value if isinstance(part, ast.Constant) else "{}" for part in node.values]
            found.append("".join(str(part) for part in parts))
    return found


def markdown_spans(path: Path) -> list[str]:
    """Every code block line and inline code span in a Markdown file.

    Fenced code blocks are read line by line; outside them, wrapped lines
    are joined and a span runs from a run of backticks to the next run of
    the same length.
    """
    found: list[str] = []
    prose: list[str] = []
    fence: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        marker = FENCE.match(line)
        if fence is None and marker:
            fence = marker.group(1)
        elif fence is not None and line.strip().startswith(fence):
            fence = None
        elif fence is not None:
            found.append(line)
        else:
            prose.append(line)
    flat = " ".join(" ".join(prose).split())
    found.extend(match.group(2) for match in CODE_SPAN.finditer(flat))
    return found


def approve_commands(texts: list[str]) -> list[str]:
    """The approve commands with an ID shown in the texts (from `specone approve`)."""
    commands = []
    for text in texts:
        if MISSING_NAME_EXAMPLE in text:
            continue
        for match in APPROVE.finditer(text):
            if match.group("rest").strip():
                commands.append(match.group(0).strip())
    return commands


def requires_by(command: str) -> bool:
    """True when `--by` appears outside an optional `[...]` part."""
    return "--by" in OPTIONAL.sub("", command)


class ShownApproveCommandAC01Test(unittest.TestCase):
    """APPROVE-BY-DEFAULT-AC01: no shown approve command requires `--by`."""

    def check(self, path: Path, texts: list[str]) -> None:
        commands = approve_commands(texts)
        self.assertTrue(commands, f"{path.relative_to(REPO)} shows no approve command")
        required = [command for command in commands if requires_by(command)]
        self.assertEqual(required, [], f"{path.relative_to(REPO)} shows `--by` as required")

    def test_APPROVE_BY_DEFAULT_AC01_cli_hints_show_the_short_form(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: approve.py hints, state.py use_approve, context.py next step
        for path in PYTHON_FILES:
            with self.subTest(path=path.name):
                self.check(path, python_strings(path))

    def test_APPROVE_BY_DEFAULT_AC01_skills_and_docs_show_the_short_form(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: spec and fix skills, portable copies, README and docs
        for path in MARKDOWN_FILES:
            with self.subTest(path=str(path.relative_to(REPO))):
                self.check(path, markdown_spans(path))

    def test_APPROVE_BY_DEFAULT_AC01_scan_rules(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: the scan itself tells the forms apart
        self.assertTrue(requires_by("specone approve X --by <name>"))
        self.assertFalse(requires_by("specone approve X"))
        self.assertFalse(requires_by("specone approve <id> [--by NAME] [--note TEXT]"))
        shown = approve_commands(
            ["see `specone approve`", "run specone approve {} now", MISSING_NAME_EXAMPLE]
        )
        self.assertEqual(shown, ["specone approve {} now"])
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "page.md"
            page.write_text(
                "Run `specone\napprove A --by x`.\n\n```sh\nspecone approve B --by y\n```\n"
                "Then `` specone approve C `--by` z ``.\n",
                encoding="utf-8",
            )
            commands = approve_commands(markdown_spans(page))
        self.assertEqual(
            commands,
            ["specone approve B --by y", "specone approve A --by x", "specone approve C"],
        )


if __name__ == "__main__":
    unittest.main()
