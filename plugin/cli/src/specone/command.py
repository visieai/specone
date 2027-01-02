"""Shared types for the CLI and its command modules (spec: CLI-CORE).

Command modules import from here instead of `specone.cli`, which imports the
command modules; that keeps the imports free of cycles.
"""

from __future__ import annotations

import argparse
import json
import pkgutil
import re
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Any, TypeAlias

Subparsers: TypeAlias = "argparse._SubParsersAction[argparse.ArgumentParser]"

_PACKAGE_DIR = Path(__file__).resolve().parent

# A command name as `add_command`'s second argument, the call split over lines or not.
_ADD_COMMAND = re.compile(r"""\badd_command\(\s*\w+\s*,\s*["']([^"'\s]+)["']""")


class SpeconeError(Exception):
    """An error reported to the user, with the process exit code to use."""

    def __init__(self, message: str, exit_code: int = 1) -> None:
        """Creates the error.

        Args:
            message: Human-readable explanation, shown to the user.
            exit_code: Process exit code to return.
        """
        super().__init__(message)
        self.exit_code = exit_code


class UsageError(SpeconeError):
    """A usage error: unknown command, invalid arguments or no project (exit 2)."""

    def __init__(self, message: str) -> None:
        """Creates the error with exit code 2.

        Args:
            message: Human-readable explanation, shown to the user.
        """
        super().__init__(message, exit_code=2)


@dataclass(frozen=True)
class Result:
    """The result of a command run.

    Attributes:
        schema: The payload schema name, `specone.<command>/<n>`.
        data: Payload fields other than `schema` and `ok`.
        exit_code: 0 on success, 1 when a check failed or a guard refused.
        text: The report for people, printed when `--json` is not set.
    """

    schema: str
    data: dict[str, Any]
    exit_code: int
    text: str

    def payload(self) -> dict[str, Any]:
        """Builds the JSON payload.

        Returns:
            `{"schema", "ok", **data}`, where `ok` is true exactly when the
            exit code is 0.
        """
        return {"schema": self.schema, "ok": self.exit_code == 0, **self.data}


def error_payload(message: str) -> dict[str, object]:
    """Builds the JSON body printed for an error when `--json` is set.

    Args:
        message: The error message.

    Returns:
        A dict matching the `specone.error/1` schema.
    """
    return {"schema": "specone.error/1", "ok": False, "error": message}


def compact_json(payload: dict[str, object]) -> str:
    """Writes a `--json` answer without indentation (LEAN-OUTPUT-AC01).

    Each top-level field, and each item of a top-level list, starts on its
    own line, so a large saved answer can still be paged and searched.

    Args:
        payload: The answer.

    Returns:
        The JSON text, without a newline at the end.
    """

    def dump(value: object) -> str:
        return json.dumps(value, separators=(",", ":"))

    fields = []
    for key, value in payload.items():
        text = dump(value)
        if isinstance(value, list) and value:
            text = "[\n" + ",\n".join(dump(item) for item in value) + "\n]"
        fields.append(f"{dump(key)}:{text}")
    return "{\n" + ",\n".join(fields) + "\n}"


def global_flags() -> argparse.ArgumentParser:
    """Builds the parent parser that holds the global flags.

    Both flags default to `argparse.SUPPRESS`, so a subparser never overwrites
    a value given before the subcommand name.

    Returns:
        A parser without help that defines `--json` and `--root`.
    """
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument(
        "--json",
        action="store_true",
        default=argparse.SUPPRESS,
        help="print machine-readable JSON",
    )
    parser.add_argument(
        "--root",
        metavar="PATH",
        default=argparse.SUPPRESS,
        help="project root (default: nearest folder with .specone/config.toml)",
    )
    return parser


def add_command(
    subparsers: Subparsers,
    name: str,
    help_text: str,
    *,
    needs_config: bool = True,
) -> argparse.ArgumentParser:
    """Adds a subcommand parser that accepts the global flags.

    Args:
        subparsers: The top-level subparsers object.
        name: The subcommand name.
        help_text: One-line help for the subcommand.
        needs_config: Whether the command needs `.specone/config.toml`.

    Returns:
        The new subcommand parser.
    """
    parser = subparsers.add_parser(
        name, parents=[global_flags()], help=help_text, description=help_text
    )
    parser.set_defaults(needs_config=needs_config)
    return parser


def command_module_names() -> list[str]:
    """Lists the short names of the modules command discovery looks at (D0028).

    No module is imported.

    Returns:
        The names in the `specone` package, in name order, without private
        modules and `cli`.
    """
    names = (info.name for info in pkgutil.iter_modules([str(_PACKAGE_DIR)]))
    return sorted(n for n in names if not n.startswith("_") and n != "cli")


def module_source(name: str) -> str:
    """Reads the source of one `specone` module, or of every file in a package.

    Args:
        name: The module's short name, for example `validate` or `stack`.

    Returns:
        The source text; empty when there is none.
    """
    package = _PACKAGE_DIR / name
    files = sorted(package.rglob("*.py")) if package.is_dir() else [_PACKAGE_DIR / f"{name}.py"]
    return "\n".join(f.read_text(encoding="utf-8") for f in files if f.is_file())


def registered_commands(name: str) -> set[str]:
    """Finds the command names one module adds with `add_command`, without importing it.

    Args:
        name: The module's short name.

    Returns:
        The command names in its source.
    """
    return set(_ADD_COMMAND.findall(module_source(name)))


def modules_calling(function: str) -> list[str]:
    """Lists the modules whose source calls or decorates with `function`.

    Args:
        function: A function name, for example `register_check`.

    Returns:
        The short module names, in name order.
    """
    pattern = re.compile(rf"(?:^\s*@{function}\b|\b{function}\()", re.MULTILINE)
    return [n for n in command_module_names() if pattern.search(module_source(n))]


def import_command_modules() -> list[ModuleType]:
    """Imports every command module in name order, as the full CLI does.

    Guards and checks added at import time then exist, in the same order as
    when every command is registered.

    Returns:
        The modules, in name order.
    """
    return [import_module(f"specone.{name}") for name in command_module_names()]
