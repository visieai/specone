"""`specone init`: set up specone in a project (spec: CLI-INIT).

Init plans every file it would write, marks each one `create`, `skip`
(exists) or `update` (a broken launcher, or the config's `[knowledge] mode`
line), and then writes the plan unless `--dry-run` is set. Apps and their
stack come from CLI-STACK, so init never opens a manifest or a secret file
itself.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import json
import os
import re
import shlex
import shutil
import stat
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import specone
from specone import __version__, tools, update
from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.frontmatter import FrontMatterError, parse_frontmatter
from specone.modules import Module, render_module, scan_modules
from specone.project import DEFAULT_CONFIG, Project, load_config
from specone.secrets import (
    ENV_EXAMPLES,
    MAX_TEXT_BYTES,
    SecretRules,
    config_warning,
    current_rules,
    deny_forms,
    deny_rule_matches,
    git,
    git_text,
    ignored_warnings,
    is_regular_file,
    is_secret,
    read_bounded,
    read_text_bounded,
    walk_files,
)
from specone.stack.apps import AppRef
from specone.stack.detect import apps_from_config, detect
from specone.stack.files import ReadError, list_files, read_text
from specone.stack.model import AppStack, Detection
from specone.stack.stackmd import render_stack_deps_md, render_stack_md, today
from specone.upgrade import migrate
from specone.validate import APP_NAME_RE

SCHEMA = "specone.init/1"
# INIT-CONFLICT-HELP-AC02: `--replace-skills` with no tools to check.
NO_TOOLS = "no tools to check; pass --tools <list>"
TEMPLATES = Path(__file__).parent / "templates"
KNOWLEDGE_FILES = (
    "product.md",
    "workflow.md",
    "stack.md",
    "architecture.md",
    "domain.md",
    "integrations.md",
    "lessons.md",
)
STATE_DIRS = (".specone/state/", ".specone/reports/")
SPECS_DIR = "specs/features/"
CONFIG_PATH = ".specone/config.toml"
AGENTS_PATH = "AGENTS.md"
LAUNCHER_PATH = ".specone/bin/specone"
WINDOWS_LAUNCHER_PATH = f"{LAUNCHER_PATH}.cmd"
LAUNCHER_MARKER = "# specone-launcher: 1"
GITIGNORE_PATH = ".specone/.gitignore"
SPECIFY_DIR = ".specify"
AUDIT_WORKFLOW_PATH = ".github/workflows/specone-audit.yml"
CHECK_WORKFLOW_PATH = ".github/workflows/specone-check.yml"
AUDIT_FIRST_LINE_RE = re.compile(r"^# written by specone (\S+)\s*$")
GITIGNORE_TEXT = (
    "# specone runtime files (written by `specone init`)\n"
    "*.lock\nstate/\n*.handoff.md\nreports/\nbackup/\n"
)
# `state/` holds only local working files since 0.2.0 (D0045); `backup/` holds
# skill copies replaced by `--replace-skills` (INIT-CONFLICT-HELP-AC02).
GITIGNORE_LINES = ("*.lock", "state/", "*.handoff.md", "reports/", "backup/")
AGENTS_MARKERS = ("## specone", ".specone/bin/specone", "<!-- specone -->")
COMMON_PATH = ".specone/knowledge/common"
COMMON_FILES = (
    "README.md",
    "conventions.md",
    "security.md",
    "dependency-policy.md",
    "review-checklist.md",
    "lessons.md",
    "patterns.md",
)
KNOWLEDGE_MODES = ("common", "apps")
DEFAULT_KNOWLEDGE_MODE = "common"
MODE_RE = re.compile(r'^MODE = (".*")$', re.MULTILINE)
_TABLE_RE = re.compile(r"^\s*\[")
ENV_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_KNOWLEDGE_TABLE_RE = re.compile(r"^\s*\[\s*knowledge\s*\]\s*(#.*)?$")
_MODE_KEY_RE = re.compile(r"^\s*mode\s*=")
_TOOLS_KEY_RE = re.compile(r"^\s*tools\s*=")
_AUDIT_TABLE_RE = re.compile(r"^\s*\[\s*audit\s*\]\s*(#.*)?$")
_SCHEDULE_KEY_RE = re.compile(r"^\s*schedule\s*=")
_CI_TABLE_RE = re.compile(r"^\s*\[\s*ci\s*\]\s*(#.*)?$")
_PR_CHECK_KEY_RE = re.compile(r"^\s*pr_check\s*=")
TARGET_RE = re.compile(r'^TARGET = (".*")$', re.MULTILINE)
GITMODULES_PATH_RE = re.compile(r'^\s*path\s*=\s*("?)(.+?)\1\s*$', re.MULTILINE)
SUBMODULE_CLI = ("plugin", "cli", "bin", "specone")

CONFIG_HEAD = """\
# specone configuration. Written by `specone init`; see docs/guide.md.
specs_dir = "specs/features"
"""

# INIT-DEFAULT-QUIET-AC01: the `[reviewers] code` value init writes; CONFIG_TAIL
# and `_unread_settings` both use it, so the two cannot drift.
DEFAULT_CODE_REVIEWER = "self"

CONFIG_TAIL = (
    """\
[quick]
max_acs = 2
max_apps = 1
max_files = 3
allow_new_dependencies = false

[reviewers]
spec = "self"
code = """
    + f'"{DEFAULT_CODE_REVIEWER}"'
    + """  # Not read by specone yet; kept for a later version.

[size]
max_acs = 7
max_estimated_files = 15
max_apps = 1

[knowledge]
mode = "{{KNOWLEDGE_MODE}}"
common_path = ".specone/knowledge/common"
file_token_budget = 1500

[agents]
max_context_tokens = 40000
max_tool_calls = 60

