"""Fixture matrix: run every specone command on every fixture (QA-MASS-AC01).

Each fixture in `evals/mass/fixtures/` is copied (without `expected.json`)
into a temporary folder named after the fixture. Every command the CLI has in
this version then runs on the copy in its own `python -m specone` subprocess.
A run fails on a crash (a traceback, an odd exit code, stdout that is not one
JSON document, or a payload that breaks its schema), on a mismatch with
`expected.json`, or when the fixture's secret marker shows up in any output.

Usage:
    python3 evals/mass/runner.py [--fixture NAME]... [--json]

Exit codes: 0 when every run passes, 1 on any failure, 2 for an unknown
fixture name. Standard library only (D0003).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "evals" / "mass" / "fixtures"
CLI_SRC = REPO / "plugin" / "cli" / "src"
SCHEMAS = REPO / "docs" / "schemas"
SCHEMA_CHECK = REPO / "plugin" / "cli" / "tests" / "schema_check.py"
TIMEOUT_S = 60
# Argument sets per command; a command not listed runs once with no arguments.
COMMAND_ARGS: dict[str, list[list[str]]] = {
    "stack": [["detect"]],
    "init": [["--dry-run"], []],
}
OK_EXIT_CODES = frozenset({0, 1, 2})
_SCHEMA_ID = re.compile(r"^specone\.([a-z][a-z0-9-]*)/([0-9]+)$")
_STACK_APP_KEYS = (
    "path",
    "language",
    "kind",
    "runtime",
    "runtime_candidates",
    "package_manager",
    "frameworks",
    "dependencies",
    "commands",
)
_INIT_APP_KEYS = ("kind", "commands")


@dataclass(frozen=True)
class Run:
    """One specone subprocess run on one fixture copy.

    Attributes:
        fixture: The fixture name.
        argv: The command arguments, without `--json` and `--root`.
        exit_code: The process exit code; -1 for a timeout.
        stdout: The captured stdout.
        stderr: The captured stderr.
        seconds: Wall time of the run.
    """

    fixture: str
    argv: tuple[str, ...]
    exit_code: int
    stdout: str
    stderr: str
    seconds: float

    @property
    def label(self) -> str:
        """Returns the command as a user would type it, e.g. `specone stack detect`."""
        return " ".join(("specone", *self.argv))


@dataclass(frozen=True)
class Failure:
    """One failed check, naming the fixture and the command.

    Attributes:
        fixture: The fixture name.
        command: The run label, e.g. `specone init --dry-run`.
        reason: What went wrong.
    """

    fixture: str
    command: str
    reason: str

    def line(self) -> str:
        """Returns the report line `FAIL <fixture>: <command>: <reason>`."""
        return f"FAIL {self.fixture}: {self.command}: {self.reason}"


def list_fixtures(names: Sequence[str] = ()) -> list[str]:
    """Lists the fixture folders that hold an `expected.json`.

    Args:
        names: Fixture names to keep; empty means all.

    Returns:
        The sorted fixture names.

    Raises:
        ValueError: When a name is not a fixture.
    """
    found = sorted(p.parent.name for p in FIXTURES.glob("*/expected.json"))
    unknown = sorted(set(names) - set(found))
    if unknown:
        raise ValueError(f"unknown fixture: {', '.join(unknown)}")
    return [name for name in found if not names or name in names]


def prepare(fixture: str, tmp: Path) -> Path:
    """Copies a fixture, without `expected.json`, to `tmp/<fixture>`.

    The fixture's `never_open` files are not stored in the repository (a
    secret scanner would block the push); each is written here with the fake
    `secret_marker` as its only line.

    Args:
        fixture: The fixture name.
        tmp: The folder that receives the copy.

    Returns:
        The copy's path.
    """
    target = tmp / fixture
    shutil.copytree(
        FIXTURES / fixture,
        target,
        ignore=shutil.ignore_patterns("expected.json"),
        symlinks=True,
    )
    expected = json.loads((FIXTURES / fixture / "expected.json").read_text(encoding="utf-8"))
    marker = expected.get("secret_marker", "FAKE-NOT-A-SECRET")
    for rel in expected.get("never_open", []):
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{marker}\n", encoding="utf-8")
    return target


def _env(cli_src: Path) -> dict[str, str]:
    """Returns the subprocess environment that imports specone from `cli_src`."""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(cli_src)
    return env


def command_names(cli_src: Path = CLI_SRC) -> list[str]:
    """Asks the CLI in a subprocess which commands it has.

    Args:
        cli_src: The folder that holds the `specone` package.

    Returns:
        The sorted command names.

    Raises:
        RuntimeError: When the CLI cannot list its commands.
    """
    code = "import json; from specone.cli import command_names; print(json.dumps(command_names()))"
    proc = subprocess.run(  # noqa: S603 (fixed argv, no shell)
        [sys.executable, "-P", "-c", code],
        capture_output=True,
        stdin=subprocess.DEVNULL,
        text=True,
        timeout=TIMEOUT_S,
        env=_env(cli_src),
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"command_names failed: {proc.stderr.strip()[-500:]}")
    names = json.loads(proc.stdout)
    return sorted(str(name) for name in names)


def run_specone(project: Path, argv: Sequence[str], fixture: str, cli_src: Path = CLI_SRC) -> Run:
    """Runs `python -m specone <argv> --json --root <project>` in a subprocess.

    `-P` keeps the fixture folder (the working directory) off `sys.path`.

    Args:
        project: The fixture copy, used as root and working directory.
        argv: The command arguments.
        fixture: The fixture name, kept on the Run.
        cli_src: The folder that holds the `specone` package.

    Returns:
        The run; a timeout gives exit code -1 and stderr `timeout`.
    """
    cmd = [sys.executable, "-P", "-m", "specone", *argv, "--json", "--root", str(project)]
    start = time.monotonic()
    try:
        proc = subprocess.run(  # noqa: S603 (fixed argv, no shell)
            cmd,
            cwd=project,
            capture_output=True,
            stdin=subprocess.DEVNULL,  # never wait on the caller's input
            text=True,
            timeout=TIMEOUT_S,
            env=_env(cli_src),
            check=False,
        )
    except subprocess.TimeoutExpired:
        return Run(fixture, tuple(argv), -1, "", "timeout", time.monotonic() - start)
    return Run(
        fixture, tuple(argv), proc.returncode, proc.stdout, proc.stderr, time.monotonic() - start
    )


_schema_check: ModuleType | None = None


def _checker() -> ModuleType:
    """Loads `plugin/cli/tests/schema_check.py` by file path, once."""
    global _schema_check
    if _schema_check is None:
        spec = importlib.util.spec_from_file_location("mass_schema_check", SCHEMA_CHECK)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load {SCHEMA_CHECK}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _schema_check = module
    return _schema_check


def schema_errors(payload: dict[str, Any]) -> list[str]:
    """Checks a payload against `docs/schemas/<name>-<n>.schema.json`.

    Args:
        payload: A decoded `--json` payload.

    Returns:
        Error messages; empty when the payload matches its schema.
    """
    schema_id = payload.get("schema")
    match = _SCHEMA_ID.match(schema_id) if isinstance(schema_id, str) else None
    if match is None:
        return [f"bad schema id {schema_id!r}"]
    path = SCHEMAS / f"{match.group(1)}-{match.group(2)}.schema.json"
    if not path.is_file():
        return [f"no schema file docs/schemas/{path.name}"]
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
        errors: list[str] = _checker().check(payload, schema)
    except ValueError as err:
        return [f"schema {path.name} unusable: {err}"]
    return [f"{schema_id}: {error}" for error in errors]


def _payload(run: Run) -> dict[str, Any] | None:
    """Returns the run's stdout as one JSON object, or None."""
    try:
        payload = json.loads(run.stdout.strip())
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def crash_reasons(run: Run) -> list[str]:
    """Lists the ways a run crashed.

    Args:
        run: The run.

    Returns:
        Crash reasons; empty when the run did not crash.
    """
    if run.exit_code == -1:
        return [f"timeout after {TIMEOUT_S} s"]
    reasons: list[str] = []
    if "Traceback" in run.stderr:
        last = run.stderr.strip().splitlines()[-1] if run.stderr.strip() else ""
        reasons.append(f"traceback: {last}")
    if run.exit_code not in OK_EXIT_CODES:
        reasons.append(f"exit code {run.exit_code}")
    payload = _payload(run)
    if payload is None:
        reasons.append("stdout is not exactly one JSON object")
        return reasons
    if "schema" not in payload:
        reasons.append("payload has no schema field")
        return reasons
    error = payload.get("error")
    if isinstance(error, str) and error.startswith("internal error"):
        reasons.append(f"internal error payload: {error}")
    reasons.extend(schema_errors(payload))
    return reasons


