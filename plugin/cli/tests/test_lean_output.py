"""Tests for LEAN-OUTPUT: JSON answers use fewer tokens with no fact lost."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import default_state, json_out, read_state, write_state
from tests.git_support import commit_all, git
from tests.schema_check import check, load_schema
from tests.support import run_cli

ROOT = Path(__file__).resolve().parents[3]
SKILLS = (
    ROOT / "plugin/skills/status/SKILL.md",
    ROOT / "plugin/cli/src/specone/templates/skills/specone-status/SKILL.md",
)
LOG = "the log"
# name: (phase, exit_code, matched, timed_out); only the first two passed.
RUNS = {
    "verify passed": ("verify", 0, True, False),
    "green passed": ("green", 0, True, False),
    "verify failed": ("verify", 1, True, False),
    "red passes": ("red", 0, False, False),
    "timed out": ("green", 0, True, True),
}


def make_run(name: str) -> dict[str, Any]:
    """Builds one stored run of `RUNS` with a log."""
    phase, exit_code, matched, timed_out = RUNS[name]
    return {
        "phase": phase,
        "command": "make check",
        "cwd": ".",
        "exit_code": exit_code,
        "timed_out": timed_out,
        "matched": matched,
        "commit": None,
        "dirty": False,
        "duration_s": 1.0,
        "started_at": "2027-01-02T00:00:00Z",
        "output_tail": LOG,
        "move_index": 0,
    }


class LeanOutputTest(unittest.TestCase):
    """A small project with one spec per state."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        config = self.root / ".specone" / "config.toml"
        config.parent.mkdir()
        config.write_text("config_version = 1\n", encoding="utf-8")

    def spec(self, spec_id: str, *, state: str | None = "implementing", **fields: Any) -> Path:
        """Writes a spec, and its state file unless `state` is None (legacy)."""
        folder = self.root / "specs" / "features" / spec_id.lower()
        folder.mkdir(parents=True)
        (folder / "spec.md").write_text(
            f"---\nid: {spec_id}\ntitle: A, b: c\nstatus: active\nowner: a\napp: root\n"
            "code: []\ntests: []\ndepends_on: []\nlast_reviewed: 2027-01-02\n---\n\n# T\n\n"
            f"## Acceptance criteria\n\n### {spec_id}-AC" + "01: One\n\n"
            "- **Given** a thing\n- **When** it runs\n- **Then** it works\n",
            encoding="utf-8",
        )
        if state is not None:
            write_state(self.root, spec_id, **{**default_state(spec_id), "state": state, **fields})
        return folder

    def blocker(self, spec_id: str) -> None:
        """Records one open blocker for the spec through the CLI."""
        finding = {
            "severity": "blocker",
            "slug": "sql-injection",
            "file": f"specs/features/{spec_id.lower()}/spec.md",
            "line": 1,
            "summary": "s",
            "evidence": "e",
            "verified": False,
        }
        argv = ["findings", "add", spec_id, "--lens", "security", "--root", str(self.root)]
        with mock.patch("sys.stdin", io.StringIO(json.dumps([finding]))):
            code, payload = json_out(argv)
        self.assertEqual(code, 0, payload)

    def test_LEAN_OUTPUT_AC01_layout(self) -> None:
        # LEAN-OUTPUT-AC01: no indentation, no space between tokens, text inside
        # strings kept, and a line per top-level field and top-level list item.
        self.spec("AAA", state="done")
        self.spec("BBB")
        _code, out, _err = run_cli(["status", "--json", "--root", str(self.root)])
        lines = out.rstrip("\n").split("\n")
        self.assertEqual((lines[0], lines[-1]), ("{", "}"))
        self.assertIn('"schema":"specone.status/1",', lines)
        self.assertIn('"specs":[', lines)
        self.assertEqual(sum(line.startswith('{"id":') for line in lines), 2)
        self.assertIn('"title":"A, b: c","status":', out)
        self.assertEqual([r["id"] for r in json.loads(out)["specs"]], ["AAA", "BBB"])
        self.assertFalse([line for line in lines if line.startswith(" ")])

    def test_LEAN_OUTPUT_AC01_errors_and_version(self) -> None:
        # LEAN-OUTPUT-AC01: a failed command and `--version` use the same layout.
        for args in (
            ["state", "get", "NOPE", "--root", str(self.root), "--json"],
            ["--version", "--json"],
        ):
            _code, out, err = run_cli(args)
            with self.subTest(args=args):
                self.assertTrue(json.loads(out)["schema"], err)
                self.assertEqual(out.split("\n")[0], "{")
                self.assertNotIn('": ', out)
                self.assertNotIn("\n ", out)

    def test_LEAN_OUTPUT_AC01_empty_and_nested_values(self) -> None:
        # LEAN-OUTPUT-AC01: every kind of value parses back to the same value.
        from specone.command import compact_json

        values: tuple[dict[str, object], ...] = (
            {},
            {"a": []},
            {"a": [{}, [], None, "x\ny, : é"], "b": {"c": [1, 2]}, "d": 1},
        )
        for value in values:
            with self.subTest(value=value):
                self.assertEqual(json.loads(compact_json(value)), value)

    def test_LEAN_OUTPUT_AC01_files_keep_their_layout(self) -> None:
        # LEAN-OUTPUT-AC01: `state.json` stays indented after a move.
        folder = self.spec("AAA", state="spec_review")
        code, _payload = json_out(["state", "set", "AAA", "draft", "--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn('\n  "', (folder / "state.json").read_text(encoding="utf-8"))

    def test_LEAN_OUTPUT_AC02_last_run(self) -> None:
        # LEAN-OUTPUT-AC02: `context` and `handoff` empty only a passed run's log.
        base = ["--root", str(self.root)]
        for number, name in enumerate(RUNS):
            spec_id = f"SPEC{number}"
            self.spec(spec_id, runs=[make_run(name)])
            expected = make_run(name)
            if name.endswith(" passed"):
                expected["output_tail"] = ""
            for argv, schema in (
                (["context", spec_id], "context-1"),
                (["context", spec_id, "--role", "implement"], "context-1"),
                (["handoff", spec_id, "--note", "n"], "handoff-1"),
            ):
                with self.subTest(run=name, argv=argv):
                    code, payload = json_out([*argv, *base])
                    self.assertEqual(code, 0, payload)
                    holder = payload if argv[0] == "handoff" else payload["state"]
                    self.assertEqual(holder["last_run"], expected)
                    self.assertEqual(check(payload, load_schema(schema)), [])
            for role in ("plan", "test", "review"):
                _code, payload = json_out(["context", spec_id, "--role", role, *base])
                self.assertNotIn("output_tail", payload["state"]["last_run"])

    def test_LEAN_OUTPUT_AC02_state_commands(self) -> None:
        # LEAN-OUTPUT-AC02: the three `state` commands too; the file keeps every log.
        self.spec("AAA", state="spec_review", runs=[make_run(name) for name in RUNS])
        shown = [""] * (len(RUNS) - 1) + [LOG]  # the last run timed out
        for argv, schema in (
            (["state", "get", "AAA"], "state-1"),
            (["state", "list"], "state-list-1"),
            (["state", "set", "AAA", "draft"], "move-1"),
        ):
            with self.subTest(argv=argv):
                code, payload = json_out([*argv, "--root", str(self.root)])
                self.assertEqual(code, 0, payload)
                record = payload
                if argv[1] == "list":
                    record = payload["specs"][0]
                elif argv[1] == "set":
                    record = payload["state"]
                self.assertEqual([run["output_tail"] for run in record["runs"]], shown)
                self.assertEqual(check(payload, load_schema(schema)), [])
        stored = read_state(self.root, "AAA")["runs"]
        self.assertEqual([run["output_tail"] for run in stored], [LOG] * len(RUNS))

    def test_LEAN_OUTPUT_AC02_state_get_last_run_passed(self) -> None:
        # LEAN-OUTPUT-AC02: an old failed run shows no log, and neither does a passed last run.
        self.spec("AAA", runs=[make_run("verify failed"), make_run("verify passed")])
        _code, payload = json_out(["state", "get", "AAA", "--root", str(self.root)])
        self.assertEqual([run["output_tail"] for run in payload["runs"]], ["", ""])
        self.assertEqual([run["exit_code"] for run in payload["runs"]], [1, 0])

    def test_LEAN_OUTPUT_AC03_build_in_another_folder_is_listed(self) -> None:
        # LEAN-OUTPUT-AC03: done here, but another worktree builds it: listed with its claim.
        self.spec("AAA", state="planned")
        self.spec("DONEA", state="done")
        git(self.root, "init", "-b", "main")
        commit_all(self.root, "fixture")
        parent = tempfile.TemporaryDirectory()
        self.addCleanup(parent.cleanup)
        other = Path(parent.name) / "other"
        git(self.root, "worktree", "add", "-b", "other", str(other))
        _code, run = json_out(
            ["testrun", "AAA", "--phase", "verify", "--cmd", "true", "--root", str(other)]
        )
        write_state(self.root, "AAA", **{**default_state("AAA"), "state": "done"})
        _code, payload = json_out(["status", "--open", "--root", str(self.root)])
        self.assertEqual([row["id"] for row in payload["specs"]], ["AAA"], run)
        self.assertIn("build_elsewhere", [w["code"] for w in payload["specs"][0]["warnings"]])
        self.assertEqual(payload["counts"], {"done": 1})

    def test_LEAN_OUTPUT_AC03_open_rows_and_counts(self) -> None:
        # LEAN-OUTPUT-AC03: open specs and every spec that waits; the rest is counted.
        self.spec("OPEN")
        for spec_id in ("DONEA", "DONEB", "DONEBAD"):
            self.spec(spec_id, state="done")
        self.spec("GONE", state="cancelled")
        self.spec("OLD", state=None)
        self.spec("OLDBAD", state=None)
        self.blocker("DONEBAD")
        self.blocker("OLDBAD")
        base = ["status", "--root", str(self.root)]
        _code, every = json_out(base)
        self.assertNotIn("counts", every)
        self.assertEqual(len(every["specs"]), 7)
        code, payload = json_out([*base, "--open"])
        self.assertEqual(code, 0)
        listed = ("DONEBAD", "OLDBAD", "OPEN")
        self.assertEqual(payload["specs"], [r for r in every["specs"] if r["id"] in listed])
        self.assertEqual(tuple(r["id"] for r in payload["specs"]), listed)
        self.assertEqual(payload["counts"], {"done": 2, "cancelled": 1, "legacy": 1})
        self.assertEqual(check(payload, load_schema("status-1")), [])
        _code, text, _err = run_cli([*base, "--open"])
        self.assertIn(
            "Not listed: 2 done, 1 cancelled, 1 legacy. To see them: specone status", text
        )
        self.assertNotIn("DONEA", text)
        rows = [line.split()[0] for line in text.split("Not listed:")[0].splitlines()]
        self.assertEqual(tuple(rows[:4]), ("ID", *listed))

    def test_LEAN_OUTPUT_AC03_adopted_specs_always_listed(self) -> None:
        # LEAN-OUTPUT-AC03 (Constraints): an adopted spec is listed in any state.
        path = self.spec("HOSTED", state="done") / "spec.md"
        text = path.read_text(encoding="utf-8")
        adopted = text.replace("status: active\n", "status: active\ngenerated: specone adopt\n")
        path.write_text(adopted, encoding="utf-8")
        _code, payload = json_out(["status", "--open", "--root", str(self.root)])
        self.assertEqual([(r["id"], r["adopted"]) for r in payload["specs"]], [("HOSTED", True)])
        self.assertEqual(payload["counts"], {})

    def test_LEAN_OUTPUT_AC03_nothing_open_and_warnings(self) -> None:
        # LEAN-OUTPUT-AC03: no spec, no open spec, and the same warnings.
        base = ["status", "--root", str(self.root)]
        _code, payload = json_out([*base, "--open"])
        self.assertEqual((payload["specs"], payload["counts"]), ([], {}))
        self.spec("DONEA", state="done")
        bad = self.root / "specs" / "features" / "bad"
        bad.mkdir()
        (bad / "spec.md").write_bytes(b"\xff\xfe\x00")
        _code, every = json_out(base)
        _code, payload = json_out([*base, "--open"])
        self.assertEqual((payload["specs"], payload["counts"]), ([], {"done": 1}))
        self.assertTrue(every["warnings"])
        self.assertEqual(payload["warnings"], every["warnings"])
        _code, text, _err = run_cli([*base, "--open"])
        self.assertIn("No open specs.", text)
        self.assertIn("Not listed: 1 done. To see them: specone status", text)

    def test_LEAN_OUTPUT_AC03_skill_text(self) -> None:
        # LEAN-OUTPUT-AC03: the status skill and its copy ask for the open list.
        for path in SKILLS:
            text = " ".join(path.read_text(encoding="utf-8").split())
            with self.subTest(path=path.parent.name):
                for needle in (
                    "Run `specone status --open --json`",
                    "one table row per listed spec",
                    "`Not listed: <n> done, <n> cancelled, <n> legacy. "
                    "To see them: specone status`",
                    'If `specs` and `counts` are both empty, say "No specs yet"',
                    'If only `specs` is empty, say "No open specs."',
                ):
                    self.assertIn(needle, text)
                self.assertNotIn("`specone status --json`", text)


if __name__ == "__main__":
    unittest.main()
