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

from tests import test_approve as approve_tests
from tests.flow_support import spec_rel, write_state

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
AGENTS_FILES = (SOURCE / "templates" / "AGENTS.md",)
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


def split_markdown(path: Path) -> tuple[list[str], str]:
    """A Markdown file split into its code block lines and its flat prose.

    Fenced code blocks are read line by line; outside them, wrapped lines
    are joined into one line with single spaces (review F7: one splitter).
    """
    blocks: list[str] = []
    prose: list[str] = []
    fence: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        marker = FENCE.match(line)
        if fence is None and marker:
            fence = marker.group(1)
        elif fence is not None and line.strip().startswith(fence):
            fence = None
        elif fence is not None:
            blocks.append(line)
        else:
            prose.append(line)
    return blocks, " ".join(" ".join(prose).split())


def markdown_spans(path: Path) -> list[str]:
    """Every code block line and inline code span in a Markdown file.

    A span runs from a run of backticks to the next run of the same length.
    """
    blocks, flat = split_markdown(path)
    return blocks + [match.group(2) for match in CODE_SPAN.finditer(flat)]


def cut_span(match: re.Match[str]) -> str:
    """A code span cut to a backtick; one that starts with `--by` stays as `--by`."""
    return "`--by`" if match.group(2).strip().startswith("--by") else "`"


def markdown_prose(path: Path) -> str:
    """The plain prose of a Markdown file: no code blocks, code spans cut by `cut_span`."""
    return CODE_SPAN.sub(cut_span, split_markdown(path)[1])


def prose_commands(text: str) -> list[str]:
    """The approve commands written in plain prose, up to a code span or sentence end.

    Review F8: `specone approve <ID>` followed, with only whitespace between,
    by a code span that starts with `--by` is read as `specone approve <ID> --by`.
    """
    commands = []
    for match in PROSE_APPROVE.finditer(text):
        rest = match.group("rest").split()
        if not rest:
            continue
        if len(rest) == 1 and text.startswith("`--by`", match.end()):
            commands.append(f"specone approve {rest[0]} --by")
        else:
            commands.append(match.group(0).strip())
    return commands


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
        # review F8: a required `--by` written in the code span right after the command
        spanned = 'Run specone approve DEMO `--by "Me"` now. Or specone approve E\n`--by x`.'
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "page.md"
            page.write_text(spanned, encoding="utf-8")
            in_prose = prose_commands(markdown_prose(page))
        self.assertEqual(in_prose, ["specone approve DEMO --by", "specone approve E --by"])
        self.assertTrue(all(requires_by(command) for command in in_prose))
        # the short form named with `--by` as the option for another name is not flagged
        short = "Run `specone approve <ID>` with `--by` for another name, or specone approve F "
        short += "with `--by` too. Then specone approve G `--note`."
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "page.md"
            page.write_text(short, encoding="utf-8")
            in_prose = prose_commands(markdown_prose(page))
        self.assertEqual(in_prose, ["specone approve F with", "specone approve G"])
        self.assertFalse(any(requires_by(command) for command in in_prose))


