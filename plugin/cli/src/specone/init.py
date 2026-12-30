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
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import specone
from specone import __version__, codex_agents, tools, update
from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.frontmatter import FrontMatterError, parse_frontmatter
from specone.modules import Module, render_module, scan_modules
from specone.project import DEFAULT_CONFIG, Project, load_config, load_toml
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
from specone.state import write_text_atomic
from specone.upgrade import migrate
from specone.validate import APP_NAME_RE

SCHEMA = "specone.init/1"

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
VERSION_RE = re.compile(r"@v[^#\n]*#subdirectory")


SHIPPED_LAUNCHERS = frozenset(
    {
        "34529c450dae557c2a4919e26a2861d5a3c150a8526ecf41f5fdc434a4899d8a",
        "104c8a24dc6729fa91f49230b5ab52872d5bc517927e882595298db87cb6de71",
        "ccc6dd3be84cb8b1642762cb9ab02e7888f4c47203299fef9873e35d71c93ffa",
        "dd2862d65780c748098d77079386ad79d461bf66ab00b24e929e821952b510d1",
        "612798668d0b4e34782a2c71baf47cbeba4d4691024c632b254f8123181f50e2",
        "49bb1fa4ea2d70487069ada58d7c93ef3a1f7b0f78d7e3a3c0cc09b201e41aec",
        "482bce5c3e614a96174d3f00151ea5e77f312a06b4c8adf92321ab5d8427f83a",
        "045a223b13417767458d570dcf9af171b663b6c72aa8f9799ff40a05d40ca3e5",
        "f70f7c04be9e3a296f1996cfd6ae88cf896dc829d22e8e27c0dfbf389d0d9147",
        "ddc846fafa5a611170135c14cbf3b61ec545cd4bdb3bfa6fd6eded7f616556a5",
        "92d62650d385b09dd3a8b6f5a0656073969e3b3d079a5cc687f883431ca2729d",
        "cf73bfd81cb83f6446f26a45edbba1cb93bdf13a3e3a970c64bf99ff24045755",
    }
)
GITMODULES_PATH_RE = re.compile(r'^\s*path\s*=\s*("?)(.+?)\1\s*$', re.MULTILINE)
SUBMODULE_CLI = ("plugin", "cli", "bin", "specone")

CONFIG_HEAD = """\
# specone configuration. Written by `specone init`; see docs/guide.md.
specs_dir = "specs/features"
"""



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
    "."








    path: str
    action: Action
    content: str | None
    mode: int | None


@dataclass(frozen=True)
class Launcher:
    "."







    mode: LauncherMode
    target: str


@dataclass(frozen=True)
class InitPlan:
    "."











    files: tuple[PlannedFile, ...]
    warnings: tuple[dict[str, Any], ...]
    agents_section: str | None
    launcher: Launcher
    knowledge_mode: str = DEFAULT_KNOWLEDGE_MODE
    modules: tuple[Module, ...] = ()
    tools: tuple[tools.ToolItem, ...] = ()


def _migrate_old_names(root: Path, write: bool) -> tuple[list[str], list[dict[str, Any]]]:
    "."










    path = root / CONFIG_PATH
    config = load_config(path) if path.is_file() else dict(DEFAULT_CONFIG)
    warnings: list[dict[str, Any]] = []
    return migrate(Project(root, config, path.is_file()), write, warnings=warnings), warnings


def register(subparsers: Subparsers) -> None:
    "."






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
    "."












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
    "."




    parts = (f"\\U{ord(c):08X}" if ord(c) > 0xFFFF else json.dumps(c)[1:-1] for c in value)
    return '"' + "".join(parts) + '"'


def tools_line(names: Sequence[str]) -> str:
    "."







    return f"tools = [{', '.join(toml_str(n) for n in names)}]"


def set_tools_line(text: str, names: Sequence[str]) -> str:
    "."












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
    "."







    value = config.get("tools")
    if not isinstance(value, list):
        return []
    return tools.order_tools([v for v in value if isinstance(v, str)])


def app_block(app: AppStack) -> str:
    "."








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
    "."










    parts = [CONFIG_HEAD + (tools_line(tool_names) + "\n" if tool_names else "")]
    parts += [app_block(app) for app in apps]
    parts.append(CONFIG_TAIL.replace("{{KNOWLEDGE_MODE}}", mode))
    return "\n".join(parts)


def set_knowledge_mode(text: str, mode: str) -> str:
    "."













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
    "."








    if flag is not None:
        return flag
    table = config.get("knowledge")
    value = table.get("mode") if isinstance(table, dict) else None
    return value if value in KNOWLEDGE_MODES else DEFAULT_KNOWLEDGE_MODE


def rule_enabled(config: Mapping[str, Any]) -> bool:
    "."







    table = config.get("init")
    return not (isinstance(table, dict) and table.get("rule") is False)


def _invalid_mode(flag: str | None, config: Mapping[str, Any]) -> dict[str, Any] | None:
    "."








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




_UNREAD_SETTINGS = (
    (None, "autonomy", "autonomy"),
    ("reviewers", "code", "[reviewers] code"),
    (None, "dependencies", "the [dependencies] table"),
    ("agents", "max_failed_attempts", "[agents] max_failed_attempts"),
)


def set_audit_schedule_off(text: str) -> str:
    "."











    return _set_false(text, "audit", _AUDIT_TABLE_RE, "schedule", _SCHEDULE_KEY_RE)


def set_pr_check_off(text: str) -> str:
    "."







    return _set_false(text, "ci", _CI_TABLE_RE, "pr_check", _PR_CHECK_KEY_RE)


