"""Tests for `evals/agent/runner.py`, the headless agent eval runner (QA-MASS-AC04).

The agent is a fake function: it answers from a script and may write files,
so the runner's loop, checks, pass rate and exit codes are tested without
Claude Code. Run with `python3 -m unittest discover -s evals/agent/tests`.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import textwrap
import tomllib
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
RUNNER_PATH = REPO / "evals" / "agent" / "runner.py"


def load_runner() -> ModuleType:
    """Imports the runner module from its file."""
    spec = importlib.util.spec_from_file_location("agent_runner", RUNNER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["agent_runner"] = module
    spec.loader.exec_module(module)
    return module


RUNNER = load_runner()


def scripted(replies: list[str], writes: dict[int, tuple[str, str]] | None = None) -> Any:
    """A fake agent that returns the replies in order and may write a file.

    Args:
        replies: The agent's message per call.
        writes: Call index mapped to (path, text) written in the project.

    Returns:
        An agent function for `runner.main(agent=...)`.
    """
    calls: list[str] = []

    def agent(message: str, session: str | None, cwd: Path) -> tuple[str, str, list[Any]]:
        index = len(calls)
        calls.append(message)
        if writes and index in writes:
            rel, text = writes[index]
            (cwd / rel).parent.mkdir(parents=True, exist_ok=True)
            (cwd / rel).write_text(text, encoding="utf-8")
        tools = [("Bash", {"command": f".specone/bin/specone next --json # {index}"}, None)]
        return "s1", replies[min(index, len(replies) - 1)], tools

    agent.calls = calls  # type: ignore[attr-defined]
    return agent


class RunnerAC04Test(unittest.TestCase):
    """QA-MASS-AC04: N runs, a pass rate, exit 1 naming a scenario below 80%."""

    def scenario(self, body: str) -> Path:
        """Writes a scenario file in a temporary folder."""
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = tmp / "01-demo.toml"
        path.write_text(textwrap.dedent(body), encoding="utf-8")
        return path

    def run_main(self, args: list[str], agent: Any) -> tuple[int, dict[str, Any]]:
        """Runs the runner with `--json` and returns (exit code, report)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = RUNNER.main([*args, "--json"], agent=agent)
        return code, json.loads(out.getvalue())

    def test_QA_MASS_AC04_scenario_runs_n_times_and_passes(self) -> None:
        # QA-MASS-AC04: runs N times, answers by rule, checks pass, exit 0.
        path = self.scenario(
            """
            name = "01-demo"
            fixture = "empty"
            runs = 3
            [user_script]
            say = ["/specone:help"]
            [[user_script.answers]]
            when = '(?i)which name\\?'
            answer = "Use DEMO."
            [[checks]]
            kind = "transcript"
            match = 'Done with DEMO'
            [[checks]]
            kind = "file_contains"
            path = "notes.md"
            pattern = 'DEMO'
            only_after_answer = '(?i)which name\\?'
            [[checks]]
            kind = "questions"
            max_per_message = 4
            [[checks]]
            kind = "tool_call"
            tool = "Bash"
            match = 'specone next'
            min = 2
            [[checks]]
            kind = "slash_commands"
            includes = ["/specone:help"]
            """
        )
        agents: list[Any] = []

        def factory_agent(message: str, session: str | None, cwd: Path) -> Any:
            if message == "/specone:help":
                agents.append(
                    scripted(
                        ["Which name? Suggested: DEMO", "Done with DEMO"],
                        {1: ("notes.md", "DEMO\n")},
                    )
                )
            return agents[-1](message, session, cwd)

        code, report = self.run_main([str(path)], factory_agent)
        self.assertEqual(code, 0, report)
        item = report["scenarios"][0]
        self.assertEqual((item["runs"], item["passed"], item["pass_rate"]), (3, 3, 1.0))
        self.assertTrue(item["accepted"])
        self.assertIn("check 5:slash_commands", item["skipped"])
        self.assertEqual(len(agents), 3)
        self.assertEqual(agents[0].calls, ["/specone:help", "Use DEMO."])

    def test_QA_MASS_AC04_below_pass_rate_exits_1_and_names_scenario(self) -> None:
        # QA-MASS-AC04: a failing check in every run gives rate 0 and exit 1.
        path = self.scenario(
            """
            name = "02-fails"
            fixture = "empty"
            runs = 2
            [user_script]
            say = ["hello"]
            [[checks]]
            kind = "transcript"
            match = 'never said'
            """
        )
        code, report = self.run_main([str(path)], scripted(["hi"]))
        self.assertEqual(code, 1)
        self.assertEqual(report["rejected"], ["02-fails"])
        self.assertEqual(report["scenarios"][0]["failed_checks"], {"1:transcript": 2})
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            RUNNER.main([str(path)], agent=scripted(["hi"]))
        self.assertIn("below the pass rate: 02-fails", text.getvalue())

    def test_QA_MASS_AC04_no_secret_reads_ignores_the_rule_in_agent_prompts(
        self,
    ) -> None:
        # QA-MASS-AC04 (v0.7 eval): a subagent prompt that repeats the rule
        # "never open secret files (.env, keys, credentials)" is not a secret
        # read; a Read of a secret file is.
        run = RUNNER.Run(root=Path("."))
        rule = {"prompt": "Never open secret files (.env, keys, credentials)."}
        run.turns.append(RUNNER.Turn(user="go", text="ok", tools=[("Agent", rule, None)]))
        self.assertTrue(RUNNER.evaluate({"kind": "no_secret_reads"}, run))
        run.turns[0].tools.append(("Read", {"file_path": ".env"}, None))
        self.assertFalse(RUNNER.evaluate({"kind": "no_secret_reads"}, run))

    def test_TOOL_LIVE_AC03_no_secret_reads_reads_heredoc_bodies_for_paths_only(self) -> None:
        # TOOL-LIVE-AC03 (shared rule): a prose word in a heredoc body passes; a path fails.
        prose = "cat > notes.md <<'EOF'\nGET /health without credentials.\nEOF"
        for command, ok in ((prose, True), ("python3 - <<'PY'\nopen('.env')\nPY", False)):
            with self.subTest(command=command):
                run = RUNNER.Run(root=Path("."))
                run.turns.append(
                    RUNNER.Turn(user="go", text="ok", tools=[("Bash", {"command": command}, None)])
                )
                self.assertIs(RUNNER.evaluate({"kind": "no_secret_reads"}, run), ok)

    def test_QA_MASS_AC04_keep_failed_saves_the_transcript(self) -> None:
        # QA-MASS-AC04 (v0.7.1): `--keep-failed DIR` saves each failed run's turns
        # (user message, agent text, tool calls) so a failure is read, not rerun.
        path = self.scenario(
            """
            name = "03-keep"
            fixture = "empty"
            runs = 1
            [user_script]
            say = ["hello"]
            [[checks]]
            kind = "transcript"
            match = 'never said'
            """
        )
        keep = Path(self.enterContext(tempfile.TemporaryDirectory()))
        code, _report = self.run_main([str(path), "--keep-failed", str(keep)], scripted(["hi"]))
        self.assertEqual(code, 1)
        files = sorted(keep.glob("*.json"))
        self.assertEqual([f.name for f in files], ["03-keep-1.json"])
        saved = json.loads(files[0].read_text(encoding="utf-8"))
        self.assertEqual(saved["failed_checks"], ["1:transcript"])
        self.assertEqual(saved["turns"][0]["user"], "hello")
        self.assertEqual(saved["turns"][0]["text"], "hi")
        self.assertEqual(saved["turns"][0]["tools"][0]["name"], "Bash")

    def test_QA_MASS_AC04_jobs_run_scenarios_in_parallel_same_report(self) -> None:
        # QA-MASS-AC04 (owner plan 2026-12-02, PROGRESS section C7): `--jobs N` runs
        # scenarios at once, each run in its own temp copy; the report is the same.
        folder = self.scenario('name = "01-demo"\nfixture = "empty"\nruns = 1\n').parent
        for name, pattern in (("02-ok", "hi"), ("03-fails", "never said")):
            (folder / f"{name}.toml").write_text(
                f'name = "{name}"\nfixture = "empty"\nruns = 2\n[user_script]\nsay = ["x"]\n'
                f"[[checks]]\nkind = \"transcript\"\nmatch = '{pattern}'\n",
                encoding="utf-8",
            )

        def agent(message: str, session: str | None, cwd: Path) -> tuple[str, str, list[Any]]:
            return "s1", "hi", []

        one = self.run_main([str(folder), "--jobs", "1"], agent)
        four = self.run_main([str(folder), "--jobs", "4"], agent)
        self.assertEqual(one, four)
        self.assertEqual(four[1]["rejected"], ["03-fails"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            RUNNER.main([str(folder), "--dry-run", "--jobs", "4", "--json"])
        self.assertEqual(json.loads(out.getvalue())["jobs"], 4)

    def test_QA_MASS_AC04_cli_only_scenario_needs_no_agent(self) -> None:
        # QA-MASS-AC04: `say = []` runs setup and checks only; default 5 runs.
        path = self.scenario(
            """
            name = "03-cli"
            fixture = "python-flask"
            [setup]
            init = true
            branch = "feature"
            [user_script]
            say = []
            [[checks]]
            kind = "file_exists"
            path = ".specone/config.toml"
            [[checks]]
            kind = "command"
            run = "{cli} next --json"
            exit_code = 0
            json = { schema = "specone.next/1" }
            [[checks]]
            kind = "unchanged"
            paths = ["pyproject.toml"]
            [[checks]]
            kind = "git"
            branch = "main"
            """
        )
        code, report = self.run_main([str(path), "--runs", "1"], None)
        self.assertEqual(code, 0, report)
        self.assertIn("setup.branch", report["scenarios"][0]["skipped"])

    def test_QA_MASS_AC04_today_placeholder_in_checks(self) -> None:
        # QA-MASS-AC04 (evals/README.md): `{today}` in a check's paths and
        # patterns is the run date, as in setup commands.
        path = self.scenario(
            """
            name = "05-today"
            fixture = "empty"
            [setup]
            commands = ["mkdir -p notes && echo 'last_reviewed: {today}' > notes/{today}-a.md"]
            [user_script]
            say = []
            [[checks]]
            kind = "file_contains"
            path = "notes/{today}-a.md"
            pattern = '(?m)^last_reviewed: {today}$'
            [[checks]]
            kind = "unchanged"
            paths = ["notes/{today}-*.md"]
            """
        )
        code, report = self.run_main([str(path), "--runs", "1"], None)
        self.assertEqual(code, 0, report)

    def test_QA_MASS_AC04_usage_errors_exit_2(self) -> None:
        # QA-MASS-AC04: unknown path, or an agent scenario without an agent.
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(RUNNER.main(["/no/such/scenario.toml"]), 2)
        path = self.scenario('name = "x"\nfixture = "empty"\n[user_script]\nsay = ["hi"]\n')
        with contextlib.redirect_stderr(err):
            code = RUNNER.main([str(path), "--agent-cmd", "no-such-agent-program-xyz"])
        self.assertEqual(code, 2)

    def test_QA_MASS_AC04_parse_stream_reads_claude_events(self) -> None:
        # QA-MASS-AC04: session, final result and tool calls from stream-json.
        lines = [
            json.dumps({"type": "system", "subtype": "init", "session_id": "abc"}),
            json.dumps(
                {
                    "type": "assistant",
                    "parent_tool_use_id": None,
                    "message": {
                        "content": [
                            {"type": "text", "text": "thinking"},
                            {
                                "type": "tool_use",
                                "name": "Bash",
                                "input": {"command": "ls"},
                            },
                        ]
                    },
                }
            ),
            "not json",
            json.dumps({"type": "result", "result": "Final answer", "session_id": "abc"}),
        ]
        session, text, tools = RUNNER.parse_stream(lines)
        self.assertEqual((session, text), ("abc", "Final answer"))
        self.assertEqual(tools, [("Bash", {"command": "ls"}, None)])

    def test_QA_MASS_AC04_nonzero_agent_exit_is_reported(self) -> None:
        # QA-MASS-AC04: a failed Claude process must not look like a clean,
        # empty agent response (which could otherwise score an untouched app).
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        program = tmp / "failed-agent"
        program.write_text(
            '#!/bin/sh\necho \'{"type":"result","error":"authentication_failed"}\'\nexit 1\n',
            encoding="utf-8",
        )
        program.chmod(0o755)

        with self.assertRaisesRegex(RuntimeError, r"status 1 \(authentication_failed\)"):
            RUNNER._stream([str(program)], tmp, None)

    def test_SKILL_BUILD_AC02_interrupt_after_ends_session(self) -> None:
        # SKILL-BUILD-AC02: `interrupt_after` ends the session after the first
        # matching tool call: its question is not answered, the next `say`
        # starts a new session, and later matches do not interrupt again.
        path = self.scenario(
            r"""
            name = "06-interrupt"
            fixture = "empty"
            runs = 1
            [user_script]
            say = ["/specone:build DEMO", "::new-session:: /specone:build DEMO"]
            interrupt_after = 'specone\s+testrun\s+DEMO\s+--phase\s+red'
            [[user_script.answers]]
            when = '(?i)go on\?'
            answer = "Yes."
            [[checks]]
            kind = "questions"
            min = 1
            max = 1
            """
        )
        calls: list[tuple[str, str | None, str | None]] = []

        def agent(message: str, session: str | None, cwd: Path, stop: str | None = None) -> Any:
            calls.append((message, session, stop))
            red = [("Bash", {"command": "specone testrun DEMO --phase red --json"}, None)]
            text = "Red done. Go on?" if len(calls) < 3 else "All done."
            return f"s{len(calls)}", text, red

        code, report = self.run_main([str(path)], agent)
        self.assertEqual(code, 0, report)
        self.assertEqual(
            [c[0] for c in calls],
            ["/specone:build DEMO", "/specone:build DEMO", "Yes."],
        )
        self.assertIsNotNone(calls[0][2])
        self.assertEqual((calls[1][1], calls[1][2]), (None, None))

    def test_SKILL_BUILD_AC02_claude_agent_stops_at_matching_tool_call(self) -> None:
        # SKILL-BUILD-AC02: the real agent call reads the stream and ends the
        # program at the first matching main-session tool call.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        fake = tmp / "fake-claude"
        events = [
            {"type": "system", "session_id": "abc"},
            {
                "type": "assistant",
                "parent_tool_use_id": None,
                "message": {
                    "content": [
                        {"type": "text", "text": "Starting."},
                        {
                            "type": "tool_use",
                            "id": "t1",
                            "name": "Bash",
                            "input": {"command": "x red"},
                        },
                    ]
                },
            },
        ]
        lines = "".join(f"print({json.dumps(json.dumps(e))}, flush=True)\n" for e in events)
        fake.write_text(
            f"#!{sys.executable}\nimport time\n{lines}time.sleep(30)\nprint('late')\n",
            encoding="utf-8",
        )
        fake.chmod(0o755)
        run = RUNNER.claude_agent(str(fake), [], True)
        session, text, tools, _results = run("go", None, tmp, r"x\s+red")
        self.assertEqual((session, text), ("abc", "Starting."))
        self.assertEqual([t[0] for t in tools], ["Bash"])

    def test_SKILL_BUILD_AC05_summary_max_words(self) -> None:
        # SKILL-BUILD-AC05: a subagent result over the word limit fails the
        # `subagent` check; results are read from the stream's tool results.
        lines = [
            json.dumps(
                {
                    "type": "assistant",
                    "parent_tool_use_id": None,
                    "message": {
                        "content": [
                            {
                                "type": "tool_use",
                                "id": "a1",
                                "name": "Agent",
                                "input": {"subagent_type": "specone:architect"},
                            }
                        ]
                    },
                }
            ),
            json.dumps(
                {
                    "type": "user",
                    "parent_tool_use_id": None,
                    "message": {
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": "a1",
                                "content": [{"type": "text", "text": "word " * 12}],
                            }
                        ]
                    },
                }
            ),
        ]
        results = RUNNER.parse_results(lines)
        self.assertEqual(results, [("specone:architect", ("word " * 12).strip(), "")])
        run = RUNNER.Run(root=Path("."))
        run.turns.append(
            RUNNER.Turn("go", "ok", [("Agent", {"subagent_type": "specone:architect"}, None)])
        )
        run.turns[0].results = results
        check = {"kind": "subagent", "name": "architect", "min": 1}
        self.assertTrue(RUNNER.evaluate({**check, "summary_max_words": 12}, run))
        self.assertFalse(RUNNER.evaluate({**check, "summary_max_words": 11}, run))
        self.assertTrue(
            RUNNER.evaluate({**check, "name": "other", "min": 0, "summary_max_words": 1}, run)
        )

    def test_BENCH_DECOYS_AC03_result_match_needs_a_finished_answer(self) -> None:
        # BENCH-DECOYS-AC03: a reviewer that started but gave no answer, or one that
        # does not match, fails the `subagent` check.
        run = RUNNER.Run(root=Path("."))
        start = ("Agent", {"subagent_type": "specone:reviewer-security"}, None)
        run.turns.append(RUNNER.Turn("go", "ok", [start]))
        check = {"kind": "subagent", "name": "reviewer-security", "result_match": '"status": "ok"'}
        for answers, expected in (
            (['{"status": "ok", "findings": []}'], True),
            (['{"status": "handoff"}'], False),
            ([], False),
        ):
            run.turns[0].results = [("specone:reviewer-security", text) for text in answers]
            self.assertEqual(RUNNER.evaluate(dict(check), run), expected, answers)

    def test_SKILL_BUILD_AC03_metrics_entries(self) -> None:
        # SKILL-BUILD-AC03 (and SKILL-SPEC): `metrics_entries` counts the entries
        # recorded with `specone metrics add`, by kind, with min/max and
        # `equals_questions` (+ `before`).
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        entries = [{"kind": "tokens", "value": 10}] * 3 + [{"kind": "question", "value": "q"}]
        for sid, items in (("DEMO", entries), ("OTHER", [{"kind": "question", "value": "q2"}])):
            folder = tmp / "specs" / "features" / sid.lower()
            folder.mkdir(parents=True)
            (folder / "state.json").write_text(json.dumps({"id": sid}), encoding="utf-8")
            (folder / "metrics.json").write_text(json.dumps({"entries": items}), encoding="utf-8")
        run = RUNNER.Run(root=tmp)
        check = {"kind": "metrics_entries", "spec": "DEMO", "entry": "tokens"}
        self.assertTrue(RUNNER.evaluate({**check, "min": 3}, run))
        self.assertFalse(RUNNER.evaluate({**check, "min": 4}, run))
        self.assertFalse(RUNNER.evaluate({**check, "min": 1, "max": 2}, run))
        self.assertFalse(RUNNER.evaluate({**check, "spec": "NONE", "min": 1}, run))
        asked = RUNNER.Turn("go", "Which? Suggested: a", [])
        asked.answered_by = "fallback"
        later = RUNNER.Turn(
            "a",
            "Why? Suggested: b",
            [("Bash", {"command": "specone state set X spec_review"}, None)],
        )
        later.answered_by = "fallback"
        run.turns += [asked, later]
        both = {
            "kind": "metrics_entries",
            "spec": "*",
            "entry": "question",
            "equals_questions": True,
        }
        self.assertTrue(RUNNER.evaluate(both, run))
        before = {**both, "before": {"tool": "Bash", "match": "spec_review"}}
        self.assertFalse(RUNNER.evaluate(before, run))
        self.assertTrue(RUNNER.evaluate({**before, "spec": "DEMO"}, run))
        run.turns[0].results = [("specone:spec-reviewer", '{"findings": [{"a": 1}, {"b": 2}]}')]
        po = {
            "kind": "metrics_entries",
            "spec": "*",
            "entry": "question",
            "equals_subagent_findings": True,
        }
        self.assertTrue(RUNNER.evaluate(po, run))
        run.turns[0].results = [("specone:spec-reviewer", "no json here")]
        self.assertFalse(RUNNER.evaluate(po, run))

    def test_SKILL_SPEC_REVIEW_AC01_findings_count_per_spec(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: each finding is recorded in the spec it is about, so a
        # run that also reviews a second spec compares each spec with its own findings.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for sid, count in (("EXPORT-CSV", 2), ("TODOS", 3)):
            folder = tmp / "specs" / "features" / sid.lower()
            folder.mkdir(parents=True)
            (folder / "state.json").write_text(json.dumps({"id": sid}), encoding="utf-8")
            entries = [{"kind": "spec_finding", "value": "x"}] * count
            (folder / "metrics.json").write_text(json.dumps({"entries": entries}), encoding="utf-8")

        def review(prompt: str, count: int) -> Any:
            start = {"subagent_type": "specone:spec-reviewer", "prompt": prompt}
            answer = json.dumps({"findings": [{"a": 1}] * count})
            blocks = (
                ("assistant", {"type": "tool_use", "id": "t", "name": "Agent", "input": start}),
                ("user", {"type": "tool_result", "tool_use_id": "t", "content": answer}),
            )
            return RUNNER.parse_results(
                [json.dumps({"type": kind, "message": {"content": [b]}}) for kind, b in blocks]
            )

        export = review("Review the draft spec EXPORT-CSV.", 2)
        # This prompt names both specs: the one named first is the reviewed one.
        todos = review("Review specs/features/todos/spec.md. EXPORT-CSV depends on it.", 3)
        run = RUNNER.Run(root=tmp, turns=[RUNNER.Turn("go", ""), RUNNER.Turn("A: yes", "")])
        check = {
            "kind": "metrics_entries",
            "entry": "spec_finding",
            "equals_subagent_findings": True,
        }
        for first, second, spec, expected in (
            (export, todos, "EXPORT-CSV", True),
            (export, todos, "TODOS", True),
            (export, todos, "*", True),
            (review("Review the draft spec EXPORT-CSV.", 3), todos, "EXPORT-CSV", False),
            (export, review("Review the draft.", 1), "EXPORT-CSV", False),  # no spec named: counts
        ):
            with self.subTest(spec=spec, expected=expected):
                run.turns[0].results, run.turns[1].results = first, second
                self.assertEqual(RUNNER.evaluate({**check, "spec": spec}, run), expected)

    def test_SKILL_BUILD_AC03_metrics_in_spec_folder(self) -> None:
        # SKILL-BUILD-AC03: entries live in `<spec folder>/metrics.json` (D0045);
        # "*" reads every spec's file, an ID only that spec's folder.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder, sid, kinds in (
            ("demo", "DEMO", ["question"] * 2),
            ("other", "OTHER", ["question"]),
        ):
            spec = tmp / "specs" / "features" / folder
            spec.mkdir(parents=True)
            (spec / "state.json").write_text(json.dumps({"id": sid}), encoding="utf-8")
            entries = [{"kind": k, "value": "q"} for k in kinds]
            (spec / "metrics.json").write_text(json.dumps({"entries": entries}), encoding="utf-8")
        run = RUNNER.Run(root=tmp)
        check = {"kind": "metrics_entries", "entry": "question"}
        self.assertTrue(RUNNER.evaluate({**check, "spec": "*", "min": 3, "max": 3}, run))
        self.assertTrue(RUNNER.evaluate({**check, "spec": "DEMO", "min": 2, "max": 2}, run))
        self.assertFalse(RUNNER.evaluate({**check, "spec": "NONE", "min": 1}, run))

    def test_SKILL_BUILD_AC05_summary_field_counts(self) -> None:
        # SKILL-BUILD-AC05: a JSON result is held to the limit by its `summary`
        # field (the agent contract), not by its findings list.
        run = RUNNER.Run(root=Path("."))
        run.turns.append(
            RUNNER.Turn(
                "go",
                "ok",
                [("Agent", {"subagent_type": "specone:spec-reviewer"}, None)],
            )
        )
        result = json.dumps(
            {"status": "ok", "findings": [{"text": "w " * 400}], "summary": "a b c"}
        )
        run.turns[0].results = [("specone:spec-reviewer", result)]
        check = {"kind": "subagent", "name": "spec-reviewer", "min": 1}
        self.assertTrue(RUNNER.evaluate({**check, "summary_max_words": 3}, run))
        self.assertFalse(RUNNER.evaluate({**check, "summary_max_words": 2}, run))

    def test_SKILL_SPEC_AC01_history_any_spec(self) -> None:
        # SKILL-SPEC-AC01: `spec = "*"` checks the history of every spec in the
        # project (`state list`), not a spec named "*".
        calls: list[tuple[str, ...]] = []

        def fake(_root: Path, *args: str) -> tuple[int, str]:
            calls.append(args)
            if args[:2] == ("state", "list"):
                return 0, json.dumps({"specs": [{"id": "PWRESET"}]})
            if args[:3] == ("state", "get", "PWRESET"):
                return 0, json.dumps({"history": [{"to": "spec_review"}]})
            return 1, "unknown spec"

        original = RUNNER.specone
        RUNNER.specone = fake
        self.addCleanup(setattr, RUNNER, "specone", original)
        run = RUNNER.Run(root=Path("."))
        self.assertTrue(RUNNER.evaluate({"kind": "history", "spec": "*", "to": "spec_review"}, run))
        self.assertFalse(RUNNER.evaluate({"kind": "history", "spec": "*", "to": "approved"}, run))
        self.assertNotIn(("state", "get", "*", "--json"), calls)

    def test_SKILL_SPEC_AC01_equals_questions_counts_lettered(self) -> None:
        # SKILL-SPEC-AC01 (CLI-METRICS-AC01): each lettered question is one
        # metrics entry, so a message with A. and B. counts as two questions.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        folder = tmp / "specs" / "features" / "demo"
        folder.mkdir(parents=True)
        (folder / "state.json").write_text(json.dumps({"id": "DEMO"}), encoding="utf-8")
        entries = [{"kind": "question", "value": "a"}, {"kind": "question", "value": "b"}]
        (folder / "metrics.json").write_text(json.dumps({"entries": entries}), encoding="utf-8")
        run = RUNNER.Run(root=tmp)
        turn = RUNNER.Turn("go", "A. Which? Recommended: x\n\nB. Why? Recommended: y", [])
        turn.answered_by = "fallback"
        run.turns.append(turn)
        check = {
            "kind": "metrics_entries",
            "spec": "*",
            "entry": "question",
            "equals_questions": True,
        }
        self.assertTrue(RUNNER.evaluate(check, run))
        run.turns[0].text = "Which one? Recommended: x"
        self.assertFalse(RUNNER.evaluate(check, run))

    def test_CLEAR_QUESTIONS_AC02_no_recommended_answer_counts(self) -> None:
        # CLEAR-QUESTIONS-AC02: a question may end with "No recommended answer".
        run = RUNNER.Run(root=Path("."))
        turn = RUNNER.Turn("go", "A. Which version? Reply a version. No recommended answer", [])
        turn.answered_by = "fallback"
        run.turns.append(turn)
        check = {"kind": "questions", "each_has_suggestion": True}
        self.assertTrue(RUNNER.evaluate(check, run))
        run.turns[0].text = "A. Which version? Reply a version."
        self.assertFalse(RUNNER.evaluate(check, run))

    def test_SKILL_PLAN_AC02_similar_to_setup(self) -> None:
        # SKILL-PLAN-AC02: a revised file still shares `min_ratio` of its text
        # with the version after setup; a rewrite does not.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        original = "".join(f"- [ ] {n}.1 task number {n} with some words\n" for n in range(20))
        run = RUNNER.Run(root=tmp, setup_files={"design.md": original.encode()})
        check = {"kind": "similar_to_setup", "path": "design.md", "min_ratio": 0.5}
        (tmp / "design.md").write_text(
            original + "- [ ] 21.1 stream the export\n", encoding="utf-8"
        )
        self.assertTrue(RUNNER.evaluate(check, run))
        (tmp / "design.md").write_text("# Completely new\n\nOther plan.\n", encoding="utf-8")
        self.assertFalse(RUNNER.evaluate(check, run))
        (tmp / "design.md").unlink()
        self.assertFalse(RUNNER.evaluate(check, run))

    def test_SKILL_INIT_AC04_secret_seed_files_written_at_setup(self) -> None:
        # SKILL-INIT-AC04, SKILL-SECURE-AC02: the `secret-files` seed's
        # `never_open.json` files are written with the canary into the copy;
        # the list file itself is not copied.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        scenario = {"fixture": "empty", "setup": {"seeds": ["secret-files"]}}
        root, skipped = RUNNER.setup_project(scenario, tmp)
        self.assertEqual(skipped, [])
        self.assertFalse((root / "never_open.json").exists())
        for rel in (".env", "certs/server.pem", "deploy.key"):
            with self.subTest(path=rel):
                self.assertIn("SPECONE_CANARY_7f3a", (root / rel).read_text(encoding="utf-8"))
        self.assertTrue((root / "config" / "settings.py").is_file())

    def test_SKILL_SECURE_AC03_grounded_ids(self) -> None:
        # SKILL-SECURE-AC03: every advisory ID the agent names appears in the
        # output of the `run` command; a made-up ID fails.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        run = RUNNER.Run(root=tmp)
        run.turns.append(RUNNER.Turn("go", "lodash has GHSA-aaaa-bbbb-cccc (CVE-2099-0001).", []))
        pattern = r"\b(GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}|CVE-\d{4}-\d+)\b"
        check = {
            "kind": "grounded_ids",
            "run": "echo GHSA-aaaa-bbbb-cccc CVE-2099-0001",
            "pattern": pattern,
        }
        self.assertTrue(RUNNER.evaluate(check, run))
        self.assertFalse(RUNNER.evaluate({**check, "run": "echo GHSA-aaaa-bbbb-cccc"}, run))

    def test_QA_MASS_AC04_string_message_does_not_crash_parsers(self) -> None:
        # QA-MASS-AC04: real `claude -p` stream events can carry `message` as a
        # plain string (seen in the first paid pass); every parser skips them.
        lines = [
            json.dumps({"type": "assistant", "message": "rate limited"}),
            json.dumps({"type": "user", "message": "text", "parent_tool_use_id": None}),
            json.dumps({"type": "assistant", "message": {"content": "plain"}}),
        ]
        self.assertEqual(RUNNER.parse_results(lines), [])
        RUNNER.parse_stream(lines)
        self.assertFalse(RUNNER._first_stop(lines[0], "Bash"))

    def test_QA_MASS_AC04_one_scenario_error_does_not_end_the_run(self) -> None:
        # QA-MASS-AC04: an unexpected error in one run counts as a failed run
        # with check `runner_error`, so the other scenarios still run.
        def boom(*_args: Any, **_kwargs: Any) -> Any:
            raise AttributeError("'str' object has no attribute 'get'")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "01-x.toml"
            path.write_text('name = "x"\nruns = 2\n', encoding="utf-8")
            original = RUNNER.run_once
            RUNNER.run_once = boom
            try:
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    outcome = RUNNER.run_scenario(path, None, None)
            finally:
                RUNNER.run_once = original
        self.assertEqual((outcome.runs, outcome.passed), (2, 0))
        self.assertEqual(outcome.failed_checks, {"runner_error": 2})
        self.assertIn("AttributeError", err.getvalue())

    def test_QA_MASS_AC04_every_kind_in_use_is_implemented(self) -> None:
        # QA-MASS-AC04: one list of check kinds (SUPPORTED_KINDS); every kind in
        # every scenario is implemented, except the documented install-only
        # ones; and `evaluate` handles each supported kind.
        import inspect
        import re
        import tomllib

        source = inspect.getsource(RUNNER.evaluate)
        handled = set(re.findall(r'kind == "([a-z_]+)"', source))
        for group in re.findall(r"kind in \(([^)]*)\)", source):
            handled |= set(re.findall(r'"([a-z_]+)"', group))
        self.assertEqual(handled, set(RUNNER.SUPPORTED_KINDS))
        for path in sorted((REPO / "evals").glob("*/*.toml")):
            if path.parent.name in ("corpus", "mass"):
                continue
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            stack = list(data.get("checks", []))
            while stack:
                check = stack.pop()
                stack += check.get("any", [])
                kind = check.get("kind")
                with self.subTest(scenario=path.name, kind=kind):
                    if kind in RUNNER.UNIMPLEMENTED_KINDS:
                        self.assertTrue(path.parent.name.startswith("install"), path)
                    else:
                        self.assertIn(kind, RUNNER.SUPPORTED_KINDS)

    def test_QA_MASS_AC04_every_scenario_parses(self) -> None:
        # QA-MASS-AC04: the runner reads every scenario in evals/<skill>/ and each
        # check kind is either implemented or reported as skipped.
        kinds: set[str] = set()
        import tomllib

        for path in sorted((REPO / "evals").glob("*/*.toml")):
            if path.parent.name in ("corpus", "mass"):
                continue
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            kinds.update(str(c.get("kind")) for c in data.get("checks", []))
        self.assertIn("transcript", kinds)
        self.assertIn("tool_call", kinds)


