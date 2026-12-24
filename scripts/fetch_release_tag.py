"""Fetch only the previous release tag for the upgrade tests (CI-FETCH-TAGS).

CI clones one commit and no tags. This script lists `origin`'s `v*` tags,
picks the previous release and fetches that one tag at depth 1, so
`git archive <tag>` works in the shallow clone. The rule (`pick`) is shared
with the upgrade tests, which load it from this file (CI-FETCH-TAGS-AC04).

Previous release: the newest `vX.Y.Z` tag whose version is not above `HEAD`'s
`__version__` and whose commit is not `HEAD`. Pre-release (`-`) tags and other
forms are ignored. Run from the repository root: `python scripts/fetch_release_tag.py`.
Standard library and `git` only.
"""

from __future__ import annotations

import re
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

VERSION_FILE = Path("plugin") / "cli" / "src" / "specone" / "__init__.py"
ATTEMPTS = 3
TIMEOUT_S = 60
PAUSE_S = 5  # between attempts, as actions/checkout waits before it retries
NO_TAG = "no previous v* release tag on origin"
TAG_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
VERSION_RE = re.compile(r'^__version__\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
CREDENTIALS_RE = re.compile(r"(://)[^/@\s]+@")

Runner = Callable[..., Any]
pause: Callable[[float], None] = time.sleep  # tests replace it


class ReleaseTagError(Exception):
    """A git step failed or the version file is unreadable."""


def parse_version(text: str) -> tuple[int, int, int] | None:
    """Returns `(major, minor, patch)` for `vX.Y.Z` or `X.Y.Z`, else `None`."""
    match = TAG_RE.fullmatch(text.strip())
    if match is None:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def pick(tags: Mapping[str, str], head_version: str, head_commit: str) -> str | None:
    """Picks the previous release (CI-FETCH-TAGS-AC02).

    Args:
        tags: Tag name to the commit it points to (peeled for annotated tags).
        head_version: `HEAD`'s `__version__`.
        head_commit: `HEAD`'s commit.

    Returns:
        The newest `vX.Y.Z` tag not above `head_version` and not on `HEAD`,
        or `None`.

    Raises:
        ReleaseTagError: When `head_version` is not `X.Y.Z`.
    """
    cap = parse_version(head_version)
    if cap is None:
        raise ReleaseTagError(f"__version__ {head_version!r} is not X.Y.Z")
    best: tuple[tuple[int, int, int], str] | None = None
    for name, commit in tags.items():
        version = parse_version(name) if name.startswith("v") else None
        if version is None or version > cap or commit == head_commit:
            continue
        if best is None or version > best[0]:
            best = (version, name)
    return best[1] if best else None


def remote_tags(listing: str) -> dict[str, str]:
    """Maps each tag of `git ls-remote --tags` output to its commit; `^{}` lines win."""
    tags: dict[str, str] = {}
    peeled: dict[str, str] = {}
    for line in listing.splitlines():
        sha, _, ref = line.partition("\t")
        if not ref.startswith("refs/tags/"):
            continue
        name = ref.removeprefix("refs/tags/")
        if name.endswith("^{}"):
            peeled[name.removesuffix("^{}")] = sha.strip()
        else:
            tags[name] = sha.strip()
    return {name: peeled.get(name, sha) for name, sha in tags.items()}


def head_version(root: Path) -> str:
    """Reads `__version__` from `plugin/cli/src/specone/__init__.py` under `root`."""
    path = root / VERSION_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ReleaseTagError(f"cannot read {VERSION_FILE.as_posix()}: {exc}") from exc
    match = VERSION_RE.search(text)
    if match is None:
        raise ReleaseTagError(f"no __version__ line in {VERSION_FILE.as_posix()}")
    return match.group(1)


def _mask(text: str) -> str:
    """Hides any `user:token@` in a URL of git's output."""
    return CREDENTIALS_RE.sub(r"\1***@", text.strip())


def run_git(
    args: Sequence[str],
    root: Path,
    step: str,
    *,
    runner: Runner = subprocess.run,
    env: Mapping[str, str] | None = None,
    tag: str | None = None,
    attempts: int = 1,
) -> str:
    """Runs `git <args>` up to `attempts` times, `PAUSE_S` apart; a timeout is a failed attempt.

    Returns:
        Stdout of the first successful attempt.

    Raises:
        ReleaseTagError: `git not found`, or the step, the tag and git's stderr.
    """
    stderr = ""
    for attempt in range(attempts):
        if attempt:
            pause(PAUSE_S)
        try:
            proc = runner(
                ["git", *args],
                cwd=root,
                env=dict(env) if env is not None else None,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_S,
                check=False,
            )
        except FileNotFoundError as exc:
            raise ReleaseTagError("git not found") from exc
        except subprocess.TimeoutExpired:
            stderr = f"timed out after {TIMEOUT_S} s"
            continue
        if proc.returncode == 0:
            return str(proc.stdout)
        stderr = str(proc.stderr or "") or f"exit {proc.returncode}"
    where = f" for {tag}" if tag else ""
    tries = f" after {attempts} attempts" if attempts > 1 else ""
    raise ReleaseTagError(f"{step} failed{tries}{where}: {_mask(stderr)}")


def head_commit(
    root: Path, env: Mapping[str, str] | None = None, runner: Runner = subprocess.run
) -> str:
    """Returns `HEAD`'s commit."""
    return run_git(["rev-parse", "HEAD"], root, "rev-parse", runner=runner, env=env).strip()


def local_tags(root: Path, env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Maps each local `v*` tag to its commit (peeled for annotated tags)."""
    out = run_git(
        [
            "for-each-ref",
            "--format=%(refname:strip=2) %(objectname) %(*objectname)",
            "refs/tags/v*",
        ],
        root,
        "for-each-ref",
        env=env,
    )
    tags: dict[str, str] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            tags[parts[0]] = parts[-1]
    return tags


def main(
    argv: Sequence[str] | None = None,
    root: Path | None = None,
    runner: Runner = subprocess.run,
) -> int:
    """Fetches the previous release tag; 0 when fetched or none fits, 1 on an error."""
    del argv  # no options
    where = root or Path.cwd()
    try:
        commit = head_commit(where, runner=runner)
        version = head_version(where)
        listing = run_git(
            ["ls-remote", "--tags", "origin", "v*"],
            where,
            "ls-remote",
            runner=runner,
            attempts=ATTEMPTS,
        )
        tag = pick(remote_tags(listing), version, commit)
        if tag is None:
            print(NO_TAG)
            return 0
        run_git(
            ["fetch", "--no-tags", "--depth=1", "origin", f"+refs/tags/{tag}:refs/tags/{tag}"],
            where,
            "fetch",
            runner=runner,
            tag=tag,
            attempts=ATTEMPTS,
        )
    except ReleaseTagError as exc:
        print(f"fetch_release_tag: {exc}", file=sys.stderr)
        return 1
    print(f"fetched {tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
