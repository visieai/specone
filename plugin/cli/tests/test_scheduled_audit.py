"""Tests for the weekly dependency check in GitHub Actions (SCHEDULED-AUDIT).

Every test name carries the AC it covers. The workflow is read as text, the
same way the CI tests read YAML (no YAML library). No test touches the
network: the audit tests use the fake OSV transport of `tests/osv_records.py`.
"""

from __future__ import annotations

import json
import re
import tomllib
import unittest
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from typing import Any

from specone import __version__
from tests import test_audit as audit_tests
from tests import test_init as init_tests
from tests.osv_records import LODASH_ID, FakeOsv, _affected
from tests.schema_check import check, load_schema
from tests.support import run_cli

REPO = Path(__file__).resolve().parents[3]
WORKFLOW = ".github/workflows/specone-audit.yml"
FIRST_LINE = f"# written by specone {__version__}"
PIP_LINE = (
    f'pip install "git+https://github.com/visieai/specone.git@v{__version__}'
    '#subdirectory=plugin/cli"'
)
SKILLS = (
    REPO / "plugin" / "skills" / "init" / "SKILL.md",
    REPO
    / "plugin"
    / "cli"
    / "src"
    / "specone"
    / "templates"
    / "skills"
    / "specone-init"
    / "SKILL.md",
)
QUESTION = "Add a weekly dependency check in GitHub Actions? Recommended: yes"
CUT_RE = re.compile(r"\.\.\. and (\d+) more; run specone audit locally")
SHA_RE = re.compile(r"@[0-9a-f]{40}$")
PROJECT = {"pyproject.toml": '[project]\nname = "demo"\n'}


def init_skill_name(path: Path) -> str:
    """How the user calls the init skill: `/specone:init` or the portable `specone-init`."""
    return "specone-init" if "templates" in path.parts else "/specone:init"


def section(text: str, heading: str) -> str:
    """The whitespace-flattened body of a `## <heading>` section, up to the next `## `."""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip() == f"## {heading}"), None)
    if start is None:
        return ""
    body: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        body.append(line)
    return flat("\n".join(body))


def before_section(text: str, heading: str) -> str:
    """The whitespace-flattened text before the `## <heading>` section (the direct run)."""
    lines = text.splitlines()
    end = next((i for i, ln in enumerate(lines) if ln.strip() == f"## {heading}"), len(lines))
    return flat("\n".join(lines[:end]))


CI_WORDS = r"(CI|GitHub Actions|weekly|pull request check|dependency check)"
NOT_ASKED_RE = re.compile(
    r"(\b(no|not|never|nothing|skip|skips|without)\b[^.]*"
    + CI_WORDS
    + r")|("
    + CI_WORDS
    + r"[^.]*\b(not asked|never asked|is skipped|are skipped|skip)\b)",
    re.IGNORECASE,
)


def auto_mode_checks(test: unittest.TestCase, path: Path) -> None:
    """Shared checks: the `auto` route asks no CI question and names init for it."""
    raw = path.read_text(encoding="utf-8")
    auto = section(raw, "Auto mode")
    test.assertTrue(auto, "the init skill has no `## Auto mode` section")
    test.assertNotRegex(
        auto,
        re.compile(r"GitHub Actions questions may join", re.IGNORECASE),
        "auto mode still lets the GitHub Actions questions join its one question",
    )
    test.assertRegex(auto, NOT_ASKED_RE, "auto mode does not say the CI questions are not asked")
    name = init_skill_name(path)
    sentences = [s for s in re.split(r"(?<=[.:;])\s", auto) if name in s]
    test.assertTrue(
        any(re.search(CI_WORDS + r"|\bchecks?\b", s, re.IGNORECASE) for s in sentences),
        f"auto mode does not end with a line naming {name} for the CI checks",
    )


def flat(text: str) -> str:
    """Joins all whitespace into single spaces."""
    return " ".join(text.split())


def indent(line: str) -> int:
    """The number of leading spaces of a line."""
    return len(line) - len(line.lstrip())