def _set_false(
    text: str, table: str, table_re: re.Pattern[str], key: str, key_re: re.Pattern[str]
) -> str:
    "."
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
    "."








    warnings: list[dict[str, Any]] = []
    for table_name, key, label in _UNREAD_SETTINGS:
        table = config.get(table_name) if table_name else config
        if not isinstance(table, Mapping) or key not in table:
            continue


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
    "."








    lines = template.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    body = "\n".join("#" + ln if ln.startswith("## ") else ln for ln in lines).strip()
    return f"## specone\n\n{body}\n"


def _agents_appended(root: Path, section: str) -> str | None:
    "."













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
    "."
    return Path(specone.__file__).resolve().parents[2] / "bin" / "specone"


def submodule_cli(root: Path) -> Path | None:
    "."













    try:
        data = read_bounded(root / ".gitmodules", MAX_TEXT_BYTES)
    except OSError:
        return None
    if len(data) > MAX_TEXT_BYTES:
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
    "."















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
    "."
    rel = os.path.relpath(cli, base / ".specone" / "bin")
    return Launcher("relative", Path(rel).as_posix())


def render_launcher(launcher: Launcher) -> str:
    "."







    text = (TEMPLATES / "launcher.tmpl").read_text(encoding="utf-8")
    return (
        text.replace("{{MODE}}", json.dumps(launcher.mode))
        .replace("{{TARGET}}", json.dumps(launcher.target))
        .replace("{{VERSION}}", __version__)
    )


def _json_value(pattern: re.Pattern[str], text: str) -> str | None:
    "."
    match = pattern.search(text)
    if match is None:
        return None
    try:
        value = json.loads(match.group(1))
    except ValueError:
        return None
    return value if isinstance(value, str) else None


def launcher_is_broken(text: str, launcher_dir: Path) -> bool:
    "."









    if LAUNCHER_MARKER not in text.splitlines():
        return False
    mode = _json_value(MODE_RE, text)
    target = _json_value(TARGET_RE, text)
    if target is None or mode not in ("relative", "absolute"):
        return False
    path = os.path.normpath(os.path.join(launcher_dir, target)) if mode == "relative" else target
    return not os.path.isfile(path)


def _knowledge_text(name: str, app: AppStack, date: str) -> str:
    "."
    if name == "stack.md":
        return render_stack_md(app, confirmed=False, date=date)
    text = (TEMPLATES / "knowledge" / name).read_text(encoding="utf-8")
    return text.replace("{{APP}}", app.name).replace("{{PATH}}", app.path).replace("{{DATE}}", date)


def _file(root: Path, path: str, content: str, mode: int | None = None) -> PlannedFile:
    "."
    if os.path.lexists(root / path):
        return PlannedFile(path, "skip", None, None)
    return PlannedFile(path, "create", content, mode)


def _gitignore_file(root: Path) -> PlannedFile:
    "."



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
MERGE_DRIVER = "specone-state"


def gitattributes_line(specs_dir: str) -> str:
    "."
    folder = specs_dir.strip().removeprefix("./").strip("/")
    return f"{folder}/*/state.json merge={MERGE_DRIVER}"


def _gitattributes_file(root: Path, specs_dir: str) -> PlannedFile:
    "."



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
    "."
    return {"code": code, "app": None, "files": [], "message": message}


def _local_config(root: Path, key: str) -> str | None:
    "."
    return git_text(root, "config", "--local", "--get", key)


def merge_driver(root: Path, write: bool) -> tuple[dict[str, str], dict[str, Any] | None]:
    "."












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
    "."









    return [f"{tool}({form})" for form in deny_forms(rules) for tool in ("Read", "Edit")]


def secret_allow_warnings(
    root: Path, settings: PlannedFile | None, rules: SecretRules
) -> list[dict[str, Any]]:
    "."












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
    "."








    try:
        data = json.loads(read_text(root / CLAUDE_SETTINGS_PATH))
    except (ReadError, ValueError, RecursionError):
        return False
    plugins = data.get("enabledPlugins") if isinstance(data, dict) else None
    return isinstance(plugins, dict) and plugins.get(PLUGIN_KEY) is True


def _plugin_warning() -> dict[str, Any]:
    "."
    return {
        "code": "plugin_provides_skills",
        "app": None,
        "files": [CLAUDE_SETTINGS_PATH],
        "message": f"the {PLUGIN_KEY} plugin provides the skills; no copies written for claude",
    }


def claude_settings_file(
    root: Path, want: bool, rules: SecretRules | None = None
) -> tuple[PlannedFile | None, dict[str, Any] | None]:
    "."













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
        json.dumps(data)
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
    if not isinstance(data, dict) or not isinstance(permissions, dict):
        return skip, None
    suggest = PROMPT_SUGGESTION_KEY not in data
    if not missing and not suggest:
        return skip, None
    if missing:
        permissions["deny"] = [*deny, *missing]
        data["permissions"] = permissions
    if suggest:
        data[PROMPT_SUGGESTION_KEY] = True
    return PlannedFile(
        CLAUDE_SETTINGS_PATH, "update", json.dumps(data, indent=2) + "\n", None
    ), None




GUARD_HOOK_FILES = {
    "codex": ".codex/hooks.json",
    "copilot": ".github/hooks/specone.json",
    "gemini": ".gemini/settings.json",
}
GUARD_HOOK_EVENTS = {"codex": "PreToolUse", "copilot": "preToolUse", "gemini": "BeforeTool"}



