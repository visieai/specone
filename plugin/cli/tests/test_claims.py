"""Shared build activity across real linked Git worktrees."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from specone.claims import Claims
from specone.project import load_project
from tests.flow_support import state_file, write_state
from tests.git_support import commit_all, git
from tests.schema_check import check, load_schema
from tests.support import run_cli
from tests.test_workflow import WorkflowCase, entry, path_to

RUN = ("testrun", "DEMO", "--phase", "verify", "--cmd", "git --version")
TAKEOVER = ("handoff", "DEMO", "--takeover", "--by", "Bob")


class ClaimTests(WorkflowCase):
    def setUp(self) -> None:
        self.root = self.project()
        write_state(self.root, "DEMO", state="approved", history=path_to("approved"))
        git(self.root, "init", "-b", "main")
        commit_all(self.root, "fixture")
        self.other = self.tmp() / "second"
        git(self.root, "worktree", "add", "-b", "second", str(self.other))
        code, data = self.cli(self.root, "state", "set", "DEMO", "planned", "--by", "Alice")
        self.assertEqual(code, 0, data)

    def test_active(self) -> None:
        # covers: SPEC-CLAIM-AC01
        row = self.cli(self.root, "status")[1]["specs"][0]
        self.assertIn("claim", row)
        claim = row["claim"]
        self.assertEqual(
            (claim["folder"], claim["branch"], claim["tool"]), (str(self.root), "main", "Alice")
        )
        self.assertTrue(claim["at"])
        self.assertEqual(self.cli(self.root, "next", "DEMO")[1]["claim"], claim)
        self.cli(self.root, "state", "set", "DEMO", "implementing", "--by", "Bob")
        self.assertEqual(self.cli(self.root, "next", "DEMO")[1]["claim"]["tool"], "Bob")
        self.cli(self.root, "testrun", "DEMO", "--phase", "green", "--cmd", "git --version")
        self.assertEqual(self.cli(self.root, "next", "DEMO")[1]["claim"]["tool"], "unknown")

    def test_parallel(self) -> None:
        # covers: SPEC-CLAIM-AC02
        for args in (
            ("next", "DEMO"),
            ("state", "set", "DEMO", "planned", "--by", "Bob"),
            # E2E-FIXES-AC07: verify runs in any state; green only in implementing.
            ("testrun", "DEMO", "--phase", "verify", "--cmd", "git --version"),
        ):
            code, data = self.cli(self.other, *args)
            self.assertEqual(code, 0, data)
            self.assertIn("build_elsewhere", str(data))
            self.assertIn("handoff DEMO --takeover", str(data))
            self.assertIn("Alice", str(data))
            if args[0] == "next":  # JSON-CONTRACT: the warning fits specone.next/1
                self.assertEqual(check(data, load_schema("next-1")), [], data)
        self.assertEqual(self.cli(self.root, "next", "DEMO")[1]["claim"]["tool"], "Alice")

    def test_stalled(self) -> None:
        # covers: SPEC-CLAIM-AC03
        path = self.root / ".git/specone/claims/DEMO.json"
        self.assertTrue(path.exists())
        data = json.loads(path.read_text())
        data["at"] = (datetime.now(UTC) - timedelta(hours=3)).isoformat()
        path.write_text(json.dumps(data))
        self.assertFalse(self.cli(self.root, "next", "DEMO")[1]["claim"]["stalled"])
        (self.root / ".specone/config.toml").write_text("[agents]\nstall_hours = 2\n")
        self.assertTrue(self.cli(self.root, "status")[1]["specs"][0]["claim"]["stalled"])
        self.assertTrue(self.cli(self.root, "next")[1]["claim"]["stalled"])

    def test_takeover(self) -> None:
        # covers: SPEC-CLAIM-AC04
        code, data = self.cli(self.other, "handoff", "DEMO", "--takeover", "--by", "Bob")
        self.assertEqual(code, 0, data)
        self.assertIn("Alice", (self.other / data["file"]).read_text())
        claim = self.cli(self.other, "next", "DEMO")[1]["claim"]
        self.assertEqual(claim["tool"], "Bob")
        self.assertEqual(claim["branch"], "second")
        self.assertEqual(claim["history"][0]["tool"], "Alice")
        self.assertTrue(claim["history"][0]["handed_over_at"])

    def record(self) -> Path:
        """The build record both worktrees share."""
        return self.root / ".git/specone/claims/DEMO.json"

    def put(self, state: str) -> None:
        """Writes the same state in both worktrees, as after a merge."""
        history = path_to(state)
        if state == "cancelled":
            history = [*path_to("planned"), entry("planned", "cancelled")]
        for root in (self.root, self.other):
            write_state(root, "DEMO", state=state, history=history)

    def mark_finished(self) -> None:
        """Closes the build record, as a move to done or cancelled does."""
        data = json.loads(self.record().read_text())
        self.record().write_text(json.dumps({**data, "finished": True}))

    def assert_quiet(self) -> None:
        """The other worktree shows no build of DEMO, as text and as JSON."""
        for args in (("status",), ("next", "DEMO")):
            code, data = self.cli(self.other, *args)
            text_code, text, _ = run_cli([*args, "--root", str(self.other)])
            self.assertEqual((code, text_code), (0, 0), data)
            row = data["specs"][0] if args[0] == "status" else data
            self.assertNotIn("claim", row)
            self.assertNotIn("build_elsewhere", str(data))
            for word in ("build_elsewhere", "last activity", str(self.root)):
                self.assertNotIn(word, text)

    def assert_build_shown(self) -> None:
        """The other worktree shows the build in the first one, with the warning."""
        code, data = self.cli(self.other, "status")
        self.assertEqual(code, 0, data)
        row = data["specs"][0]
        self.assertIn("claim", row)
        self.assertEqual((row["claim"]["folder"], row["claim"]["branch"]), (str(self.root), "main"))
        self.assertIn("build_elsewhere", [w["code"] for w in row["warnings"]])
        text = run_cli(["status", "--root", str(self.other)])[1]
        self.assertIn("build_elsewhere", text)
        self.assertIn(f"{self.root} (main)", text)

    def test_finished_spec_stays_quiet_after_a_run_or_handoff(self) -> None:
        # covers: CLAIM-DONE-AC01
        for state in ("done", "cancelled"):
            for args in (RUN, ("handoff", "DEMO", "--note", "All done"), TAKEOVER):
                with self.subTest(state=state, command=args[:3]):
                    self.put(state)
                    self.mark_finished()
                    code, data = self.cli(self.root, *args)
                    self.assertEqual(code, 0, data)
                    self.assert_quiet()

    def test_finished_spec_records_no_build(self) -> None:
        # covers: CLAIM-DONE-AC01
        # The other worktree has not merged the move yet, so only the record can keep it quiet.
        code, data = self.cli(self.root, "state", "set", "DEMO", "cancelled")
        self.assertEqual(code, 0, data)
        for args in (RUN, TAKEOVER):
            with self.subTest(command=args[0]):
                self.mark_finished()
                code, data = self.cli(self.root, *args)
                self.assertEqual(code, 0, data)
                self.assert_quiet()

    def test_open_record_of_an_older_version_is_not_shown(self) -> None:
        # covers: CLAIM-DONE-AC01
        old = json.loads(self.record().read_text())
        self.assertNotIn("finished", old)
        gone = str(self.root.parent / "removed-worktree")
        for state in ("done", "cancelled"):
            for folder in (str(self.root), gone):
                with self.subTest(state=state, folder=folder):
                    self.put(state)
                    stale = {**old, "folder": folder, "at": "2026-12-01T09:00:00Z"}
                    self.record().write_text(json.dumps(stale))
                    self.assert_quiet()

    def test_run_of_a_finished_spec_keeps_its_result(self) -> None:
        # covers: CLAIM-DONE-AC01
        self.put("done")
        self.mark_finished()
        for command, exit_code, word in (
            ("git --version", 0, "matched"),
            ("git rev-parse --verify no-such-ref", 128, "not matched"),
        ):
            with self.subTest(command=command):
                args = ("testrun", "DEMO", "--phase", "verify", "--cmd", command)
                code, data = self.cli(self.root, *args)
                self.assertEqual(code, 0 if exit_code == 0 else 1, data)
                self.assertEqual(data["run"]["exit_code"], exit_code)
                self.assertEqual(data["run"]["matched"], exit_code == 0)
                text_code, text, _ = run_cli([*args, "--root", str(self.root)])
                self.assertEqual(text_code, code)
                self.assertIn(f"DEMO: verify run exit {exit_code}, {word}", text)
        self.assertEqual(len(json.loads(state_file(self.root, "DEMO").read_text())["runs"]), 4)

    def test_reopened_spec_shows_its_build_again(self) -> None:
        # covers: CLAIM-DONE-AC02
        self.put("done")
        self.mark_finished()
        self.cli(self.root, *RUN)
        self.put("planned")  # reopened, approved and planned again
        code, data = self.cli(self.root, "state", "set", "DEMO", "implementing", "--by", "Bob")
        self.assertEqual(code, 0, data)
        write_state(self.other, "DEMO", state="implementing", history=path_to("implementing"))
        self.assert_build_shown()

    def test_build_reopened_elsewhere_is_shown_where_the_spec_is_still_done(self) -> None:
        # covers: CLAIM-DONE-AC02
        # The folder that builds decides, not the older state of the folder that looks.
        self.put("done")
        self.mark_finished()
        write_state(self.other, "DEMO", state="planned", history=path_to("planned"))
        code, data = self.cli(self.other, "state", "set", "DEMO", "implementing", "--by", "Bob")
        self.assertEqual(code, 0, data)
        self.assertEqual(json.loads(state_file(self.root, "DEMO").read_text())["state"], "done")
        for args in (("status",), ("next", "DEMO")):
            with self.subTest(command=args[0]):
                code, data = self.cli(self.root, *args)
                self.assertEqual(code, 0, data)
                row = data["specs"][0] if args[0] == "status" else data
                self.assertIn("claim", row)
                claim = row["claim"]
                self.assertEqual((claim["folder"], claim["branch"]), (str(self.other), "second"))
                self.assertIn("build_elsewhere", [w["code"] for w in row["warnings"]])
                text = run_cli([*args, "--root", str(self.root)])[1]
                self.assertIn("build_elsewhere", text)
                self.assertIn(f"{self.other} (second)", text)

    def test_unreadable_state_still_shows_the_record(self) -> None:
        # covers: CLAIM-DONE-AC02
        state = state_file(self.other, "DEMO")
        state.unlink()
        self.assert_build_shown()
        # `status` stops on a broken state file, so the record is asked for directly.
        state.write_text("{ not json")
        claims = Claims(load_project(str(self.other)))
        data: dict[str, Any] = {}
        message = claims.describe("DEMO", data, claims.read("DEMO"))
        self.assertIn("build_elsewhere", message)
        self.assertEqual(data["claim"]["folder"], str(self.root))
