"""One paid eval run per release on the built dist (RELEASE-EVAL).

`release_eval.py --py PY` (run by `make release-eval`, owner only: it costs
money) reads `__version__`, finds that version's `## [X.Y.Z]` section of
`CHANGELOG.md`, builds the dist from `HEAD` (`scripts/dist.py build`), runs
the six release scenarios once each with the main model on
`build/dist/plugin`, and writes a `### Evals` table at the end of that
section, with the previous release's table beside it. A scenario that passed
in the previous table and fails now is a regression: the table is written
and the exit code is 1. A scenario the runner skipped (0 runs, for example
the Go scenario without `go` on PATH) reads `skipped`: neither a pass nor a
regression (GO-FIXTURE-AC05). A run that cannot finish (no section, a failed
build, a runner exit 2, Ctrl-C) leaves `CHANGELOG.md` unchanged and exits 2
(130 after Ctrl-C).

`release_eval.py --check` is the last part of `make release-check`: it starts
no agent and reads only the version, `CHANGELOG.md` and git. It fails when the
current section has no table, a row is `FAIL (regression)` or an acceptance
has no reason, or the table is stale (files under `plugin/`, other than
`plugin/cli/tests/`, changed after the commit it names). Only the owner
accepts a regression, by changing its result to `FAIL (accepted: <reason>)`
in `CHANGELOG.md`; this script never writes that. Standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SCENARIOS = [
    "evals/init/01-confirm-stack.toml",
    "evals/spec/05-valid-draft.toml",
    "evals/spec-review/01-po-review.toml",
    "evals/fix/01-new-owning-spec.toml",
    "evals/secure/01-no-spec-needed.toml",
    "evals/build/13-go-quick-lane.toml",
]
VERSION_FILE = "plugin/cli/src/specone/__init__.py"
DIST_PLUGIN = "build/dist/plugin"
MODEL = "main"
COLUMNS = ["Scenario", "Result", "Agent calls", "Previous result", "Previous calls"]
GIT = "git"
STOP_SECONDS = 10
VERSION_HEADING = re.compile(r"^## \[(?P<version>[^\]]+)\]")
EVALS_HEADING = "### Evals"
BUILT = re.compile(r"Built dist from (?P<commit>[0-9a-f]{7,40})\b")
ACCEPTED = re.compile(r"FAIL \(accepted: (?P<reason>.*)\)")
CELL_SPLIT = re.compile(r"(?<!\\)\|")


class EvalError(Exception):
    """The run cannot finish; CHANGELOG.md stays unchanged (exit 2)."""


# --- processes -------------------------------------------------------------------


def run(argv: list[str], env: dict[str, str] | None = None, capture: bool = False) -> Any:
    """Runs a command; returns (exit code, stdout when captured, else "").

    On Ctrl-C the child is stopped before KeyboardInterrupt goes on. A
    command that cannot start raises OSError.
    """
    full = dict(os.environ)
    full.update(env or {})
    proc = subprocess.Popen(  # noqa: S603 (argv built here, no shell)
        argv,
        stdout=subprocess.PIPE if capture else None,
        env=full,
        text=capture,
        encoding="utf-8" if capture else None,
        errors="replace" if capture else None,
    )
    try:
        out, _ = proc.communicate()
    except KeyboardInterrupt:
        proc.terminate()
        try:
            proc.wait(timeout=STOP_SECONDS)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        raise
    return proc.returncode, out or ""


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Runs git in `root`; raises OSError when git cannot run."""
    return subprocess.run(  # noqa: S603 (fixed git arguments)
        [GIT, *args],
        cwd=root,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )


def head_commit(root: Path) -> str:
    """The full `HEAD` commit; raises EvalError when git cannot name it."""
    try:
        done = git(root, "rev-parse", "--verify", "HEAD")
    except OSError as exc:
        raise EvalError(f"git cannot run ({exc.strerror or exc})") from exc
    if done.returncode != 0:
        raise EvalError(f"git cannot name HEAD: {done.stderr.strip() or done.returncode}")
    return done.stdout.strip()


# --- CHANGELOG -------------------------------------------------------------------


