"""The CLI's AC hash, for cross-checks only (the Action never imports the CLI).

`specone.approve.ac_hashes` of this repo's CLI, loaded from `plugin/cli/src`
for the test process: the Action's `specdoc` mirrors its rule
(REVIEW-HARDEN-AC01), so tests compare the two on the same texts.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

CLI_SRC = Path(__file__).resolve().parents[3] / "plugin" / "cli" / "src"


def cli_ac_hashes(text: str, version: int = 2) -> dict[str, str]:
    """Returns the CLI's AC ID to hash of a `spec.md` text, with the given hash version."""
    if str(CLI_SRC) not in sys.path:
        sys.path.append(str(CLI_SRC))
    approve = importlib.import_module("specone.approve")
    spec = importlib.import_module("specone.spec")
    root = Path("/project")
    hashes = approve.ac_hashes(spec.parse_spec(text, root / "spec.md", root), version)
    return {str(k): str(v) for k, v in hashes.items()}
