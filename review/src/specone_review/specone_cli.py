"""specone as a subprocess: `specone --root <tree> <command> ... --json`.

specone-review never imports specone (specone D0011); it reads only the documented
JSON contracts and checks each payload's `schema`.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from specone_review.errors import ReviewError

SPEC_ID_RE = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*(?:\.\d+)?")
"""specone's spec ID format (`fullmatch`); an ID from a pull request that does not
match never reaches a specone argv, where it could read as an option."""

TIMEOUT_S = 120.0
UNKNOWN_SPEC = "unknown spec"
"""How specone's `specone.error/1` starts for a spec ID it does not know in a tree."""
# Variables passed to child programs; nothing secret (ARCHITECTURE principle 1).
ENV_ALLOWLIST = ("PATH", "HOME", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "LANG", "LC_ALL")
ENV_CONSTANTS = {"PYTHONDONTWRITEBYTECODE": "1"}
"""Set for every child: a Python-based specone writes no `__pycache__` (FORK-SECURITY-AC05)."""
WINDOWS = os.name == "nt"


class SpeconeStateError(ReviewError):
    """`specone state get` failed for a known spec, so its approvals are unknown."""


@dataclass(frozen=True)
class Completed:
    """The result of one program run."""

    returncode: int
    stdout: str
    stderr: str


class Runner(Protocol):
    """Runs a program (an argument list, never a shell string)."""

    def __call__(self, argv: Sequence[str], *, cwd: Path, timeout: float) -> Completed:
        """Runs `argv` in `cwd` and returns its exit code and output."""


class BytesRunner(Protocol):
    """Runs a program with bytes on stdin and returns its exit code and stdout bytes."""

    def __call__(
        self, argv: Sequence[str], *, cwd: Path, timeout: float, stdin: bytes
    ) -> tuple[int, bytes]:
        """Runs `argv` in `cwd` with `stdin` and returns (exit code, stdout)."""


def child_env() -> dict[str, str]:
    """Returns the environment of every program the tool starts.

    Only `ENV_ALLOWLIST` is passed (Windows needs `SYSTEMROOT` and the temp
    directories); the API key, the GitHub token and every other
    `SPECONE_REVIEW_*` variable never reach specone or git. `PATH` keeps only
    absolute entries: an empty, `.` or relative entry means a folder of the
    current directory, which is the pull request's checkout or tree, so a
    `git` or `specone` file in the pull request could run (FORK-SECURITY-AC05).
    `ENV_CONSTANTS` are added.
    """
    env = {key: os.environ[key] for key in ENV_ALLOWLIST if key in os.environ}
    if "PATH" in env:
        entries = env["PATH"].split(os.pathsep)
        env["PATH"] = os.pathsep.join(e for e in entries if os.path.isabs(e))
    return {**env, **ENV_CONSTANTS}


def resolve_exe(name: str, *, path: str, cwd: Path, windows: bool) -> str:
    """Returns the program to start for `name` (FORK-SECURITY-AC05).

    On POSIX, a filtered `PATH` (`child_env`) is enough and `name` is kept.
    On Windows, `CreateProcess` searches the current directory first, so the
    program is looked up on `path` here and started by its absolute path,
    and a result inside `cwd` (the pull request's files) is refused.

    Args:
        name: The program, such as `git`, or an absolute path.
        path: The `PATH` the child gets (absolute entries only).
        cwd: The child's working directory.
        windows: Whether the runner is Windows; tests pass True on any OS.

    Returns:
        `name` on POSIX; the absolute path of the program on Windows.

    Raises:
        ReviewError: On Windows, the program is missing from `path` or lies
            inside `cwd`.
    """
    if not windows:
        return name
    suffixes = [""]
    if not Path(name).suffix:
        suffixes += os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").lower().split(";")
    folders = (
        [Path(name).parent]
        if Path(name).is_absolute()
        else [Path(entry) for entry in path.split(os.pathsep) if os.path.isabs(entry)]
    )
    base = Path(name).name
    root = cwd.resolve()
    for folder in folders:
        for suffix in suffixes:
            candidate = folder / f"{base}{suffix}"
            if candidate.is_file():
                if candidate.resolve().is_relative_to(root):
                    raise ReviewError(f"{base}: refusing a program inside the working directory")
                return str(candidate)
    raise ReviewError(f"{base}: program not found on PATH")


def _argv(argv: Sequence[str], cwd: Path, env: dict[str, str]) -> list[str]:
    """Returns `argv` with the program resolved for this OS (`resolve_exe`)."""
    exe = resolve_exe(argv[0], path=env.get("PATH", ""), cwd=cwd, windows=WINDOWS)
    return [exe, *argv[1:]]


