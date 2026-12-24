"""Tests for JSON-CONTRACT: every `--json` output matches its schema.

State records with every optional field (AC01), `findings scope` with
`task_reviews` (AC02), one run per documented command (AC03), the Superpowers
hook with a broken config (AC04) and `findings add` with an unreadable state
file (AC05). Commands run in-process through `specone.cli.main`.
"""

from __future__ import annotations

import io
import json
import re
import subprocess
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import ac_ids, design_md, read_state, spec_md, spec_rel, state_file
from tests.schema_check import SCHEMAS_DIR, check, load_schema
from tests.support import make_project, run_cli

SPEC = "DEMO"
ACS = ac_ids(SPEC, 2)
CLI_JSON_DOC = SCHEMAS_DIR.parent / "cli-json.md"
ROW_RE = re.compile(r"^\| `specone\.([a-z0-9-]+)/1` \| `specone ", re.MULTILINE)
# Record keys only `state get` prints (`verify_rounds` it computes).
STATE_ONLY = {"schema", "ok", "verify_rounds", "review_fix_rounds"}


def git(root: Path, *argv: str) -> str:
    """Runs git in the project and returns its stdout."""
    done = subprocess.run(["git", *argv], cwd=root, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def git_project(tmp: Path, files: dict[str, str] | None = None) -> Path:
    """Builds a committed git project with spec DEMO, its design and a test file."""
    root = make_project(
        tmp,
        {
            spec_rel(SPEC): spec_md(SPEC),
            spec_rel(SPEC, "design.md"): design_md(SPEC, ACS),
            "src/app.py": "x = 1\n" * 20,
            "tests/test_app.py": f"# {ACS[0]} {ACS[1]}\n",
            **(files or {}),
        },
    )
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "tester@example.com")
    git(root, "config", "user.name", "tester")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    return root


def schema_name(payload: dict[str, Any]) -> str:
    """Returns the schema file name of a payload, e.g. `state-list-1`."""
    return str(payload["schema"]).removeprefix("specone.").replace("/", "-")