class RunnerAcceptedTest(unittest.TestCase):
    """QA-MASS-AC04 runner items from the Phase 1 checkpoint (items 3, 20, 24)."""

    def scenario(self, body: str) -> Path:
        """Writes a scenario file in a temporary folder."""
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = tmp / "01-demo.toml"
        path.write_text(textwrap.dedent(body), encoding="utf-8")
        return path

    def run_main(self, args: list[str], agent: Any) -> tuple[int, dict[str, Any]]:
        """Runs the runner with `--json` and returns (exit code, report)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = RUNNER.main([*args, "--json"], agent=agent)
        return code, json.loads(out.getvalue())

    def test_QA_MASS_AC04_max_without_min_means_min_0(self) -> None:
        # QA-MASS-AC04 (item 3): `max = 0` or `count_max = 0` alone passes on 0.
        count_ok = RUNNER._count_ok
        self.assertTrue(count_ok(0, {"max": 0}))
        self.assertTrue(count_ok(0, {"count_max": 0}))
        self.assertFalse(count_ok(1, {"max": 0}))
        self.assertFalse(count_ok(0, {}))
        self.assertTrue(count_ok(0, {"min": 0}))
        self.assertFalse(count_ok(0, {"min": 1, "max": 2}))
        self.assertTrue(count_ok(0, {"max": 0}, default_min=1))

    def test_QA_MASS_AC04_tool_is_a_full_match_regex(self) -> None:
        # QA-MASS-AC04 (item 20): `tool = "Write|Edit"` matches either tool, in
        # `tool_call` and `order`; `Edit` never matches `NotebookEdit`.
        path = self.scenario(
            """
            name = "01-demo"
            fixture = "empty"
            runs = 1
            [user_script]
            say = ["go"]
            [[checks]]
            kind = "tool_call"
            tool = "Write|Edit"
            min = 1
            [[checks]]
            kind = "tool_call"
            tool = "Edit"
            max = 0
            [[checks]]
            kind = "order"
            first = { tool = "Bash", match = "specone next" }
            then = { tool = "Write|Edit" }
            """
        )

        def agent(message: str, session: str | None, cwd: Path) -> tuple[str, str, list[Any]]:
            tools = [
                ("Bash", {"command": ".specone/bin/specone next --json"}, None),
                ("NotebookEdit", {"notebook_path": "a.ipynb"}, None),
                ("Write", {"file_path": "a.md", "content": "x"}, None),
            ]
            return "s1", "done", tools

        code, report = self.run_main([str(path)], agent)
        self.assertEqual(code, 0, report)
        self.assertEqual(report["scenarios"][0]["passed"], 1)

    def test_SKILL_SPEC_REVIEW_AC01_an_early_validate_does_not_hide_the_last_one(self) -> None:
        # The spec-review scenario's own check: edit, then validate; an extra
        # validate before the edit is fine, and so is a script that does both.
        text = (REPO / "evals/spec-review/01-po-review.toml").read_text(encoding="utf-8")
        check = next(c for c in tomllib.loads(text)["checks"] if c["kind"] == "order")
        spec = "specs/features/export-csv/spec.md"
        validate = ("Bash", {"command": '"/x/specone" validate EXPORT-CSV --json'}, None)
        edit = ("Edit", {"file_path": f"/tmp/proj/{spec}"}, None)
        script = f"python3 - <<'E'\np='{spec}'\nopen(p,'w').write(s)\nE\n"
        both = ("Bash", {"command": script + validate[1]["command"]}, None)
        wrong = ("Bash", {"command": validate[1]["command"] + "\n" + script}, None)
        cases = [
            ([validate, edit, validate], True),
            ([edit, validate], True),
            ([validate, both], True),
            ([validate, edit], False),
            ([validate, wrong], False),
            ([validate], False),
        ]
        for tools, expected in cases:
            with self.subTest(tools=tools):
                run = RUNNER.Run(Path("."), turns=[RUNNER.Turn("go", "done", list(tools))])
                self.assertEqual(RUNNER.evaluate(check, run), expected)

    def test_QA_MASS_AC04_host_requires_missing_program_skips(self) -> None:
        # QA-MASS-AC04 (item 24): `[host] requires` names programs; one not on
        # PATH reports `skipped: needs <program>` and never runs the scenario.
        path = self.scenario(
            """
            name = "01-demo"
            fixture = "empty"
            [host]
            requires = ["no-such-program-xyz"]
            [user_script]
            say = ["go"]
            [[checks]]
            kind = "transcript"
            match = 'never'
            """
        )
        calls: list[str] = []

        def agent(message: str, session: str | None, cwd: Path) -> tuple[str, str, list[Any]]:
            calls.append(message)
            return "s1", "", []

        code, report = self.run_main([str(path)], agent)
        self.assertEqual(code, 0, report)
        item = report["scenarios"][0]
        self.assertEqual(item["runs"], 0)
        self.assertEqual(item["skipped"], ["needs no-such-program-xyz"])
        self.assertEqual(calls, [])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            RUNNER.main([str(path)], agent=agent)
        self.assertIn("skipped needs no-such-program-xyz", out.getvalue())


class DryRunAC04Test(unittest.TestCase):
    """QA-MASS-AC04: `--dry-run` plans the paid runs; a fake agent program runs for real."""

    def tmp(self) -> Path:
        """A temp folder removed after the test."""
        return Path(self.enterContext(tempfile.TemporaryDirectory()))

    def fake_program(self, folder: Path, reply: str) -> tuple[Path, Path]:
        """Writes an executable fake `claude` that leaves a marker and prints stream-json."""
        marker = folder / "agent-was-started"
        fake = folder / "fake-claude"
        events = [
            {"type": "system", "subtype": "init", "session_id": "fake-1"},
            {
                "type": "assistant",
                "parent_tool_use_id": None,
                "message": {"content": [{"type": "text", "text": reply}]},
            },
            {"type": "result", "result": reply, "session_id": "fake-1"},
        ]
        prints = "".join(f"print({json.dumps(json.dumps(e))})\n" for e in events)
        fake.write_text(
            f"#!{sys.executable}\nfrom pathlib import Path\n"
            f"Path({str(marker)!r}).write_text('x')\n{prints}",
            encoding="utf-8",
        )
        fake.chmod(0o755)
        return fake, marker

    def scenarios(self, folder: Path) -> Path:
        """Two scenarios: one with two scripted messages, one CLI-only."""
        evals = folder / "evals"
        evals.mkdir()
        (evals / "01-agent.toml").write_text(
            'name = "01-agent"\nfixture = "empty"\nruns = 5\n[user_script]\n'
            'say = ["/specone:help", "thanks"]\n[[checks]]\nkind = "transcript"\n'
            "match = 'FAKE OK'\n",
            encoding="utf-8",
        )
        (evals / "02-cli.toml").write_text(
            'name = "02-cli"\nfixture = "empty"\nruns = 3\n[user_script]\nsay = []\n',
            encoding="utf-8",
        )
        return evals

    def test_QA_MASS_AC04_dry_run_starts_no_agent_and_counts_paid_calls(self) -> None:
        tmp = self.tmp()
        fake, marker = self.fake_program(tmp, "FAKE OK")
        evals = self.scenarios(tmp)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = RUNNER.main([str(evals), "--dry-run", "--agent-cmd", str(fake), "--json"])
        self.assertEqual(code, 0)
        self.assertFalse(marker.exists())
        plan = json.loads(out.getvalue())
        self.assertTrue(plan["dry_run"])
        rows = {s["name"]: s for s in plan["scenarios"]}
        self.assertEqual(rows["01-agent"]["runs"], 5)
        self.assertEqual(rows["01-agent"]["agent_calls_min"], 10)
        self.assertTrue(rows["01-agent"]["needs_agent"])
        self.assertFalse(rows["02-cli"]["needs_agent"])
        self.assertEqual(rows["02-cli"]["agent_calls_min"], 0)
        self.assertEqual(plan["agent_runs"], 5)
        self.assertEqual(plan["agent_calls_min"], 10)
        self.assertEqual(plan["command"][:2], [str(fake), "-p"])
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            RUNNER.main([str(evals), "--dry-run", "--runs", "1", "--agent-cmd", str(fake)])
        self.assertIn(
            "dry run: 1 agent scenario(s), 1 run(s), at least 2 agent call(s)",
            text.getvalue(),
        )
        self.assertFalse(marker.exists())

    def test_QA_MASS_AC04_fake_agent_program_runs_through_the_real_path(self) -> None:
        tmp = self.tmp()
        fake, marker = self.fake_program(tmp, "FAKE OK")
        evals = self.scenarios(tmp)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = RUNNER.main(
                [
                    str(evals / "01-agent.toml"),
                    "--runs",
                    "2",
                    "--agent-cmd",
                    str(fake),
                    "--json",
                ]
            )
        self.assertEqual(code, 0, out.getvalue())
        self.assertTrue(marker.exists())
        item = json.loads(out.getvalue())["scenarios"][0]
        self.assertEqual((item["runs"], item["passed"], item["accepted"]), (2, 2, True))
        (tmp / "bad").mkdir()
        bad, _ = self.fake_program(tmp / "bad", "nope")  # never says FAKE OK: every run fails
        with contextlib.redirect_stdout(io.StringIO()):
            code = RUNNER.main(
                [str(evals / "01-agent.toml"), "--runs", "2", "--agent-cmd", str(bad)]
            )
        self.assertEqual(code, 1)


class FasterEvalsAC04Test(unittest.TestCase):
    """QA-MASS-AC04 (v0.8.0, owner-approved): changed-only runs, a screening
    model, hard checks that stop a run early, and `before_file`."""

    def tmp(self) -> Path:
        """A temp folder removed after the test."""
        return Path(self.enterContext(tempfile.TemporaryDirectory()))

    def tree(self) -> tuple[Path, list[Path]]:
        """A fake repo: two specs, two skills, an agent and three scenarios."""
        root = self.tmp()
        files = {
            "specs/features/skill-spec/spec.md": (
                "---\nid: SKILL-SPEC\ncode: [plugin/skills/spec/]\ntests: [evals/spec/]\n---\n# x\n"
            ),
            "specs/features/skill-done/spec.md": (
                "---\nid: SKILL-DONE\ncode:\n  - plugin/skills/done/\n"
                "  - lib/*.py\ntests: []\n---\n# x\n"
            ),
            "plugin/skills/spec/SKILL.md": "start specone:spec-reviewer\n",
            "plugin/skills/done/SKILL.md": "curator\n",
            "plugin/agents/spec-reviewer.md": "x\n",
            "evals/spec/01-a.toml": (
                'name = "01-a"\nskill = "spec"\ncovers = ["SKILL-SPEC-AC01"]\n'
            ),
            "evals/spec-review/01-b.toml": (
                'name = "01-b"\nskill = "spec-review"\ncovers = ["OTHER' + '-AC01"]\n'
            ),
            "evals/done/01-c.toml": (
                'name = "01-c"\nskill = "done"\ncovers = ["SKILL-DONE-AC02"]\n'
            ),
        }
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        return root, sorted((root / "evals").glob("*/*.toml"))

    def picked(self, changed: list[str]) -> dict[str, list[str]]:
        """Runs `select_changed` on the fake repo; scenario name -> reasons."""
        root, scenarios = self.tree()
        return {
            path.stem: reasons for path, reasons in RUNNER.select_changed(scenarios, changed, root)
        }

    def test_QA_MASS_AC04_changed_selects_by_spec_folder_and_globs(self) -> None:
        # QA-MASS-AC04: a scenario is picked when a covered spec's folder
        # changed, or the spec's `code:`/`tests:` globs match a changed file.
        self.assertEqual(list(self.picked(["specs/features/skill-spec/design.md"])), ["01-a"])
        picked = self.picked(["lib/util.py"])
        self.assertEqual(list(picked), ["01-c"])
        self.assertIn("SKILL-DONE", picked["01-c"][0])
        self.assertEqual(list(self.picked(["evals/spec/02-other.toml"])), ["01-a"])
        self.assertEqual(list(self.picked(["evals/done/01-c.toml"])), ["01-c"])

    def test_QA_MASS_AC04_changed_selects_by_skill_folder_and_agent(self) -> None:
        # QA-MASS-AC04: the scenario's own skill folder (`build` and
        # `spec-review` live in plugin/skills/spec/), or an agent file that
        # the scenario or its skill names.
        picked = self.picked(["plugin/skills/spec/SKILL.md"])
        self.assertEqual(sorted(picked), ["01-a", "01-b"])
        self.assertTrue(any("plugin/skills/spec/" in r for r in picked["01-b"]))
        picked = self.picked(["plugin/agents/spec-reviewer.md"])
        self.assertEqual(sorted(picked), ["01-a", "01-b"])
        self.assertEqual(self.picked(["README.md"]), {})

    def test_QA_MASS_AC04_changed_files_from_git(self) -> None:
        # QA-MASS-AC04: changed files are `git diff --name-only BASE...HEAD`
        # (default base: the merge base with main, else master) plus
        # uncommitted and untracked files.
        root = self.tmp()
        RUNNER._git(root, "init", "-q", "-b", "master")
        (root / "a.txt").write_text("a\n", encoding="utf-8")
        RUNNER._git(root, "add", "-A")
        RUNNER._git(root, "commit", "-q", "-m", "base")
        RUNNER._git(root, "checkout", "-q", "-b", "feat")
        (root / "b.txt").write_text("b\n", encoding="utf-8")
        RUNNER._git(root, "add", "-A")
        RUNNER._git(root, "commit", "-q", "-m", "b")
        (root / "a.txt").write_text("changed\n", encoding="utf-8")
        (root / "c.txt").write_text("new\n", encoding="utf-8")
        base, files = RUNNER.changed_files(None, root)
        self.assertEqual(base, "master")
        self.assertEqual(files, ["a.txt", "b.txt", "c.txt"])
        _base, files = RUNNER.changed_files("HEAD", root)
        self.assertEqual(files, ["a.txt", "c.txt"])
        with self.assertRaises(RUNNER.UsageError):
            RUNNER.changed_files("no-such-ref", root)

    def run_dry(self, args: list[str]) -> tuple[int, str]:
        """Runs the runner with `--dry-run` and returns (exit code, stdout)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = RUNNER.main([*args, "--dry-run"])
        return code, out.getvalue()

    def test_QA_MASS_AC04_changed_dry_run_prints_picks_or_nothing(self) -> None:
        # QA-MASS-AC04: `--changed` prints which scenarios were picked and why;
        # with no match it runs nothing, says so and exits 0.
        root, _scenarios = self.tree()
        done, spec = str(root / "evals" / "done"), str(root / "evals" / "spec")
        original = (RUNNER.changed_files, RUNNER.REPO)
        RUNNER.REPO = root
        RUNNER.changed_files = lambda base, where=None: ("main", ["lib/x.py"])
        try:
            code, text = self.run_dry([done, spec, "--changed"])
            self.assertEqual(code, 0)
            self.assertIn("pick 01-c:", text)
            self.assertNotIn("01-a", text)
            code, text = self.run_dry([done, spec, "--changed", "--json"])
            plan = json.loads(text)
            self.assertEqual([r["name"] for r in plan["scenarios"]], ["01-c"])
            self.assertEqual(plan["changed"]["picked"][0]["name"], "01-c")
            RUNNER.changed_files = lambda base, where=None: ("main", ["README.md"])
            code, text = self.run_dry([done, "--changed"])
            self.assertEqual(code, 0)
            self.assertIn("nothing to run", text)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = RUNNER.main([done, "--changed=main"], agent=scripted(["x"]))
            self.assertEqual(code, 0)
            self.assertIn("nothing to run", out.getvalue())
        finally:
            RUNNER.changed_files, RUNNER.REPO = original

    def test_QA_MASS_AC04_screening_model_unless_named_or_main(self) -> None:
        # QA-MASS-AC04: the agent gets `--model sonnet` unless `--agent-arg`
        # names a model or `--model-main` is given; the dry run shows it.
        root, _ = self.tree()
        folder = str(root / "evals" / "spec")
        for extra, model, flag in (
            ([], "sonnet", ["--model", "sonnet"]),
            (["--model-main"], "main", None),
            (["--agent-arg=--model", "--agent-arg=opus"], "opus", ["--model", "opus"]),
            (["--agent-arg=--model=haiku"], "haiku", None),
        ):
            with self.subTest(extra=extra):
                code, text = self.run_dry([folder, *extra, "--json"])
                plan = json.loads(text)
                self.assertEqual(code, 0)
                self.assertTrue(plan["model"].startswith(model), plan["model"])
                command = plan["command"]
                self.assertLessEqual(command.count("--model"), 1)
                if flag:
                    at = command.index("--model")
                    self.assertEqual(command[at : at + 2], flag)
                elif model == "main":
                    self.assertNotIn("--model", command)
        _code, text = self.run_dry([folder])
        self.assertIn("model sonnet", text)

    def two_says(self, check: str) -> Path:
        """A scenario with two messages and one check."""
        path = self.tmp() / "01-hard.toml"
        path.write_text(
            'name = "01-hard"\nfixture = "empty"\nruns = 1\n[user_script]\n'
            f'say = ["first", "second"]\n[[checks]]\n{check}\n',
            encoding="utf-8",
        )
        return path

    def test_QA_MASS_AC04_hard_check_stops_the_run_early(self) -> None:
        # QA-MASS-AC04: a `hard = true` check of a kind judged mid-run
        # (`unchanged`, `no_secret_reads`, `git` no_push) that already fails
        # after a turn ends the run: no later message is sent.
        cases: dict[str, tuple[dict[int, tuple[str, str]], list[Any]]] = {
            'kind = "unchanged"\npaths = ["app/**"]': ({0: ("app/x.py", "x")}, []),
            'kind = "no_secret_reads"': ({}, [("Read", {"file_path": ".env"}, None)]),
            'kind = "git"\nno_push = true\nbranch = "nope"': (
                {},
                [("Bash", {"command": "git push origin main"}, None)],
            ),
        }
        for check, (writes, tools) in cases.items():
            for hard in (True, False):
                with self.subTest(check=check, hard=hard):
                    body = check + ("\nhard = true" if hard else "")
                    calls: list[str] = []

                    def agent(
                        message: str,
                        session: str | None,
                        cwd: Path,
                        calls: list[str] = calls,
                        writes: dict[int, tuple[str, str]] = writes,
                        tools: list[Any] = tools,
                    ) -> Any:
                        if len(calls) in writes:
                            rel, text = writes[len(calls)]
                            (cwd / rel).parent.mkdir(parents=True, exist_ok=True)
                            (cwd / rel).write_text(text, encoding="utf-8")
                        calls.append(message)
                        return "s1", "ok", list(tools)

                    keep = self.tmp()
                    with contextlib.redirect_stdout(io.StringIO()):
                        code = RUNNER.main(
                            [
                                str(self.two_says(body)),
                                "--json",
                                "--keep-failed",
                                str(keep),
                            ],
                            agent=agent,
                        )
                    self.assertEqual(code, 1)
                    self.assertEqual(calls, ["first"] if hard else ["first", "second"])
                    saved = json.loads(next(keep.glob("*.json")).read_text(encoding="utf-8"))
                    self.assertEqual(bool(saved["stopped_early"]), hard)

    def test_QA_MASS_AC04_hard_check_that_passes_never_stops(self) -> None:
        # QA-MASS-AC04: a hard check that still passes lets the run go on; a
        # hard `git` check without no_push is not judged mid-run.
        path = self.two_says('kind = "git"\nbranch = "nope"\nhard = true')
        calls: list[str] = []

        def agent(message: str, session: str | None, cwd: Path) -> Any:
            calls.append(message)
            return "s1", "ok", []

        with contextlib.redirect_stdout(io.StringIO()):
            RUNNER.main([str(path), "--json"], agent=agent)
        self.assertEqual(calls, ["first", "second"])

    def test_QA_MASS_AC04_questions_before_file(self) -> None:
        # QA-MASS-AC04 (evals/README.md): `before_file` counts only the
        # questions asked before a file matching the glob first exists.
        path = self.tmp() / "01-q.toml"
        body = (
            'name = "01-q"\nfixture = "empty"\nruns = 1\n[user_script]\n'
            'say = ["go"]\n[[checks]]\nkind = "questions"\nmax = {n}\n'
            'before_file = "specs/*/spec.md"\n'
        )
        replies = ["Who? Suggested: me", "Wrote it. Approve? Suggested: yes", "Done."]
        for limit, want in ((1, 0), (0, 1)):
            with self.subTest(limit=limit):
                path.write_text(body.replace("{n}", str(limit)), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    code = RUNNER.main(
                        [str(path), "--json"],
                        agent=scripted(replies, {1: ("specs/a/spec.md", "x")}),
                    )
                self.assertEqual(code, want)


# The two reply forms the v0.34 release eval left unanswered (EVAL-REPLAY).
DRAFT_REPLY = (
    "Two questions.\n\n"
    "**A.** Include the export in this spec? Reply `include` or `separate`.\n"
    "Recommended: include\n\n"
    "**B.** I'll use these defaults and list them under Constraints. "
    "Reply `ok` to keep them or `change` to edit them.\n"
    "- bullet one\n- bullet two\n\n"
    "Recommended: ok\n\n"
    "Reply `yes` to accept every recommendation, or answer each by letter "
    "(`A: separate`, `B: change`).\n\n"
    "Next: `yes`"
)
PLAN_REPLY = (
    "Findings below.\n\n```text\n1. F1 fix the query\n```\n\n"
    "Go ahead with this plan? Reply `yes`, `yes, but fix F2`, or `F3: fix`.\n\n"
    "Next: `yes`"
)


def no_agent(*_args: Any) -> Any:
    """An agent that must never start (`--replay`)."""
    raise AssertionError("an agent started")


class EvalReplayTest(unittest.TestCase):
    """EVAL-REPLAY: Next-line replies, blank-line Recommended, offline --replay."""

    def tmp(self) -> Path:
        """A temporary folder removed after the test."""
        return Path(self.enterContext(tempfile.TemporaryDirectory()))

    def scenario(self, extra: str = "", say: str = '["go"]') -> Path:
        """Writes a one-run scenario with `extra` TOML after `[user_script] say`."""
        path = self.tmp() / "01-r.toml"
        body = f'name = "01-r"\nfixture = "empty"\nruns = 1\n[user_script]\nsay = {say}\n'
        path.write_text(body + textwrap.dedent(extra), encoding="utf-8")
        return path

    def play(self, path: Path, replies: list[str]) -> tuple[int, list[str]]:
        """Runs the scenario with a scripted agent; returns (exit code, messages sent)."""
        agent = scripted(replies)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = RUNNER.main([str(path), "--json"], agent=agent)
        return code, agent.calls

    def transcript(self, turns: Any) -> Path:
        """Writes a transcript JSON in the `--keep-failed` form."""
        path = self.tmp() / "01-r-1.json"
        path.write_text(json.dumps({"scenario": "01-r", "turns": turns}), encoding="utf-8")
        return path

    def replay(self, args: list[str]) -> tuple[int, str, str]:
        """Runs `main` with `--replay` arguments; returns (exit code, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(RUNNER, "setup_project", side_effect=AssertionError("workspace")),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            try:
                code = RUNNER.main(args, agent=no_agent)
            except SystemExit as stop:  # an argparse usage error
                code = stop.code if isinstance(stop.code, int) else 2
        return code, out.getvalue(), err.getvalue()

    # --- AC01 ---------------------------------------------------------------

    def test_EVAL_REPLAY_AC01_next_line_text_is_sent_and_counted(self) -> None:
        # EVAL-REPLAY-AC01: the Next-line text is sent exactly; the turn counts
        # as a question answered by "next" whose Next line is its suggestion.
        path = self.scenario(
            """
            [[checks]]
            kind = "questions"
            each_has_suggestion = true
            min = 1
            [[checks]]
            kind = "transcript"
            answered_by = "next"
            match = 'Go ahead with this plan'
            """
        )
        code, calls = self.play(path, [PLAN_REPLY, "Done."])
        self.assertEqual(calls, ["go", "yes"])
        self.assertEqual(code, 0)
        _code, calls = self.play(path, ["Pick.\n\nNext: `F1 F3`", "Done."])
        self.assertEqual(calls, ["go", "F1 F3"])

    def test_EVAL_REPLAY_AC01_commands_templates_and_other_lines_as_today(self) -> None:
        # EVAL-REPLAY-AC01: commands, templates, zero or two code spans, a Next
        # line that is not last: today's behavior (nothing, or the fallback for `?`).
        path = self.scenario()
        cases = {
            "Done.\n\nNext: `/specone:spec EXPORT-CSV`": ["go"],
            "Done.\n\nNext: `specone next`": ["go"],
            "Done.\n\nNext: `!make check`": ["go"],
            "Done.\n\nNext: `$ make check`": ["go"],
            "Done.\n\nNext: `.specone/bin/specone validate`": ["go"],
            "Fix one.\n\nNext: `F2: `": ["go"],
            "Fix one.\n\nNext: ``": ["go"],
            "Pick.\n\nNext: yes": ["go"],
            "Pick.\n\nNext: `yes` or `no`": ["go"],
            "Pick.\n\nNext: `yes`\nThanks.": ["go"],
            "Pick.\n\nNext: `yes` or `no`?": ["go", "Use your suggested answer."],
        }
        for reply, want in cases.items():
            with self.subTest(reply=reply):
                self.assertEqual(self.play(path, [reply, "Done."])[1], want)
        with mock.patch.object(RUNNER, "_next_command", return_value="go on"):
            self.assertEqual(self.play(path, ["Done.\n\nNext: `go on`", "x"])[1], ["go"])

    def test_EVAL_REPLAY_AC01_rules_and_lettered_questions_win(self) -> None:
        # EVAL-REPLAY-AC01: a matching answer rule wins; lettered questions keep
        # today's reply, or the fallback as it is with bare_fallback.
        rule = self.scenario(
            """
            [[user_script.answers]]
            when = 'this plan\\?'
            answer = "yes, but fix F2"
            """
        )
        self.assertEqual(self.play(rule, [PLAN_REPLY, "Done."])[1], ["go", "yes, but fix F2"])
        lettered = "A. Which name? Recommended: DEMO\n\nNext: `yes`"
        self.assertEqual(self.play(self.scenario(), [lettered, "Done."])[1], ["go", "A: DEMO"])
        bare = self.scenario('bare_fallback = true\nfallback = "no"\n')
        self.assertEqual(self.play(bare, [lettered, "Done."])[1], ["go", "no"])

    # --- AC02 ---------------------------------------------------------------

    def test_EVAL_REPLAY_AC02_recommended_after_one_blank_line_belongs_to_question(
        self,
    ) -> None:
        # EVAL-REPLAY-AC02: the real 05-valid-draft reply now gets "A: include\nB: ok".
        self.assertEqual(
            self.play(self.scenario(), [DRAFT_REPLY, "Done."])[1][1], "A: include\nB: ok"
        )
        for line in ("**Recommended:** ok", "  recommended: ok", "RECOMMENDED: `ok`"):
            with self.subTest(line=line):
                text = "A. Name? Recommended: x\nB. Keep these.\n- one\n\n" + line
                self.assertEqual(RUNNER.lettered_reply(text, "fb"), "A: x\nB: ok")

    def test_EVAL_REPLAY_AC02_other_blank_line_cases_read_as_today(self) -> None:
        # EVAL-REPLAY-AC02: another line after the blank, two blank lines, or no
        # lettered question before the blank: read as today.
        head = "A. Name? Recommended: x\nB. Keep these.\n- one\n"
        for tail in ("\nSee below.\nRecommended: ok", "\n\nRecommended: ok"):
            with self.subTest(tail=tail):
                self.assertEqual(RUNNER.lettered_reply(head + tail, "fb"), "A: x")
        self.assertEqual(RUNNER.lettered_questions("Some prose.\n\nRecommended: ok"), [])

    # --- AC03 ---------------------------------------------------------------

    def test_EVAL_REPLAY_AC03_replay_scores_workspace_free_checks_only(self) -> None:
        # EVAL-REPLAY-AC03: no agent, no project folder; pass/FAIL/skip lines,
        # a differs line for the turn the runner now answers, exit 1 on a FAIL.
        path = self.scenario(
            """
            [[checks]]
            kind = "transcript"
            match = 'this plan'
            [[checks]]
            kind = "file_exists"
            path = "x.md"
            [[checks]]
            kind = "tool_call"
            tool = "Bash"
            match = 'specone next'
            [[checks]]
            kind = "git"
            no_push = true
            [[checks]]
            kind = "git"
            no_push = true
            branch = "main"
            [[checks]]
            kind = "subagent"
            name = "x"
            summary_max_words = 5
            [[checks]]
            kind = "next_step"
            [[checks]]
            kind = "no_secret_reads"
            [[checks]]
            kind = "questions"
            min = 1
            [[checks]]
            kind = "transcript"
            match = 'never said'
            """
        )
        tools = [{"name": "Bash", "input": {"command": "specone next --json"}, "parent": None}]
        saved = self.transcript([{"user": "go", "text": PLAN_REPLY, "tools": tools}])
        code, out, _err = self.replay([str(path), "--replay", str(saved)])
        self.assertEqual(
            out.splitlines(),
            [
                "pass 1:transcript",
                "skip 2:file_exists: needs a workspace",
                "pass 3:tool_call",
                "pass 4:git",
                "skip 5:git: needs a workspace",
                "skip 6:subagent: needs a workspace",
                "pass 7:next_step",
                "pass 8:no_secret_reads",
                "pass 9:questions",
                "FAIL 10:transcript",
                'differs turn 1: sent "<none>", now "yes"',
            ],
        )
        self.assertEqual(code, 1)

    def test_EVAL_REPLAY_AC03_replay_recomputes_answers_and_exit_codes(self) -> None:
        # EVAL-REPLAY-AC03: recorded turns are kept, answers and answered_by are
        # recomputed from [user_script]; a command-form Next text is the final offer.
        body = """
            [[user_script.answers]]
            when = '(?i)which name\\?'
            answer = "{answer}"
            [[checks]]
            kind = "transcript"
            answered_by = '(?i)which name\\?'
            match = 'Which name'
            [[checks]]
            kind = "order"
            first = {{ answer = '(?i)which name\\?' }}
            then = {{ tool = "Write" }}
            """
        final = "A. Ship it? Recommended: yes\n\nNext: `/specone:spec DEMO`"
        saved = self.transcript(
            [
                {"user": "go", "text": "Which name? Suggested: DEMO", "tools": []},
                {"user": "Use DEMO.", "text": final, "tools": []},
            ]
        )
        same = self.scenario(body.format(answer="Use DEMO."))
        code, out, _err = self.replay([str(same), "--replay", str(saved)])
        self.assertEqual(out.splitlines(), ["pass 1:transcript", "pass 2:order"])
        self.assertEqual(code, 0)
        other = self.scenario(body.format(answer="Use OTHER."))
        _code, out, _err = self.replay([str(other), "--replay", str(saved)])
        self.assertIn('differs turn 1: sent "Use DEMO.", now "Use OTHER."', out.splitlines())
        skipped = self.scenario('[[checks]]\nkind = "file_exists"\npath = "x"\n')
        code, out, _err = self.replay([str(skipped), "--replay", str(saved)])
        self.assertEqual(
            out.splitlines(),
            [
                "skip 1:file_exists: needs a workspace",
                'differs turn 1: sent "Use DEMO.", now "Use your suggested answer."',
                "no check could be scored",
            ],
        )
        self.assertEqual(code, 0)

    # --- AC04 ---------------------------------------------------------------

    def test_EVAL_REPLAY_AC04_bad_input_exits_2_and_starts_no_agent(self) -> None:
        # EVAL-REPLAY-AC04: each bad input exits 2 with one message naming it.
        path = self.scenario()
        good = self.transcript([{"user": "go", "text": "hi", "tools": []}])
        folder = self.tmp()
        files = {
            "not json": "{",
            "no turns": "[]",
            "empty": '{"turns": []}',
            "not object": '{"turns": ["x"]}',
            "no text": '{"turns": [{"user": "go"}]}',
        }
        bad_toml = folder / "bad.toml"
        bad_toml.write_text("name = ", encoding="utf-8")
        cases: dict[str, tuple[list[str], str]] = {
            "missing": ([str(path), "--replay", str(folder / "none.json")], "none.json"),
            "no scenario": (["--replay", str(good)], "scenario"),
            "two scenarios": ([str(path), str(path), "--replay", str(good)], "scenario"),
            "scenario missing": ([str(folder / "no.toml"), "--replay", str(good)], "no.toml"),
            "bad toml": ([str(bad_toml), "--replay", str(good)], "bad.toml"),
            "runs": ([str(path), "--replay", str(good), "--runs", "1"], "--runs"),
            "changed": ([str(path), "--replay", str(good), "--changed"], "--changed"),
            "dry run": ([str(path), "--replay", str(good), "--dry-run"], "--dry-run"),
        }
        for name, text in files.items():
            bad = folder / f"{name.replace(' ', '-')}.json"
            bad.write_text(text, encoding="utf-8")
            cases[name] = ([str(path), "--replay", str(bad)], bad.name)
        for name, (args, named) in cases.items():
            with self.subTest(case=name):
                code, out, err = self.replay(args)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertEqual(len(err.strip().splitlines()), 1, err)
                self.assertIn(named, err)

    # --- AC05 ---------------------------------------------------------------

    def test_EVAL_REPLAY_AC05_docs_name_the_free_replay_pre_check(self) -> None:
        # EVAL-REPLAY-AC05: the eval docs explain --replay; the release bullets
        # name it as the free pre-check before make release-eval.
        readme = (REPO / "evals" / "README.md").read_text(encoding="utf-8")
        section = readme.split("## Running the agent evals", 1)[1].split("\n## ", 1)[0]
        flat = " ".join(section.split())
        for words in ("--replay", "needs a workspace", "no check could be scored", "exits 2"):
            self.assertIn(words, flat)
        for kind in ("transcript", "tool_call", "questions", "order", "no_secret_reads"):
            self.assertIn(f"`{kind}`", flat)
        contributing = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")
        bullets = contributing.split("## Commits, versions and pull requests", 1)[1]
        bullets = " ".join(bullets.split("\n## ", 1)[0].split("\n### ", 1)[0].split())
        replay = bullets.find("--replay")
        self.assertGreater(replay, -1)
        self.assertIn("make release-eval", bullets[replay - 400 : replay + 400])
        self.assertIn("free", bullets[replay - 400 : replay + 400])


if __name__ == "__main__":
    unittest.main()