def blocks(text: str, key: str) -> list[tuple[str, list[str]]]:
    """Finds every `key:` mapping line (at any depth) with its inline value and child lines."""
    lines = text.splitlines()
    found: list[tuple[str, list[str]]] = []
    pattern = re.compile(rf"^(\s*)(?:- )?[\"']?{re.escape(key)}[\"']?:\s*(.*?)(?:\s+#.*)?$")
    for i, line in enumerate(lines):
        match = pattern.match(line)
        if not match:
            continue
        own = len(match.group(1))
        children: list[str] = []
        for later in lines[i + 1 :]:
            if later.strip() and indent(later) <= own:
                break
            children.append(later)
        found.append((match.group(2).strip(), children))
    return found


def child_keys(children: list[str]) -> dict[str, str]:
    """The direct `key: value` pairs of a block (comments and blank lines left out)."""
    real = [c for c in children if c.strip() and not c.strip().startswith("#")]
    if not real:
        return {}
    depth = min(indent(c) for c in real)
    pairs: dict[str, str] = {}
    for line in real:
        if indent(line) != depth:
            continue
        match = re.match(r"^\s*[\"']?([\w-]+)[\"']?:\s*(.*?)(?:\s+#.*)?$", line)
        if match:
            pairs[match.group(1)] = match.group(2).strip().strip("'\"")
    return pairs


def run_scripts(text: str) -> list[str]:
    """Returns every `run:` script, with backslash line continuations joined."""
    scripts: list[str] = []
    for value, children in blocks(text, "run"):
        script = "\n".join(children) if value and value[0] in "|>" else value
        scripts.append(re.sub(r"\\\s*\n\s*", " ", script))
    return scripts


def commands(text: str, prefix: str) -> list[str]:
    """Every run-script line (continuations joined) that contains `prefix`."""
    return [
        flat(line)
        for script in run_scripts(text)
        for line in script.splitlines()
        if prefix in flat(line)
    ]


def step_items(text: str) -> list[list[str]]:
    """Splits every `steps:` list into its `- ` items."""
    items: list[list[str]] = []
    for _value, children in blocks(text, "steps"):
        real = [c for c in children if c.strip()]
        if not real:
            continue
        depth = min(indent(c) for c in real)
        for line in children:
            if indent(line) == depth and line.strip().startswith("- "):
                items.append([line])
            elif items and line.strip():
                items[-1].append(line)
    return items


def table_rows(issue: str) -> list[list[str]]:
    """The data rows of the Markdown table, split on unescaped `|`."""
    rows: list[list[str]] = []
    for line in issue.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", stripped.strip("|"))]
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
            continue
        rows.append(cells)
    return rows


