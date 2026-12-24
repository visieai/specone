"""Parallel test runner: one worker process per test file (TEST-FAST-AC02).

`par_tests.py [--coverage] [--jobs N] [PROJECT...]` runs every `tests/test*.py`
of each project folder (default: the current folder, which holds `src/` and
`tests/`) as its own `scripts/strict_tests.py` process, `os.cpu_count()` at a
time, with the strict settings of `make test` (`-X dev`, ResourceWarning
fatal). The folder is the working directory and `src/` is on PYTHONPATH, as in
the earlier one-process run. A failing file's output is printed after the run;
the run exits 1 when any file fails. With `--coverage` each worker runs under
`coverage run --parallel-mode`, so `coverage combine` merges the data.
With the `CI` environment variable set and non-empty (as GitHub Actions sets
it), it prints the 10 slowest tests of the run after the summary (SLOW-TESTS):
each worker writes its tests' times to its own file in one temp folder per
run, removed at the end. Without `CI` nothing is measured or printed.
Worker count (TEST-WORKERS): `--jobs N`, else `SPECONE_TEST_JOBS`, else one
per CPU minus the whole part of the 1-minute load (at least half the CPUs);
with `CI` set or no readable load, one per CPU. A bad value exits 2 before any test runs.
`--shard K/N` runs only the work-list items at positions i with
`i % N == K - 1`, so N runners split one list (CI-SPEED-AC03); a bad value
or an empty shard exits 2 before any test runs.
Standard library only.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

STRICT = Path(__file__).resolve().parent / "strict_tests.py"
STRICT_FLAGS = ["-X", "dev", "-W", "error::ResourceWarning"]
RAN = re.compile(r"^Ran (\d+) tests?", re.MULTILINE)
SLOWEST = 10
JOBS_ENV = "SPECONE_TEST_JOBS"
# The timing file of the worker this pool thread runs (run_module keeps its 3 arguments).
_worker = threading.local()


@dataclass
class Outcome:
    """One worker's result."""

    project: Path
    module: str
    code: int
    output: str


class JobsError(ValueError):
    """A bad SPECONE_TEST_JOBS value (TEST-WORKERS-AC02)."""


def default_jobs() -> int:
    """One worker per CPU."""
    return os.cpu_count() or 1


def whole(text: str) -> int:
    """Returns a whole number of 1 or more written in ASCII digits; else ValueError."""
    value = text.strip()
    if not (value.isascii() and value.isdigit()) or int(value) < 1:
        raise ValueError(text)
    return int(value)


def jobs_arg(text: str) -> int:
    """The argparse type of `--jobs` (TEST-WORKERS-AC02)."""
    try:
        return whole(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"must be a whole number of 1 or more, got {text!r}"
        ) from None


def shard_arg(text: str) -> tuple[int, int]:
    """The argparse type of `--shard`: `K/N` with whole numbers 1 <= K <= N (CI-SPEED-AC03)."""
    try:
        k, n = (whole(part) for part in text.split("/"))
        if k > n:
            raise ValueError(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"must be K/N with whole numbers 1 <= K <= N, got {text!r}"
        ) from None
    return k, n


