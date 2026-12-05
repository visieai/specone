"""A fake `Runner` for `SpeconeCli` that returns canned `specone ... --json` payloads.

Payloads are keyed by the specone command name (`validate`, `trace`, `map`,
`state`, `stack`). A command with no payload answers like an specone that does
not know it (schema `specone.error/1`, "invalid choice"), which is how
`SpeconeCli.map` learns that `specone map` is missing. The payload shapes in
`greet_payloads` were captured from the real specone CLI on a temp project.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from specone_review.specone_cli import Completed
from tests.support.ac import ac_id

COMMANDS = ("validate", "trace", "map", "state", "stack")


class FakeSpeconeRunner:
    """Answers specone commands from canned payloads and records each call.

    Attributes:
        calls: The argv of every call, in order.
    """

    def __init__(self, payloads: Mapping[str, Mapping[str, Any]]) -> None:
        """Creates the runner.

        Args:
            payloads: Command name to the JSON payload it prints.
        """
        self._payloads = dict(payloads)
        self.calls: list[list[str]] = []

    def __call__(self, argv: Sequence[str], *, cwd: Path, timeout: float) -> Completed:
        """Returns the canned payload for the command found in `argv`."""
        self.calls.append(list(argv))
        command = next((arg for arg in argv if arg in COMMANDS), None)
        payload = self._payloads.get(command or "")
        if payload is None:
            error = {
                "schema": "specone.error/1",
                "ok": False,
                "error": f"argument <command>: invalid choice: {command!r}",
            }
            return Completed(returncode=2, stdout=json.dumps(error), stderr="")
        code = 0 if payload.get("ok", True) else 1
        return Completed(returncode=code, stdout=json.dumps(payload), stderr="")


def greet_payloads(*, tested: bool) -> dict[str, dict[str, Any]]:
    """Payloads for a project with spec GREET (one AC) and `src/greet.py`.

    Args:
        tested: Whether `specone trace` reports a test for the GREET AC.

    Returns:
        Command name to payload.
    """
    spec_file = "specs/features/greet/spec.md"
    tests = [{"file": "tests/test_greet.py", "line": 2}] if tested else []
    return {
        "validate": {
            "schema": "specone.validate/1",
            "ok": True,
            "issues": [],
            "counts": {"errors": 0, "warnings": 0, "specs": 1},
        },
        "trace": {
            "schema": "specone.trace/1",
            "ok": True,
            "specs": [
                {
                    "id": "GREET",
                    "file": spec_file,
                    "tested": 1 if tested else 0,
                    "total": 1,
                    "acs": [{"id": ac_id("GREET", 1), "title": "Greets by name", "tests": tests}],
                }
            ],
            "skipped": [],
            "counts": {"tested": 1 if tested else 0, "total": 1},
        },
        "map": {
            "schema": "specone.map/1",
            "ok": True,
            "files": [{"file": "src/greet.py", "specs": ["GREET"]}],
            "specs": [
                {
                    "id": "GREET",
                    "file": spec_file,
                    "acs": [{"id": ac_id("GREET", 1), "title": "Greets by name"}],
                }
            ],
            "unmapped": [],
        },
        "state": {
            "schema": "specone.state/1",
            "ok": True,
            "id": "GREET",
            "state": "draft",
            "lane": "full",
            "approval": None,
            "blocked_from": None,
            "question": None,
            "runs": [],
            "history": [],
        },
        "stack": {"schema": "specone.stack/1", "ok": True, "stacks": []},
    }


Handler = Callable[[Sequence[str]], Mapping[str, Any] | None]
"""Builds a payload from a command's arguments; None means specone reports an error."""


class TreeSpeconeRunner:
    """Answers specone commands per tree (the `--root` folder name) and records calls.

    `trees` maps a tree name (the last part of `--root`, such as `base` or
    `head`) to command payloads; the key `*` answers for any other tree. A
    payload is a mapping, or a `Handler` called with the command's arguments
    (the words between the command name and `--json`). A command a tree has
    no entry for answers like an specone that does not know it ("invalid
    choice", exit 2); a handler that returns None answers with an
    `specone.error/1` payload and exit 1, as specone does for an unknown spec ID.

    Attributes:
        calls: (tree name, command, arguments) of every call, in order.
    """

    def __init__(self, trees: Mapping[str, Mapping[str, Mapping[str, Any] | Handler]]) -> None:
        """Creates the runner.

        Args:
            trees: Tree name to command name to payload or handler.
        """
        self._trees = {name: dict(commands) for name, commands in trees.items()}
        self.calls: list[tuple[str, str, tuple[str, ...]]] = []

    def __call__(self, argv: Sequence[str], *, cwd: Path, timeout: float) -> Completed:
        """Returns the payload for the tree and command found in `argv`."""
        words = list(argv)
        tree = Path(words[words.index("--root") + 1]).name
        at = next(i for i, word in enumerate(words) if word in COMMANDS)
        command = words[at]
        args = tuple(word for word in words[at + 1 :] if word != "--json")
        self.calls.append((tree, command, args))
        commands = self._trees.get(tree, self._trees.get("*", {}))
        answer = commands.get(command)
        if answer is None:
            error = {
                "schema": "specone.error/1",
                "ok": False,
                "error": f"argument <command>: invalid choice: {command!r}",
            }
            return Completed(returncode=2, stdout=json.dumps(error), stderr="")
        payload = answer(args) if callable(answer) else answer
        if payload is None:
            error = {"schema": "specone.error/1", "ok": False, "error": f"unknown spec: {args}"}
            return Completed(returncode=1, stdout=json.dumps(error), stderr="")
        code = 0 if payload.get("ok", True) else 1
        return Completed(returncode=code, stdout=json.dumps(payload), stderr="")

    def commands_on(self, tree: str) -> list[str]:
        """Returns the commands run on one tree, in order."""
        return [command for name, command, _args in self.calls if name == tree]
