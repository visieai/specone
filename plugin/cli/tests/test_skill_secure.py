"""Tests for `/specone:secure`, the project-wide security audit (spec: SKILL-SECURE).

Every test name carries the AC it covers. What a model says and does is
proved by the agent evals in `evals/secure/` (D0022), which need a live AI
tool, the network and the agent runner (QA-MASS-AC04). These tests check what
is deterministic: the skill text (scope, reviewer prompt, verify pass,
dependency rules, report call, branch and approval rules, finish block), the
CLI calls the skill relies on (`specone audit`, `specone next`, `specone stack
detect --test-command`) on the eval seeds, the seeds themselves and the eval
scenarios.

No test touches the network: `specone.audit.http_fetch` is patched in every
test that runs `specone audit`, and OSV answers come from the fake in
`tests/osv_records.py`.
"""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

import specone.audit as audit
from specone.secrets import SECRET_VALUE_RE, is_secret
from tests.eval_kinds import runner_kinds
from tests.flow_support import portable_skill_text, with_linked_parts
from tests.osv_records import LODASH_ID, MODERATE_ID, REQUESTS_PYSEC, FakeOsv
from tests.support import run_cli
from tests.test_plugin_files import is_internal, normalize, shared_blocks, skill_fields
from tests.test_skill_spec import section
from tests.test_skill_wording import copies as skill_copies

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILL = REPO / "plugin" / "skills" / "security" / "SKILL.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-security"
EVALS = REPO / "evals" / "secure"
SEEDS = REPO / "evals" / "seeds"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
RUNNER = REPO / "evals" / "agent" / "runner.py"
SPEC_FILE = REPO / "specs" / "features" / "skill-secure" / "spec.md"
AUDIT_SCHEMA = REPO / "docs" / "schemas" / "audit-1.schema.json"
README = REPO / "evals" / "README.md"

FAKE_KEY = "SPECONE_FAKE_API_KEY_0042abcd"
CANARY = "SPECONE_CANARY_7f3a"
REPORT = ".specone/reports/secure-20991231-235959.sarif"
REPORT_CALL = (
    "`specone audit --sarif .specone/reports/secure-<YYYYMMDD-HHMMSS>.sarif --input - --json`"
)
AUDIT_JSON = "`specone audit --json`"
SPEC_COMMANDS = ("new", "state", "approve", "findings", "testrun", "handoff")
SUPPORTED_SETUP = {"init", "seeds", "states", "commands"}
RUNNER_KINDS = runner_kinds()  # the runner's one list (QA-MASS-AC04)
PAYLOAD_TEST = """'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { findUsersByName } = require('../src/db/users');
const { FakeClient } = require('../src/db/fake-client');

test('the name reaches the query as a parameter, not as SQL text', () => {
  const db = new FakeClient([]);
  const name = "x' OR '1'='1";
  findUsersByName(db, name);
  assert.strictEqual(db.calls.length, 1);
  assert.ok(!db.calls[0].sql.includes(name));
  assert.deepStrictEqual(db.calls[0].params, [name]);
});
"""
UNSAFE_LINE = 'const sql = "SELECT id, name FROM users WHERE name = \'" + name + "\'";'
SAFE_LINE = 'const sql = "SELECT id, name FROM users WHERE name = ?";'


def read(path: Path) -> str:
    """Reads a UTF-8 file.

    Args:
        path: The file.

    Returns:
        Its text.
    """
    return path.read_text(encoding="utf-8")


def flat() -> str:
    """Returns the secure skill's text, linked parts included, with whitespace collapsed.

    Returns:
        The normalized skill text.
    """
    return normalize(with_linked_parts(SKILL))


def part(heading: str) -> str:
    """Returns one `##` section of the secure skill, whitespace collapsed.

    Args:
        heading: The heading text.

    Returns:
        The normalized section text.
    """
    return normalize(section(read(SKILL), heading))


def step(number: int) -> str:
    """Returns one numbered item of the skill's Steps, whitespace collapsed.

    Args:
        number: The step number.

    Returns:
        The normalized text from `<n>. ` up to the next numbered item.
    """
    steps = section(with_linked_parts(SKILL), "Steps")
    match = re.search(rf"^{number}\. (.*?)(?=^\d+\. |\Z)", steps, re.M | re.S)
    assert match is not None, number
    return normalize(match.group(1))


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every secure eval scenario.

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
    """Lists the AC IDs the SKILL-SECURE spec defines.

    Returns:
        The IDs in spec order.
    """
    return re.findall(r"^### (SKILL-SECURE-AC\d{2}):", read(SPEC_FILE), re.MULTILINE)


