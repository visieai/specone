"""Shared test helpers: run the CLI in-process and build temporary projects.

Used by the tests of CLI-CORE-AC02, CLI-CORE-AC03 and the later command specs.
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
from collections.abc import Mapping, Sequence
from pathlib import Path

from specone.cli import main

CONFIG_FILE = ".specone/config.toml"
FIXTURES = Path(__file__).resolve().parents[3] / "evals" / "mass" / "fixtures"


def _exit_code(code: object) -> int:
    """Turns a `SystemExit.code` value into a process exit code.

    Args:
        code: The `code` attribute of a `SystemExit`.

    Returns:
        0 for `None`, the number for an int, and 1 for anything else (a message).
    """
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    return 1


def run_cli(argv: Sequence[str]) -> tuple[int, str, str]:
    """Runs `specone.cli.main` in-process and captures its output.

    Args:
        argv: Arguments without the program name.

    Returns:
        The exit code, the text written to stdout and the text written to stderr.
        A `SystemExit` raised by argparse (for example `--version`) is caught.
    """
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as exc:
            code = _exit_code(exc.code)
    return code, out.getvalue(), err.getvalue()


def make_project(tmp: Path, files: Mapping[str, str | bytes]) -> Path:
    """Writes a project into a temporary folder.

    Args:
        tmp: The folder to use as the project root.
        files: POSIX paths relative to `tmp` mapped to their content. A
            `.specone/config.toml` with default content is written unless this
            mapping contains one.

    Returns:
        The project root (`tmp`).
    """
    all_files: dict[str, str | bytes] = dict(files)
    all_files.setdefault(CONFIG_FILE, "")
    for rel, content in all_files.items():
        path = tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return tmp


def copy_fixture(name: str, tmp: Path) -> Path:
    """Copies a fixture into `tmp/<name>` without its expected.json.

    The fixture's `never_open` files are not stored in the repository (a
    secret scanner would block the push); each is written here with the fake
    `secret_marker` as its only line.

    Args:
        name: The fixture folder name.
        tmp: The temporary parent folder.

    Returns:
        The copied project root.
    """
    dest = tmp / name
    shutil.copytree(FIXTURES / name, dest, ignore=shutil.ignore_patterns("expected.json"))
    expected = json.loads((FIXTURES / name / "expected.json").read_text(encoding="utf-8"))
    marker = expected.get("secret_marker", "FAKE-NOT-A-SECRET")
    for rel in expected.get("never_open", []):
        path = dest / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{marker}\n", encoding="utf-8")
    return dest
