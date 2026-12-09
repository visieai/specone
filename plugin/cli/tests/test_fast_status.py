"""Tests for reading each spec's files once per command (spec: FAST-STATUS).

`status`, `validate` and `context` run in-process through `run_cli` on a
fixture project with several specs, plans and test files. Every open of a
`state.json`, `design.md` and test file is counted (through `os.open`,
`io.open` and the built-in `open`), and so is every walk of the project root
by `walk_files` (where `specone.trace` and `specone.context` import it).

Example AC IDs in the fixture are built from parts (`ac_id`), so that tracing
this repository does not count them as mentions of real ACs (TEST-HYGIENE).

FAST-STATUS-AC02 compares the same commands with golden outputs captured from
the code before the change, in `fixtures/fast_status/` (one JSON file per
case: exit code, stdout and stderr with `--json` and as text). Volatile
fields (the temporary root, times) are masked by `normalize` at capture and
at compare. In the golden files the `A` of `-AC` and `_AC` is written as the
JSON escape of `A` (backslash, `u0041`), so that tracing this repository does
not count the example AC IDs either; JSON reading restores them. The tests
never write the goldens: they were captured once with `capture_case` and
`capture_sequence`.
"""

from __future__ import annotations

import builtins
import contextlib
import importlib
import io
import json
import os
import re
import tempfile
import unittest
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from tests.support import make_project, run_cli

SPECS = "specs/features"
GOLDEN_DIR = Path(__file__).resolve().parent / "fixtures" / "fast_status"

GWT = "- **Given** a thing\n- **When** it runs\n- **Then** it works\n"

LATE_ID = "ALPHA"
"""A spec in a late state, so validate's approval check scans the tests."""

PLANNED_ID = "BETA"
"""A spec in `planned` with a design.md, so the plan check reads its state."""

SPEC_IDS = (LATE_ID, PLANNED_ID, "GAMMA", "DELTA")

STATES = {LATE_ID: "verifying", PLANNED_ID: "planned", "GAMMA": "implementing"}
"""DELTA has no state file (draft by default)."""

DESIGNS = (LATE_ID, PLANNED_ID, "GAMMA")


def ac_id(prefix: str, number: int) -> str:
    """Builds an AC ID from its parts.

    Args:
        prefix: The spec root ID.
        number: The AC number.

    Returns:
        The AC ID: the prefix, `-AC` and two digits.
    """
    return f"{prefix}{'-'}AC{number:02d}"


def spec_dir(spec_id: str) -> str:
    """Returns the root-relative folder of a spec."""
    return f"{SPECS}/{spec_id.lower()}"


def spec_text(spec_id: str, count: int) -> str:
    """Builds a valid `spec.md` with `count` ACs."""
    front = f"id: {spec_id}\ntitle: A test spec\nstatus: draft\nowner: tester\n"
    acs = "".join(f"### {ac_id(spec_id, n)}: Thing {n}\n\n{GWT}\n" for n in range(1, count + 1))
    return (
        f"---\n{front}---\n\n# {spec_id} title\n\n"
        "## Purpose\n\nWhy this exists.\n\n"
        f"## Acceptance criteria\n\n{acs}"
        "## Constraints and non-goals\n\n- None.\n\n"
        "## Open questions\n\n"
        "## History\n\n- Created.\n"
    )


def state_text(spec_id: str, state: str) -> str:
    """Builds a valid `state.json`."""
    data = {
        "schema_version": 1,
        "id": spec_id,
        "state": state,
        "lane": "full",
        "approval": None,
        "blocked_from": None,
        "question": None,
        "runs": [],
        "history": [],
    }
    return json.dumps(data)


def design_text(spec_id: str) -> str:
    """Builds a small `design.md` with one open task."""
    return (
        f"# Design: a test spec ({spec_id})\n\n"
        "## Approach\n\n- Do the thing.\n\n"
        "## Files to change\n\n| File | Change | ACs |\n|---|---|---|\n"
        f"| src/app.py | thing | {ac_id(spec_id, 1)} |\n\n"
        "## Tasks\n\n### Phase 1: tests\n\n"
        f"- [ ] 1.1 Write tests (covers: {ac_id(spec_id, 1)})\n"
    )


