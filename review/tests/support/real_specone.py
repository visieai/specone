"""The real specone CLI of this repo, for the contract tests (D0038).

The review code and the CLI live in one repo, so the contract tests always
run against the CLI next to them: the root launcher `specone`. `SPECONE_EXE`
still overrides it, to check another specone build.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
"""The repo root (this file is `review/tests/support/real_specone.py`)."""

SPECONE_EXE = os.environ.get("SPECONE_EXE") or str(REPO / "specone")
"""The specone launcher the contract tests run."""
