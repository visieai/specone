"""Tests that specone runs the same on Windows, macOS and Linux (spec: CLI-WINDOWS).

Windows cannot run here, so the git runner tests make `selectors` fail the
way it fails on Windows pipes (`WinError 10038`): the runner must not need it.
The macOS and Windows CI jobs run this whole suite for real (AC03).
"""

from __future__ import annotations

import json
import re
import selectors
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from specone import secrets
from tests.git_support import git_env
from tests.support import make_project, run_cli

REPO = Path(__file__).resolve().parents[3]
ODD_NAME = "spéc ß notes.md"


class _WindowsPipeSelector:
    """Fails like `selectors` on Windows pipes: only sockets can be selected."""

    def __init__(self) -> None:
        raise OSError(10038, "An operation was attempted on something that is not a socket")


@contextmanager
def windows_pipes() -> Iterator[None]:
    """Makes `selectors.DefaultSelector` fail as it does on Windows pipes."""
    with mock.patch.object(selectors, "DefaultSelector", _WindowsPipeSelector):
        yield


def git_repo(tmp: Path) -> Path:
    """Returns a new git repository in `tmp` with a file with an odd name."""
    root = make_project(
        tmp / "proj",
        {
            ".specone/config.toml": '[[apps]]\nname = "proj"\npath = "."\n',
            ODD_NAME: "notes\n",
            "src/app.py": "print('hi')\n",
        },
    )
    subprocess.run(["git", "init", "-q"], cwd=root, check=True, env=git_env())
    return root