GIT_TOP = 'top="$(git rev-parse --show-toplevel)"'
GEMINI_TOP = 'top="$GEMINI_PROJECT_DIR"'
GUARD_DID_NOT_RUN = (
    f"specone guard did not run ({LAUNCHER_PATH} missing or failed); this call was not "
    "checked. Run `specone init`."
)



GUARD_HOOK_MATCHERS = {
    "codex": "Bash|apply_patch",
    "copilot": "bash",
    "gemini": "^(run_shell_command|write_file|replace|read_file|glob|grep_search)$",
}


def guard_hook_command(root: Path, tool: str) -> str:
    "."






    if tool == "gemini":
        top, rel = GEMINI_TOP, LAUNCHER_PATH
    else:
        top = GIT_TOP
        rel = (git_text(root, "rev-parse", "--show-prefix") or "") + LAUNCHER_PATH
    command = f'{top}; [ -n "$top" ] && "$top"/{shlex.quote(rel)} guard --host {tool}'




    return f"{command} || {{ printf '%s\\n' {shlex.quote(GUARD_DID_NOT_RUN)} >&2; }}"


def guard_hook_entry(tool: str, command: str) -> dict[str, Any]:
    "."
    matcher = GUARD_HOOK_MATCHERS[tool]
    if tool == "copilot":
        return {"type": "command", "bash": command, "matcher": matcher, "timeoutSec": 30}
    handler: dict[str, Any] = {"type": "command", "command": command}
    if tool == "gemini":
        handler["name"] = "specone-guard"
    return {"matcher": matcher, "hooks": [handler]}


def _has_guard_hook(tool: str, entries: list[Any]) -> bool:
    "."



    return _guard_hook_index(tool, entries) is not None


def _guard_hook_index(tool: str, entries: list[Any]) -> int | None:
    "."
    wanted = f"guard --host {tool}"
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue
        handlers = entry.get("hooks") if tool != "copilot" else [entry]
        for handler in handlers if isinstance(handlers, list) else []:
            if not isinstance(handler, dict):
                continue
            for key in ("command", "bash"):
                value = handler.get(key)
                if isinstance(value, str) and wanted in value and "specone" in value:
                    return index
    return None


def _unsafe_hook_folder(root: Path, rel: str) -> bool:
    "."
    parts = Path(rel).parent.parts
    return any(
        codex_agents.unsafe_directory(root.joinpath(*parts[: n + 1])) for n in range(len(parts))
    )


def guard_hook_file(
    root: Path, tool: str
) -> tuple[PlannedFile, dict[str, Any], dict[str, Any] | None]:
    "."













    rel = GUARD_HOOK_FILES[tool]
    event = GUARD_HOOK_EVENTS[tool]
    command = guard_hook_command(root, tool)
    entry = guard_hook_entry(tool, command)
    row: dict[str, Any] = {"tool": tool, "file": rel, "event": event, "command": command}
    path = root / rel
    if _unsafe_hook_folder(root, rel):
        where = (
            "a real .codex directory. Check /hooks in Codex."
            if tool == "codex"
            else "real project folders, not links."
        )
        warning = {
            "code": "guard_hook_not_added",
            "app": None,
            "files": [rel],
            "message": f"{rel} requires {where}",
        }
        return PlannedFile(rel, "skip", None, None), {**row, "action": "not_added"}, warning
    if not os.path.lexists(path):
        fresh: dict[str, Any] = {"version": 1} if tool == "copilot" else {}
        fresh["hooks"] = {event: [entry]}
        text = json.dumps(fresh, indent=2) + "\n"
        return PlannedFile(rel, "create", text, None), {**row, "action": "create"}, None
    skip = PlannedFile(rel, "skip", None, None)
    try:
        data = json.loads(read_text(path))
        json.dumps(data)
    except (ReadError, ValueError, RecursionError):
        data = None
    hooks = data.get("hooks", {}) if isinstance(data, dict) else None
    entries = hooks.get(event, []) if isinstance(hooks, dict) else None
    if path.is_symlink() or not isinstance(entries, list):
        manual = json.dumps({"hooks": {event: [entry]}})
        message = (
            f"{rel} is not a JSON object with a `hooks` object and a `{event}` list; "
            f"left as is. The owner adds the specone guard hook by hand, not the agent "
            f"(GUARD-SELF-AC05): {manual}"
        )
        warning = {"code": "guard_hook_not_added", "app": None, "files": [rel], "message": message}
        return skip, {**row, "action": "not_added"}, warning
    found = _guard_hook_index(tool, entries)
    if found is not None and entries[found] == entry:
        return skip, {**row, "action": "unchanged"}, None
    if not isinstance(data, dict) or not isinstance(hooks, dict):
        return skip, {**row, "action": "unchanged"}, None


    hooks[event] = (
        [*entries, entry] if found is None else [*entries[:found], entry, *entries[found + 1 :]]
    )
    data["hooks"] = hooks
    if tool == "copilot":
        data.setdefault("version", 1)
    text = json.dumps(data, indent=2) + "\n"
    return PlannedFile(rel, "update", text, None), {**row, "action": "update"}, None


def _guard_hook_lines(rows: Sequence[dict[str, Any]], dry_run: bool) -> list[str]:
    "."
    lines = []
    for row in rows:
        hook = f"{row['event']} hook `{row['command']}`"
        if row["action"] in ("create", "update"):
            verb = "would add" if dry_run else "added"
            trust = " (review and trust it in Codex with /hooks)" if row["tool"] == "codex" else ""
            lines.append(f"{verb} the specone guard {hook} to {row['file']}{trust}")
        elif row["action"] == "unchanged":
            lines.append(f"{row['file']} already has the specone guard {hook}")
        else:
            lines.append(
                f"the owner adds the specone guard {hook} to {row['file']} by hand, "
                "not the agent (see warning)"
            )
    return lines


