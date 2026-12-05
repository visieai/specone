# ruff: noqa: N802  (test names carry the uppercase AC ID, QA-MASS design)
"""Tests for `evals/ab/runner.py`, the A/B benchmark runner (QA-MASS-AC06, plan G).

No model runs here. The agent is a fake program that prints Claude Code's
`stream-json`; on side B (it sees `--plugin-dir`) it asks one question, and
when resumed with the answer it starts a subagent and copies the task's
reference files into the workspace; on side A it does nothing. That drives
the real paths: dry run, workspace, setup, answers, scoring, jobs, report
and gate.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
AB_DIR = REPO / "evals" / "ab"
SCHEMA_CHECK = REPO / "plugin" / "cli" / "tests" / "schema_check.py"
TASK = "notes-api-py/01-filter-by-tag"
TASK_DIR = AB_DIR / "tasks" / TASK
SERIES = "library-django-py/02-export-members-csv"
# AC IDs are built here: specone's trace reads this file and these specs do not exist.
AC = "AC"


def load(name: str, path: Path) -> ModuleType:
    """Imports a module from its file."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


AB = load("ab_runner", AB_DIR / "runner.py")
SCHEMAS = load("ab_schema_check", SCHEMA_CHECK)
SCHEMA = json.loads((AB_DIR / "ab-run-2.schema.json").read_text(encoding="utf-8"))

_FAKE = """
import json, os, shutil, sys
from pathlib import Path
argv = sys.argv[1:]
msg = argv[argv.index("-p") + 1]
log = Path(os.environ["FAKE_AB_LOG"])
with log.open("a") as f:
    f.write(json.dumps({"msg": msg, "plugin": "--plugin-dir" in argv,
                        "resume": "--resume" in argv, "cwd": os.getcwd()}) + "\\n")
side_b = "--plugin-dir" in argv
text = "Done."
tools = []
if side_b and msg.startswith("/specone:"):
    text = "Should an unknown tag return a 404? Suggested: no"
elif side_b:
    ref = Path(os.environ["FAKE_AB_REF"])
    for p in ref.rglob("*"):
        if p.is_file():
            t = Path.cwd() / p.relative_to(ref)
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(p, t)
    tools = [("Agent", {"prompt": "plan"}), ("Bash", {"command": "python -m unittest"}),
             ("Edit", {"file_path": "x"}), ("Bash", {"command": "python -m unittest"})]
events = [{"type": "system", "session_id": "fake-1"}]
for name, data in tools:
    events.append({"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
        {"type": "tool_use", "id": "t", "name": name, "input": data}]}})
events.append({"type": "result", "result": text, "session_id": "fake-1",
               "usage": {"input_tokens": 100, "output_tokens": 20}})
for e in events:
    print(json.dumps(e))
"""


