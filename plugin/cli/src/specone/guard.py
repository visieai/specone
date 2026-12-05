"""`specone guard`: the plugin's PreToolUse hook (spec: SECRET-GUARD).

Claude Code sends each tool call's JSON on stdin. A call that names a
secret file (the CLI's own list, `secrets.DENYLIST`) gets a `deny` decision
with a reason Claude sees (AC01, AC02). Everything else, and any input this
module does not understand, is let through without output (AC03): a hook
that crashed or exited 2 would block the user's session.

`cli.main` runs this before the normal project loading, so a broken
`.specone/config.toml` can never turn into exit 2 ("block").
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import sys
from collections.abc import Iterable
from typing import IO, Any

from specone.command import Result, Subparsers, add_command
from specone.secrets import DENYLIST, is_secret

# Tool name -> the tool_input keys that hold a path, a glob or a file pattern.
PATH_KEYS: dict[str, tuple[str, ...]] = {
    "Read": ("file_path",),
    "Edit": ("file_path",),
    "Write": ("file_path",),
    "MultiEdit": ("file_path",),
    "NotebookEdit": ("notebook_path",),
    "Grep": ("path", "glob"),
    "Glob": ("pattern", "path"),
}
GLOB_TAIL = "*?"
GLOB_CHARS = "*?["
# One sample name per secret pattern, and names that are never secret: a glob
# that matches a secret sample but no ordinary name is refused (`.e?v`), while
# `*` or `.*` stay allowed because they also match ordinary files.
SECRET_SAMPLES = tuple(pattern.replace("*", "x") for pattern in DENYLIST)
ORDINARY_SAMPLES = ("readme.md", "main.py", "notes.txt", "src", ".gitignore")
SHELL_SPLIT = re.compile(r"[;&|<>()]+")


def secret_name(value: str) -> str | None:
    """Returns the secret file name a path, glob or shell word names, or None.

    The last path part is checked against the secret list as it is, and with
    trailing glob characters removed (`.env*` names `.env`).
    """
    word = value.strip().strip("'\"")
    for piece in (word, *word.split("=")[1:]):  # `X=.env` names `.env`
        name = piece.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        if not name:
            continue
        for candidate in (name, name.rstrip(GLOB_TAIL)):
            if candidate and is_secret(candidate):
                return name
        if any(char in name for char in GLOB_CHARS):
            glob = name.lower()
            hit = next((s for s in SECRET_SAMPLES if fnmatch.fnmatchcase(s, glob)), None)
            if hit and not any(fnmatch.fnmatchcase(s, glob) for s in ORDINARY_SAMPLES):
                return name
    return None


def shell_words(command: str) -> list[str]:
    """Splits a shell command into words, redirect targets included."""
    spaced = SHELL_SPLIT.sub(lambda m: f" {m.group(0)} ", command)
    try:
        words = shlex.split(spaced, posix=True)
    except ValueError:  # unbalanced quotes: a plain split is good enough here
        words = spaced.split()
    return [w for w in words if w and not SHELL_SPLIT.fullmatch(w)]


def named_secret(tool: str, tool_input: dict[str, Any], cwd: str = "") -> str | None:
    """Returns the secret file a tool call names, or None (AC01, AC02).

    A file tool's path is also checked after following links, so a link with
    a harmless name that points at a secret file is refused too.
    """
    values: Iterable[Any]
    if tool == "Bash":
        command = tool_input.get("command")
        values = shell_words(command) if isinstance(command, str) else ()
    else:
        paths = [tool_input.get(key) for key in PATH_KEYS.get(tool, ())]
        real = [
            os.path.realpath(os.path.join(cwd, p))
            for p in paths
            if isinstance(p, str) and p and not any(c in p for c in GLOB_CHARS)
        ]
        values = [*paths, *real]
    for value in values:
        if isinstance(value, str):
            found = secret_name(value)
            if found:
                return found
    return None


def decision(name: str) -> dict[str, Any]:
    """The PreToolUse `deny` output for a secret file."""
    reason = (
        f"specone blocks secret files: {name} matches the secret list (.env, keys, "
        "credentials). It is never read or changed by an agent; ask the user to "
        "handle it themselves, or do it yourself without the agent."
    )
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def hook_main(stdin: IO[str], stdout: IO[str]) -> int:
    """Reads one hook payload and prints a decision when the call is refused.

    Args:
        stdin: The hook's input.
        stdout: Where the decision goes.

    Returns:
        Always 0 (AC03): a refusal is the JSON decision, never an exit code.
    """
    try:
        payload = json.loads(stdin.read() or "null")
        if not isinstance(payload, dict):
            return 0
        tool, tool_input = payload.get("tool_name"), payload.get("tool_input")
        if not isinstance(tool, str) or not isinstance(tool_input, dict):
            return 0
        cwd = payload.get("cwd")
        found = named_secret(tool, tool_input, cwd if isinstance(cwd, str) else "")
        if found:
            stdout.write(json.dumps(decision(found)) + "\n")
    except Exception:  # a hook must never break the session (AC03)
        return 0
    return 0


def run(args: Any, project: Any) -> Result:
    """`specone guard` through the normal command path (not used by the hook)."""
    del args, project
    hook_main(sys.stdin, sys.stdout)
    return Result("specone.guard/1", {}, 0, "")


def register(subparsers: Subparsers) -> None:
    """Adds `specone guard` (reads a Claude Code PreToolUse payload on stdin)."""
    parser = add_command(
        subparsers,
        "guard",
        "PreToolUse hook: refuse tool calls on secret files (reads hook JSON on stdin)",
        needs_config=False,
    )
    parser.set_defaults(run=run)
