"""Smoke-test the built `dist` branch before a release publishes it (DIST-SMOKE).

Run with `make dist-smoke VERSION=X.Y.Z` after `make dist`; the release
workflow runs the same command between `make dist` and the dist push. The
script extracts the `dist` tip with `git archive` into its own temporary
folder, makes an empty committed project beside it, and runs the copy's root
launcher there with an isolated environment:

1. `--version` prints `specone X.Y.Z`, and the copy's `__init__.py` holds it;
2. `init --tools claude,codex --json` is ok, with no `skills_conflict` warning;
3. `next` exits 0;
4. `validate --json` reports no errors;
5. both plugin manifests parse, and `plugin.json` has version `X.Y.Z`.

It stops at the first failure with one line naming the command or file,
then the last 200 lines of that command's output. The temporary folder is
removed when the script ends, passed or failed. Standard library only.

Exit codes: 0 passed, 1 a smoke check failed, 2 setup error (not a git
repository, git missing, no such ref, a missing or malformed version).
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

PROG = "dist-smoke"
DEFAULT_TIMEOUT = 60
TAIL_LINES = 200
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
INIT_FILE = "plugin/cli/src/specone/__init__.py"
MARKETPLACE = ".claude-plugin/marketplace.json"
PLUGIN_JSON = "plugin/.claude-plugin/plugin.json"
SMOKE_NAME = "specone-smoke"
SMOKE_EMAIL = "smoke@invalid"
# Variables that would point the copy at another CLI, plugin or git repository.
DROP_ENV = frozenset(
    {
        "PYTHONPATH",
        "SPECONE_CLI",
        "CLAUDE_PLUGIN_ROOT",
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
    }
)


class SmokeError(Exception):
    """A failed check or a setup error, shown as one line.

    Attributes:
        exit_code: 1 for a failed smoke check, 2 for a setup error.
        output: The failed command's stdout and stderr, or "".
    """

    def __init__(self, message: str, exit_code: int = 1, output: str = "") -> None:
        """Creates the error.

        Args:
            message: What failed, one line.
            exit_code: The process exit code to use.
            output: The failed command's output, shown as a tail.
        """
        super().__init__(message)
        self.exit_code = exit_code
        self.output = output


def build_parser() -> argparse.ArgumentParser:
    """Builds the command-line parser.

    Returns:
        The parser; `--version` is optional here so its absence is reported
        as one line with exit 2.
    """
    parser = argparse.ArgumentParser(prog=PROG, description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=".", help="the specone repository (default: .)")
    parser.add_argument("--ref", default="dist", help="the built branch (default: dist)")
    parser.add_argument("--version", default=None, help="the expected version, X.Y.Z")
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f"seconds per command (default: {DEFAULT_TIMEOUT})",
    )
    return parser


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    """Runs one git command in `repo` without raising on a non-zero exit."""
    try:
        return subprocess.run(  # noqa: S603 - fixed argv, no shell
            ["git", *args],  # noqa: S607 - git from PATH by design
            cwd=repo,
            capture_output=True,
            timeout=DEFAULT_TIMEOUT,
            check=False,
        )
    except FileNotFoundError as exc:
        raise SmokeError("git is not installed or not on PATH", exit_code=2) from exc


def resolve_tip(repo: Path, ref: str) -> str:
    """Checks the setup and returns the commit sha of `ref`.

    Args:
        repo: The specone repository.
        ref: The built branch.

    Returns:
        The full sha of the ref's commit.

    Raises:
        SmokeError: exit 2 when git is missing, `repo` is not a git
            repository or `ref` does not exist.
    """
    if shutil.which("git") is None:
        raise SmokeError("git is not installed or not on PATH", exit_code=2)
    if not repo.is_dir() or _git(repo, "rev-parse", "--git-dir").returncode != 0:
        raise SmokeError(f"{repo} is not a git repository", exit_code=2)
    proc = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if proc.returncode != 0:
        raise SmokeError(f"no `{ref}` ref in {repo}; run `make dist` first", exit_code=2)
    return proc.stdout.decode().strip()


def extract(repo: Path, sha: str, dest: Path) -> None:
    """Extracts the tree of `sha` into `dest` with `git archive`, modes kept.

    Args:
        repo: The specone repository.
        sha: The commit to extract.
        dest: An empty folder.

    Raises:
        SmokeError: When `git archive` fails.
    """
    proc = _git(repo, "archive", "--format=tar", sha)
    if proc.returncode != 0:
        detail = proc.stderr.decode(errors="replace").strip()
        raise SmokeError(f"git archive {sha} failed: exit {proc.returncode}", output=detail)
    with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(dest, filter="data")
        else:  # pragma: no cover - Python without extraction filters
            tar.extractall(dest)  # noqa: S202 - our own git archive output


def smoke_env(root: Path) -> dict[str, str]:
    """Builds the isolated environment the copy runs in.

    Args:
        root: The smoke's temporary folder.

    Returns:
        A copy of the environment with HOME, caches and the Claude config
        inside `root`, no global git config, no update check and no
        `PYTHONPATH`.
    """
    env = {k: v for k, v in os.environ.items() if k not in DROP_ENV}
    places = {"HOME": "home", "XDG_CACHE_HOME": "cache", "CLAUDE_CONFIG_DIR": "claude"}
    for key, name in places.items():
        folder = root / name
        folder.mkdir(exist_ok=True)
        env[key] = str(folder)
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["SPECONE_NO_UPDATE_CHECK"] = "1"
    return env


def make_project(project: Path, env: Mapping[str, str]) -> None:
    """Makes an empty git project with one committed `main.py`.

    Args:
        project: The new folder.
        env: The isolated environment.

    Raises:
        SmokeError: When a git step fails.
    """
    project.mkdir()
    (project / "main.py").write_text('print("hello")\n', encoding="utf-8")
    identity = ["-c", f"user.name={SMOKE_NAME}", "-c", f"user.email={SMOKE_EMAIL}"]
    for args in (
        ["init", "-q"],
        ["add", "main.py"],
        [*identity, "commit", "-q", "-m", "smoke project"],
    ):
        proc = subprocess.run(  # noqa: S603 - fixed argv, no shell
            ["git", *args],  # noqa: S607 - git from PATH by design
            cwd=project,
            env=dict(env),
            capture_output=True,
            text=True,
            timeout=DEFAULT_TIMEOUT,
            check=False,
        )
        if proc.returncode != 0:
            raise SmokeError(
                f"git {' '.join(args)}: exit {proc.returncode}", output=proc.stdout + proc.stderr
            )


def launcher_argv(copy: Path) -> list[str]:
    """Returns how to start the copy's root launcher.

    Args:
        copy: The extracted `dist` tree.

    Returns:
        `[<copy>/specone]`, or `[python, <copy>/specone]` on Windows.

    Raises:
        SmokeError: When the launcher is missing or not executable.
    """
    launcher = copy / "specone"
    if not launcher.is_file():
        raise SmokeError("specone launcher missing from the dist tree")
    if os.name == "nt":  # pragma: no cover - Windows runs the launcher through Python
        return [sys.executable, str(launcher)]
    if not launcher.stat().st_mode & stat.S_IXUSR:
        raise SmokeError("specone launcher is not executable in the dist tree")
    return [str(launcher)]


def _text(data: str | bytes | None) -> str:
    """Returns captured output as text (TimeoutExpired may hold bytes)."""
    if data is None:
        return ""
    return data.decode(errors="replace") if isinstance(data, bytes) else data


def run_step(
    argv: list[str], args: list[str], cwd: Path, env: Mapping[str, str], timeout: int
) -> str:
    """Runs one CLI command and returns its stdout.

    Args:
        argv: How to start the launcher.
        args: The command's arguments.
        cwd: The project folder.
        env: The isolated environment.
        timeout: Seconds before the command is killed.

    Returns:
        The command's stdout.

    Raises:
        SmokeError: When it cannot start, runs past `timeout` or exits non-zero.
    """
    name = "specone " + " ".join(args)
    try:
        proc = subprocess.run(  # noqa: S603 - the copy's own launcher, no shell
            [*argv, *args],
            cwd=cwd,
            env=dict(env),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        output = _text(exc.stdout) + _text(exc.stderr)
        raise SmokeError(f"{name}: timed out after {timeout}s", output=output) from exc
    except OSError as exc:
        raise SmokeError(f"{name}: cannot start: {exc}") from exc
    if proc.returncode != 0:
        raise SmokeError(f"{name}: exit {proc.returncode}", output=proc.stdout + proc.stderr)
    return proc.stdout


def parse_json(name: str, stdout: str) -> dict[str, Any]:
    """Parses a command's `--json` output.

    Args:
        name: The command, for the message.
        stdout: Its output.

    Returns:
        The JSON object.

    Raises:
        SmokeError: When the output is not a JSON object.
    """
    try:
        data = json.loads(stdout)
    except ValueError as exc:
        raise SmokeError(f"{name}: invalid JSON output ({exc})", output=stdout) from exc
    if not isinstance(data, dict):
        raise SmokeError(f"{name}: JSON output is not an object", output=stdout)
    return data


def check_version(copy: Path, stdout: str, version: str) -> None:
    """Checks (a): `--version` and the copy's `__init__.py` name `version`."""
    if stdout.strip() != f"specone {version}":
        raise SmokeError(
            f"specone --version: printed {stdout.strip()!r}, want 'specone {version}'",
            output=stdout,
        )
    init = copy / INIT_FILE
    try:
        text = init.read_text(encoding="utf-8")
    except OSError as exc:
        raise SmokeError(f"{INIT_FILE}: cannot read ({exc.strerror})") from exc
    found = re.search(r'(?m)^__version__ = "([^"]*)"', text)
    if found is None or found.group(1) != version:
        have = found.group(1) if found else "none"
        raise SmokeError(f"{INIT_FILE}: version {have}, want {version}")