def subset(expected: Any, actual: Any) -> bool:
    """Tells whether `actual` holds everything `expected` states.

    Dicts compare only the expected keys; lists compare element by element in
    order and must have equal length; other values compare with `==`.

    Args:
        expected: The value from expected.json.
        actual: The value from the payload.

    Returns:
        True on a match.
    """
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and subset(value, actual[key]) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(expected) == len(actual)
            and all(subset(e, a) for e, a in zip(expected, actual, strict=True))
        )
    return bool(expected == actual) and type(expected) is type(actual)


# Warnings that depend on the machine running the matrix (where specone lives,
# which tools are on PATH), not on the fixture; never compared.
MACHINE_WARNINGS = frozenset({"launcher_absolute", "test_command_not_found"})

# A second init reads the config the first one wrote, whose `[reviewers] code`
# holds init's own value: no `unread_setting` warning (INIT-DEFAULT-QUIET-AC01).
RERUN_WARNINGS: tuple[dict[str, Any], ...] = ()

# The fixture copies are never git repositories, so every init skips the
# state.json merge driver with this warning (STATE-MERGE-AC04).
OUTSIDE_GIT_WARNINGS: tuple[dict[str, Any], ...] = ({"code": "merge_driver_not_set", "app": None},)


def _warning_reasons(exp: list[dict[str, Any]], act: list[dict[str, Any]]) -> list[str]:
    """Compares expected and actual warnings as a multiset of (code, app), plus files."""
    reasons: list[str] = []
    act = [w for w in act if w.get("code") not in MACHINE_WARNINGS]
    exp_keys = Counter((w.get("code"), w.get("app")) for w in exp)
    act_keys = Counter((w.get("code"), w.get("app")) for w in act)
    if exp_keys != act_keys:
        reasons.append(
            f"warnings (code, app): expected {sorted(exp_keys.elements(), key=str)}, "
            f"got {sorted(act_keys.elements(), key=str)}"
        )
    for want in exp:
        if "files" not in want:
            continue
        same = [
            w for w in act if (w.get("code"), w.get("app")) == (want.get("code"), want.get("app"))
        ]
        if not any(w.get("files") == want["files"] for w in same):
            got = [w.get("files") for w in same]
            reasons.append(
                f"warning {want.get('code')} ({want.get('app')}): "
                f"expected files {want['files']}, got {got}"
            )
    return reasons