class InitWorkflowTests(init_tests.InitTestCase):
    """SCHEDULED-AUDIT-AC01: init adds the workflow only when asked."""

    def test_SCHEDULED_AUDIT_AC01_audit_schedule_writes_and_lists_workflow(self) -> None:
        # SCHEDULED-AUDIT-AC01: written (folder made when missing), listed, first line.
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            code, payload = self.init(root, "--audit-schedule")
            self.assertEqual(code, 0, payload)
            self.assertIn(WORKFLOW, payload["created"])
            path = root / WORKFLOW
            self.assertTrue(path.is_file(), "the audit workflow was not written")
            first = path.read_text(encoding="utf-8").splitlines()[0]
            self.assertEqual(first.strip(), FIRST_LINE)

    def test_SCHEDULED_AUDIT_AC01_dry_run_lists_but_writes_nothing(self) -> None:
        # SCHEDULED-AUDIT-AC01: --dry-run lists the workflow and writes nothing.
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            before = init_tests.snapshot(root)
            code, payload = self.init(root, "--audit-schedule", "--dry-run")
            self.assertEqual(code, 0, payload)
            self.assertIn(WORKFLOW, payload["created"])
            self.assertEqual(init_tests.snapshot(root), before)
            self.assertFalse((root / ".github").exists())

    def test_SCHEDULED_AUDIT_AC01_foreign_file_kept_with_exists_warning(self) -> None:
        # SCHEDULED-AUDIT-AC01: a file without specone's first line stays as it is.
        own = "name: our own audit\non: push\n"
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", {**PROJECT, WORKFLOW: own})
            code, payload = self.init(root, "--audit-schedule")
            self.assertEqual(code, 0, payload)
            self.assertEqual((root / WORKFLOW).read_text(encoding="utf-8"), own)
            self.assertNotIn(WORKFLOW, payload["created"])
            self.assertNotIn(WORKFLOW, payload["updated"])
            codes = [w["code"] for w in payload["warnings"]]
            self.assertIn("audit_workflow_exists", codes)

    def test_SCHEDULED_AUDIT_AC01_older_version_kept_with_outdated_warning(self) -> None:
        # SCHEDULED-AUDIT-AC01: an older specone workflow stays; the warning says
        # to delete it and run the command again.
        old = "# written by specone 0.0.1\nname: specone audit\n"
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", {**PROJECT, WORKFLOW: old})
            code, payload = self.init(root, "--audit-schedule")
            self.assertEqual(code, 0, payload)
            self.assertEqual((root / WORKFLOW).read_text(encoding="utf-8"), old)
            self.assertNotIn(WORKFLOW, payload["updated"])
            found = [w for w in payload["warnings"] if w["code"] == "audit_workflow_outdated"]
            self.assertEqual(len(found), 1, payload["warnings"])
            message = flat(found[0]["message"])
            self.assertIn("delete", message.lower())
            self.assertIn("specone init --audit-schedule", message)

    def test_SCHEDULED_AUDIT_AC01_plain_init_never_writes_or_changes_it(self) -> None:
        # SCHEDULED-AUDIT-AC01: without --audit-schedule the file is never made or changed.
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            payload = self.init_ok(root)
            self.assertFalse((root / WORKFLOW).exists())
            self.assertNotIn(WORKFLOW, payload["created"])
            old = "# written by specone 0.0.1\nname: specone audit\n"
            init_tests.write_files(root, {WORKFLOW: old})
            self.init_ok(root)
            self.assertEqual((root / WORKFLOW).read_text(encoding="utf-8"), old)

    def test_SCHEDULED_AUDIT_AC01_git_add_line_names_the_workflow(self) -> None:
        # SCHEDULED-AUDIT-AC01: the workflow init wrote, or kept, is in the git add line;
        # without --audit-schedule it is not.
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            for extra, listed in ((("--audit-schedule",), True), ((), False)):
                with self.subTest(extra=extra):
                    code, out, _err = run_cli(["--root", str(root), "init", *extra])
                    self.assertEqual(code, 0, out)
                    line = next(ln for ln in out.splitlines() if "commit: git add " in ln)
                    self.assertEqual(WORKFLOW in line.split(), listed, line)

    def test_SCHEDULED_AUDIT_AC01_git_add_line_omits_a_kept_workflow(self) -> None:
        # SCHEDULED-AUDIT-AC01: a file init kept (exists or outdated) is not in the commit command.
        for kept in ("name: our own audit\non: push\n", "# written by specone 0.0.1\n"):
            with self.subTest(kept=kept), init_tests.temp_dir() as tmp:
                root = init_tests.write_files(tmp / "demo", {**PROJECT, WORKFLOW: kept})
                code, out, _err = run_cli(["--root", str(root), "init", "--audit-schedule"])
                self.assertEqual(code, 0, out)
                line = next(ln for ln in out.splitlines() if "commit: git add " in ln)
                self.assertNotIn(WORKFLOW, line.split(), line)


