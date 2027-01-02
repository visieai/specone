"""TIMEOUT-SWEEP-AC01: on Linux the timeout stops marked processes without `ps`."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest import mock

from specone import workflow
from tests.flow_support import json_out, spec_md, spec_rel, write_state
from tests.support import POSIX_ONLY, PY, make_project, shell_quote
from tests.test_testrun_timeout import stop

SPEC = "DEMO"
MARK = "SPECONE_TESTRUN_0123456789abcdef=1"
# Made-up process IDs: `FakeLinux` replaces os.kill and os.killpg, so no
# signal reaches a real process.
ROOT, CHILD, MARKED, OTHER = 7001, 7002, 7003, 7004
SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]
# Starts a process in its own session through a parent that exits at once,
# writes its ID, then runs past the timeout.
SPAWNER = f"""\
import subprocess, sys, time
maker = (
    "import subprocess; print(subprocess.Popen({SLEEPER!r},"
    " start_new_session=True, stdout=subprocess.DEVNULL).pid)"
)
orphan = subprocess.check_output([sys.executable, "-c", maker], text=True)
with open(sys.argv[1], "w", encoding="utf-8") as out:
    out.write(orphan)
time.sleep(60)
"""


class FakeLinux:
    """A Linux process table with a fake `ps`, `/proc`, clock and kill.

    `CHILD` is a child of `ROOT` without the mark, so only `ps` finds it.
    `MARKED` carries the mark but lost its parent, so only `/proc` finds it.
    `OTHER` is not part of the run; its environment only resembles the mark.
    """

    def __init__(self, proc_dir: Path, ps: Callable[[FakeLinux, float], str]) -> None:
        """Writes the fake `/proc`.

        Args:
            proc_dir: The folder that stands in for `/proc`.
            ps: Returns the output of `ps`, or raises as `subprocess.run` does.
        """
        self.proc_dir = proc_dir
        self.ps = ps
        self.ps_exit = 0
        self.now = 1000.0
        self.parents = {ROOT: 1, CHILD: ROOT, MARKED: 1, OTHER: 1}
        self.killed: dict[int, float] = {}  # process ID: seconds into the stop
        self.groups: list[tuple[int, int]] = []
        environ = {MARKED: f"A=b\0{MARK}\0", OTHER: f"A=b\0{MARK}0\0"}
        for pid in self.parents:
            (proc_dir / str(pid)).mkdir(parents=True)
            (proc_dir / str(pid) / "environ").write_text(environ.get(pid, "A=b\0"))

    def table(self) -> str:
        """Returns what a working `ps` prints for the live processes."""
        return "".join(f"{p} {up}\n" for p, up in self.parents.items() if p not in self.killed)

    def run(self, argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        """Stands in for `subprocess.run`, which may only start `ps` here."""
        if Path(argv[0]).name != "ps" or kwargs.get("timeout") is None:
            raise AssertionError(f"expected ps with a time limit, got {argv} {kwargs}")
        return subprocess.CompletedProcess(argv, self.ps_exit, self.ps(self, kwargs["timeout"]), "")

    def path(self, *parts: str) -> Path:
        """Stands in for `Path`, with `/proc` in the fake folder."""
        real = Path(*parts)
        if real.parts[:2] == ("/", "proc"):
            return self.proc_dir.joinpath(*real.parts[2:])
        return real

    def kill(self, pid: int, sig: int) -> None:
        """Stands in for `os.kill`: a killed process leaves `/proc` and `ps`."""
        if pid not in self.parents or pid in self.killed:
            raise ProcessLookupError(pid)
        if sig == signal.SIGKILL:
            self.killed[pid] = self.now - 1000.0
            (self.proc_dir / str(pid) / "environ").unlink()

    def stop_run(self) -> float:
        """Stops the run of `ROOT` as the timeout does.

        Returns:
            The seconds it took on the fake clock.
        """
        with (
            mock.patch.object(sys, "platform", "linux"),
            mock.patch.object(workflow, "Path", self.path),
            mock.patch.object(workflow, "_run_clock", lambda: self.now),
            mock.patch.object(subprocess, "run", self.run),
            mock.patch.object(os, "kill", self.kill),
            mock.patch.object(os, "killpg", lambda pid, sig: self.groups.append((pid, sig))),
        ):
            workflow._kill_group(cast(Any, SimpleNamespace(pid=ROOT)), MARK)
        return self.now - 1000.0


def missing_ps(_linux: FakeLinux, _limit: float) -> str:
    """A `ps` that is not installed."""
    raise FileNotFoundError("ps")


def hanging_ps(linux: FakeLinux, limit: float) -> str:
    """A `ps` that never answers: it uses all the time it gets."""
    linux.now += limit
    raise subprocess.TimeoutExpired("ps", limit)


def printing_ps(output: str) -> Callable[[FakeLinux, float], str]:
    """A `ps` that prints a fixed text."""
    return lambda _linux, _limit: output


@POSIX_ONLY  # os.killpg and SIGKILL; Windows kills the tree with taskkill /T
class TimeoutSweepTest(unittest.TestCase):
    """TIMEOUT-SWEEP-AC01: the search by mark does not depend on `ps`."""

    def linux(self, ps: Callable[[FakeLinux, float], str]) -> FakeLinux:
        """Builds the fake process table.

        Args:
            ps: The behavior of `ps`.

        Returns:
            The fake, with all processes alive.
        """
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        return FakeLinux(Path(tmp) / "proc", ps)

    def test_TIMEOUT_SWEEP_AC01_missing_ps_still_stops_only_the_marked_process(self) -> None:
        linux = self.linux(missing_ps)
        linux.stop_run()
        self.assertEqual(set(linux.killed), {MARKED})

    def test_TIMEOUT_SWEEP_AC01_failing_ps_still_stops_only_the_marked_process(self) -> None:
        for code, output in ((1, ""), (1, "ps: cannot read\n"), (0, "?? not a table\n")):
            with self.subTest(exit=code, output=output):
                linux = self.linux(printing_ps(output))
                linux.ps_exit = code
                linux.stop_run()
                self.assertEqual(set(linux.killed), {MARKED})

    def test_TIMEOUT_SWEEP_AC01_hanging_ps_leaves_time_for_the_marked_process(self) -> None:
        linux = self.linux(hanging_ps)
        took = linux.stop_run()
        self.assertEqual(set(linux.killed), {MARKED})
        self.assertLess(linux.killed[MARKED], workflow.KILL_BUDGET_S)
        self.assertLessEqual(took, workflow.KILL_BUDGET_S)

    def test_TIMEOUT_SWEEP_AC01_working_ps_gives_the_same_result(self) -> None:
        linux = self.linux(lambda fake, _limit: fake.table())
        linux.stop_run()
        self.assertEqual(set(linux.killed), {CHILD, MARKED})
        self.assertEqual(linux.groups, [(ROOT, signal.SIGSTOP), (ROOT, signal.SIGKILL)])


def running(pid: int) -> bool:
    """Tells whether a Linux process runs; a zombie waiting for its parent does not."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return stat.rpartition(")")[2].split()[0] not in ("Z", "X")


