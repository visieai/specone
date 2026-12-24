"""Run only one spec's tests (TEST-FAST-AC01): `make test-spec SPEC=<ID>`.

Finds the test files of the CLI and review suites that name one of the spec's
AC IDs (`<ID>-AC..` or `<ID_WITH_UNDERSCORES>_AC..`) and runs them through
the strict runner like `make test` does. Exits 1 when they fail and 2 when no
file names the spec (printing `No tests found`, RUN-SCOPE-AC02). The worker
count follows par_tests (TEST-WORKERS); a bad SPECONE_TEST_JOBS exits 2.
Standard library only.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import par_tests

ROOT = Path(__file__).resolve().parent.parent


def default_projects() -> list[Path]:
    """Returns the CLI and review project folders."""
    return [ROOT / "plugin" / "cli", ROOT / "review"]


def pattern(spec_id: str) -> re.Pattern[str]:
    """Returns the regex that matches either AC ID form of a spec."""
    dashed = re.escape(spec_id)
    under = re.escape(spec_id.replace("-", "_"))
    return re.compile(rf"(?<![A-Z0-9-]){dashed}-AC\d|(?<![A-Z0-9]_)(?<![A-Z0-9]){under}_AC\d")


def find_modules(spec_id: str, projects: list[Path]) -> list[tuple[Path, str]]:
    """Returns (project, module) for each test file that names the spec's AC IDs."""
    regex = pattern(spec_id)
    found: list[tuple[Path, str]] = []
    for project in projects:
        for module in par_tests.discover(project):
            path = project / (module.replace(".", "/") + ".py")
            if regex.search(path.read_text(encoding="utf-8", errors="replace")):
                found.append((project, module))
    return found


def main(argv: list[str], projects: list[Path] | None = None) -> int:
    """Runs the spec's test files; returns the exit code."""
    if len(argv) != 1 or not argv[0]:
        print("usage: make test-spec SPEC=<ID>", file=sys.stderr)
        return 2
    spec_id = argv[0]
    try:
        jobs, note = par_tests.pick_jobs(os.environ)  # TEST-WORKERS
    except par_tests.JobsError as error:
        print(f"par_tests: {error}", file=sys.stderr)
        return 2
    found = find_modules(spec_id, projects or default_projects())
    if not found:
        # RUN-SCOPE-AC02: "No tests found" makes a red run of it a collection error.
        print(
            f"test-spec: No tests found: no test file names the ACs of {spec_id}", file=sys.stderr
        )
        return 2
    by_project: dict[Path, list[str]] = {}
    for project, module in found:
        by_project.setdefault(project, []).append(module)
    return par_tests.run_modules(by_project, jobs, coverage=False, note=note)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
