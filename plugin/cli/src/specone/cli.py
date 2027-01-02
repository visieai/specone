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
    """Finds every command module in the `specone` package.

    A module is a command when it defines a top-level `register(subparsers)`
    function. New commands therefore never edit a shared file, which lets
    separate steps be built in parallel (D0028).

    Returns:
        The register functions, in module-name order.
    """
    found: list[Callable[[Subparsers], None]] = []
    for module in import_command_modules():
        register = getattr(module, "register", None)
        if callable(register):
            found.append(register)
    return tuple(found)


def command_module(name: str) -> str | None:
    """Finds the module that registers a command, without importing any command module.

    Discovery stays by module (D0028): the module named like the command is
    tried first, then every module's source is searched for its `add_command`.

    Args:
        name: The command name, for example `next`.

    Returns:
        The module's short name, for example `context`, or None when no
        module registers the command.
    """
    if not name:
        return None
    modules = command_module_names()
    if name in modules and name in registered_commands(name):
        return name
    return next((m for m in modules if name in registered_commands(m)), None)


def _only_command(argv: Sequence[str]) -> Callable[[Subparsers], None] | None:
    """Finds the one register function argv needs, so other commands stay unloaded.

    Args:
        argv: Arguments without the program name.

    Returns:
        The register function of the command argv names, or None when every
        command must be registered: help, no command, an unknown command or
        an option other than `--json` and `--root` before it.
    """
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


# Filled on first use, so the guard hook (run before every tool call) does not
# import every command module (SECRET-GUARD-AC03). Tests may patch it.
COMMANDS: tuple[Callable[[Subparsers], None], ...] | None = None


# The commands a person runs; the rest, `next` too, are used by the skills
# (CLI-CORE-AC05, FINISH-TOUCHES-AC03).
USER_COMMANDS = ("init", "status", "validate", "audit")
# COMMAND-CONSISTENCY-AC04: the owner's decision; findings stays with the skills.
OWNER_COMMANDS = ("approve",)


