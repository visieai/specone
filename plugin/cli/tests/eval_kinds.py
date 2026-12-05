"""The eval runner's one list of check kinds, for the skill tests (QA-MASS-AC04).

The skill tests check that every scenario uses only kinds the runner
implements; they read `SUPPORTED_KINDS` from `evals/agent/runner.py` instead
of keeping their own copy.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[3] / "evals" / "agent" / "runner.py"


def runner_kinds() -> frozenset[str]:
    """Returns the runner's `SUPPORTED_KINDS`.

    Returns:
        The check kinds `evaluate` implements.
    """
    name = "specone_eval_runner_kinds"
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(name, RUNNER)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    kinds: frozenset[str] = module.SUPPORTED_KINDS
    return kinds