def fixture_files() -> dict[str, str]:
    """Returns the fixture project: four specs, three plans, four test files."""
    files: dict[str, str] = {"src/app.py": "VALUE = 1\n"}
    for spec_id in SPEC_IDS:
        files[f"{spec_dir(spec_id)}/spec.md"] = spec_text(spec_id, 2)
    for spec_id, state in STATES.items():
        files[f"{spec_dir(spec_id)}/state.json"] = state_text(spec_id, state)
    for spec_id in DESIGNS:
        files[f"{spec_dir(spec_id)}/design.md"] = design_text(spec_id)
    for spec_id in SPEC_IDS:
        mention = ac_id(spec_id, 1).replace("-", "_")
        files[f"tests/test_{spec_id.lower()}.py"] = (
            f"def test_{mention}_works() -> None:\n    assert True\n"
        )
    return files


ODD_ID = "EPSILON"
"""A spec in a late state whose folder is not its lower-cased ID."""

ODD_DIR = f"{SPECS}/epsilon-feature"

BROKEN_ID = "ZETA"
"""A spec with a design.md and a state.json that is not valid JSON."""

BROKEN_STATE = '{"schema_version": 1, "id": '
"""Cut off JSON, so every read of this state fails the same way."""


def odd_folder_files() -> dict[str, str]:
    """Returns the fixture project plus a late spec whose folder is not its ID.

    The odd folder makes `spec_folder` fall back to finding the folder by the
    spec ID.
    """
    files = fixture_files()
    files[f"{ODD_DIR}/spec.md"] = spec_text(ODD_ID, 2)
    files[f"{ODD_DIR}/state.json"] = state_text(ODD_ID, "verifying")
    files[f"{ODD_DIR}/design.md"] = design_text(ODD_ID)
    mention = ac_id(ODD_ID, 1).replace("-", "_")
    files[f"tests/test_{ODD_ID.lower()}.py"] = (
        f"def test_{mention}_works() -> None:\n    assert True\n"
    )
    return files


def odd_fixture_files() -> dict[str, str]:
    """Returns `odd_folder_files` plus a spec with a broken state.json.

    The broken state.json makes the cached state-load error reach every
    validate check that reads state (`status` stops on it).
    """
    files = odd_folder_files()
    files[f"{spec_dir(BROKEN_ID)}/spec.md"] = spec_text(BROKEN_ID, 2)
    files[f"{spec_dir(BROKEN_ID)}/state.json"] = BROKEN_STATE
    files[f"{spec_dir(BROKEN_ID)}/design.md"] = design_text(BROKEN_ID)
    mention = ac_id(BROKEN_ID, 1).replace("-", "_")
    files[f"tests/test_{BROKEN_ID.lower()}.py"] = (
        f"def test_{mention}_works() -> None:\n    assert True\n"
    )
    return files


def _key(file: Any) -> str | None:
    """Returns the real path of an open() argument, or None for a descriptor."""
    if isinstance(file, (str, bytes, os.PathLike)):
        name = os.fsdecode(os.fspath(file))
        return os.path.realpath(name)
    return None


class ReadCounter:
    """Counts opens of chosen files and walks of the project root."""

    def __init__(self, root: Path, tracked: Sequence[Path]) -> None:
        self.root = os.path.realpath(root)
        self.tracked = {os.path.realpath(p) for p in tracked}
        self.opens: Counter[str] = Counter()
        self.walks = 0

    def _note(self, file: Any) -> None:
        key = _key(file)
        if key is not None and key in self.tracked:
            self.opens[Path(os.path.relpath(key, self.root)).as_posix()] += 1

    def _wrap_open(self, real: Callable[..., Any]) -> Callable[..., Any]:
        def spy(file: Any, *args: Any, **kwargs: Any) -> Any:
            self._note(file)
            return real(file, *args, **kwargs)

        return spy

    def _wrap_walk(
        self, real: Callable[[Path], Iterator[Path]]
    ) -> Callable[[Path], Iterator[Path]]:
        def spy(folder: Path) -> Iterator[Path]:
            if os.path.realpath(folder) == self.root:
                self.walks += 1
            return real(folder)

        return spy

    @contextlib.contextmanager
    def active(self) -> Iterator[ReadCounter]:
        """Patches the open functions and `walk_files` while the block runs."""
        import specone.context
        import specone.trace

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(os, "open", self._wrap_open(os.open)))
            stack.enter_context(mock.patch.object(io, "open", self._wrap_open(io.open)))
            stack.enter_context(mock.patch.object(builtins, "open", self._wrap_open(builtins.open)))
            for module in (specone.trace, specone.context):
                stack.enter_context(
                    mock.patch.object(module, "walk_files", self._wrap_walk(module.walk_files))
                )
            yield self