class _Parser(argparse.ArgumentParser):
    """An argument parser that raises `UsageError` instead of exiting.

    It takes no shortened options (`--forc` for `--force`), so the plugin hook
    sees every human-only flag by its full name (HUMAN-ONLY-AC03).
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> NoReturn:
        """Raises a usage error (exit 2) for a parse problem.

        Args:
            message: The argparse error message.

        Raises:
            UsageError: Always.
        """
        if self.prog == "specone" and message.startswith("argument <command>: invalid choice:"):
            message += "; see `specone --help`"
        raise UsageError(message)


def help_groups(names: Collection[str]) -> tuple[list[str], list[str], list[str]]:
    """Splits command names into the help groups, each in help order.

    Args:
        names: The registered command names.

    Returns:
        The "you use", "you decide" and "used by the skills" names.
    """
    user = [n for n in USER_COMMANDS if n in names]
    decide = [n for n in OWNER_COMMANDS if n in names]
    skills = sorted(n for n in names if n not in (*USER_COMMANDS, *OWNER_COMMANDS))
    return user, decide, skills


class _TopParser(_Parser):
    """The top-level parser: its help lists the commands in three groups."""

    def format_help(self) -> str:
        """Formats the help with "you use", "you decide" and "used by the skills" groups.

        Returns:
            The help text.
        """
        formatter = self._get_formatter()
        formatter.add_usage(self.usage, self._actions, self._mutually_exclusive_groups)
        formatter.add_text(self.description)
        rows: dict[str, argparse.Action] = {}
        for action in self._actions:
            if isinstance(action, argparse._SubParsersAction):
                rows = {a.dest: a for a in action._get_subactions()}
        user, decide, skills = ([rows[n] for n in group] for group in help_groups(rows))
        # COMMAND-CONSISTENCY-AC04: "you decide" holds the owner's approve.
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
    """Builds the parser: `COMMANDS` when set, else `only`, else every command module.

    Args:
        only: When given and `COMMANDS` is unset, the one register function to use.

    Returns:
        The top-level parser and its subparsers object.
    """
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
    # INPUT-ROBUST-AC07: a flag, so `main` can print it as text or as `specone.version/1`.
    parser.add_argument(
        "--version", action="store_true", help="show program's version number and exit"
    )
    # Subparsers are plain _Parser (not _TopParser), so their usage errors also
    # raise UsageError and their help lists their own positional arguments.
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
    """Lists the registered subcommand names.

    Returns:
        The names, sorted.
    """
    return sorted(_build()[1].choices)


def _wants_json(argv: Sequence[str]) -> bool:
    """Tells whether `--json` appears in argv before any `--`.

    Args:
        argv: Arguments without the program name.

    Returns:
        True when JSON output was asked for.
    """
    return "--json" in _before_dash(argv)


def _before_dash(argv: Sequence[str]) -> list[str]:
    """Returns the arguments before the first `--`, or all of them.

    Args:
        argv: Arguments without the program name.

    Returns:
        The arguments before `--`.
    """
    args = list(argv)
    return args[: args.index("--")] if "--" in args else args


def _report_error(message: str, want_json: bool) -> None:
    """Prints an error as the `specone.error/1` payload or as text on stderr.

    Args:
        message: The error message.
        want_json: Whether `--json` was given.
    """
    if want_json:
        print(compact_json(error_payload(message)))
    else:
        print(f"specone: error: {message}", file=sys.stderr)


FREE_TEXT_OPTIONS = ("note", "question", "reason", "summary", "title", "spec_finding")


FREE_TEXT_LIMIT = 10_000  # characters (STATE-SIZE-AC01)
TITLE_LIMIT = 200  # characters after trimming (STATE-SIZE-AC02)
_TEXT_BREAKS = frozenset("\t\n\r")  # allowed in free text, never in a title (AC03)


def _read_stdin(flag: str) -> str:
    """Reads stdin as strict UTF-8 (STATE-SIZE-AC03).

    Args:
        flag: The option reading stdin, for the error.

    Returns:
        The text.

    Raises:
        UsageError: When stdin is not valid UTF-8.
    """
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is None:
        return sys.stdin.read()
    try:
        return bytes(buffer.read()).decode("utf-8")
    except UnicodeDecodeError as err:
        raise UsageError(f"{flag}: not valid UTF-8") from err


def check_text(flag: str, value: str, *, title: bool = False) -> None:
    """Refuses free text or a title that is not valid, at the boundary (STATE-SIZE-AC01-AC03).

    Args:
        flag: The option, for example `--note`.
        value: The text, as stored (one trailing stdin newline removed).
        title: Whether the value is a title: tab, line feed and carriage
            return are refused too, and the limit is `TITLE_LIMIT`.

    Raises:
        UsageError: For text that is not valid UTF-8 (a lone surrogate from
            argv bytes), holds a control character, or is over its limit.
    """
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as err:
        raise UsageError(f"{flag}: not valid UTF-8") from err
    for char in value.strip() if title else value:  # a title is checked after trimming
        code = ord(char)
        if (code < 0x20 or code == 0x7F) and (title or char not in _TEXT_BREAKS):
            raise UsageError(f"{flag}: holds a control character (U+{code:04X})")
    size = len(value.strip()) if title else len(value)
    limit = TITLE_LIMIT if title else FREE_TEXT_LIMIT
    if size > limit:
        raise UsageError(f"{flag}: text is {size:,} characters; the limit is {limit:,}")


def read_free_text(args: argparse.Namespace) -> None:
    """Reads a free-text option given as `-` from stdin (CLI-CORE-AC04), then checks every one.

    One trailing newline is removed; the text is used exactly as given.
    Every free-text option and the title are then checked: UTF-8, no
    control character, within the limit (STATE-SIZE-AC01-AC03).

    Args:
        args: The parsed arguments, changed in place.

    Raises:
        UsageError: When two options are `-`, stdin is empty, or a value is
            refused by `check_text`.
    """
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
    """The `Next:` line after a successful top-level approve or waive (GUARD-HINT-AC04).

    A `!` command starts no agent turn, so the owner must message the agent.
    Only here, never in `Result.text`, which `specone owner` reuses with its
    own single `Next:` line (OWNER-NEXT-AC02). `--pr` and `--baseline` add none.
    """
    approve = args.command == "approve" and args.pr is None and not args.baseline
    waive = args.command == "findings" and args.findings_action == "waive"
    if not (approve or waive):
        return ""
    entries = result.data.get("results") or [result.data]
    ids = " ".join(str(entry["id"]) for entry in entries)
    return f'\nNext: tell your agent "continue {ids}"'


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the CLI.

    Args:
        argv: Arguments without the program name. Defaults to `sys.argv[1:]`.

    Returns:
        The process exit code.
    """
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw[:1] == ["help"]:  # E2E-FIXES-AC08: `help [cmd]` is `[cmd] --help`, not a command
        raw = [*raw[1:], "--help"]
    if raw == ["guard"]:
        # The PreToolUse hook (SECRET-GUARD-AC03): no project loading, so a broken
        # config can never become exit 2, which Claude Code reads as "block".
        from specone.guard import hook_process

        return hook_process(sys.stdin, sys.stdout)
    if raw[:2] == ["guard", "--host"] and len(raw) == 3:
        # OWNER-INPUT-AC06: the same hook path for Codex, Copilot CLI and Gemini CLI.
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
            if want_json:  # INPUT-ROBUST-AC07: one `specone.version/1` document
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
            # JSON-CONTRACT-AC04: the command reports the config error itself.
            project = Project(root=Path.cwd(), config=dict(DEFAULT_CONFIG), has_config=False)
        # SECRET-LIST-AC04: every check in this command applies `[secrets] files`.
        with secrets.active(secrets.parse_rules(project.config, project.root)):
            result: Result = args.run(args, project)
    except SpeconeError as err:
        _report_error(str(err), want_json)
        return err.exit_code
    except Exception as err:  # every crash becomes exit 1
        _report_error(f"internal error: {type(err).__name__}: {err}", want_json)
        return 1
    output = compact_json(result.payload()) if want_json else result.text
    if not want_json and result.exit_code == 0:
        output += _continue_line(args, result)
    if not output:  # JSON-CONTRACT-AC04: nothing to say prints nothing, not a bare newline
        return result.exit_code
    try:
        print(output)
        sys.stdout.flush()
    except BrokenPipeError:
        # The reader went away (for example `| head`): exit quietly, and stop
        # Python from failing again when it flushes stdout at exit.
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        os.close(devnull)
    return result.exit_code
