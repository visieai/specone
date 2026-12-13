"""The `specone stack detect` command (spec: CLI-STACK-AC04)."""

from __future__ import annotations

import argparse
import json
import re
import tomllib
from typing import Any

from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command, global_flags
from specone.project import CONFIG_PATH as CONFIG_FILE
from specone.project import Project, load_project
from specone.stack.detect import apps_from_config, detect
from specone.stack.files import ReadError, read_text
from specone.stack.model import AppStack, Change, Detection
from specone.stack.stackmd import (
    StackValues,
    diff_stack,
    parse_stack_md,
    render_stack_deps_md,
    render_stack_md,
    today,
)
from specone.state import write_text_atomic

SCHEMA = "specone.stack/1"
CONFIG_PATH = CONFIG_FILE.as_posix()
DETECT_HELP = "detect each app's runtime, dependencies and commands"


def register(subparsers: Subparsers) -> None:
    """Registers `specone stack detect`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(subparsers, "stack", "detect the project's stack", needs_config=False)
    actions = parser.add_subparsers(dest="action", metavar="<action>", required=True)
    detect_parser = actions.add_parser(
        "detect", parents=[global_flags()], help=DETECT_HELP, description=DETECT_HELP
    )
    detect_parser.add_argument("--app", metavar="NAME", help="detect only this app")
    detect_parser.add_argument(
        "--write", action="store_true", help="write .specone/knowledge/apps/<app>/stack.md"
    )
    detect_parser.add_argument(
        "--confirmed", action="store_true", help="with --write, mark stack.md as confirmed"
    )
    detect_parser.add_argument(
        "--test-command",
        metavar="CMD",
        default=None,
        help="with --app: set the app's confirmed test command in .specone/config.toml",
    )
    detect_parser.add_argument(
        "--replace",
        action="store_true",
        help="with --test-command: replace an existing test command",
    )
    detect_parser.set_defaults(run=run, needs_config=False)


def previous_changes(project: Project, app: AppStack) -> list[Change] | None:
    """Compares an app with its previous stack.md.

    Args:
        project: The project.
        app: The detected app.

    Returns:
        The changes, or None when there is no previous stack.md. An
        unreadable file counts as one without values.
    """
    path = project.root / app.stack_file
    if not path.is_file():
        return None
    texts: list[str] = []
    for item in (path, project.root / app.deps_file):  # AC04: the list is in stack-deps.md
        try:
            texts.append(read_text(item))
        except ReadError:
            continue
    old = parse_stack_md("\n".join(texts)) if texts else StackValues()
    return diff_stack(old, app)


def report(detection: Detection, changes: list[list[Change] | None], written: list[str]) -> str:
    """Builds the text report.

    Args:
        detection: The detection result.
        changes: The changes per app (None when there was no stack.md).
        written: The stack.md files written.

    Returns:
        The report text.
    """
    out: list[str] = []
    for app, changed in zip(detection.apps, changes, strict=True):
        out.append(f"{app.name} ({app.path}): {app.language} {app.kind}")
        for runtime in app.runtimes:
            out.append(f"  runtime: {runtime.name} {runtime.value} ({runtime.source})")
        if not app.runtimes:
            out.append("  runtime: unknown")
        if app.package_manager:
            out.append(f"  package manager: {app.package_manager.name}")
        if app.frameworks:
            names = ", ".join(f"{f.name} {f.resolved or '-'}" for f in app.frameworks)
            out.append(f"  frameworks: {names}")
        out.append(f"  {len(app.dependencies)} dependencies")
        for key, value in app.commands.to_dict().items():
            if value:
                out.append(f"  {key}: {value}")
        for change in changed or []:
            out.append(f"  changed: {change.name} {change.old or '-'} -> {change.new or '-'}")
    out += [f"wrote {path}" for path in written]
    out += [f"warning: {w.code}: {w.message}" for w in detection.warnings]
    if any(changes) and not written:
        out.append("run with --write to update stack.md (add --confirmed to confirm it)")
    return "\n".join(out)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone stack detect`.

    Args:
        args: Parsed arguments (`app`, `write`, `confirmed`).
        project: The project.

    Returns:
        The `specone.stack/1` result (exit 0).

    Raises:
        UsageError: For `--confirmed` without `--write` or an unknown `--app`.
        SpeconeError: For a bad `[[apps]]` entry in the config.
    """
    if args.confirmed and not args.write:
        raise UsageError("--confirmed needs --write")
    updated: list[str] = []
    test_change: dict[str, Any] | None = None
    if args.replace and args.test_command is None:
        raise UsageError("--replace needs --test-command")
    if args.test_command is not None:
        command = args.test_command.strip()
        if not command or "\n" in command:
            raise UsageError("--test-command needs a one-line command")
        if not args.app:
            raise UsageError("--test-command needs --app <name>")
        if not project.has_config:
            raise UsageError("--test-command needs .specone/config.toml; run `specone init` first")
        config_path = project.root / CONFIG_PATH
        old_text = read_text(config_path)
        new_text, action, previous = set_test_command(old_text, args.app, command, args.replace)
        if new_text != old_text:
            write_text_atomic(config_path, new_text)
            updated.append(CONFIG_PATH)
            project = load_project(str(project.root))
        # `command` is the command in use after the run (AC07): the old one
        # when it was kept; `requested` is what was asked for.
        in_use = previous if action == "kept" and previous is not None else command
        test_change = {
            "app": args.app,
            "command": in_use,
            "requested": command,
            "action": action,
            "previous": previous,
        }
    refs = apps_from_config(project.config) if project.has_config else None
    detection = detect(project.root, refs, only=args.app)
    changes = [previous_changes(project, app) for app in detection.apps]
    written: list[str] = []
    if args.write:
        date = today()
        for app in detection.apps:
            for rel, render in (
                (app.stack_file, render_stack_md),
                (app.deps_file, render_stack_deps_md),
            ):
                path = project.root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                # CLI-STACK-AC04: never write through a committed symlink (CWE-59).
                if not path.parent.resolve().is_relative_to(project.root.resolve()):
                    raise SpeconeError(f"{rel}: its folder leads outside the project; fix it")
                text = render(app, confirmed=args.confirmed, date=date)
                write_text_atomic(path, text)
                written.append(rel)
    data = {
        "apps": [
            app.to_dict(changed) for app, changed in zip(detection.apps, changes, strict=True)
        ],
        "warnings": [w.to_dict() for w in detection.warnings],
        "written": written,
        "updated": updated,
        "test_command": test_change,
    }
    text = report(detection, changes, written)
    if test_change is not None:
        text = _test_command_line(test_change) + "\n" + text
    return Result(SCHEMA, data, 0, text)