def guard_hook_local_warning(mode: str, rows: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    "."





    files = [row["file"] for row in rows if row["action"] != "not_added"]
    if mode not in ("absolute", "plugin") or not files:
        return None
    message = (
        f"the specone guard hook in {', '.join(files)} works only where `specone init` ran; "
        f'on other clones it is off, and each call warns "{GUARD_DID_NOT_RUN}", until '
        "`specone init` runs there"
    )
    return {"code": "guard_hook_local", "app": None, "files": files, "message": message}


CLAUDE_MD_PATH = "CLAUDE.md"
DOT_CLAUDE_MD_PATH = ".claude/CLAUDE.md"
RULE_OPEN = "<!-- specone:rule -->"
RULE_CLOSE = "<!-- /specone:rule -->"
RULE_TEXT = (
    "For a new feature or a behaviour change, start with `{spec} <idea>`; for a bug, "
    "`{fix} <bug>`. Small edits (typos, renames, docs) need no spec."
)


def rule_uses_skills(root: Path, tool_names: Sequence[str]) -> bool:
    "."










    if claude_plugin_enabled(root):
        return False
    skill = root / ".claude" / "skills" / "specone-spec"
    return "claude" in tool_names or os.path.lexists(skill)


def _rule_line(skills: bool) -> str:
    "."
    if skills:
        return RULE_TEXT.format(spec="/specone-spec", fix="/specone-fix")
    return RULE_TEXT.format(spec="/specone:spec", fix="/specone:fix")


def _with_rule(text: str, rule: str) -> str | None:
    "."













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
    "."
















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
    "."









    if path.is_symlink():
        return "it is a symlink"
    if not path.resolve().is_relative_to(root.resolve()):
        return "it resolves outside the project root"
    if not is_regular_file(path):
        return "it is not a regular file"
    return None


def write_claude_md(root: Path, item: PlannedFile) -> str | None:
    "."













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
    "."
    return {
        "code": "claude_md_skipped",
        "app": None,
        "files": [rel],
        "message": f"{rel} left as it is: {why}; add the specone rule block by hand",
    }


def _launcher_file(root: Path, launcher: Launcher) -> tuple[PlannedFile, dict[str, Any] | None]:
    "."






    path = root / LAUNCHER_PATH
    content = render_launcher(launcher)
    if not os.path.lexists(path):
        return PlannedFile(LAUNCHER_PATH, "create", content, 0o755), None
    if path.is_symlink():
        return PlannedFile(LAUNCHER_PATH, "skip", None, None), None
    skip = PlannedFile(LAUNCHER_PATH, "skip", None, None)
    try:
        text = read_text(path)
    except ReadError:
        return skip, _launcher_kept()
    ours_absolute = (
        LAUNCHER_MARKER in text.splitlines() and _json_value(MODE_RE, text) == "absolute"
    )
    if launcher_is_broken(text, path.parent) or (ours_absolute and launcher.mode == "relative"):
        return PlannedFile(LAUNCHER_PATH, "update", content, 0o755), None
    if text == content:
        return skip, None
    same = (_json_value(MODE_RE, text), _json_value(TARGET_RE, text)) == (
        launcher.mode,
        launcher.target,
    )
    if same and _shipped_launcher(text):
        return PlannedFile(LAUNCHER_PATH, "update", content, 0o755), None
    return skip, _launcher_kept()


def _shipped_launcher(text: str) -> bool:
    "."




    normal = MODE_RE.sub("MODE = {{MODE}}", text, count=1)
    normal = TARGET_RE.sub("TARGET = {{TARGET}}", normal, count=1)
    normal = VERSION_RE.sub("@v{{VERSION}}#subdirectory", normal)
    digest = hashlib.sha256(normal.encode("utf-8", "surrogatepass")).hexdigest()
    return digest in SHIPPED_LAUNCHERS


def _codex_agent_warning(path: str, why: str) -> dict[str, Any]:
    "."
    return {
        "code": "codex_agent_not_added",
        "app": None,
        "files": [path],
        "message": f"{path} left alone: {why}. Use the inline checklist.",
    }


def _launcher_kept() -> dict[str, Any]:
    "."
    message = (
        f"{LAUNCHER_PATH} differs from the launcher specone init writes and was left as "
        "it is; owner steps run without it until it matches (the owner may delete it and "
        "run `specone init` again)"
    )
    return {"code": "launcher_kept", "app": None, "files": [LAUNCHER_PATH], "message": message}


def _audit_workflow_file(root: Path) -> tuple[PlannedFile, dict[str, Any] | None]:
    "."





    return _workflow_file(root, AUDIT_WORKFLOW_PATH, "specone-audit", "audit_workflow")


def _check_workflow_file(root: Path) -> tuple[PlannedFile, dict[str, Any] | None]:
    "."



    return _workflow_file(root, CHECK_WORKFLOW_PATH, "specone-check", "pr_check_workflow")


def _workflow_file(
    root: Path, path: str, name: str, code_prefix: str
) -> tuple[PlannedFile, dict[str, Any] | None]:
    "."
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
    "."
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
) -> tuple[PlannedFile, dict[str, Any] | None]:
    "."










    planned = _file(root, CONFIG_PATH, render_config(apps, mode, tool_names or ()))
    if planned.action == "create":
        content = planned.content or ""
        content = set_audit_schedule_off(content) if schedule_off else content
        content = set_pr_check_off(content) if pr_check_off else content
        return dataclasses.replace(planned, content=content), None
    if not (set_mode or tool_names or new_apps or schedule_off or pr_check_off):
        return planned, None
    try:
        text = read_text(root / CONFIG_PATH)
        config = _parse_config(text)
    except (ReadError, ValueError):
        return planned, None

    want: dict[str, Any]
    edits: list[tuple[bool, Callable[[str], str], dict[str, Any], str]] = []
    if set_mode:
        needed = _table(config, "knowledge").get("mode", DEFAULT_KNOWLEDGE_MODE) != mode
        want = {"knowledge": {**_table(config, "knowledge"), "mode": mode}}
        line = f"[knowledge] mode = {toml_str(mode)}"
        edits.append((needed, lambda t: set_knowledge_mode(t, mode), want, line))
    if tool_names:
        names = list(tool_names)
        needed = config.get("tools") != names
        line = f"{tools_line(names)} (above the first table)"
        edits.append((needed, lambda t: set_tools_line(t, names), {"tools": names}, line))
    if new_apps:
        blocks = [app_block(app) for app in new_apps]
        listed = config.get("apps", [])
        added = [entry for block in blocks for entry in load_toml(block)["apps"]]
        want = {"apps": [*(listed if isinstance(listed, list) else ()), *added]}
        line = "; ".join(f"[[apps]] {', '.join(block.splitlines()[1:])}" for block in blocks)
        edits.append((True, lambda t: _append_blocks(t, blocks), want, line))
    if schedule_off:
        want = {"audit": {**_table(config, "audit"), "schedule": False}}
        needed = _table(config, "audit").get("schedule") is not False
        edits.append((needed, set_audit_schedule_off, want, "[audit] schedule = false"))
    if pr_check_off:
        want = {"ci": {**_table(config, "ci"), "pr_check": False}}
        needed = _table(config, "ci").get("pr_check") is not False
        edits.append((needed, set_pr_check_off, want, "[ci] pr_check = false"))
    edits = [edit for edit in edits if edit[0]]
    if not edits:
        return planned, None
    new = text
    for _needed, change, want, _line in edits:
        new = change(new)
        config = {**config, **want}
    try:
        safe = _parse_config(new) == config
    except ValueError:
        safe = False
    if safe:
        return PlannedFile(CONFIG_PATH, "update", new, None), None
    message = (
        f"{CONFIG_PATH} left as it is: init cannot change it safely in its present form; "
        f"set by hand: {'; '.join(line for *_edit, line in edits)}"
    )
    return planned, {
        "code": "config_not_updated",
        "app": None,
        "files": [CONFIG_PATH],
        "message": message,
    }


