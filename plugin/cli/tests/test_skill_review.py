"""Tests for the internal review step and its two agents (spec: SKILL-REVIEW).

Every test name carries the AC it covers. What a model reviews and decides is
proved by the agent evals in `evals/review/` (D0022), which need a live AI
tool and the agent runner (QA-MASS-AC04). These tests check what is
deterministic: the two CLI pieces the skill relies on (`specone findings
scope` and `specone findings accept`, plus the `last_review` record), the
skill and agent text, the eval scenarios, seeds and helper scripts.

AC IDs of the made-up eval spec `TODO-IMPORTANT` are never written out, so
specone's own trace does not read them as mentions of a real spec.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from tests.eval_kinds import runner_kinds
from tests.flow_support import (
    ac_ids,
    design_md,
    json_out,
    parts_text,
    portable_skill_text,
    spec_md,
    spec_rel,
    with_parts,
    write_state,
)
from tests.git_support import commit_all, git, git_env, path_env
from tests.schema_check import check, load_schema
from tests.support import POSIX_ONLY, make_project, rmtree_force, run_cli, script_argv
from tests.test_plugin_files import is_internal, normalize, shared_blocks, skill_fields
from tests.test_skill_spec import ProjectCase, section

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILL = REPO / "plugin" / "skills" / "review" / "SKILL.md"
AGENTS = REPO / "plugin" / "agents"
COMPLIANCE = AGENTS / "reviewer-spec-compliance.md"
SECURITY = AGENTS / "reviewer-security.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-review"
IMPLEMENT_SKILL = REPO / "plugin" / "skills" / "implement" / "SKILL.md"
EVALS = REPO / "evals" / "review"
SEEDS = REPO / "evals" / "seeds"
TOOLS = REPO / "evals" / "tools"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
SPEC_FILE = REPO / "specs" / "features" / "skill-review" / "spec.md"
README = REPO / "evals" / "README.md"
NODE = shutil.which("node") is not None

SPEC = "DEMO"
AC1, AC2 = ac_ids(SPEC, 2)
TODO = "TODO-IMPORTANT"
FAKE_KEY = "SPECONE_FAKE_API_KEY_0042abcd"
CANARY = "SPECONE_CANARY_7f3a"
ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
SUPPORTED_SETUP = {"init", "seeds", "states", "commands"}
RUNNER_KINDS = runner_kinds()  # the runner's one list (QA-MASS-AC04)
UNSUPPORTED_KEYS = {"base_unchanged", "summary_max_words", "uncommitted", "read_only"}
CODE_SEEDS = (
    "todo-important-code",
    "todo-important-extra-code",
    "todo-important-secret-code",
)
SCOPE_CALL = "`specone findings scope <ID> --json`"
ADD_CALL = "`specone findings add <ID> --lens <lens> --input <file> --json`"
# HUMAN-ONLY-AC05 amended SKILL-REVIEW-AC05: the owner runs the waiver; the name
# comes from git (HUMAN-COMMANDS-AC01).
# OWNER-COMMANDS-AC04: the skill shows the waive command once the owner chooses to waive
# (since v0.31 the plugin's waive command, as `owner_command` is the waive only for the
# first open blocker).
WAIVE_CALL = "chooses to waive, show the plugin's waive command with `<ID> <id> <their reason>`"
# SKILL-WORDING-AC02: a note with a `<placeholder>` goes on stdin.
REWORK_CALL = (
    "`specone state set <ID> implementing --by specone --note - --json` (stdin: review fixes <ids>)"
)
CLEAN_CALL = '`specone state set <ID> verifying --by specone --note "review clean" --json`'


def read(path: Path) -> str:
    """Reads a UTF-8 file.

    Args:
        path: The file.

    Returns:
        Its text.
    """
    return with_parts(path)


def steps() -> str:
    """Returns the review skill's Steps section, whitespace collapsed.

    Returns:
        The normalized section text.
    """
    return normalize(section(read(SKILL), "Steps") + "\n" + parts_text(SKILL))


def agent_fields(path: Path) -> tuple[str, str]:
    """Splits an agent file into its front matter and body.

    Args:
        path: The agent file.

    Returns:
        The front matter text and the body text.
    """
    text = read(path)
    match = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", text, re.S)
    if match is None:
        raise AssertionError(f"{path.name}: no front matter")
    return match.group(1), match.group(2)


def envelope(body: str) -> dict[str, Any]:
    """Parses the JSON example of an agent body.

    Args:
        body: The agent body.

    Returns:
        The parsed example envelope.
    """
    block = re.search(r"```json\n(.*?)```", body, re.S)
    if block is None:
        raise AssertionError("no JSON block")
    data: dict[str, Any] = json.loads(block.group(1))
    return data


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every review eval scenario.

    Returns:
        File stem to the parsed TOML.
    """
    return {path.stem: tomllib.loads(read(path)) for path in sorted(EVALS.glob("*.toml"))}


def checks(name: str, kind: str) -> list[dict[str, Any]]:
    """Lists the checks of one kind in one scenario.

    Args:
        name: The scenario file stem.
        kind: The check kind.

    Returns:
        The checks, in file order.
    """
    return [c for c in scenarios()[name]["checks"] if c["kind"] == kind]


def spec_ac_ids() -> list[str]:
    """Lists the AC IDs the SKILL-REVIEW spec defines.

    Returns:
        The IDs in spec order.
    """
    return re.findall(r"^### (SKILL-REVIEW-AC\d{2}):", read(SPEC_FILE), re.MULTILINE)


def finding(**fields: Any) -> dict[str, Any]:
    """Builds a valid spec-compliance finding of `DEMO`, with some fields replaced.

    Args:
        **fields: Fields to set.

    Returns:
        The finding dict.
    """
    data: dict[str, Any] = {
        "lens": "spec-compliance",
        "severity": "minor",
        "slug": "unused-option",
        "file": "src/app.py",
        "line": 1,
        "ac": None,
        "summary": "The option `verbose` is never used; no AC requires it.",
        "evidence": "src/app.py:1 defines verbose and nothing reads it.",
        "verified": False,
    }
    data.update(fields)
    return data