def _test_command_line(change: dict[str, Any]) -> str:
    """Describes the `--test-command` outcome in one line (AC07)."""
    app, command, previous = change["app"], change["requested"], change["previous"]
    if change["action"] == "kept":
        return (
            f"{app}: kept test = {previous!r} in .specone/config.toml; "
            f"add --replace to set {command!r}"
        )
    return f"{app}: {change['action']} test = {command!r} in .specone/config.toml"


# A TOML table header line: bare, "quoted" or 'literal' keys joined by dots (CLI-HARDENING-AC07).
_KEY = r"""(?:[A-Za-z0-9_-]+|"(?:[^"\\]|\\.)*"|'[^']*')"""
_TABLE_RE = re.compile(rf"^\s*\[\[?\s*{_KEY}(?:\s*\.\s*{_KEY})*\s*\]\]?\s*(#.*)?$")
_APPS_RE = re.compile(r"^\s*\[\[\s*apps\s*\]\]\s*(#.*)?$")
_NAME_RE = re.compile(r"^\s*name\s*=\s*(.+?)\s*$")
_TEST_RE = re.compile(r"^\s*test\s*=")


def set_test_command(
    text: str, app: str, command: str, replace: bool
) -> tuple[str, str, str | None]:
    """Sets an app's `test` line in the config text (CLI-STACK-AC07).

    Only that line changes: a missing `test` is added after the last key of
    the app's `[[apps]]` table; an existing one is replaced only with
    `replace`.

    Args:
        text: The config text.
        app: The app name.
        command: The test command.
        replace: Whether an existing `test` may be replaced.

    Returns:
        (new text, action `set`/`replaced`/`kept`, previous command or None).

    Raises:
        SpeconeError: When no `[[apps]]` table has that name, or the new text
            does not parse as TOML (exit 1, CLI-HARDENING-AC07).
    """
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    headers = _header_lines(lines)
    starts = [i for i in headers if _APPS_RE.match(lines[i])]
    for start in starts:
        end = next((i for i in headers if i > start), len(lines))
        names = [_NAME_RE.match(lines[i]) for i in range(start + 1, end)]
        if not any(m is not None and _toml_value(m.group(1)) == app for m in names):
            continue
        line = f"test = {json.dumps(command)}"
        found = next((i for i in range(start + 1, end) if _TEST_RE.match(lines[i])), None)
        if found is not None:
            previous = _toml_value(lines[found].split("=", 1)[1].strip())
            if not replace or lines[found] == line:
                return text, "kept" if not replace else "replaced", previous
            lines[found] = line
            return _checked(lines, newline, app, command), "replaced", previous
        # After the last key line, not after a comment (CLI-HARDENING-AC07).
        keys = [i for i in range(start, end) if lines[i].strip()]
        last = max(i for i in keys if not lines[i].lstrip().startswith("#"))
        lines.insert(last + 1, line)
        return _checked(lines, newline, app, command), "set", None
    known = []
    for start in starts:
        for i in range(start + 1, next((h for h in headers if h > start), len(lines))):
            match = _NAME_RE.match(lines[i])
            if match:
                known.append(str(_toml_value(match.group(1))))
    known_text = ", ".join(known) or "none"
    raise SpeconeError(f"unknown app: {app}; known apps: {known_text}")