def _parse_config(text: str) -> dict[str, Any]:
    "."
    return load_toml(text.removeprefix("\ufeff"))


def _table(config: Mapping[str, Any], name: str) -> dict[str, Any]:
    "."
    value = config.get(name)
    return value if isinstance(value, dict) else {}


def _append_blocks(text: str, blocks: Sequence[str]) -> str:
    "."
    sep = "" if not text or text.endswith("\n") else "\n"
    return text + sep + "".join(f"\n{block}" for block in blocks)


def existing_modules(root: Path, apps: Sequence[AppStack]) -> dict[str, dict[str, str]]:
    "."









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
    "."









    try:
        text = read_text(root / AGENTS_PATH)
    except ReadError:
        return False
    lines = {line.strip() for line in text.splitlines()}
    return AGENTS_MARKERS[0] in lines or AGENTS_MARKERS[2] in lines or AGENTS_MARKERS[1] in text


def _command_warnings(apps: Sequence[AppStack], env: Mapping[str, str]) -> list[dict[str, Any]]:
    "."
    warnings: list[dict[str, Any]] = []
    for app in apps:
        command = app.commands.test
        if not command:
            continue
        try:
            words = shlex.split(command)
        except ValueError:
            continue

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
    "."























    new_apps = [app for app in detection.apps if app.name in append_apps]
    config_file, config_kept = _config_file(
        root,
        detection.apps,
        mode,
        set_mode,
        tool_names,
        new_apps,
        audit_schedule == "off",
        pr_check == "off",
    )
    files = [config_file]
    for app in detection.apps:
        for name in KNOWLEDGE_FILES:
            rel = f".specone/knowledge/apps/{app.name}/{name}"
            files.append(_file(root, rel, _knowledge_text(name, app, date)))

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
    for name in COMMON_FILES:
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
    launcher_file, launcher_warning = _launcher_file(root, launcher)
    files.append(launcher_file)
    files.append(_windows_launcher_file(root))
    warnings = [w.to_dict() for w in detection.warnings]
    warnings += [launcher_warning] if launcher_warning else []
    warnings += [config_kept] if config_kept else []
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
    specify = root / SPECIFY_DIR
    if specify.is_dir() and not specify.is_symlink():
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
    if appended is not None:
        files[files.index(agents)] = PlannedFile(AGENTS_PATH, "update", appended, None)
    modules = scan.modules if scan else ()
    return InitPlan(tuple(files), tuple(warnings), section, launcher, mode, modules)


SPECONE_FOLDERS = (".specone", ".specone/bin", ".specone/knowledge", ".specone/state",
                   ".specone/reports")
"""specone's own folders that must be real folders when they exist (SECRET-MASK-AC04)."""


def refuse_linked_specone(root: Path) -> None:
    "."







    for rel in SPECONE_FOLDERS:
        if codex_agents.unsafe_directory(root / rel):
            raise UsageError(
                f"{rel} must be a real folder inside the project, not a link or a file; "
                "init wrote nothing"
            )


