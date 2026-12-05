#!/usr/bin/env python3
"""Prove every A/B task is fair (QA-MASS-AC06, plan G.1).

    python3 evals/ab/verify.py [--workdir DIR] [--task APP/NN-SLUG]... [--jobs 4] [--json OUT]

For each task, in fresh copies of the app inside --workdir (nothing under
evals/ab/ changes):

1. The task files are complete: `task.md`, `answers.toml`, `scope.toml`
   (with a known `type`), `hidden/` and `reference/`.
2. Base copy (the app plus the task's `setup/`): the app's own tests pass and
   the hidden tests fail.
3. Reference copy (base plus `reference/`): the hidden tests pass and the
   app's own tests still pass.
4. A task with `[setup] states` (specs already approved or done before the
   run): `specone init` and the state moves succeed on a base copy (what
   side B starts from), and `specone validate` finds no error there (a
   drift task excepted: its errors are what the run must catch).

Exit code 0 only when every task verifies. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

AB_ROOT = Path(__file__).resolve().parent
REPO = AB_ROOT.parents[1]
CLI_SRC = REPO / "plugin" / "cli" / "src"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules", ".DS_Store")
# Task types of plan G.1.
TYPES = (
    "short",
    "medium",
    "long",
    "bugfix-spec",
    "bugfix-nospec",
    "change-request",
    "security",
    "vague",
    "interrupted",
    "inconsistent",
    "drift",
    "series",
)
# Test files under evals/ab must not cite AC IDs the repo does not define, so
# setup and reference files write `{AC:BOOK-CANCEL-01}`; copies get
# `BOOK-CANCEL-AC01`.
AC_PLACEHOLDER = re.compile(r"\{AC:([A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*)-(\d{2,3})\}")


# --- apps and tests ----------------------------------------------------------------


def is_python(app: str) -> bool:
    """Python apps end in `-py`, Node apps in `-node`."""
    return app.endswith("-py")


def test_dir(app: str) -> str:
    """The app's test folder: `tests` (Python) or `test` (Node)."""
    return "tests" if is_python(app) else "test"


def is_hidden(name: str) -> bool:
    """Hidden test files: `test_hidden_*.py` or `hidden-*.test.js`."""
    return name.startswith(("test_hidden_", "hidden-"))


def test_files(root: Path, app: str) -> list[str]:
    """The app's own test files under root (hidden ones left out), relative, sorted."""
    folder = root / test_dir(app)
    pattern = "test_*.py" if is_python(app) else "*.test.js"
    return sorted(
        p.relative_to(root).as_posix()
        for p in folder.rglob(pattern)
        if p.is_file() and not is_hidden(p.name) and "node_modules" not in p.parts
    )


def test_argv(app: str, files: list[str]) -> list[str]:
    """The command that runs exactly these test files."""
    if is_python(app):
        modules = (f.removesuffix(".py").replace("/", ".") for f in files)
        return [sys.executable, "-m", "unittest", *modules]
    return ["node", "--test", *files]


def counts(proc: subprocess.CompletedProcess[str]) -> tuple[int, int]:
    """(tests run, tests failed) from unittest or node --test output."""
    out = proc.stdout + proc.stderr
    if m := re.search(r"Ran (\d+) tests?", out):
        total = int(m.group(1))
        # Count failing test methods once, even when several subTests fail.
        failed = len(
            set(re.findall(r"^(?:FAIL|ERROR): (\S+ \(\S+\))", out, re.MULTILINE))
        )
        return total, failed
    total = re.search(r"ℹ tests (\d+)", out)
    failed = re.search(r"ℹ fail (\d+)", out)
    return (int(total.group(1)) if total else 0), (
        int(failed.group(1)) if failed else 0
    )


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Runs a test command with no bytecode files and no Node warnings."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "NODE_NO_WARNINGS": "1"}
    return subprocess.run(  # noqa: S603 (fixed argv)
        cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=300
    )


# --- copies ------------------------------------------------------------------------------


