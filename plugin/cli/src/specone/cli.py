"""Command-line entry point (spec: CLI-CORE).

Holds the command registry, the global flags, the one output path for JSON
and text, and the exit codes: 0 success, 1 failed check, refusal or internal
error, 2 usage error.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Collection, Sequence
from importlib import import_module
from pathlib import Path
from typing import Any, NoReturn, cast

from specone import __version__, secrets
from specone.command import (
    Result,
    Subparsers,
    UsageError,
    command_module_names,
    global_flags,
    import_command_modules,
    registered_commands,
)
from specone.command import SpeconeError as SpeconeError
from specone.command import compact_json as compact_json
from specone.command import error_payload as error_payload
from specone.project import DEFAULT_CONFIG, Project, load_project


def _commands() -> tuple[Callable[[Subparsers], None], ...]:
    "."








    found: list[Callable[[Subparsers], None]] = []
    for module in import_command_modules():
        register = getattr(module, "register", None)
        if callable(register):
            found.append(register)
    return tuple(found)


def command_module(name: str) -> str | None:
    "."











    if not name:
        return None
    modules = command_module_names()
    if name in modules and name in registered_commands(name):
        return name
    return next((m for m in modules if name in registered_commands(m)), None)


def _only_command(argv: Sequence[str]) -> Callable[[Subparsers], None] | None:
    "."









    before_dash = _before_dash(argv)
    if "-h" in before_dash or "--help" in before_dash:
        return None
    index = 0
    while index < len(before_dash):
        arg = before_dash[index]
        if arg == "--root":
            index += 2
        elif arg == "--json" or arg.startswith("--root="):
            index += 1
        elif arg.startswith("-"):
            return None
        else:
            module = command_module(arg)
            if module is None:
                return None
            register = getattr(import_module(f"specone.{module}"), "register", None)
            return register if callable(register) else None
    return None




COMMANDS: tuple[Callable[[Subparsers], None], ...] | None = None




USER_COMMANDS = ("init", "status", "validate", "audit")

OWNER_COMMANDS = ("approve",)


class _Parser(argparse.ArgumentParser):
    "."





    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> NoReturn:
        "."







        if self.prog == "specone" and message.startswith("argument <command>: invalid choice:"):
            message += "; see `specone --help`"
        raise UsageError(message)


def help_groups(names: Collection[str]) -> tuple[list[str], list[str], list[str]]:
    "."







    user = [n for n in USER_COMMANDS if n in names]
    decide = [n for n in OWNER_COMMANDS if n in names]
    skills = sorted(n for n in names if n not in (*USER_COMMANDS, *OWNER_COMMANDS))
    return user, decide, skills


class _TopParser(_Parser):
    "."

    def format_help(self) -> str:
        "."




        formatter = self._get_formatter()
        formatter.add_usage(self.usage, self._actions, self._mutually_exclusive_groups)
        formatter.add_text(self.description)
        rows: dict[str, argparse.Action] = {}
        for action in self._actions:
            if isinstance(action, argparse._SubParsersAction):
                rows = {a.dest: a for a in action._get_subactions()}
        user, decide, skills = ([rows[n] for n in group] for group in help_groups(rows))

        groups = (("you use", user), ("you decide", decide), ("used by the skills", skills))
        for title, actions in groups:
            formatter.start_section(title)
            formatter.add_arguments(actions)
            formatter.end_section()
        formatter.start_section("options")
        formatter.add_arguments([a for a in self._actions if a.option_strings])
        formatter.end_section()
        formatter.add_text(self.epilog)
        return formatter.format_help()


def _build(
    only: Callable[[Subparsers], None] | None = None,
) -> tuple[argparse.ArgumentParser, Subparsers]:
    "."







    parser = _TopParser(
        prog="specone",
        description="Feature-spec driven development for AI coding agents.",
        epilog=(
            "getting started: run `/specone:spec <idea>` in Claude Code, `$specone-spec "
            "<idea>` in Codex, or the skill `specone-spec <idea>` in other AI tools (it sets "
            "specone up on first use); `specone next` shows the next step. You also decide "
            "on review findings: `specone findings waive` with a reason type, "
            "and on advisories with no fix: `specone audit waive` "
            "(`/specone:waive` in Claude Code)"
        ),
        parents=[global_flags()],
    )

    parser.add_argument(
        "--version", action="store_true", help="show program's version number and exit"
    )


    subparsers = cast(
        Subparsers,
        parser.add_subparsers(dest="command", metavar="<command>", parser_class=_Parser),
    )
    if COMMANDS is not None:
        registers = COMMANDS
    elif only is not None:
        registers = (only,)
    else:
        registers = _commands()
    for register in registers:
        register(subparsers)
    return parser, subparsers


def command_names() -> list[str]:
    "."




    return sorted(_build()[1].choices)


def _wants_json(argv: Sequence[str]) -> bool:
    "."







    return "--json" in _before_dash(argv)


def _before_dash(argv: Sequence[str]) -> list[str]:
    "."







    args = list(argv)
    return args[: args.index("--")] if "--" in args else args


def _report_error(message: str, want_json: bool) -> None:
    "."





    if want_json:
        print(compact_json(error_payload(message)))
    else:
        print(f"specone: error: {message}", file=sys.stderr)


FREE_TEXT_OPTIONS = ("note", "question", "reason", "summary", "title", "spec_finding")


FREE_TEXT_LIMIT = 10_000
TITLE_LIMIT = 200
_TEXT_BREAKS = frozenset("\t\n\r")


def _read_stdin(flag: str) -> str:
    "."










    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is None:
        return sys.stdin.read()
    try:
        return bytes(buffer.read()).decode("utf-8")
    except UnicodeDecodeError as err:
        raise UsageError(f"{flag}: not valid UTF-8") from err


def check_text(flag: str, value: str, *, title: bool = False) -> None:
    "."











    try:
        value.encode("utf-8")
    except UnicodeEncodeError as err:
        raise UsageError(f"{flag}: not valid UTF-8") from err
    for char in value.strip() if title else value:
        code = ord(char)
        if (code < 0x20 or code == 0x7F) and (title or char not in _TEXT_BREAKS):
            raise UsageError(f"{flag}: holds a control character (U+{code:04X})")
    size = len(value.strip()) if title else len(value)
    limit = TITLE_LIMIT if title else FREE_TEXT_LIMIT
    if size > limit:
        raise UsageError(f"{flag}: text is {size:,} characters; the limit is {limit:,}")


def read_free_text(args: argparse.Namespace) -> None:
    "."












    dashed = [name for name in FREE_TEXT_OPTIONS if getattr(args, name, None) == "-"]
    if len(dashed) > 1:
        flags = " and ".join(f"--{name.replace('_', '-')}" for name in dashed)
        raise UsageError(f"only one option can read stdin with `-`, not {flags}")
    if dashed:
        flag = f"--{dashed[0].replace('_', '-')}"
        text = _read_stdin(flag)
        if text.endswith("\r\n"):
            text = text[:-2]
        elif text.endswith("\n"):
            text = text[:-1]
        if not text:
            raise UsageError(f"{flag} -: stdin is empty")
        setattr(args, dashed[0], text)
    for name in FREE_TEXT_OPTIONS:
        value = getattr(args, name, None)
        if isinstance(value, str):
            check_text(f"--{name.replace('_', '-')}", value, title=name == "title")


def _continue_line(args: argparse.Namespace, result: Result) -> str:
    "."





    approve = args.command == "approve" and args.pr is None and not args.baseline
    waive = args.command == "findings" and args.findings_action == "waive"
    if not (approve or waive):
        return ""
    entries = result.data.get("results") or [result.data]
    ids = " ".join(str(entry["id"]) for entry in entries)
    return f'\nNext: tell your agent "continue {ids}"'


def main(argv: Sequence[str] | None = None) -> int:
    "."







    raw = list(sys.argv[1:] if argv is None else argv)
    if raw[:1] == ["help"]:
        raw = [*raw[1:], "--help"]
    if raw == ["guard"]:


        from specone.guard import hook_process

        return hook_process(sys.stdin, sys.stdout)
    if raw[:2] == ["guard", "--host"] and len(raw) == 3:

        from specone.guard import HOSTS, hook_process

        if raw[2] in HOSTS:
            return hook_process(sys.stdin, sys.stdout, raw[2])
    want_json = _wants_json(raw)
    try:
        parser = _build(None if COMMANDS is not None else _only_command(raw))[0]
        args = parser.parse_args(raw)
        want_json = bool(getattr(args, "json", False))
        if getattr(args, "version", False) and not want_json:
            print(f"specone {__version__}")
            return 0
        if getattr(args, "command", None) is None or getattr(args, "version", False):
            if want_json:
                names = _build()[1].choices
                commands = [n for group in help_groups(names) for n in group]
                version = Result(
                    "specone.version/1", {"version": __version__, "commands": commands}, 0, ""
                )
                print(compact_json(version.payload()))
                return 0
            parser.print_help()
            return 0
        read_free_text(args)
        try:
            project = load_project(getattr(args, "root", None), need_config=args.needs_config)
        except SpeconeError:
            if not getattr(args, "config_errors_ok", False):
                raise

            project = Project(root=Path.cwd(), config=dict(DEFAULT_CONFIG), has_config=False)

        with secrets.active(secrets.parse_rules(project.config, project.root)):
            result: Result = args.run(args, project)
    except SpeconeError as err:
        _report_error(str(err), want_json)
        return err.exit_code
    except Exception as err:
        _report_error(f"internal error: {type(err).__name__}: {err}", want_json)
        return 1
    output = compact_json(result.payload()) if want_json else result.text
    if not want_json and result.exit_code == 0:
        output += _continue_line(args, result)
    if not output:
        return result.exit_code
    try:
        print(output)
        sys.stdout.flush()
    except BrokenPipeError:


        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        os.close(devnull)
    return result.exit_code