def current_version(root: Path) -> str:
    """`__version__` of the CLI; raises EvalError when it cannot be read."""
    try:
        text = (root / VERSION_FILE).read_text(encoding="utf-8")
    except OSError as exc:
        raise EvalError(f"cannot read {VERSION_FILE}: {exc.strerror or exc}") from exc
    found = re.search(r'__version__ = "([^"]+)"', text)
    if not found:
        raise EvalError(f"{VERSION_FILE} has no __version__")
    return found.group(1)


def sections(lines: list[str]) -> list[tuple[str, int, int]]:
    """(version, heading index, end index) of every `## [..]` section, in file order."""
    found: list[tuple[str, int, int]] = []
    for start, line in enumerate(lines):
        heading = VERSION_HEADING.match(line)
        if heading is None:
            continue
        end = next(
            (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines)
        )
        found.append((heading.group("version"), start, end))
    return found


def evals_block(lines: list[str], start: int, end: int) -> tuple[int, int] | None:
    """(first, end) line indexes of the `### Evals` subsection in a section, or None."""
    for index in range(start + 1, end):
        if lines[index].strip() == EVALS_HEADING:
            stop = end
            for later in range(index + 1, end):
                if lines[later].startswith("### ") or lines[later].startswith("## "):
                    stop = later
                    break
            return index, stop
    return None


def cells(line: str) -> list[str]:
    """The cells of one Markdown table line."""
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") and not inner.endswith("\\|") else inner
    return [cell.strip() for cell in CELL_SPLIT.split(inner)]


def read_table(block: list[str]) -> dict[str, dict[str, str]] | None:
    """Scenario -> its row (column -> cell); None when the table cannot be read."""
    rows = [line for line in block if line.strip().startswith("|")]
    if not rows:
        return None
    header = cells(rows[0])
    if "Scenario" not in header or "Result" not in header:
        return None
    body = [
        cells(line)
        for line in rows[1:]
        if not re.fullmatch(r"[\s|:-]*", line)  # the separator row
    ]
    if not body:
        return None
    table: dict[str, dict[str, str]] = {}
    for row in body:
        item = {name: row[i] if i < len(row) else "" for i, name in enumerate(header)}
        table[item["Scenario"]] = item
    return table


def label(path: str) -> str:
    """`evals/init/01-confirm-stack.toml` -> `init/01-confirm-stack`."""
    parts = Path(path).with_suffix("").parts
    return "/".join(parts[-2:])


def previous_table(
    lines: list[str], all_sections: list[tuple[str, int, int]], current: int
) -> dict[str, dict[str, str]]:
    """The nearest older `### Evals` table (empty when none or unreadable)."""
    for version, start, end in all_sections[current + 1 :]:
        block = evals_block(lines, start, end)
        if block is None:
            continue
        table = read_table(lines[block[0] : block[1]])
        if table is None:
            print(
                f"warning: the Evals table of {version} cannot be read; "
                "compared with no previous table",
                file=sys.stderr,
            )
            return {}
        return table
    return {}


# --- run mode --------------------------------------------------------------------


def parse_report(out: str) -> list[dict[str, Any]]:
    """The runner's scenario rows; raises EvalError when they are not as expected."""
    try:
        report = json.loads(out)
        rows = report["scenarios"]
    except (ValueError, KeyError, TypeError) as exc:
        raise EvalError("the runner's output is not the expected JSON") from exc
    if not isinstance(rows, list) or len(rows) != len(SCENARIOS):
        raise EvalError(
            f"the runner reported {len(rows) if isinstance(rows, list) else 0} scenarios, "
            f"not {len(SCENARIOS)}"
        )
    for row in rows:
        if not isinstance(row, dict) or not all(
            isinstance(row.get(key), int) for key in ("runs", "passed", "agent_calls")
        ):
            raise EvalError("the runner's output is not the expected JSON")
    return rows