[models]
# Claude Code model aliases (sonnet, opus, haiku, fable) or inherit (your
# main model). `light`: the spec review and the knowledge step (done and init).
# `default`: not read by any step yet (agents use the main model).
# Other AI agents ignore these.
default = "inherit"
light = "sonnet"
"""
)

Action = Literal["create", "skip", "update"]
LauncherMode = Literal["relative", "plugin", "absolute", "module"]


@dataclass(frozen=True)
class PlannedFile:
    """One file or folder init would write (CLI-INIT-AC02, AC03).

    Attributes:
        path: Root-relative POSIX path; folders end with `/`.
        action: `create`, `skip` (exists) or `update` (broken launcher).
        content: The text to write, None for folders and skipped files.
        mode: `0o755` for the launcher, else None.
    """

    path: str
    action: Action
    content: str | None
    mode: int | None


@dataclass(frozen=True)
class Launcher:
    """How the launcher finds the CLI (CLI-INIT-AC05).

    Attributes:
        mode: `relative`, `plugin`, `absolute` or `module`.
        target: A path relative to `.specone/bin/` (relative), an absolute path
            (absolute), or `specone` (plugin and module).
    """

    mode: LauncherMode
    target: str


@dataclass(frozen=True)
class InitPlan:
    """Everything init would do.

    Attributes:
        files: Planned files, in write order.
        warnings: Warnings in their JSON form (from detection).
        agents_section: The section to add to an existing AGENTS.md, else None.
        launcher: The chosen launcher.
        knowledge_mode: `common` or `apps` (CLI-INIT-AC06).
        modules: The modules found in `apps` mode, else empty.
        tools: The skill items for `--tools` (INSTALL-ANY-TOOL-AC02).
    """

    files: tuple[PlannedFile, ...]
    warnings: tuple[dict[str, Any], ...]
    agents_section: str | None
    launcher: Launcher
    knowledge_mode: str = DEFAULT_KNOWLEDGE_MODE
    modules: tuple[Module, ...] = ()
    tools: tuple[tools.ToolItem, ...] = ()


def _migrate_old_names(root: Path, write: bool) -> tuple[list[str], list[dict[str, Any]]]:
    """Updates spec records that use names from before 0.6 (CLI-INIT-AC07).

    Args:
        root: The project root.
        write: False for a dry run.

    Returns:
        The records that use old names (rewritten when `write`), and a
        `record_unreadable` warning per record that was skipped
        (CLI-HARDENING-AC04).
    """
    path = root / CONFIG_PATH
    config = load_config(path) if path.is_file() else dict(DEFAULT_CONFIG)
    warnings: list[dict[str, Any]] = []
    return migrate(Project(root, config, path.is_file()), write, warnings=warnings), warnings


def register(subparsers: Subparsers) -> None:
    """Adds `specone init [--app NAME=PATH]... [--knowledge MODE] [--tools LIST] [--dry-run]`.

    Also `--replace-skills` (INIT-CONFLICT-HELP) and the workflow flags.

    Args:
        subparsers: The CLI's subparsers object.
    """
    parser = add_command(
        subparsers,
        "init",
        "set up specone in this project (config, knowledge files, launcher)",
        needs_config=False,
    )
    parser.add_argument(
        "--app",
        action="append",
        default=[],
        metavar="NAME=PATH",
        help="an app to set up (repeatable); replaces app detection",
    )
    parser.add_argument(
        "--knowledge",
        choices=KNOWLEDGE_MODES,
        default=None,
        help="knowledge mode: common, or apps (one file per module of each app)",
    )
    parser.add_argument(
        "--tools",
        default=None,
        metavar="LIST",
        help="place the specone skills for these AI tools, comma-separated: "
        + ", ".join(tools.TOOL_NAMES),
    )
    schedule = parser.add_mutually_exclusive_group()
    schedule.add_argument(
        "--audit-schedule",
        action="store_true",
        help=f"add the weekly dependency check workflow ({AUDIT_WORKFLOW_PATH})",
    )
    schedule.add_argument(
        "--no-audit-schedule",
        action="store_true",
        help="save the answer no: write [audit] schedule = false in the config",
    )
    pr_check = parser.add_mutually_exclusive_group()
    pr_check.add_argument(
        "--pr-check",
        action="store_true",
        help=f"add the pull request check workflow ({CHECK_WORKFLOW_PATH})",
    )
    pr_check.add_argument(
        "--no-pr-check",
        action="store_true",
        help="save the answer no: write [ci] pr_check = false in the config",
    )
    parser.add_argument(
        "--replace-skills",
        action="store_true",
        help="replace each conflicting specone-* skill folder with the current skill; "
        "the old copy is kept in .specone/backup/skills/",
    )
    parser.add_argument("--dry-run", action="store_true", help="list what would be written")
    parser.set_defaults(run=run)


def parse_app_args(values: Sequence[str], root: Path) -> list[AppRef] | None:
    """Parses the `--app NAME=PATH` values (CLI-INIT-AC01).

    Args:
        values: The raw values.
        root: The project root.

    Returns:
        The apps, or None when no value was given (detect them instead).

    Raises:
        UsageError: For a value without `=`, a bad or duplicate name, or a
            path that is outside the root or not an existing folder (exit 2).
    """
    if not values:
        return None
    base = root.resolve()
    refs: list[AppRef] = []
    for value in values:
        name, sep, raw = value.partition("=")
        if not sep or not raw:
            raise UsageError(f"--app needs NAME=PATH, got: {value}")
        if not APP_NAME_RE.match(name):
            raise UsageError(f"--app: invalid app name: {name!r}")
        if any(ref.name == name for ref in refs):
            raise UsageError(f"--app: duplicate app name: {name}")
        folder = (base / raw).resolve()
        if not folder.is_relative_to(base):
            raise UsageError(f"--app: path is outside the project: {raw}")
        if not folder.is_dir():
            raise UsageError(f"--app: folder does not exist: {raw}")
        refs.append(AppRef(name, folder.relative_to(base).as_posix() or "."))
    return refs


def toml_str(value: str) -> str:
    r"""Renders a TOML basic string (a JSON string is a valid one).

    A non-BMP character becomes `\UXXXXXXXX`: JSON's surrogate pair is not
    valid TOML (FIX-DEPS-INIT-AC03).
    """
    parts = (f"\\U{ord(c):08X}" if ord(c) > 0xFFFF else json.dumps(c)[1:-1] for c in value)
    return '"' + "".join(parts) + '"'


def tools_line(names: Sequence[str]) -> str:
    """Renders the config's `tools` line (INSTALL-ANY-TOOL-AC03).

    Args:
        names: The tool names, in table order.

    Returns:
        `tools = ["claude", "codex"]`.
    """
    return f"tools = [{', '.join(toml_str(n) for n in names)}]"


def set_tools_line(text: str, names: Sequence[str]) -> str:
    """Sets the top-level `tools` line of an existing config (INSTALL-ANY-TOOL-AC03).

    Only that line changes: it is replaced when present before the first
    table, else added right before the first table (top-level keys must come
    before any table in TOML).

    Args:
        text: The config text.
        names: The tool names to record, in table order.

    Returns:
        The new text; equal to `text` when nothing needs to change.
    """
    line = tools_line(names)
    lines = text.splitlines()
    first = next((i for i, ln in enumerate(lines) if _TABLE_RE.match(ln)), len(lines))
    found = next((i for i in range(first) if _TOOLS_KEY_RE.match(lines[i])), None)
    if found is not None:
        if lines[found] == line:
            return text
        lines[found] = line
    else:
        at = first
        while at > 0 and not lines[at - 1].strip():
            at -= 1
        lines.insert(at, line)
    return "\n".join(lines) + "\n"


def recorded_tools(config: Mapping[str, Any]) -> list[str]:
    """Reads the tool names recorded in the config (INSTALL-ANY-TOOL-AC03).

    Args:
        config: The loaded config.

    Returns:
        The known names, in table order; unknown values are ignored.
    """
    value = config.get("tools")
    if not isinstance(value, list):
        return []
    return tools.order_tools([v for v in value if isinstance(v, str)])


def app_block(app: AppStack) -> str:
    """Renders one `[[apps]]` block (CLI-INIT-AC02, AC03).

    Args:
        app: The detected app.

    Returns:
        The block: name, path, kind and each detected command, ending in a
        newline.
    """
    lines = [
        "[[apps]]",
        f"name = {toml_str(app.name)}",
        f"path = {toml_str(app.path)}",
        f"kind = {toml_str(app.kind)}",
    ]
    lines += [
        f"{key} = {toml_str(value)}"
        for key, value in app.commands.to_dict().items()
        if value is not None
    ]
    return "\n".join(lines) + "\n"


def render_config(
    apps: Sequence[AppStack],
    mode: str = DEFAULT_KNOWLEDGE_MODE,
    tool_names: Sequence[str] = (),
) -> str:
    """Renders `.specone/config.toml` (CLI-INIT-AC02, AC06).

    Args:
        apps: The detected apps.
        mode: The knowledge mode, `common` or `apps`.
        tool_names: The `--tools` names to record (INSTALL-ANY-TOOL-AC03).

    Returns:
        The TOML text: brief section 10 defaults plus one `[[apps]]` entry
        per app, leaving out commands that were not detected.
    """
    parts = [CONFIG_HEAD + (tools_line(tool_names) + "\n" if tool_names else "")]
    parts += [app_block(app) for app in apps]
    parts.append(CONFIG_TAIL.replace("{{KNOWLEDGE_MODE}}", mode))
    return "\n".join(parts)


def set_knowledge_mode(text: str, mode: str) -> str:
    """Sets `[knowledge] mode` in an existing config's text (CLI-INIT-AC06).

    Only the `mode` line changes: it is replaced when present, added right
    after the `[knowledge]` header when missing, and a `[knowledge]` table is
    appended when the config has none. A missing line already means
    `common`, so setting `common` there changes nothing.

    Args:
        text: The config text.
        mode: `common` or `apps`.

    Returns:
        The new text; equal to `text` when nothing needs to change.
    """
    line = f"mode = {toml_str(mode)}"
    lines = text.splitlines()
    header = next((i for i, ln in enumerate(lines) if _KNOWLEDGE_TABLE_RE.match(ln)), None)
    if header is None:
        if mode == DEFAULT_KNOWLEDGE_MODE:
            return text
        return text.rstrip("\n") + f"\n\n[knowledge]\n{line}\n"
    end = next((i for i in range(header + 1, len(lines)) if _TABLE_RE.match(lines[i])), len(lines))
    found = next((i for i in range(header + 1, end) if _MODE_KEY_RE.match(lines[i])), None)
    if found is None:
        if mode == DEFAULT_KNOWLEDGE_MODE:
            return text
        lines.insert(header + 1, line)
    elif lines[found] == line:
        return text
    else:
        lines[found] = line
    return "\n".join(lines) + "\n"


def knowledge_mode(flag: str | None, config: Mapping[str, Any]) -> str:
    """Chooses the knowledge mode (CLI-INIT-AC06).

    Args:
        flag: The `--knowledge` value, or None.
        config: The existing config (empty when there is none).

    Returns:
        The flag; else a valid existing `[knowledge] mode`; else `common`.
    """
    if flag is not None:
        return flag
    table = config.get("knowledge")
    value = table.get("mode") if isinstance(table, dict) else None
    return value if value in KNOWLEDGE_MODES else DEFAULT_KNOWLEDGE_MODE


def rule_enabled(config: Mapping[str, Any]) -> bool:
    """Tells whether init plans the CLAUDE.md rule block (INIT-NUDGE-AC03).

    Args:
        config: The existing config (empty when there is none).

    Returns:
        False only when `[init] rule` is the TOML boolean false.
    """
    table = config.get("init")
    return not (isinstance(table, dict) and table.get("rule") is False)


def _invalid_mode(flag: str | None, config: Mapping[str, Any]) -> dict[str, Any] | None:
    """Warns when the config's `[knowledge] mode` is not a known value.

    Args:
        flag: The `--knowledge` value, or None.
        config: The existing config.

    Returns:
        A `knowledge_mode_invalid` warning, or None (also when the flag is given).
    """
    table = config.get("knowledge")
    value = table.get("mode") if isinstance(table, dict) else None
    if flag is not None or value is None or value in KNOWLEDGE_MODES:
        return None
    message = (
        f"[knowledge] mode {value!r} in .specone/config.toml is not common or apps; "
        "it is treated as common (fix it, or run specone init --knowledge apps)"
    )
    return {
        "code": "knowledge_mode_invalid",
        "app": None,
        "files": [CONFIG_PATH],
        "message": message,
    }


# INIT-UNREAD-SETTINGS-AC02: settings older configs hold that nothing reads, as
# (table or None for top level, key, label in the warning).
_UNREAD_SETTINGS = (
    (None, "autonomy", "autonomy"),
    ("reviewers", "code", "[reviewers] code"),
    (None, "dependencies", "the [dependencies] table"),
    ("agents", "max_failed_attempts", "[agents] max_failed_attempts"),
)


def set_audit_schedule_off(text: str) -> str:
    """Sets `[audit] schedule = false` in a config's text (SCHEDULED-AUDIT-AC04).

    Only that line changes: it is replaced when present, added right after
    the `[audit]` header when missing, and an `[audit]` table is appended
    when the config has none.

    Args:
        text: The config text.

    Returns:
        The new text; equal to `text` when nothing needs to change.
    """
    return _set_false(text, "audit", _AUDIT_TABLE_RE, "schedule", _SCHEDULE_KEY_RE)


def set_pr_check_off(text: str) -> str:
    """Sets `[ci] pr_check = false` in a config's text (FLOW-SHIP-AC03).

    Args:
        text: The config text.

    Returns:
        The new text; equal to `text` when nothing needs to change.
    """
    return _set_false(text, "ci", _CI_TABLE_RE, "pr_check", _PR_CHECK_KEY_RE)


def _set_false(
    text: str, table: str, table_re: re.Pattern[str], key: str, key_re: re.Pattern[str]
) -> str:
    """Sets `[<table>] <key> = false`; only that line changes."""
    line = f"{key} = false"
    lines = text.splitlines()
    header = next((i for i, ln in enumerate(lines) if table_re.match(ln)), None)
    if header is None:
        return text.rstrip("\n") + f"\n\n[{table}]\n{line}\n"
    end = next((i for i in range(header + 1, len(lines)) if _TABLE_RE.match(lines[i])), len(lines))
    found = next((i for i in range(header + 1, end) if key_re.match(lines[i])), None)
    if found is None:
        lines.insert(header + 1, line)
    elif lines[found] == line:
        return text
    else:
        lines[found] = line
    return "\n".join(lines) + "\n"


def _unread_settings(config: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Warns about each setting in the config that specone does not read yet.

    Args:
        config: The existing config.

    Returns:
        One `unread_setting` warning per such key present (INIT-UNREAD-SETTINGS-AC02),
        except `[reviewers] code` holding init's own value (INIT-DEFAULT-QUIET-AC01).
    """
    warnings: list[dict[str, Any]] = []
    for table_name, key, label in _UNREAD_SETTINGS:
        table = config.get(table_name) if table_name else config
        if not isinstance(table, Mapping) or key not in table:
            continue
        # INIT-DEFAULT-QUIET-AC01: init's own `[reviewers] code` is not warned
        # about; any other value, case or type still is (AC02).
        value = table[key]
        if (table_name, key) == ("reviewers", "code") and (
            isinstance(value, str) and value == DEFAULT_CODE_REVIEWER
        ):
            continue
        message = (
            f"{label} in .specone/config.toml has no effect yet: specone does not "
            "read it (you can remove it)"
        )
        warnings.append(
            {"code": "unread_setting", "app": None, "files": [CONFIG_PATH], "message": message}
        )
    return warnings