class WorkflowSafetyTests(init_tests.InitTestCase):
    """SCHEDULED-AUDIT-AC02: the written workflow is safe by default."""

    def workflow(self) -> str:
        """Runs `specone init --audit-schedule` and returns the workflow text."""
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            code, payload = self.init(root, "--audit-schedule")
            self.assertEqual(code, 0, payload)
            path = root / WORKFLOW
            if not path.is_file():
                self.fail("specone init --audit-schedule did not write the audit workflow")
            return path.read_text(encoding="utf-8")

    def test_SCHEDULED_AUDIT_AC02_triggers_schedule_and_dispatch_only(self) -> None:
        # SCHEDULED-AUDIT-AC02: on: schedule (cron 17 6 * * 1) and workflow_dispatch only.
        text = self.workflow()
        top = blocks(text, "on")
        self.assertEqual(len(top), 1, "one `on:` block")
        self.assertEqual(set(child_keys(top[0][1])), {"schedule", "workflow_dispatch"})
        crons = re.findall(r"cron:\s*['\"]?([^'\"#\n]+?)['\"]?\s*(?:#.*)?$", text, re.M)
        self.assertEqual(crons, ["17 6 * * 1"])

    def test_SCHEDULED_AUDIT_AC02_concurrency_group_not_cancelled(self) -> None:
        # SCHEDULED-AUDIT-AC02: concurrency group specone-audit, cancel-in-progress false.
        found = blocks(self.workflow(), "concurrency")
        self.assertTrue(found, "no concurrency block")
        pairs = child_keys(found[0][1])
        self.assertEqual(pairs.get("group"), "specone-audit")
        self.assertEqual(pairs.get("cancel-in-progress"), "false")

    def test_SCHEDULED_AUDIT_AC02_permissions_read_contents_write_issues_only(self) -> None:
        # SCHEDULED-AUDIT-AC02: permissions are contents: read and issues: write only.
        found = blocks(self.workflow(), "permissions")
        self.assertTrue(found, "no permissions block")
        union: dict[str, str] = {}
        for value, children in found:
            self.assertEqual(value, "", "permissions must be a mapping, not a shortcut")
            union.update(child_keys(children))
        self.assertEqual(union, {"contents": "read", "issues": "write"})

    def test_SCHEDULED_AUDIT_AC02_actions_pinned_and_no_persisted_token(self) -> None:
        # SCHEDULED-AUDIT-AC02: every uses: is a full commit SHA; checkout keeps no token.
        text = self.workflow()
        uses = [v.strip("'\"") for v, _c in blocks(text, "uses")]
        self.assertTrue(any(u.startswith("actions/checkout@") for u in uses), uses)
        self.assertTrue(any(u.startswith("actions/setup-python@") for u in uses), uses)
        for value in uses:
            with self.subTest(uses=value):
                self.assertRegex(value, SHA_RE)
        checkout = [s for s in step_items(text) if "actions/checkout@" in "\n".join(s)]
        self.assertEqual(len(checkout), 1)
        self.assertRegex("\n".join(checkout[0]), r"persist-credentials:\s*false")

    def test_SCHEDULED_AUDIT_AC02_installs_the_writing_version(self) -> None:
        # SCHEDULED-AUDIT-AC02: pip install pinned to the tag of the version that wrote it.
        self.assertIn(PIP_LINE, commands(self.workflow(), "pip install"))

    def test_SCHEDULED_AUDIT_AC02_no_expressions_in_run_and_only_job_token(self) -> None:
        # SCHEDULED-AUDIT-AC02: no ${{ }} inside run:, no secret but GITHUB_TOKEN.
        text = self.workflow()
        scripts = run_scripts(text)
        self.assertTrue(scripts, "no run: steps")
        for script in scripts:
            with self.subTest(script=script[:60]):
                self.assertNotIn("${{", script)
        self.assertEqual(set(re.findall(r"secrets\.(\w+)", text)) - {"GITHUB_TOKEN"}, set())
        self.assertRegex(text, r"secrets\.GITHUB_TOKEN|github\.token")

    def test_SCHEDULED_AUDIT_AC02_runs_audit_issue_and_fails_on_error(self) -> None:
        # SCHEDULED-AUDIT-AC02: a step runs the audit; its failure fails the job.
        text = self.workflow()
        audit = commands(text, "specone audit --issue --json")
        self.assertTrue(audit, "no step runs specone audit --issue --json")
        for line in audit:
            self.assertNotRegex(line, r"\|\|\s*(true|:)")
        self.assertNotRegex(text, r"continue-on-error:\s*true")
        self.assertNotIn("set +e", text)

    def test_SCHEDULED_AUDIT_AC02_issue_found_by_label_and_bot_author(self) -> None:
        # SCHEDULED-AUDIT-AC02: lookup by label specone-audit and github-actions[bot] only.
        text = self.workflow()
        lookups = commands(text, "gh issue list")
        self.assertTrue(lookups, "no gh issue list lookup")
        for line in lookups:
            with self.subTest(line=line):
                self.assertRegex(line, r"--label[ =]['\"]?specone-audit\b")
                self.assertRegex(line, r"--author[ =]['\"]?app/github-actions['\"]?(\s|$)")
                self.assertNotIn("title", line)
        self.assertNotIn("--search", text)

    def test_SCHEDULED_AUDIT_AC02_create_edit_with_body_file_and_close_with_comment(
        self,
    ) -> None:
        # SCHEDULED-AUDIT-AC02: create (label made when missing) or edit with
        # --body-file; with none, close with a comment.
        text = self.workflow()
        made = commands(text, "gh issue create")
        edited = commands(text, "gh issue edit")
        self.assertTrue(made, "no gh issue create")
        self.assertTrue(edited, "no gh issue edit")
        for line in made + edited:
            with self.subTest(line=line):
                self.assertIn("--body-file", line)
                self.assertNotRegex(line, r"--body(\s|=)")
        self.assertTrue(
            any("specone-audit" in line for line in commands(text, "gh label create")),
            "the label is not created when missing",
        )
        closed = commands(text, "gh issue close")
        self.assertTrue(closed, "no gh issue close")
        self.assertTrue(
            any("--comment" in line for line in closed) or commands(text, "gh issue comment"),
            "the issue is closed without a comment",
        )

    def test_SCHEDULED_AUDIT_AC02_close_only_after_a_real_check_with_counts(self) -> None:
        # SCHEDULED-AUDIT-AC02: "with none" means packages were checked and no advisory
        # was found; the close comment carries the issue's counts line.
        text = self.workflow()
        script = "\n".join(run_scripts(text))
        self.assertIn('["checked"]', script)
        self.assertIn("counts=$(head -n 1 issue.md)", script)
        guard = next(ln for ln in script.splitlines() if "elif" in ln)
        self.assertIn('[ "$checked" -gt 0 ]', guard)
        closed = commands(text, "gh issue close")
        self.assertTrue(all("$counts" in line for line in closed), closed)
        self.assertIn("GOPRIVATE", text)


