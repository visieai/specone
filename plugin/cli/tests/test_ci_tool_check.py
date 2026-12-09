"""TOOL-CHECK-ALL-AC02: CI runs the tool check in the Linux `mass` job.

Reads `.github/workflows/ci.yml` as text (no YAML library) and finds the
`mass` job's block by indentation.
"""

from __future__ import annotations

import re
from pathlib import Path
from unittest import TestCase

REPO = Path(__file__).resolve().parents[3]
CI = REPO / ".github" / "workflows" / "ci.yml"


def job_block(text: str, job: str) -> list[str]:
    """Returns the lines of a top-level job under `jobs:`, by indentation."""
    lines = text.splitlines()
    start = None
    indent = 0
    for i, line in enumerate(lines):
        match = re.match(rf"^(\s+){re.escape(job)}:\s*(#.*)?$", line)
        if match:
            start, indent = i, len(match.group(1))
            break
    if start is None:
        return []
    block = []
    for line in lines[start + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        block.append(line)
    return block


def steps(block: list[str]) -> list[list[str]]:
    """Splits a job block into its `- ` step items under `steps:`."""
    items: list[list[str]] = []
    in_steps = False
    step_indent = None
    for line in block:
        stripped = line.strip()
        if stripped == "steps:":
            in_steps = True
            continue
        if not in_steps or not stripped or stripped.startswith("#"):
            continue
        lead = len(line) - len(line.lstrip())
        if stripped.startswith("- ") and (step_indent is None or lead == step_indent):
            step_indent = lead
            items.append([stripped[2:]])
        elif step_indent is not None and lead > step_indent and items:
            items[-1].append(stripped)
        else:
            break
    return items


class CiToolCheckTest(TestCase):
    """TOOL-CHECK-ALL-AC02."""

    def test_TOOL_CHECK_ALL_AC02_mass_job_runs_tool_check_without_continue_on_error(
        self,
    ) -> None:
        block = job_block(CI.read_text(encoding="utf-8"), "mass")
        self.assertTrue(block, "no mass job in ci.yml")
        runs_on = [line.strip() for line in block if line.strip().startswith("runs-on:")]
        self.assertTrue(
            any("ubuntu" in line for line in runs_on),
            f"the mass job does not run on Linux (ubuntu): {runs_on}",
        )
        found = [
            s
            for s in steps(block)
            if any(re.fullmatch(r"run:\s*make tool-check PY=python", k) for k in s)
        ]
        self.assertEqual(len(found), 1, "mass job has no `make tool-check PY=python` step")
        self.assertFalse(
            any(k.startswith("continue-on-error:") for k in found[0]),
            "the tool-check step has continue-on-error",
        )
        self.assertFalse(
            any(line.strip().startswith("continue-on-error:") for line in block),
            "the mass job has continue-on-error",
        )