@unittest.skipIf(shutil.which("git") is None, "needs git")
class GitRunnerTest(unittest.TestCase):
    """The git runner works without `selectors` (AC01) and in its edge cases (AC04)."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def run_quietly(self, argv: list[str]) -> tuple[int, bytes] | None:
        """Runs `run_quietly` as on Windows; an `OSError` fails the test."""
        with windows_pipes():
            try:
                return secrets.run_quietly(argv, self.tmp)
            except OSError as err:
                self.fail(f"run_quietly needs selectors on pipes: {err}")

    def test_CLI_WINDOWS_AC01_git_files_lists_exact_names_without_select(self) -> None:
        root = git_repo(self.tmp)
        with windows_pipes():
            try:
                files = secrets.git_files(root)
            except OSError as err:
                self.fail(f"git_files needs selectors on pipes: {err}")
        self.assertIsNotNone(files)
        names = sorted(path.relative_to(root).as_posix() for path in files or [])
        self.assertIn(ODD_NAME, names)
        self.assertIn("src/app.py", names)

    def test_CLI_WINDOWS_AC01_validate_has_no_internal_error_without_select(self) -> None:
        root = git_repo(self.tmp)
        with windows_pipes():
            code, out, err = run_cli(["--root", str(root), "validate", "--json"])
        self.assertNotIn("internal error", out + err)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(json.loads(out)["schema"], "specone.validate/1")

    def test_CLI_WINDOWS_AC01_init_stack_and_state_set_without_select(self) -> None:
        root = git_repo(self.tmp)
        spec = "spec.md"
        with windows_pipes():
            for argv in (
                ["init", "--json"],
                ["stack", "detect", "--write", "--confirmed", "--json"],
                ["new", "ODD", "--title", "Odd names", "--app", "proj", "--json"],
                ["state", "set", "ODD", "cancelled", "--by", "t", "--note", "n", "--json"],
            ):
                with self.subTest(argv=argv[0]):
                    code, out, err = run_cli(["--root", str(root), *argv])
                    self.assertNotIn("internal error", out + err)
                    self.assertEqual(code, 0, out + err)
                    payload = json.loads(out)
                    self.assertTrue(payload["schema"].startswith("specone."), payload)
                    self.assertNotEqual(payload["schema"], "specone.error/1", payload)
                    self.assertIs(payload.get("ok"), True, payload)
        self.assertTrue((root / "specs/features/odd" / spec).is_file())

    def test_CLI_WINDOWS_AC04_git_missing_falls_back_to_the_folder_walk(self) -> None:
        root = git_repo(self.tmp)
        with mock.patch.object(secrets, "find_program", return_value=None):
            names = sorted(p.relative_to(root).as_posix() for p in secrets.walk_files(root))
        self.assertIn(ODD_NAME, names)
        self.assertIn("src/app.py", names)

    def test_CLI_WINDOWS_AC04_missing_program_gives_none(self) -> None:
        self.assertIsNone(self.run_quietly([str(self.tmp / "no-such-git")]))

    def test_CLI_WINDOWS_AC04_large_output_is_read_in_full(self) -> None:
        size = 200_000
        script = (
            "import sys\n"
            f"sys.stderr.write('e' * {size}); sys.stderr.flush()\n"
            f"sys.stdout.write('o' * {size}); sys.stdout.flush()\n"
        )
        self.assertEqual(self.run_quietly([sys.executable, "-c", script]), (0, b"o" * size))

    def test_CLI_WINDOWS_AC04_timeout_kills_and_ends_the_process(self) -> None:
        started: list[subprocess.Popen[bytes]] = []
        real_popen = subprocess.Popen

        def keep(*args: object, **kwargs: object) -> subprocess.Popen[bytes]:
            process = real_popen(*args, **kwargs)  # type: ignore[call-overload]
            started.append(process)
            return process  # type: ignore[no-any-return]

        sleeper = [sys.executable, "-c", "import time; time.sleep(60)"]
        begin = time.monotonic()
        with (
            mock.patch.object(secrets, "GIT_TIMEOUT_SECONDS", 0.5),
            mock.patch.object(subprocess, "Popen", keep),
        ):
            result = self.run_quietly(sleeper)
        self.assertIsNone(result)
        self.assertLess(time.monotonic() - begin, 20)
        self.assertEqual(len(started), 1)
        self.assertIsNotNone(started[0].poll(), "the timed-out process is still running")

    def test_CLI_WINDOWS_AC04_open_pipe_in_a_child_never_hangs(self) -> None:
        # A child that keeps stdout open after the program ends cannot hold
        # the runner past the timeout.
        # The child runs in another folder, so Windows can delete self.tmp after.
        script = (
            "import subprocess, sys, tempfile\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)'],"
            " cwd=tempfile.gettempdir())\n"
            "print('started')\n"
        )
        begin = time.monotonic()
        with mock.patch.object(secrets, "GIT_TIMEOUT_SECONDS", 0.5):
            self.run_quietly([sys.executable, "-c", script])
        self.assertLess(time.monotonic() - begin, 15)


class RepositoryTest(unittest.TestCase):
    """Text files keep LF on every checkout (AC02); CI covers macOS and Windows (AC03)."""

    def test_CLI_WINDOWS_AC02_gitattributes_keeps_lf_and_crlf_for_cmd(self) -> None:
        lines = [
            line.strip()
            for line in (REPO / ".gitattributes").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        ]
        self.assertIn("* text=auto eol=lf", lines)
        self.assertIn("*.cmd text eol=crlf", lines)
        # The later line wins in .gitattributes, so *.cmd must come after *.
        self.assertLess(lines.index("* text=auto eol=lf"), lines.index("*.cmd text eol=crlf"))

    def test_CLI_WINDOWS_AC03_os_tests_job_runs_both_suites(self) -> None:
        text = (REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        match = re.search(r"\n  os-tests:\n(.*?)(?=\n  [a-z][a-z-]*:\n|\Z)", text, re.S)
        self.assertIsNotNone(match, "no os-tests job in ci.yml")
        job = match.group(1) if match else ""
        # CI-SPEED-AC02: macOS and 2 Windows shards, run in the merge queue.
        self.assertRegex(job, r"- os: macos-latest\n")
        self.assertEqual(len(re.findall(r"- os: windows-latest\n\s+shard: [12]\n", job)), 2)
        self.assertIn('python-version: "3.11"', job)
        self.assertIn("python -m pip install --require-hashes -r requirements-dev.txt", job)
        # CI-FAST-AC01: both suites run through the parallel runner, not unittest discover.
        # CI-WINDOWS-FAST-AC02 adds a Windows-only `--jobs 8 --shard <n>/2` before the folders.
        self.assertRegex(job, r"python scripts/par_tests\.py (\$\{\{.*?\}\} )?plugin/cli review")
        self.assertNotIn("python -m unittest discover", job)
        self.assertNotIn("continue-on-error", job)


class LauncherTest(unittest.TestCase):
    """The project launcher keeps the CLI's exit code on Windows (AC03)."""

    def test_CLI_WINDOWS_AC03_launcher_keeps_exit_code_on_windows(self) -> None:
        text = (REPO / "plugin/cli/src/specone/templates/launcher.tmpl").read_text(encoding="utf-8")
        # os.execv on Windows starts a new process and exits 0 at once, so every
        # start of the CLI goes through run(), which waits for it there.
        self.assertEqual(text.count("os.execv("), 1)
        self.assertIn('    if os.name == "nt":\n        sys.exit(subprocess.call(argv))\n', text)
        self.assertEqual(text.count("run(["), 3)


if __name__ == "__main__":
    unittest.main()
