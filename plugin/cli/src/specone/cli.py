"""Command-line entry point (spec: CLI-CORE).

Holds the command registry, the global flags, the one output path for JSON
and text, and the exit codes: 0 success, 1 failed check, refusal or internal
error, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import pkgutil
import sys
from collections.abc import Callable, Sequence
from importlib import import_module
from typing import Any, NoReturn, cast

import specone
from specone import __version__
from specone.command import Result, Subparsers, UsageError, global_flags
from specone.command import SpeconeError as SpeconeError
from specone.command import error_payload as error_payload
from specone.project import load_project


def _commands() -> tuple[Callable[[Subparsers], None], ...]:
    """Finds every command module in the `specone` package.

    A module is a command when it defines a top-level `register(subparsers)`
    function. New commands therefore never edit a shared file, which lets
    separate steps be built in parallel (D0028).

    Returns:
        The register functions, in module-name order.
    """
    found: list[Callable[[Subparsers], None]] = []
    for info in sorted(pkgutil.iter_modules(specone.__path__), key=lambda m: m.name):
        if info.name.startswith("_") or info.name == "cli":
            continue
        module = import_module(f"specone.{info.name}")
        register = getattr(module, "register", None)
        if callable(register):
            found.append(register)
    return tuple(found)


# Filled on first use, so the guard hook (run before every tool call) does not
# import every command module (SECRET-GUARD-AC03). Tests may patch it.
COMMANDS: tuple[Callable[[Subparsers], None], ...] | None = None


# The commands a person runs; the rest are used by the skills (CLI-CORE-AC05).
USER_COMMANDS = ("init", "status", "next", "validate", "audit")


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


class _TopParser(_Parser):
    """The top-level parser: its help lists the commands in two groups (AC05)."""

    def format_help(self) -> str:
        """Formats the help with "you use" and "used by the skills" groups.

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
        user = [rows[n] for n in USER_COMMANDS if n in rows]
        skills = [a for n, a in sorted(rows.items()) if n not in USER_COMMANDS]
        for title, actions in (("you use", user), ("used by the skills", skills)):
            formatter.start_section(title)
            formatter.add_arguments(actions)
            formatter.end_section()
        formatter.start_section("options")
        formatter.add_arguments([a for a in self._actions if a.option_strings])
        formatter.end_section()
        formatter.add_text(self.epilog)
        return formatter.format_help()


def _build() -> tuple[argparse.ArgumentParser, Subparsers]:
    """Builds the parser and registers every command in `COMMANDS`.

    Returns:
        The top-level parser and its subparsers object.
    """
    parser = _TopParser(
        prog="specone",
        description="Feature-spec driven development for AI coding agents.",
        epilog=(
            "getting started: run `/specone:spec <idea>` in Claude Code, or the skill "
            "`specone-spec <idea>` in other AI tools (it sets specone up on first use); "
            "`specone next` shows the next step"
        ),
        parents=[global_flags()],
    )
    parser.add_argument("--version", action="version", version=f"specone {__version__}")
    # Subparsers are plain _Parser (not _TopParser), so their usage errors also
    # raise UsageError and their help lists their own positional arguments.
    subparsers = cast(
        Subparsers,
        parser.add_subparsers(dest="command", metavar="<command>", parser_class=_Parser),
    )
    for register in COMMANDS if COMMANDS is not None else _commands():
        register(subparsers)
    return parser, subparsers


def build_parser() -> argparse.ArgumentParser:
    """Builds the top-level argument parser.

    Returns:
        The parser with the global flags and every registered command.
    """
    return _build()[0]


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
    before_dash = list(argv)
    if "--" in before_dash:
        before_dash = before_dash[: before_dash.index("--")]
    return "--json" in before_dash


def _report_error(message: str, want_json: bool) -> None:
    """Prints an error as the `specone.error/1` payload or as text on stderr.

    Args:
        message: The error message.
        want_json: Whether `--json` was given.
    """
    if want_json:
        print(json.dumps(error_payload(message), indent=2))
    else:
        print(f"specone: error: {message}", file=sys.stderr)


FREE_TEXT_OPTIONS = ("note", "question", "reason", "summary", "title", "spec_finding")


def read_free_text(args: argparse.Namespace) -> None:
    """Reads a free-text option given as `-` from stdin (CLI-CORE-AC04).

    One trailing newline is removed; the text is used exactly as given.

    Args:
        args: The parsed arguments, changed in place.

    Raises:
        UsageError: When two options are `-`, or stdin is empty.
    """
    dashed = [name for name in FREE_TEXT_OPTIONS if getattr(args, name, None) == "-"]
    if not dashed:
        return
    if len(dashed) > 1:
        flags = " and ".join(f"--{name}" for name in dashed)
        raise UsageError(f"only one option can read stdin with `-`, not {flags}")
    text = sys.stdin.read()
    if text.endswith("\r\n"):
        text = text[:-2]
    elif text.endswith("\n"):
        text = text[:-1]
    if not text:
        raise UsageError(f"--{dashed[0]} -: stdin is empty")
    setattr(args, dashed[0], text)


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the CLI.

    Args:
        argv: Arguments without the program name. Defaults to `sys.argv[1:]`.

    Returns:
        The process exit code.
    """
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw == ["guard"]:
        # The PreToolUse hook (SECRET-GUARD-AC03): no project loading, so a broken
        # config can never become exit 2, which Claude Code reads as "block".
        from specone.guard import hook_main

        return hook_main(sys.stdin, sys.stdout)
    want_json = _wants_json(raw)
    try:
        parser = build_parser()
        args = parser.parse_args(raw)
        want_json = bool(getattr(args, "json", False))
        if getattr(args, "command", None) is None:
            if want_json:  # --json promises exactly one JSON document.
                raise UsageError("no command given")
            parser.print_help()
            return 0
        read_free_text(args)
        project = load_project(getattr(args, "root", None), need_config=args.needs_config)
        result: Result = args.run(args, project)
    except SpeconeError as err:
        _report_error(str(err), want_json)
        return err.exit_code
    except Exception as err:  # every crash becomes exit 1
        _report_error(f"internal error: {type(err).__name__}: {err}", want_json)
        return 1
    output = json.dumps(result.payload(), indent=2) if want_json else result.text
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
