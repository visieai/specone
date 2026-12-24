"""Tests for bounded free text, titles, run history and state files (spec: STATE-SIZE).

Free text and titles are checked at the CLI boundary (length, UTF-8,
control characters); `testrun` trims old runs that no guard needs; no write
makes a `state.json` or `metrics.json` the CLI cannot read back; a config
that is not UTF-8 gives a clear error.
"""

from __future__ import annotations

import io
import json
import os
import random
import sys
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import read_state, spec_rel, state_file, write_state
from tests.git_support import git_env
from tests.test_done_lean import sha
from tests.test_workflow import APP_TEST_CONFIG, SPEC, GuardHelpers, entry, path_to

DOCS = Path(__file__).resolve().parents[3] / "docs"
TEST_CMD = "python -m unittest"


class FakeStdin(io.TextIOWrapper):
    """A text stdin whose `buffer` holds the given bytes."""

    def __init__(self, data: bytes) -> None:
        super().__init__(io.BytesIO(data), encoding="utf-8")


def folder_bytes(root: Path) -> dict[str, bytes]:
    """Returns every file under the specs folder, by relative path."""
    base = root / "specs"
    return {str(p.relative_to(base)): p.read_bytes() for p in base.rglob("*") if p.is_file()}


class Case(GuardHelpers):
    """Helpers: run the CLI with stdin bytes or text."""

    def stdin(self, data: bytes | str, *argv: Any) -> tuple[int, dict[str, Any]]:
        """Runs a command with `--json` and data on stdin."""
        fake = FakeStdin(data) if isinstance(data, bytes) else io.StringIO(data)
        with mock.patch.object(sys, "stdin", fake):
            return self.call(*argv)

    def call(self, *argv: Any) -> tuple[int, dict[str, Any]]:
        """Runs a command with `--json` (the root is passed by the caller)."""
        from tests.flow_support import json_out

        return json_out([str(a) for a in argv])


class FreeTextLimitAC01Test(Case):
    """STATE-SIZE-AC01: free text has a length limit."""

    def test_STATE_SIZE_AC01_over_limit_refused_nothing_written(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="draft", history=path_to("draft"))
        r = ("--root", root)
        long = "x" * 10_001
        before = folder_bytes(root)
        commands = [
            ("state", "set", SPEC, "blocked", "--question", "-"),
            ("metrics", "add", SPEC, "--spec-finding", "-"),
            ("knowledge", "record", SPEC, "--summary", "-"),
            ("knowledge", "record", SPEC, "--nothing-new", "--reason", "-"),
            ("state", "set", SPEC, "spec_review", "--note", "-"),
        ]
        for argv in commands:
            with self.subTest(argv=argv):
                code, payload = self.stdin(long + "\n", *argv, *r)
                self.assertEqual(code, 2, payload)
                self.assertIn("10,001 characters; the limit is 10,000", payload["error"])
        code, payload = self.call("metrics", "add", SPEC, "--question", long, *r)
        self.assertEqual(code, 2, payload)
        self.assertIn("--question:", payload["error"])
        self.assertEqual(folder_bytes(root), before)

    def test_STATE_SIZE_AC01_exactly_limit_accepted(self) -> None:
        root = self.project()
        text = "é" * 10_000
        code, payload = self.stdin(
            text + "\n", "metrics", "add", SPEC, "--question", "-", "--root", root
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["entries"][-1]["value"], text)

    def test_STATE_SIZE_AC01_docs_name_limit(self) -> None:
        text = (DOCS / "cli-json.md").read_text(encoding="utf-8")
        section = text.split("Free text from stdin", 1)[1].split("\n## ", 1)[0]
        self.assertIn("10,000 characters", " ".join(section.split()))


class TitleLimitAC02Test(Case):
    """STATE-SIZE-AC02: `new` refuses a title that is too long."""

    def test_STATE_SIZE_AC02_long_title_refused_then_valid_works(self) -> None:
        root = self.project()
        code, payload = self.call("new", "LONG-T", "--title", "t" * 201, "--root", root)
        self.assertEqual(code, 2, payload)
        self.assertIn("201", payload["error"])
        self.assertIn("200", payload["error"])
        self.assertFalse((root / spec_rel("LONG-T")).parent.exists())
        code, payload = self.call("new", "LONG-T", "--title", "t" * 200, "--root", root)
        self.assertEqual(code, 0, payload)