def expected_reasons(command: str, payload: dict[str, Any], expected: dict[str, Any]) -> list[str]:
    """Compares a `stack detect` or `init` payload with expected.json.

    Only the keys present in expected.json are compared. A fixture with
    `spec_gap` gets no comparison (crash checks only).

    Args:
        command: `"stack detect"` or `"init"`.
        payload: The decoded payload.
        expected: The fixture's expected.json.

    Returns:
        Mismatch reasons; empty on a match.
    """
    if "spec_gap" in expected:
        return []
    is_init = command == "init"
    keys = _INIT_APP_KEYS if is_init else _STACK_APP_KEYS
    reasons: list[str] = []
    if "apps" in expected:
        actual_apps = {app.get("name"): app for app in payload.get("apps") or []}
        want_names = sorted(str(app.get("name")) for app in expected["apps"])
        got_names = sorted(str(name) for name in actual_apps)
        if want_names != got_names:
            reasons.append(f"apps: expected {want_names}, got {got_names}")
        for want in expected["apps"]:
            got = actual_apps.get(want.get("name"))
            if got is None:
                continue
            name = want.get("name")
            for key in keys:
                if key in want and not subset(want[key], got.get(key, _MISSING)):
                    reasons.append(
                        f"app {name} {key}: expected {json.dumps(want[key])}, "
                        f"got {json.dumps(got.get(key))}"
                    )
            if not is_init:
                listed = {dep.get("name") for dep in got.get("dependencies") or []}
                for dep in want.get("not_direct", []):
                    if dep in listed:
                        reasons.append(f"app {name}: transitive {dep} listed as a dependency")
    if "warnings" in expected:
        reasons.extend(_warning_reasons(expected["warnings"], payload.get("warnings") or []))
    if is_init and "modules" in expected and payload.get("modules") != expected["modules"]:
        reasons.append(
            f"modules: expected {json.dumps(expected['modules'])}, "
            f"got {json.dumps(payload.get('modules'))}"
        )
    return reasons