class CliOtherNameAC01Test(approve_tests.ApproveCase):
    """APPROVE-BY-DEFAULT-AC01 (review F5): CLI hints name `--by` for another name.

    Each CLI hint, refusal and next-step reason that shows the approve command
    also names `--by` as the option to approve under another name, while the
    runnable `command` and `cli_command` stay `specone approve <ID>`.
    """

    def spec_review_project(self, request: bool = False) -> Path:
        """A project with `DEMO` in `spec_review`, with or without a review request."""
        root = self.project()
        write_state(
            root,
            approve_tests.SPEC,
            state="spec_review",
            history=approve_tests.path_to("spec_review"),
        )
        if request:
            (root / spec_rel(approve_tests.SPEC, "review-request.md")).write_text(
                "Please review.\n", encoding="utf-8"
            )
        return root

    def assert_names_other_name(self, text: str, bare: bool = False) -> None:
        """The short approve command is shown, then `--by` named for another name."""
        # APPROVE-NO-ID-AC01: `specone next` drops the ID when one spec waits.
        short = "`specone approve`" if bare else f"`specone approve {approve_tests.SPEC}`"
        self.assertIn(short, text)
        self.assertRegex(
            text[text.index(short) :],
            OTHER_NAME,
            f"no `--by` for another name after the approve command: {text!r}",
        )

    def test_APPROVE_BY_DEFAULT_AC01_reapprove_hint_names_by_for_another_name(self) -> None:
        # APPROVE-BY-DEFAULT-AC01 (review F5): approve.py reapprove_hint, every state
        # whose hint shows the approve command.
        try:
            from specone.approve import reapprove_hint
        except ImportError:
            self.fail("specone.approve.reapprove_hint missing")
        states: list[dict[str, str] | None] = [
            None,
            {"state": "planned"},
            {"state": "implementing"},
            {"state": "done"},
            {"state": "blocked"},
        ]
        for state in states:
            with self.subTest(state=state):
                hint = reapprove_hint(approve_tests.SPEC, state)
                self.assert_names_other_name(hint)

    def test_APPROVE_BY_DEFAULT_AC01_use_approve_guard_names_by_for_another_name(self) -> None:
        # APPROVE-BY-DEFAULT-AC01 (review F5): the use_approve refusal of approve.py's guard.
        try:
            from specone.approve import _use_approve_guard
            from specone.project import load_project
            from specone.spec import parse_spec
            from specone.state import Move
        except ImportError:
            self.fail("specone.approve guard or its imports missing")
        root = self.project()
        path = write_state(root, approve_tests.SPEC, state="blocked", blocked_from="spec_review")
        spec_path = root / spec_rel(approve_tests.SPEC)
        spec = parse_spec(spec_path.read_text(encoding="utf-8"), spec_path, root)
        data = json.loads(path.read_text(encoding="utf-8"))
        move = Move(load_project(str(root)), spec, data, "blocked", "approved", "state")
        refused = _use_approve_guard(move)
        self.assertEqual([refusal.code for refusal in refused], ["use_approve"])
        self.assert_names_other_name(refused[0].message)

    def test_APPROVE_BY_DEFAULT_AC01_state_set_approved_names_by_for_another_name(self) -> None:
        # APPROVE-BY-DEFAULT-AC01 (review F5): state.py's use_approve refusal of
        # `specone state set <ID> approved`.
        root = self.spec_review_project()
        code, payload = self.cli(root, "state", "set", approve_tests.SPEC, "approved", "--by", "x")
        self.assertEqual(code, 1, payload)
        refusal = [r for r in payload["refusals"] if r["code"] == "use_approve"]
        self.assertEqual(len(refusal), 1, payload)
        self.assert_names_other_name(refusal[0]["message"])

    def test_APPROVE_BY_DEFAULT_AC01_approve_step_names_by_for_another_name(self) -> None:
        # APPROVE-BY-DEFAULT-AC01 (review F5): context.py `approve` next step.
        root = self.spec_review_project()
        code, payload = self.cli(root, "next", approve_tests.SPEC)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "approve")
        # APPROVE-NO-ID-AC01: the only spec waiting needs no ID.
        self.assertEqual(payload["cli_command"], "specone approve")
        # OWNER-COMMANDS-AC03: the next-step reason names no CLI approve command.
        self.assertNotIn("specone approve", payload["reason"])

    def test_APPROVE_BY_DEFAULT_AC01_developer_review_step_names_by_for_another_name(
        self,
    ) -> None:
        # APPROVE-BY-DEFAULT-AC01 (review F5): context.py `developer review` next step.
        root = self.spec_review_project(request=True)
        code, payload = self.cli(root, "next", approve_tests.SPEC)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "developer review")
        self.assertEqual(payload["command"], "specone approve")
        # APPROVE-NO-ID-AC01: the only spec waiting needs no ID.
        self.assertEqual(payload["cli_command"], "specone approve")
        # OWNER-COMMANDS-AC03: the next-step reason names no CLI approve command.
        self.assertNotIn("specone approve", payload["reason"])


if __name__ == "__main__":
    unittest.main()