class EncodingAC03Test(Case):
    """STATE-SIZE-AC03: valid UTF-8 without control characters."""

    def test_STATE_SIZE_AC03_non_utf8_refused(self) -> None:
        root = self.project()
        before = folder_bytes(root)
        code, payload = self.stdin(b"\xff\xfe\n", "new", "BAD-T", "--title", "-", "--root", root)
        self.assertEqual(code, 2, payload)
        self.assertIn("--title: not valid UTF-8", payload["error"])
        code, payload = self.call("metrics", "add", SPEC, "--question", "a\udcffb", "--root", root)
        self.assertEqual(code, 2, payload)
        self.assertIn("--question: not valid UTF-8", payload["error"])
        self.assertNotIn("internal error", json.dumps(payload))
        self.assertEqual(folder_bytes(root), before)

    def test_STATE_SIZE_AC03_control_characters_refused(self) -> None:
        root = self.project()
        before = folder_bytes(root)
        code, payload = self.call("metrics", "add", SPEC, "--question", "a\x1bb", "--root", root)
        self.assertEqual(code, 2, payload)
        self.assertIn("--question: holds a control character (U+001B)", payload["error"])
        code, payload = self.stdin(b"x\x00y\n", "new", "NUL-T", "--title", "-", "--root", root)
        self.assertEqual(code, 2, payload)
        self.assertIn("--title: holds a control character (U+0000)", payload["error"])
        code, payload = self.call("new", "TAB-T", "--title", "a\tb", "--root", root)
        self.assertEqual(code, 2, payload)
        self.assertEqual(folder_bytes(root), before)

    def test_STATE_SIZE_AC03_non_ascii_and_free_text_breaks_accepted(self) -> None:
        root = self.project()
        title = "Café 日本 \U0001f600"
        code, payload = self.call("new", "UNI-T", "--title", title, "--root", root)
        self.assertEqual(code, 0, payload)
        self.assertIn(title, (root / spec_rel("UNI-T")).read_text(encoding="utf-8"))
        note = "line one\tcol\r\nline two"
        code, payload = self.call("metrics", "add", SPEC, "--question", note, "--root", root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["entries"][-1]["value"], note)


def make_run(phase: str, matched: bool, move_index: int, **fields: Any) -> dict[str, Any]:
    """Builds a run record with a hashed command."""
    command = fields.pop("command", TEST_CMD)
    failing = (phase == "red") == matched
    run: dict[str, Any] = {
        "phase": phase,
        "command": command,
        "command_sha256": sha(command),
        "cwd": ".",
        "exit_code": 1 if failing else 0,
        "timed_out": False,
        "matched": matched,
        "commit": "c1",
        "dirty": False,
        "duration_s": 0.1,
        "started_at": "2026-12-01T10:00:00Z",
        "output_tail": "",
        "move_index": move_index,
        "collection_error": False,
    }
    if "at" in fields:
        run["started_at"] = str(fields.pop("at"))
    run.update(fields)
    return run


