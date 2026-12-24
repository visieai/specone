"""Contract tests between the plugin's prompts and the CLI (no model, no network).

They catch drift on every PR, before a paid eval would:

1. Every `specone ...` command a skill or agent writes (in backticks or in a
   fenced block) names a real command, real subcommands, only real flags and,
   for positionals with fixed choices, a real choice (PLUGIN-BASE-AC07: no
   skill names a command that does not exist; CLI-CORE-AC05: the command set).
2. Every JSON field a skill tells the model to read from a command's `--json`
   output exists in that command's schema in `docs/schemas/` (CLI-CORE-AC03:
   outputs satisfy their schema files). The mapping is curated by hand, so a
   renamed field fails here instead of in a paid eval.

The portable copies under `templates/skills/` are already checked against
`make skills` by `test_tools.py`
(`test_INSTALL_ANY_TOOL_AC02_portable_tree_matches_plugin_skills`).
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import unittest
from pathlib import Path
from typing import Any

from specone.cli import _build

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
PROMPTS = sorted((REPO / "plugin" / "skills").glob("*/*.md")) + sorted(
    (REPO / "plugin" / "agents").glob("*.md")
)
SCHEMAS = REPO / "docs" / "schemas"

INLINE_RE = re.compile(r"`(specone\s[^`]*)`")
FENCE_RE = re.compile(r"^```.*?$(.*?)^```", re.MULTILINE | re.DOTALL)
SHELL_STOP = ("<<", "|", "&&", ";", ">", "2>")
# A placeholder stands for a value: `<ID>`, `"<name>"`, `<file>...`, `...`, `-`.
PLACEHOLDER_RE = re.compile(r"^(<[^>]+>(\.\.\.)?|\.\.\.|-)$")

# Known prompt/CLI mismatches, as (file name, command prefix): reported, not hidden.
KNOWN_COMMAND_MISMATCHES: dict[tuple[str, str], str] = {}

# (prompt file, command whose `--json` output is read, field paths the prompt names).
# `a[].b` walks into array items. Keep one row per prompt and command.
FIELD_READS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "skills/implement/SKILL.md",
        "context",
        (
            "state.lane",
            "state.state",
            "state.last_run",
            "app.test",
            "design.tasks",
            "design.tasks[].done",
            "patterns",
        ),
    ),
    (
        "skills/implement/SKILL.md",
        "testrun",
        (
            "run.collection_error",
            "run.matched",
            "run.output_tail",
        ),
    ),
    ("skills/implement/SKILL.md", "state", ("runs", "history")),
    ("skills/implement/SKILL.md", "stack", ("apps[].interpreter", "test_command.command")),
    (
        "skills/implement/SKILL.md",
        "lane",
        (
            "exceeded",
            "exceeded[].limit",
            "exceeded[].max",
            "exceeded[].actual",
        ),
    ),
    ("skills/implement/SKILL.md", "findings-scope", ("diff_file",)),
    (
        "skills/plan/SKILL.md",
        "context",
        (
            "state.lane",
            "state.state",
            "app.name",
            "design.missing_acs",
        ),
    ),
    ("skills/plan/SKILL.md", "next", ("step", "command")),
    (
        "skills/verify/SKILL.md",
        "context",
        (
            "app.test",
            "app.lint",
            "app.typecheck",
            "spec.frontmatter",
        ),
    ),
    (
        "skills/verify/SKILL.md",
        "stack",
        (
            "apps[].interpreter",
            "test_command.action",
            "test_command.command",
        ),
    ),
    ("skills/fix/SKILL.md", "context", ("state.question",)),
    (
        "skills/fix/SKILL.md",
        "testrun",
        (
            "run.collection_error",
            "run.matched",
            "run.output_tail",
            "run.exit_code",
        ),
    ),
    ("skills/fix/SKILL.md", "map", ("specs", "specs[].acs", "unmapped")),
    ("skills/fix/SKILL.md", "next", ("action", "command")),
    ("skills/review/SKILL.md", "state", ("lane", "state")),
    ("skills/review/SKILL.md", "context", ("app.name",)),
    (
        "skills/review/SKILL.md",
        "findings-scope",
        (
            "base",
            "reuse",
            "open_findings",
            "changed_files",
            "last_review",
            "diff_file",
        ),
    ),
    ("skills/done/SKILL.md", "state", ("state", "lane")),
    ("skills/done/SKILL.md", "next", ("reason",)),
    ("skills/done/SKILL.md", "map", ("fill.added",)),
    ("skills/done/SKILL.md", "stack", ("apps[].changed",)),
    ("skills/done/SKILL.md", "validate", ("issues[].code",)),
    ("skills/spec/SKILL.md", "next", ("action", "step", "command", "cli_command")),
    ("skills/spec/SKILL.md", "validate", ("counts.errors",)),
    (
        "skills/spec/SKILL.md",
        "lane",
        (
            "exceeded",
            "exceeded_size",
            "exceeded_size[].limit",
            "refusals",
        ),
    ),
    ("skills/spec/SKILL.md", "state", ("state", "lane")),
    (
        "skills/spec/SKILL.md",
        "context",
        (
            "spec.file",
            "spec.frontmatter",
            "design.tasks",
            "design.tasks[].done",
            "state.last_run",
            "state.question",
        ),
    ),
    ("skills/status/SKILL.md", "status", ("specs",)),
    (
        "skills/status/SKILL.md",
        "validate",
        (
            "issues",
            "counts.specs",
            "issues[].spec_id",
            "issues[].severity",
            "issues[].file",
            "issues[].line",
            "issues[].message",
            "issues[].hint",
        ),
    ),
    ("skills/help/SKILL.md", "next", ("action",)),
    ("skills/init/SKILL.md", "init", ("apps", "modules", "created", "knowledge_templates")),
    (
        "skills/init/SKILL.md",
        "stack",
        (
            "apps[].interpreter",
            "test_command.action",
            "test_command.command",
        ),
    ),
    ("skills/security/SKILL.md", "next", ("action",)),
    (
        "skills/security/SKILL.md",
        "stack",
        (
            "apps[].name",
            "apps[].path",
            "apps[].package_manager",
            "apps[].commands.test",
            "test_command.action",
            "test_command.command",
        ),
    ),
    (
        "skills/security/SKILL.md",
        "audit",
        (
            "advisories[].package",
            "advisories[].version",
            "advisories[].id",
            "advisories[].severity.level",
            "advisories[].fixed",
            "advisories[].upgrade_to",
            "advisories[].upgrade_major",  # AUDIT-MAJOR-AC02
            "not_checkable[].reason",
            "checked",
            "warnings",
        ),
    ),
    ("agents/implementer.md", "context", ("design.file",)),
)


def prompt_commands(text: str) -> list[str]:
    """Lists every `specone ...` command a prompt writes.

    Args:
        text: The prompt file's text.

    Returns:
        Each command with whitespace collapsed: inline code spans (which may
        wrap lines) and fenced-block lines that start with `specone `.
    """
    found = [" ".join(m.group(1).split()) for m in INLINE_RE.finditer(text)]
    for block in FENCE_RE.finditer(text):
        found += [
            line.strip()
            for line in block.group(1).splitlines()
            if line.strip().startswith("specone ")
        ]
    return found


def subparsers_of(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    """Returns a parser's subcommands by name (empty when it has none).

    Args:
        parser: Any argparse parser.

    Returns:
        The subcommand name to parser map.
    """
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


def check_command(top: argparse.ArgumentParser, command: str) -> list[str]:
    """Checks one prompt command against the real parser.

    Args:
        top: The CLI's top-level parser.
        command: The command text, starting with `specone`.

    Returns:
        The problems found, empty when the command is valid.
    """
    words = shlex.split(command)[1:]
    parser, problems, path = top, [], ["specone"]
    positionals = [a for a in parser._actions if not a.option_strings]
    index, i = 0, 0
    while i < len(words):
        word = words[i]
        i += 1
        if word in SHELL_STOP or word.startswith("<<"):  # `<<'EOF'` splits to `<<EOF`
            break
        if word.startswith("-") and word != "-":
            name = word.split("=", 1)[0]
            action = parser._option_string_actions.get(name)
            if action is None:
                problems.append(f"{' '.join(path)}: unknown flag {name}")
            elif action.nargs != 0 and "=" not in word:
                i += 1  # skip the flag's value
            continue
        if PLACEHOLDER_RE.match(word):
            index += 1
            continue
        commands = subparsers_of(parser)
        if commands:
            if word not in commands:
                problems.append(f"{' '.join(path)}: unknown command {word}")
                break
            parser, path = commands[word], [*path, word]
            positionals = [a for a in parser._actions if not a.option_strings]
            index = 0
            continue
        if index < len(positionals):
            choices = positionals[index].choices
            if choices is not None and word not in choices:
                problems.append(f"{' '.join(path)}: {word} is not one of {sorted(choices)}")
            if positionals[index].nargs not in ("*", "+"):
                index += 1
    return problems


def schema_has(schema: dict[str, Any], path: str) -> bool:
    """Tells whether a field path exists in a JSON Schema.

    Args:
        schema: The schema (or sub-schema).
        path: A dotted path; `name[]` steps into the array's items.

    Returns:
        True when every step is a declared property.
    """
    node = schema
    for part in path.split("."):
        is_array = part.endswith("[]")
        props = node.get("properties", {})
        if part.removesuffix("[]") not in props:
            return False
        node = props[part.removesuffix("[]")]
        if is_array:
            if "items" not in node:
                return False
            node = node["items"]
    return True


class SkillCommandsTest(unittest.TestCase):
    """PLUGIN-BASE-AC07, CLI-CORE-AC05: prompts use only real commands and flags."""

    def test_PLUGIN_BASE_AC07_prompt_commands_are_real_commands_and_flags(self) -> None:
        # covers: PLUGIN-BASE-AC07, CLI-CORE-AC05
        top = _build()[0]
        checked = 0
        for path in PROMPTS:
            for command in prompt_commands(path.read_text(encoding="utf-8")):
                checked += 1
                with self.subTest(file=path.name, command=command):
                    reason = next(
                        (
                            why
                            for (name, prefix), why in KNOWN_COMMAND_MISMATCHES.items()
                            if name == path.name and command.startswith(prefix)
                        ),
                        None,
                    )
                    if reason is not None:
                        self.skipTest(f"known mismatch: {reason}")
                    self.assertEqual(check_command(top, command), [])
        self.assertGreater(checked, 200)

    def test_PLUGIN_BASE_AC07_checker_rejects_drift(self) -> None:
        # covers: PLUGIN-BASE-AC07: the checker itself catches each kind of drift.
        top = _build()[0]
        self.assertEqual(check_command(top, "specone state set <ID> draft --note - --json"), [])
        self.assertEqual(check_command(top, "specone map --json <file>..."), [])
        self.assertEqual(check_command(top, "specone knowledge record <ID> --summary=x"), [])
        self.assertEqual(check_command(top, "specone metrics add <ID> --json <<'EOF'"), [])
        self.assertEqual(check_command(top, "specone audit --json <<'EOF'"), [])
        self.assertEqual(
            check_command(top, "specone build <ID>"), ["specone: unknown command build"]
        )
        self.assertEqual(
            check_command(top, "specone state get <ID> --verbose"),
            ["specone state get: unknown flag --verbose"],
        )
        self.assertEqual(
            check_command(top, "specone state frob"), ["specone state: unknown command frob"]
        )
        self.assertEqual(len(check_command(top, "specone lane <ID> medium --json")), 1)
        self.assertEqual(
            prompt_commands("```sh\nspecone next --json\necho hi\n```\n"), ["specone next --json"]
        )


class SkillFieldsTest(unittest.TestCase):
    """CLI-CORE-AC03: fields the prompts read exist in the commands' schemas."""

    def test_CLI_CORE_AC03_prompt_json_fields_exist_in_schemas(self) -> None:
        # covers: CLI-CORE-AC03
        for prompt, command, fields in FIELD_READS:
            path = REPO / "plugin" / prompt
            # A skill's parts read on demand (v0.8.0) count as part of its SKILL.md.
            parts = sorted(path.parent.glob("*.md")) if path.name == "SKILL.md" else [path]
            text = "\n".join(p.read_text(encoding="utf-8") for p in parts)
            schema = json.loads((SCHEMAS / f"{command}-1.schema.json").read_text(encoding="utf-8"))
            for field in fields:
                with self.subTest(prompt=prompt, command=command, field=field):
                    self.assertTrue(schema_has(schema, field), f"{field} not in {command}")
                    # The prompt still names the field's last step, so the row is live.
                    leaf = field.split(".")[-1].removesuffix("[]")
                    self.assertTrue(leaf in text, f"{prompt} no longer names {leaf}")

    def test_CLI_CORE_AC03_schema_walk_rejects_unknown_fields(self) -> None:
        # covers: CLI-CORE-AC03: the walker fails for a missing step or a non-array.
        schema = json.loads((SCHEMAS / "context-1.schema.json").read_text(encoding="utf-8"))
        self.assertTrue(schema_has(schema, "design.tasks[].covers"))
        self.assertFalse(schema_has(schema, "design.nope"))
        self.assertFalse(schema_has(schema, "app[].name"))


if __name__ == "__main__":
    unittest.main()