@unittest.skipUnless(sys.platform == "linux", "only Linux finds the mark without ps")
class TimeoutSweepLinuxTest(unittest.TestCase):
    """TIMEOUT-SWEEP-AC01: a real run on Linux whose `ps` hangs."""

    def test_TIMEOUT_SWEEP_AC01_testrun_with_hanging_ps_leaves_no_process(self) -> None:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = make_project(
            tmp / "root", {spec_rel(SPEC): spec_md(SPEC), ".specone/config.toml": ""}
        )
        write_state(root, SPEC, state="implementing")
        fake_ps = tmp / "bin" / "ps"
        fake_ps.parent.mkdir()
        fake_ps.write_text("#!/bin/sh\nexec sleep 60\n", encoding="utf-8")
        fake_ps.chmod(0o755)
        script, pid_file = tmp / "spawner.py", tmp / "pid.txt"
        script.write_text(SPAWNER, encoding="utf-8")
        pid_file.touch()
        self.addCleanup(lambda: stop([int(p) for p in pid_file.read_text().split()]))
        other = subprocess.Popen(SLEEPER, start_new_session=True)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)

        command = f"{PY} {shell_quote(str(script))} {shell_quote(str(pid_file))}"
        argv = ["testrun", SPEC, "--phase", "green", "--cmd", command, "--timeout", "2"]
        path = f"{fake_ps.parent}{os.pathsep}{os.environ.get('PATH', os.defpath)}"
        start = time.monotonic()
        with mock.patch.dict(os.environ, {"PATH": path}):
            _code, payload = json_out([*argv, "--root", str(root)])
        elapsed = time.monotonic() - start

        self.assertTrue(payload["run"]["timed_out"], payload)
        self.assertLess(elapsed, 2 + 10)
        pids = [int(p) for p in pid_file.read_text(encoding="utf-8").split()]
        self.assertEqual(len(pids), 1, "the command did not start its process in time")
        deadline = time.monotonic() + 3
        while running(pids[0]) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertFalse(running(pids[0]), "the marked process was left running")
        self.assertIsNone(other.poll(), "a process outside the run was stopped")


if __name__ == "__main__":
    unittest.main()
