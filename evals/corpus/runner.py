#!/usr/bin/env python3
"""Read-only corpus run over real repositories (QA-MASS-AC02).

Network mode reads `evals/corpus/repos.toml`, prints the list and its size,
and clones only after approval (`--yes`, or `yes` typed on a terminal; a
pipe without `--yes` exits 2 and clones nothing). Each repository is
shallow-cloned at its pinned sha into one temporary folder (`git init`,
`git fetch --depth 1 origin <sha>`, `git checkout FETCH_HEAD`) with hooks
off, no submodules and no LFS objects.

Local mode (`--local PATH`) needs no network and no approval: each folder is
copied into the temporary folder first, without `.git`, dependency and
build folders, files over 5 MB and secret files (the CLI denylist), so a
secret file is never opened and the source folder is never written.

In each copy `specone stack detect`, `specone init --dry-run` and `specone
validate` run with `--json` in a subprocess. The report records each crash
(as the fixture matrix defines it), each command's time, the detected
languages and kinds (compared with the list's `ecosystem` and `kind`; a
difference is recorded, never a failure), and every file that changed (a
stat snapshot before and after, which opens no file). The run passes only
with zero crashes and zero changed files. The temporary folder is deleted
unless `--keep` is given. Standard library only.

Usage:
    python3 evals/corpus/runner.py [--repo NAME]... [--yes] [--keep] [--json]
    python3 evals/corpus/runner.py --local PATH [--local PATH]... [--json]

Exit codes: 0 pass, 1 a crash or a changed file, 2 usage error or no approval.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

REPO = Path(__file__).resolve().parents[2]
REPOS_FILE = Path(__file__).resolve().parent / "repos.toml"
CLI_SRC = REPO / "plugin" / "cli" / "src"
MASS_RUNNER = REPO / "evals" / "mass" / "runner.py"
COMMANDS: tuple[tuple[str, ...], ...] = (("stack", "detect"), ("init", "--dry-run"), ("validate",))
SKIP_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".next",
        "dist",
        "build",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".turbo",
        ".cache",
        "coverage",
    }
)
MAX_FILE_BYTES = 5_000_000
GIT = shutil.which("git") or "git"
GIT_TIMEOUT_S = 600


def _load_mass_runner() -> ModuleType:
    """Imports `evals/mass/runner.py` (subprocess runs and crash checks)."""
    name = "specone_mass_runner"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, MASS_RUNNER)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {MASS_RUNNER}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


MASS = _load_mass_runner()
if str(CLI_SRC) not in sys.path:
    sys.path.insert(0, str(CLI_SRC))
from specone.secrets import is_secret  # noqa: E402 (needs CLI_SRC on sys.path)


class UsageError(Exception):
    """A bad argument (exit 2)."""


REPO_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def load_repos(path: Path) -> list[dict[str, Any]]:
    """Reads the `[[repo]]` tables of a repos file."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return [dict(r) for r in data.get("repo", [])]


def check_repos(repos: Sequence[dict[str, Any]], allow_file: bool) -> None:
    """Refuses repo entries that could escape the temp folder or steer git.

    A name is one plain folder name (not `.` or `..`), the pin is 40 hex
    characters (never a git option), and the URL is `https://` (`file://`
    only with `--allow-file-urls`, for tests).

    Args:
        repos: The repo entries.
        allow_file: Whether `file://` URLs are allowed.

    Raises:
        UsageError: An entry has a bad field.
    """
    schemes = ("https://", "file://") if allow_file else ("https://",)
    for r in repos:
        name, sha, url = r.get("name"), r.get("sha"), r.get("url")
        if not isinstance(name, str) or not REPO_NAME_RE.match(name) or name in {".", ".."}:
            raise UsageError(f"bad repo name: {name!r}")
        if not isinstance(sha, str) or not SHA_RE.match(sha):
            raise UsageError(f"{name}: sha must be 40 hex characters")
        if not isinstance(url, str) or not url.startswith(schemes):
            raise UsageError(f"{name}: url must start with {' or '.join(schemes)}")