def check_init(stdout: str) -> None:
    """Checks (b): `init --json` is ok with no `skills_conflict` warning."""
    data = parse_json("specone init", stdout)
    if data.get("ok") is not True:
        raise SmokeError('specone init: "ok" is not true', output=stdout)
    warnings = data.get("warnings") or []
    if any(isinstance(w, dict) and w.get("code") == "skills_conflict" for w in warnings):
        raise SmokeError("specone init: skills_conflict warning", output=stdout)


def check_validate(stdout: str) -> None:
    """Checks (d): `validate --json` reports no errors."""
    data = parse_json("specone validate", stdout)
    counts = data.get("counts") if isinstance(data.get("counts"), dict) else {}
    issues = data.get("issues") or []
    errors = [i for i in issues if isinstance(i, dict) and i.get("severity") == "error"]
    if data.get("ok") is not True or (counts or {}).get("errors", 0) or errors:
        raise SmokeError("specone validate: reported errors", output=stdout)


def check_manifests(copy: Path, version: str) -> None:
    """Checks (e): both manifests parse and `plugin.json` names `version`."""
    loaded: dict[str, Any] = {}
    for rel in (MARKETPLACE, PLUGIN_JSON):
        try:
            loaded[rel] = json.loads((copy / rel).read_text(encoding="utf-8"))
        except OSError as exc:
            raise SmokeError(f"{rel}: cannot read ({exc.strerror})") from exc
        except ValueError as exc:
            raise SmokeError(f"{rel}: invalid JSON ({exc})") from exc
    plugin = loaded[PLUGIN_JSON]
    have = plugin.get("version") if isinstance(plugin, dict) else None
    if have != version:
        raise SmokeError(f"{PLUGIN_JSON}: version {have}, want {version}")


