"""Parallel test runner: one worker process per test file (TEST-FAST-AC02).

`par_tests.py [--coverage] [--jobs N] [PROJECT...]` runs every `tests/test*.py`
of each project folder (default: the current folder, which holds `src/` and
`tests/`) as its own `scripts/strict_tests.py` process, `os.cpu_count()` at a
time, with the strict settings of `make test` (`-X dev`, ResourceWarning
fatal). The folder is the working directory and `src/` is on PYTHONPATH, as in
the earlier one-process run. A failing file's output is printed after the run;
the run exits 1 when any file fails. With `--coverage` each worker runs under
`coverage run --parallel-mode`, so `coverage combine` merges the data.
Standard library only.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

STRICT = Path(__file__).resolve().parent / "strict_tests.py"
STRICT_FLAGS = ["-X", "dev", "-W", "error::ResourceWarning"]
RAN = re.compile(r"^Ran (\d+) tests?", re.MULTILINE)


@dataclass
class Outcome:
    """One worker's result."""

    project: Path
    module: str
    code: int
    output: str


def default_jobs() -> int:
    """One worker per CPU."""
    return os.cpu_count() or 1


def discover(project: Path) -> list[str]:
    """Returns the dotted module names of a project's test files, biggest file first."""
    files = [p for p in (project / "tests").rglob("test*.py") if p.is_file()]
    files.sort(key=lambda p: (-p.stat().st_size, p.as_posix()))
    return [".".join(p.relative_to(project).with_suffix("").parts) for p in files]


def worker_command(module: str, coverage: bool) -> list[str]:
    """Returns the command for one test module: the strict runner, optionally measured."""
    cmd = [sys.executable, *STRICT_FLAGS]
    if coverage:
        cmd += ["-m", "coverage", "run", "--parallel-mode"]
    return [*cmd, str(STRICT), module, "-q"]


def run_module(project: Path, module: str, coverage: bool) -> Outcome:
    """Runs one test module in `project` and captures its output."""
    env = dict(os.environ)
    paths = [str(project / "src")]
    if env.get("PYTHONPATH"):
        paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(paths)
    result = subprocess.run(  # noqa: S603 (fixed argv, no shell)
        worker_command(module, coverage),
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return Outcome(project, module, result.returncode, result.stdout + result.stderr)


def run_all(projects: list[Path], jobs: int, coverage: bool) -> int:
    """Runs every test file of the projects in `jobs` workers; returns the exit code."""
    modules = {p: discover(p) for p in projects}
    if not all(modules.values()):
        print("par_tests: no test files found", file=sys.stderr)
        return 1
    return run_modules(modules, jobs, coverage)


def run_modules(modules: dict[Path, list[str]], jobs: int, coverage: bool) -> int:
    """Runs the given modules of each project folder; prints failures; returns the exit code."""
    work = [(p, m) for p, names in modules.items() for m in names]
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        outcomes = list(pool.map(lambda w: run_module(w[0], w[1], coverage), work))
    failed = [o for o in outcomes if o.code != 0]
    for o in failed:
        print(f"==== FAILED {o.project.name}: {o.module} (exit {o.code}) ====")
        print(o.output.rstrip())
    tests = sum(int(n) for o in outcomes for n in RAN.findall(o.output))
    summary = f"{len(outcomes)} modules, {tests} tests, {jobs} workers"
    if failed:
        print(f"FAILED: {len(failed)} of {len(outcomes)} modules failed ({summary})")
        return 1
    print(f"OK: {summary}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parses the command line and runs the projects."""
    parser = argparse.ArgumentParser(description="Run each test file in its own worker process.")
    parser.add_argument("projects", nargs="*", help="project folders (src/ and tests/)")
    parser.add_argument("--jobs", type=int, default=default_jobs())
    parser.add_argument("--coverage", action="store_true")
    args = parser.parse_args(argv)
    projects = [Path(p).resolve() for p in args.projects] or [Path.cwd()]
    return run_all(projects, jobs=args.jobs, coverage=args.coverage)


if __name__ == "__main__":
    sys.exit(main())