def _git_env() -> dict[str, str]:
    """Git environment: no prompts, no LFS downloads, no user or system config."""
    env = dict(os.environ)
    env.update(
        {
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_LFS_SKIP_SMUDGE": "1",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
    )
    return env


def clone(url: str, sha: str, dest: Path, hooks: Path, allow_file: bool = False) -> str | None:
    """Shallow-clones one commit; returns an error line, or None when it worked.

    Only the `https` protocol is allowed (`file` too with `allow_file`), so
    a URL such as `ext::...` never runs a command.

    Args:
        url: The clone URL.
        sha: The pinned commit.
        dest: The new folder.
        hooks: An empty folder used as `core.hooksPath`, so no hook runs.
        allow_file: Also allow `file://` URLs (tests).
    """
    dest.mkdir(parents=True)
    protocols = ["-c", "protocol.allow=never", "-c", "protocol.https.allow=always"]
    if allow_file:
        protocols += ["-c", "protocol.file.allow=always"]
    base = [
        GIT,
        "-C",
        str(dest),
        *protocols,
        "-c",
        f"core.hooksPath={hooks}",
        "-c",
        "core.symlinks=true",
    ]
    steps = [
        [GIT, "init", "-q", str(dest)],
        [*base, "remote", "add", "origin", url],
        [
            *base,
            "fetch",
            "-q",
            "--depth",
            "1",
            "--no-tags",
            "--no-recurse-submodules",
            "origin",
            sha,
        ],
        [*base, "-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD"],
    ]
    for argv in steps:
        try:
            proc = subprocess.run(  # noqa: S603 (fixed argv, no shell)
                argv,
                capture_output=True,
                text=True,
                env=_git_env(),
                timeout=GIT_TIMEOUT_S,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return f"{argv[-2]} timed out"
        if proc.returncode != 0:
            return (proc.stderr.strip().splitlines() or ["git failed"])[-1]
    return None


def copy_tree(src: Path, dest: Path) -> dict[str, int]:
    """Copies a local folder for a read-only run, never opening a secret file.

    Skips `SKIP_DIRS`, secret names, and files over `MAX_FILE_BYTES`;
    symlinks are copied as links and never followed.

    Args:
        src: The folder to copy (only read).
        dest: The new folder.

    Returns:
        Counts of skipped entries by reason: `secret`, `folder`, `large`.
    """
    skipped = {"secret": 0, "folder": 0, "large": 0}
    for top, dirs, files in os.walk(src):
        rel = Path(top).relative_to(src)
        (dest / rel).mkdir(parents=True, exist_ok=True)
        keep = []
        for name in sorted(dirs):
            path = Path(top) / name
            if path.is_symlink():
                os.symlink(os.readlink(path), dest / rel / name)
            elif name in SKIP_DIRS:
                skipped["folder"] += 1
            elif is_secret(name):
                skipped["secret"] += 1
            else:
                keep.append(name)
        dirs[:] = keep
        for name in sorted(files):
            path = Path(top) / name
            if is_secret(name):
                skipped["secret"] += 1
                continue
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                os.symlink(os.readlink(path), dest / rel / name)
            elif not stat.S_ISREG(info.st_mode):
                continue
            elif info.st_size > MAX_FILE_BYTES:
                skipped["large"] += 1
            else:
                shutil.copy2(path, dest / rel / name)
    return skipped


def snapshot(root: Path) -> dict[str, tuple[int, int, int]]:
    """Maps each path under root (outside `.git`) to (size, mtime_ns, mode), via lstat only."""
    found: dict[str, tuple[int, int, int]] = {}
    for top, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in [*dirs, *files]:
            path = Path(top) / name
            info = path.lstat()
            found[path.relative_to(root).as_posix()] = (
                info.st_size if not stat.S_ISDIR(info.st_mode) else 0,
                info.st_mtime_ns if not stat.S_ISDIR(info.st_mode) else 0,
                info.st_mode,
            )
    return found


def _changed(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """Paths added, removed or changed between two snapshots, sorted."""
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def _depth(root: Path) -> int | None:
    """The number of commits in a clone, or None without git history."""
    if not (root / ".git").exists():
        return None
    proc = subprocess.run(  # noqa: S603 (fixed argv, no shell)
        [GIT, "-C", str(root), "rev-list", "--count", "HEAD"],
        capture_output=True,
        text=True,
        env=_git_env(),
        check=False,
    )
    return int(proc.stdout.strip()) if proc.returncode == 0 else None


def check_repo(
    name: str, source: str, root: Path, expected: dict[str, Any], cli_src: Path
) -> dict[str, Any]:
    """Runs the three commands on one copy and returns its report entry.

    Args:
        name: The repo name.
        source: The URL or local path, for the report.
        root: The clone or copy.
        expected: The repos.toml entry (`ecosystem`, `kind`), may be empty.
        cli_src: The folder that holds the `specone` package.
    """
    before = snapshot(root)
    commands = []
    detected: dict[str, Any] = {"apps": 0, "languages": [], "kinds": [], "depth": _depth(root)}
    for argv in COMMANDS:
        run = MASS.run_specone(root, list(argv), name, cli_src)
        commands.append(
            {
                "command": run.label,
                "exit_code": run.exit_code,
                "seconds": round(run.seconds, 3),
                "crash": MASS.crash_reasons(run),
            }
        )
        payload = MASS._payload(run)
        if argv[0] == "stack" and payload and isinstance(payload.get("apps"), list):
            apps = [a for a in payload["apps"] if isinstance(a, dict)]
            detected["apps"] = len(apps)
            detected["languages"] = sorted({str(a.get("language")) for a in apps})
            detected["kinds"] = sorted({str(a.get("kind")) for a in apps})
    mismatches = []
    eco, kind = expected.get("ecosystem"), expected.get("kind")
    if eco and eco not in detected["languages"]:
        mismatches.append(f"ecosystem: expected {eco}, found {detected['languages']}")
    if kind and kind not in detected["kinds"]:
        mismatches.append(f"kind: expected {kind}, found {detected['kinds']}")
    return {
        "name": name,
        "source": source,
        "clone_failed": False,
        "error": None,
        "commands": commands,
        "changed": _changed(before, snapshot(root)),
        "detected": detected,
        "mismatches": mismatches,
    }


def _failed_entry(name: str, source: str, error: str) -> dict[str, Any]:
    """The report entry of a repo that could not be cloned."""
    return {
        "name": name,
        "source": source,
        "clone_failed": True,
        "error": error,
        "commands": [],
        "changed": [],
        "detected": {"apps": 0, "languages": [], "kinds": [], "depth": None},
        "mismatches": [],
    }


def approved(repos: Sequence[dict[str, Any]], yes: bool) -> bool:
    """Prints the clone list and asks for approval (every run).

    Args:
        repos: The entries to clone.
        yes: `--yes` was given.

    Returns:
        True when cloning may start.
    """
    size = sum(float(r.get("size_mb") or 0) for r in repos)
    for r in repos:
        print(f"  {r['name']}  {r['url']} @ {str(r['sha'])[:12]}  ({r.get('size_mb', '?')} MB)")
    print(
        f"{len(repos)} repositories, about {size:g} MB of full history (depth-1 clones are smaller)"
    )
    if yes:
        return True
    if not sys.stdin.isatty():
        print("error: not approved; run again with --yes after checking the list", file=sys.stderr)
        return False
    return input("Clone these repositories now? Type yes: ").strip() == "yes"


def _print_text(report: dict[str, Any]) -> None:
    """Prints one line per repo and the summary."""
    for item in report["repos"]:
        if item["clone_failed"]:
            print(f"CLONE-FAILED {item['name']}: {item['error']}")
            continue
        for c in item["commands"]:
            for reason in c["crash"]:
                print(f"CRASH {item['name']}: {c['command']}: {reason}")
        if item["changed"]:
            print(f"CHANGED {item['name']}: {', '.join(item['changed'][:10])}")
        times = ", ".join(
            f"{c['command'].removeprefix('specone ')} {c['seconds']}s" for c in item["commands"]
        )
        extra = f"; {'; '.join(item['mismatches'])}" if item["mismatches"] else ""
        print(f"ok   {item['name']}: {times}{extra}")
    print(
        f"corpus: {len(report['repos'])} repos, {report['crashes']} crashes, "
        f"{report['changed']} changed, {report['clone_failed']} clone failures"
    )


def main(argv: Sequence[str] | None = None, cli_src: Path = CLI_SRC) -> int:
    """Runs the corpus and prints the report.

    Args:
        argv: The arguments (default `sys.argv[1:]`).
        cli_src: The folder that holds the `specone` package (tests pass a fake).

    Returns:
        0 pass, 1 crash or changed file, 2 usage error or no approval.
    """
    parser = argparse.ArgumentParser(description="Read-only corpus run (QA-MASS-AC02).")
    parser.add_argument("--repos-file", default=str(REPOS_FILE), help="the repo list")
    parser.add_argument("--repo", action="append", default=[], help="only this repo (repeat)")
    parser.add_argument("--local", action="append", default=[], help="a local folder (no network)")
    parser.add_argument("--yes", action="store_true", help="approve the network clones")
    parser.add_argument("--keep", action="store_true", help="keep the temporary folder")
    parser.add_argument("--workdir", default=None, help="parent of the temporary folder")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument(
        "--allow-file-urls", action="store_true", help="also allow file:// URLs (tests only)"
    )
    args = parser.parse_args(argv)
    try:
        if args.local:
            locals_ = [Path(p).resolve() for p in args.local]
            missing = [str(p) for p in locals_ if not p.is_dir()]
            if missing:
                raise UsageError(f"not a folder: {', '.join(missing)}")
            repos: list[dict[str, Any]] = []
        else:
            repos = load_repos(Path(args.repos_file))
            check_repos(repos, args.allow_file_urls)
            names = {r["name"] for r in repos}
            unknown = sorted(set(args.repo) - names)
            if unknown:
                raise UsageError(f"unknown repo: {', '.join(unknown)}")
            repos = [r for r in repos if not args.repo or r["name"] in args.repo]
    except (UsageError, OSError, tomllib.TOMLDecodeError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    if not args.local:
        # With --json the list goes to stderr, so stdout stays one JSON document.
        quiet = contextlib.redirect_stdout(sys.stderr) if args.json else contextlib.nullcontext()
        with quiet:
            ok = approved(repos, args.yes)
        if not ok:
            return 2
    tmp = Path(tempfile.mkdtemp(prefix="specone-corpus-", dir=args.workdir))
    entries: list[dict[str, Any]] = []
    try:
        hooks = tmp / ".no-hooks"
        hooks.mkdir()
        if args.local:
            for index, path in enumerate(locals_):
                dest = tmp / "local" / str(index) / path.name  # one folder per --local
                copy_tree(path, dest)
                entries.append(check_repo(path.name, str(path), dest, {}, cli_src))
        for r in repos:
            dest = tmp / r["name"]
            error = clone(r["url"], r["sha"], dest, hooks, args.allow_file_urls)
            if error:
                entries.append(_failed_entry(r["name"], r["url"], error))
                continue
            entries.append(check_repo(r["name"], r["url"], dest, r, cli_src))
    finally:
        if args.keep:
            print(f"kept: {tmp}", file=sys.stderr)
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    crashes = sum(1 for e in entries for c in e["commands"] if c["crash"])
    changed = sum(1 for e in entries if e["changed"])
    report = {
        "schema": "specone.corpus-run/1",
        "ok": crashes == 0 and changed == 0,
        "repos": entries,
        "crashes": crashes,
        "changed": changed,
        "clone_failed": sum(1 for e in entries if e["clone_failed"]),
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_text(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