def smoke(repo: Path, ref: str, version: str, timeout: int, root: Path) -> str:
    """Runs every smoke check on the `ref` tip inside `root`.

    Args:
        repo: The specone repository.
        ref: The built branch.
        version: The expected version.
        timeout: Seconds per command.
        root: An empty temporary folder the smoke owns.

    Returns:
        The sha that passed.

    Raises:
        SmokeError: At the first failed check.
    """
    sha = resolve_tip(repo, ref)
    copy = root / "specone"
    copy.mkdir()
    extract(repo, sha, copy)
    env = smoke_env(root)
    project = root / "project"
    make_project(project, env)
    argv = launcher_argv(copy)
    checks: list[tuple[list[str], Callable[[str], None]]] = [
        (["--version"], lambda out: check_version(copy, out, version)),
        (["init", "--tools", "claude,codex", "--json"], check_init),
        (["next"], lambda _out: None),
        (["validate", "--json"], check_validate),
    ]
    for args, check in checks:
        check(run_step(argv, args, project, env, timeout))
    check_manifests(copy, version)
    return sha


def _remove(path: Path) -> None:
    """Removes the temporary folder, including read-only files."""

    def retry(func: Callable[..., object], name: str, _exc: object) -> None:
        os.chmod(name, stat.S_IWRITE)
        func(name)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry)  # type: ignore[call-arg,unused-ignore]
    else:  # pragma: no cover - Python 3.11
        shutil.rmtree(path, onerror=retry)


def report(exc: SmokeError) -> None:
    """Prints the one-line failure and the output tail to stderr."""
    print(f"{PROG}: {exc}", file=sys.stderr)
    if exc.output:
        tail = exc.output.splitlines()[-TAIL_LINES:]
        print("\n".join(tail), file=sys.stderr)


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the smoke.

    Args:
        argv: Command-line arguments; `sys.argv[1:]` by default.

    Returns:
        0 passed, 1 a check failed, 2 setup error.
    """
    args = build_parser().parse_args(argv)
    if args.version is None:
        print(f"{PROG}: --version X.Y.Z is required", file=sys.stderr)
        return 2
    if not VERSION_RE.match(args.version):
        print(f"{PROG}: version {args.version!r} is not X.Y.Z", file=sys.stderr)
        return 2
    if args.timeout < 1:
        print(f"{PROG}: --timeout must be at least 1 second", file=sys.stderr)
        return 2
    repo = Path(args.repo).resolve()
    root = Path(tempfile.mkdtemp(prefix="specone-smoke-")).resolve()
    try:
        sha = smoke(repo, args.ref, args.version, args.timeout, root)
    except SmokeError as exc:
        report(exc)
        return exc.exit_code
    finally:
        _remove(root)
    print(f"{PROG}: ok, specone {args.version} from {args.ref} {sha[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
