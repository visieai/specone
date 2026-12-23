"""Shared build activity across real linked Git worktrees."""

import json
from datetime import UTC, datetime, timedelta

from tests.flow_support import write_state
from tests.git_support import commit_all, git
from tests.schema_check import check, load_schema
from tests.test_workflow import WorkflowCase, path_to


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
            ("testrun", "DEMO", "--phase", "green", "--cmd", "git --version"),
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