def osv_record(vuln_id: str, fixed: list[str]) -> dict[str, Any]:
    """A made-up OSV record for requests."""
    return {"id": vuln_id, "affected": [_affected("PyPI", "requests", fixed)]}


def fake_with(ids_fixed: dict[str, list[str]]) -> FakeOsv:
    """A fake OSV answering `requests 2.19.0` with these IDs (records keyed as fetched)."""
    records = {
        urllib.parse.quote(vuln_id, safe=""): osv_record(vuln_id, fixed)
        for vuln_id, fixed in ids_fixed.items()
    }
    return FakeOsv(hits={("PyPI", "requests", "2.19.0"): list(ids_fixed)}, records=records)


REQUESTS = {"a/requirements.txt": "requests==2.19.0\n"}


class AuditIssueTests(audit_tests.AuditTestCase):
    """SCHEDULED-AUDIT-AC03: `specone audit --issue` writes the issue text."""

    def issue_payload(self, files: dict[str, str], fake: FakeOsv) -> dict[str, Any]:
        """Runs `specone audit --issue --json` and returns the payload."""
        with audit_tests.temp_dir() as tmp:
            code, out, err = self.cli(audit_tests.write(tmp, files), "--issue", "--json", fake=fake)
        self.assertEqual(code, 0, f"specone audit --issue --json exit {code}: {err}")
        payload: dict[str, Any] = json.loads(out)
        self.assertIn("issue", payload)
        self.assertIsInstance(payload["issue"], str)
        return payload

    def test_SCHEDULED_AUDIT_AC03_counts_line_and_one_row_per_advisory(self) -> None:
        # SCHEDULED-AUDIT-AC03: counts line, then a row per advisory in backticks.
        payload = self.issue_payload(audit_tests.PROJECT, FakeOsv())
        self.assertEqual(check(payload, load_schema("audit-1")), [])
        issue = payload["issue"]
        counts = [
            line
            for line in issue.splitlines()
            if "check" in line.lower() and not line.strip().startswith("|")
        ]
        self.assertTrue(counts, issue)
        self.assertRegex(counts[0], r"\b2\b")  # 2 packages checked
        self.assertRegex(counts[0], r"\b1\b")  # 1 could not be checked
        rows = table_rows(issue)
        for item in payload["advisories"]:
            with self.subTest(id=item["id"]):
                mine = [r for r in rows if f"`{item['id']}`" in r]
                self.assertEqual(len(mine), 1, issue)
                self.assertIn(f"`{item['package']}`", mine[0])
                self.assertTrue(any(item["version"] in c for c in mine[0]), mine[0])
        lodash = next(r for r in rows if f"`{LODASH_ID}`" in r)
        self.assertTrue(any("4.17.21" in c for c in lodash), lodash)
        self.assertEqual(len(rows), len(payload["advisories"]) + 1, "header plus one per advisory")

    def test_SCHEDULED_AUDIT_AC03_no_fixed_version_says_none(self) -> None:
        # SCHEDULED-AUDIT-AC03: fixed version `none` when OSV gives none.
        payload = self.issue_payload(REQUESTS, fake_with({"PYSEC-2099-77": []}))
        row = next(r for r in table_rows(payload["issue"]) if "`PYSEC-2099-77`" in r)
        self.assertIn("none", [c.strip("`") for c in row])

    def test_SCHEDULED_AUDIT_AC03_cells_escaped(self) -> None:
        # SCHEDULED-AUDIT-AC03: `|` escaped and line breaks replaced by spaces.
        payload = self.issue_payload(REQUESTS, fake_with({"GHSA-pipe|x\ny": ["2.20.0"]}))
        issue = payload["issue"]
        self.assertIn("GHSA-pipe\\|x y", issue)
        line = next(x for x in issue.splitlines() if "GHSA-pipe" in x)
        self.assertIn("x y", line)

    def test_SCHEDULED_AUDIT_AC03_no_advisories_line(self) -> None:
        # SCHEDULED-AUDIT-AC03: no advisories gives `No known advisories.`; text mode prints it.
        payload = self.issue_payload({"a/requirements.txt": "flask==3.0.0\n"}, FakeOsv())
        self.assertIn("No known advisories.", payload["issue"].splitlines())
        with audit_tests.temp_dir() as tmp:
            root = audit_tests.write(tmp, {"a/requirements.txt": "flask==3.0.0\n"})
            code, out, _err = self.cli(root, "--issue", fake=FakeOsv())
        self.assertEqual(code, 0)
        self.assertIn("No known advisories.", out.splitlines())

    def test_SCHEDULED_AUDIT_AC03_exit_code_same_as_without_issue(self) -> None:
        # SCHEDULED-AUDIT-AC03: the exit code matches the run without --issue.
        mod = audit_tests.audit()

        def down(method: str, path: str, body: object | None) -> object:
            raise mod.OsvError("no route")

        def down_osv() -> object:
            return down

        cases: tuple[tuple[str, Callable[[], object]], ...] = (
            ("ok", FakeOsv),
            ("osv down", down_osv),
        )
        for name, fake in cases:
            with self.subTest(case=name), audit_tests.temp_dir() as tmp:
                root = audit_tests.write(tmp, audit_tests.PROJECT)
                plain, _o, _e = self.cli(root, "--json", fake=fake())
                with_issue, _o, err = self.cli(root, "--issue", "--json", fake=fake())
                self.assertNotEqual(with_issue, 2, f"--issue is not an option: {err}")
                self.assertEqual(with_issue, plain)

    def test_SCHEDULED_AUDIT_AC03_issue_with_sarif_is_a_usage_error(self) -> None:
        # SCHEDULED-AUDIT-AC03: --issue prints the issue text; with --sarif it is refused.
        with audit_tests.temp_dir() as tmp:
            root = audit_tests.write(tmp, audit_tests.PROJECT)
            (root / "in.json").write_text('{"findings": []}', encoding="utf-8")
            code, _out, err = self.cli(
                root, "--issue", "--sarif", "out.sarif", "--input", "in.json", fake=FakeOsv()
            )
            self.assertEqual(code, 2, err)
            self.assertIn("--issue and --sarif do not go together", err)
            self.assertFalse((root / "out.sarif").exists())

    def test_SCHEDULED_AUDIT_AC03_long_table_cut_with_more_line(self) -> None:
        # SCHEDULED-AUDIT-AC03: above 60,000 characters the table is cut.
        total = 2500
        ids = {f"GHSA-{n:04d}-xxxx-xxxxxxxxxxxxxxxxxxxx": ["2.20.0"] for n in range(total)}
        payload = self.issue_payload(REQUESTS, fake_with(ids))
        issue = payload["issue"]
        match = CUT_RE.search(issue)
        self.assertIsNotNone(match, issue[-300:])
        assert match is not None
        self.assertLessEqual(len(issue[: match.start()]), 60_000)
        self.assertLess(len(issue), 65_536)  # GitHub's issue body limit
        shown = sum(1 for vuln_id in ids if f"`{vuln_id}`" in issue)
        self.assertGreater(shown, 0)
        self.assertEqual(int(match.group(1)), total - shown)