def _run_error(argv: Sequence[str], timeout: float, err: Exception) -> ReviewError:
    """One log line for a child that could not run; never its arguments (AC06)."""
    name = Path(argv[0]).name if argv else "program"
    if isinstance(err, subprocess.TimeoutExpired):
        return ReviewError(f"{name} did not finish within {timeout:g} s")
    return ReviewError(f"{name} could not start: {type(err).__name__}")


def subprocess_runner(argv: Sequence[str], *, cwd: Path, timeout: float) -> Completed:
    """Runs a program with only `child_env()` in its environment (no API key)."""
    env = child_env()
    try:
        done = subprocess.run(  # noqa: S603 - argument list from this package
            _argv(argv, cwd, env),
            cwd=cwd,
            timeout=timeout,
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise _run_error(argv, timeout, err) from None
    return Completed(done.returncode, done.stdout, done.stderr)


def subprocess_bytes_runner(
    argv: Sequence[str], *, cwd: Path, timeout: float, stdin: bytes
) -> tuple[int, bytes]:
    """Runs a program with bytes on stdin and only `child_env()` in its environment."""
    env = child_env()
    try:
        done = subprocess.run(  # noqa: S603 - argument list from this package
            _argv(argv, cwd, env),
            cwd=cwd,
            timeout=timeout,
            input=stdin,
            capture_output=True,
            check=False,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise _run_error(argv, timeout, err) from None
    return done.returncode, done.stdout


class SpeconeCli:
    """Runs specone commands and returns their JSON payloads."""

    def __init__(self, exe: Sequence[str], runner: Runner = subprocess_runner) -> None:
        """Creates the client.

        Args:
            exe: The specone launcher, such as `["specone"]`.
            runner: Runs the program; tests pass a fake.
        """
        self._exe = list(exe)
        self._runner = runner

    def _call(self, root: Path, command: str, *args: str) -> dict[str, Any]:
        argv = [*self._exe, "--root", str(root), command, *args, "--json"]
        done = self._runner(argv, cwd=root, timeout=TIMEOUT_S)
        try:
            payload = json.loads(done.stdout)
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            raise ReviewError(f"specone {command}: unexpected output (exit {done.returncode})")
        return payload

    def _expect(self, command: str, payload: dict[str, Any]) -> dict[str, Any]:
        if payload.get("schema") == "specone.error/1":
            raise ReviewError(f"specone {command}: {str(payload.get('error'))[:200]}")
        if payload.get("schema") != f"specone.{command}/1":
            raise ReviewError(f"specone {command}: unexpected output")
        return payload

    def trace(self, root: Path) -> dict[str, Any]:
        """Returns `specone trace --json` (schema `specone.trace/1`) for a tree."""
        return self._expect("trace", self._call(root, "trace"))

    def map(self, root: Path, files: Sequence[str]) -> dict[str, Any] | None:
        """Returns `specone map --json` for changed files, or None when specone has no `map`."""
        # A leading `./` keeps a file named like an option from being read as one.
        args = [f"./{f}" if f.startswith("-") else f for f in files]
        payload = self._call(root, "map", *args)
        if payload.get("schema") == "specone.error/1" and "invalid choice" in str(
            payload.get("error")
        ):
            return None
        return self._expect("map", payload)

    def validate(self, root: Path, ids: Sequence[str] = ()) -> dict[str, Any]:
        """Returns `specone validate --json` (schema `specone.validate/1`) for a tree.

        specone exits 1 when it finds errors; the payload is returned either way.

        Args:
            root: The tree.
            ids: Spec IDs to check; all specs when empty.

        Returns:
            The payload.

        Raises:
            ReviewError: An ID is not in specone's spec ID format.
        """
        bad = [i for i in ids if not SPEC_ID_RE.fullmatch(i)]
        if bad:
            raise ReviewError(f"specone validate: not a spec ID: {bad[0]!r}")
        return self._expect("validate", self._call(root, "validate", *ids))

    def stack(self, root: Path) -> dict[str, Any]:
        """Returns `specone stack detect --json` (schema `specone.stack/1`) for a tree."""
        return self._expect("stack", self._call(root, "stack", "detect"))

    def state(self, root: Path, spec_id: str) -> dict[str, Any] | None:
        """Returns `specone state get <id> --json` (schema `specone.state/1`) for a tree.

        Args:
            root: The tree.
            spec_id: The spec ID.

        Returns:
            The payload, or None when specone does not know the spec in that
            tree ("unknown spec"). An ID that is not in specone's format is
            never passed on (it comes from the pull request and could read
            as an option): None.

        Raises:
            SpeconeStateError: specone answered with another error, such as a
                state file it cannot read; the approvals are unknown.
        """
        if not SPEC_ID_RE.fullmatch(spec_id):
            return None
        payload = self._call(root, "state", "get", spec_id)
        if payload.get("schema") == "specone.error/1":
            error = str(payload.get("error") or "")
            if error.startswith(UNKNOWN_SPEC):
                return None
            raise SpeconeStateError(error or "specone state get failed")
        return self._expect("state", payload)
