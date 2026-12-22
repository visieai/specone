"""The `make coverage` recipe, with its own data folder per run (PARALLEL-CHECK).

`coverage_run.py [PART...]` runs, for each part in order, `coverage erase`,
`scripts/par_tests.py --coverage .`, `coverage combine -q`, `coverage report`
and any per-file floor. A part is `PATH` or `PATH=GLOB`; GLOB gets its own 90%
floor (`coverage report --include=GLOB --fail-under=90`). The default parts are
`plugin/cli=*/guard.py` (GUARD-COVERAGE) and `review`.

Each run makes one new folder under the system temp folder and points
`COVERAGE_FILE` at `<folder>/<part name>/.coverage` (the part name is the
folder's last name, so `cli` and `review`); `COVERAGE_RCFILE` is the part's
`pyproject.toml` as an absolute path, so child processes started by a test
(`patch = ["subprocess"]`) find both. Nothing is written to the project
folders, so two runs in one folder do not touch each other's data.

The run stops at the first failing step and exits with its status. The folder
is deleted on every exit, including INT and TERM (which stop the running step
and exit 128 + the signal number). Standard library only; macOS and Linux.
"""

from __future__ import annotations

import contextlib
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType

REPO = Path(__file__).resolve().parents[1]
PAR_TESTS = Path(__file__).resolve().parent / "par_tests.py"
DEFAULT_PARTS = ("plugin/cli=*/guard.py", "review")
FILE_FLOOR = 90
STOPS = (signal.SIGINT, signal.SIGTERM)


@dataclass(frozen=True)
class Part:
    """One project folder to measure, with its per-file floors."""

    name: str
    path: Path
    floors: tuple[str, ...] = ()


@dataclass(frozen=True)
class Step:
    """One command of the recipe: argv, working folder and the variables it sets."""

    argv: tuple[str, ...]
    cwd: Path
    env: dict[str, str] = field(default_factory=dict)


class SignalError(Exception):
    """Raised by the INT/TERM handler so the clean-up runs."""

    def __init__(self, signum: int) -> None:
        """Keeps the signal number for the exit status."""
        super().__init__(signum)
        self.signum = signum


def parse_part(text: str, base: Path) -> Part:
    """Parses `PATH` or `PATH=GLOB` (relative paths are read from `base`)."""
    path_text, _, glob = text.partition("=")
    path = (base / path_text).resolve()
    return Part(path.name, path, (glob,) if glob else ())


def default_parts() -> list[Part]:
    """The CLI part with the guard.py floor, then the review part."""
    return [parse_part(text, REPO) for text in DEFAULT_PARTS]


def steps(part: Part, folder: Path) -> list[Step]:
    """Returns the recipe for one part, with its data file in `<folder>/<part name>/`."""
    env = {"COVERAGE_FILE": str(folder / part.name / ".coverage")}
    rcfile = part.path / "pyproject.toml"
    if rcfile.is_file():
        env["COVERAGE_RCFILE"] = str(rcfile)
    cov = (sys.executable, "-m", "coverage")
    argvs = [
        (*cov, "erase"),
        (sys.executable, str(PAR_TESTS), "--coverage", "."),
        (*cov, "combine", "-q"),
        (*cov, "report"),
        *((*cov, "report", f"--include={g}", f"--fail-under={FILE_FLOOR}") for g in part.floors),
    ]
    return [Step(argv, part.path, env) for argv in argvs]


def step_env(step: Step) -> dict[str, str]:
    """This process's variables without inherited COVERAGE_* ones, plus the step's own."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("COVERAGE_")}
    env.update(step.env)
    return env


def run_step(step: Step) -> int:
    """Runs one step in its own process group; on an exception the group is killed."""
    print(f"cd {step.cwd.name} && {shlex.join(step.argv)}", flush=True)
    proc = subprocess.Popen(  # noqa: S603 (argv built by steps(), no shell)
        step.argv, cwd=step.cwd, env=step_env(step), start_new_session=True
    )
    try:
        return proc.wait()
    except BaseException:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        raise


def run(parts: list[Part], folder: Path) -> int:
    """Runs every part's steps in order; returns the first failing status, else 0."""
    for part in parts:
        (folder / part.name).mkdir(parents=True, exist_ok=True)
        for step in steps(part, folder):
            code = run_step(step)
            if code != 0:
                return code
    return 0


def _interrupt(signum: int, _frame: FrameType | None) -> None:
    """Turns INT/TERM into an exception, so `finally` deletes the folder."""
    raise SignalError(signum)


def remove(folder: Path) -> None:
    """Deletes the run's folder; a failure is printed with the folder, never hidden."""
    try:
        shutil.rmtree(folder)
    except OSError as error:
        print(f"coverage_run: cannot delete {folder}: {error}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    """Makes the run's folder, runs the parts, deletes the folder; returns the status.

    INT and TERM are held back while the folder is made and while it is deleted,
    so only SIGKILL can leave it behind.
    """
    args = sys.argv[1:] if argv is None else argv
    parts = [parse_part(a, Path.cwd()) for a in args] or default_parts()
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)
    try:
        folder = Path(tempfile.mkdtemp(prefix="specone-coverage-"))
    except OSError as error:
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        print(f"coverage_run: cannot make a temporary folder: {error}", file=sys.stderr)
        return 1
    old = {s: signal.signal(s, _interrupt) for s in STOPS}
    try:
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        return run(parts, folder)
    except SignalError as stop:
        print(f"coverage_run: stopped by signal {stop.signum}", file=sys.stderr)
        return 128 + stop.signum
    finally:
        signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)
        remove(folder)
        for signum, handler in old.items():
            signal.signal(signum, handler)
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)


if __name__ == "__main__":
    sys.exit(main())