def _outside_root(root: Path, rel: str) -> bool:
    "."
    real_root = root.resolve()
    path = root / rel.rstrip("/")
    try:
        target = path.resolve() if path.is_symlink() else path.parent.resolve()
    except (OSError, RuntimeError):
        return True
    return not target.is_relative_to(real_root)


def skip_outside(root: Path, plan: InitPlan) -> InitPlan:
    "."









    outside = [
        f.path
        for f in plan.files
        if (f.action != "skip" or (root / f.path.rstrip("/")).is_symlink())
        and _outside_root(root, f.path)
    ]
    if not outside:
        return plan
    files = tuple(
        PlannedFile(f.path, "skip", None, None) if f.path in outside else f for f in plan.files
    )
    warning = {
        "code": "init_path_outside",
        "app": None,
        "files": outside,
        "message": "left alone, because a link leads outside the project: " + ", ".join(outside),
    }
    return dataclasses.replace(plan, files=files, warnings=(*plan.warnings, warning))


LINK_CHECKED_ELSEWHERE = frozenset({AGENTS_PATH, CLAUDE_MD_PATH, DOT_CLAUDE_MD_PATH})
"""Planned files whose links have their own checks (INIT-AGENTS-AC03, INIT-NUDGE-AC04)."""


def skip_links(root: Path, plan: InitPlan) -> InitPlan:
    "."













    named = {f for w in plan.warnings for f in w.get("files") or ()}
    linked = [
        f.path
        for f in plan.files
        if not f.path.endswith("/")
        and f.path not in LINK_CHECKED_ELSEWHERE
        and f.path not in named
        and (root / f.path).is_symlink()
    ]
    if not linked:
        return plan
    files = tuple(
        PlannedFile(f.path, "skip", None, None) if f.path in linked else f for f in plan.files
    )
    warning = {
        "code": "init_path_link",
        "app": None,
        "files": linked,
        "message": "left alone, because the file is a link: " + ", ".join(linked),
    }
    return dataclasses.replace(plan, files=files, warnings=(*plan.warnings, warning))