def pick_jobs(environ: Mapping[str, str]) -> tuple[int, str | None]:
    """Returns the worker count without `--jobs` and the summary note (TEST-WORKERS).

    A non-blank SPECONE_TEST_JOBS sets it (JobsError when bad). Else, outside
    CI and with a readable 1-minute load, it is the CPU count minus the whole
    part of the load, at least half the CPUs (and 1); the note names the load
    only when it lowered the count. In CI, or with no readable load, it is one per CPU.
    """
    raw = environ.get(JOBS_ENV, "")
    if raw.strip():
        try:
            return whole(raw), None
        except ValueError:
            raise JobsError(
                f"{JOBS_ENV} must be a whole number of 1 or more, got {raw!r}"
            ) from None
    cpus = default_jobs()
    if environ.get("CI"):
        return cpus, None
    try:
        load = os.getloadavg()[0]
        jobs = min(cpus, max(1, cpus // 2, cpus - int(load)))
    except (AttributeError, OSError, ValueError, OverflowError):  # no load, or not finite
        return cpus, None
    if jobs < cpus:
        return jobs, f"load {load:.1f} on {cpus} CPUs"
    return jobs, None


def discover(project: Path) -> list[str]:
    """Returns the dotted module names of a project's test files, biggest file first."""
    files = [p for p in (project / "tests").rglob("test*.py") if p.is_file()]
    files.sort(key=lambda p: (-p.stat().st_size, p.as_posix()))
    return [".".join(p.relative_to(project).with_suffix("").parts) for p in files]


def work_list(projects: list[Path]) -> list[tuple[Path, str]]:
    """Returns every project's modules in one queue, biggest file first (CI-WINDOWS-FAST-AC01).

    Ties go by the project-relative POSIX path, so the order is the same on
    every OS.
    """
    work = []
    for project in projects:
        for module in discover(project):
            path = project / Path(*module.split(".")).with_suffix(".py")
            rel = path.relative_to(project).as_posix()
            work.append((-path.stat().st_size, rel, project, module))
    work.sort(key=lambda w: (w[0], w[1]))
    return [(project, module) for _, _, project, module in work]


def worker_command(module: str, coverage: bool, timing: Path | None = None) -> list[str]:
    """Returns the command for one test module: the strict runner, optionally measured.

    `timing` names the file the worker writes its tests' times to (SLOW-TESTS-AC01).
    """
    cmd = [sys.executable, *STRICT_FLAGS]
    if coverage:
        cmd += ["-m", "coverage", "run", "--parallel-mode"]
    option = ["--timing-file", str(timing)] if timing is not None else []
    return [*cmd, str(STRICT), *option, module, "-q"]


def run_module(project: Path, module: str, coverage: bool) -> Outcome:
    """Runs one test module in `project` and captures its output."""
    env = dict(os.environ)
    paths = [str(project / "src")]
    if env.get("PYTHONPATH"):
        paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(paths)
    result = subprocess.run(  # noqa: S603 (fixed argv, no shell)
        worker_command(module, coverage, getattr(_worker, "timing", None)),
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return Outcome(project, module, result.returncode, result.stdout + result.stderr)


def run_all(
    projects: list[Path],
    jobs: int,
    coverage: bool,
    note: str | None = None,
    shard: tuple[int, int] | None = None,
) -> int:
    """Runs every test file of the projects in `jobs` workers; returns the exit code.

    With `shard` (K, N) only the work-list items at positions i with
    `i % N == K - 1` run; an empty shard exits 2 (CI-SPEED-AC03).
    """
    if not all(discover(p) for p in projects):
        print("par_tests: no test files found", file=sys.stderr)
        return 1
    work = work_list(projects)
    if shard is not None:
        k, n = shard
        work = [w for i, w in enumerate(work) if i % n == k - 1]
        if not work:
            print(f"par_tests: --shard {k}/{n} has no test file", file=sys.stderr)
            return 2
    return run_work(work, jobs, coverage, note, shard)


def run_modules(
    modules: dict[Path, list[str]], jobs: int, coverage: bool, note: str | None = None
) -> int:
    """Runs the given modules of each project folder; prints failures; returns the exit code."""
    work = [(p, m) for p, names in modules.items() for m in names]
    return run_work(work, jobs, coverage, note)


def run_work(
    work: list[tuple[Path, str]],
    jobs: int,
    coverage: bool,
    note: str | None = None,
    shard: tuple[int, int] | None = None,
) -> int:
    """Runs the (project, module) pairs in order in `jobs` workers; returns the exit code.

    Only with `CI` set and non-empty (SLOW-TESTS-AC02) the workers time their
    tests and the run prints the slowest; the timing files live in the run's
    own temp folder, removed even on a failure or Ctrl-C, so a re-run never
    reads old times (SLOW-TESTS-AC03).
    """
    if not os.environ.get("CI"):
        return report(run_pool(work, jobs, coverage, None), jobs, note, shard)
    folder = Path(tempfile.mkdtemp(prefix="par_tests-"))
    old = signal.signal(signal.SIGTERM, _term)  # TERM runs the clean-up below (PARALLEL-CHECK-AC03)
    try:
        files = [folder / f"{i}.txt" for i in range(len(work))]
        code = report(run_pool(work, jobs, coverage, files), jobs, note, shard)
        print_slowest([(p, m, f) for (p, m), f in zip(work, files, strict=True)])
        return code
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        signal.signal(signal.SIGTERM, old)


def _term(signum: int, frame: object) -> None:
    """Turns TERM into an exit that runs `finally` blocks (status 143)."""
    raise SystemExit(128 + signum)


def run_pool(
    work: list[tuple[Path, str]], jobs: int, coverage: bool, files: list[Path] | None
) -> list[Outcome]:
    """Runs the pairs in `jobs` workers; worker i writes its times to `files[i]`, if given."""

    def task(i: int) -> Outcome:
        _worker.timing = None if files is None else files[i]
        try:
            return run_module(work[i][0], work[i][1], coverage)
        finally:
            _worker.timing = None

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        return list(pool.map(task, range(len(work))))


def report(
    outcomes: list[Outcome],
    jobs: int,
    note: str | None = None,
    shard: tuple[int, int] | None = None,
) -> int:
    """Prints each failed module's output and the summary; returns the exit code.

    `note` says why the count is lower than the CPU count (TEST-WORKERS-AC03);
    `shard` adds `shard K/N` to the summary (CI-SPEED-AC03).
    """
    failed = [o for o in outcomes if o.code != 0]
    for o in failed:
        print(f"==== FAILED {o.project.name}: {o.module} (exit {o.code}) ====")
        print(o.output.rstrip())
    tests = sum(int(n) for o in outcomes for n in RAN.findall(o.output))
    workers = f"{jobs} workers" + (f" ({note})" if note else "")
    summary = f"{len(outcomes)} modules, {tests} tests, {workers}"
    if shard is not None:
        summary += f", shard {shard[0]}/{shard[1]}"
    if failed:
        print(f"FAILED: {len(failed)} of {len(outcomes)} modules failed ({summary})")
        return 1
    print(f"OK: {summary}")
    return 0


def timing_lines(data: bytes) -> list[tuple[str, float]]:
    """Parses a timing file: `<test id> <seconds>` lines, any line ending.

    A broken line, one that is not UTF-8, or a last line with no line end
    (a worker killed while writing) is skipped (SLOW-TESTS-AC03).
    """
    lines = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").split(b"\n")
    found = []
    for raw in lines[:-1]:  # the part after the last line end is empty or partial
        try:
            test_id, seconds = raw.decode("utf-8").rsplit(" ", 1)
            value = float(seconds)
        except ValueError:  # UnicodeDecodeError is a ValueError too
            continue
        if test_id and not any(c.isspace() for c in test_id) and 0 <= value < float("inf"):
            found.append((test_id, value))
    return found


def print_slowest(runs: list[tuple[Path, str, Path]]) -> None:
    """Prints the slowest tests of the (project, module, timing file) runs (SLOW-TESTS-AC02).

    A module whose timing file is missing or unreadable is named on its own
    line; an empty file means the module ran no test.
    """
    rows: list[tuple[float, str, str]] = []
    for project, module, path in runs:
        try:
            data = path.read_bytes()
        except OSError:
            print(f"no timing recorded for {project.name}: {module}")
            continue
        for test_id, seconds in timing_lines(data):
            rows.append((round(seconds, 2), test_id, project.name))
    rows.sort(key=lambda r: (-r[0], r[1], r[2]))
    if not rows:
        print(f"{SLOWEST} slowest tests: none recorded")
        return
    print(f"{SLOWEST} slowest tests:")
    for seconds, test_id, name in rows[:SLOWEST]:
        print(f"{seconds:.2f}s {name}: {test_id}")


def main(argv: list[str] | None = None) -> int:
    """Parses the command line and runs the projects."""
    parser = argparse.ArgumentParser(description="Run each test file in its own worker process.")
    parser.add_argument("projects", nargs="*", help="project folders (src/ and tests/)")
    parser.add_argument("--jobs", type=jobs_arg, default=None)
    parser.add_argument("--coverage", action="store_true")
    parser.add_argument("--shard", type=shard_arg, default=None, metavar="K/N")
    args = parser.parse_args(argv)
    note = None
    jobs = args.jobs
    if jobs is None:  # the flag wins; the variable is read only without it
        try:
            jobs, note = pick_jobs(os.environ)
        except JobsError as error:
            print(f"par_tests: {error}", file=sys.stderr)
            return 2
    projects = [Path(p).resolve() for p in args.projects] or [Path.cwd()]
    return run_all(projects, jobs=jobs, coverage=args.coverage, note=note, shard=args.shard)


if __name__ == "__main__":
    sys.exit(main())
