"""Local release check: the CI checks that can run before the release push (RELEASE-CHECK).

`release_check.py --bin BIN --py PY` (run by `make release-check`) first notes
the dirty paths of the working tree (`git status --porcelain`, once), then
runs seven parts one after another, each with its output in its own log file
in one new temp folder: `make check`, `make mass`, `make tool-check`, the
portable-skill and skill-release stale checks of `scripts/dist.py`, the
changelog check (`release_check.py --changelog`: every spec added since the
previous release tag and past implementing is named in `CHANGELOG.md`'s
`[Unreleased]` section or the section of `__version__`), and
`scripts/release_eval.py --check`, which reads the release's eval table
(RELEASE-EVAL-AC05; it starts no agent). Every part
runs even when an earlier one failed or could not start. At the end it prints
the failed parts' logs in full, one `<part>: ok|FAILED` line per part, and
last the dirty-tree warning (or why that check was skipped). It exits 1 when
any part failed; a dirty tree only warns. Ctrl-C stops the running part,
prints no summary and exits 130. The log folder is always deleted.
Standard library only.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

DIST_ENV = {"PYTHONPATH": "plugin/cli/src"}
SPECS_DIR = Path("specs") / "features"
# The states after `implementing` (specone.state.STATES), blocked and cancelled left out.
PAST_IMPLEMENTING = frozenset({"reviewing", "verifying", "done"})
STOP_SECONDS = 10

Part = tuple[str, list[str], "dict[str, str] | None"]


def parts(bin_dir: str, py: str) -> list[Part]:
    """Returns the seven parts in run order: (name, argv, extra environment or None).

    Args:
        bin_dir: The dev tools folder `make check` gets as `BIN=`.
        py: The Python every part gets as `PY=` or runs `scripts/dist.py` with.
    """
    return [
        ("check", ["make", "check", f"BIN={bin_dir}", f"PY={py}"], None),
        ("mass", ["make", "mass", f"PY={py}"], None),
        ("tool-check", ["make", "tool-check", f"PY={py}"], None),
        ("skills-stale", [py, "scripts/dist.py", "skills", "--check", "--repo", "."], DIST_ENV),
        ("releases-stale", [py, "scripts/dist.py", "releases", "--check", "--repo", "."], DIST_ENV),
        ("changelog", [py, "scripts/release_check.py", "--changelog"], None),
        ("release-eval", [py, "scripts/release_eval.py", "--check"], None),
    ]


def dirty_tree() -> str | None:
    """Returns the last line about the working tree, or None for a clean tree."""
    try:
        done = subprocess.run(
            ["git", "status", "--porcelain"],  # noqa: S607 (git from PATH, as in dist.py)
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
    except OSError as exc:
        return f"dirty-tree check skipped: git cannot run ({exc.strerror or exc})"
    if done.returncode != 0:
        lines = done.stderr.strip().splitlines()
        reason = lines[0] if lines else f"git status exited {done.returncode}"
        return f"dirty-tree check skipped: {reason}"
    paths = [line[3:] for line in done.stdout.splitlines() if line.strip()]
    if not paths:
        return None
    return (
        "warning: uncommitted or untracked files, so this run does not prove "
        f"the commit you will push: {', '.join(paths)}"
    )


def _tag_rule() -> Any:
    """Loads `scripts/fetch_release_tag.py`, whose rule picks the previous release tag."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        return importlib.import_module("fetch_release_tag")
    finally:
        sys.path.pop(0)


def changelog_text(text: str, version: str) -> str:
    """Returns the `[Unreleased]` section and the `[version]` section of a changelog."""
    keep = False
    kept: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            keep = line.startswith(("## [Unreleased]", f"## [{version}]"))
        elif keep:
            kept.append(line)
    return "\n".join(kept)


def added_specs(root: Path, tag: str, rule: Any) -> list[str]:
    """Returns the IDs of specs whose `spec.md` was added since `tag` and are past implementing."""
    listing = rule.run_git(
        ["diff", "--name-only", "--diff-filter=A", f"{tag}..HEAD", "--", SPECS_DIR.as_posix()],
        root,
        "list added specs",
    )
    found: list[str] = []
    for line in listing.splitlines():
        rel = Path(line.strip())
        if rel.name != "spec.md" or rel.parent.parent != SPECS_DIR:
            continue
        try:
            state = json.loads((root / rel.parent / "state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(state, dict) and state.get("state") in PAST_IMPLEMENTING:
            found.append(str(state.get("id") or rel.parent.name.upper()))
    return sorted(found)


def check_changelog(root: Path) -> int:
    """Fails when a spec added since the previous tag is not named in the changelog."""
    rule = _tag_rule()
    try:
        version = rule.head_version(root)
        tag = rule.pick(rule.local_tags(root), version, rule.head_commit(root))
        if tag is None:
            print("changelog: no previous v* release tag; nothing to compare")
            return 0
        specs = added_specs(root, tag, rule)
        text = changelog_text((root / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    except (rule.ReleaseTagError, OSError) as exc:
        print(f"changelog: {exc}")
        return 1
    missing = [s for s in specs if not re.search(rf"(?<![\w-]){re.escape(s)}(?![\w-])", text)]
    if missing:
        print(
            f"changelog: specs added since {tag} are not named in CHANGELOG.md "
            f"[Unreleased] or [{version}]: {', '.join(missing)}"
        )
        return 1
    return 0


def run_part(argv: list[str], extra: dict[str, str] | None, log: Path) -> bool:
    """Runs one part with its output in `log`; returns True when it exited 0.

    A part that cannot start fails, with the error in its log. On Ctrl-C the
    running part is stopped before KeyboardInterrupt goes on.
    """
    env = dict(os.environ)
    env.update(extra or {})
    with log.open("wb") as out:
        try:
            proc = subprocess.Popen(  # noqa: S603 (argv built by parts(), no shell)
                argv, stdout=out, stderr=subprocess.STDOUT, env=env
            )
        except OSError as exc:
            out.write(f"cannot start {argv[0]}: {exc}\n".encode())
            return False
        try:
            return proc.wait() == 0
        except KeyboardInterrupt:
            proc.terminate()
            try:
                proc.wait(timeout=STOP_SECONDS)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            raise


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the release check; returns the exit code."""
    parser = argparse.ArgumentParser(description="Run the release checks before the push.")
    parser.add_argument("--bin", default="", help="the dev tools folder (make BIN=)")
    parser.add_argument("--py", default="python3", help="the Python to run (make PY=)")
    parser.add_argument("--changelog", action="store_true", help="run only the changelog part")
    args = parser.parse_args(argv)
    if args.changelog:
        return check_changelog(Path.cwd())
    folder = Path(tempfile.mkdtemp(prefix="release-check-"))
    try:
        tree = dirty_tree()
        results: list[tuple[str, bool, Path]] = []
        for index, (name, command, extra) in enumerate(parts(args.bin, args.py)):
            log = folder / f"{index}-{name}.log"
            results.append((name, run_part(command, extra, log), log))
        for name, passed, log in results:
            if not passed:
                print(f"== {name} log ==")
                text = log.read_text(encoding="utf-8", errors="replace")
                print(text, end="" if text.endswith("\n") or not text else "\n")
        for name, passed, _ in results:
            print(f"{name}: {'ok' if passed else 'FAILED'}")
        if tree is not None:
            print(tree)
        sys.stdout.flush()
        return 0 if all(passed for _, passed, _ in results) else 1
    except KeyboardInterrupt:
        print("release-check: stopped", file=sys.stderr)
        return 130
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