def agents_section(template: str) -> str:
    """Builds the specone section to add to an existing AGENTS.md (CLI-INIT-AC03).

    Args:
        template: The AGENTS.md template text.

    Returns:
        `## specone`, then the template without its title and with each `## `
        heading turned into `### `; ends with one newline.
    """
    lines = template.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    body = "\n".join("#" + ln if ln.startswith("## ") else ln for ln in lines).strip()
    return f"## specone\n\n{body}\n"


def _agents_appended(root: Path, section: str) -> str | None:
    """The existing AGENTS.md with the comment-marked section added (INIT-AGENTS-AC03).

    Args:
        root: The project root.
        section: The specone section from `agents_section`.

    Returns:
        The whole new text: the old bytes unchanged, a newline when the file did
        not end with one, a blank line (none for an empty file), then the block
        in the file's own line ending (CRLF when its first line ends in CRLF).
        None for a link, a file the bounded reader refuses (over
        `MAX_TEXT_BYTES`, not a regular file; CLI-HARDENING) or one that
        cannot be read as UTF-8.
    """
    path = root / AGENTS_PATH
    if path.is_symlink() or not path.is_file():
        return None
    try:
        data = read_bounded(path, MAX_TEXT_BYTES)
        if len(data) > MAX_TEXT_BYTES:
            return None
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    first = text.split("\n", 1)[0] + "\n" if "\n" in text else ""
    newline = "\r\n" if first.endswith("\r\n") else "\n"
    block = f"<!-- specone -->\n{section}<!-- /specone -->\n".replace("\n", newline)
    if not text:
        return block
    if not text.endswith("\n"):
        text += newline
    return text + newline + block


def default_cli_bin() -> Path:
    """Returns the `bin/specone` script next to this package's `src` folder."""
    return Path(specone.__file__).resolve().parents[2] / "bin" / "specone"


def submodule_cli(root: Path) -> Path | None:
    """Finds the CLI of a specone git submodule in the project (CLI-INIT-AC05).

    Reads `path = <value>` lines of `.gitmodules` (git config syntax) with a
    regex, so it also works in a plain copy without `git`.

    Args:
        root: The project root.

    Returns:
        `<submodule>/plugin/cli/bin/specone` of the first listed path inside the
        project that holds it and a root `specone` launcher, else None (also
        for a missing or unreadable `.gitmodules`, a symlink, a non-regular
        file or one over `secrets.MAX_TEXT_BYTES`).
    """
    try:
        data = read_bounded(root / ".gitmodules", MAX_TEXT_BYTES)
    except OSError:
        return None
    if len(data) > MAX_TEXT_BYTES:  # CLI-HARDENING-AC04: refused like a missing file
        return None
    text = data.decode("utf-8", errors="replace")
    base = root.resolve()
    for match in GITMODULES_PATH_RE.finditer(text):
        folder = (base / match.group(2)).resolve()
        if not folder.is_relative_to(base) or folder == base:
            continue
        cli = folder.joinpath(*SUBMODULE_CLI)
        if cli.is_file() and (folder / "specone").is_file():
            return cli
    return None


def choose_launcher(root: Path, cli_bin: Path, env: Mapping[str, str]) -> Launcher:
    """Chooses how the launcher finds the CLI (CLI-INIT-AC05).

    Order: the running CLI inside the project, a specone git submodule in
    the project, the Claude Code plugin, else the running CLI's absolute
    path. The first two give a launcher that works in every clone.

    Args:
        root: The project root.
        cli_bin: The `bin/specone` script of the running CLI.
        env: The environment (`CLAUDE_PLUGIN_ROOT`, `CLAUDE_CODE_PLUGIN_CACHE_DIR`).

    Returns:
        `module` when there is no script, `relative` when it (or a specone
        submodule) is inside the project, `plugin` when it is in a Claude
        Code plugin, else `absolute`.
    """
    if not cli_bin.is_file():
        return Launcher("module", "specone")
    cli = cli_bin.resolve()
    base = root.resolve()
    if cli.is_relative_to(base):
        return _relative_launcher(base, cli)
    submodule = submodule_cli(root)
    if submodule is not None:
        return _relative_launcher(base, submodule)
    if update.in_plugin(cli, env):
        return Launcher("plugin", "specone")
    return Launcher("absolute", str(cli))


def _relative_launcher(base: Path, cli: Path) -> Launcher:
    """Builds a `relative` launcher from `.specone/bin/` to a CLI inside the project."""
    rel = os.path.relpath(cli, base / ".specone" / "bin")
    return Launcher("relative", Path(rel).as_posix())


def render_launcher(launcher: Launcher) -> str:
    """Renders the launcher script from `templates/launcher.tmpl`.

    Args:
        launcher: The chosen launcher.

    Returns:
        The Python script text.
    """
    text = (TEMPLATES / "launcher.tmpl").read_text(encoding="utf-8")
    return (
        text.replace("{{MODE}}", json.dumps(launcher.mode))
        .replace("{{TARGET}}", json.dumps(launcher.target))
        .replace("{{VERSION}}", __version__)
    )


def _json_value(pattern: re.Pattern[str], text: str) -> str | None:
    """Reads a JSON string assigned on a launcher line, or None."""
    match = pattern.search(text)
    if match is None:
        return None
    try:
        value = json.loads(match.group(1))
    except ValueError:
        return None
    return value if isinstance(value, str) else None


def launcher_is_broken(text: str, launcher_dir: Path) -> bool:
    """Tells whether an existing launcher points at a CLI that is gone (AC05).

    Args:
        text: The launcher's text.
        launcher_dir: The folder that holds the launcher.

    Returns:
        True only for a specone launcher in `relative` or `absolute` mode
        whose target file does not exist.
    """
    if LAUNCHER_MARKER not in text.splitlines():
        return False
    mode = _json_value(MODE_RE, text)
    target = _json_value(TARGET_RE, text)
    if target is None or mode not in ("relative", "absolute"):
        return False
    path = os.path.normpath(os.path.join(launcher_dir, target)) if mode == "relative" else target
    return not os.path.isfile(path)


def _knowledge_text(name: str, app: AppStack, date: str) -> str:
    """Renders one knowledge file for an app."""
    if name == "stack.md":
        return render_stack_md(app, confirmed=False, date=date)
    text = (TEMPLATES / "knowledge" / name).read_text(encoding="utf-8")
    return text.replace("{{APP}}", app.name).replace("{{PATH}}", app.path).replace("{{DATE}}", date)


def _is_real_dir(path: Path) -> bool:
    """Tells whether a path is a folder and not a symlink (lstat, never followed).

    Args:
        path: The path.

    Returns:
        True for a real folder.
    """
    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except OSError:
        return False


def _file(root: Path, path: str, content: str, mode: int | None = None) -> PlannedFile:
    """Plans a file: `skip` when the path exists, else `create`."""
    if os.path.lexists(root / path):
        return PlannedFile(path, "skip", None, None)
    return PlannedFile(path, "create", content, mode)


def _gitignore_file(root: Path) -> PlannedFile:
    """Plans `.specone/.gitignore`: create it, or add the missing specone lines (AC03).

    User lines are kept; a file that cannot be read is skipped.
    """
    path = root / GITIGNORE_PATH
    if not os.path.lexists(path):
        return PlannedFile(GITIGNORE_PATH, "create", GITIGNORE_TEXT, None)
    try:
        text = read_text(path)
    except ReadError:
        return PlannedFile(GITIGNORE_PATH, "skip", None, None)
    present = {line.strip() for line in text.splitlines()}
    missing = [line for line in GITIGNORE_LINES if line not in present]
    if not missing or path.is_symlink():
        return PlannedFile(GITIGNORE_PATH, "skip", None, None)
    sep = "" if not text or text.endswith("\n") else "\n"
    return PlannedFile(GITIGNORE_PATH, "update", text + sep + "\n".join(missing) + "\n", None)


GITATTRIBUTES_PATH = ".gitattributes"
MERGE_DRIVER = "specone-state"  # STATE-MERGE-AC04: the `state.json` merge driver's name


def gitattributes_line(specs_dir: str) -> str:
    """The `.gitattributes` line that names the merge driver for every `state.json`."""
    folder = specs_dir.strip().removeprefix("./").strip("/")
    return f"{folder}/*/state.json merge={MERGE_DRIVER}"


def _gitattributes_file(root: Path, specs_dir: str) -> PlannedFile:
    """Plans `.gitattributes`: create it, or add the driver line at the end (STATE-MERGE-AC04).

    Other lines never change; a symlink or a file that cannot be read is skipped.
    """
    line = gitattributes_line(specs_dir)
    path = root / GITATTRIBUTES_PATH
    if not os.path.lexists(path):
        return PlannedFile(GITATTRIBUTES_PATH, "create", line + "\n", None)
    try:
        text = read_text(path)
    except ReadError:
        return PlannedFile(GITATTRIBUTES_PATH, "skip", None, None)
    if line in {item.strip() for item in text.splitlines()} or path.is_symlink():
        return PlannedFile(GITATTRIBUTES_PATH, "skip", None, None)
    sep = "" if not text or text.endswith("\n") else "\n"
    return PlannedFile(GITATTRIBUTES_PATH, "update", text + sep + line + "\n", None)


def _driver_warning(code: str, message: str) -> dict[str, Any]:
    """A `merge_driver_kept` or `merge_driver_not_set` warning (STATE-MERGE-AC04)."""
    return {"code": code, "app": None, "files": [], "message": message}


def _local_config(root: Path, key: str) -> str | None:
    """Reads one key of the local git config, or None when it is not set."""
    return git_text(root, "config", "--local", "--get", key)