def _header_lines(lines: list[str]) -> list[int]:
    """Lists the table header lines outside any open multi-line array (CLI-HARDENING-AC07)."""
    headers: list[int] = []
    depth = 0
    for index, line in enumerate(lines):
        if depth == 0 and _TABLE_RE.match(line):
            headers.append(index)
        else:
            depth = max(0, depth + _bracket_change(line))
    return headers


def _bracket_change(line: str) -> int:
    """Counts `[` minus `]` in a line, outside strings and comments."""
    change = 0
    quote = ""
    escaped = False
    for char in line:
        if quote:
            if escaped:
                escaped = False
            elif char == "\\" and quote == '"':
                escaped = True
            elif char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "#":
            break
        elif char in "[]":
            change += 1 if char == "[" else -1
    return change


def _checked(lines: list[str], newline: str, app: str, command: str) -> str:
    """Joins the config lines and checks the result (CLI-HARDENING-AC07).

    The text must still parse as TOML and give the app's `test` as `command`.

    Raises:
        SpeconeError: When it does not; nothing is written (exit 1).
    """
    text = newline.join(lines) + newline
    try:
        apps = tomllib.loads(text).get("apps")
    except tomllib.TOMLDecodeError as exc:
        raise SpeconeError(
            f"{CONFIG_PATH}: setting the test line would break the TOML ({exc}); add it by hand"
        ) from exc
    tests = [a.get("test") for a in apps or [] if isinstance(a, dict) and a.get("name") == app]
    if tests != [command]:
        raise SpeconeError(
            f"{CONFIG_PATH}: the test line for {app} did not land in its table; add it by hand"
        )
    return text


def _toml_value(raw: str) -> str | None:
    """Reads a TOML string value (`"x"` or `'x'`), ignoring a trailing comment."""
    try:
        value = tomllib.loads(f"v = {raw}").get("v")
    except tomllib.TOMLDecodeError:
        return None
    return value if isinstance(value, str) else None