class Case(unittest.TestCase):
    """Base: a temporary git project and a checked CLI runner."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = git_project(self.tmp / "p")
        self.inputs = 0

    def cli(self, argv: Sequence[str], stdin: str = "") -> tuple[int, dict[str, Any]]:
        """Runs a command with `--json` and checks the output against its own schema.

        Args:
            argv: Arguments without `--json` and `--root`.
            stdin: Text for stdin.

        Returns:
            The exit code and the payload.
        """
        with mock.patch("sys.stdin", io.StringIO(stdin)):
            code, out, err = run_cli([*argv, "--root", str(self.root), "--json"])
        try:
            payload = json.loads(out)
        except json.JSONDecodeError as exc:
            raise AssertionError(f"{argv}: stdout is not JSON: {out!r} {err!r}") from exc
        errors = check(payload, load_schema(schema_name(payload)))
        self.assertEqual(errors, [], f"{argv}: {payload}")
        self.assertEqual(payload["ok"], code == 0, f"{argv}: exit {code}, {payload}")
        return code, payload

    def write_input(self, data: object) -> str:
        """Writes reviewer output JSON to a new file and returns its path."""
        self.inputs += 1
        path = self.tmp / f"input{self.inputs}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def finding(self, slug: str) -> dict[str, Any]:
        """Builds one security finding with the given slug."""
        return {
            "lens": "security",
            "severity": "minor",
            "slug": slug,
            "file": "src/app.py",
            "line": 3,
            "ac": None,
            "summary": f"Problem {slug}.",
            "evidence": "src/app.py:3 shows it.",
            "verified": False,
        }

    def add(self, lens: str, findings: list[dict[str, Any]], *extra: str) -> tuple[int, Any]:
        """Runs `findings add` for DEMO with the given findings."""
        return self.cli(
            ["findings", "add", SPEC, "--lens", lens, "--input", self.write_input(findings), *extra]
        )


class StateRecordTests(Case):
    """AC01 and AC02."""

    def full_state(self) -> None:
        """Gives DEMO a state with every optional field set."""
        self.cli(["findings", "synced", SPEC])  # last_sync
        self.add("security", [])  # last_review
        self.cli(["knowledge", "record", SPEC, "--nothing-new", "--reason", "none"])
        self.cli(["testrun", SPEC, "--phase", "red", "--cmd", "python3 -c pass"])
        path = state_file(self.root, SPEC)
        state = read_state(self.root, SPEC)
        state.update(
            state="approved",
            branch_base=git(self.root, "rev-parse", "HEAD"),
            previous_ac_hashes={ACS[0]: "a" * 64},
            approval={
                "by": "tester",
                "at": "2026-12-23T00:00:00Z",
                "hash": "b" * 64,
                "ac_hashes": {ACS[0]: "c" * 64},
                "test_hash": "d" * 64,
                "test_field_hashes": {"test": "e" * 64, "tests": "f" * 64},
                "git": {"name": "tester", "email": None},
            },
        )
        state["history"].append(
            {
                "from": "verifying",
                "to": "approved",
                "at": "2026-12-23T00:00:00Z",
                "by": "tester",
                "note": "n",
                "rework": False,
                "forced": False,
                "no_behavior_change": True,
            }
        )
        path.write_text(json.dumps(state), encoding="utf-8")
        for key in ("last_sync", "last_review", "knowledge"):
            self.assertTrue(state.get(key), key)
        self.assertTrue(state["runs"])

    def test_JSON_CONTRACT_AC01_state_outputs_match_schemas_with_every_field(self) -> None:
        # JSON-CONTRACT-AC01: get, list and set print a full record that passes.
        self.full_state()
        _code, got = self.cli(["state", "get", SPEC])
        self.assertIn("last_sync", got)
        _code, listed = self.cli(["state", "list"])
        self.assertIn("last_sync", listed["specs"][0])
        code, moved = self.cli(["state", "set", SPEC, "blocked", "--question", "why?"])
        self.assertEqual(code, 0, moved)
        self.assertTrue(moved["state"]["history"][-2]["no_behavior_change"])

    def test_JSON_CONTRACT_AC01_record_schemas_allow_the_same_keys(self) -> None:
        # JSON-CONTRACT-AC01: move-1 state and state-list-1 specs[] allow what state-1 allows.
        state = load_schema("state-1")
        records = {
            "move-1": load_schema("move-1")["properties"]["state"],
            "state-list-1": load_schema("state-list-1")["properties"]["specs"]["items"],
        }

        def parts(record: dict[str, Any]) -> dict[str, set[str]]:
            props = record["properties"]
            return {
                "": set(props) - STATE_ONLY,
                "approval": set(props["approval"]["properties"]),
                "history[]": set(props["history"]["items"]["properties"]),
                "runs[]": set(props["runs"]["items"]["properties"]),
                "last_review": set(props["last_review"]["properties"]),
            }

        want = parts(state)
        for name, record in records.items():
            with self.subTest(schema=name):
                self.assertEqual(parts(record), want)

    def test_JSON_CONTRACT_AC02_findings_scope_prints_task_reviews(self) -> None:
        # JSON-CONTRACT-AC02: an end review, then a per-task review.
        self.add("security", [])
        self.add("task", [], "--task", "1")
        _code, scope = self.cli(["findings", "scope", SPEC])
        reviews = scope["last_review"]["task_reviews"]
        self.assertEqual(list(reviews), ["1"])
        self.assertTrue(all(v is None or isinstance(v, str) for v in reviews.values()))


class CommandMatrixTests(Case):
    """AC03: one run per documented `specone` command schema."""

    def test_JSON_CONTRACT_AC03_every_documented_command_output_matches(self) -> None:
        # JSON-CONTRACT-AC03: each run is checked in `cli`; the table must be covered.
        app = str(self.root / "src" / "app.py")
        state_file = str((self.root / spec_rel(SPEC)).parent / "state.json")
        hook = json.dumps({"tool_name": "Read", "tool_input": {"file_path": app}})
        steps: list[tuple[str, list[str], str]] = [
            ("guard", ["guard"], hook),
            ("validate", ["validate"], ""),
            ("trace", ["trace"], ""),
            ("map", ["map", app], ""),
            ("status", ["status"], ""),
            ("next", ["next"], ""),
            ("metrics-summary", ["metrics", "summary"], ""),
            ("stack", ["stack", "detect"], ""),
            ("init", ["init", "--dry-run"], ""),
            ("adopt", ["adopt", "--dry-run"], ""),
            ("superpowers", ["superpowers", "newest"], ""),
            ("audit", ["audit"], ""),  # offline: no dependency file to look up
            # WAIVER-HUMAN-AC01: the owner's advisory waiver; no network.
            (
                "audit-waive",
                ["audit", "waive", "GHSA-xxxx-yyyy-0001", "--reason", "r", "--by", "t"],
                "",
            ),
            ("pr", ["pr", SPEC], ""),  # refusal: the spec is not done
            ("new", ["new", "OTHER", "--title", "Other"], ""),
            ("lane", ["lane", "OTHER", "quick"], ""),
            ("move", ["state", "set", SPEC, "spec_review"], ""),
            ("approve", ["approve", SPEC, "--by", "tester"], ""),
            ("owner", ["owner", "approve"], "OTHER"),
            ("state", ["state", "get", SPEC], ""),
            ("state-list", ["state", "list"], ""),
            # STATE-MERGE: one file as base, ours and theirs merges to itself.
            ("state-merge", ["state", "merge", *[state_file] * 3, "state.json"], ""),
            ("amend", ["amend", SPEC, "--note", "wording"], ""),
            ("context", ["context", SPEC], ""),
            ("context-brief", ["context", SPEC, "--brief"], ""),
            ("branch", ["branch", SPEC, "--dry-run"], ""),
            ("handoff", ["handoff", SPEC, "--note", "where I stopped"], ""),
            ("metrics", ["metrics", "add", SPEC, "--question", "why?"], ""),
            ("knowledge", ["knowledge", "record", SPEC, "--nothing-new", "--reason", "r"], ""),
            ("testrun", ["testrun", SPEC, "--phase", "red", "--cmd", "python3 -c pass"], ""),
            ("findings", ["findings", "list", SPEC], ""),
            ("findings-scope", ["findings", "scope", SPEC], ""),
            ("findings-sync", ["findings", "synced", SPEC], ""),
            ("version", ["--version"], ""),  # INPUT-ROBUST-AC07
        ]
        spec = self.root / spec_rel(SPEC)
        ran: set[str] = set()
        for name, argv, stdin in steps:
            if name == "amend":  # amend needs a changed AC
                text = spec.read_text(encoding="utf-8")
                spec.write_text(text.replace("Behaviour 1", "Behavior 1"), encoding="utf-8")
            if name == "findings-sync":  # a sync needs the spec's files committed
                git(self.root, "add", "-A")
                git(self.root, "commit", "-qm", "c")
            with self.subTest(schema=name):
                _code, payload = self.cli(argv, stdin)
                if name == "owner":  # prints the payload of the command it runs
                    self.assertEqual(check(payload, load_schema("owner-1")), [])
                elif name not in ("pr", "audit"):  # these two may refuse offline
                    self.assertEqual(schema_name(payload), f"{name}-1", payload)
                ran.add(name)
        table = set(ROW_RE.findall(CLI_JSON_DOC.read_text(encoding="utf-8")))
        missing = sorted(table - ran)
        self.assertEqual(missing, [], f"no checked run for: {', '.join(missing)}")

    def test_JSON_CONTRACT_AC03_next_warnings_are_typed_as_in_status(self) -> None:
        # INPUT-ROBUST-AC02: `next` carries the same warning items as `status`,
        # plus the build claim's `build_elsewhere` (SPEC-CLAIM-AC02).
        status, nxt = load_schema("status-1"), load_schema("next-1")
        items = json.loads(json.dumps(status["properties"]["warnings"]["items"]))
        items["properties"]["code"]["enum"].append("build_elsewhere")
        self.assertEqual(nxt["properties"]["warnings"]["items"], items)
        copy = self.root / spec_rel("COPY")
        copy.parent.mkdir(parents=True)
        copy.write_text((self.root / spec_rel(SPEC)).read_text(encoding="utf-8"), encoding="utf-8")
        _code, payload = self.cli(["next"])
        self.assertEqual([w["code"] for w in payload["warnings"]], ["spec_id_duplicate"])


class HookConfigTests(Case):
    """AC04: `superpowers hook` exits 0 with an invalid config."""

    def test_JSON_CONTRACT_AC04_hook_exits_zero_with_invalid_config(self) -> None:
        (self.root / ".specone" / "config.toml").write_text("[[[\n", encoding="utf-8")
        plan = self.root / "docs" / "superpowers" / "plans" / "2026-12-23-p.md"
        plan.parent.mkdir(parents=True)
        plan.write_text("# Plan\n\n- [ ] Step 1\n", encoding="utf-8")
        before = sorted(p.as_posix() for p in self.root.rglob("*") if ".git" not in p.parts)
        inputs = {
            "other": {"tool_name": "Write", "tool_input": {"file_path": str(self.root / "a.md")}},
            "plan": {"tool_name": "Write", "tool_input": {"file_path": str(plan)}},
        }
        for name, data in inputs.items():
            with self.subTest(file=name), mock.patch("sys.stdin", io.StringIO(json.dumps(data))):
                code, out, _err = run_cli(["superpowers", "hook", "--root", str(self.root)])
                self.assertEqual(code, 0)
                if name == "other":
                    self.assertEqual(out, "")  # not even a bare newline
                else:
                    lines = out.splitlines()
                    self.assertEqual(len(lines), 1, out)
                    text = json.loads(lines[0])["hookSpecificOutput"]["additionalContext"]
                    self.assertIn("invalid TOML", text)
            with self.subTest(file=name, json=True):
                code, payload = self.cli(["superpowers", "hook"], json.dumps(data))
                self.assertEqual((code, payload["schema"]), (0, "specone.superpowers/1"))
        after = sorted(p.as_posix() for p in self.root.rglob("*") if ".git" not in p.parts)
        self.assertEqual(after, before)  # adopts nothing


class FindingsAddStateTests(Case):
    """AC05: `findings add` writes nothing when the state file is unreadable."""

    def test_JSON_CONTRACT_AC05_findings_add_leaves_files_unchanged(self) -> None:
        code, _ = self.add("security", [self.finding("old-one")])
        self.assertEqual(code, 0)
        sarif = self.root / spec_rel(SPEC, "review.sarif")
        state = state_file(self.root, SPEC)
        for broken, extra in (("", ()), ("{not json", ("--task", "1"))):
            with self.subTest(state=broken, extra=extra):
                state.write_text(broken, encoding="utf-8")
                before = (sarif.read_bytes(), state.read_bytes())
                code, payload = self.add("security", [self.finding("new-one")], *extra)
                self.assertEqual((code, payload["schema"]), (1, "specone.error/1"))
                self.assertIn("state.json", payload["error"])
                self.assertEqual((sarif.read_bytes(), state.read_bytes()), before)


if __name__ == "__main__":
    unittest.main()
