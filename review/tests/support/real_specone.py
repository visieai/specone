"""The real specone CLI of this repo, for the contract tests (D0038).

The review code and the CLI live in one repo, so the contract tests always
run against the CLI next to them: the root launcher `specone`. `SPECONE_EXE`
still overrides it, to check another specone build.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
"""The repo root (this file is `review/tests/support/real_specone.py`)."""

SPECONE_EXE = os.environ.get("SPECONE_EXE") or str(REPO / "specone")
"""The specone launcher the contract tests run."""

SPECONE_ARGV: list[str] = (
    [sys.executable, SPECONE_EXE] if sys.platform == "win32" else [SPECONE_EXE]
)
"""The command that starts `SPECONE_EXE`: Windows cannot run the shell-and-Python
launcher itself, so it runs through Python there (CLI-WINDOWS-AC03)."""