def overlay(src: Path, dest: Path) -> None:
    """Copies every file under src onto dest, filling `{AC:ID-NN}` placeholders."""
    if not src.is_dir():
        return
    for path in sorted(src.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        target = dest / path.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        data = path.read_bytes()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            target.write_bytes(data)
            continue
        target.write_text(AC_PLACEHOLDER.sub(r"\1-AC\2", text), encoding="utf-8")


def hidden_files(task_dir: Path) -> list[str]:
    """The hidden test file names, sorted."""
    return sorted(p.name for p in (task_dir / "hidden").iterdir() if p.is_file())


def prepare(
    app: str, task_dir: Path, dest: Path, reference: bool, hidden: bool = True
) -> None:
    """The app plus `setup/` (plus `reference/`, plus the hidden tests) at dest."""
    shutil.copytree(AB_ROOT / "apps" / app, dest, ignore=IGNORE)
    overlay(task_dir / "setup", dest)
    if reference:
        overlay(task_dir / "reference", dest)
    if hidden:
        overlay(task_dir / "hidden", dest / test_dir(app))


def load_task(task_dir: Path) -> dict[str, Any]:
    """`scope.toml` with defaults: `task`, `scope`, `score` and `setup` tables."""
    data = tomllib.loads((task_dir / "scope.toml").read_text(encoding="utf-8"))
    for table in ("task", "scope", "score", "setup"):
        data.setdefault(table, {})
    return data


def specone(argv: list[str], ws: Path) -> subprocess.CompletedProcess[str]:
    """Runs this repo's specone CLI in ws (no install needed)."""
    env = {**os.environ, "PYTHONPATH": str(CLI_SRC), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(  # noqa: S603 (fixed argv)
        [sys.executable, "-P", "-m", "specone", *argv, "--root", str(ws)],
        cwd=ws,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


# The pipeline after `approved` (`specone approve` reaches approved).
LATER_STATES = ("planned", "implementing", "reviewing", "verifying", "done")


def state_commands(states: dict[str, str]) -> list[list[str]]:
    """The specone commands that move each setup spec to its state.

    A spec is put in spec_review and approved by `owner`; later states are
    forced moves noted "built before the benchmark", as a project that
    already used specone would have them.
    """
    commands: list[list[str]] = []
    for spec_id, target in sorted(states.items()):
        if target == "draft":
            continue
        commands.append(["state", "set", spec_id, "spec_review", "--by", "owner"])
        if target == "spec_review":
            continue
        commands.append(["approve", spec_id, "--by", "owner"])
        if target in LATER_STATES:
            note = ["--by", "owner", "--force", "--note", "built before the benchmark"]
            for state in LATER_STATES[: LATER_STATES.index(target) + 1]:
                commands.append(["state", "set", spec_id, state, *note])
    return commands


def specone_setup(ws: Path, states: dict[str, str]) -> list[str]:
    """`specone init`, then the setup specs' state moves; returns the failures."""
    problems = []
    for argv in [["init", "--json"], *state_commands(states)]:
        proc = specone(argv, ws)
        if proc.returncode != 0:
            problems.append(
                f"specone {' '.join(argv)}: {(proc.stdout + proc.stderr)[-800:]}"
            )
    return problems


def unknown_apps(ws: Path) -> list[str]:
    """Setup specs whose `app` is not an app `specone init` recorded in ws."""
    config = tomllib.loads(
        (ws / ".specone" / "config.toml").read_text(encoding="utf-8")
    )
    names = {a.get("name") for a in config.get("apps", [])}
    problems = []
    for spec in sorted((ws / "specs").glob("**/spec.md")):
        found = re.search(r"^app:\s*(\S+)\s*$", spec.read_text(encoding="utf-8"), re.M)
        if found and found.group(1) not in names:
            rel = spec.relative_to(ws).as_posix()
            problems.append(f"{rel}: app {found.group(1)!r} is not in {sorted(names)}")
    return problems


def validate_errors(ws: Path) -> list[str]:
    """`specone validate` errors in ws, as `code: message` lines."""
    proc = specone(["validate", "--json"], ws)
    try:
        issues = json.loads(proc.stdout).get("issues", [])
    except ValueError:
        return [f"specone validate failed: {(proc.stdout + proc.stderr)[-800:]}"]
    return [
        f"{i['code']}: {i['message']}" for i in issues if i.get("severity") == "error"
    ]


# --- checks ------------------------------------------------------------------------------


def check_files(task_dir: Path) -> list[str]:
    """Problems with the task's own files (empty when complete)."""
    name = f"{task_dir.parent.name}/{task_dir.name}"
    problems = []
    for rel in ("task.md", "answers.toml", "scope.toml"):
        if not (task_dir / rel).is_file():
            problems.append(f"missing {rel}")
    for rel in ("hidden", "reference"):
        if not any(p.is_file() for p in (task_dir / rel).rglob("*")):
            problems.append(f"empty {rel}/")
    if problems:
        return problems
    tomllib.loads((task_dir / "answers.toml").read_text(encoding="utf-8"))
    task = load_task(task_dir)
    if task["task"].get("id") != name:
        problems.append(f"scope.toml id is not {name}")
    if task["task"].get("type") not in TYPES:
        problems.append(f"scope.toml type must be one of {', '.join(TYPES)}")
    if not task["scope"].get("expected"):
        problems.append("scope.toml has no expected files")
    return problems


@dataclass
class Result:
    task: str
    type: str
    fails_on_base: bool
    passes_with_reference: bool
    existing_pass_on_base: bool
    existing_pass_with_reference: bool
    setup_ok: bool = True
    hidden_failing_on_base: str = ""
    existing_tests_run: int = 0
    notes: str = ""

    @property
    def ok(self) -> bool:
        return (
            self.fails_on_base
            and self.passes_with_reference
            and self.existing_pass_on_base
            and self.existing_pass_with_reference
            and self.setup_ok
            and not self.notes.startswith("task files:")
        )


def _tail(proc: subprocess.CompletedProcess[str]) -> str:
    return (proc.stdout + proc.stderr)[-3000:]


def verify_task(task_dir: Path, workdir: Path) -> Result:
    """Runs every check of one task in fresh copies under workdir."""
    app = task_dir.parent.name
    name = f"{app}/{task_dir.name}"
    problems = check_files(task_dir)
    if problems:
        return Result(
            name,
            "?",
            False,
            False,
            False,
            False,
            notes="task files: " + "; ".join(problems),
        )
    task = load_task(task_dir)
    hidden = [f"{test_dir(app)}/{h}" for h in hidden_files(task_dir)]
    slot = workdir / app / task_dir.name
    shutil.rmtree(slot, ignore_errors=True)

    base = slot / "base"
    prepare(app, task_dir, base, reference=False)
    base_run = run(test_argv(app, hidden), base)
    base_existing = run(test_argv(app, test_files(base, app)), base)

    ref = slot / "reference"
    prepare(app, task_dir, ref, reference=True)
    ref_run = run(test_argv(app, hidden), ref)
    existing_run = run(test_argv(app, test_files(ref, app)), ref)

    setup_problems: list[str] = []
    states = task["setup"].get("states", {})
    if states:
        # Python apps take the folder name; Node apps take package.json `name`.
        ws = slot / "side-b" / app
        prepare(app, task_dir, ws, reference=False, hidden=False)
        setup_problems = specone_setup(ws, states)
        if not setup_problems:
            setup_problems = unknown_apps(ws)
        # Only a drift task starts with what `specone validate` must catch.
        if task["task"]["type"] != "drift":
            setup_problems += validate_errors(ws)

    notes = []
    if base_run.returncode == 0:
        notes.append("hidden tests PASS on base app")
    if base_existing.returncode != 0:
        notes.append("existing tests fail on base:\n" + _tail(base_existing))
    if ref_run.returncode != 0:
        notes.append("hidden tests fail with reference:\n" + _tail(ref_run))
    if existing_run.returncode != 0:
        notes.append("existing tests fail with reference:\n" + _tail(existing_run))
    notes += setup_problems
    total, failed = counts(base_run)
    ref_total = counts(ref_run)[0]
    if total == 0:
        notes.append("no hidden tests ran on base:\n" + _tail(base_run))
    elif total != ref_total:
        # A load error (syntax, import) fails as one test: not a fair failure.
        notes.append(
            f"hidden tests did not all load on base ({total} ran, {ref_total} with reference)"
        )
    return Result(
        name,
        str(task["task"]["type"]),
        base_run.returncode != 0 and total > 0 and total == ref_total,
        ref_run.returncode == 0,
        base_existing.returncode == 0,
        existing_run.returncode == 0,
        setup_ok=not setup_problems,
        hidden_failing_on_base=f"{failed}/{total}",
        existing_tests_run=counts(existing_run)[0],
        notes="\n".join(notes),
    )


def task_dirs(names: list[str] | None = None) -> list[Path]:
    """Every task folder, sorted, or only the named ones."""
    found = sorted(p for p in (AB_ROOT / "tasks").glob("*/*") if p.is_dir())
    if names:
        found = [p for p in found if f"{p.parent.name}/{p.name}" in names]
    return found


def main(argv: list[str] | None = None) -> int:
    """Verifies the tasks and prints a table; 0 when every task verifies."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--workdir", type=Path, help="scratch folder (default: a new temp dir)"
    )
    parser.add_argument(
        "--task", action="append", help="only these tasks (app/nn-slug)"
    )
    parser.add_argument(
        "--jobs", type=int, default=4, help="tasks verified in parallel"
    )
    parser.add_argument("--json", type=Path, help="also write the results as JSON here")
    args = parser.parse_args(argv)

    workdir = args.workdir or Path(tempfile.mkdtemp(prefix="ab-verify-"))
    workdir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=max(args.jobs, 1)) as pool:
        results = list(
            pool.map(lambda d: verify_task(d, workdir), task_dirs(args.task))
        )

    yes = lambda flag: "yes" if flag else "NO"  # noqa: E731
    print(
        "| Task | Type | Hidden fail on base | Pass with reference | Own tests pass "
        "(base / reference) | Side B setup | Hidden failing on base | Own tests run |"
    )
    print("|---|---|---|---|---|---|---|---|")
    for r in results:
        print(
            f"| {r.task} | {r.type} | {yes(r.fails_on_base)} | {yes(r.passes_with_reference)} | "
            f"{yes(r.existing_pass_on_base)} / {yes(r.existing_pass_with_reference)} | "
            f"{yes(r.setup_ok)} | {r.hidden_failing_on_base} | {r.existing_tests_run} |"
        )
    for r in results:
        if r.notes:
            print(f"\n## {r.task}\n{r.notes}")
    if args.json:
        args.json.write_text(json.dumps([asdict(r) for r in results], indent=2))
    ok = sum(r.ok for r in results)
    print(f"\n{ok}/{len(results)} task(s) verify. Work dir: {workdir}")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