def merge_driver(root: Path, write: bool) -> tuple[dict[str, str], dict[str, Any] | None]:
    """Sets the `specone-state` merge driver in the local git config (STATE-MERGE-AC04).

    Git runs a driver at the top of the work tree, so the launcher path is
    relative to it. A driver set to something else is kept.

    Args:
        root: The project root.
        write: False for a dry run: report what would be set.

    Returns:
        `{"action", "driver"}` (`set`, `unchanged`, `kept` or `skipped`) and a
        warning or None.
    """
    prefix = git(root, "rev-parse", "--show-prefix")
    if prefix is None:
        message = (
            "not a git repository: the state.json merge driver is not set; "
            "run specone init again inside git"
        )
        return {"action": "skipped", "driver": ""}, _driver_warning("merge_driver_not_set", message)
    launcher = shlex.quote(os.fsdecode(prefix).strip() + LAUNCHER_PATH)
    driver = f"{launcher} state merge %O %A %B %P"
    wanted = {"name": "specone state.json merge", "driver": driver}
    current = {key: _local_config(root, f"merge.{MERGE_DRIVER}.{key}") for key in wanted}
    if current["driver"] is not None and current["driver"] != driver:
        message = (
            f"git config merge.{MERGE_DRIVER}.driver is {current['driver']!r}, not {driver!r}; "
            "it was kept"
        )
        return {"action": "kept", "driver": current["driver"]}, _driver_warning(
            "merge_driver_kept", message
        )
    if current == wanted:
        return {"action": "unchanged", "driver": driver}, None
    for key, value in wanted.items():
        if write and git(root, "config", "--local", f"merge.{MERGE_DRIVER}.{key}", value) is None:
            message = f"git config merge.{MERGE_DRIVER}.{key} could not be set"
            return {"action": "skipped", "driver": ""}, _driver_warning(
                "merge_driver_not_set", message
            )
    return {"action": "set", "driver": driver}, None


CLAUDE_SETTINGS_PATH = ".claude/settings.json"
PROMPT_SUGGESTION_KEY = "promptSuggestionEnabled"


def claude_deny_rules(rules: SecretRules | None = None) -> list[str]:
    """The Claude Code deny rules for the secret list (SECRET-GUARD-AC04, SECRET-LIST-AC08).

    The built-in patterns in list order, then the project's adding
    `[secrets] files` entries in config order, in Claude Code's rule forms
    (`secrets.deny_forms`): bare names match at any depth (gitignore syntax);
    `Read` also covers Grep and Glob, `Edit` every editing tool.

    Args:
        rules: The project's rules (default: the active rules).
    """
    return [f"{tool}({form})" for form in deny_forms(rules) for tool in ("Read", "Edit")]


def secret_allow_warnings(
    root: Path, settings: PlannedFile | None, rules: SecretRules
) -> list[dict[str, Any]]:
    """One `secret_allow_denied` warning per allowed file a deny rule still refuses (AC08).

    Claude Code deny rules have no exceptions, so an example env file or a
    file a `!` entry allows stays refused there while such a rule is kept.

    Args:
        root: The project root.
        settings: The planned `.claude/settings.json` (None: not wanted).
        rules: The project's rules.

    Returns:
        The warnings, by file.
    """
    if settings is None:
        return []
    try:
        text = (
            settings.content
            if settings.content is not None
            else read_text(root / CLAUDE_SETTINGS_PATH)
        )
        data = json.loads(text)
    except (ReadError, ValueError, RecursionError):
        return []
    permissions = data.get("permissions") if isinstance(data, dict) else None
    deny = permissions.get("deny") if isinstance(permissions, dict) else None
    if not isinstance(deny, list):
        return []
    files = sorted(
        {
            path.relative_to(root).as_posix()
            for path in walk_files(root)
            if path.name.lower() in ENV_EXAMPLES
        }
    )
    allowed = [entry.text[1:] for entry in rules.entries if entry.allow]
    files += [rel for rel in allowed if os.path.lexists(root / rel) and not is_secret(rel, rules)]
    warnings: list[dict[str, Any]] = []
    for rel in dict.fromkeys(files):
        rule = next((r for r in deny if isinstance(r, str) and deny_rule_matches(r, rel)), None)
        if rule is None:
            continue
        message = (
            f"{rel} is allowed by specone, but the Claude Code deny rule {rule} in "
            f"{CLAUDE_SETTINGS_PATH} still refuses it (deny rules have no exceptions); the "
            "rule is kept. Narrow or remove it yourself if agents should read this file."
        )
        warnings.append(
            {"code": "secret_allow_denied", "app": None, "files": [rel], "message": message}
        )
    return warnings


PLUGIN_KEY = "specone@specone"


def claude_plugin_enabled(root: Path) -> bool:
    """Tells whether `.claude/settings.json` enables the specone plugin (FIX-BATCH-AC02).

    Args:
        root: The project root.

    Returns:
        True only when `enabledPlugins["specone@specone"]` is `true`; an
        absent, unreadable or non-object file is False.
    """
    try:
        data = json.loads(read_text(root / CLAUDE_SETTINGS_PATH))
    except (ReadError, ValueError, RecursionError):
        return False
    plugins = data.get("enabledPlugins") if isinstance(data, dict) else None
    return isinstance(plugins, dict) and plugins.get(PLUGIN_KEY) is True


def _plugin_warning() -> dict[str, Any]:
    """The `plugin_provides_skills` warning (FIX-BATCH-AC02)."""
    return {
        "code": "plugin_provides_skills",
        "app": None,
        "files": [CLAUDE_SETTINGS_PATH],
        "message": f"the {PLUGIN_KEY} plugin provides the skills; no copies written for claude",
    }


def claude_settings_file(
    root: Path, want: bool, rules: SecretRules | None = None
) -> tuple[PlannedFile | None, dict[str, Any] | None]:
    """Plans `.claude/settings.json` with the secret deny rules (SECRET-GUARD-AC04).

    It also turns prompt suggestions on when the key is absent (INIT-SUGGEST).

    Args:
        root: The project root.
        want: Whether the project uses Claude Code (`--tools claude`, or a
            `.claude/` folder exists).
        rules: The project's secret rules (default: the active rules).

    Returns:
        The planned file (None when not wanted) and a warning (None, or
        `claude_settings_invalid` when the file is not a JSON object).
    """
    if not want:
        return None, None
    path = root / CLAUDE_SETTINGS_PATH
    deny_rules = claude_deny_rules(rules)
    if not os.path.lexists(path):
        fresh = {"permissions": {"deny": deny_rules}, PROMPT_SUGGESTION_KEY: True}
        text = json.dumps(fresh, indent=2) + "\n"
        return PlannedFile(CLAUDE_SETTINGS_PATH, "create", text, None), None
    skip = PlannedFile(CLAUDE_SETTINGS_PATH, "skip", None, None)
    try:
        data = json.loads(read_text(path))
        json.dumps(data)  # one too deep to write back is invalid (FIX-DEPS-INIT-AC03)
    except (ReadError, ValueError, RecursionError):
        data = None
    permissions = data.get("permissions", {}) if isinstance(data, dict) else None
    deny = permissions.get("deny", []) if isinstance(permissions, dict) else None
    if path.is_symlink() or not isinstance(deny, list):
        message = f"{CLAUDE_SETTINGS_PATH} is not a JSON object with a permissions list; left as is"
        warning = {
            "code": "claude_settings_invalid",
            "app": None,
            "files": [CLAUDE_SETTINGS_PATH],
            "message": message,
        }
        return skip, warning
    missing = [rule for rule in deny_rules if rule not in deny]
    if not isinstance(data, dict) or not isinstance(permissions, dict):  # pragma: no cover
        return skip, None  # unreachable: `deny` is a list only inside a dict
    suggest = PROMPT_SUGGESTION_KEY not in data
    if not missing and not suggest:
        return skip, None
    if missing:
        permissions["deny"] = [*deny, *missing]
        data["permissions"] = permissions
    if suggest:
        data[PROMPT_SUGGESTION_KEY] = True  # INIT-SUGGEST-AC01
    return PlannedFile(
        CLAUDE_SETTINGS_PATH, "update", json.dumps(data, indent=2) + "\n", None
    ), None


CLAUDE_MD_PATH = "CLAUDE.md"
DOT_CLAUDE_MD_PATH = ".claude/CLAUDE.md"
RULE_OPEN = "<!-- specone:rule -->"
RULE_CLOSE = "<!-- /specone:rule -->"
RULE_TEXT = (
    "For a new feature or a behaviour change, start with `{spec} <idea>`; for a bug, "
    "`{fix} <bug>`. Small edits (typos, renames, docs) need no spec."
)


def rule_uses_skills(root: Path, tool_names: Sequence[str]) -> bool:
    """Chooses the command form of the rule block (INIT-NUDGE-AC01).

    Args:
        root: The project root.
        tool_names: The config's `tools` line after this run.

    Returns:
        True for the `/specone-spec` skill form: the plugin is not enabled in
        `.claude/settings.json` and `claude` is in the tools line or a
        `.claude/skills/specone-spec` entry exists. False for the plugin form.
    """
    if claude_plugin_enabled(root):
        return False
    skill = root / ".claude" / "skills" / "specone-spec"
    return "claude" in tool_names or os.path.lexists(skill)


def _rule_line(skills: bool) -> str:
    """The rule text in the skill or the plugin command form (INIT-NUDGE-AC01)."""
    if skills:
        return RULE_TEXT.format(spec="/specone-spec", fix="/specone-fix")
    return RULE_TEXT.format(spec="/specone:spec", fix="/specone:fix")


def _with_rule(text: str, rule: str) -> str | None:
    """Puts the rule block in `text` (INIT-NUDGE-AC01).

    Lines are split on line feeds only. Markers match after trailing whitespace is
    stripped; existing line ends are kept and added lines end with a bare line
    feed. On replace the text ends with exactly one line end.

    Args:
        text: The current file text.
        rule: The rule line, without a line end.

    Returns:
        The new text (the same text when the block already holds the rule), or
        None when the marker lines are unpaired, repeated or out of order.
    """
    block = f"{RULE_OPEN}\n{rule}\n{RULE_CLOSE}\n"
    lines = [f"{line}\n" for line in text.split("\n")]
    lines[-1] = lines[-1][:-1]
    if not lines[-1]:
        lines.pop()
    marks = [(at, line.rstrip()) for at, line in enumerate(lines)]
    marks = [(at, mark) for at, mark in marks if mark in (RULE_OPEN, RULE_CLOSE)]
    if not marks:
        if not text:
            return block
        end = "" if text.endswith("\n") else "\n"
        return f"{text}{end}\n{block}"
    if [mark for _at, mark in marks] != [RULE_OPEN, RULE_CLOSE]:
        return None
    start, stop = marks[0][0], marks[1][0]
    if [line.rstrip("\r\n") for line in lines[start + 1 : stop]] == [rule]:
        return text
    new = "".join([*lines[: start + 1], f"{rule}\n", *lines[stop:]])
    body = new.rstrip("\r\n")
    return f"{body}\r\n" if new[len(body) :].startswith("\r\n") else f"{body}\n"