class ReadOnceAC01Test(unittest.TestCase):
    """FAST-STATUS-AC01: each state.json, design.md and test file read once."""

    def setUp(self) -> None:
        try:  # specone.trace registers the trace checks with validate
            importlib.import_module("specone.context")
            importlib.import_module("specone.trace")
        except ImportError:
            self.fail("specone.trace or specone.context missing")
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        files = self.fixture()
        self.root = make_project(tmp, files)
        self.tracked = [
            self.root / rel
            for rel in files
            if rel.endswith(("/state.json", "/design.md")) or rel.startswith("tests/")
        ]

    def fixture(self) -> dict[str, str]:
        """Returns the fixture project files."""
        return fixture_files()

    def count(self, argv: Sequence[str]) -> ReadCounter:
        """Runs one command with `--root` and `--json` and counts its reads."""
        counter = ReadCounter(self.root, self.tracked)
        with counter.active():
            code, out, err = run_cli([*argv, "--root", str(self.root), "--json"])
        try:
            json.loads(out)
        except ValueError:
            self.fail(f"{argv}: stdout is not one JSON document: {out!r}; stderr: {err!r}")
        self.assertIn(code, (0, 1), f"{argv}: exit {code}; stderr: {err!r}")
        return counter

    def assert_read_once(self, argv: Sequence[str]) -> None:
        counter = self.count(argv)
        twice = {rel: n for rel, n in sorted(counter.opens.items()) if n > 1}
        self.assertEqual(twice, {}, f"{' '.join(argv)}: files opened more than once")
        self.assertLessEqual(
            counter.walks, 1, f"{' '.join(argv)}: project root walked {counter.walks} times"
        )

    def test_FAST_STATUS_AC01_counter_sees_every_read_path(self) -> None:
        """FAST-STATUS-AC01: the counter sees state, design and test file reads."""
        counter = self.count(["status"])
        seen = set(counter.opens)
        rel = f"{spec_dir(LATE_ID)}"
        self.assertIn(f"{rel}/state.json", seen)
        self.assertIn(f"{rel}/design.md", seen)
        self.assertIn(f"tests/test_{LATE_ID.lower()}.py", seen)
        self.assertGreaterEqual(counter.walks, 1)

    def test_FAST_STATUS_AC01_status_reads_each_file_once(self) -> None:
        """FAST-STATUS-AC01: `specone status`."""
        self.assert_read_once(["status"])

    def test_FAST_STATUS_AC01_validate_reads_each_file_once(self) -> None:
        """FAST-STATUS-AC01: `specone validate` with a spec in a late state."""
        self.assert_read_once(["validate"])

    def test_FAST_STATUS_AC01_validate_require_tests_reads_each_file_once(self) -> None:
        """FAST-STATUS-AC01: `specone validate --require-tests --from-state approved`."""
        self.assert_read_once(["validate", "--require-tests", "--from-state", "approved"])

    def test_FAST_STATUS_AC01_context_reads_each_file_once(self) -> None:
        """FAST-STATUS-AC01: `specone context <ID>` for the late and the planned spec."""
        for spec_id in (LATE_ID, PLANNED_ID):
            with self.subTest(spec_id=spec_id):
                self.assert_read_once(["context", spec_id])


class ReadOnceOddFolderAC01Test(ReadOnceAC01Test):
    """FAST-STATUS-AC01: read once also with an odd spec folder and a broken state."""

    def fixture(self) -> dict[str, str]:
        return odd_fixture_files()

    def test_FAST_STATUS_AC01_context_odd_folder_reads_each_file_once(self) -> None:
        """FAST-STATUS-AC01: `specone context` for the odd-folder and broken-state specs."""
        for spec_id in (ODD_ID, BROKEN_ID):
            with self.subTest(spec_id=spec_id):
                self.assert_read_once(["context", spec_id])


ROOT_MARK = "<ROOT>"
TIME_MARK = "<TIME>"
TIME_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})")
"""An ISO 8601 time, as state.json and `state set` write it."""

GOLDEN_CASES: dict[str, list[str]] = {
    "status": ["status"],
    "validate": ["validate"],
    "validate_require_tests": ["validate", "--require-tests"],
    "validate_require_tests_from_approved": [
        "validate",
        "--require-tests",
        "--from-state",
        "approved",
    ],
    "context_with_design": ["context", LATE_ID],
    "context_without_design": ["context", "DELTA"],
}
"""Golden file stem -> command, each run with `--json` and as text."""

