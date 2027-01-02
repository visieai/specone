"""Prepares a release: `make release VERSION=X.Y.Z` (MAKE-RELEASE).

Checks first (clean tree, a plain `X.Y.Z` higher than the current version, a
non-empty `## [Unreleased]`), then updates the six version places, runs
`scripts/dist.py releases`, moves the CHANGELOG's Unreleased section under the
new version with its compare link and replaces the previous release tag in the
docs. It never commits, tags or pushes. Standard library only.

Exit codes: 0 done, 1 refused or a step failed.
"""

from __future__ import annotations

import argparse
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

SEMVER = re.compile(r"(\d+)\.(\d+)\.(\d+)", re.ASCII)
CURRENT = "plugin/cli/src/specone/__init__.py"
# (file, line pattern with a `{old}` slot; group 1 is kept, the version is replaced)
VERSION_PLACES = {
    "plugin/.claude-plugin/plugin.json": r'("version": ")%s(")',
    "plugin/cli/pyproject.toml": r'(?m)(^version = ")%s(")',
    CURRENT: r'(__version__ = ")%s(")',
    "review/pyproject.toml": r'(?m)(^version = ")%s(")',
    "review/src/specone_review/__init__.py": r'(__version__ = ")%s(")',
    "plugin/integrations/speckit/extension.yml": r'(?m)(^  version: ")%s(")',
}
# Docs that name the latest release tag; history files keep the old tags.
DOC_FILES = (
    "README.md",
    "CONTRIBUTING.md",
    "docs/install.md",
    "docs/contract.md",
    "docs/troubleshooting.md",
    "plugin/cli/README.md",
    "review/README.md",
)


class ReleaseError(Exception):
    """A refused release or a failed step."""


def parse(version: str) -> tuple[int, int, int]:
    """Parses `X.Y.Z`.

    Args:
        version: The text.

    Returns:
        The three numbers.

    Raises:
        ReleaseError: When it is not a plain `X.Y.Z`.
    """
    m = SEMVER.fullmatch(version)
    if not m:
        raise ReleaseError(f"version {version!r} is not X.Y.Z (for example 1.2.3)")
    a, b, c = m.groups()
    return int(a), int(b), int(c)


def read(root: Path, rel: str) -> str:
    """Reads a repository file as UTF-8 text."""
    return (root / rel).read_text(encoding="utf-8")


def plan(root: Path, version: str) -> dict[str, str]:
    """Checks every precondition and builds the new text of each file.

    Args:
        root: The repository.
        version: The new version.

    Returns:
        Relative path to new content; nothing is written.

    Raises:
        ReleaseError: When the input or a file is not right.
    """
    new = parse(version)
    status = subprocess.run(  # noqa: S603
        ["git", "-C", str(root), "status", "--porcelain"],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )
    if status.returncode != 0:
        raise ReleaseError(f"{root} is not a git repository")
    if status.stdout.strip():
        raise ReleaseError("the working tree is not clean; commit or stash first")
    m = re.search(r'__version__ = "([^"]+)"', read(root, CURRENT))
    if not m:
        raise ReleaseError(f"no __version__ in {CURRENT}")
    old = m.group(1)
    if new <= parse(old):
        raise ReleaseError(f"version {version} is not higher than the current {old}")
    log = read(root, "CHANGELOG.md")
    section = re.search(r"(?ms)^## \[Unreleased\][ \t]*\n(.*?)(?=^## \[|\Z)", log)
    if not section or not section.group(1).strip():
        raise ReleaseError("CHANGELOG.md has an empty `## [Unreleased]` section")
    out: dict[str, str] = {}
    for rel, pattern in VERSION_PLACES.items():
        text, n = re.subn(pattern % re.escape(old), rf"\g<1>{version}\g<2>", read(root, rel))
        if n != 1:
            raise ReleaseError(f"{rel}: expected one version line {old}, found {n}")
        out[rel] = text
    today = datetime.date.today().isoformat()
    head, body = log[: section.start()], log[section.end(1) :]
    body = re.sub(
        r"(?m)^\[Unreleased\]: (\S+/compare/)v[\d.]+\.\.\.HEAD$",
        rf"[Unreleased]: \g<1>v{version}...HEAD\n[{version}]: \g<1>v{old}...v{version}",
        body,
    )
    out["CHANGELOG.md"] = (
        f"{head}## [Unreleased]\n\n## [{version}] - {today}\n\n"
        f"{section.group(1).strip(chr(10))}\n\n{body}"
    )
    tag = re.compile(rf"v{re.escape(old)}(?![\d.]*\d)")
    for rel in DOC_FILES:
        if not (root / rel).is_file():
            continue
        text = tag.sub(f"v{version}", read(root, rel))
        if rel == "README.md":
            text = text.replace(f"version {old},", f"version {version},")
        out[rel] = text
    return out


def run(root: Path, version: str) -> None:
    """Prepares the release files.

    Args:
        root: The repository.
        version: The new version.

    Raises:
        ReleaseError: When refused (nothing written) or `dist.py` fails.
    """
    files = plan(root, version)
    for rel, text in files.items():
        (root / rel).write_text(text, encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(root / "plugin/cli/src")}
    done = subprocess.run(  # noqa: S603
        [sys.executable, str(root / "scripts/dist.py"), "releases", "--repo", str(root)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise ReleaseError(f"scripts/dist.py releases failed:\n{done.stdout}{done.stderr}")


def main(argv: list[str] | None = None) -> int:
    """Runs the command.

    Args:
        argv: Arguments; defaults to `sys.argv[1:]`.

    Returns:
        The exit code.
    """
    ap = argparse.ArgumentParser(description="Prepare a release (no commit, tag or push).")
    ap.add_argument("version", help="the new version, X.Y.Z")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = ap.parse_args(argv)
    try:
        run(args.root.resolve(), args.version)
    except (ReleaseError, OSError) as exc:
        print(f"release: {exc}", file=sys.stderr)
        return 1
    print(f"release {args.version} prepared: review `git diff`, then commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