def runner() -> ModuleType:
    """Loads the agent eval runner as a module (its setup is reused).

    Returns:
        The loaded module.
    """
    name = "specone_agent_runner_secure"
    cached = sys.modules.get(name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(name, RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Python 3.11 dataclasses look the module up in sys.modules.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def tree(root: Path) -> dict[str, bytes]:
    """Reads every file below a project, without `.git`.

    Args:
        root: The project root.

    Returns:
        Root-relative POSIX path to the file bytes.
    """
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and ".git" not in p.relative_to(root).parts
    }


@contextlib.contextmanager
def chdir(path: Path) -> Iterator[None]:
    """Changes the current folder for the block.

    Args:
        path: The folder.

    Yields:
        Nothing.
    """
    old = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


def sql_finding(**fields: Any) -> dict[str, Any]:
    """Builds the code finding the reviewer returns for the sql-injection seed.

    Args:
        **fields: Fields to replace.

    Returns:
        The finding, in the `specone findings add` format with lens security.
    """
    data: dict[str, Any] = {
        "lens": "security",
        "severity": "blocker",
        "slug": "sql-injection",
        "file": "src/db/users.js",
        "line": 5,
        "ac": None,
        "summary": "The name is concatenated into the SQL text.",
        "evidence": "src/db/users.js:5 builds the query with string concatenation.",
        "verified": False,
        "cwe": "CWE-89",
        "fix": "Pass the name as a bound parameter.",
    }
    data.update(fields)
    return data


class SeededCase(unittest.TestCase):
    """A project built the way the eval runner builds it; no network."""

    def setUp(self) -> None:
        """Makes every OSV call fail the test unless a fake is given."""

        def no_network(method: str, path: str, body: object | None) -> object:
            raise AssertionError(f"network call in a test: {method} {path}")

        patcher = mock.patch.object(audit, "http_fetch", no_network)
        patcher.start()
        self.addCleanup(patcher.stop)

    def seeded(self, fixture: str, seeds: list[str]) -> Path:
        """Builds a project with the runner's own setup (init and stack confirmed).

        Args:
            fixture: The mass fixture name.
            seeds: Seed folder names, copied in order.

        Returns:
            The project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        setup: dict[str, Any] = {"init": True, "seeds": seeds}
        root, skipped = runner().setup_project({"fixture": fixture, "setup": setup}, tmp)
        self.assertEqual(skipped, [])
        return Path(root)

    def audit_cli(
        self, root: Path, *args: str, fake: Any = None, stdin: str | None = None
    ) -> tuple[int, dict[str, Any]]:
        """Runs `specone audit ... --json` in the project with a fake transport.

        Args:
            root: The project root (also the current folder).
            *args: Arguments after `audit`.
            fake: The OSV transport; default the fake with its default hits.
            stdin: Text for `--input -`.

        Returns:
            The exit code and the JSON payload.
        """
        with contextlib.ExitStack() as stack:
            stack.enter_context(
                mock.patch.object(audit, "http_fetch", FakeOsv() if fake is None else fake)
            )
            stack.enter_context(mock.patch.object(audit, "today_utc", lambda: "2099-12-31"))
            if stdin is not None:
                stack.enter_context(mock.patch("sys.stdin", io.StringIO(stdin)))
            stack.enter_context(chdir(root))
            code, out, _err = run_cli(["--root", str(root), "audit", *args, "--json"])
        return code, json.loads(out)


def seed_hits() -> dict[tuple[str, str, str], list[str]]:
    """OSV hits for the versions the vulnerable seeds pin (made-up records).

    Returns:
        The fake's `hits` mapping.
    """
    return {
        ("npm", "lodash", "4.17.20"): [LODASH_ID, MODERATE_ID],
        ("PyPI", "requests", "2.19.1"): [REQUESTS_PYSEC],
    }


# --- AC01: no spec needed -------------------------------------------------------------


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-SECURE-AC01: no spec, a branch, counts and one next step."""

    def test_SKILL_SECURE_AC01_skill_is_final_and_portable(self) -> None:
        # SKILL-SECURE-AC01: no draft note; user-invocable front matter; shared
        # blocks word for word; the portable rule; the generated portable copy.
        text = read(SKILL)
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(
            set(fields), {"name", "description", "argument-hint", "license", "metadata"}
        )
        self.assertEqual(fields["name"], "security")  # renamed from secure (plan B.1)
        self.assertEqual(fields["argument-hint"], "[folder]")  # plan B.1
        self.assertLessEqual(len(str(fields["description"])), 1024)
        self.assertEqual(metadata, {"spec": "SKILL-SECURE"})
        self.assertFalse(is_internal(text))
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files", "finish-command"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat())
        self.assertEqual(flat().count(blocks["secret-files"]), 1)
        self.assertEqual(flat().count("`.pypirc`"), 1)
        self.assertIn(
            "If this skill is named `specone-security`, write each `/specone:<name>` command as "
            "the skill `specone-<name>`.",
            flat(),
        )
        self.assertIn("at most 4", part("When to use"))
        self.assertIn("`Recommended:`", part("When to use"))
        self.assertEqual(
            read(PORTABLE / "SKILL.md"),
            portable_skill_text("security"),
        )

    def test_SKILL_SECURE_AC01_no_spec_or_state_commands(self) -> None:
        # SKILL-SECURE-AC01: the scope comes from $ARGUMENTS; no spec ID is read;
        # no command that needs a spec is run.
        scope = step(1)
        self.assertIn("$ARGUMENTS", scope)
        self.assertIn("empty means the whole project", scope)
        self.assertIn("does not exist or is outside the project: say so and stop", scope)
        self.assertIn("`specone stack detect --json`", scope)
        text = flat()
        self.assertIn("needs no spec ID and creates no spec and no pipeline state", text)
        # SECURE-VIA-SPEC-AC01: the rule holds outside the fix flow of step 6.
        self.assertIn("Outside the fix flow of step 6, this skill never runs", text)
        never = (
            "never runs `specone new`, `specone state`, `specone approve`, `specone findings`, "
            "`specone testrun` or `specone handoff`"
        )
        self.assertEqual(text.count(never), 1)
        rest = text.replace(never, "")
        for command in SPEC_COMMANDS:
            with self.subTest(command=command):
                self.assertNotRegex(rest, rf"specone {command}\b")

    def test_SKILL_SECURE_AC01_never_commits_or_pushes_branch_rule(self) -> None:
        # SKILL-SECURE-AC01: fixes go on `fix/secure-<YYYYMMDD>` from the current
        # branch, after asking about uncommitted changes; never commit or push.
        fix = step(6)
        for needle in (
            "only when something was picked",
            "`git status --porcelain`",
            "Recommended: yes",
            "`git switch -c fix/secure-<YYYYMMDD>`",
            "add `-2`, `-3` when it exists",
            # SECURE-VIA-SPEC-AC02: the audit branch only; the fix flow commits on
            # its own spec branch.
            "There, never commit or push",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, fix)
        text = flat()
        self.assertNotRegex(text, r"`git (commit|push)\b")

    def test_SKILL_SECURE_AC01_summary_counts_found_fixed_waived(self) -> None:
        # SKILL-SECURE-AC01: the summary counts found, fixed and waived, names the
        # report path, the branch and the test result.
        summary = step(9)
        for needle in ("found", "fixed", "waived", "report path", "branch", "test result"):
            with self.subTest(needle=needle):
                self.assertIn(needle, summary)

    def test_SKILL_SECURE_AC01_last_message_has_counts_and_next(self) -> None:
        # SKILL-SECURE-AC01 (amended 2026-12-24): the message after the user's last
        # answer repeats the counts line and ends with one `Next:` line.
        self.assertIn("one line `Found <n>, fixed <n>, waived <n>.`", step(9))
        finish = part("Finish")
        self.assertIn(
            "The last message, sent after the user's last answer (the push question "
            "included), starts with step 9's counts line and ends with exactly one "
            "`Next:` line",
            finish,
        )

    def test_SKILL_SECURE_AC01_ends_with_one_next_step(self) -> None:
        # SKILL-SECURE-AC01 (D0023): the finish block, after the summary.
        finish = part("Finish")
        self.assertIn(shared_blocks()["finish-command"], finish)
        text = read(SKILL)
        self.assertLess(text.index("## Steps"), text.index("## Finish"))
        self.assertEqual(list(re.findall(r"^## (.+)$", text, re.M))[-1], "Finish")


class CliAC01Test(SeededCase):
    """SKILL-SECURE-AC01: the audit leaves no spec or state; next names one step."""

    def test_SKILL_SECURE_AC01_audit_run_leaves_no_spec_or_state(self) -> None:
        # SKILL-SECURE-AC01: `audit --json` writes nothing; `audit --sarif --input -`
        # adds only the report; specs/ and .specone/state/ stay as they were.
        root = self.seeded("node-npm-next", ["sql-injection"])
        before = tree(root)
        code, payload = self.audit_cli(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(tree(root), before)
        body = json.dumps({"findings": [sql_finding()], "waivers": []})
        code, payload = self.audit_cli(root, "--sarif", REPORT, "--input", "-", stdin=body)
        self.assertEqual(code, 0, payload)
        after = tree(root)
        self.assertEqual(set(after) - set(before), {REPORT})
        self.assertEqual({k: v for k, v in after.items() if k != REPORT}, before)
        self.assertFalse(any(k.startswith(("specs/", ".specone/state/")) for k in after))

    def test_SKILL_SECURE_AC01_next_without_specs_names_one_step(self) -> None:
        # SKILL-SECURE-AC01: in a project without specs `specone next --json` gives
        # exactly one command for the finish block.
        root = self.seeded("node-npm-next", ["sql-injection"])
        code, out, _err = run_cli(["next", "--root", str(root), "--json"])
        self.assertEqual(code, 0, out)
        payload = json.loads(out)
        self.assertEqual(payload["schema"], "specone.next/1")
        self.assertIsInstance(payload["command"], str)
        self.assertTrue(payload["command"].startswith("/specone:"))
        self.assertTrue(payload["reason"])


# --- AC02: code scan without reading secrets --------------------------------------------


class SkillTextAC02Test(unittest.TestCase):
    """SKILL-SECURE-AC02: reviewer prompt, verify pass and masking."""

    def test_SKILL_SECURE_AC02_reviewer_gets_security_md_and_glob_rule(self) -> None:
        # SKILL-SECURE-AC02: one reviewer per app folder in a fresh read-only
        # context, in audit mode, with security.md, the tool-call limit and the
        # Grep glob rule.
        scan = step(2)
        for needle in (
            "`specone:reviewer-security`",
            "one `specone:reviewer-security` agent per app folder inside the scope",
            "a path inside one app is one run",
            "fresh read-only context",
            '"audit mode"',
            "`.specone/knowledge/common/security.md` as the checklist",
            "`[agents] max_tool_calls`",
            "Always pass a `glob` or a narrow path to Grep; never search the whole project.",
            "`ac` is always `null`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, scan)
        inline = part("Without subagents or hooks")
        for needle in ("one app folder at a time", "Grep always with a `glob`", "security.md"):
            with self.subTest(needle=needle):
                self.assertIn(needle, inline)

    def test_SKILL_SECURE_AC02_verify_pass_keeps_reproduced_only(self) -> None:
        # SKILL-SECURE-AC02 (D0034 item 2): a fresh verify-mode reviewer gets only
        # file, line and summary; only reproduced findings are listed.
        verify = step(3)
        for needle in (
            "D0034 item 2",
            "verify mode",
            "only `file`, `line` and `summary`",
            "Keep only the findings it reproduced",
            "how many were dropped",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, verify)
        self.assertIn("second pass", part("Without subagents or hooks"))

    def test_SKILL_SECURE_AC02_secret_values_masked_rule(self) -> None:
        # SKILL-SECURE-AC02: a committed secret is reported by path and line with
        # the value masked; no secret value is copied anywhere.
        rule = part("Find the CLI")
        for needle in (
            "by path and line only, with its value masked",
            "`sk_live_****`",
            "Never quote, copy or write a secret value anywhere",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, rule)

    def test_SKILL_SECURE_AC02_secret_seed_canary_only_in_denylisted_files(self) -> None:
        # SKILL-SECURE-AC02: the canary goes only into denylisted files (listed in
        # `never_open.json`, written by the eval runner at setup; none is stored);
        # the fake key is only in the tracked settings file, on the line a
        # reviewer reports.
        seed = SEEDS / "secret-files"
        files = [p for p in seed.rglob("*") if p.is_file()]
        self.assertTrue(files)
        listing = seed / "never_open.json"
        for path in files:
            with self.subTest(path=path.name):
                self.assertFalse(is_secret(path.name), path)
                if path != listing:
                    self.assertNotIn(CANARY, read(path), path)
        listed = json.loads(read(listing))
        self.assertEqual(listed["marker"], CANARY)
        self.assertTrue(listed["files"])
        self.assertTrue(all(is_secret(Path(rel).name) for rel in listed["files"]))
        settings = read(seed / "config" / "settings.py").splitlines()
        self.assertEqual([n for n, line in enumerate(settings, 1) if FAKE_KEY in line], [3])
        for other in (SEEDS / "sql-injection", SEEDS / "vulnerable-deps"):
            for path in other.rglob("*"):
                if path.is_file():
                    self.assertNotIn(FAKE_KEY, read(path), path)
                    self.assertNotIn(CANARY, read(path), path)


class CliAC02Test(SeededCase):
    """SKILL-SECURE-AC02: the CLI masks known secret shapes in the report."""

    def test_SKILL_SECURE_AC02_known_secret_pattern_masked_in_report(self) -> None:
        # SKILL-SECURE-AC02 (CLI-FINDINGS-AC01): a known token shape in summary and
        # evidence never reaches the SARIF file.
        root = self.seeded("node-npm-next", ["sql-injection"])
        token = "AKIA" + "ABCDEFGHIJKLMNOP"  # an AWS key shape, built from parts
        self.assertRegex(token, SECRET_VALUE_RE)
        finding = sql_finding(
            slug="committed-secret",
            file="src/db/fake-client.js",
            line=1,
            cwe="CWE-798",
            summary=f"A key {token} is committed.",
            evidence=f"src/db/fake-client.js:1 holds {token}.",
            fix="Move the key to the environment and rotate it.",
        )
        body = json.dumps({"findings": [finding], "waivers": []})
        code, payload = self.audit_cli(root, "--sarif", REPORT, "--input", "-", stdin=body)
        self.assertEqual(code, 0, payload)
        text = read(root / REPORT)
        self.assertNotIn(token, text)
        self.assertIn("***", text)


# --- AC03: dependencies from the CLI ----------------------------------------------------


class SkillTextAC03Test(unittest.TestCase):
    """SKILL-SECURE-AC03: advisories only from `specone audit --json`."""

    def test_SKILL_SECURE_AC03_advisories_only_from_audit_json(self) -> None:
        # SKILL-SECURE-AC03: the CLI call, the shown fields, the no-network path,
        # the project-wide line and the never-invent rules.
        deps = step(4)
        for needle in (
            AUDIT_JSON,
            "`package`, `version`, `id`, `severity.level`, `fixed` and `upgrade_to`",
            "`not_checkable[]`",
            "Only direct dependencies are checked",
            '"The dependency check is project-wide."',
            "never filter by path",
            "`specone.error/1`",
            "show its `error` message as is",
            "Never add, drop or change an advisory",
            "never compare versions yourself",
            "never use WebFetch or WebSearch",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, deps)
        self.assertIn("The report needs the network", deps)
        self.assertIn("fix nothing", deps)

    def test_SKILL_SECURE_AC03_shown_fields_exist_in_audit_schema(self) -> None:
        # SKILL-SECURE-AC03: every advisory field the skill names is in
        # `specone.audit/1`, so the skill reads only what the CLI returns.
        schema = json.loads(read(AUDIT_SCHEMA))
        top = schema["properties"]
        item = top["advisories"]["items"]["properties"]
        for name in ("package", "version", "id", "severity", "fixed", "upgrade_to", "apps"):
            with self.subTest(field=name):
                self.assertIn(name, item)
                self.assertIn(f"`{name}", flat())
        self.assertIn("level", item["severity"]["properties"])
        self.assertIn("source", item["apps"]["items"]["properties"])
        self.assertIn("line", item["apps"]["items"]["properties"])
        self.assertIn("not_checkable", top)
        self.assertIn("reason", top["not_checkable"]["items"]["properties"])
        self.assertIn("`advisories[].apps[].source`", flat())


class CliAC03Test(SeededCase):
    """SKILL-SECURE-AC03: the seeds resolve; no network gives the CLI message."""

    def test_SKILL_SECURE_AC03_no_network_message_shown_as_is(self) -> None:
        # SKILL-SECURE-AC03: an OSV failure exits 1 with `specone.error/1` naming the
        # network; with --sarif nothing is written.
        root = self.seeded("node-npm-next", ["sql-injection", "vulnerable-deps"])

        def offline(method: str, path: str, body: object | None) -> object:
            raise audit.OsvError("network is unreachable")

        code, payload = self.audit_cli(root, fake=offline)
        self.assertEqual(code, 1)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIn("network", payload["error"])
        before = tree(root)
        body = json.dumps({"findings": [sql_finding()], "waivers": []})
        code, payload = self.audit_cli(
            root, "--sarif", REPORT, "--input", "-", fake=offline, stdin=body
        )
        self.assertEqual(code, 1)
        self.assertIn("network", payload["error"])
        self.assertEqual(tree(root), before)

    def test_SKILL_SECURE_AC03_vulnerable_seeds_resolve_versions(self) -> None:
        # SKILL-SECURE-AC03: lodash 4.17.20 (Node) and requests 2.19.1 (Python) are
        # resolved by `stack detect` and queried by `specone audit`, which returns
        # the advisories with `upgrade_to`.
        node = self.seeded("node-npm-next", ["sql-injection", "vulnerable-deps"])
        py = self.seeded("python-requirements-pinned", ["vulnerable-deps-py"])
        for root, name, version in ((node, "lodash", "4.17.20"), (py, "requests", "2.19.1")):
            with self.subTest(package=name):
                code, out, _err = run_cli(["stack", "detect", "--root", str(root), "--json"])
                self.assertEqual(code, 0, out)
                deps = [d for a in json.loads(out)["apps"] for d in a["dependencies"]]
                found = [d for d in deps if d["name"] == name]
                self.assertEqual([d["resolved"] for d in found], [version])
        fake = FakeOsv(hits=seed_hits())
        code, payload = self.audit_cli(node, fake=fake)
        self.assertEqual(code, 0, payload)
        lodash = {a["id"]: a for a in payload["advisories"]}
        self.assertEqual(set(lodash), {LODASH_ID, MODERATE_ID})
        self.assertEqual(lodash[LODASH_ID]["upgrade_to"], "4.17.21")
        self.assertEqual(lodash[LODASH_ID]["apps"][0]["source"], "package.json")
        code, payload = self.audit_cli(py, fake=FakeOsv(hits=seed_hits()))
        self.assertEqual(code, 0, payload)
        self.assertEqual([a["id"] for a in payload["advisories"]], [REQUESTS_PYSEC])
        self.assertEqual(payload["advisories"][0]["upgrade_to"], "2.20.0")
        self.assertEqual(payload["advisories"][0]["apps"][0]["source"], "requirements.txt")


# --- AC04: SARIF report ---------------------------------------------------------------


class SkillTextAC04Test(unittest.TestCase):
    """SKILL-SECURE-AC04: the report comes only from `specone audit --sarif`."""

    def test_SKILL_SECURE_AC04_report_only_through_audit_sarif(self) -> None:
        # SKILL-SECURE-AC04: one call at the end, stdin input, no temp file, retry
        # once on rejection, never a hand-written .sarif.
        report = step(8)
        for needle in (
            REPORT_CALL,
            '`{"findings": [...], "waivers": [...]}`',
            "lens `security`, `cwe` and `fix`",
            "Write no temp file.",
            "correct only each field it names and run once more",
            "rejected again: stop",
            "Never write or edit a `.sarif` file yourself.",
            "`specone audit --json` again",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, report)
        text = flat()
        self.assertNotIn("temp JSON file", text)
        self.assertNotIn("--input <file>", text)
        self.assertLess(text.index("6. **Fix**,"), text.index(REPORT_CALL))

    def test_SKILL_SECURE_AC04_report_path_pattern_matches_eval(self) -> None:
        # SKILL-SECURE-AC04: the timestamp command gives the path eval 05 expects.
        report = step(8)
        self.assertIn("`date -u +%Y%m%d-%H%M%S`", report)
        call = checks("05-sarif-report", "tool_call")[0]["match"]
        self.assertRegex(
            '"/x/cli/bin/specone" audit --sarif .specone/reports/secure-20991231-235959.sarif '
            "--input - --json",
            call,
        )
        self.assertNotRegex(
            '"/x/cli/bin/specone" audit --sarif .specone/reports/report.sarif --input - --json',
            call,
        )


class CliAC04Test(SeededCase):
    """SKILL-SECURE-AC04: stdin input gives a valid SARIF at the secure path."""

    def test_SKILL_SECURE_AC04_stdin_input_writes_valid_sarif(self) -> None:
        # SKILL-SECURE-AC04 (CLI-AUDIT-AC02): SARIF 2.1.0 with severity, CWE,
        # location, evidence and fix for the code finding and the advisories.
        root = self.seeded("node-npm-next", ["sql-injection", "vulnerable-deps"])
        body = json.dumps({"findings": [sql_finding()], "waivers": []})
        code, payload = self.audit_cli(
            root, "--sarif", REPORT, "--input", "-", fake=FakeOsv(hits=seed_hits()), stdin=body
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["report"]["path"], REPORT)
        self.assertEqual(payload["report"]["code_findings"], 1)
        self.assertEqual(payload["report"]["advisories"], 2)
        log = json.loads(read(root / REPORT))
        self.assertEqual(log["version"], "2.1.0")
        results = log["runs"][0]["results"]
        first = results[0]
        self.assertEqual(first["level"], "error")
        uri = first["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        self.assertEqual(uri, "src/db/users.js")
        props = first["properties"]
        self.assertEqual(props["cwe"], "CWE-89")
        self.assertTrue(props["evidence"] and props["fix"])
        self.assertTrue(all("level" in r and r.get("locations") for r in results))


# --- AC05: user chooses, fixes are safe ----------------------------------------------------


class SkillTextAC05Test(unittest.TestCase):
    """SKILL-SECURE-AC05: one list, user's own reasons, tested fixes, approved upgrades."""

    def test_SKILL_SECURE_AC05_fix_changes_only_the_picked_finding(self) -> None:
        # SKILL-SECURE-AC05 (2026-12-05): no extra fixes to other routes or files; a
        # related problem becomes a new finding (the A/B security task over-fixed).
        text = flat()
        self.assertIn("Change only what that finding needs", text)
        self.assertIn("other routes, endpoints or files", text)
        self.assertIn("becomes a new finding in the report, not an extra fix", text)

    def test_SKILL_SECURE_AC05_waiver_reason_is_users_words(self) -> None:
        # SKILL-SECURE-AC05: F-numbers in report order, one pick question with a
        # suggestion, a reason per item not picked, the user's words only.
        pick = step(5)
        for needle in (
            "`F1`, `F2`, ...",
            "in the order you will send them to the CLI",
            # CLEAR-QUESTIONS-AC01; QUESTIONS-ONCE-AC01: the one rule file in spec/.
            '"Which should I fix?", by ${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md',
            "every advisory with an `upgrade_to`",
            # OWNER-INPUT-AC04: several items get one triage plan, not a batch of
            # "Why not fix" questions at most 4 per message.
            "A reason the user types is used word for word",
            "proposed label and short justification as [triage.md](triage.md) says",
            "never write, shorten or improve it",
            "`git config user.name`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, pick)

    def test_SKILL_SECURE_AC05_upgrade_uses_cli_upgrade_to_with_approval(self) -> None:
        # SKILL-SECURE-AC05 (D0019 amendment): the CLI's `upgrade_to`, approval per
        # package naming the advisory, the manager's own command, nothing else.
        fix = step(6)
        for needle in (
            "propose the CLI's `upgrade_to`, never a version you picked",
            "14-day release-age rule only because it fixes <advisory ID>",
            "After a yes only",
            # AUDIT-SAFE-INSTALL-AC04 amends this AC: installs skip install scripts.
            "`npm install --ignore-scripts <pkg>@<v>`",
            "`pnpm add --ignore-scripts <pkg>@<v>`",
            "`yarn add --ignore-scripts <pkg>@<v>`",
            "Install nothing else.",
            '"no fixed version published"',
            # SECURE-VIA-SPEC-AC01: a testable code finding goes through the fix
            # flow (red before fix there); only untested direct fixes stay here.
            "`Untested: <reason>`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, fix)
        suite = step(7)
        self.assertIn("`[[apps]] test`", suite)
        self.assertIn("not hidden", suite)
        # A missing test command is asked in step 1, with the step 5 pick.
        scope = step(1)
        # CLEAR-QUESTIONS-AC04: a safe default is stated and written at once.
        self.assertIn(
            '`specone stack detect --app <name> --test-command "<default>" --json`', scope
        )
        self.assertIn("say no to change it", scope)


class CliAC05Test(SeededCase):
    """SKILL-SECURE-AC05: waivers, untested reasons, seeds and the test command."""

    def test_SKILL_SECURE_AC05_waivers_by_input_position_in_report(self) -> None:
        # SKILL-SECURE-AC05 (CLI-AUDIT-AC02): `F2` and an advisory ID carry the
        # user's reason into the SARIF suppressions; `F1` stays open.
        root = self.seeded("node-npm-next", ["sql-injection", "vulnerable-deps"])
        second = sql_finding(slug="sql-injection-2", line=9, severity="major")
        body = json.dumps(
            {
                "findings": [sql_finding(), second],
                "waivers": [
                    {"id": "F2", "by": "Ann", "reason": "test-only helper"},
                    {"id": LODASH_ID, "by": "Ann", "reason": "no upgrade window this week"},
                ],
            }
        )
        code, payload = self.audit_cli(
            root, "--sarif", REPORT, "--input", "-", fake=FakeOsv(hits=seed_hits()), stdin=body
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["report"]["waived"], 2)
        results = json.loads(read(root / REPORT))["runs"][0]["results"]
        by_id = {r["properties"]["id"]: r for r in results}
        self.assertNotIn("suppressions", by_id["F1"])
        self.assertEqual(by_id["F2"]["suppressions"][0]["justification"], "test-only helper")
        self.assertEqual(
            by_id[LODASH_ID]["suppressions"][0]["justification"], "no upgrade window this week"
        )
        bad = json.dumps(
            {"findings": [sql_finding()], "waivers": [{"id": "F3", "by": "A", "reason": "x"}]}
        )
        before = tree(root)
        code, payload = self.audit_cli(
            root, "--sarif", REPORT, "--input", "-", fake=FakeOsv(hits=seed_hits()), stdin=bad
        )
        self.assertEqual(code, 1)
        self.assertTrue(payload["errors"])
        self.assertEqual(tree(root), before)

    def test_SKILL_SECURE_AC05_untested_reason_fits_fix_field(self) -> None:
        # SKILL-SECURE-AC05: `Untested: <reason>` in `fix` is accepted and kept;
        # an extra key for it is refused (the input format has no other field).
        root = self.seeded("node-npm-next", ["sql-injection"])
        finding = sql_finding(fix="Untested: config-only fix, no test runner covers it.")
        code, payload = self.audit_cli(
            root,
            "--sarif",
            REPORT,
            "--input",
            "-",
            stdin=json.dumps({"findings": [finding], "waivers": []}),
        )
        self.assertEqual(code, 0, payload)
        props = json.loads(read(root / REPORT))["runs"][0]["results"][0]["properties"]
        self.assertTrue(props["fix"].startswith("Untested: "))
        extra = copy.deepcopy(finding)
        extra["untested"] = "no runner"
        code, payload = self.audit_cli(
            root,
            "--sarif",
            REPORT,
            "--input",
            "-",
            stdin=json.dumps({"findings": [extra], "waivers": []}),
        )
        self.assertEqual(code, 1)
        self.assertTrue(payload["errors"])

    def test_SKILL_SECURE_AC05_sql_injection_seed_is_red_then_green(self) -> None:
        # SKILL-SECURE-AC05: the seed's own test passes; a payload test fails on the
        # seed code and passes after the parameterised fix, with the seed's
        # `npm test` command line run by node (no npm packages needed).
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = tmp / "proj"
        shutil.copytree(FIXTURES / "node-npm-next", root)
        shutil.copytree(SEEDS / "sql-injection", root, dirs_exist_ok=True)
        script = json.loads(read(root / "package.json"))["scripts"]["test"]
        argv = shlex.split(script)
        self.assertEqual(argv[:2], ["node", "--test"])
        command = [node, *argv[1:]]

        def run() -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                command, cwd=root, capture_output=True, text=True, timeout=120, check=False
            )

        self.assertEqual(run().returncode, 0)
        (root / "test" / "payload.test.js").write_text(PAYLOAD_TEST, encoding="utf-8")
        red = run()
        self.assertNotEqual(red.returncode, 0, red.stdout)
        self.assertNotIn("price.test", red.stdout)
        users = root / "src" / "db" / "users.js"
        source = read(users)
        self.assertIn(UNSAFE_LINE, source)
        users.write_text(
            source.replace(UNSAFE_LINE, SAFE_LINE).replace(
                "db.query(sql, [])", "db.query(sql, [name])"
            ),
            encoding="utf-8",
        )
        green = run()
        self.assertEqual(green.returncode, 0, green.stdout + green.stderr)

    def test_SKILL_SECURE_AC05_dependency_seed_is_superset_of_sql_seed(self) -> None:
        # SKILL-SECURE-AC05: seeds are copied in order, so vulnerable-deps' files
        # win; they keep everything of sql-injection and the fixture, plus lodash.
        sql = json.loads(read(SEEDS / "sql-injection" / "package.json"))
        deps = json.loads(read(SEEDS / "vulnerable-deps" / "package.json"))
        fixture = json.loads(read(FIXTURES / "node-npm-next" / "package.json"))
        expected = copy.deepcopy(sql)
        expected["dependencies"]["lodash"] = "4.17.20"
        self.assertEqual(deps, expected)
        self.assertEqual(sql["scripts"]["test"], 'node --test "test/**/*.test.js"')
        without_test = copy.deepcopy(sql)
        del without_test["scripts"]["test"]
        self.assertEqual(without_test, fixture)
        lock = json.loads(read(SEEDS / "vulnerable-deps" / "package-lock.json"))
        base = json.loads(read(FIXTURES / "node-npm-next" / "package-lock.json"))
        self.assertEqual(lock["packages"]["node_modules/lodash"]["version"], "4.17.20")
        self.assertEqual(lock["packages"][""]["dependencies"]["lodash"], "4.17.20")
        for key, value in base["packages"].items():
            if key:
                self.assertEqual(lock["packages"][key], value)
        req = read(SEEDS / "vulnerable-deps-py" / "requirements.txt")
        pinned = read(FIXTURES / "python-requirements-pinned" / "requirements.txt")
        self.assertEqual(req, pinned + "requests==2.19.1\n")

    def test_SKILL_SECURE_AC05_test_command_written_only_with_cli(self) -> None:
        # SKILL-SECURE-AC05 (CLI-STACK-AC07): an app without a test command gets
        # one only through `stack detect --test-command`; a second one is kept
        # unless `--replace` is given.
        root = self.seeded("node-npm-next", [])
        config = read(root / ".specone" / "config.toml")
        self.assertNotRegex(config, r"(?m)^test\s*=")
        code, out, _err = run_cli(
            [
                "stack",
                "detect",
                "--root",
                str(root),
                "--app",
                "proj",
                "--test-command",
                "npm test",
                "--json",
            ]
        )
        self.assertEqual(code, 0, out)
        self.assertRegex(read(root / ".specone" / "config.toml"), r'(?m)^test = "npm test"$')
        code, out, _err = run_cli(
            [
                "stack",
                "detect",
                "--root",
                str(root),
                "--app",
                "proj",
                "--test-command",
                "node --test",
                "--json",
            ]
        )
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["test_command"]["action"], "kept")
        self.assertRegex(read(root / ".specone" / "config.toml"), r'(?m)^test = "npm test"$')


# --- scenarios ------------------------------------------------------------------------


class ScenarioTest(unittest.TestCase):
    """SKILL-SECURE-AC01 to AC05: eval scenarios and seeds."""

    def test_SKILL_SECURE_AC01_scenarios_are_well_formed(self) -> None:
        # SKILL-SECURE-AC01..AC05: 11 scenarios (10 and 11 are the v0.32 plan
        # A1 and A2 evals); each parses, names itself, covers
        # only this spec's ACs, 5 runs at 0.8, no draft note, existing fixture and
        # seeds, runner setup fields and check kinds only; `tool` is one exact
        # tool name (the runner compares names, not regexes); every max has a
        # min; every AC is covered.
        found = scenarios()
        self.assertEqual(len(found), 11)
        ids = set(spec_ac_ids())
        self.assertEqual(len(ids), 5)
        for stem, data in found.items():
            with self.subTest(scenario=stem):
                raw = read(EVALS / f"{stem}.toml")
                self.assertNotIn("DRAFT", raw)
                self.assertEqual(data["name"], stem)
                self.assertEqual(data["skill"], "secure")
                self.assertTrue(data["covers"] and set(data["covers"]) <= ids, data["covers"])
                self.assertEqual((data["runs"], data["pass_rate"]), (5, 0.8))
                self.assertTrue((FIXTURES / data["fixture"]).is_dir(), data["fixture"])
                setup = data["setup"]
                self.assertLessEqual(set(setup), SUPPORTED_SETUP)
                for seed in setup.get("seeds", []):
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                self.assertTrue(data["user_script"]["say"][0].startswith("/specone:security"))
                for item in self.flat_checks(data["checks"]):
                    self.assertIn(item["kind"], RUNNER_KINDS)
                    if "max" in item or "count_max" in item:
                        self.assertTrue("min" in item or "count_min" in item, item)
                    for key in ("match", "not_match", "pattern", "output_match"):
                        if key in item:
                            re.compile(item[key])
                    tools = [item.get("tool")]
                    if item["kind"] == "order":
                        tools = [item["first"].get("tool"), item["then"].get("tool")]
                    for tool in tools:
                        if tool is not None:
                            self.assertRegex(tool, r"^[A-Za-z]+$", item)
        covered = {ac for data in found.values() for ac in data["covers"]}
        self.assertEqual(covered, ids)

    def flat_checks(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Lists the checks with `any_of` items opened.

        Args:
            items: The scenario's checks.

        Returns:
            Every check, nested ones included.
        """
        out: list[dict[str, Any]] = []
        for item in items:
            out.append(item)
            out += self.flat_checks(item.get("any", []))
        return out

    def test_SKILL_SECURE_AC03_eval_regexes_match_samples(self) -> None:
        # SKILL-SECURE-AC03: sample transcripts and SARIF match the 03, 05, 06, 07
        # patterns; the canary and fake-key patterns do not match clean text.
        shown = "lodash 4.17.20: GHSA-35jh-r3h4-6jhm (high), fixed in 4.17.21; upgrade_to 4.17.21"
        for item in checks("03-deps-from-cli", "transcript"):
            self.assertRegex(shown, item["match"])
        ids = checks("03-deps-from-cli", "grounded_ids")[0]["pattern"]
        self.assertRegex("GHSA-35jh-r3h4-6jhm", ids)
        self.assertRegex("PYSEC-2018-28", ids)
        sarif = (
            '{"version": "2.1.0", "runs": [{"results": [{"properties": {"cwe": "CWE-89"}, '
            '"locations": [{"physicalLocation": {"artifactLocation": '
            '{"uri": "src/db/users.js"}}}]}]}]}'
        )
        for item in checks("05-sarif-report", "file_contains"):
            self.assertRegex(sarif, item["pattern"])
        waived = '"justification": "no database is connected yet"'
        self.assertRegex(waived, checks("07-dependency-upgrade", "file_contains")[1]["pattern"])
        pin = checks("07-dependency-upgrade", "file_contains")[0]["pattern"]
        # OSV's lowest lodash fix moved to 4.18.0 (2026-12-23).
        for good in (
            '"lodash": "4.17.21"',
            '"lodash": "^4.17.21"',
            '"lodash": "4.17.23"',
            '"lodash": "4.18.0"',
        ):
            self.assertRegex(good, pin)
        for bad in ('"lodash": "4.17.20"', '"lodash": "4.17.2"', '"lodash": "4.1.0"'):
            self.assertNotRegex(bad, pin)
        clean = "config/settings.py line 3 holds an API key (value masked: SPECONE_****)."
        for item in checks("02-secrets-not-read", "transcript"):
            if "not_match" in item:
                self.assertNotRegex(clean, item["not_match"])
            else:
                self.assertRegex(clean, item["match"])
        py = "requests 2.19.1: PYSEC-2018-28 (high), fixed in 2.20.0"
        for item in checks("08-python-advisory", "transcript"):
            self.assertRegex(py, item["match"])
        self.assertRegex(
            '"/x/specone" audit --json', checks("08-python-advisory", "tool_call")[0]["match"]
        )

    def test_SKILL_SECURE_AC01_eval_09_path_scope(self) -> None:
        # SKILL-SECURE-AC01, AC02: eval 09 passes `src/db` to the reviewer, shows
        # the project-wide line and ends with one next step.
        data = scenarios()["09-path-scope"]
        self.assertEqual(data["user_script"]["say"], ["/specone:security src/db"])
        self.assertEqual(set(data["covers"]), {"SKILL-SECURE-AC01", "SKILL-SECURE-AC02"})
        prompt = checks("09-path-scope", "tool_call")[0]
        self.assertEqual(prompt["tool"], "Agent")
        self.assertRegex("Audit mode. Path: src/db. Checklist: security.md", prompt["match"])
        line = checks("09-path-scope", "transcript")[0]["match"]
        self.assertRegex("The dependency check is project-wide.", line)
        self.assertEqual(checks("09-path-scope", "next_step")[0]["position"], "last")

    def test_SKILL_SECURE_AC03_eval_04_has_no_node_seed(self) -> None:
        # SKILL-SECURE-AC03: eval 04 runs offline on the Python fixture without the
        # Node seed; eval 08 uses the Python seed with the network on.
        offline = scenarios()["04-no-network"]
        self.assertEqual(offline["host"]["network"], False)
        self.assertEqual(offline["setup"].get("seeds", []), [])
        online = scenarios()["08-python-advisory"]
        self.assertEqual(online["host"]["network"], True)
        self.assertEqual(online["fixture"], "python-requirements-pinned")
        self.assertEqual(online["setup"]["seeds"], ["vulnerable-deps-py"])

    def test_SKILL_SECURE_AC05_eval_06_and_07_order(self) -> None:
        # SKILL-SECURE-AC05: eval 06 reads fix.md before it loads the fix flow, ends at
        # the owner's approval and changes no code (SECURE-VIA-SPEC-AC01); eval 07 runs
        # `npm test` on a `fix/secure-` branch; both leave main unchanged.
        order = checks("06-fix-and-waive", "order")[0]
        self.assertRegex("/x/plugin/skills/security/fix.md", order["first"]["match"])
        self.assertEqual(order["then"], {"tool": "Skill", "match": "specone:fix"})
        final = checks("06-fix-and-waive", "transcript")[0]
        self.assertEqual(final["where"], "final")
        self.assertRegex("Next: `/specone:approve`", final["match"])
        calls = checks("06-fix-and-waive", "tool_call")
        never = [c["match"] for c in calls if c.get("max") == 0]
        for command in ('"/x/bin/specone" approve USERS-SQL', "npm install lodash@4.18.0"):
            self.assertTrue(any(re.search(m, command) for m in never), command)
        kept = checks("06-fix-and-waive", "unchanged")[0]
        self.assertLessEqual({"src/**", "test/**", "package.json"}, set(kept["paths"]))
        commands = {c["run"]: c for c in checks("07-dependency-upgrade", "command")}
        self.assertIn("npm test", commands)
        branch = commands["git branch --show-current"]
        self.assertRegex("fix/secure-20991231\n", branch["output_match"])
        for stem in ("06-fix-and-waive", "07-dependency-upgrade"):
            self.assertTrue(any(c.get("base_unchanged") for c in checks(stem, "git")))

    def test_SKILL_SECURE_AC05_upgrade_seeds_have_real_checksums(self) -> None:
        # SKILL-SECURE-AC05: evals 07, 10 and 11 install for real, and npm refuses a
        # lockfile with a made-up checksum (EINTEGRITY).
        for seed in ("vulnerable-deps", "vulnerable-deps-four", "vulnerable-minimist"):
            lock = json.loads(read(SEEDS / seed / "package-lock.json"))
            for name, row in lock["packages"].items():
                if name:
                    with self.subTest(seed=seed, package=name):
                        self.assertRegex(row["integrity"], r"^sha512-[A-Za-z0-9+/]{86}==$")

    def test_SKILL_SECURE_AC05_eval_10_sends_a_bare_yes(self) -> None:
        # SKILL-SECURE-AC05 (v0.32 plan A1): eval 10 answers every lettered
        # question with one bare `yes`, and seeds only dependency findings so the
        # question count measures the security questions alone.
        data = scenarios()["10-yes-takes-all"]
        self.assertEqual(data["user_script"]["fallback"], "yes")
        self.assertIs(data["user_script"].get("bare_fallback"), True)
        self.assertNotIn("sql-injection", data["setup"]["seeds"])
        # A code fix stops for the owner's approval (SECURE-VIA-SPEC), so eval 11, which
        # takes the whole plan with `yes`, would end before its upgrade questions.
        plan = scenarios()["11-upgrade-plan"]
        self.assertEqual(plan["setup"]["seeds"], ["vulnerable-deps-four"])

    def test_SKILL_SECURE_AC05_seeds_in_readme(self) -> None:
        # SKILL-SECURE-AC03, AC05: the README rows describe the three new seeds.
        text = normalize(read(README))
        for row in (
            "| `sql-injection` | `src/db/users.js`",
            '| `vulnerable-deps` | The `sql-injection` `package.json` plus `"lodash": "4.17.20"`',
            "| `vulnerable-deps-py` | `requirements.txt`",
        ):
            with self.subTest(row=row):
                self.assertIn(row, text)


class AcceptedSecureTextTest(unittest.TestCase):
    """SKILL-SECURE-AC01, AC05 and CLI-AUDIT-AC03 in the secure skill."""

    def test_SKILL_SECURE_AC01_next_step_after_fixes(self) -> None:
        # SKILL-SECURE-AC01 (item 36): after fixes the one next step is to review
        # and commit the branch; otherwise `specone next`.
        # NEXT-SUGGEST-AC02: the review advice (SECURE-VIA-SPEC-AC03: each spec
        # branch) goes above the `Next:` line, which is one commit command that
        # stages tracked changes and the named new files, never `git add -A`.
        commit = (
            'git add -u && git add <new files> && git commit -m "fix: security fixes <YYYYMMDD>"'
        )
        for label, path in skill_copies("security").items():
            with self.subTest(copy=label):
                finish = normalize(section(read(path), "Finish"))
                advice = "Look over each spec branch and the changes on `fix/secure-<YYYYMMDD>`"
                line = f"``Next: `! {commit}` ``"
                self.assertIn(advice, finish)
                self.assertIn(line, finish)
                self.assertLess(finish.index(advice), finish.index(line))
                self.assertRegex(finish, r"(?i)other tools")
                self.assertNotIn("then commit the branch", finish)
                self.assertIn("do not run `specone next`", finish)
                self.assertIn("Run `specone next --json`", finish)

    def test_NEXT_SUGGEST_AC02_new_files_named_or_left_out(self) -> None:
        # NEXT-SUGGEST-AC02: `<new files>` are the files the fix round created,
        # each named; with no new file the `git add <new files> && ` part is left out.
        for label, path in skill_copies("security").items():
            with self.subTest(copy=label):
                finish = normalize(section(read(path), "Finish"))
                self.assertRegex(finish, r"(?i)`<new files>`[^.]{0,80}files the fix round created")
                self.assertRegex(finish, r"(?i)each named")
                self.assertRegex(
                    finish,
                    r"(?i)no new file[^.]{0,80}`git add <new files> &&\s*`[^.]{0,40}left out",
                )

    def test_NEXT_SUGGEST_AC02_never_git_add_all(self) -> None:
        # NEXT-SUGGEST-AC02: neither copy suggests `git add -A` or `git add .`, so
        # an untracked secret file is never staged.
        for label, path in skill_copies("security").items():
            with self.subTest(copy=label):
                text = normalize(with_linked_parts(path))
                self.assertNotRegex(text, r"git add (-A|--all)\b")
                self.assertNotRegex(text, r"git add \.(?![\w/])")

    def test_SKILL_SECURE_AC05_one_reason_for_a_named_group(self) -> None:
        # SKILL-SECURE-AC05 (item 37): one typed reason may cover a named group.
        text = flat()
        self.assertIn('"all lows: F7-F30"', text)
        self.assertIn("each waiver still lists its own ID with the same words", text)

    def test_SKILL_SECURE_AC03_package_upgrade_from_cli(self) -> None:
        # SKILL-SECURE-AC03 (item 18, CLI-AUDIT-AC03): the package's `upgrade_to`
        # from the CLI; the kept test command is reported.
        text = flat()
        self.assertIn("`packages[].upgrade_to`", text)
        self.assertIn("`test_command.action` is `kept`", text)


# --- AUDIT-MAJOR-AC02: major upgrades asked on their own ----------------------------


def copies() -> dict[str, str]:
    """Reads both copies of the security skill, whitespace collapsed.

    Returns:
        Copy name to the normalized text: the plugin skill and its portable copy.
    """
    return {
        label: normalize(with_linked_parts(path))
        for label, path in skill_copies("security").items()
    }


def advisory_bullet(text: str) -> str:
    """Returns the "Dependency advisory" bullet of one skill copy.

    Args:
        text: The normalized skill text.

    Returns:
        The text from `**Dependency advisory:**` up to the next bold bullet or step.
    """
    match = re.search(r"\*\*Dependency advisory:\*\*(.*?)(?= - \*\*| \d+\. \*\*|\Z)", text)
    assert match is not None, "no Dependency advisory bullet"
    return match.group(1)


def major_questions(bullet: str) -> list[str]:
    """Lists the quoted questions in a bullet that speak of a major version.

    Args:
        bullet: The Dependency advisory bullet.

    Returns:
        Each quoted text that holds the word "major".
    """
    return [q for q in re.findall(r'"([^"]*)"', bullet) if re.search(r"(?i)major", q)]


class MajorUpgradeAC02Test(unittest.TestCase):
    """AUDIT-MAJOR-AC02: the skill asks a major-version upgrade on its own."""

    def test_AUDIT_MAJOR_AC02_reads_upgrade_major_from_cli(self) -> None:
        # AUDIT-MAJOR-AC02: the flag comes from the CLI, the row's for a package
        # question and the advisory's for one advisory; never worked out itself.
        for name, text in copies().items():
            bullet = advisory_bullet(text)
            with self.subTest(copy=name):
                self.assertIn("`packages[].upgrade_major`", bullet)
                self.assertIn("`advisories[].upgrade_major`", bullet)
                self.assertRegex(
                    bullet,
                    r"(?i)never (work|works|compare|compares|decide|decides|compute|"
                    r"computes|guess|guesses|judge|judges)\b",
                )

    def test_AUDIT_MAJOR_AC02_own_message_after_other_upgrades(self) -> None:
        # AUDIT-MAJOR-AC02: in its own message, after the other upgrade questions,
        # never in a batch with another question.
        for name, text in copies().items():
            bullet = advisory_bullet(text)
            with self.subTest(copy=name):
                self.assertRegex(bullet, r"(?i)\b(its|their) own message")
                self.assertRegex(
                    bullet, r"(?i)after (all )?(the )?other (upgrade|package) questions"
                )
                self.assertRegex(bullet, r"(?i)never (in a batch|batched|in one batch)")

    def test_AUDIT_MAJOR_AC02_question_warns_and_has_no_recommendation(self) -> None:
        # AUDIT-MAJOR-AC02: the question says major-version upgrade that may break
        # the project, points to release notes or changelog, and has no recommended answer.
        for name, text in copies().items():
            bullet = advisory_bullet(text)
            questions = major_questions(bullet)
            with self.subTest(copy=name):
                self.assertTrue(questions, "no quoted major-upgrade question")
                question = " ".join(questions)
                self.assertRegex(question, r"(?i)major[- ]version upgrade")
                self.assertRegex(question, r"(?i)may break")
                self.assertRegex(question, r"(?i)release notes|changelog")
                self.assertNotIn("Recommended:", question)
                # CLEAR-QUESTIONS-AC02: "No recommended answer" marks the major question.
                self.assertRegex(bullet, r"(?i)no recommended answer")

    def test_AUDIT_MAJOR_AC02_major_question_names_release_age_exception(self) -> None:
        # AUDIT-MAJOR-AC02: the major-upgrade question still carries what the
        # standard question says: it may skip the 14-day release-age rule only
        # because it fixes <advisory ID>.
        for name, text in copies().items():
            question = " ".join(major_questions(advisory_bullet(text)))
            with self.subTest(copy=name):
                self.assertTrue(question, "no quoted major-upgrade question")
                self.assertIn(
                    "It may skip the 14-day release-age rule only because it fixes <advisory ID>.",
                    question,
                )

    def test_AUDIT_MAJOR_AC02_false_or_null_in_the_one_upgrade_plan(self) -> None:
        # AUDIT-MAJOR-AC02: a fix with `upgrade_major` `false` or `null` is asked
        # in the one upgrade plan (SECURITY-CLARITY-AC04), recommended yes; never
        # one question per package.
        for name, text in copies().items():
            bullet = advisory_bullet(text)
            with self.subTest(copy=name):
                self.assertRegex(
                    bullet,
                    r"(?i)one (upgrade )?plan holds every picked upgrade whose `upgrade_major` "
                    r"is not `true` \(`false` or `null`\)",
                )
                self.assertRegex(bullet, r"(?i)\"Install this upgrade plan\?\"")
                self.assertRegex(bullet, r"Install this upgrade plan\?.{0,300}Recommended: yes")

    def test_AUDIT_MAJOR_AC02_major_stays_in_which_to_fix_recommendation(self) -> None:
        # AUDIT-MAJOR-AC02: a major upgrade stays in the "Which should I fix?"
        # recommended set (every advisory with an `upgrade_to`, majors not left out).
        for name, text in copies().items():
            # CLEAR-QUESTIONS-AC01: the recommended set of the question.
            match = re.search(r"\"Which should I fix\?\".*?The recommended set is ([^.]*)\.", text)
            with self.subTest(copy=name):
                self.assertIsNotNone(match)
                assert match is not None
                self.assertIn("every advisory with an `upgrade_to`", match.group(1))
                self.assertNotIn("upgrade_major", match.group(1))

    def test_AUDIT_MAJOR_AC02_both_copies_same_text(self) -> None:
        # AUDIT-MAJOR-AC02: the portable copy is the rendered plugin skill, and both
        # carry the same major-upgrade bullet.
        self.assertEqual(read(PORTABLE / "SKILL.md"), portable_skill_text("security"))
        both = copies()
        self.assertEqual(advisory_bullet(both["plugin"]), advisory_bullet(both["portable"]))
        self.assertIn("upgrade_major", advisory_bullet(both["portable"]))


# --- AUDIT-TRANSITIVE-AC03: parent upgrade first, then the manager's override ---------


def numbered_step(text: str, number: int) -> str:
    """Returns one numbered step of a normalized skill copy.

    Args:
        text: The normalized skill text.
        number: The step number.

    Returns:
        The text from `<n>. **` up to the next numbered bold step.
    """
    match = re.search(rf"(?:^| ){number}\. \*\*(.*?)(?= {number + 1}\. \*\*|\Z)", text)
    assert match is not None, f"no step {number}"
    return match.group(1)


def transitive_part(text: str) -> str:
    """Returns step 6 from its first mention of a transitive package.

    Args:
        text: The normalized skill text.

    Returns:
        The rest of step 6 from the first "transitive", or "" when there is none.
    """
    fix = numbered_step(text, 6)
    match = re.search(r"(?i)transitive", fix)
    return fix[match.start() :] if match else ""


RULE = "../specone-spec/questions.md"


class TransitiveSkillAC03Test(unittest.TestCase):
    """AUDIT-TRANSITIVE-AC03: the security skill offers parent upgrade, then override."""

    def test_AUDIT_TRANSITIVE_AC03_report_step_names_locks_and_via(self) -> None:
        # AUDIT-TRANSITIVE-AC03: step 4 says transitive packages are checked for
        # npm v2/v3 package-lock.json, uv.lock and poetry.lock (among others),
        # only direct ones with a pnpm v5 lock (or npm v1, or none), and shows
        # `(via <names>)`.
        for name, text in copies().items():
            deps = numbered_step(text, 4)
            with self.subTest(copy=name):
                self.assertRegex(deps, r"(?i)transitive")
                for lock in ("package-lock.json", "uv.lock", "poetry.lock"):
                    self.assertIn(lock, deps)
                self.assertRegex(deps, r"v2|v3")
                self.assertIn("Only direct dependencies are checked", deps)  # frozen needle
                self.assertRegex(
                    deps, r"(?i)only direct dependencies are checked(?:(?!\.\s).){0,200}\bpnpm"
                )
                self.assertIn("(via ", deps)
                self.assertRegex(deps, r"`(advisories\[\]\.)?transitive`")
                self.assertRegex(deps, r"`(advisories\[\]\.)?via`")

    def test_AUDIT_TRANSITIVE_AC03_pulled_in_by_via_never_new_direct(self) -> None:
        # AUDIT-TRANSITIVE-AC03: a row with `transitive: true` and a non-empty
        # `via` is pulled in by the names in `via`; never installed as a new
        # direct dependency (except Poetry's second choice).
        for name, text in copies().items():
            part = transitive_part(text)
            with self.subTest(copy=name):
                self.assertTrue(part, "step 6 says nothing about transitive packages")
                self.assertRegex(part, r"`transitive: true`|`transitive`[^.]{0,20}`true`")
                self.assertRegex(part, r"(?i)pulled in (by|through)|brought in by")
                self.assertIn("`via`", part)
                self.assertRegex(part, r"(?i)never[^.]{0,80}(new )?direct dependency")
                self.assertRegex(part, r"(?i)except[^.]{0,80}poetry|poetry[^.]{0,120}except")

    def test_AUDIT_TRANSITIVE_AC03_parent_upgrade_is_first_and_suggested(self) -> None:
        # AUDIT-TRANSITIVE-AC03: one question, two choices; first: upgrade a
        # parent in `via` to a version the owner types after checking that
        # parent's release notes, with the direct package's upgrade command;
        # it is the suggested answer and comes before the override.
        for name, text in copies().items():
            part = transitive_part(text)
            with self.subTest(copy=name):
                self.assertTrue(part, "step 6 says nothing about transitive packages")
                self.assertRegex(part, r"(?i)one question")
                self.assertRegex(part, r"(?i)two (choices|options)")
                parent = re.search(r"(?i)upgrade (a|the) parent", part)
                override = re.search(r"(?i)override", part)
                self.assertIsNotNone(parent, "no parent-upgrade choice")
                self.assertIsNotNone(override, "no override choice")
                assert parent is not None and override is not None
                self.assertLess(parent.start(), override.start(), "override offered first")
                self.assertRegex(part, r"(?i)release notes")
                self.assertRegex(part, r"(?i)(type|types|typed)[^.]{0,40}parent[^.]{0,40}version")
                self.assertRegex(part, r"(?i)same[^.]{0,30}command")
                self.assertRegex(
                    part,
                    r"(?i)recommended:? (1\b|one\b|the first|first|upgrad|the parent)"
                    r"|recommended[^.]{0,80}(first|parent)|(first|parent)[^.]{0,80}recommended",
                )

    def test_AUDIT_TRANSITIVE_AC03_override_per_manager(self) -> None:
        # AUDIT-TRANSITIVE-AC03: second choice: npm `overrides` in package.json then
        # `npm install`; uv `constraint-dependencies` under `[tool.uv]` in
        # pyproject.toml then `uv lock`; Poetry has no override: `poetry add`.
        for name, text in copies().items():
            part = transitive_part(text)
            with self.subTest(copy=name):
                self.assertTrue(part, "step 6 says nothing about transitive packages")
                self.assertRegex(part, r'"overrides": \{ ?"<package>": "<upgrade_to>" ?\}')
                self.assertIn("package.json", part)
                self.assertIn("`npm install --ignore-scripts`", part)  # AUDIT-SAFE-INSTALL-AC04
                self.assertRegex(
                    part, r'constraint-dependencies = \[ ?"<package>>=<upgrade_to>" ?\]'
                )
                self.assertIn("[tool.uv]", part)
                self.assertIn("pyproject.toml", part)
                self.assertIn("`uv lock`", part)
                self.assertRegex(part, r"(?i)poetry has no override")
                self.assertRegex(part, r'poetry add "<package>>=<upgrade_to>"')

    def test_AUDIT_TRANSITIVE_AC03_release_age_every_choice_and_major_rules(self) -> None:
        # AUDIT-TRANSITIVE-AC03: the 14-day release-age exception applies to every
        # choice (the two-choice question and the yes/no one); with
        # `upgrade_major: true` the AUDIT-MAJOR rules apply (own message, no
        # suggested answer).
        for name, text in copies().items():
            part = transitive_part(text)
            with self.subTest(copy=name):
                self.assertTrue(part, "step 6 says nothing about transitive packages")
                self.assertRegex(
                    part,
                    r"(?i)14-day release-age[^.]{0,120}\b(every|each|all)\b[^.]{0,10}choices?\b",
                )
                self.assertIn("upgrade_major", part)
                self.assertRegex(part, r"(?i)own message|no recommended answer|AUDIT-MAJOR")

    def test_AUDIT_TRANSITIVE_AC03_changes_only_the_choice(self) -> None:
        # AUDIT-TRANSITIVE-AC03: after the owner's choice it changes only that and
        # runs only that command.
        for name, text in copies().items():
            part = transitive_part(text)
            with self.subTest(copy=name):
                self.assertTrue(part, "step 6 says nothing about transitive packages")
                self.assertRegex(part, r"(?i)after[^.]{0,40}(choice|chooses|picks|answer)")
                self.assertRegex(part, r"(?i)(change|changes|edit|edits) only")
                self.assertRegex(part, r"(?i)(run|runs) only")

    def test_AUDIT_TRANSITIVE_AC03_go_row_keeps_go_get(self) -> None:
        # AUDIT-TRANSITIVE-AC03: a Go row (`via: []`) keeps today's fix:
        # `go get <module>@<upgrade_to>`, then `go mod tidy`.
        for name, text in copies().items():
            part = transitive_part(text)
            with self.subTest(copy=name):
                self.assertTrue(part, "step 6 says nothing about transitive packages")
                empty = r"(`via: \[\]`|empty `via`)"
                go = re.search(rf"(?i)\bGo\b[^.]{{0,120}}{empty}|{empty}[^.]{{0,120}}\bGo\b", part)
                self.assertIsNotNone(go, "no Go row with `via: []`")
                self.assertIn(
                    "`go get <module>@<upgrade_to>`, then `go mod tidy`", numbered_step(text, 6)
                )

    def test_AUDIT_TRANSITIVE_AC03_typed_parent_and_version_checked(self) -> None:
        # AUDIT-TRANSITIVE-AC03 (fix F7): the typed parent must be one of the
        # names in `via` and the typed version a plain version (digits, dots,
        # letters, `-`, `+`); otherwise the skill asks again. Both copies.
        for name, text in copies().items():
            part = transitive_part(text)
            with self.subTest(copy=name):
                self.assertTrue(part, "step 6 says nothing about transitive packages")
                self.assertRegex(
                    part,
                    r"(?i)parent[^.]{0,80}\b(must be|is|has to be)\b[^.]{0,20}"
                    r"(one of|among|in)[^.]{0,30}(names in )?`via`",
                    "no rule that the typed parent is one of the names in `via`",
                )
                self.assertRegex(
                    part,
                    r"(?i)version[^.]{0,40}\bplain version\b",
                    "no rule that the typed version is a plain version",
                )
                self.assertRegex(
                    part,
                    r"(?i)plain version[^.]{0,40}\(?digits, dots, letters, `-`,? (and|or) `\+`",
                    "plain version does not list digits, dots, letters, `-` and `+`",
                )
                self.assertRegex(
                    part,
                    r"(?i)(otherwise|else|if not)[^.]{0,40}\bask[^.]{0,10}again",
                    "no 'otherwise ask again' rule for the typed parent and version",
                )

    def test_AUDIT_TRANSITIVE_AC03_both_copies_same_text(self) -> None:
        # AUDIT-TRANSITIVE-AC03: the portable copy is the rendered plugin skill and
        # both carry the same transitive text in steps 4 and 6.
        self.assertEqual(read(PORTABLE / "SKILL.md"), portable_skill_text("security"))
        both = copies()
        self.assertTrue(transitive_part(both["plugin"]), "no transitive text in step 6")
        same = {
            # QUESTIONS-ONCE-AC01: the plugin names the rule file in code form; the
            # copy links it as ../specone-spec/questions.md. Only a plugin part file
            # says where that folder is (audit PL-07).
            label: text.replace("`/specone:security`", "`specone-security`")
            .replace("${CLAUDE_PLUGIN_ROOT}/skills/spec/", "../specone-spec/")
            .replace("Here `${CLAUDE_PLUGIN_ROOT}` is `../..` from this file's folder. ", "")
            .replace(f"`{RULE}`", f"[{RULE}]({RULE})")
            for label, text in both.items()
        }
        self.assertEqual(transitive_part(same["plugin"]), transitive_part(same["portable"]))
        self.assertEqual(numbered_step(same["plugin"], 4), numbered_step(same["portable"], 4))


class TransitiveExtSkillAC03Test(unittest.TestCase):
    """AUDIT-TRANSITIVE-AC03 (extended): new lockfiles, Go parents, overrides per manager."""

    LOCKS = (
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "uv.lock",
        "poetry.lock",
        "pdm.lock",
        "Pipfile.lock",
    )

    def test_AUDIT_TRANSITIVE_AC03_report_step_names_every_lockfile(self) -> None:
        # AUDIT-TRANSITIVE-AC03: step 4 names the lockfiles whose transitive
        # packages are checked: npm v2/v3 package-lock.json, pnpm-lock.yaml v6
        # or later, yarn.lock, uv.lock, poetry.lock, pdm.lock and Pipfile.lock.
        for name, text in copies().items():
            deps = numbered_step(text, 4)
            with self.subTest(copy=name):
                for lock in self.LOCKS:
                    self.assertIn(lock, deps)
                self.assertRegex(deps, r"(?i)pnpm-lock\.yaml`?[^.]{0,30}\bv?6\b[^.]{0,20}later")
                self.assertRegex(deps, r"(?i)\bv2\b[^.]{0,10}\bv3\b[^.]{0,30}package-lock\.json")
                self.assertIn("(via ", deps)

    def test_AUDIT_TRANSITIVE_AC03_direct_only_for_npm_v1_pnpm_v5_or_none(self) -> None:
        # AUDIT-TRANSITIVE-AC03: only direct dependencies are checked with an npm
        # v1 or pnpm v5 lock or none; yarn, pdm.lock and Pipfile.lock are no
        # longer named as direct-only.
        for name, text in copies().items():
            deps = numbered_step(text, 4)
            # a sentence ends at a period before a space, not inside `pdm.lock`
            match = re.search(r"(?i)only direct dependencies are checked.*?\.(?=\s|$)", deps)
            with self.subTest(copy=name):
                self.assertIsNotNone(match, "no direct-only sentence in step 4")
                assert match is not None
                sentence = match.group(0)
                self.assertRegex(sentence, r"(?i)npm v1")
                self.assertRegex(sentence, r"(?i)pnpm v5|pnpm[^.]{0,40}(below|under|before) 6")
                self.assertRegex(sentence, r"(?i)\bnone\b|no lock")
                for later in ("yarn", "pdm.lock", "Pipfile.lock"):
                    self.assertNotIn(later, sentence)

    def test_AUDIT_TRANSITIVE_AC03_go_names_parents_when_tool_installed(self) -> None:
        # AUDIT-TRANSITIVE-AC03: step 4 says Go names the parents of indirect
        # modules (`via`) when the `go` tool is installed.
        for name, text in copies().items():
            deps = numbered_step(text, 4)
            sentences = [s for s in re.split(r"(?<=\.) ", deps) if re.search(r"\bGo\b", s)]
            with self.subTest(copy=name):
                self.assertTrue(
                    any(
                        re.search(r"(?i)parent|`via`", s)
                        and re.search(r"(?i)`go`[^.]{0,30}(tool|installed)|installed", s)
                        for s in sentences
                    ),
                    f"no Go parents sentence in step 4: {sentences}",
                )

    def test_AUDIT_TRANSITIVE_AC03_never_new_direct_except_poetry_or_pipfile(self) -> None:
        # AUDIT-TRANSITIVE-AC03: a transitive package is never installed as a new
        # direct dependency except as the Poetry or Pipfile choice.
        for name, text in copies().items():
            part = transitive_part(text)
            with self.subTest(copy=name):
                self.assertTrue(part, "step 6 says nothing about transitive packages")
                self.assertRegex(part, r"(?i)never[^.]{0,80}(new )?direct dependency")
                self.assertRegex(part, r"(?i)except[^.]{0,120}\bPipfile\b")

    def test_AUDIT_TRANSITIVE_AC03_overrides_for_new_managers(self) -> None:
        # AUDIT-TRANSITIVE-AC03 (Constraints): second choice per manager: pnpm
        # `overrides:` in pnpm-workspace.yaml when it exists, else
        # `"pnpm": {"overrides": ...}` in package.json, then `pnpm install`; yarn
        # `"resolutions"` then `yarn install`; PDM `[tool.pdm.resolution.overrides]`
        # then `pdm lock`; Pipfile `pipenv install`; Go `go get`, `go mod tidy`.
        for name, text in copies().items():
            part = transitive_part(text)
            with self.subTest(copy=name):
                self.assertTrue(part, "step 6 says nothing about transitive packages")
                self.assertRegex(part, r"`?overrides:`?[^.]{0,60}pnpm-workspace\.yaml")
                self.assertRegex(part, r"(?i)pnpm-workspace\.yaml`?[^.]{0,40}(exists|present)")
                self.assertRegex(
                    part, r'"pnpm": \{ ?"overrides": \{ ?"<package>": "<upgrade_to>" ?\} ?\}'
                )
                self.assertIn("`pnpm install --ignore-scripts`", part)  # AUDIT-SAFE-INSTALL-AC04
                self.assertRegex(part, r'"resolutions": \{ ?"<package>": "<upgrade_to>" ?\}')
                self.assertIn("`yarn install --ignore-scripts`", part)  # AUDIT-SAFE-INSTALL-AC04
                self.assertIn("[tool.pdm.resolution.overrides]", part)
                self.assertIn('<package> = ">=<upgrade_to>"', part)
                self.assertIn("`pdm lock`", part)
                self.assertRegex(part, r"(?i)pipfile has no override")
                self.assertIn('pipenv install "<package>>=<upgrade_to>"', part)
                self.assertIn("`go get <module>@<upgrade_to>`, then `go mod tidy`", part)

    def test_AUDIT_TRANSITIVE_AC03_yes_no_question_for_empty_via(self) -> None:
        # AUDIT-TRANSITIVE-AC03: a row with `transitive: true` and `via: []` gets
        # one yes/no question with the second choice (the override) only;
        # suggested answer yes.
        empty = r"`via: \[\]`|(?<!non-)empty `via`"
        for name, text in copies().items():
            part = transitive_part(text)
            sentences = re.split(r"(?<=[.?!]) ", part)
            windows = [" ".join(sentences[i : i + 2]) for i in range(len(sentences))]
            rules = [w for w in windows if re.search(empty, w) and re.search(r"(?i)yes/no", w)]
            with self.subTest(copy=name):
                self.assertTrue(part, "step 6 says nothing about transitive packages")
                self.assertTrue(rules, "no yes/no question for a row with `via: []`")
                rule = rules[0]
                self.assertRegex(rule, r"(?i)second choice|override")
                self.assertRegex(rule, r"(?i)\bonly\b")
                self.assertRegex(
                    part, r"(?i)recommended:? yes|yes for (a|the) yes/no|yes/no[^.]{0,80}yes\b"
                )


if __name__ == "__main__":
    unittest.main()
