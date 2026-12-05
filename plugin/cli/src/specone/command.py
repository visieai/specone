"""Shared types for the CLI and its command modules (spec: CLI-CORE).

Command modules import from here instead of `specone.cli`, which imports the
command modules; that keeps the imports free of cycles.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Any, TypeAlias

Subparsers: TypeAlias = "argparse._SubParsersAction[argparse.ArgumentParser]"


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