class _Missing:
    """Marks a key absent from the payload; equal to nothing."""

    def __repr__(self) -> str:
        """Returns a readable marker."""
        return "<missing>"


_MISSING = _Missing()


def _snapshot(root: Path) -> dict[str, tuple[int, int]]:
    """Records every file's size and mtime without opening any file.

    Args:
        root: The folder.

    Returns:
        A map from relative POSIX path to (size, mtime_ns).
    """
    snap: dict[str, tuple[int, int]] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in [*filenames, *dirnames]:
            path = Path(dirpath) / name
            stat = path.lstat()
            snap[path.relative_to(root).as_posix()] = (stat.st_size, stat.st_mtime_ns)
    return snap


def _plan(names: Sequence[str]) -> list[tuple[str, ...]]:
    """Orders the runs: stack detect, init --dry-run, init, others, init again."""
    runs: list[tuple[str, ...]] = []
    if "stack" in names:
        runs.extend(("stack", *args) for args in COMMAND_ARGS["stack"])
    if "init" in names:
        runs.extend(("init", *args) for args in COMMAND_ARGS["init"])
    for name in sorted(names):
        if name not in ("stack", "init"):
            runs.extend((name, *args) for args in COMMAND_ARGS.get(name, [[]]))
    if "init" in names:
        runs.append(("init",))
    return runs


def _secret_reasons(run: Run, project: Path, marker: str) -> list[str]:
    """Finds the secret marker in a run's output or in files init created."""
    reasons = [
        f"secret marker in {stream}"
        for stream, text in (("stdout", run.stdout), ("stderr", run.stderr))
        if marker in text
    ]
    payload = _payload(run) if run.argv[:1] == ("init",) else None
    for rel in (payload or {}).get("created") or []:
        path = project / str(rel)
        if path.is_file() and marker.encode() in path.read_bytes():
            reasons.append(f"secret marker in created file {rel}")
    return reasons


def run_fixture(
    fixture: str, tmp: Path, names: Sequence[str], cli_src: Path = CLI_SRC
) -> list[Failure]:
    """Runs every command on a copy of one fixture and checks each run.

    Args:
        fixture: The fixture name.
        tmp: The folder that receives the copy.
        names: The CLI's command names.
        cli_src: The folder that holds the `specone` package.

    Returns:
        The failures; empty when every run passes.
    """
    expected: dict[str, Any] = json.loads(
        (FIXTURES / fixture / "expected.json").read_text(encoding="utf-8")
    )
    marker = expected.get("secret_marker")
    project = prepare(fixture, tmp)
    init_args = tuple(str(arg) for arg in expected.get("init_args", []))
    plan = [(*argv, *init_args) if argv[0] == "init" else argv for argv in _plan(names)]
    failures: list[Failure] = []
    seen_init = 0
    for argv in plan:
        before = _snapshot(project)
        run = run_specone(project, argv, fixture, cli_src=cli_src)
        reasons = crash_reasons(run)
        payload = _payload(run)
        is_dry_run = argv[0] == "init" and "--dry-run" in argv
        if is_dry_run:
            changed = sorted(set(before.items()) ^ set(_snapshot(project).items()))
            if changed:
                paths = sorted({path for path, _ in changed})
                reasons.append(f"dry run changed the tree: {', '.join(paths)}")
        if argv[0] == "init" and not is_dry_run:
            seen_init += 1
        if not reasons and payload is not None:
            reasons.extend(_expectation_reasons(argv, run, payload, expected, seen_init))
        if marker:
            reasons.extend(_secret_reasons(run, project, str(marker)))
        failures.extend(Failure(fixture, run.label, _redact(reason, marker)) for reason in reasons)
    return failures