def build_table(
    commit: str, rows: list[dict[str, Any]], previous: dict[str, dict[str, str]]
) -> tuple[list[str], bool]:
    """The new `### Evals` lines and whether a scenario regressed."""
    lines = [
        EVALS_HEADING,
        "",
        f"Built dist from {commit[:12]}, 1 run per scenario, model {MODEL}.",
        "",
        "| " + " | ".join(COLUMNS) + " |",
        "|" + "---|" * len(COLUMNS),
    ]
    regressed = False
    for path, row in zip(SCENARIOS, rows, strict=True):
        name = label(path)
        passed = row["runs"] > 0 and row["passed"] == row["runs"]
        before = previous.get(name, {})
        prev_result = before.get("Result") or "-"
        prev_calls = before.get("Agent calls") or "-"
        result = "pass" if passed else "FAIL"
        if row["runs"] == 0:  # skipped by the runner: no pass, no regression (GO-FIXTURE-AC05)
            result = "skipped"
        elif not passed and prev_result == "pass":
            result = "FAIL (regression)"
            regressed = True
        lines.append(f"| {name} | {result} | {row['agent_calls']} | {prev_result} | {prev_calls} |")
    return lines, regressed


def write_atomic(path: Path, text: str) -> None:
    """Replaces a file in one step, so a stop never leaves it half written."""
    fd, tmp = tempfile.mkstemp(prefix=".changelog-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as out:
            out.write(text)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def run_eval(root: Path, py: str) -> int:
    """The run mode; returns 0 or 1, raises EvalError (exit 2)."""
    version = current_version(root)
    path = root / "CHANGELOG.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EvalError(f"cannot read CHANGELOG.md: {exc.strerror or exc}") from exc
    lines = text.splitlines()
    all_sections = sections(lines)
    found = [i for i, (v, _s, _e) in enumerate(all_sections) if v == version]
    if not found:
        raise EvalError(
            f"CHANGELOG.md has no ## [{version}] section; run make release VERSION={version} first"
        )
    commit = head_commit(root)
    env = {"PYTHONPATH": "plugin/cli/src"}
    try:
        code, _ = run([py, "scripts/dist.py", "build", "--repo", "."], env=env)
    except OSError as exc:
        raise EvalError(f"the dist build cannot start: {exc}") from exc
    if code != 0:
        raise EvalError(f"the dist build failed (exit {code})")
    argv = [
        py,
        "evals/agent/runner.py",
        "--runs",
        "1",
        "--model-main",
        "--json",
        "--plugin-dir",
        DIST_PLUGIN,
        *SCENARIOS,
    ]
    try:
        code, out = run(argv, capture=True)
    except OSError as exc:
        raise EvalError(f"the eval runner cannot start: {exc}") from exc
    if code not in (0, 1):
        raise EvalError(
            f"the eval runner exited {code} (for example claude is not installed); "
            "see its message above"
        )
    rows = parse_report(out)
    # Read again: the CHANGELOG is only replaced from its state after the run.
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EvalError(f"cannot read CHANGELOG.md: {exc.strerror or exc}") from exc
    lines = text.splitlines()
    all_sections = sections(lines)
    index = next((i for i, s in enumerate(all_sections) if s[0] == version), None)
    if index is None:
        raise EvalError(f"CHANGELOG.md lost its ## [{version}] section during the run")
    previous = previous_table(lines, all_sections, index)
    new_block, regressed = build_table(commit, rows, previous)
    _version, start, end = all_sections[index]
    body = lines[start + 1 : end]
    old = evals_block(lines, start, end)
    if old is not None:
        first, stop = old[0] - start - 1, old[1] - start - 1
        body = body[:first] + body[stop:]
    trailing = 0
    while trailing < len(body) and not body[len(body) - 1 - trailing].strip():
        trailing += 1
    content = body[: len(body) - trailing]
    blanks = body[len(body) - trailing :] or ([""] if end < len(lines) else [])
    new_body = [*content, *([""] if content else []), *new_block, *blanks]
    out_lines = [*lines[: start + 1], *new_body, *lines[end:]]
    write_atomic(path, "\n".join(out_lines) + ("\n" if text.endswith("\n") else ""))
    print(f"release-eval: wrote the Evals table of {version} to CHANGELOG.md")
    if regressed:
        print(
            "release-eval: a scenario that passed in the previous release fails now "
            "(FAIL (regression)); fix it and run make release-eval again, "
            "or the owner accepts it"
        )
        return 1
    return 0


# --- check mode ------------------------------------------------------------------


# The dist is built from plugin/; the CLI tests are not shipped (amended AC05).
STALE_PATHS = ("plugin/", ":(exclude)plugin/cli/tests/")


def stale_reason(root: Path, commit: str | None) -> str | None:
    """Why the table is stale, or None when it is fresh."""
    if commit is None:
        return "its header line names no commit"
    try:
        known = git(root, "merge-base", "--is-ancestor", commit, "HEAD")
        if known.returncode != 0:
            return f"commit {commit} is not in the history of HEAD"
        changed = git(root, "diff", "--name-only", commit, "HEAD", "--", *STALE_PATHS)
    except OSError as exc:
        return f"git cannot run ({exc.strerror or exc})"
    if changed.returncode != 0:
        return f"git diff failed: {changed.stderr.strip() or changed.returncode}"
    files = [line for line in changed.stdout.splitlines() if line.strip()]
    if files:
        shown = ", ".join(files[:5]) + (f" and {len(files) - 5} more" if len(files) > 5 else "")
        return f"files under plugin/ (not plugin/cli/tests/) changed since {commit}: {shown}"
    return None


def check(root: Path) -> int:
    """The release-check part; returns 0 or 1."""
    try:
        version = current_version(root)
        text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    except EvalError as exc:
        print(f"release-eval: {exc}")
        return 1
    except OSError as exc:
        print(f"release-eval: cannot read CHANGELOG.md: {exc.strerror or exc}")
        return 1
    lines = text.splitlines()
    all_sections = sections(lines)
    found = [s for s in all_sections if s[0] == version]
    if not found:
        print(
            f"release-eval: CHANGELOG.md has no ## [{version}] section; "
            f"run make release VERSION={version}"
        )
        return 1
    _v, start, end = found[0]
    block = evals_block(lines, start, end)
    if block is None:
        print(
            f"release-eval: the {version} section has no ### Evals table; "
            "the owner runs make release-eval"
        )
        return 1
    problems: list[str] = []
    table = read_table(lines[block[0] : block[1]])
    if table is None:
        problems.append("the Evals table cannot be read; the owner runs make release-eval")
        table = {}
    for name, row in table.items():
        result = row.get("Result", "")
        accepted = ACCEPTED.fullmatch(result)
        if result == "FAIL (regression)":
            problems.append(
                f"unaccepted regression: {name}; fix it and the owner runs make release-eval, "
                "or the owner accepts it as FAIL (accepted: <reason>)"
            )
        elif accepted and not accepted.group("reason").strip():
            problems.append(
                f"the acceptance of {name} has no reason; "
                "the owner writes FAIL (accepted: <reason>)"
            )
    header = next(
        (BUILT.search(line) for line in lines[block[0] : block[1]] if BUILT.search(line)), None
    )
    reason = stale_reason(root, header.group("commit") if header else None)
    if reason is not None:
        problems.append(f"the Evals table is stale: {reason}; the owner runs make release-eval")
    for problem in problems:
        print(f"release-eval: {problem}")
    if problems:
        return 1
    print(f"release-eval: the Evals table of {version} is fresh with no unaccepted regression")
    return 0


def main(argv: Sequence[str] | None = None, root: Path | None = None) -> int:
    """Runs the eval (or with --check, the release-check part); returns the exit code."""
    parser = argparse.ArgumentParser(
        description="Run the six release eval scenarios on the built dist "
        "(owner only; costs money)."
    )
    parser.add_argument("--py", default="python3", help="the Python to run (make PY=)")
    parser.add_argument(
        "--check", action="store_true", help="read the table only (the release-check part)"
    )
    args = parser.parse_args(argv)
    folder = root if root is not None else Path.cwd()
    if args.check:
        return check(folder)
    try:
        return run_eval(folder, args.py)
    except EvalError as exc:
        print(f"release-eval: {exc}; CHANGELOG.md is unchanged", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("release-eval: stopped; CHANGELOG.md is unchanged", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
