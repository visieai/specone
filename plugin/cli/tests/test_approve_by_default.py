"""APPROVE-BY-DEFAULT: every shown approve command is the short form.

`specone approve <ID>` takes the approver's name from git, so no place that
shows the approve command may make `--by` look required. An optional
`[--by NAME]` in a usage line is fine. The exit-2 message for a missing git
name in `approve.py` keeps its `--by "Your Name"` example
(APPROVE-BY-DEFAULT-AC01), so that one string, and only there, is left out of
the scan. Markdown is scanned in code blocks, code spans and plain prose; the
init `AGENTS.md` templates and the approve schema's description are scanned
too.
"""

from __future__ import annotations

import ast
import json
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
AGENTS_FILES = (
    REPO / "plugin" / "templates" / "AGENTS.md",
    SOURCE / "templates" / "AGENTS.md",
)
APPROVE_SCHEMA = REPO / "docs" / "schemas" / "approve-1.schema.json"

APPROVE = re.compile(r"specone approve\s+(?P<rest>[^`\n]*)")
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
OPTIONAL = re.compile(r"\[[^\]]*\]")
# APPROVE-BY-DEFAULT-AC01: the exit-2 message keeps this example, in approve.py only.
MISSING_NAME_EXAMPLE = 'specone approve {} --by "Your Name"'
MISSING_NAME_FILE = SOURCE / "approve.py"
# Plain prose: the command runs to a code span, a sentence end or a clause mark.
PROSE_APPROVE = re.compile(r"specone approve(?P<rest>(?:[^`.;,:()|\n]|\.(?=\S))*)")
OTHER_NAME = re.compile(r"--by.{0,60}?another\s+name", re.DOTALL)


def python_strings(path: Path) -> list[str]:
    """Every string literal in a Python file, f-string fields shown as `{}`.

    Only in `approve.py`, the exit-2 message with its `--by "Your Name"`
    example is left out (APPROVE-BY-DEFAULT-AC01).
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.append(node.value)
        elif isinstance(node, ast.JoinedStr):
            parts = [part.value if isinstance(part, ast.Constant) else "{}" for part in node.values]
            found.append("".join(str(part) for part in parts))
    if path.resolve() == MISSING_NAME_FILE.resolve():
        found = [text for text in found if MISSING_NAME_EXAMPLE not in text]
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


def markdown_prose(path: Path) -> str:
    """The plain prose of a Markdown file: no code blocks, code spans cut to a backtick."""
    prose: list[str] = []
    fence: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        marker = FENCE.match(line)
        if fence is None and marker:
            fence = marker.group(1)
        elif fence is not None and line.strip().startswith(fence):
            fence = None
        elif fence is None:
            prose.append(line)
    flat = " ".join(" ".join(prose).split())
    return CODE_SPAN.sub("`", flat)


def prose_commands(text: str) -> list[str]:
    """The approve commands written in plain prose, up to a code span or sentence end."""
    return [
        match.group(0).strip()
        for match in PROSE_APPROVE.finditer(text)
        if match.group("rest").strip()
    ]


def approve_commands(texts: list[str]) -> list[str]:
    """The approve commands with an ID shown in the texts (from `specone approve`)."""
    commands = []
    for text in texts:
        for match in APPROVE.finditer(text):
            if match.group("rest").strip():
                commands.append(match.group(0).strip())
    return commands


def requires_by(command: str) -> bool:
    """True when `--by` appears outside an optional `[...]` part."""
    return "--by" in OPTIONAL.sub("", command)


class ShownApproveCommandAC01Test(unittest.TestCase):
    """APPROVE-BY-DEFAULT-AC01: no shown approve command requires `--by`."""

    def check(self, path: Path, texts: list[str], prose: list[str] | None = None) -> None:
        commands = approve_commands(texts) + (prose or [])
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
                self.check(path, markdown_spans(path), prose_commands(markdown_prose(path)))

    def test_APPROVE_BY_DEFAULT_AC01_agents_templates_show_the_short_form(self) -> None:
        # APPROVE-BY-DEFAULT-AC01 (review F6): the AGENTS.md that `specone init` writes
        for path in AGENTS_FILES:
            with self.subTest(path=str(path.relative_to(REPO))):
                self.check(path, markdown_spans(path), prose_commands(markdown_prose(path)))

    def test_APPROVE_BY_DEFAULT_AC01_approve_schema_shows_the_short_form(self) -> None:
        # APPROVE-BY-DEFAULT-AC01 (review F1): the approve-1 schema's description
        description = json.loads(APPROVE_SCHEMA.read_text(encoding="utf-8"))["description"]
        self.check(APPROVE_SCHEMA, [description])

    def test_APPROVE_BY_DEFAULT_AC01_skills_and_docs_name_by_for_another_name(self) -> None:
        # APPROVE-BY-DEFAULT-AC01 (review F5): each listed place names `--by` as the
        # option to approve under another name.
        for path in MARKDOWN_FILES:
            with self.subTest(path=str(path.relative_to(REPO))):
                flat = " ".join(path.read_text(encoding="utf-8").split())
                self.assertRegex(
                    flat,
                    OTHER_NAME,
                    f"{path.relative_to(REPO)} does not name `--by` for another name",
                )

    def test_APPROVE_BY_DEFAULT_AC01_scan_rules(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: the scan itself tells the forms apart
        self.assertTrue(requires_by("specone approve X --by <name>"))
        self.assertFalse(requires_by("specone approve X"))
        self.assertFalse(requires_by("specone approve <id> [--by NAME] [--note TEXT]"))
        shown = approve_commands(["see `specone approve`", "run specone approve {} now"])
        self.assertEqual(shown, ["specone approve {} now"])
        # review F3: the "Your Name" example is left out only in approve.py
        self.assertTrue(requires_by(approve_commands([MISSING_NAME_EXAMPLE])[0]))
        exit_message = f"--by needs a name; for example: {MISSING_NAME_EXAMPLE}"
        self.assertNotIn(exit_message, python_strings(MISSING_NAME_FILE))
        # review F4: plain prose, stopping at a code span or a sentence end
        prose = (
            "Run specone approve A --by x now. Then specone approve <ID> with `--by` "
            "for another name; specone state set B done --by y and "
            "specone findings waive B F1 --by y. Or specone approve C, then --by z."
        )
        self.assertEqual(
            prose_commands(prose),
            ["specone approve A --by x now", "specone approve <ID> with", "specone approve C"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "page.md"
            page.write_text(
                "Run `specone\napprove A --by x`.\n\n```sh\nspecone approve B --by y\n```\n"
                "Then `` specone approve C `--by` z ``.\n",
                encoding="utf-8",
            )
            commands = approve_commands(markdown_spans(page))
            in_prose = prose_commands(markdown_prose(page))
        self.assertEqual(in_prose, [])
        self.assertEqual(
            commands,
            ["specone approve B --by y", "specone approve A --by x", "specone approve C"],
        )


if __name__ == "__main__":
    unittest.main()