class RunHistoryAC04Test(Case):
    """STATE-SIZE-AC04: the run history stays bounded."""

    def test_STATE_SIZE_AC04_keeps_guard_runs_and_newest(self) -> None:
        from specone.workflow import KEPT_RUNS, trim_runs

        history = path_to("implementing")
        start = len(history)
        first_red = make_run("red", True, start, started_at="first-red")
        old_failed = make_run("green", False, start, commit="c9", started_at="old-failed")
        same_commit_failed = make_run("green", False, start, commit="c2", started_at="keep-fail")
        runs = [
            make_run("red", True, start - 1, started_at="before-round"),
            first_red,
            old_failed,
            same_commit_failed,
            *(make_run("green", True, start, command="lint", started_at=str(i)) for i in range(80)),
            *(make_run("red", True, start, started_at=f"r{i}", commit="c2") for i in range(60)),
        ]
        state = {"history": history, "runs": list(runs)}
        trim_runs(state)
        kept = state["runs"]
        self.assertEqual(kept[-KEPT_RUNS:], runs[-KEPT_RUNS:])
        # STATE-SIZE-AC04 (owner 2026-12-23): the newest failed run per
        # command at an older commit (c9) is kept too.
        for run in (first_red, same_commit_failed, old_failed, runs[83]):  # 83: newest lint
            self.assertTrue(any(item is run for item in kept), run["started_at"])
        self.assertFalse(any(item is runs[0] for item in kept))
        order = [runs.index(item) for item in kept]
        self.assertEqual(order, sorted(order))
        self.assertEqual(state["history"], history)

    def test_STATE_SIZE_AC04_keeps_newest_failed_run_per_command_and_commit(self) -> None:
        # STATE-SIZE-AC04 (review F1 trim-drops-cross-spec-spoiler): a failed
        # green run at an older commit spoils another spec's `proven_by` run
        # at that commit, so trimming keeps the newest failed run per command
        # and commit; an older failed run of the same command and commit goes.
        from specone import shared_proof
        from specone.workflow import trim_runs

        start = len(path_to("implementing"))
        older_fail = make_run("green", False, start, commit="C", started_at="older-fail")
        newest_fail = make_run("green", False, start, commit="C", started_at="newest-fail")
        runs = [
            make_run("green", True, start, commit="C", started_at="pass-c"),
            older_fail,
            newest_fail,
            *(make_run("green", True, start, commit="D", started_at=f"d{i}") for i in range(60)),
        ]
        state = {"history": path_to("implementing"), "runs": list(runs)}
        trim_runs(state)
        kept = state["runs"]
        self.assertTrue(any(item is newest_fail for item in kept))
        self.assertFalse(any(item is older_fail for item in kept))
        every = shared_proof.AllRuns(runs=[("A", r) for r in kept])
        self.assertEqual(shared_proof.failed_by(every, TEST_CMD, sha(TEST_CMD), ".", "C"), "A")

    def test_STATE_SIZE_AC04_spoilers_only_for_newest_fifty_commits(self) -> None:
        # STATE-SIZE-AC04 (owner 2026-12-23): a failed run per commit is kept
        # only for the newest 50 distinct commits, so state stays bounded.
        from specone.workflow import trim_runs

        start = len(path_to("implementing"))
        state: dict[str, Any] = {"history": path_to("implementing"), "runs": []}
        for index in range(1_000):
            state["runs"].append(
                make_run("green", False, start, commit=f"c{index}", output_tail="o" * 5_000)
            )
            trim_runs(state)
        commits = {run["commit"] for run in state["runs"]}
        self.assertEqual(commits, {f"c{index}" for index in range(950, 1_000)})
        self.assertLess(len(json.dumps(state)), 300_000)

    def test_STATE_SIZE_AC04_fifty_or_fewer_untouched(self) -> None:
        from specone.workflow import trim_runs

        runs = [make_run("green", i % 2 == 0, 1) for i in range(50)]
        state = {"history": path_to("implementing"), "runs": list(runs)}
        trim_runs(state)
        self.assertEqual(state["runs"], runs)

    def test_STATE_SIZE_AC04_thousand_runs_stay_small(self) -> None:
        from specone.workflow import trim_runs

        self.enterContext(mock.patch.dict(os.environ, git_env(), clear=True))
        root = self.git_ready()
        history = path_to("implementing")
        state: dict[str, Any] = {"history": history, "runs": []}
        for index in range(1_000):
            state["runs"].append(
                make_run(
                    "green", True, len(history), output_tail="o" * 5_000, started_at=f"{index}"
                )
            )
            trim_runs(state)
        path = write_state(root, SPEC, state="implementing", history=history, runs=state["runs"])
        self.assertLess(path.stat().st_size, 300_000)
        r = ("--root", root)
        code, payload = self.call("testrun", SPEC, "--phase", "green", "--cmd", "exit 0", *r)
        self.assertEqual(code, 0, payload)
        self.assertLess(state_file(root, SPEC).stat().st_size, 300_000)
        for argv in (("state", "get", SPEC), ("status",), ("next", SPEC)):
            with self.subTest(argv=argv):
                code, payload = self.call(*argv, *r)
                self.assertEqual(code, 0, payload)