def claude_md_file(
    root: Path, want: bool, skills: bool
) -> tuple[PlannedFile | None, dict[str, Any] | None]:
    """Plans the specone rule block in `CLAUDE.md` (INIT-NUDGE-AC01).

    The target is the root `CLAUDE.md`; when it is missing and
    `.claude/CLAUDE.md` exists, it is that file. A missing target is created
    with an `@AGENTS.md` import, a blank line and the block.

    Args:
        root: The project root.
        want: Whether the project is set up for Claude Code (the settings
            file test, or launcher mode `plugin`).
        skills: Whether the rule uses the skill command form
            (`rule_uses_skills`).

    Returns:
        The planned file (None when not wanted) and a warning (None, or
        `claude_md_skipped` when the target is unsafe, INIT-NUDGE-AC04).
    """
    if not want:
        return None, None
    rel = CLAUDE_MD_PATH
    if not os.path.lexists(root / rel) and os.path.lexists(root / DOT_CLAUDE_MD_PATH):
        rel = DOT_CLAUDE_MD_PATH
    path = root / rel
    rule = _rule_line(skills)
    if not os.path.lexists(path):
        content = f"@{AGENTS_PATH}\n\n{RULE_OPEN}\n{rule}\n{RULE_CLOSE}\n"
        return PlannedFile(rel, "create", content, None), None
    skip = PlannedFile(rel, "skip", None, None)
    why = _claude_md_unsafe(root, path)
    if why is not None:
        return skip, _claude_md_warning(rel, why)
    try:
        if os.lstat(path).st_size > MAX_TEXT_BYTES:
            return skip, _claude_md_warning(rel, f"it is larger than {MAX_TEXT_BYTES} bytes")
        text = read_text_bounded(path)
    except UnicodeDecodeError:
        return skip, _claude_md_warning(rel, "it is not UTF-8")
    except OSError as error:
        reason = error.strerror or "an OS error"
        return skip, _claude_md_warning(rel, f"it cannot be read ({reason})")
    new = _with_rule(text, rule)
    if new is None:
        return skip, _claude_md_warning(
            rel, "its specone:rule marker lines are unpaired, repeated or out of order"
        )
    if new == text:
        return skip, None
    return PlannedFile(rel, "update", new, None), None


def _claude_md_unsafe(root: Path, path: Path) -> str | None:
    """Says why an existing `CLAUDE.md` target must be left alone (INIT-NUDGE-AC04).

    Args:
        root: The project root.
        path: The existing target path.

    Returns:
        The reason (a symlink, not a regular file, or outside the project
        root), or None when the file may be read.
    """
    if path.is_symlink():
        return "it is a symlink"
    if not path.resolve().is_relative_to(root.resolve()):
        return "it resolves outside the project root"
    if not is_regular_file(path):
        return "it is not a regular file"
    return None


def write_claude_md(root: Path, item: PlannedFile) -> str | None:
    """Writes the planned `CLAUDE.md` after checking it again (INIT-NUDGE-AC04).

    A new file is made with O_CREAT|O_EXCL|O_NOFOLLOW, so nothing that appeared
    since the plan is followed or overwritten. An existing file must still be a
    regular, non-symlink file inside the root; it is replaced through a temp
    file in the same folder.

    Args:
        root: The project root.
        item: The planned `create` or `update` entry.

    Returns:
        None when written, else why the file was left as it is.
    """
    path = root / item.path
    data = (item.content or "").encode("utf-8")
    if item.action == "create":
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(path, flags, 0o644)
        except FileExistsError:
            return "it appeared while init was running"
        except OSError as error:
            return f"it cannot be written ({error.strerror or 'an OS error'})"
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
        except OSError as error:
            path.unlink(missing_ok=True)
            return f"it cannot be written ({error.strerror or 'an OS error'})"
        return None
    why = _claude_md_unsafe(root, path)
    if why is not None:
        return why
    if not os.access(path, os.W_OK):
        return "it cannot be written (read-only)"
    temp: str | None = None
    try:
        fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".CLAUDE.md.", suffix=".tmp")
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(temp, stat.S_IMODE(os.lstat(path).st_mode))
        os.replace(temp, path)
    except OSError as error:
        if temp is not None:
            Path(temp).unlink(missing_ok=True)
        return f"it cannot be written ({error.strerror or 'an OS error'})"
    return None


def _claude_md_warning(rel: str, why: str) -> dict[str, Any]:
    """The `claude_md_skipped` warning (INIT-NUDGE-AC04)."""
    return {
        "code": "claude_md_skipped",
        "app": None,
        "files": [rel],
        "message": f"{rel} left as it is: {why}; add the specone rule block by hand",
    }


def _launcher_file(root: Path, launcher: Launcher) -> PlannedFile:
    """Plans the launcher (AC05): create, update or skip.

    It is updated when broken, or when it is a specone-written absolute
    launcher and specone is now inside the project; else it is skipped.
    """
    path = root / LAUNCHER_PATH
    content = render_launcher(launcher)
    if not os.path.lexists(path):
        return PlannedFile(LAUNCHER_PATH, "create", content, 0o755)
    try:
        text = read_text(path)
    except ReadError:
        return PlannedFile(LAUNCHER_PATH, "skip", None, None)
    ours_absolute = (
        LAUNCHER_MARKER in text.splitlines() and _json_value(MODE_RE, text) == "absolute"
    )
    if launcher_is_broken(text, path.parent) or (ours_absolute and launcher.mode == "relative"):
        return PlannedFile(LAUNCHER_PATH, "update", content, 0o755)
    return PlannedFile(LAUNCHER_PATH, "skip", None, None)


def _audit_workflow_file(root: Path) -> tuple[PlannedFile, dict[str, Any] | None]:
    """Plans the audit workflow (SCHEDULED-AUDIT-AC01): create, or skip with a warning.

    An existing file is never changed: without specone's first line it gets
    `audit_workflow_exists`, written by an older specone
    version `audit_workflow_outdated`; a newer one is left without a warning.
    """
    return _workflow_file(root, AUDIT_WORKFLOW_PATH, "specone-audit", "audit_workflow")


def _check_workflow_file(root: Path) -> tuple[PlannedFile, dict[str, Any] | None]:
    """Plans the PR check workflow (FLOW-SHIP-AC03) as the audit workflow.

    Its warnings are `pr_check_workflow_exists` and `pr_check_workflow_outdated`.
    """
    return _workflow_file(root, CHECK_WORKFLOW_PATH, "specone-check", "pr_check_workflow")


def _workflow_file(
    root: Path, path: str, name: str, code_prefix: str
) -> tuple[PlannedFile, dict[str, Any] | None]:
    """Plans a workflow from `<name>.yml.tmpl`: create, or skip with a warning."""
    flag = {"audit_workflow": "--audit-schedule", "pr_check_workflow": "--pr-check"}[code_prefix]
    text = (TEMPLATES / f"{name}.yml.tmpl").read_text(encoding="utf-8")
    planned = _file(root, path, text.replace("{{VERSION}}", __version__))
    if planned.action == "create":
        return planned, None
    try:
        first = (read_text(root / path).splitlines() or [""])[0]
    except ReadError:
        first = ""
    match = AUDIT_FIRST_LINE_RE.match(first)
    if match is None:
        code = f"{code_prefix}_exists"
        message = f"{path} exists and was not written by specone; it is left as it is"
    elif (update.parse(match.group(1)) or (0,)) < (update.parse(__version__) or (0,)):
        code = f"{code_prefix}_outdated"
        message = (
            f"{path} was written by specone {match.group(1)}; it is left as it "
            f"is: delete it and run `specone init {flag}` again to write the one "
            f"for {__version__}"
        )
    else:
        return planned, None
    return planned, {"code": code, "app": None, "files": [path], "message": message}


def _windows_launcher_file(root: Path) -> PlannedFile:
    """Plans the Windows wrapper that runs the hybrid project launcher."""
    content = (TEMPLATES / "launcher.cmd.tmpl").read_text(encoding="utf-8")
    return _file(root, WINDOWS_LAUNCHER_PATH, content)


def _config_file(
    root: Path,
    apps: Sequence[AppStack],
    mode: str,
    set_mode: bool,
    tool_names: Sequence[str] | None = None,
    new_apps: Sequence[AppStack] = (),
    schedule_off: bool = False,
    pr_check_off: bool = False,
) -> PlannedFile:
    """Plans the config: create, update or skip.

    An existing config gets only its mode line (AC06), its `tools` line
    (INSTALL-ANY-TOOL-AC03), new `[[apps]]` blocks at its end (`--app`,
    AC03) or `[audit] schedule = false` (`--no-audit-schedule`,
    SCHEDULED-AUDIT-AC04) or `[ci] pr_check = false` (`--no-pr-check`,
    FLOW-SHIP-AC03) changed; every other line stays as it is.
    """
    planned = _file(root, CONFIG_PATH, render_config(apps, mode, tool_names or ()))
    if planned.action == "create":
        content = planned.content or ""
        content = set_audit_schedule_off(content) if schedule_off else content
        content = set_pr_check_off(content) if pr_check_off else content
        return dataclasses.replace(planned, content=content)
    if not (set_mode or tool_names or new_apps or schedule_off or pr_check_off):
        return planned
    try:
        text = read_text(root / CONFIG_PATH)
    except ReadError:
        return planned
    new = set_knowledge_mode(text, mode) if set_mode else text
    if tool_names:
        new = set_tools_line(new, tool_names)
    if new_apps:
        sep = "" if not new or new.endswith("\n") else "\n"
        new += sep + "".join("\n" + app_block(app) for app in new_apps)
    if schedule_off:
        new = set_audit_schedule_off(new)
    if pr_check_off:
        new = set_pr_check_off(new)
    return planned if new == text else PlannedFile(CONFIG_PATH, "update", new, None)


def existing_modules(root: Path, apps: Sequence[AppStack]) -> dict[str, dict[str, str]]:
    """Reads the module files that already exist, so their names stay stable.

    Args:
        root: The project root.
        apps: The detected apps.

    Returns:
        Per app, the module folder (from a file whose `paths` is exactly
        `[<folder>/**]`) mapped to the file's name without `.md`.
    """
    found: dict[str, dict[str, str]] = {}
    for app in apps:
        folder = root / ".specone" / "knowledge" / "apps" / app.name / "modules"
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            try:
                front = parse_frontmatter(read_text(path))
            except (ReadError, FrontMatterError):
                continue
            paths = front.values.get("paths") if front else None
            if isinstance(paths, list) and len(paths) == 1 and paths[0].endswith("/**"):
                found.setdefault(app.name, {})[paths[0][:-3]] = path.stem
    return found