ODD_GOLDEN_CASES: dict[str, tuple[list[str], Callable[[], dict[str, str]]]] = {
    "odd_status": (["status"], odd_fixture_files),
    "odd_folder_status": (["status"], odd_folder_files),
    "odd_validate": (["validate"], odd_fixture_files),
    "odd_validate_require_tests_from_approved": (
        ["validate", "--require-tests", "--from-state", "approved"],
        odd_fixture_files,
    ),
    "odd_context": (["context", ODD_ID], odd_fixture_files),
}
"""Golden file stem -> command and fixture with an odd spec folder (and a broken state)."""

SEQUENCE_READS: list[list[str]] = [
    ["status"],
    ["validate"],
    ["validate", "--require-tests", "--from-state", "approved"],
    ["context", LATE_ID],
]
"""The reads run before and after the state change in `sequence.json`."""

SEQUENCE_MOVE = ["state", "set", LATE_ID, "cancelled", "--by", "tester", "--note", "x"]
"""Cancels the late spec, which changes all three reads (its error becomes a warning)."""


def root_forms(root: Path) -> list[str]:
    """Returns the spellings of the root that output may hold, longest first."""
    forms = {str(root), root.as_posix(), os.path.realpath(root)}
    forms |= {json.dumps(form)[1:-1] for form in list(forms)}  # escaped in JSON text
    return sorted(forms, key=len, reverse=True)


def normalize(text: str, root: Path) -> str:
    """Masks the volatile parts of command output: the root path and times."""
    for form in root_forms(root):
        text = text.replace(form, ROOT_MARK)
    return TIME_RE.sub(TIME_MARK, text)


def run_once(root: Path, argv: Sequence[str], as_json: bool) -> dict[str, Any]:
    """Runs one command on `root` and returns its normalized result.

    With `as_json`, stdout is parsed (the key order is kept); a stdout that is
    not JSON is kept as text, so the comparison shows it.
    """
    extra = ["--json"] if as_json else []
    code, out, err = run_cli([*argv, "--root", str(root), *extra])
    stdout: Any = normalize(out, root)
    if as_json:
        with contextlib.suppress(ValueError):
            stdout = json.loads(stdout)
    return {"exit": code, "stdout": stdout, "stderr": normalize(err, root)}


def capture_case(root: Path, argv: Sequence[str]) -> dict[str, Any]:
    """Runs one golden case: the command with `--json`, then as text."""
    return {
        "argv": list(argv),
        "json": run_once(root, argv, True),
        "text": run_once(root, argv, False),
    }


def capture_sequence(root: Path) -> dict[str, Any]:
    """Runs the reads, one state change, and the reads again, in one process."""
    steps: list[dict[str, Any]] = []
    for phase in ("before", "after"):
        if phase == "after":
            steps.append({"argv": SEQUENCE_MOVE, "json": run_once(root, SEQUENCE_MOVE, True)})
        for argv in SEQUENCE_READS:
            steps.append({"phase": phase, **capture_case(root, argv)})
    return {"steps": steps}


def load_golden(stem: str) -> dict[str, Any] | None:
    """Reads a golden file, or returns None when it is missing."""
    path = GOLDEN_DIR / f"{stem}.json"
    if not path.is_file():
        return None
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def ordered(value: Any) -> str:
    """Returns JSON text that keeps key and list order, for an exact comparison."""
    return json.dumps(value, indent=1, ensure_ascii=False)