def _write_new(path: Path, content: str, create_only: bool, mode: int | None) -> None:
    "."









    if path.is_symlink():
        raise OSError(f"{path.name} is a link")
    if create_only:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        try:
            with open(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return
    if path.exists():
        if not is_regular_file(path) or not os.access(path, os.W_OK):
            raise OSError(f"{path.name} is not a writable file")
        mode = stat.S_IMODE(path.stat().st_mode) if mode is None else mode
    write_text_atomic(path, content, mode=mode)


def apply_plan(root: Path, plan: InitPlan) -> list[str]:
    "."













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
            guarded = item.path.startswith(".codex/") or item.path in GUARD_HOOK_FILES.values()
            if guarded and _unsafe_hook_folder(root, item.path):
                raise SpeconeError(f"unsafe path: {item.path}")
            if item.action == "update" and item.path.startswith(f"{codex_agents.DIRECTORY}/"):


                if not codex_agents.rewrite_if_shipped(root, item.path, item.content):
                    unwritten.append(item.path)
                continue
            if guarded and path.is_symlink():
                raise SpeconeError(f"unsafe path: {item.path}")
            path.parent.mkdir(parents=True, exist_ok=True)
            create_only = item.action == "create" and item.path.startswith(".codex/")
            _write_new(path, item.content, create_only, item.mode)
        except OSError as exc:
            raise SpeconeError(f"cannot write {item.path}: {exc}") from exc
    return unwritten


def _append_agents(path: Path, content: str) -> bool:
    "."

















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
        if started:
            with contextlib.suppress(OSError):
                os.truncate(path, len(old))
        return False
    return True


WARNING_HINTS = {
    "no_test_command": 'set `test = "..."` under [[apps]] in .specone/config.toml, '
    "or add a test script",
}


def _app_lines(apps: Sequence[AppStack], plan: InitPlan) -> list[str]:
    "."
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


def _specone_files(root: Path) -> list[str]:
    "."






    planned = [claude_md_file(root, True, skills) for skills in (True, False)]
    planned.append(claude_settings_file(root, True, current_rules()))
    planned += [_audit_workflow_file(root), _check_workflow_file(root)]
    found = [f.path for f, warning in planned if f and f.action == "skip" and not warning]
    found += [a.path for a in codex_agents.plan(root) if not a.conflict]
    for tool, rel in GUARD_HOOK_FILES.items():
        with contextlib.suppress(ReadError):
            text = read_text(root / rel)
            if f"guard --host {tool}" in text and "/specone" in text:
                found.append(rel)
    with contextlib.suppress(ReadError):
        lines = read_text(root / GITATTRIBUTES_PATH).splitlines()
        if any(line.strip().endswith(f"merge={MERGE_DRIVER}") for line in lines):
            found.append(GITATTRIBUTES_PATH)
    top = root.resolve()
    return [p for p in found if (root / p).exists() and (root / p).resolve() == top / p]


def _placed_skills(root: Path, launcher: Launcher) -> list[str]:
    "."
    try:
        folders = {target.folder: target.name for target in tools.TOOLS}
        names = [name for folder, name in folders.items() if (root / folder).is_dir()]
        items = tools.plan_tools(root, names, skills_source(root, launcher), False)
    except (OSError, ValueError):
        return []
    return [i.path for i in items if i.method in ("unchanged", "update")]


def _skill_words(root: Path, placed: Sequence[str], listed: Sequence[str]) -> list[str]:
    "."




    new = {s for s in placed if any(p == s or p.startswith(f"{s}/") for p in listed)}
    words = []
    for folder in sorted({s.rsplit("/", 1)[0] for s in new}):
        mine = {s for s in placed if s.startswith(f"{folder}/")}
        matched = {p.relative_to(root).as_posix() for p in (root / folder).glob("specone-*")}
        if matched == mine and git(root, "check-ignore", "--", *sorted(mine)) is None:
            words.append(f"{folder}/{tools.PREFIX}*")
        else:
            words += sorted(new & mine)
    return words


def _uncommitted(root: Path, paths: Sequence[str]) -> list[str]:
    "."
    out = git(root, "status", "--porcelain", "-z", "-uall", "--no-renames", "--", *paths)
    prefix = os.fsdecode(git(root, "rev-parse", "--show-prefix") or b"").rstrip("\n")
    listed = [entry[3:] for entry in os.fsdecode(out or b"").split("\0") if entry]
    return [path.removeprefix(prefix) for path in listed]


def _commit_command(plan: InitPlan, root: Path) -> str | None:
    "."






    skills = _placed_skills(root, plan.launcher)
    files = {f.path for f in plan.files if f.action != "skip"}.union(_specone_files(root))
    listed = _uncommitted(root, [*sorted(files), *skills])
    ignored = os.fsdecode(git(root, "check-ignore", "--", ".specone", AGENTS_PATH) or b"")
    add = [p for p in (".specone", AGENTS_PATH) if p not in ignored.splitlines()]
    excludes: list[str] = []
    if plan.launcher.mode == "absolute" and ".specone" in add:

        excludes = [f":(exclude){LAUNCHER_PATH}", f":(exclude){WINDOWS_LAUNCHER_PATH}"]
    written = files.intersection(listed)

    add += [p for p in (CLAUDE_MD_PATH, DOT_CLAUDE_MD_PATH, CLAUDE_SETTINGS_PATH) if p in written]

    add += _skill_words(root, skills, listed)

    add += [p for p in (AUDIT_WORKFLOW_PATH, CHECK_WORKFLOW_PATH) if p in written]
    add += [GITATTRIBUTES_PATH] if GITATTRIBUTES_PATH in written else []
    add += [p for p in GUARD_HOOK_FILES.values() if p in written]
    add += sorted(p for p in written if p.startswith(f"{codex_agents.DIRECTORY}/"))
    if (root / ".gitmodules").is_file():
        add.append(".gitmodules")
    if not add or not git(root, "status", "--porcelain", "--", *add, *excludes):
        return None
    shown = [add[0], *(f"'{e}'" for e in excludes), *add[1:]]
    return f"git add {' '.join(shown)}"


def _next_lines(
    apps: Sequence[AppStack], plan: InitPlan, root: Path, commit: str | None
) -> list[str]:
    "."





    stack = ", ".join(app.stack_file for app in apps)
    review = f"review {stack}" if apps else "add [[apps]] to .specone/config.toml"
    cli = LAUNCHER_PATH
    placed = sorted({i.tool for i in plan.tools if i.method != "conflict"})
    others = [t for t in placed if t != "claude"]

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
    "."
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
    "."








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
    hook_lines: Sequence[str] = (),
    commit: str | None = None,
) -> str:
    "."








    words = {"create": "created", "skip": "skipped", "update": "updated"}
    lines = []
    if dry_run:
        words = {"create": "would create", "skip": "skipped", "update": "would update"}
        lines.append("dry run: nothing is written")
    lines += [f"{words[f.action]} {f.path}" for f in plan.files if f.action != "skip"]


    left = {
        path
        for w in plan.warnings
        if w.get("code") == "codex_agent_not_added"
        for path in w.get("files") or ()
    }
    roles = [
        f
        for f in plan.files
        if f.action == "skip"
        and f.path.startswith(f"{codex_agents.DIRECTORY}/")
        and f.path not in left
    ]
    if roles:
        lines.append("Codex roles in place: " + ", ".join(f.path for f in roles))
    lines += _kept_lines(plan)
    if driver_action in ("set", "kept"):
        word = "would set" if dry_run and driver_action == "set" else driver_action
        lines.append(f"{word} git config merge.{MERGE_DRIVER}.driver")
    lines += tools.report_lines(plan.tools, dry_run, replace_command, replace_skills)
    lines += hook_lines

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
    if plan.agents_section is not None and adding is not None:
        block = f"<!-- specone -->\n{plan.agents_section}<!-- /specone -->"
        lines += ["", "AGENTS.md exists; init adds this block at its end:", "", block]
    elif plan.agents_section is not None:
        lines += ["", "AGENTS.md exists; add this section to it:", "", plan.agents_section]
    elif any(f.path == AGENTS_PATH and f.action == "skip" for f in plan.files):
        lines.append("AGENTS.md already has the specone section")
    if not dry_run:
        lines += _next_lines(apps, plan, root, commit)
    return "\n".join(lines).rstrip("\n")


_DATE_SENTINEL = "\x00DATE\x00"


def _same_as_template(path: Path, rendered: str) -> bool:
    "."








    try:
        text = read_text(path)
    except ReadError:
        return False
    pattern = re.escape(rendered).replace(re.escape(_DATE_SENTINEL), r"\d{4}-\d{2}-\d{2}")
    return re.fullmatch(pattern, text) is not None


def knowledge_templates(root: Path, apps: Sequence[AppStack], plan: InitPlan) -> list[str]:
    "."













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
    "."










    if launcher.mode == "relative":
        cli = Path(os.path.normpath(root.resolve() / ".specone" / "bin" / launcher.target))
        folder = cli.parents[1] / "src" / "specone" / "templates" / "skills"
        if folder.is_dir():
            return folder
    return tools.portable_skills_dir()