def has_specone_section(root: Path) -> bool:
    """Tells whether the project's AGENTS.md already has the specone section.

    Args:
        root: The project root.

    Returns:
        True when AGENTS.md has a `## specone` heading, a `<!-- specone -->`
        marker line (the user merged the section in their own words, AC03) or
        names the launcher (the file init writes does).
    """
    try:
        text = read_text(root / AGENTS_PATH)
    except ReadError:
        return False
    lines = {line.strip() for line in text.splitlines()}
    return AGENTS_MARKERS[0] in lines or AGENTS_MARKERS[2] in lines or AGENTS_MARKERS[1] in text


def _command_warnings(apps: Sequence[AppStack], env: Mapping[str, str]) -> list[dict[str, Any]]:
    """Warns about test commands whose program (after `NAME=value` words) is not on PATH."""
    warnings: list[dict[str, Any]] = []
    for app in apps:
        command = app.commands.test
        if not command:
            continue
        try:
            words = shlex.split(command)
        except ValueError:
            continue
        # INIT-TEST-COMMAND-AC01: leading `NAME=value` words set the environment.
        program = next((word for word in words if not ENV_ASSIGNMENT.match(word)), None)
        if program is None:
            continue
        if shutil.which(program, path=env.get("PATH")) is None:
            message = (
                f"test command `{command}` for {app.name}: `{program}` is not on PATH; "
                "install it, or set `test` under [[apps]] in .specone/config.toml"
            )
            warnings.append(
                {"code": "test_command_not_found", "app": app.name, "files": [], "message": message}
            )
    return warnings


def plan_init(
    root: Path,
    detection: Detection,
    date: str,
    *,
    cli_bin: Path,
    env: Mapping[str, str],
    mode: str = DEFAULT_KNOWLEDGE_MODE,
    set_mode: bool = False,
    tool_names: Sequence[str] | None = None,
    append_apps: Sequence[str] = (),
    audit_schedule: str | None = None,
    pr_check: str | None = None,
) -> InitPlan:
    """Plans what init writes, without writing anything (CLI-INIT-AC02 to AC06).

    Args:
        root: The project root.
        detection: The detected apps.
        date: Today's date, `YYYY-MM-DD`.
        cli_bin: The `bin/specone` script of the running CLI.
        env: The environment.
        mode: The knowledge mode, `common` or `apps`.
        set_mode: Whether `--knowledge` was given, so an existing config's
            mode line is set to `mode`.
        tool_names: The tool names to record in the config's `tools` line
            (with `--tools`), or None to leave it.
        append_apps: Names of apps (`--app`) to append to an existing
            config as new `[[apps]]` blocks (CLI-INIT-AC03).
        audit_schedule: `on` plans the audit workflow, `off` writes
            `[audit] schedule = false`; None does neither (SCHEDULED-AUDIT).
        pr_check: `on` plans the PR check workflow, `off` writes
            `[ci] pr_check = false`; None does neither (FLOW-SHIP-AC03).

    Returns:
        The plan: config, app knowledge files, module files (`apps` mode),
        common knowledge starter files, folders, AGENTS.md, launcher.
    """
    new_apps = [app for app in detection.apps if app.name in append_apps]
    files = [
        _config_file(
            root,
            detection.apps,
            mode,
            set_mode,
            tool_names,
            new_apps,
            audit_schedule == "off",
            pr_check == "off",
        )
    ]
    for app in detection.apps:
        for name in KNOWLEDGE_FILES:
            rel = f".specone/knowledge/apps/{app.name}/{name}"
            files.append(_file(root, rel, _knowledge_text(name, app, date)))
        # The full dependency list sits next to stack.md (CLI-STACK-AC04).
        files.append(
            _file(root, app.deps_file, render_stack_deps_md(app, confirmed=False, date=date))
        )
    scan = (
        scan_modules(detection.apps, list_files(root), existing_modules(root, detection.apps))
        if mode == "apps"
        else None
    )
    for module in scan.modules if scan else ():
        rel = f".specone/knowledge/apps/{module.app}/modules/{module.name}.md"
        files.append(_file(root, rel, render_module(module, date)))
    for name in COMMON_FILES:  # starter files ship inside specone (AC04, D0035)
        text = (TEMPLATES / "knowledge" / "common" / name).read_text(encoding="utf-8")
        files.append(_file(root, f"{COMMON_PATH}/{name}", text))
    for folder in (*STATE_DIRS, SPECS_DIR):
        if not os.path.lexists(root / folder):
            files.append(PlannedFile(folder, "create", None, None))
    template = (TEMPLATES / "AGENTS.md").read_text(encoding="utf-8")
    agents = _file(root, AGENTS_PATH, template)
    files.append(agents)
    files.append(_gitignore_file(root))
    launcher = choose_launcher(root, cli_bin, env)
    files.append(_launcher_file(root, launcher))
    files.append(_windows_launcher_file(root))
    warnings = [w.to_dict() for w in detection.warnings]
    warnings += scan.warnings if scan else ()
    warnings += _command_warnings(detection.apps, env)
    if audit_schedule == "on":
        workflow, workflow_warning = _audit_workflow_file(root)
        files.append(workflow)
        warnings += [workflow_warning] if workflow_warning else []
    if pr_check == "on":
        check, check_warning = _check_workflow_file(root)
        files.append(check)
        warnings += [check_warning] if check_warning else []
    if launcher.mode == "absolute":
        message = (
            f"the launcher runs specone from {launcher.target}, outside this project; "
            "it works only on this machine (not in clones or CI); add specone as a "
            "git submodule or install the plugin, or keep .specone/bin/specone out of git"
        )
        warnings.append({"code": "launcher_absolute", "app": None, "files": [], "message": message})
    if _is_real_dir(root / SPECIFY_DIR):  # P14-24 (CLI-INIT Constraints)
        warnings.append(
            {
                "code": "speckit_found",
                "app": None,
                "files": [],
                "message": "Spec Kit found (.specify/): run specone adopt so specone can prove "
                "its acceptance scenarios",
            }
        )
    section = (
        agents_section(template)
        if agents.action == "skip" and not has_specone_section(root)
        else None
    )
    appended = _agents_appended(root, section) if section is not None else None
    if appended is not None:  # INIT-AGENTS-AC03
        files[files.index(agents)] = PlannedFile(AGENTS_PATH, "update", appended, None)
    modules = scan.modules if scan else ()
    return InitPlan(tuple(files), tuple(warnings), section, launcher, mode, modules)


def apply_plan(root: Path, plan: InitPlan) -> list[str]:
    """Writes the planned folders and files that are `create` or `update`.

    Args:
        root: The project root.
        plan: The plan from `plan_init`.

    Returns:
        The paths left unwritten: an AGENTS.md update that cannot be written
        (INIT-AGENTS-AC03; the output then shows the section to add).

    Raises:
        SpeconeError: When any other file or folder cannot be written (exit 1).
    """
    unwritten: list[str] = []
    for item in plan.files:
        if item.action == "skip":
            continue
        path = root / item.path
        if item.path == AGENTS_PATH and item.action == "update" and item.content is not None:
            if not _append_agents(path, item.content):
                unwritten.append(item.path)
            continue
        try:
            if item.content is None:
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(item.content)
            if item.mode is not None:
                os.chmod(path, item.mode)
        except OSError as exc:
            raise SpeconeError(f"cannot write {item.path}: {exc}") from exc
    return unwritten


def _append_agents(path: Path, content: str) -> bool:
    """Appends the specone block to an existing AGENTS.md (INIT-AGENTS-AC03).

    Only the new bytes are written, in append mode, so the team's bytes are never
    rewritten; a write or flush that fails half way is cut back to the old length
    by path, after the handle is closed (a buffered `truncate` flushes first, so
    it fails too after a failed flush). The old bytes are read with the bounded
    reader, and the file is opened without following a final link and checked
    to be the same regular file, so a file swapped for a link after the plan is
    left alone (CLI-HARDENING review F4).

    Args:
        path: The AGENTS.md path.
        content: The whole planned text (the old text plus the block).

    Returns:
        False when the file changed since the plan, is now a link or not a
        regular file, or cannot be written (it is then left as it was).
    """
    try:
        old = read_bounded(path, MAX_TEXT_BYTES)
    except OSError:
        return False
    new = content.encode("utf-8")
    if len(old) > MAX_TEXT_BYTES or not new.startswith(old):
        return False

    def no_follow(name: str, flags: int) -> int:
        extra = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(name, flags | extra)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size != len(old):
            os.close(fd)
            raise OSError(f"{name} changed since the plan")
        return fd

    if path.is_symlink():
        return False
    started = False
    try:
        with open(path, "ab", opener=no_follow) as handle:
            started = True
            handle.write(new[len(old) :])
            handle.flush()
    except OSError:
        if started:  # never cut a file this call did not write to
            with contextlib.suppress(OSError):
                os.truncate(path, len(old))
        return False
    return True


WARNING_HINTS = {
    "no_test_command": 'set `test = "..."` under [[apps]] in .specone/config.toml, '
    "or add a test script",
}


def _app_lines(apps: Sequence[AppStack], plan: InitPlan) -> list[str]:
    """Summarises the detected facts: apps, commands, knowledge mode, modules."""
    lines = ["", "apps:" if apps else "apps: none found"]
    for app in apps:
        cmds = app.commands.to_dict()
        found = ", ".join(f"{k}: {v}" for k, v in cmds.items() if v) or "no commands found"
        lines.append(f"  {app.name} ({app.path}): {app.language} {app.kind}; {found}")
    lines.append(f"knowledge mode: {plan.knowledge_mode}")
    for app in apps if plan.knowledge_mode == "apps" else ():
        names = [m.name for m in plan.modules if m.app == app.name]
        if names:
            lines.append(f"  {app.name}: {len(names)} module(s): {', '.join(names)}")
    return lines