def _expectation_reasons(
    argv: tuple[str, ...],
    run: Run,
    payload: dict[str, Any],
    expected: dict[str, Any],
    seen_init: int,
) -> list[str]:
    """Checks a crash-free stack or init run against expected.json."""
    if argv == ("stack", "detect"):
        reasons = _schema_is(payload, "specone.stack/1")
        if not reasons and "exit_code" in expected and run.exit_code != expected["exit_code"]:
            reasons.append(f"exit code {run.exit_code}, expected {expected['exit_code']}")
        return reasons or expected_reasons("stack detect", payload, expected)
    if argv[0] != "init":
        return []
    reasons = _schema_is(payload, "specone.init/1")
    if reasons:
        return reasons
    if seen_init > 1 and payload.get("created"):
        return [f"second init created files: {payload['created']}"]
    if "warnings" in expected:
        rerun = RERUN_WARNINGS if seen_init > 1 else ()
        warnings = [*expected["warnings"], *OUTSIDE_GIT_WARNINGS, *rerun]
        expected = {**expected, "warnings": warnings}
    return expected_reasons("init", payload, expected)


def _schema_is(payload: dict[str, Any], schema: str) -> list[str]:
    """Returns a reason when the payload is not of the given schema."""
    got = payload.get("schema")
    return [] if got == schema else [f"expected a {schema} payload, got {got}: {payload}"]


def _redact(text: str, marker: object) -> str:
    """Removes the secret marker from a failure reason."""
    return text.replace(marker, "<marker>") if isinstance(marker, str) and marker else text


def run_matrix(fixtures: Sequence[str], cli_src: Path = CLI_SRC) -> list[Failure]:
    """Runs every command on every fixture, each in its own temp folder.

    Args:
        fixtures: The fixture names.
        cli_src: The folder that holds the `specone` package.

    Returns:
        All failures; a failure never stops the matrix.
    """
    try:
        names = command_names(cli_src)
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as err:
        return [Failure("*", "specone (command discovery)", str(err))]
    failures: list[Failure] = []
    for fixture in fixtures:
        with tempfile.TemporaryDirectory(prefix="specone-mass-") as tmp:
            failures.extend(run_fixture(fixture, Path(tmp), names, cli_src=cli_src))
    return failures


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the fixture matrix and prints the result.

    Args:
        argv: Command-line arguments; None reads `sys.argv`.

    Returns:
        0 when every run passes, 1 on any failure, 2 for an unknown fixture.
    """
    parser = argparse.ArgumentParser(description="specone fixture matrix (QA-MASS-AC01)")
    parser.add_argument("--fixture", action="append", default=[], metavar="NAME")
    parser.add_argument("--json", action="store_true", help="print specone.mass-run/1 JSON")
    args = parser.parse_args(argv)
    try:
        fixtures = list_fixtures(args.fixture)
    except ValueError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    failures = run_matrix(fixtures)
    if args.json:
        report = {
            "schema": "specone.mass-run/1",
            "ok": not failures,
            "fixtures": fixtures,
            "failures": [
                {"fixture": f.fixture, "command": f.command, "reason": f.reason} for f in failures
            ],
        }
        print(json.dumps(report, indent=2))
    else:
        for failure in failures:
            print(failure.line())
        print(f"matrix: {len(fixtures)} fixtures, {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