def random_state(rng: random.Random) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Builds a random history with many runs over rounds, commands and commits."""
    history = path_to("verifying")
    for _ in range(rng.randint(0, 3)):
        history += [entry("verifying", "implementing"), entry("implementing", "verifying")]
    if rng.random() < 0.5:
        history.append(entry("verifying", "implementing"))
    commands = [TEST_CMD, "make lint", "pytest -x"]
    commit = 1
    runs: list[dict[str, Any]] = []
    index = 4
    for _ in range(rng.randint(51, 160)):
        index = min(len(history), index + (rng.random() < 0.05))
        commit = min(3, commit + (rng.random() < 0.02))  # commits only move forward
        phase = rng.choice(["red", "green", "green", "verify"])
        run = make_run(
            phase,
            rng.random() < 0.7,
            index,
            command=rng.choice(commands),
            commit=f"c{commit}",
            dirty=rng.choice([False, False, True, None]),
            started_at=f"t{len(runs)}",
        )
        if rng.random() < 0.1:
            del run["command_sha256"]
        if phase == "verify" and rng.random() < 0.1:
            run["proven_by"] = "OTHER"
        runs.append(run)
    return {"state": history[-1]["to"], "history": history, "runs": runs}, runs


class TrimDecisionsAC05Test(Case):
    """STATE-SIZE-AC05: trimming never changes a guard's decision."""

    def test_STATE_SIZE_AC05_guards_decide_the_same(self) -> None:
        from specone import shared_proof, workflow
        from specone.project import load_project
        from specone.state import Move, find_spec

        root = self.project(config=APP_TEST_CONFIG)
        project = load_project(str(root))
        spec = find_spec(project, SPEC)
        head = "c3"
        self.enterContext(mock.patch("specone.secrets.git_text", return_value=head))
        self.enterContext(
            mock.patch.object(workflow, "unchanged_since", lambda _p, _s, commit, h: commit == h)
        )
        rng = random.Random(20261223)  # noqa: S311 - test data, not secrets
        for case in range(40):
            full, _runs = random_state(rng)
            trimmed = {**full, "runs": list(full["runs"])}
            workflow.trim_runs(trimmed)

            # Every kept proof, at any commit (STATE-SIZE-AC04, review F1).
            proofs = [r for r in trimmed["runs"] if "proven_by" in r]

            def decide(state: dict[str, Any], proofs: list[Any] = proofs) -> list[Any]:
                every = shared_proof.AllRuns(runs=[("OTHER", r) for r in state["runs"]])
                with mock.patch.object(workflow, "all_runs", return_value=every):
                    move = Move(project, spec, state, "implementing", "verifying", "state")
                    runs = state["runs"]
                    return [
                        [r.code for r in workflow._red_green_guard(move)],
                        bool(workflow._verify_problems(project, spec, state)),
                        bool(workflow.verify_problems(project, spec, state)),
                        workflow.green_since_implementing(project, spec, state),
                        workflow.test_proven(project, spec, state, TEST_CMD),
                        [shared_proof.spoiled(every, r) is None for r in proofs],
                        runs[-1],
                        next(
                            (
                                r["commit"]
                                for r in reversed(runs)
                                if r["phase"] == "green" and r["matched"]
                            ),
                            None,
                        ),
                    ]

            with self.subTest(case=case):
                self.assertEqual(decide(trimmed), decide(full))

    def test_STATE_SIZE_AC05_context_and_handoff_same_last_runs(self) -> None:
        from specone import context
        from specone.workflow import trim_runs

        root = self.project(config=APP_TEST_CONFIG)
        r = ("--root", root)
        rng = random.Random(20261224)  # noqa: S311 - test data, not secrets
        for case in range(5):
            full, _runs = random_state(rng)
            trimmed = {**full, "runs": list(full["runs"])}
            trim_runs(trimmed)

            def shown(state: dict[str, Any]) -> list[Any]:
                write_state(root, SPEC, **state)
                bases: list[Any] = []

                def changed(_project: Any, base: Any) -> list[str]:
                    bases.append(base)
                    return []

                code, ctx = self.call("context", SPEC, *r)
                self.assertEqual(code, 0, ctx)
                with mock.patch.object(context, "changed_files", changed):
                    code, handoff = self.call("handoff", SPEC, "--note", "stop", *r)
                self.assertEqual(code, 0, handoff)
                return [ctx["state"]["last_run"], handoff["last_run"], bases]

            with self.subTest(case=case):
                self.assertEqual(shown(trimmed), shown(full))