def _commit_command(plan: InitPlan, root: Path) -> str | None:
    """The `git add ...` command for the files init wrote (FLOW-TRIM-AC02).

    It names only paths that exist. None outside a git work tree, or when
    `git status --porcelain` lists none of the named paths (E2E-FIXES-AC02).
    """
    # Only the specone skills: the tool folders may hold the user's own skills.
    folders = sorted(
        {f"{i.path.rsplit('/', 1)[0]}/specone-*" for i in plan.tools if i.method != "conflict"}
    )
    add = [".specone"]
    excludes: list[str] = []
    if plan.launcher.mode == "absolute":
        # launcher_absolute says to keep the launcher out of git (it works only here).
        excludes = [f":(exclude){LAUNCHER_PATH}", f":(exclude){WINDOWS_LAUNCHER_PATH}"]
    add += [AGENTS_PATH]
    written = {f.path for f in plan.files if f.action != "skip"}
    # INIT-NUDGE-AC01, E2E-FIXES-AC02: name the rule and settings files init wrote.
    add += [p for p in (CLAUDE_MD_PATH, DOT_CLAUDE_MD_PATH, CLAUDE_SETTINGS_PATH) if p in written]
    add += folders
    # SCHEDULED-AUDIT-AC01, FLOW-SHIP-AC03: only a workflow init wrote; a kept one is skipped.
    add += [p for p in (AUDIT_WORKFLOW_PATH, CHECK_WORKFLOW_PATH) if p in written]
    add += [GITATTRIBUTES_PATH] if GITATTRIBUTES_PATH in written else []  # STATE-MERGE-AC04
    if (root / ".gitmodules").is_file():
        add.append(".gitmodules")
    if not git(root, "status", "--porcelain", "--", *add, *excludes):
        return None
    shown = [add[0], *(f"'{e}'" for e in excludes), *add[1:]]
    return f"git add {' '.join(shown)}"


def _next_lines(apps: Sequence[AppStack], plan: InitPlan, root: Path) -> list[str]:
    """Builds the "next" block printed after init: commands that run as printed.

    Bare `specone` is not on PATH, so the commands use the launcher init wrote;
    the `git add` line names only paths that exist; the skill hint follows the
    tools chosen with `--tools` (the Claude Code plugin when none).
    """
    stack = ", ".join(app.stack_file for app in apps)
    review = f"review {stack}" if apps else "add [[apps]] to .specone/config.toml"
    cli = LAUNCHER_PATH
    placed = sorted({i.tool for i in plan.tools if i.method != "conflict"})
    others = [t for t in placed if t != "claude"]
    # COMMAND-CONSISTENCY-AC02: one skill form per tool.
    hints: list[str] = []
    if "claude" in placed:
        hints.append("/{skill} in Claude Code")
    if "codex" in placed:
        hints.append("${skill} in Codex")
    rest = [t for t in others if t != "codex"]
    if rest:
        hints.append(f"the skill {{skill}} in {', '.join(rest)}")
    hint = "; ".join(hints) if hints else "/specone:{plugin} with the Claude Code plugin"
    spec_hint = hint.format(skill="specone-spec", plugin="spec <idea>")
    new_spec = f'{spec_hint} (or {cli} new <ID> --title "<title>")'
    has_specs = any(root.glob(f"{SPECS_DIR}*/spec.md")) or any(root.glob(f"{SPECS_DIR}*/*/spec.md"))
    first = (
        f"{cli} next shows the next step; start a new spec with {new_spec}"
        if has_specs
        else f"write the first spec: {new_spec}; {cli} next shows the next step"
    )
    steps = [
        first,
        f"check the detected stack: {review}; confirm it with "
        f"{cli} stack detect --write --confirmed",
        "fill the TODO notes in .specone/knowledge/ "
        f"({hint.format(skill='specone-init', plugin='init')})",
    ]
    commit = _commit_command(plan, root)
    if commit is not None:
        steps.append(f"commit: {commit}")
    if any(w.get("code") == "speckit_found" for w in plan.warnings):
        steps.insert(
            0,
            f"adopt your Spec Kit specs: {cli} adopt, then "
            f"{cli} validate --require-tests <ID> shows what is proven",
        )
    return ["", "next:", *(f"  {n}. {step}" for n, step in enumerate(steps, start=1))]


def _prompt_guidance(names: Sequence[str]) -> list[dict[str, str]]:
    """Describe native prompts for the effective selection without invoking tools."""
    prompts = {
        "codex": (
            "Use starter prompts if shown on the Codex CLI welcome screen, "
            "or type your own request.",
            "https://developers.openai.com/codex/cli/",
        ),
        "copilot": (
            "Start Copilot CLI in interactive mode and type your request.",
            "https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli",
        ),
    }
    return [
        {"tool": name, "guidance": prompts[name][0], "docs_url": prompts[name][1]}
        for name in tools.order_tools(names)
        if name in prompts
    ]


def _kept_lines(plan: InitPlan) -> list[str]:
    """Counts the kept files and skill paths in one line (E2E-FIXES-AC03).

    Args:
        plan: The init plan, with its placed (or planned) tool items.

    Returns:
        `kept <n> files and <m> skills unchanged`, a part with 0 left out;
        empty when nothing was kept.
    """
    files = sum(1 for f in plan.files if f.action == "skip")
    skills = len({i.path for i in plan.tools if i.method == "unchanged"})
    parts = [f"{n} {word}" for n, word in ((files, "files"), (skills, "skills")) if n]
    return [f"kept {' and '.join(parts)} unchanged"] if parts else []


def _report(
    plan: InitPlan,
    dry_run: bool,
    apps: Sequence[AppStack] = (),
    root: Path = Path(),
    rule_off: bool = False,
    prompts: Sequence[dict[str, str]] = (),
    completions: Sequence[dict[str, str]] = (),
    replace_command: str | None = None,
    replace_skills: bool = False,
    driver_action: str | None = None,
) -> str:
    """Builds the text report: paths, facts, warnings, AGENTS.md, next steps.

    `driver_action` names what happened to the `state.json` merge driver in
    the local git config (STATE-MERGE-AC04).

    `rule_off` adds the line saying `[init] rule = false` (INIT-NUDGE-AC03);
    `replace_command` is the exact `--replace-skills` command a conflict note
    names (INIT-CONFLICT-HELP-AC01).
    """
    words = {"create": "created", "skip": "skipped", "update": "updated"}
    lines = []
    if dry_run:
        words = {"create": "would create", "skip": "skipped", "update": "would update"}
        lines.append("dry run: nothing is written")
    lines += [f"{words[f.action]} {f.path}" for f in plan.files if f.action != "skip"]
    lines += _kept_lines(plan)
    if driver_action in ("set", "kept"):  # E2E-FIXES-AC03: not when unchanged or skipped
        word = "would set" if dry_run and driver_action == "set" else driver_action
        lines.append(f"{word} git config merge.{MERGE_DRIVER}.driver")
    lines += tools.report_lines(plan.tools, dry_run, replace_command, replace_skills)
    # E2E-FIXES-AC03: guidance only on the run that links or copies that tool's skills.
    placed = {i.tool for i in plan.tools if i.method in ("link", "copy")}
    prompts = [p for p in prompts if p["tool"] in placed]
    completions = [c for c in completions if c["tool"] in placed]
    for prompt in prompts:
        lines.append(f"{prompt['tool']}: {prompt['guidance']} {prompt['docs_url']}")
    if completions:
        lines.append("Shell completion: replace <shell> with your shell name.")
        for item in completions:
            lines.append(f"  {item['tool']}: {item['command']}")
        lines.append("Each command prints a script. Save or source it as your shell requires.")
    if rule_off:
        lines.append("rule: off ([init] rule = false)")
    lines += _app_lines(apps, plan)
    for w in plan.warnings:
        hint = WARNING_HINTS.get(w["code"])
        lines.append(f"warning: {w['code']}: {w['message']}" + (f" ({hint})" if hint else ""))
    adding = next((f for f in plan.files if f.path == AGENTS_PATH and f.action == "update"), None)
    if plan.agents_section is not None and adding is not None:  # INIT-AGENTS-AC03 (dry run)
        block = f"<!-- specone -->\n{plan.agents_section}<!-- /specone -->"
        lines += ["", "AGENTS.md exists; init adds this block at its end:", "", block]
    elif plan.agents_section is not None:
        lines += ["", "AGENTS.md exists; add this section to it:", "", plan.agents_section]
    elif any(f.path == AGENTS_PATH and f.action == "skip" for f in plan.files):
        lines.append("AGENTS.md already has the specone section")
    if not dry_run:
        lines += _next_lines(apps, plan, root)
    return "\n".join(lines).rstrip("\n")


_DATE_SENTINEL = "\x00DATE\x00"


def _same_as_template(path: Path, rendered: str) -> bool:
    """Tells whether a file equals a rendered template, whatever its date.

    Args:
        path: The file.
        rendered: The template rendered with `_DATE_SENTINEL` as the date.

    Returns:
        True when the file text matches, with any `YYYY-MM-DD` for the date.
    """
    try:
        text = read_text(path)
    except ReadError:
        return False
    pattern = re.escape(rendered).replace(re.escape(_DATE_SENTINEL), r"\d{4}-\d{2}-\d{2}")
    return re.fullmatch(pattern, text) is not None


def knowledge_templates(root: Path, apps: Sequence[AppStack], plan: InitPlan) -> list[str]:
    """Lists the knowledge files still identical to their init template (CLI-INIT Constraints).

    `/specone:init` may replace these after the user approves a draft, without
    comparing text itself (SKILL-INIT-AC03). `stack.md` is generated by
    `specone stack detect`, not a template, so it is never listed.

    Args:
        root: The project root.
        apps: The detected apps.
        plan: The init plan (its modules in `apps` mode).

    Returns:
        Root-relative POSIX paths that exist, sorted.
    """
    found: list[str] = []
    for app in apps:
        for name in KNOWLEDGE_FILES:
            if name == "stack.md":
                continue
            rel = f".specone/knowledge/apps/{app.name}/{name}"
            if _same_as_template(root / rel, _knowledge_text(name, app, _DATE_SENTINEL)):
                found.append(rel)
    for module in plan.modules:
        rel = f".specone/knowledge/apps/{module.app}/modules/{module.name}.md"
        if _same_as_template(root / rel, render_module(module, _DATE_SENTINEL)):
            found.append(rel)
    for name in COMMON_FILES:
        text = (TEMPLATES / "knowledge" / "common" / name).read_text(encoding="utf-8")
        rel = f"{COMMON_PATH}/{name}"
        if _same_as_template(root / rel, text.replace(_DATE_SENTINEL, "")):
            found.append(rel)
    return sorted(found)