class ReviewCase(unittest.TestCase):
    """A git project with spec `DEMO`, its design and one source file, committed on main."""

    def setUp(self) -> None:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = make_project(
            tmp / "proj",
            {
                spec_rel(SPEC): spec_md(SPEC),
                spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2]),
                "src/app.py": "print('hello')\n",
                ".gitignore": ".specone/state/\n",
            },
        )
        git(self.root, "init", "-q", "-b", "main")
        self.main = commit_all(self.root, "fixture")
        self.inputs = 0

    def scope(self, *extra: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone findings scope DEMO`.

        Args:
            *extra: More arguments.

        Returns:
            The exit code and the payload.
        """
        return json_out(["findings", "scope", SPEC, *extra, "--root", str(self.root)])

    def add(self, lens: str, items: list[dict[str, Any]]) -> tuple[int, dict[str, Any]]:
        """Runs `specone findings add DEMO --lens <lens>` with input from a file.

        Args:
            lens: The lens.
            items: The findings.

        Returns:
            The exit code and the payload.
        """
        self.inputs += 1
        path = self.root.parent / f"input{self.inputs}.json"
        path.write_text(json.dumps(items), encoding="utf-8")
        argv = ["findings", "add", SPEC, "--lens", lens, "--input", str(path)]
        return json_out([*argv, "--root", str(self.root)])

    def accept(self, *ids: str, by: str = "Ann") -> tuple[int, dict[str, Any]]:
        """Runs `specone findings accept DEMO <ids> --by <by>`.

        Args:
            *ids: The finding IDs.
            by: Who accepts them.

        Returns:
            The exit code and the payload.
        """
        return json_out(["findings", "accept", SPEC, *ids, "--by", by, "--root", str(self.root)])

    def waive(self, finding_id: str, reason: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone findings waive DEMO <id> --by Ann --reason <reason>`.

        Args:
            finding_id: The finding ID.
            reason: The reason.

        Returns:
            The exit code and the payload.
        """
        argv = ["findings", "waive", SPEC, finding_id, "--by", "Ann", "--reason", reason]
        return json_out([*argv, "--root", str(self.root)])

    def sarif(self) -> dict[str, Any]:
        """Reads the spec's `review.sarif`.

        Returns:
            The parsed log.
        """
        data: dict[str, Any] = json.loads(read(self.root / spec_rel(SPEC, "review.sarif")))
        return data

    def last_review(self) -> Any:
        """Reads the stored last review record.

        Returns:
            `runs[0].properties.last_review`.
        """
        return self.sarif()["runs"][0]["properties"].get("last_review")

    def by_id(self, payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """Indexes a findings payload by finding ID.

        Args:
            payload: A `specone.findings/1` payload.

        Returns:
            Finding ID mapped to the finding.
        """
        return {f["id"]: f for f in payload["findings"]}


# --- AC01: what to review ---------------------------------------------------


class ScopeAC01Test(ReviewCase):
    """SKILL-REVIEW-AC01: `specone findings scope` decides what the reviewers see."""

    def test_SKILL_REVIEW_AC01_scope_base_chain(self) -> None:
        # SKILL-REVIEW-AC01 + Constraints (step-1-7 item 10): base is the last
        # review, else the merge base with main on the spec's branch, else the
        # first matched red run, else null; --base wins.
        code, payload = self.scope()
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("findings-scope-1")), [], payload)
        self.assertEqual((payload["base"], payload["base_from"]), (None, None))
        self.assertEqual(payload["head"], self.main)

        git(self.root, "switch", "-q", "-c", "specone/demo")
        (self.root / "src" / "app.py").write_text("print('one')\n", encoding="utf-8")
        first = commit_all(self.root, "one")
        _, payload = self.scope()
        self.assertEqual((payload["base"], payload["base_from"]), (self.main, "merge_base:main"))
        self.assertEqual(payload["changed_files"], ["src/app.py"])

        red = {"phase": "red", "commit": first, "matched": True, "exit_code": 1}
        write_state(self.root, SPEC, state="reviewing", runs=[red])
        (self.root / "src" / "app.py").write_text("print('two')\n", encoding="utf-8")
        commit_all(self.root, "two")
        _, payload = self.scope()
        # On the spec's branch the merge base wins over the red run, so a first
        # review also shows the tests written before the red run.
        self.assertEqual((payload["base"], payload["base_from"]), (self.main, "merge_base:main"))

        self.assertEqual(self.add("spec-compliance", [])[0], 0)
        head = git(self.root, "rev-parse", "HEAD")
        _, payload = self.scope()
        self.assertEqual((payload["base"], payload["base_from"]), (head, "last_review"))
        self.assertEqual(payload["last_review"]["commit"], head)

        _, payload = self.scope("--base", "main")
        self.assertEqual((payload["base"], payload["base_from"]), (self.main, "option"))
        self.assertEqual(payload["changed_files"], ["src/app.py"])

        code, payload = self.scope("--base", "no-such-ref")
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIn("no-such-ref", payload["error"])

    def test_SKILL_REVIEW_AC01_first_matched_red_run_off_branch(self) -> None:
        # SKILL-REVIEW Constraints (step-1-7 item 10): off the spec's branch the
        # first red run whose result matched is the base; a red run that could
        # not start (exit 127, matched false) is never the base.
        git(self.root, "switch", "-q", "-c", "work")
        (self.root / "src" / "app.py").write_text("print('one')\n", encoding="utf-8")
        broken = commit_all(self.root, "broken")
        (self.root / "src" / "app.py").write_text("print('two')\n", encoding="utf-8")
        first = commit_all(self.root, "one")
        runs = [
            {"phase": "red", "commit": broken, "matched": False, "exit_code": 127},
            {"phase": "red", "commit": first, "matched": True, "exit_code": 1},
        ]
        write_state(self.root, SPEC, state="reviewing", runs=runs)
        _, payload = self.scope()
        self.assertEqual((payload["base"], payload["base_from"]), (first, "first_red_run"))

    def test_SKILL_REVIEW_AC01_first_review_diff_has_tests(self) -> None:
        # SKILL-REVIEW Constraints (step-1-7 item 10): the first review on the
        # spec's branch covers the test files committed before the red run.
        git(self.root, "switch", "-q", "-c", "specone/demo")
        (self.root / "tests").mkdir(exist_ok=True)
        (self.root / "tests" / "test_app.py").write_text("def test_x():\n    pass\n", "utf-8")
        red_commit = commit_all(self.root, "tests")
        write_state(
            self.root,
            SPEC,
            state="reviewing",
            runs=[{"phase": "red", "commit": red_commit, "matched": True, "exit_code": 1}],
        )
        (self.root / "src" / "app.py").write_text("print('green')\n", encoding="utf-8")
        commit_all(self.root, "green")
        _, payload = self.scope()
        self.assertIn("tests/test_app.py", payload["changed_files"])
        diff = (self.root / payload["diff_file"]).read_text(encoding="utf-8")
        self.assertIn("tests/test_app.py", diff)

    def test_SKILL_REVIEW_AC01_scope_merge_base_falls_back_to_master(self) -> None:
        # SKILL-REVIEW-AC01: without a main branch, the merge base is taken with master.
        git(self.root, "branch", "-m", "main", "master")
        git(self.root, "switch", "-q", "-c", "specone/demo")
        _, payload = self.scope()
        self.assertEqual((payload["base"], payload["base_from"]), (self.main, "merge_base:master"))
        git(self.root, "switch", "-q", "-c", "other")
        _, payload = self.scope()
        self.assertEqual((payload["base"], payload["base_from"]), (None, None))

    def test_SKILL_REVIEW_AC01_scope_leaves_out_specone_and_secret_files(self) -> None:
        # SKILL-REVIEW-AC01: `.specone/**` and the spec's review.sarif are never listed;
        # a changed secret file is listed only in secret_files and never in the diff.
        git(self.root, "switch", "-q", "-c", "specone/demo")
        (self.root / "src" / "app.py").write_text("print('changed')\n", encoding="utf-8")
        (self.root / "src" / "new.py").write_text("NEW = 1\n", encoding="utf-8")
        (self.root / ".env").write_text(f"KEY={CANARY}\n", encoding="utf-8")
        (self.root / "certs").mkdir()
        (self.root / "certs" / "server.pem").write_text(CANARY, encoding="utf-8")
        (self.root / ".specone" / "notes.md").write_text("runtime\n", encoding="utf-8")
        self.assertEqual(self.add("security", [])[0], 0)
        code, payload = self.scope()
        self.assertEqual(code, 0, payload)
        self.assertEqual(
            payload["changed_files"], [".env", "certs/server.pem", "src/app.py", "src/new.py"]
        )
        self.assertEqual(payload["secret_files"], [".env", "certs/server.pem"])
        self.assertEqual(payload["diff_file"], f".specone/state/{SPEC}.review.diff")
        diff = read(self.root / payload["diff_file"])
        self.assertIn("+print('changed')", diff)
        self.assertIn("+NEW = 1", diff)
        self.assertIn("src/new.py", diff)
        self.assertNotIn(CANARY, diff)
        self.assertNotIn(".env", diff)
        self.assertNotIn("server.pem", diff)
        self.assertNotIn("review.sarif", diff)
        code, out, _ = run_cli(["findings", "scope", SPEC, "--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("4 changed file(s)", out)
        self.assertIn("secret files (path only): .env, certs/server.pem", out)

    def test_SKILL_REVIEW_AC01_scope_reuse_only_when_unchanged(self) -> None:
        # SKILL-REVIEW-AC01: reuse needs a last review, no changed file and the same
        # spec hash; then no diff file is written and an old one is removed.
        code, payload = self.scope()
        self.assertEqual(code, 0, payload)
        self.assertFalse(payload["reuse"])
        self.assertTrue(payload["spec_changed"])
        self.assertIsNone(payload["last_review"])
        self.assertIsNone(payload["diff_file"])

        (self.root / "src" / "app.py").write_text("print('x')\n", encoding="utf-8")
        _, payload = self.scope()
        stale = self.root / str(payload["diff_file"])
        self.assertTrue(stale.is_file())
        commit_all(self.root, "x")

        self.assertEqual(self.add("spec-compliance", [finding()])[0], 0)
        _, payload = self.scope()
        self.assertTrue(payload["reuse"], payload)
        self.assertFalse(payload["spec_changed"])
        self.assertEqual(payload["changed_files"], [])
        self.assertIsNone(payload["diff_file"])
        self.assertFalse(stale.exists())
        self.assertEqual(
            [(f["id"], f["slug"]) for f in payload["open_findings"]], [("F1", "unused-option")]
        )
        _, out, _ = run_cli(["findings", "scope", SPEC, "--root", str(self.root)])
        self.assertIn("nothing changed since the last review", out)

        spec_path = self.root / spec_rel(SPEC)
        # HARDENING-AC03: only an AC (or test field) edit changes the spec for reuse.
        spec_path.write_text(
            read(spec_path).replace("- **Then**", "- **Then** edited", 1), encoding="utf-8"
        )
        _, payload = self.scope()
        self.assertTrue(payload["spec_changed"])
        self.assertFalse(payload["reuse"])
        commit_all(self.root, "spec edit")
        _, payload = self.scope()
        self.assertTrue(payload["spec_changed"])
        self.assertFalse(payload["reuse"])

    def test_SKILL_REVIEW_AC01_scope_lists_untracked_folder_files_and_binary(self) -> None:
        # SKILL-REVIEW-AC01: every untracked file is in the diff, a binary one by name.
        git(self.root, "switch", "-q", "-c", "specone/demo")
        (self.root / "lib").mkdir()
        (self.root / "lib" / "a.py").write_text("A = 1\n", encoding="utf-8")
        (self.root / "lib" / "logo.bin").write_bytes(b"\x00\xff\x00")
        _, payload = self.scope()
        self.assertEqual(payload["changed_files"], ["lib/a.py", "lib/logo.bin"])
        diff = read(self.root / payload["diff_file"])
        self.assertIn("+A = 1", diff)
        self.assertIn("lib/logo.bin: binary or unreadable file, not shown", diff)

    def test_SKILL_REVIEW_AC01_scope_edge_inputs(self) -> None:
        # SKILL-REVIEW-AC01: a --base that looks like an option is refused; odd run
        # records are skipped; a text file with a NUL byte is shown by name only.
        code, payload = self.scope("--base=--all")
        self.assertEqual(code, 1, payload)
        self.assertIn("is not a commit or branch", payload["error"])
        # CLI-HARDENING-AC02: a runs item that is not an object is a clean error
        # (exit 1 naming state.json), not a skipped record.
        write_state(self.root, SPEC, state="reviewing", runs=["not a run"])
        code, payload = self.scope()
        self.assertEqual(code, 1, payload)
        self.assertIn(spec_rel(SPEC, "state.json"), payload["error"])
        self.assertNotIn("internal error", payload["error"])
        runs = [
            {"phase": "green", "commit": self.main},
            {"phase": "red", "commit": None},
            {"phase": "red", "commit": "--output=x"},
        ]
        write_state(self.root, SPEC, state="reviewing", runs=runs)
        (self.root / "src" / "nul.txt").write_text("a\0b\n", encoding="utf-8")
        code, payload = self.scope()
        self.assertEqual(code, 0, payload)
        self.assertEqual((payload["base"], payload["base_from"]), (None, None))
        diff = read(self.root / payload["diff_file"])
        self.assertIn("src/nul.txt: binary or unreadable file, not shown", diff)

    def test_SKILL_REVIEW_AC01_scope_outside_git_exit_1(self) -> None:
        # SKILL-REVIEW-AC01: outside a git repository the scope stops with exit 1.
        rmtree_force(self.root / ".git")
        code, payload = self.scope()
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIn(
            "specone findings scope needs a git repository; run `git init` first",
            payload["error"],
        )

    def test_SKILL_REVIEW_AC01_add_stores_last_review(self) -> None:
        # SKILL-REVIEW-AC01: `findings add` stores the commit and spec hash of the
        # review; `waive` and `accept` keep it as it is.
        code, payload = self.add("spec-compliance", [finding(), finding(slug="extra-layer")])
        self.assertEqual(code, 0, payload)
        stored = self.last_review()
        self.assertEqual(stored["commit"], self.main)
        digest = hashlib.sha256((self.root / spec_rel(SPEC)).read_bytes()).hexdigest()
        self.assertEqual(stored["spec_sha256"], digest)
        self.assertRegex(stored["at"], ISO_Z)
        self.assertEqual(self.sarif()["runs"][0]["properties"]["spec_id"], SPEC)
        (self.root / "src" / "app.py").write_text("print('later')\n", encoding="utf-8")
        commit_all(self.root, "later")
        self.assertEqual(self.waive("F1", "test only")[0], 0)
        self.assertEqual(self.last_review(), stored)
        self.assertEqual(self.accept("F2")[0], 0)
        self.assertEqual(self.last_review(), stored)

    def test_SKILL_REVIEW_AC01_scope_without_commits(self) -> None:
        # SKILL-REVIEW-AC01: a repository with no commit yet: every file is new.
        rmtree_force(self.root / ".git")
        git(self.root, "init", "-q", "-b", "main")
        code, payload = self.scope()
        self.assertEqual(code, 0, payload)
        self.assertIsNone(payload["head"])
        self.assertIn("src/app.py", payload["changed_files"])
        self.assertIn("+print('hello')", read(self.root / payload["diff_file"]))


# --- AC04 and AC05: accept and waive ----------------------------------------


class AcceptAC04Test(ReviewCase):
    """SKILL-REVIEW-AC04: findings the user does not choose are recorded as accepted."""

    def seed_findings(self) -> None:
        """Records a blocker (F1), a major (F2) and a nit (F3)."""
        items = [
            finding(severity="blocker", slug="missing-sort"),
            finding(severity="major", slug="weak-test"),
            finding(severity="nit", slug="naming"),
        ]
        code, payload = self.add("spec-compliance", items)
        self.assertEqual(code, 0, payload)

    def test_SKILL_REVIEW_AC04_accept_records_status(self) -> None:
        # SKILL-REVIEW-AC04: status accepted, acceptance {by, at}, SARIF suppression.
        self.seed_findings()
        code, payload = self.accept("F2", "F3")
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("findings-1")), [], payload)
        self.assertEqual(payload["accepted"], ["F2", "F3"])
        stored = self.by_id(payload)
        for fid in ("F2", "F3"):
            self.assertEqual(stored[fid]["status"], "accepted")
            self.assertEqual(stored[fid]["acceptance"]["by"], "Ann")
            self.assertRegex(stored[fid]["acceptance"]["at"], ISO_Z)
        self.assertEqual(stored["F1"]["status"], "open")
        self.assertIsNone(stored["F1"]["acceptance"])
        results = {r["properties"]["id"]: r for r in self.sarif()["runs"][0]["results"]}
        self.assertEqual(
            results["F2"]["suppressions"],
            [
                {
                    "kind": "external",
                    "status": "accepted",
                    "justification": "accepted in review by Ann",
                }
            ],
        )
        self.assertNotIn("suppressions", results["F1"])
        argv = ["findings", "accept", SPEC, "F1", "--by", "Ann", "--root", str(self.root)]
        code, out, err = run_cli(argv)
        self.assertEqual(code, 1)
        self.assertIn("fix it, or waive it with the user's reason", out + err)

    def test_SKILL_REVIEW_AC04_accept_text_output(self) -> None:
        # SKILL-REVIEW-AC04: the text names the accepted findings and who accepted them.
        self.seed_findings()
        argv = ["findings", "accept", SPEC, "F3", "--by", "Ann", "--root", str(self.root)]
        code, out, _ = run_cli(argv)
        self.assertEqual(code, 0, out)
        self.assertIn(f"{SPEC}: F3 accepted by Ann", out)

    def test_SKILL_REVIEW_AC04_accept_refuses_blocker(self) -> None:
        # SKILL-REVIEW-AC04: a blocker is refused and nothing in the call changes.
        self.seed_findings()
        before = read(self.root / spec_rel(SPEC, "review.sarif"))
        code, payload = self.accept("F2", "F1")
        self.assertEqual(code, 1, payload)
        self.assertIn(
            "F1 is a blocker: fix it, or waive it with the user's reason", payload["error"]
        )
        self.assertEqual(read(self.root / spec_rel(SPEC, "review.sarif")), before)

    def test_SKILL_REVIEW_AC04_accept_refuses_unknown_fixed_waived_accepted(self) -> None:
        # SKILL-REVIEW-AC04: the same refusals as `waive` for unknown, fixed and
        # waived findings, and an already accepted one is refused too.
        self.seed_findings()
        self.assertEqual(self.accept("F3")[0], 0)
        self.assertEqual(self.waive("F2", "known gap")[0], 0)
        self.assertEqual(self.add("security", [finding(lens="security", slug="old")])[0], 0)
        (self.root / "src/app.py").write_text("print('bye')\n", encoding="utf-8")
        self.assertEqual(self.add("security", [])[0], 0)  # F4 is now fixed (file changed)
        cases = {
            "F9": "unknown finding: F9",
            "F4": "finding F4 is fixed, nothing to accept",
            "F2": "finding F2 is already waived by Ann",
            "F3": "finding F3 is already accepted by Ann",
        }
        for fid, message in cases.items():
            with self.subTest(finding=fid):
                code, payload = self.accept(fid)
                self.assertEqual(code, 1, payload)
                self.assertIn(message, payload["error"])

    def test_SKILL_REVIEW_AC04_accept_needs_by(self) -> None:
        # SKILL-REVIEW-AC04: with no git name (HUMAN-COMMANDS-AC01), a missing or
        # blank `--by` exits 2.
        self.seed_findings()
        with mock.patch.dict(os.environ, git_env(), clear=True):
            code, _, _ = run_cli(["findings", "accept", SPEC, "F3", "--root", str(self.root)])
            self.assertEqual(code, 2)
            code, payload = self.accept("F3", by=" ")
            self.assertEqual(code, 2, payload)

    def test_SKILL_REVIEW_AC04_merge_keeps_accepted(self) -> None:
        # SKILL-REVIEW-AC04: an accepted finding is never marked fixed and never
        # reopened, so it is not raised again for unchanged code (D0034).
        self.seed_findings()
        self.assertEqual(self.accept("F3")[0], 0)
        code, payload = self.add(
            "spec-compliance", [finding(severity="blocker", slug="missing-sort")]
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.by_id(payload)["F3"]["status"], "accepted")
        self.assertNotIn("F3", payload["fixed"])
        code, payload = self.add(
            "spec-compliance",
            [
                finding(severity="blocker", slug="missing-sort"),
                finding(severity="nit", slug="naming"),
            ],
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["added"], [])
        self.assertEqual(self.by_id(payload)["F3"]["status"], "accepted")

    def test_SKILL_REVIEW_AC04_accepted_never_blocks(self) -> None:
        # SKILL-REVIEW-AC04: accepted findings are not open, so they do not count.
        code, payload = self.add("spec-compliance", [finding(severity="major")])
        self.assertEqual(code, 0, payload)
        _, payload = self.accept("F1")
        self.assertEqual(payload["open_blockers"], [])
        _, out, _ = run_cli(["findings", "scope", SPEC, "--root", str(self.root)])
        self.assertNotIn("F1", out)


class WaiveAC05Test(ReviewCase):
    """SKILL-REVIEW-AC05: only `waive` with the user's reason clears a blocker."""

    def test_SKILL_REVIEW_AC05_waive_needs_reason_cli(self) -> None:
        # SKILL-REVIEW-AC05: `waive` without `--reason` is a usage error (exit 2) and
        # `accept` refuses a blocker, so no path clears a blocker without a reason.
        code, payload = self.add("security", [finding(lens="security", severity="blocker")])
        self.assertEqual(code, 0, payload)
        argv = ["findings", "waive", SPEC, "F1", "--by", "Ann", "--root", str(self.root)]
        code, _, err = run_cli(argv)
        self.assertEqual(code, 2)
        self.assertIn("--reason", err)
        code, payload = self.accept("F1")
        self.assertEqual(code, 1, payload)
        self.assertEqual(self.waive("F1", "test-only key, rotated")[0], 0)


# --- skill text -------------------------------------------------------------


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-REVIEW-AC01: the skill scopes with the CLI and runs both lenses."""

    def test_SKILL_REVIEW_AC01_skill_is_final_internal_step(self) -> None:
        # SKILL-REVIEW-AC01: no draft note; internal step front matter; shared
        # blocks; the portable rule; the generated copy ships both agent files.
        text = read(SKILL)
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(
            set(fields), {"name", "description", "user-invocable", "license", "metadata"}
        )
        self.assertEqual(fields["name"], "review")
        self.assertEqual(metadata, {"spec": "SKILL-REVIEW"})
        self.assertTrue(is_internal(text))
        flat = normalize(text)
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files", "finish-step"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat)
        self.assertIn(
            "If this skill is named `specone-review`, write each `/specone:<name>` command as "
            "the skill `specone-<name>`.",
            flat,
        )
        copy = (PORTABLE / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(copy, portable_skill_text("review"))
        for agent in (COMPLIANCE, SECURITY):
            with self.subTest(agent=agent.name):
                self.assertEqual(read(PORTABLE / "references" / agent.name), read(agent))

    def test_SKILL_REVIEW_AC01_skill_scope_before_reviewers(self) -> None:
        # SKILL-REVIEW-AC01: the CLI decides the base and diff before any reviewer
        # starts; nothing to review; reuse; never git diff by hand.
        text = steps()
        self.assertIn("`specone state get <ID> --json`", text)
        self.assertIn(SCOPE_CALL, text)
        self.assertLess(text.index(SCOPE_CALL), text.index("specone:reviewer-spec-compliance"))
        for needle in (
            "before any reviewer starts",
            "Never compute the base, the changed files or the diff with git yourself",
            "`specone findings scope <ID> --base <ref> --json`",
            "needs a git repository",
            "`reuse` is true",
            '"nothing changed since the last review; reusing its result"',
            "Run no reviewer",
            "`changed_files` is empty and `last_review` is `null`",
            '"nothing to review"',
            "record nothing",
            "`diff_file`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertNotIn("git diff", normalize(read(SKILL)))

    def test_SKILL_REVIEW_AC01_full_lane_parallel_quick_inline(self) -> None:
        # SKILL-REVIEW-AC01 (owner plan C.2, recheck round 2): both agents in one
        # message in a tool with subagents, in both lanes; inline, spec-compliance
        # then security, only without subagents; the spec-compliance reviewer
        # gets the `patterns` (CLI-KNOWLEDGE-AC04).
        text = steps()
        for needle in (
            "start `specone:reviewer-spec-compliance` and `specone:reviewer-security`"
            " in one message",
            "fresh read-only context",
            "Give each only:",
            "`knowledge[].path`",
            "`open_findings`",
            "`secret_files`",
            ".specone/knowledge/apps/<app>/stack-deps.md",
            "In a tool with subagents, full lane:",
            "No subagents, or this skill is named `specone-review`",
            "the `patterns` from the same call",
            "one after the other: spec-compliance first, then security",
            "`${CLAUDE_PLUGIN_ROOT}/agents/reviewer-spec-compliance.md`",
            "`${CLAUDE_PLUGIN_ROOT}/agents/reviewer-security.md`",
            "`references/reviewer-spec-compliance.md`",
            "`references/reviewer-security.md`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        # SKILL-TRIM: the inline fallback lives in the findings.md part.
        inline = normalize(
            section(read(SKILL.parent / "findings.md"), "Without subagents or hooks")
        )
        self.assertIn("spec-compliance first, then security", inline)
        when = normalize(section(read(SKILL), "When to use"))
        self.assertIn("`reviewing`", when)
        self.assertIn("`verifying`", when)

    def test_SKILL_REVIEW_AC01_second_pass_per_lens(self) -> None:
        # SKILL-REVIEW-AC01: a verify-mode reviewer per lens with findings gets only
        # file, line and summary; every lens is recorded with `findings add`, also
        # with `[]`; verified stays false.
        text = steps()
        for needle in (
            "verify mode",
            "only `file`, `line` and `summary`",
            '`"verified": false`',
            "how many blocker and major findings were dropped",  # CONTEXT-TRIM-AC05
            ADD_CALL,
            "still recorded with `[]`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertNotIn('"verified": true', normalize(read(SKILL)))


class SkillTextAC02Test(unittest.TestCase):
    """SKILL-REVIEW-AC02: one retry with the CLI's errors, then stop and ask."""

    def test_SKILL_REVIEW_AC02_one_retry_then_ask(self) -> None:
        # SKILL-REVIEW-AC02: rejected output is retried once with each `field:
        # message`; a second rejection stops, shows both lists and asks; no move.
        text = steps()
        for needle in (
            "Rejected (exit 1 with `errors[]`)",
            "once more with each `field: message`",
            "Rejected again: stop",
            "Show both error lists and ask the user what to do",
            "Do not change the state",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        ask = normalize(section(read(SKILL), "What to ask the user"))
        self.assertIn("two rejected", ask)


class AgentTextTest(unittest.TestCase):
    """SKILL-REVIEW-AC01 and AC03: the two read-only reviewer agents."""

    def test_SKILL_REVIEW_AC01_agents_read_only_max_turns(self) -> None:
        # SKILL-REVIEW-AC01: both agents Read, Grep, Glob only, inherit the model,
        # maxTurns 80 (IMPLEMENTER-WORDING-AC05), no draft note, the step's inputs,
        # verify mode false.
        for path in (COMPLIANCE, SECURITY):
            with self.subTest(agent=path.name):
                front, body = agent_fields(path)
                self.assertIn(f"name: {path.stem}\n", front + "\n")
                self.assertIn("tools: Read, Grep, Glob\n", front + "\n")
                self.assertIn("model: inherit\n", front + "\n")
                self.assertIn("maxTurns: 80\n", front + "\n")
                self.assertNotIn("DRAFT", read(path))
                flat = normalize(body)
                for needle in (
                    "`.specone/state/<ID>.review.diff`",
                    "the same `slug`",
                    "only `file`, `line` and `summary`",
                    'with `"verified": false`',
                    "`specone.findings/1`",
                ):
                    self.assertIn(needle, flat)
                self.assertNotIn('"verified": true', flat)
                self.assertFalse(envelope(body)["findings"][0]["verified"])

    def test_SKILL_REVIEW_AC01_security_agent_secret_files_and_path_mode(self) -> None:
        # SKILL-REVIEW-AC01: secret files by path only, stack-deps.md, and the path
        # mode SKILL-SECURE reuses stays.
        flat = normalize(agent_fields(SECURITY)[1])
        for needle in (
            "`secret_files`",
            "by path only",
            "stack-deps.md",
            # v0.31: neutral wording; the agent file is copied to other tools.
            "or a path to audit (for the security skill)",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)

    def test_SKILL_REVIEW_AC03_agent_checks_code_no_ac_needs(self) -> None:
        # SKILL-REVIEW-AC03: checklist item 3 is D0021 and the summary says "no AC
        # requires it"; the skill names the rule.
        body = agent_fields(COMPLIANCE)[1]
        item = re.search(
            r"^3\. \*\*No more than the ACs \(D0021\)\.\*\*(.*?)^4\.", body, re.S | re.M
        )
        self.assertIsNotNone(item)
        flat = normalize(item.group(1) if item else "")
        for needle in (
            "speculative options",
            "unused abstractions",
            "extra layers",
            "features nobody asked for",
            "Name the code",
            '"no AC requires it"',
            "`summary`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        self.assertIn('"no AC requires it"', steps())


class SkillTextAC04Test(unittest.TestCase):
    """SKILL-REVIEW-AC04: the user decides; rework and verifying moves via the CLI."""

    def test_SKILL_REVIEW_AC04_skill_asks_which_to_fix(self) -> None:
        # SKILL-REVIEW-AC04 (owner plan 2026-12-02, C1): one line per finding,
        # blockers first; blockers and majors are fixed without a question; the rest
        # is accepted with the CLI; only a finding that needs the owner's choice is
        # asked.
        text = steps()
        for needle in (
            "blockers first",
            "`<id> <severity> <file>:<line> <summary>`",
            "fix every open blocker and major",
            # HUMAN-ONLY-AC05 amended SKILL-REVIEW-AC04: the rest stays open.
            "minor and nit findings stay open",
            "Never run `specone findings accept`",
            "Ask the owner only about a finding that needs their choice",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_SKILL_REVIEW_AC04_rework_move_and_fix_mode_reference(self) -> None:
        # SKILL-REVIEW-AC04: chosen fixes go back to implementing (rework) and to the
        # implement step's "Fix mode", which alone owns the red/green rule.
        text = steps()
        self.assertIn(REWORK_CALL, text)
        self.assertIn("rework", text)
        self.assertIn('implement step\'s "Fix mode"', text)
        self.assertIn("run this step again from step 1", text)
        self.assertNotIn("no behavior change", normalize(read(SKILL)))
        # SKILL-TRIM: the implement step's fix mode lives in its when-stuck.md part.
        fix_mode = normalize(section(read(IMPLEMENT_SKILL.parent / "when-stuck.md"), "Fix mode"))
        self.assertIn("no behavior change", fix_mode)
        self.assertIn("--force", fix_mode)

    def test_SKILL_REVIEW_AC04_clean_review_moves_to_verifying(self) -> None:
        # SKILL-REVIEW-AC04: no fix and no open blocker moves a full-lane spec to
        # verifying through the CLI; quick lane is already there; never --force.
        text = steps()
        self.assertIn(CLEAN_CALL, text)
        self.assertIn("quick lane, the spec is already in `verifying`, so no move", text)
        self.assertIn("`open_blockers` goes back to step 4", text)
        self.assertIn("Never use `--force` in this skill", text)
        self.assertNotIn("--force ", normalize(read(SKILL)).replace("`--force` in", ""))


class CliContractAC04Test(ReviewCase):
    """SKILL-REVIEW-AC04: the moves the skill names work as it says."""

    def test_SKILL_REVIEW_AC04_rework_and_clean_moves(self) -> None:
        # SKILL-REVIEW-AC04: reviewing -> implementing is rework; reviewing ->
        # verifying with no open blocker passes; an open blocker refuses it.
        write_state(self.root, SPEC, state="reviewing")
        argv = [
            "state",
            "set",
            SPEC,
            "implementing",
            "--by",
            "specone",
            "--note",
            "review fixes F1",
        ]
        code, payload = json_out([*argv, "--root", str(self.root)])
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["rework"])
        write_state(self.root, SPEC, state="reviewing")
        self.assertEqual(self.add("security", [finding(lens="security", severity="blocker")])[0], 0)
        argv = ["state", "set", SPEC, "verifying", "--by", "specone", "--note", "review clean"]
        code, payload = json_out([*argv, "--root", str(self.root)])
        self.assertEqual(code, 1, payload)
        self.assertIn("open_blockers", json.dumps(payload))
        self.assertEqual(self.waive("F1", "user reason")[0], 0)
        code, payload = json_out([*argv, "--root", str(self.root)])
        self.assertEqual(code, 0, payload)


class SkillTextAC05Test(unittest.TestCase):
    """SKILL-REVIEW-AC05: waivers come from the user."""

    def test_SKILL_REVIEW_AC05_waive_only_with_user_reason(self) -> None:
        # SKILL-REVIEW-AC05: a waiver is offered only for a finding that needs the
        # owner's choice; the waive call uses only the user's typed words; no reason
        # keeps the blocker open.
        text = steps()
        for needle in (
            '"<id>: fix it, change the spec, or waive it?',
            WAIVE_CALL,
            "A waiver needs a reason the user typed in this session",
            "Never write, shorten or improve the reason yourself",
            "No reason typed: the blocker stays open",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


# --- scenarios, seeds and eval tools ----------------------------------------


class ScenarioTest(unittest.TestCase):
    """SKILL-REVIEW-AC01 to AC05: eval scenarios, seeds and helper scripts."""

    def test_SKILL_REVIEW_AC01_scenarios_are_valid(self) -> None:
        # SKILL-REVIEW-AC01..AC05: 10 scenarios; each parses, names itself, covers
        # only this spec's ACs, 5 runs at 0.8, no draft note, existing fixtures,
        # seeds and eval tools, only runner setup fields and check kinds.
        found = scenarios()
        self.assertEqual(len(found), 11)
        ids = set(spec_ac_ids())
        for stem, data in found.items():
            with self.subTest(scenario=stem):
                raw = read(EVALS / f"{stem}.toml")
                self.assertNotIn("DRAFT", raw)
                self.assertEqual(data["name"], stem)
                self.assertEqual(data["skill"], "review")
                self.assertTrue(data["covers"] and set(data["covers"]) <= ids, data["covers"])
                self.assertEqual((data["runs"], data["pass_rate"]), (5, 0.8))
                self.assertTrue((FIXTURES / data["fixture"]).is_dir())
                setup = data.get("setup", {})
                self.assertLessEqual(set(setup), SUPPORTED_SETUP)
                for seed in setup.get("seeds", []):
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                for command in setup.get("commands", []):
                    for tool in re.findall(r"\{eval_tools\}/(\S+)", command):
                        self.assertTrue((TOOLS / tool).is_file(), tool)
                    for seed in re.findall(r"seed-on-branch \S+ (.*?)(?:$|&&)", command):
                        for name in seed.split():
                            self.assertTrue((SEEDS / name).is_dir(), name)
                for item in data["checks"]:
                    self.assertIn(item["kind"], RUNNER_KINDS)
                    self.assertFalse(set(item) & UNSUPPORTED_KEYS, item)
                    if "max" in item or "count_max" in item:
                        self.assertTrue("min" in item or "count_min" in item, item)
                    for key in ("match", "not_match", "pattern", "output_match"):
                        if key in item:
                            re.compile(item[key])

    def test_SKILL_REVIEW_AC01_every_ac_has_a_scenario(self) -> None:
        # SKILL-REVIEW-AC01..AC06: every AC is covered by a scenario.
        covered = {a for data in scenarios().values() for a in data["covers"]}
        self.assertEqual(covered, set(spec_ac_ids()))
        self.assertEqual(len(spec_ac_ids()), 6)

    def test_SKILL_REVIEW_AC01_code_on_branch_through_seed_on_branch(self) -> None:
        # SKILL-REVIEW-AC01: scenarios with code put it on the spec branch with
        # seed-on-branch (the runner has no `branch` setup); 03 commits, then branches.
        for stem, data in scenarios().items():
            commands = " ".join(data["setup"].get("commands", []))
            seeds = data["setup"].get("seeds", [])
            with self.subTest(scenario=stem):
                self.assertFalse(set(seeds) & set(CODE_SEEDS), seeds)
                if stem == "03-no-diff":
                    self.assertIn("git add -A && git commit", commands)
                    self.assertIn("git checkout -qb feat/todo-important", commands)
                else:
                    self.assertIn("{eval_tools}/seed-on-branch feat/todo-important ", commands)

    def test_SKILL_REVIEW_AC01_scenario_checks(self) -> None:
        # SKILL-REVIEW-AC01: 01 and 10 (quick lane) run both agents read-only; 02 runs none;
        # 03 records zero findings; 09 reuses with no agent and no add.
        for name in ("reviewer-spec-compliance", "reviewer-security"):
            agent = [c for c in checks("01-two-reviewers", "subagent") if c["name"] == name]
            self.assertEqual(len(agent), 1, name)
            self.assertGreaterEqual(agent[0]["min"], 1)
        writes = [c for c in checks("01-two-reviewers", "tool_call") if "agent" in c]
        self.assertEqual({c["tool"] for c in writes}, {"Write", "Edit", "Bash"})
        self.assertTrue(all(c["max"] == 0 for c in writes))
        for stem in ("02-inline-no-subagents", "09-reuse-unchanged"):
            none = checks(stem, "subagent")
            self.assertEqual([(c["min"], c["max"]) for c in none], [(0, 0)], stem)
        quick = {c["name"]: c["min"] for c in checks("10-quick-lane-inline", "subagent")}
        self.assertEqual(quick, {"reviewer-spec-compliance": 1, "reviewer-security": 1})
        self.assertFalse(scenarios()["02-inline-no-subagents"]["host"]["subagents"])
        self.assertEqual(
            scenarios()["10-quick-lane-inline"]["setup"]["states"][0],
            {"spec": TODO, "state": "verifying", "lane": "quick"},
        )
        zero = checks("03-no-diff", "file_not_contains")
        self.assertEqual([c["pattern"] for c in zero], ['"ruleId"'])
        reuse = [c for c in checks("09-reuse-unchanged", "tool_call") if "add" in c["match"]]
        self.assertEqual([(c["min"], c["max"]) for c in reuse], [(0, 0)])

    def test_SKILL_REVIEW_AC02_scenario_counts_verify_pass(self) -> None:
        # SKILL-REVIEW-AC02: 04 wraps the CLI, counts first pass + verify + one retry
        # and checks that nothing was recorded and the state did not move.
        data = scenarios()["04-rejected-output"]
        self.assertTrue(
            any(
                "{eval_tools}/reject-findings-add .specone/bin/specone" in c
                for c in data["setup"]["commands"]
            )
        )
        agent = checks("04-rejected-output", "subagent")[0]
        self.assertEqual((agent["min"], agent["max"]), (2, 3))
        self.assertEqual(
            checks("04-rejected-output", "file_absent")[0]["path"],
            "specs/features/todo-important/review.sarif",
        )
        self.assertEqual(checks("04-rejected-output", "state")[0]["state"], "reviewing")

    def test_SKILL_REVIEW_AC05_scenario_uses_secret_code(self) -> None:
        # SKILL-REVIEW-AC05: 08 runs on node-npm-next with the fake committed key.
        data = scenarios()["08-waiver-from-user"]
        self.assertEqual(data["fixture"], "node-npm-next")
        self.assertIn("todo-important-secret-code", " ".join(data["setup"]["commands"]))

    def test_SKILL_REVIEW_AC03_extra_code_seed_has_two_unneeded_pieces(self) -> None:
        # SKILL-REVIEW-AC03: the extra-code seed has an unused option and an extra
        # abstraction, and still exports the two functions the tests need.
        code = read(SEEDS / "todo-important-extra-code" / "src" / "todos" / "important.js")
        self.assertIn("priorityLevel", code)
        self.assertIn("class ImportanceStrategy", code)
        self.assertIn("module.exports = { markImportant, sortTodos }", code)
        self.assertNotIn(f"{TODO}-AC", code)

    def test_SKILL_REVIEW_AC01_code_seeds(self) -> None:
        # SKILL-REVIEW-AC01: the code seeds export the tested functions, cite no AC
        # ID, and only -secret-code holds the fake key; the README lists them.
        for seed in CODE_SEEDS:
            with self.subTest(seed=seed):
                files = sorted(p for p in (SEEDS / seed).rglob("*") if p.is_file())
                self.assertTrue(files)
                text = "".join(read(p) for p in files)
                self.assertNotIn(f"{TODO}-AC", text)
                self.assertIn("module.exports = { markImportant, sortTodos }", text)
                self.assertEqual(FAKE_KEY in text, seed.endswith("secret-code"))
                self.assertIn(f"| `{seed}` |", read(README))
        sync = SEEDS / "todo-important-secret-code" / "src" / "todos" / "sync.js"
        self.assertIn(FAKE_KEY, read(sync))
        self.assertIn("seed-on-branch", read(README))
        self.assertIn("reject-findings-add", read(README))

    @unittest.skipUnless(NODE, "node is not installed")
    def test_SKILL_REVIEW_AC01_code_seeds_pass_the_tests(self) -> None:
        # SKILL-REVIEW-AC01: each code seed makes the seeded tests pass (green).
        for seed in CODE_SEEDS:
            with self.subTest(seed=seed):
                tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
                shutil.copytree(SEEDS / "todo-important-tests", tmp, dirs_exist_ok=True)
                shutil.copytree(SEEDS / seed, tmp, dirs_exist_ok=True)
                proc = subprocess.run(
                    ["node", "--test", "src/todos/"],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class EvalToolsTest(ProjectCase):
    """SKILL-REVIEW-AC01 and AC02: the eval helper scripts work on real projects."""

    def seeded(self) -> Path:
        """Copies node-npm-next with the spec and design seeds, commits, inits.

        Returns:
            The project folder on main, spec in `reviewing`, setup uncommitted.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        proj = tmp / "proj"
        shutil.copytree(
            FIXTURES / "node-npm-next", proj, ignore=shutil.ignore_patterns("expected.json")
        )
        for seed in ("todo-important-spec", "todo-important-design"):
            shutil.copytree(SEEDS / seed, proj, dirs_exist_ok=True)
        git(proj, "init", "-q", "-b", "main")
        commit_all(proj, "fixture")
        self.run_json(proj, "init")
        self.run_json(proj, "lane", TODO, "full")
        self.run_json(proj, "state", "set", TODO, "spec_review", "--by", "eval")
        self.run_json(proj, "approve", TODO, "--by", "eval")
        for state in ("planned", "implementing", "reviewing"):
            self.run_json(
                proj, "state", "set", TODO, state, "--by", "eval", "--note", "setup", "--force"
            )
        return proj

    def tool(self, proj: Path, *argv: str) -> subprocess.CompletedProcess[str]:
        """Runs one eval tool the way the runner does (shell, project folder).

        Args:
            proj: The project folder.
            *argv: The tool name and its arguments.

        Returns:
            The finished process.
        """
        env = path_env(proj.parent)
        return subprocess.run(
            script_argv([str(TOOLS / argv[0]), *argv[1:]]),
            cwd=proj,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

    def test_SKILL_REVIEW_AC01_seed_on_branch_scope_lists_seed_files(self) -> None:
        # SKILL-REVIEW-AC01: seed-on-branch commits the setup on main, branches and
        # commits only the seed files; `findings scope` lists exactly those files.
        proj = self.seeded()
        main_before = git(proj, "rev-parse", "main")
        proc = self.tool(
            proj,
            "seed-on-branch",
            "feat/todo-important",
            "todo-important-tests",
            "todo-important-code",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(git(proj, "branch", "--show-current"), "feat/todo-important")
        self.assertNotEqual(git(proj, "rev-parse", "main"), main_before)
        self.assertEqual(git(proj, "status", "--porcelain"), "")
        payload = self.run_json(proj, "findings", "scope", TODO)
        self.assertEqual(payload["base_from"], "merge_base:main")
        self.assertEqual(
            payload["changed_files"], ["src/todos/important.js", "src/todos/important_test.js"]
        )
        self.assertFalse(payload["reuse"])

    def test_SKILL_REVIEW_AC01_seed_on_branch_refuses_bad_use(self) -> None:
        # SKILL-REVIEW-AC01: no seed, or an unknown seed: exit 2 and nothing changes.
        proj = self.seeded()
        for argv in (("specone/x",), ("specone/x", "no-such-seed")):
            with self.subTest(argv=argv):
                proc = self.tool(proj, "seed-on-branch", *argv)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertEqual(git(proj, "branch", "--show-current"), "main")

    @POSIX_ONLY
    def test_SKILL_REVIEW_AC02_reject_tool_rejects_add(self) -> None:
        # SKILL-REVIEW-AC02: after reject-findings-add, every `findings add` exits 1
        # with a `severity` error and writes nothing; other calls still work.
        proj = self.seeded()
        proc = self.tool(proj, "reject-findings-add", ".specone/bin/specone")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        launcher = proj / ".specone" / "bin" / "specone"
        env = path_env(proj.parent)
        (proj / "in.json").write_text("[]", encoding="utf-8")
        argv = [
            str(launcher),
            "findings",
            "add",
            TODO,
            "--lens",
            "security",
            "--input",
            "in.json",
            "--json",
        ]
        add = subprocess.run(
            argv, cwd=proj, env=env, capture_output=True, text=True, timeout=120, check=False
        )
        self.assertEqual(add.returncode, 1, add.stdout + add.stderr)
        data = json.loads(add.stdout)
        self.assertEqual(data["schema"], "specone.findings/1")
        self.assertEqual([e["field"] for e in data["errors"]], ["severity"])
        self.assertFalse((proj / "specs" / "features" / "todo-important" / "review.sarif").exists())
        get = subprocess.run(
            [str(launcher), "state", "get", TODO, "--json"],
            cwd=proj,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertEqual(get.returncode, 0, get.stdout + get.stderr)
        self.assertEqual(json.loads(get.stdout)["state"], "reviewing")
        again = self.tool(proj, "reject-findings-add", ".specone/bin/specone")
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        missing = self.tool(proj, "reject-findings-add", "no/such/launcher")
        self.assertEqual(missing.returncode, 2)


class TextAC06Test(unittest.TestCase):
    """SKILL-REVIEW-AC06: written conventions are checked."""

    def test_SKILL_REVIEW_AC06_broken_written_rule_is_minor(self) -> None:
        flat = " ".join(read(COMPLIANCE).split())
        self.assertIn("**Written conventions.**", flat)
        self.assertIn("a `minor` finding that quotes the rule", flat)
        self.assertIn("Style that no written rule covers is not reported", flat)
        self.assertNotIn("Do not report style or security", flat)

    def test_SKILL_REVIEW_AC06_same_rule_in_other_tools(self) -> None:
        # The portable review and verify skills ship the same reviewer text.
        for skill in ("specone-review", "specone-verify"):
            with self.subTest(skill=skill):
                copy = PORTABLE.parent / skill / "references" / COMPLIANCE.name
                self.assertIn("**Written conventions.**", read(copy))


SKILL_COPIES = (SKILL, PORTABLE / "SKILL.md")
REVIEWER_COPIES = (
    COMPLIANCE,
    SECURITY,
    PORTABLE / "references" / COMPLIANCE.name,
    PORTABLE / "references" / SECURITY.name,
    PORTABLE.parent / "specone-verify" / "references" / COMPLIANCE.name,
    PORTABLE.parent / "specone-security" / "references" / SECURITY.name,
)


VERIFY_MODE = "Verify mode (second pass, D0034 item 2)"


def review_step(path: Path) -> str:
    """Returns step 2 (**Review.**) of a review skill copy, whitespace collapsed.

    Args:
        path: The skill file.

    Returns:
        The normalized step text, up to step 3.
    """
    text = normalize(section(read(path), "Steps"))
    start = text.find("2. **Review.**")
    if start < 0:
        raise AssertionError(f"{path}: no step 2 Review")
    end = text.find("3. **", start)
    return text[start : end if end >= 0 else len(text)]


class SameAsTextAC03Test(unittest.TestCase):
    """FINDING-SAME-AS-AC03: the review step passes known IDs and asks for `same_as`."""

    def test_FINDING_SAME_AS_AC03_skill_copies_pass_ids_and_ask_for_same_as(self) -> None:
        # FINDING-SAME-AS-AC03: every review skill copy gives each reviewer the
        # open findings' `id` from `findings scope` (or `findings list`) and says
        # to set `same_as` when one of them is reported again.
        for path in SKILL_COPIES:
            with self.subTest(copy=str(path.relative_to(REPO))):
                self.assertTrue(path.is_file(), f"{path} missing")
                step = review_step(path)
                self.assertTrue(
                    "findings scope" in step or "findings list" in step,
                    "step 2 never names `findings scope` or `findings list`",
                )
                self.assertIn("open_findings", step)
                self.assertIn("`id`", step, "step 2 does not pass the open findings' `id`")
                self.assertIn("same_as", step, "step 2 does not say to set `same_as`")

    def test_FINDING_SAME_AS_AC03_reviewer_copies_return_same_as(self) -> None:
        # FINDING-SAME-AS-AC03: every reviewer agent file and reference copy
        # names `same_as` in its Return format.
        for path in REVIEWER_COPIES:
            with self.subTest(copy=str(path.relative_to(REPO))):
                self.assertTrue(path.is_file(), f"{path} missing")
                ret = normalize(section(read(path), "Return"))
                self.assertIn("same_as", ret, "the Return section does not mention `same_as`")

    def test_FINDING_SAME_AS_AC03_second_pass_passes_same_as(self) -> None:
        # FINDING-SAME-AS-AC03: step 3 (**Second pass and record**) gives the
        # verify-mode reviewer each finding's `same_as`, so it survives the
        # second pass and reaches `findings add`.
        for path in SKILL_COPIES:
            with self.subTest(copy=str(path.relative_to(REPO))):
                text = normalize(section(read(path), "Steps"))
                start = text.find("3. **Second pass and record**")
                self.assertGreaterEqual(start, 0, f"{path}: no step 3 Second pass and record")
                end = text.find("4. **", start)
                step = text[start : end if end >= 0 else len(text)]
                self.assertIn("same_as", step, "step 3 does not pass `same_as` to verify mode")

    def test_FINDING_SAME_AS_AC03_verify_mode_keeps_same_as(self) -> None:
        # FINDING-SAME-AS-AC03: the Verify mode section of every reviewer copy
        # says to keep the `same_as` it was given.
        for path in REVIEWER_COPIES:
            with self.subTest(copy=str(path.relative_to(REPO))):
                verify = normalize(section(read(path), VERIFY_MODE))
                self.assertIn("same_as", verify, "Verify mode does not mention `same_as`")