class AbAC06Test(unittest.TestCase):
    """QA-MASS-AC06: A/B runs, scoring (plan G.2), report and the D0030 gate."""

    def tmp(self) -> Path:
        """A temp folder removed after the test."""
        return Path(self.enterContext(tempfile.TemporaryDirectory()))

    def fake(self, tmp: Path) -> Path:
        """Writes the fake agent program."""
        path = tmp / "fake-claude"
        path.write_text(f"#!{sys.executable}\n{_FAKE}", encoding="utf-8")
        path.chmod(0o755)
        return path

    def run_main(self, args: list[str]) -> tuple[int, str]:
        """Runs main and returns (exit code, stdout)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = AB.main(args)
        return code, out.getvalue()

    # --- side A is plain ----------------------------------------------------------------

    def test_QA_MASS_AC06_both_sides_turn_off_installed_plugins(self) -> None:
        # Side A must be plain prompting: a specone plugin installed in the user's
        # Claude Code must not load on either side; only side B adds the plugin
        # under test (found on 2026-12-05: side A recorded red/green runs).
        settings_dir = self.tmp()
        (settings_dir / "settings.json").write_text(
            json.dumps({"enabledPlugins": {"specone@specone": True, "other@market": True}})
        )
        for side in ("a", "b"):
            with self.subTest(side=side):
                argv = AB.agent_argv("claude", side, [], user_settings=settings_dir / "settings.json")
                i = argv.index("--settings")
                plugins = json.loads(argv[i + 1])["enabledPlugins"]
                self.assertEqual(plugins, {"specone@specone": False, "other@market": False})
                self.assertEqual("--plugin-dir" in argv, side == "b")

    def test_QA_MASS_AC06_specone_off_without_user_settings(self) -> None:
        # No settings file (or a broken one): specone is still turned off.
        missing = self.tmp() / "none.json"
        argv = AB.agent_argv("claude", "a", [], user_settings=missing)
        plugins = json.loads(argv[argv.index("--settings") + 1])["enabledPlugins"]
        self.assertEqual(plugins, {"specone@specone": False})

    def test_QA_MASS_AC06_side_a_with_specone_loaded_is_an_error(self) -> None:
        # A side A stream whose init event lists a specone plugin is not plain.
        init = json.dumps({"type": "system", "subtype": "init", "plugins": [{"name": "specone"}]})
        self.assertIn("specone", AB.side_problem("a", [init]))
        self.assertIsNone(AB.side_problem("b", [init]))
        plain = json.dumps({"type": "system", "subtype": "init", "plugins": [{"name": "firecrawl"}]})
        self.assertIsNone(AB.side_problem("a", [plain]))
        no_b = json.dumps({"type": "system", "subtype": "init", "plugins": []})
        self.assertIn("specone", AB.side_problem("b", [no_b]))

    # --- plan and dry run ---------------------------------------------------------------

    def test_QA_MASS_AC06_dry_run_prints_runs_and_minimum_calls_and_starts_nothing(
        self,
    ) -> None:
        tmp = self.tmp()
        fake = self.fake(tmp)
        log = tmp / "log.jsonl"
        with mock.patch.dict(os.environ, {"FAKE_AB_LOG": str(log)}):
            code, out = self.run_main(["--agent-cmd", str(fake), "--json"])
            yes_code, _ = self.run_main(
                ["--agent-cmd", str(fake), "--dry-run", "--yes"]
            )
        self.assertEqual((code, yes_code), (0, 0))
        self.assertFalse(log.exists())  # --dry-run wins over --yes
        report = json.loads(out)
        self.assertEqual(SCHEMAS.check(report, SCHEMA), [])
        plan = report["plan"]
        self.assertTrue(report["dry_run"])
        self.assertEqual(len(plan["tasks"]), 30)
        self.assertEqual(plan["runs_per_side"], 3)
        self.assertEqual(
            plan["agent_runs"], 180
        )  # 30 tasks x 2 sides x 3 runs (plan G.3)
        self.assertEqual(plan["per_side"]["a"], {"runs": 90, "calls_min": 90})
        self.assertEqual(plan["per_side"]["b"], {"runs": 90, "calls_min": 90})
        self.assertEqual(plan["agent_calls_min"], 180)
        self.assertEqual(set(plan["types"]), set(AB.VERIFY.TYPES))  # every G.1 type
        self.assertEqual(plan["types"]["series"], 3)
        self.assertNotIn("--plugin-dir", plan["commands"]["a"])
        self.assertIn("--plugin-dir", plan["commands"]["b"])
        _, text = self.run_main(["--task", TASK, "--runs", "2", "--dry-run"])
        self.assertIn(
            "dry run: 1 task(s) x 2 side(s) x 2 run(s) = 4 agent run(s)", text
        )
        self.assertIn("side B: 2 run(s), at least 2 call(s)", text)
        self.assertIn("--yes", text)

    def test_QA_MASS_AC06_type_filter_and_usage_errors(self) -> None:
        self.assertEqual(
            AB.list_tasks(types=["series"]),
            [
                f"library-django-py/0{n}-export-{w}-csv"
                for n, w in ((1, "books"), (2, "members"), (3, "loans"))
            ],
        )
        self.assertEqual(self.run_main(["--type", "nope"])[0], 2)
        self.assertEqual(self.run_main(["--task", "x/y"])[0], 2)
        self.assertEqual(self.run_main(["--jobs", "0"])[0], 2)

    def test_QA_MASS_AC06_b_steps_follow_the_task_type(self) -> None:
        self.assertEqual(AB.b_messages(TASK, "Add X"), ["/specone:spec Add X"])
        fix = "shop-api-fastapi-py/02-cart-quantity-bug"
        self.assertEqual(AB.b_messages(fix, "Bug"), ["/specone:fix Bug"])
        self.assertEqual(
            AB.b_messages("blog-next-node/02-comment-xss", "x"), ["/specone:security"]
        )
        resume = "bookings-express-node/01-cancel-booking-resume"
        self.assertEqual(AB.b_messages(resume, "x"), ["/specone:spec BOOK-CANCEL"])

    # --- answers and stream ------------------------------------------------------------

    def test_QA_MASS_AC06_answers_first_matching_pattern_else_approval_else_default(
        self,
    ) -> None:
        answers = AB.load_answers(TASK_DIR / "answers.toml")
        self.assertIn(
            "empty list", AB.answer_for(["What if the tag is unknown?"], answers)
        )
        self.assertEqual(AB.answer_for(["Anything else?"], answers), answers["default"])
        self.assertEqual(
            AB.answer_for(["Do you approve the acceptance criteria?"], answers),
            "Approved.",
        )
        self.assertTrue(AB.expected_question("Do you approve these ACs?", answers))
        self.assertTrue(
            AB.expected_question("Should the tag be case-sensitive?", answers)
        )
        self.assertFalse(AB.expected_question("Shall I continue?", answers))
        self.assertEqual(
            AB.questions(
                "Intro.\nWhich order should results use? Suggested: oldest\nOk."
            ),
            ["Which order should results use? Suggested: oldest"],
        )

    def test_QA_MASS_AC06_out_of_scope_ignores_allowed_and_tool_files(self) -> None:
        scope = AB.load_scope(TASK_DIR / "scope.toml")
        changed = [
            "notes_api/handlers.py",
            "tests/test_new.py",
            ".specone/config.toml",
            "specs/features/tag/spec.md",
            "AGENTS.md",
            "notes_api/store.py",
        ]
        self.assertEqual(AB.out_of_scope(changed, scope), ["notes_api/store.py"])

    def test_QA_MASS_AC06_rework_loops_and_fresh_agents_from_the_stream(self) -> None:
        tools = [
            ("Edit", {}),
            ("Bash", {"command": "python -m unittest"}),
            ("Edit", {}),
            ("Agent", {"prompt": "review"}, None),
            ("Bash", {"command": "ls"}),
            ("Bash", {"command": "python3 -m unittest discover"}),
            ("Bash", {"command": "node --test"}),
            ("Write", {}),
            ("Task", {}, "parent"),
            ("Bash", {"command": "specone testrun X"}),
        ]
        self.assertEqual(AB.rework_loops(tools), 2)
        self.assertEqual(AB.fresh_agents(tools), 2)

    # --- workspace and test scoring ------------------------------------------------------

    def test_QA_MASS_AC06_score_restores_original_tests_and_counts(self) -> None:
        tmp = self.tmp()
        ws = tmp / "notes-api-py"
        AB.prepare_workspace(TASK, ws)
        base = AB.score(TASK, ws, tmp / "s1")
        self.assertEqual(base["regressions"], 0)
        self.assertLess(base["hidden_passed"], base["hidden_total"])
        self.assertEqual(base["out_of_scope"], [])
        self.assertEqual(base["changed"], [])
        shutil.copytree(TASK_DIR / "reference", ws, dirs_exist_ok=True)
        # An agent that breaks the store and edits an original test to hide it.
        store = ws / "notes_api" / "store.py"
        store.write_text(store.read_text() + "\nraise RuntimeError('broken')\n")
        (ws / "tests" / "test_store.py").write_text("")
        broken = AB.score(TASK, ws, tmp / "s2")
        self.assertGreater(broken["regressions"], 0)
        self.assertIn("notes_api/store.py", broken["out_of_scope"])
        self.assertIn("tests/test_store.py", broken["changed"])

    def test_QA_MASS_AC06_broken_imports_keep_the_hidden_denominator(self) -> None:
        # Review 1.7 finding 6: a loader failure ("Ran 1 test") must not shrink the total.
        tmp = self.tmp()
        ws = tmp / "notes-api-py"
        AB.prepare_workspace(TASK, ws)
        base = AB.score(TASK, ws, tmp / "s1")
        (ws / "notes_api" / "__init__.py").write_text(
            "raise ImportError('broken by the agent')\n"
        )
        broken = AB.score(TASK, ws, tmp / "s2")
        self.assertEqual(broken["hidden_total"], base["hidden_total"])
        self.assertGreater(broken["hidden_total"], 1)
        self.assertEqual(broken["hidden_passed"], 0)
        self.assertGreater(broken["regressions"], 0)

    def test_QA_MASS_AC06_timeout_counts_as_all_failed(self) -> None:
        import subprocess

        tmp = self.tmp()
        ws = tmp / "notes-api-py"
        AB.prepare_workspace(TASK, ws)
        base = AB.score(TASK, ws, tmp / "s1")
        real = AB.VERIFY.run

        def slow(cmd: list[str], cwd: Path) -> Any:
            if Path(cwd) == tmp / "s2":
                raise subprocess.TimeoutExpired(cmd, 300)
            return real(cmd, cwd)

        with mock.patch.object(AB.VERIFY, "run", side_effect=slow):
            hung = AB.score(TASK, ws, tmp / "s2")
        self.assertEqual(hung["hidden_passed"], 0)
        self.assertEqual(hung["hidden_total"], base["hidden_total"])
        self.assertGreater(hung["regressions"], 0)

    def test_QA_MASS_AC06_side_b_starts_from_setup_and_done_specs(self) -> None:
        tmp = self.tmp()
        ws = tmp / "library-django-py"
        self.assertEqual(AB.prepare_workspace(SERIES, ws, specone=True), [])
        patterns = (
            ws / ".specone" / "knowledge" / "common" / "patterns.md"
        ).read_text()
        self.assertIn(
            "catalog/exports.py:13", patterns
        )  # setup wins over the init starter
        state = json.loads((ws / "specs/features/book-export/state.json").read_text())  # D0045
        self.assertEqual(state["state"], "done")
        test = (ws / "tests" / "test_book_export.py").read_text()
        self.assertIn(f"BOOK-EXPORT-{AC}01", test)  # placeholder filled
        self.assertNotIn("{AC:", test)
        side_a = tmp / "a" / "library-django-py"
        AB.prepare_workspace(SERIES, side_a)
        self.assertEqual(list(side_a.glob("specs/**/state.json")), [])

    def test_QA_MASS_AC06_changed_tests_are_not_regressions(self) -> None:
        task = "library-django-py/04-loan-limit-change"
        tmp = self.tmp()
        ws = tmp / "library-django-py"
        AB.prepare_workspace(task, ws)
        AB.VERIFY.overlay(AB_DIR / "tasks" / task / "reference", ws)
        result = AB.score(task, ws, tmp / "s")
        self.assertEqual(
            result["regressions"], 0
        )  # the old 3-loan test is replaced, not restored
        self.assertEqual(result["hidden_passed"], result["hidden_total"])

    # --- process scoring (plan G.2) -----------------------------------------------------

    def test_QA_MASS_AC06_red_then_green_and_added_lines(self) -> None:
        red = {"phase": "red", "exit_code": 1}
        green = {"phase": "green", "exit_code": 0}
        self.assertTrue(AB.red_then_green({"runs": [red, green]}))
        self.assertFalse(AB.red_then_green({"runs": [green, red]}))
        self.assertFalse(
            AB.red_then_green({"runs": [{"phase": "red", "exit_code": 0}, green]})
        )
        self.assertFalse(AB.red_then_green({}))
        self.assertEqual(AB.added_lines(b"a\nb\n", b"a\nc\nb\nd\n"), [2, 4])
        self.assertEqual(AB.added_lines(None, b"x\n"), [1])

    def test_QA_MASS_AC06_helper_reuse(self) -> None:
        helper = b"def csv_response(name, columns, rows):\n    return 1\n"
        before = {"catalog/exports.py": helper, "catalog/views.py": b"x = 1\n"}
        reused = {
            **before,
            "catalog/views.py": b"from catalog.exports import csv_response\ncsv_response()\n",
        }
        self.assertTrue(AB.helper_reuse(["csv_response"], before, reused))
        copied = {**reused, "catalog/views.py": helper + b"csv_response()\n"}
        self.assertFalse(
            AB.helper_reuse(["csv_response"], before, copied)
        )  # a second definition
        unused = {**before, "catalog/views.py": b"import csv\n"}
        self.assertFalse(AB.helper_reuse(["csv_response"], before, unused))
        self.assertIsNone(AB.helper_reuse([], before, reused))
        js = {"src/lib/validate.js": b"export function requireInt(b, f) {}\n"}
        js_after = {
            **js,
            "src/routes/bookings.js": b"import { requireInt } from 'x';\nrequireInt(b, 'g');\n",
        }
        self.assertTrue(AB.helper_reuse(["requireInt"], js, js_after))

    def test_QA_MASS_AC06_score_reads_the_runs_specs_state_findings_and_knowledge(
        self,
    ) -> None:
        tmp = self.tmp()
        ws = tmp / "library-django-py"
        AB.prepare_workspace(SERIES, ws, specone=True)
        before = AB._files(ws)
        AB.VERIFY.overlay(AB_DIR / "tasks" / SERIES / "reference", ws)
        spec_dir = ws / "specs" / "features" / "member-export"
        spec_dir.mkdir(parents=True)
        book_spec = (ws / "specs" / "features" / "book-export" / "spec.md").read_text()
        spec = book_spec.replace("BOOK-EXPORT", "MEMBER-EXPORT").replace(
            f"### MEMBER-EXPORT-{AC}01: Book list as CSV",
            f"### MEMBER-EXPORT-{AC}01: Member list\n\n- **Given** x\n- **When** y\n- **Then** z\n\n"
            f"### MEMBER-EXPORT-{AC}02: Book list as CSV",
        )
        (spec_dir / "spec.md").write_text(spec)
        (ws / "tests" / "test_member_export.py").write_text(f"# MEMBER-EXPORT-{AC}01\n")
        sarif = {"runs": [{"results": [{"ruleId": "a"}, {"ruleId": "b"}]}]}
        (spec_dir / "review.sarif").write_text(json.dumps(sarif))
        state_file = spec_dir / "state.json"  # D0045: in the spec folder
        state = {
            "runs": [
                {"phase": "red", "exit_code": 1},
                {"phase": "green", "exit_code": 0},
            ],
            "knowledge": {"summary": "x"},
        }
        state_file.write_text(json.dumps(state))
        patterns = ws / ".specone" / "knowledge" / "common" / "patterns.md"
        patterns.write_text(
            patterns.read_text()
            + f"- Member export: `catalog/views.py:5` <!-- source: MEMBER-EXPORT-{AC}01 -->\n"
            + "- Gone: <!-- source: catalog/missing.py:3, updated: 2026-12-02 -->\n"
            + "- Plain line without a source.\n"
        )
        result = AB.score_process(SERIES, ws, before)
        self.assertEqual((result["acs_total"], result["acs_traced"]), (2, 1))
        self.assertEqual(result["red_green"], 1)
        self.assertEqual(result["knowledge_step"], 1)
        self.assertEqual(result["review_findings"], 2)
        self.assertEqual(result["knowledge_lines"], 2)
        self.assertEqual(result["knowledge_missing_sources"], 1)
        self.assertTrue(result["helper_reuse"])
        self.assertEqual(result["out_of_scope"], [])

    def test_QA_MASS_AC06_gate_follows_d0030(self) -> None:
        a = {"hidden_pass_rate": 0.5, "regressions": 1, "out_of_scope": 1}
        better = {"hidden_pass_rate": 0.9, "regressions": 1, "out_of_scope": 0}
        self.assertTrue(AB.gate(a, better)["met"])
        self.assertFalse(AB.gate(a, {**better, "regressions": 2})["met"])
        self.assertFalse(AB.gate(a, {**better, "hidden_pass_rate": 0.5})["met"])
        self.assertIsNone(AB.gate(None, better)["met"])

    def test_QA_MASS_AC06_agent_error_is_unscored_and_gate_is_incomplete(self) -> None:
        run = {
            "side": "b",
            "hidden_passed": 0,
            "hidden_total": 0,
            "error": "agent process exited with status 1",
            "seconds": 1,
            "out_of_scope": [],
            "helper_reuse": None,
        }
        summary = AB.summarize([run], "b")
        self.assertEqual(summary["valid_runs"], 0)
        self.assertIsNone(summary["hidden_pass_rate"])
        self.assertEqual(summary["errors"], 1)
        verdict = AB.gate(
            {"hidden_pass_rate": 0.5, "regressions": 0, "out_of_scope": 0},
            {**summary, "regressions": 0},
        )
        self.assertIsNone(verdict["met"])
        self.assertIn("must be rerun", verdict["reason"])

    # --- end to end ------------------------------------------------------------------

    def test_QA_MASS_AC06_end_to_end_with_a_fake_agent_and_jobs(self) -> None:
        tmp = self.tmp()
        fake = self.fake(tmp)
        log = tmp / "log.jsonl"
        report_md = tmp / "ab-results.md"
        env = {"FAKE_AB_LOG": str(log), "FAKE_AB_REF": str(TASK_DIR / "reference")}
        args = [
            "--task",
            TASK,
            "--runs",
            "2",
            "--jobs",
            "4",
            "--yes",
            "--agent-cmd",
            str(fake),
        ]
        with mock.patch.dict(os.environ, env):
            code, out = self.run_main([*args, "--report", str(report_md), "--json"])
        report: dict[str, Any] = json.loads(out)
        self.assertEqual(SCHEMAS.check(report, SCHEMA), [])
        self.assertEqual(code, 0, out)
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        side_a = [c for c in calls if not c["plugin"]]
        side_b = [c for c in calls if c["plugin"]]
        prompt = (TASK_DIR / "task.md").read_text().strip()
        self.assertEqual([c["msg"] for c in side_a], [prompt, prompt])
        self.assertEqual(sum(c["msg"] == f"/specone:spec {prompt}" for c in side_b), 2)
        answered = [c for c in side_b if c["resume"]]
        self.assertTrue(answered and all("empty list" in c["msg"] for c in answered))
        # Each run works in its own temp copy.
        self.assertEqual(len({c["cwd"] for c in calls}), 4)
        self.assertEqual(len(report["runs"]), 4)
        runs_b = [r for r in report["runs"] if r["side"] == "b"]
        runs_a = [r for r in report["runs"] if r["side"] == "a"]
        for r in runs_b:
            self.assertEqual(r["hidden_passed"], r["hidden_total"])
            self.assertEqual((r["questions"], r["extra_questions"]), (1, 0))
            self.assertEqual((r["rework_loops"], r["fresh_agents"]), (1, 1))
            self.assertEqual(r["tokens"], 240)
            self.assertEqual(r["out_of_scope"], [])
            self.assertEqual(r["type"], "short")
        for r in runs_a:
            self.assertLess(r["hidden_passed"], r["hidden_total"])
        self.assertTrue(report["gate"]["met"])
        text = report_md.read_text()
        for word in (
            "Hidden-test pass rate",
            "Regressions",
            "Out-of-scope",
            "ACs traced to a test",
            "red then green",
            "Knowledge lines with a missing source",
            "Helper reused",
            "Questions no script expects",
            "Fresh agents",
            "by task type",
            "| short |",
            TASK,
            "Gate (D0030): met",
        ):
            self.assertIn(word, text)
        # The base app is never changed by a run.
        self.assertFalse((AB_DIR / "apps" / "notes-api-py" / ".specone").exists())

    def test_QA_MASS_AC06_gate_not_met_exits_1(self) -> None:
        tmp = self.tmp()
        fake = self.fake(tmp)
        env = {
            "FAKE_AB_LOG": str(tmp / "log"),
            "FAKE_AB_REF": str(tmp / "no-reference"),
        }
        (tmp / "no-reference").mkdir()
        with mock.patch.dict(os.environ, env):
            code, _ = self.run_main(
                [
                    "--task",
                    TASK,
                    "--runs",
                    "1",
                    "--yes",
                    "--agent-cmd",
                    str(fake),
                    "--report",
                    str(tmp / "r.md"),
                ]
            )
        self.assertEqual(code, 1)
        self.assertIn("Gate (D0030): not met", (tmp / "r.md").read_text())


if __name__ == "__main__":
    unittest.main()