class SetupOfferTests(init_tests.InitTestCase):
    """SCHEDULED-AUDIT-AC04: setup offers the schedule once."""

    def test_SCHEDULED_AUDIT_AC04_init_skill_asks_once_in_github_projects(self) -> None:
        # SCHEDULED-AUDIT-AC04: the skill and its portable copy hold the question and rules.
        for path in SKILLS:
            with self.subTest(skill=str(path.relative_to(REPO))):
                text = flat(path.read_text(encoding="utf-8"))
                self.assertIn(QUESTION, text)
                self.assertIn("specone init --audit-schedule", text)
                self.assertIn("specone init --no-audit-schedule", text)
                self.assertIn(".github", text)
                self.assertIn("origin", text)
                self.assertRegex(text, r"\[audit\]\s*`?\s*`?schedule")

    def test_SCHEDULED_AUDIT_AC04_no_audit_schedule_saves_the_answer(self) -> None:
        # SCHEDULED-AUDIT-AC04: --no-audit-schedule writes [audit] schedule = false.
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            code, payload = self.init(root, "--no-audit-schedule")
            self.assertEqual(code, 0, payload)
            self.assertIs(self.config(root).get("audit", {}).get("schedule"), False)
            self.assertFalse((root / WORKFLOW).exists())
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            self.init_ok(root)
            code, payload = self.init(root, "--no-audit-schedule")
            self.assertEqual(code, 0, payload)
            config = tomllib.loads((root / init_tests.CONFIG).read_text(encoding="utf-8"))
            self.assertIs(config.get("audit", {}).get("schedule"), False)

    def test_SCHEDULED_AUDIT_AC04_docs_say_how_and_the_60_day_pause(self) -> None:
        # SCHEDULED-AUDIT-AC04: docs/install.md and README name the option and the pause.
        for rel in ("docs/install.md", "README.md"):
            with self.subTest(doc=rel):
                text = flat((REPO / rel).read_text(encoding="utf-8"))
                self.assertIn("--audit-schedule", text)
                self.assertRegex(text, r"60[ -]days?")
                self.assertIn("paus", text.lower())

    def test_SCHEDULED_AUDIT_AC04_auto_setup_asks_no_ci_question(self) -> None:
        # SCHEDULED-AUDIT-AC04 (amended 2026-12-22): the automatic first-run setup
        # (init with `auto` from spec or fix) asks nothing about CI and ends with
        # one line naming the init skill for the CI checks.
        for path in SKILLS:
            with self.subTest(skill=str(path.relative_to(REPO))):
                auto_mode_checks(self, path)

    def test_SCHEDULED_AUDIT_AC04_direct_run_still_asks(self) -> None:
        # SCHEDULED-AUDIT-AC04 (amended 2026-12-22): a direct init run still asks
        # the weekly check question, with the pull request check in one batch.
        for path in SKILLS:
            with self.subTest(skill=str(path.relative_to(REPO))):
                direct = before_section(path.read_text(encoding="utf-8"), "Auto mode")
                self.assertIn(QUESTION, direct)
                self.assertIn("specone init --audit-schedule", direct)
                self.assertRegex(direct, re.compile(r"same batch", re.IGNORECASE))