def run(args: argparse.Namespace, project: Project) -> Result:
    "."















    root = project.root
    refuse_linked_specone(root)
    given = tools.parse_tools(args.tools) if args.tools is not None else ()
    recorded = recorded_tools(project.config) if project.has_config else []
    tools_given = args.tools is not None


    detected: list[dict[str, str]] = []
    if not tools_given and "tools" not in (project.config if project.has_config else {}):
        detected = tools.detect_tools(root)
        if detected:
            given = tuple(item["tool"] for item in detected)
            tools_given = True

    tools_arg = f" --tools {','.join(given)}" if tools_given else ""
    replace_command = f"{LAUNCHER_PATH} init{tools_arg} --replace-skills"
    wants_claude = "claude" in (given if tools_given else recorded)
    plugin_skills = wants_claude and claude_plugin_enabled(root)
    if plugin_skills:

        given = tuple(name for name in given if name != "claude")
        recorded_names = [name for name in recorded if name != "claude"]
    else:
        recorded_names = recorded


    record = tools.order_tools([*recorded, *given]) if given else None
    names = tuple(given) if tools_given else tuple(recorded_names)

    no_tools = bool(args.replace_skills) and not names
    dry_run = bool(args.dry_run) or no_tools
    refs = parse_app_args(args.app, root)
    appended: tuple[str, ...] = ()
    taken: list[dict[str, Any]] = []
    if project.has_config:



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
    secrets_warning = config_warning(rules)
    if secrets_warning is not None:
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, secrets_warning))

    plan = dataclasses.replace(plan, warnings=(*plan.warnings, *ignored_warnings(rules)))


    rule_on = rule_enabled(project.config)
    claude_code = settings is not None or plan.launcher.mode == "plugin"
    skills = rule_uses_skills(root, record if record is not None else recorded)
    claude_md, claude_md_warning = claude_md_file(root, rule_on and claude_code, skills)
    specs_dir = str(project.config.get("specs_dir", DEFAULT_CONFIG["specs_dir"]))
    plan = dataclasses.replace(plan, files=(*plan.files, _gitattributes_file(root, specs_dir)))

    guard_hooks: list[dict[str, Any]] = []
    for tool in tools.order_tools(names):
        if tool not in GUARD_HOOK_FILES:
            continue
        hook_file, hook_row, hook_warning = guard_hook_file(root, tool)
        guard_hooks.append(hook_row)
        plan = dataclasses.replace(
            plan,
            files=(*plan.files, hook_file),
            warnings=(*plan.warnings, *((hook_warning,) if hook_warning else ())),
        )
    local = guard_hook_local_warning(plan.launcher.mode, guard_hooks)
    if local is not None:
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, local))
    agents = codex_agents.plan(root) if "codex" in names else []
    for agent in agents:
        action: Action = "skip"
        if agent.content:
            action = "update" if agent.update else "create"
        if agent.content or os.path.lexists(root / agent.path):
            file = PlannedFile(agent.path, action, agent.content, None)
            plan = dataclasses.replace(plan, files=(*plan.files, file))
        if agent.conflict:
            warning = _codex_agent_warning(agent.path, agent.conflict)
            plan = dataclasses.replace(plan, warnings=(*plan.warnings, warning))
    plan = skip_links(root, skip_outside(root, plan))
    driver, driver_warning = merge_driver(root, write=not dry_run)
    if driver_warning is not None:
        plan = dataclasses.replace(plan, warnings=(*plan.warnings, driver_warning))
    if not dry_run:
        unwritten = apply_plan(root, plan)
        agents_update = any(f.path == AGENTS_PATH and f.action == "update" for f in plan.files)
        if AGENTS_PATH in unwritten:
            kept = tuple(
                PlannedFile(f.path, "skip", None, None) if f.path == AGENTS_PATH else f
                for f in plan.files
            )
            plan = dataclasses.replace(plan, files=kept)
        elif agents_update:
            plan = dataclasses.replace(plan, agents_section=None)

        changed = {p for p in unwritten if p.startswith(f"{codex_agents.DIRECTORY}/")}
        if changed:
            moved = "it changed since init read it"
            plan = dataclasses.replace(
                plan,
                files=tuple(
                    PlannedFile(f.path, "skip", None, None) if f.path in changed else f
                    for f in plan.files
                ),
                warnings=(
                    *plan.warnings,
                    *(_codex_agent_warning(p, moved) for p in sorted(changed)),
                ),
            )
            agents = [
                dataclasses.replace(a, content=None, conflict=moved) if a.path in changed else a
                for a in agents
            ]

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
    commit = None if dry_run else _commit_command(plan, root)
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
        "guard_hooks": guard_hooks,
        **({"codex_agents": [agent.row() for agent in agents]} if agents else {}),
        "knowledge_templates": knowledge_templates(root, detection.apps, plan),


        "commit": commit,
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
        hook_lines=_guard_hook_lines(guard_hooks, dry_run),
        commit=commit,
    )
    if no_tools:
        report = NO_TOOLS
    if detected:
        names_text = ", ".join(item["tool"] for item in detected)
        markers = ", ".join(item["marker"] for item in detected)
        report = f"detected: {names_text} (from {markers}); pass --tools to choose\n{report}"

    report = "\n".join([report, *(f"migrated {path}" for path in migrated)])
    return Result(SCHEMA, data, 0, report)


def _taken_names(
    values: Sequence[str], refs: Sequence[AppRef], listed: dict[str, str]
) -> list[dict[str, Any]]:
    "."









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
