"""Fake commands patched into `specone.cli.COMMANDS` by the CLI-CORE and CLI-PROJECT tests.

`fake` does not need the config; `fake-config` does. Both report the project
they were given, so tests can see which root `main` used (CLI-PROJECT-AC01,
CLI-PROJECT-AC02) and drive every exit path (CLI-CORE-AC02, CLI-CORE-AC03).
"""

from __future__ import annotations

import argparse
from typing import Any

from specone.command import Result, SpeconeError, Subparsers, add_command
from specone.project import Project

OUTCOMES = ("ok", "warn", "fail", "refuse", "error", "usage", "crash")

FAKE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "schema": {"const": "specone.fake/1"},
        "ok": {"type": "boolean"},
        "root": {"type": "string"},
        "has_config": {"type": "boolean"},
        "words": {"type": "array", "items": {"type": "string"}},
        "problems": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["schema", "ok", "root", "has_config", "words", "problems"],
    "additionalProperties": False,
}


def register(subparsers: Subparsers) -> None:
    """Registers `fake` (no config needed) and `fake-config` (config needed).

    Args:
        subparsers: The top-level subparsers object.
    """
    for name, needs_config in (("fake", False), ("fake-config", True)):
        parser = add_command(subparsers, name, f"test command {name}", needs_config=needs_config)
        parser.add_argument("--outcome", choices=OUTCOMES, default="ok")
        parser.add_argument("words", nargs="*")
        parser.set_defaults(run=run)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs the fake command.

    Args:
        args: Parsed arguments.
        project: The project chosen by `main`.

    Returns:
        A `specone.fake/1` result whose exit code follows `--outcome`.

    Raises:
        SpeconeError: For `--outcome error` and `--outcome usage`.
        RuntimeError: For `--outcome crash`.
    """
    outcome: str = args.outcome
    if outcome == "error":
        raise SpeconeError("cannot produce a result")
    if outcome == "usage":
        raise SpeconeError("bad usage from command", exit_code=2)
    if outcome == "crash":
        raise RuntimeError("boom")
    problems: list[str] = []
    if outcome == "fail":
        problems = ["check failed: something is wrong"]
    elif outcome == "refuse":
        problems = ["guard refused: not allowed"]
    data: dict[str, Any] = {
        "root": str(project.root),
        "has_config": project.has_config,
        "words": list(args.words),
        "problems": problems,
    }
    exit_code = 1 if problems else 0
    text = f"fake: {outcome} at {project.root}"
    if outcome == "warn":
        text += "\nwarning: something to look at"
    return Result(schema="specone.fake/1", data=data, exit_code=exit_code, text=text)