class GoldenOutputAC02Test(unittest.TestCase):
    """FAST-STATUS-AC02: exit codes, --json and text output match the goldens."""

    maxDiff = None

    def setUp(self) -> None:
        try:  # specone.trace registers the trace checks with validate
            importlib.import_module("specone.context")
            importlib.import_module("specone.trace")
        except ImportError:
            self.fail("specone.trace or specone.context missing")

    def project(self, files: Callable[[], dict[str, str]] = fixture_files) -> Path:
        """Builds a fresh fixture project in a temporary folder."""
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        return make_project(tmp, files())

    def golden(self, stem: str) -> dict[str, Any]:
        data = load_golden(stem)
        if data is None:
            self.fail(f"golden file fixtures/fast_status/{stem}.json missing")
        return data

    def assert_same(self, actual: dict[str, Any], expected: dict[str, Any], label: str) -> None:
        """Compares exactly, including the order of keys, rows and issues."""
        self.assertEqual(ordered(actual), ordered(expected), f"{label}: output changed")

    def test_FAST_STATUS_AC02_goldens_hold_no_volatile_fields(self) -> None:
        """FAST-STATUS-AC02: goldens hold no absolute path, backslash path or time."""
        stems = [*GOLDEN_CASES, *ODD_GOLDEN_CASES, "sequence"]
        for stem in stems:
            with self.subTest(stem=stem):
                self.golden(stem)
                text = (GOLDEN_DIR / f"{stem}.json").read_text(encoding="utf-8")
                self.assertIsNone(TIME_RE.search(text), f"{stem}: unmasked time")
                self.assertNotIn(ROOT_MARK, text, f"{stem}: output named the root")
                self.assertNotIn("tmp", text.lower(), f"{stem}: temporary path")
                self.assertNotIn("\\\\", text, f"{stem}: Windows path separator")

    def test_FAST_STATUS_AC02_normalized_output_is_stable(self) -> None:
        """FAST-STATUS-AC02: two fresh runs give the same normalized output."""
        for stem, argv in GOLDEN_CASES.items():
            with self.subTest(stem=stem):
                first = capture_case(self.project(), argv)
                second = capture_case(self.project(), argv)
                self.assert_same(second, first, stem)
        self.assert_same(
            capture_sequence(self.project()), capture_sequence(self.project()), "sequence"
        )
        for stem, (argv, files) in ODD_GOLDEN_CASES.items():
            with self.subTest(stem=stem):
                first = capture_case(self.project(files), argv)
                second = capture_case(self.project(files), argv)
                self.assert_same(second, first, stem)

    def test_FAST_STATUS_AC02_status_matches_golden(self) -> None:
        """FAST-STATUS-AC02: `specone status`, --json and text."""
        self.assert_same(
            capture_case(self.project(), GOLDEN_CASES["status"]), self.golden("status"), "status"
        )

    def test_FAST_STATUS_AC02_validate_matches_golden(self) -> None:
        """FAST-STATUS-AC02: `specone validate`, --json and text."""
        self.assert_same(
            capture_case(self.project(), GOLDEN_CASES["validate"]),
            self.golden("validate"),
            "validate",
        )

    def test_FAST_STATUS_AC02_validate_require_tests_matches_golden(self) -> None:
        """FAST-STATUS-AC02: `specone validate --require-tests`, with and without --from-state."""
        for stem in ("validate_require_tests", "validate_require_tests_from_approved"):
            with self.subTest(stem=stem):
                actual = capture_case(self.project(), GOLDEN_CASES[stem])
                self.assert_same(actual, self.golden(stem), stem)

    def test_FAST_STATUS_AC02_context_matches_golden(self) -> None:
        """FAST-STATUS-AC02: `specone context` for a spec with design.md and one without."""
        for stem in ("context_with_design", "context_without_design"):
            with self.subTest(stem=stem):
                actual = capture_case(self.project(), GOLDEN_CASES[stem])
                self.assert_same(actual, self.golden(stem), stem)

    def test_FAST_STATUS_AC02_state_change_in_same_process_matches_golden(self) -> None:
        """FAST-STATUS-AC02: reads, `state set`, reads again, in one process, in order."""
        expected = self.golden("sequence")
        actual = capture_sequence(self.project())
        moves = [step for step in actual["steps"] if step["argv"] == SEQUENCE_MOVE]
        self.assertEqual(len(moves), 1)
        self.assertEqual(moves[0]["json"]["exit"], 0, "the state change did not move the spec")
        self.assertEqual(len(actual["steps"]), len(expected["steps"]), "number of steps")
        for index, (got, want) in enumerate(zip(actual["steps"], expected["steps"], strict=True)):
            with self.subTest(step=index, argv=want.get("argv")):
                self.assert_same(got, want, f"step {index}")

    def test_FAST_STATUS_AC02_odd_folder_and_broken_state_match_golden(self) -> None:
        """FAST-STATUS-AC02: status, validate and context with an odd spec folder.

        The fixture adds a spec whose folder is not its lower-cased ID (the
        folder is found by the ID) and, in all cases but `odd_folder_status`, a
        spec whose state.json is not valid JSON, so the same state-load error
        reaches several validate checks.
        """
        for stem, (argv, files) in ODD_GOLDEN_CASES.items():
            with self.subTest(stem=stem):
                actual = capture_case(self.project(files), argv)
                self.assert_same(actual, self.golden(stem), stem)


if __name__ == "__main__":
    unittest.main()