def skills_source(root: Path, launcher: Launcher) -> Path:
    """Chooses the portable skills folder that `--tools` links or copies.

    Args:
        root: The project root.
        launcher: The launcher init chose.

    Returns:
        The `templates/skills` folder of the specone the launcher runs when it
        is inside the project (a submodule), so links stay relative; else
        the running package's folder.
    """
    if launcher.mode == "relative":
        cli = Path(os.path.normpath(root.resolve() / ".specone" / "bin" / launcher.target))
        folder = cli.parents[1] / "src" / "specone" / "templates" / "skills"
        if folder.is_dir():
            return folder
    return tools.portable_skills_dir()


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone init` (CLI-INIT-AC01 to AC06).

    Args:
        args: Parsed arguments (`app`, `knowledge`, `tools`, `audit_schedule`,
            `no_audit_schedule`, `pr_check`, `no_pr_check`, `dry_run`).
        project: The project (a config is not required).

    Returns:
        The `specone.init/1` result; exit 0, warnings included.

    Raises:
        UsageError: For a bad `--app` or `--tools` value (exit 2); nothing
            is written then (INSTALL-ANY-TOOL-AC02).
        SpeconeError: When a file cannot be written (exit 1).
    """
    root = project.root
    given = tools.parse_tools(args.tools) if args.tools is not None else ()
    recorded = recorded_tools(project.config) if project.has_config else []
    tools_given = args.tools is not None
    # INIT-AGENTS-AC01, AC02: without --tools and a recorded `tools` line, the
    # agents the project uses are set up as if they were given with --tools.
    detected: list[dict[str, str]] = []
    if not tools_given and "tools" not in (project.config if project.has_config else {}):
        detected = tools.detect_tools(root)
        if detected:
            given = tuple(item["tool"] for item in detected)
            tools_given = True
    # INIT-CONFLICT-HELP-AC01: the exact command that replaces this run's conflicts.
    tools_arg = f" --tools {','.join(given)}" if tools_given else ""
    replace_command = f"{LAUNCHER_PATH} init{tools_arg} --replace-skills"
    wants_claude = "claude" in (given if tools_given else recorded)
    plugin_skills = wants_claude and claude_plugin_enabled(root)
    if plugin_skills:
        # FIX-BATCH-AC02: the plugin provides the skills; no copies, no record.
        given = tuple(name for name in given if name != "claude")
        recorded_names = [name for name in recorded if name != "claude"]
    else:
        recorded_names = recorded
    # INSTALL-ANY-TOOL-AC03: record the tools; without --tools re-check the recorded ones.
    # FIX-BATCH-AC02: with --tools, only the given tools count.
    record = tools.order_tools([*recorded, *given]) if given else None
    names = tuple(given) if tools_given else tuple(recorded_names)
    # INIT-CONFLICT-HELP-AC02: --replace-skills with no tools to check writes nothing.
    no_tools = bool(args.replace_skills) and not names
    dry_run = bool(args.dry_run) or no_tools
    refs = parse_app_args(args.app, root)
    appended: tuple[str, ...] = ()
    taken: list[dict[str, Any]] = []
    if project.has_config:
        # A clone may sit in a folder with another name: keep the committed
        # app names so a re-run creates nothing (CLI-INIT-AC03). `--app` on an
        # existing config appends only the apps it does not list yet.
        known = apps_from_config(project.config) or []
        if refs is None:
            refs = known or None
        else:
            listed = {ref.name: ref.path for ref in known}
            taken = _taken_names(args.app, refs, listed)
            appended = tuple(ref.name for ref in refs if ref.name not in listed)
            refs = [*known, *(ref for ref in refs if ref.name in appended)]
    detection = detect(root, refs)
    plan = plan_init(
        root,
        detection,
        today(),
        cli_bin=default_cli_bin(),
        env=os.environ,
        mode=knowledge_mode(args.knowledge, project.config),
        set_mode=args.knowledge is not None,
        tool_names=record,
        append_apps=appended,
        audit_schedule="on" if args.audit_schedule else "off" if args.no_audit_schedule else None,
        pr_check="on" if args.pr_check else "off" if args.no_pr_check else None,
    )
    plan = dataclasses.replace(plan, warnings=(*plan.warnings, *taken))
    bad_mode = _invalid_mode(args.knowledge, project.config)
    if bad_mode is not None:
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, bad_mode))
    if plugin_skills:
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, _plugin_warning()))
    if project.has_config:
        unread = _unread_settings(project.config)
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, *unread))
    items = (
        tools.plan_tools(root, names, skills_source(root, plan.launcher), bool(args.replace_skills))
        if names
        else ()
    )
    duplicated = tools.duplicate_warning(items)
    if duplicated is not None:
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, duplicated))
    rules = current_rules()
    settings, settings_warning = claude_settings_file(
        root, wants_claude or (root / ".claude").is_dir(), rules
    )
    if settings is not None:
        extra_warnings = (settings_warning,) if settings_warning else ()
        allow_warnings = secret_allow_warnings(root, settings, rules)
        plan = dataclasses.replace(
            plan,
            files=(*plan.files, settings),
            warnings=(*plan.warnings, *extra_warnings, *allow_warnings),
        )
    secrets_warning = config_warning(rules)  # SECRET-LIST-AC05
    if secrets_warning is not None:
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, secrets_warning))
    # SECRET-LIST-AC08: an ignored entry gets no deny rule, only this warning.
    plan = dataclasses.replace(plan, warnings=(*plan.warnings, *ignored_warnings(rules)))
    # INIT-NUDGE-AC01: the rule block, with the tools line as it stands after this run.
    # INIT-NUDGE-AC03: only `[init] rule = false` turns the block off.
    rule_on = rule_enabled(project.config)
    claude_code = settings is not None or plan.launcher.mode == "plugin"
    skills = rule_uses_skills(root, record if record is not None else recorded)
    claude_md, claude_md_warning = claude_md_file(root, rule_on and claude_code, skills)
    specs_dir = str(project.config.get("specs_dir", DEFAULT_CONFIG["specs_dir"]))
    plan = dataclasses.replace(plan, files=(*plan.files, _gitattributes_file(root, specs_dir)))
    driver, driver_warning = merge_driver(root, write=not dry_run)
    if driver_warning is not None:
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, driver_warning))
    if not dry_run:
        unwritten = apply_plan(root, plan)
        agents_update = any(f.path == AGENTS_PATH and f.action == "update" for f in plan.files)
        if AGENTS_PATH in unwritten:  # INIT-AGENTS-AC03: show the section instead
            kept = tuple(
                PlannedFile(f.path, "skip", None, None) if f.path == AGENTS_PATH else f
                for f in plan.files
            )
            plan = dataclasses.replace(plan, files=kept)
        elif agents_update:
            plan = dataclasses.replace(plan, agents_section=None)
        # INIT-NUDGE-AC04: CLAUDE.md is checked again when it is written.
        if claude_md is not None and claude_md.action != "skip":
            why = write_claude_md(root, claude_md)
            if why is not None:
                claude_md = PlannedFile(claude_md.path, "skip", None, None)
                claude_md_warning = _claude_md_warning(claude_md.path, why)
        items = tools.apply_tools(root, items)
    if claude_md is not None:
        md_warnings = (claude_md_warning,) if claude_md_warning else ()
        plan = dataclasses.replace(
            plan, files=(*plan.files, claude_md), warnings=(*plan.warnings, *md_warnings)
        )
    migrated, unreadable = _migrate_old_names(root, write=not dry_run)
    plan = dataclasses.replace(plan, warnings=(*plan.warnings, *unreadable))
    if names:
        ignored = tools.ignored_warning(root, items, (".specone", AGENTS_PATH))
        conflict = tools.conflict_warning(items, replace_command)
        links = tools.symlinks_warning(root, items)
        extra = tuple(w for w in (ignored, conflict, links) if w is not None)
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, *extra))
    elif no_tools:
        # INIT-CONFLICT-HELP-AC02: the JSON names the same message as the text.
        no_tools_warning: dict[str, Any] = {
            "code": "no_tools",
            "app": None,
            "files": [],
            "message": NO_TOOLS,
        }
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, no_tools_warning))
    plan = dataclasses.replace(plan, tools=items)

    def paths(action: Action) -> list[str]:
        return [f.path for f in plan.files if f.action == action]

    prompts = _prompt_guidance(names)
    completions = [
        {"tool": name, "command": f"{name} completion <shell>"}
        for name in tools.order_tools(names)
        if name in ("codex", "copilot")
    ]
    data = {
        "prompt_guidance": prompts,
        "completion_guidance": completions,
        "dry_run": dry_run,
        "apps": [
            {
                "name": app.name,
                "path": app.path,
                "language": app.language,
                "kind": app.kind,
                "commands": app.commands.to_dict(),
            }
            for app in detection.apps
        ],
        "knowledge_mode": plan.knowledge_mode,
        "rule": "on" if rule_on else "off",
        "modules": [module.to_dict() for module in plan.modules],
        "created": paths("create"),
        "skipped": paths("skip"),
        "updated": paths("update"),
        "migrated": migrated,
        "warnings": list(plan.warnings),
        "merge_driver": driver,
        "agents_section": plan.agents_section,
        "tools_detected": detected,
        "launcher": {
            "path": LAUNCHER_PATH,
            "mode": plan.launcher.mode,
            "target": plan.launcher.target,
        },
        "tools": [item.to_dict() for item in plan.tools],
        "knowledge_templates": knowledge_templates(root, detection.apps, plan),
        # FLOW-TRIM-AC02, E2E-FIXES-AC02: the printed `git add` command; null on a dry run,
        # outside git or with nothing to commit.
        "commit": None if dry_run else _commit_command(plan, root),
    }
    report = _report(
        plan,
        dry_run,
        detection.apps,
        root,
        rule_off=claude_code and not rule_on,
        prompts=prompts,
        completions=completions,
        replace_command=replace_command,
        replace_skills=bool(args.replace_skills),
        driver_action=driver["action"],
    )
    if no_tools:
        report = NO_TOOLS
    if detected:  # INIT-AGENTS-AC01
        names_text = ", ".join(item["tool"] for item in detected)
        markers = ", ".join(item["marker"] for item in detected)
        report = f"detected: {names_text} (from {markers}); pass --tools to choose\n{report}"
    # INPUT-ROBUST-AC08: the text names each rewritten record, as `migrated` does.
    report = "\n".join([report, *(f"migrated {path}" for path in migrated)])
    return Result(SCHEMA, data, 0, report)


def _taken_names(
    values: Sequence[str], refs: Sequence[AppRef], listed: dict[str, str]
) -> list[dict[str, Any]]:
    """Warns about `--app NAME=PATH` values whose name `[[apps]]` has with another path.

    Args:
        values: The raw `--app` values, aligned with `refs`.
        refs: The parsed values.
        listed: The config's app names and paths.

    Returns:
        One `app_name_taken` warning per such value (INPUT-ROBUST-AC08).
    """
    return [
        {
            "code": "app_name_taken",
            "app": ref.name,
            "files": [CONFIG_PATH],
            "message": (
                f"app {ref.name} is already in [[apps]] with path {listed[ref.name]}; "
                f"--app {value} was not added; pick another name or change the path in "
                f"{CONFIG_PATH}"
            ),
        }
        for value, ref in zip(values, refs, strict=True)
        if ref.name in listed and listed[ref.name] != ref.path
    ]