class WriteLimitAC06Test(Case):
    """STATE-SIZE-AC06: no write makes a file the CLI cannot read."""

    def test_STATE_SIZE_AC06_oversized_write_refused_file_unchanged(self) -> None:
        root = self.project()
        r = ("--root", root)
        metrics = root / spec_rel(SPEC, "metrics.json")
        entries = [{"kind": "question", "value": "q" * 9_990, "step": None, "at": "x"}] * 99
        doc = {"schema_version": 1, "id": SPEC, "entries": entries, "summary": None}
        metrics.write_text(json.dumps(doc), encoding="utf-8")
        before = metrics.read_bytes()
        code, payload = self.call("metrics", "add", SPEC, "--question", "q" * 10_000, *r)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIn("metrics.json", payload["error"])
        self.assertIn("1000000", payload["error"].replace(",", ""))
        self.assertEqual(metrics.read_bytes(), before)
        path = write_state(root, SPEC, history=path_to("draft"))
        data = read_state(root, SPEC)
        data["question"] = "n" * 1_000_000
        path.write_text(json.dumps(data), encoding="utf-8")
        code, payload = self.call("state", "get", SPEC, *r)
        self.assertEqual(code, 1, payload)
        self.assertIn("too large", payload["error"])
        self.assertIn("git", payload["error"])
        self.assertNotIn("UTF-8", payload["error"])

    def test_STATE_SIZE_AC06_oversized_state_write_refused(self) -> None:
        root = self.project()
        r = ("--root", root)
        path = write_state(root, SPEC, history=path_to("draft"), note="n" * 995_000)
        before = path.read_bytes()
        code, payload = self.call("state", "set", SPEC, "blocked", "--question", "q" * 9_000, *r)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIn("state.json", payload["error"])
        self.assertIn("1000000", payload["error"].replace(",", ""))
        self.assertEqual(path.read_bytes(), before)


class ConfigAC07Test(Case):
    """STATE-SIZE-AC07: a non-UTF-8 config file gives a clear error."""

    def test_STATE_SIZE_AC07_non_utf8_config_named(self) -> None:
        root = self.project()
        (root / ".specone/config.toml").write_bytes(b'specs_dir = "sp\xe9cs"\n')
        code, payload = self.call("status", "--root", root)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIn(".specone/config.toml", payload["error"].replace(os.sep, "/"))
        self.assertIn("UTF-8", payload["error"])
        self.assertNotIn("internal error", payload["error"])

    def test_STATE_SIZE_AC07_too_deeply_nested_config_named(self) -> None:
        root = self.project()
        deep = "x = " + "[" * 5000 + "]" * 5000 + "\n"
        (root / ".specone/config.toml").write_text(deep, encoding="utf-8")
        code, payload = self.call("status", "--root", root)
        self.assertEqual(code, 1, payload)
        self.assertIn("invalid TOML", payload["error"])
        self.assertNotIn("internal error", payload["error"])

    def test_STATE_SIZE_AC07_guard_hook_still_allows(self) -> None:
        from specone.guard import hook_main

        root = self.project()
        (root / ".specone/config.toml").write_bytes(b"x = '\xff'\n")
        event = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(root)}
        out = io.StringIO()
        self.assertEqual(hook_main(io.StringIO(json.dumps(event)), out), 0)
        self.assertNotIn('"deny"', out.getvalue())

    def test_STATE_SIZE_AC07_superpowers_hook_never_fails(self) -> None:
        from tests.support import run_cli

        root = self.project()
        (root / ".specone/config.toml").write_bytes(b"x = '\xff'\n")
        event = {"tool_name": "Write", "tool_input": {"file_path": str(root / "a.md")}}
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))):
            code, _out, err = run_cli(["superpowers", "hook", "--root", str(root)])
        self.assertEqual(code, 0)
        self.assertNotIn("Traceback", err)
