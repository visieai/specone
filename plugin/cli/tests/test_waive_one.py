"""Tests for WAIVE-ONE: one waive command with a reason type; help lists commands only.

AC01: `findings waive` and `/specone:waive` take a reason type and several
findings. AC02: the type is shown wherever a waiver is shown. AC03:
`findings accept` and `owner accept` are removed with a clear message. AC04:
old accepted findings load as accepted-risk waivers. AC05: skills and docs
name one waive command. AC06: help lists commands only. AC07: the guard
still refuses the old command.
"""

from __future__ import annotations

import io
import json
import os
import re
from pathlib import Path
from typing import Any
from unittest import mock

from specone import metrics
from specone import owner as owner_mod
from tests.flow_support import portable_skill_text, spec_rel
from tests.git_support import git
from tests.schema_check import check, load_schema
from tests.support import run_cli
from tests.test_human_only import bash, denied
from tests.test_owner_commands_cli import owner_env
from tests.test_skill_done import SPEC, DoneCase

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "plugin" / "skills"
PORTABLE = REPO / "plugin" / "cli" / "src" / "specone" / "templates" / "skills"
TYPES = ("false-positive", "accepted-risk", "wont-fix")
USAGE = "/specone:waive <ID> <finding>... <false-positive|accepted-risk|wont-fix> <reason>"


def flat(text: str) -> str:
    """Joins all whitespace, so wrapping and line endings do not matter."""
    return " ".join(text.split())


class WaiveCase(DoneCase):
    """DEMO in `verifying` with three open minor findings F1, F2, F3."""

    def setUp(self) -> None:
        self.build()
        items = [
            {
                "severity": "minor",
                "slug": f"slug-{n}",
                "file": "src/app.py",
                "line": 1,
                "ac": None,
                "summary": f"Problem {n}.",
                "evidence": "src/app.py:1",
                "verified": False,
            }
            for n in (1, 2, 3)
        ]
        path = self.root.parent / "many.json"
        path.write_text(json.dumps(items), encoding="utf-8")
        self.ok("findings", "add", SPEC, "--lens", "security", "--input", str(path))

    @property
    def sarif(self) -> Path:
        return self.root / spec_rel(SPEC, "review.sarif")

    def props(self) -> dict[str, dict[str, Any]]:
        data = json.loads(self.sarif.read_text("utf-8"))
        return {r["properties"]["id"]: r for r in data["runs"][0]["results"]}

    def owner(self, action: str, words: str, *extra: str) -> tuple[int, str, str]:
        with mock.patch.dict(os.environ, owner_env()):
            if not (self.root / ".git").exists():  # the owner's name is read from git
                git(self.root, "init", "-q", "-b", "main")
            with mock.patch("sys.stdin", io.StringIO(words)):
                return run_cli(["owner", action, "--root", str(self.root), *extra])

    def text(self, *argv: str) -> tuple[int, str, str]:
        return run_cli([*argv, "--root", str(self.root)])


class WaiveTypeAC01Test(WaiveCase):
    """WAIVE-ONE-AC01: a waiver has a reason type and may cover several findings."""

    def test_WAIVE_ONE_AC01_several_findings_one_type(self) -> None:
        payload = self.ok(
            "findings", "waive", SPEC, "F1", "F2", "--type", "wont-fix",
            "--by", "Ann", "--reason", "Old page goes away.",
        )  # fmt: skip
        self.assertEqual(check(payload, load_schema("findings-1")), [], payload)
        found = {f["id"]: f for f in payload["findings"]}
        for fid in ("F1", "F2"):
            self.assertEqual(found[fid]["status"], "waived")
            waiver = found[fid]["waiver"]
            self.assertEqual(
                (waiver["type"], waiver["reason"], waiver["by"]),
                ("wont-fix", "Old page goes away.", "Ann"),
            )
            self.assertTrue(waiver["at"])
            suppression = self.props()[fid]["suppressions"][0]
            self.assertEqual(suppression["properties"]["type"], "wont-fix")
            self.assertEqual(suppression["justification"], "Old page goes away.")
        self.assertEqual(found["F3"]["status"], "open")

    def test_WAIVE_ONE_AC01_schema_and_docs_name_type(self) -> None:
        schema = load_schema("findings-1")
        waiver = schema["properties"]["findings"]["items"]["properties"]["waiver"]
        self.assertEqual(waiver["properties"]["type"]["enum"], list(TYPES))
        self.assertIn("waiver.type", (REPO / "docs" / "cli-json.md").read_text("utf-8"))

    def test_WAIVE_ONE_AC01_bad_type_exits_2_writes_nothing(self) -> None:
        before = self.sarif.read_bytes()
        for extra in ((), ("--type", "Wont-fix"), ("--type", "other")):
            code, out, err = self.text(
                "findings", "waive", SPEC, "F1", *extra, "--by", "Ann", "--reason", "x"
            )
            self.assertEqual(code, 2, (extra, out, err))
            for name in TYPES:
                self.assertIn(name, out + err)
        self.assertEqual(self.sarif.read_bytes(), before)

    def test_WAIVE_ONE_AC01_owner_words_with_type(self) -> None:
        code, out, err = self.owner(
            "waive", f"{SPEC} F1 F2 false-positive it is a 'test' fixture\n"
        )
        self.assertEqual(code, 0, (out, err))
        props = self.props()
        for fid in ("F1", "F2"):
            waiver = props[fid]["properties"]["waiver"]
            self.assertEqual(waiver["type"], "false-positive")
            self.assertEqual(waiver["reason"], "it is a 'test' fixture")
        self.assertEqual(props["F3"]["properties"]["status"], "open")

    def test_WAIVE_ONE_AC01_owner_bad_words_show_usage(self) -> None:
        self.assertEqual(owner_mod.USAGES["waive"], USAGE)
        before = self.sarif.read_bytes()
        for words in (
            f"{SPEC} F1 because it is fine",  # no type word
            f"{SPEC} F1 False-Positive because",  # another letter case is no type
            f"{SPEC} false-positive because",  # no finding before it
            f"{SPEC} F1 wont-fix",  # no reason after it
        ):
            code, out, err = self.owner("waive", words)
            self.assertEqual(code, 2, (words, out, err))
            self.assertIn(USAGE, flat(out + err), words)
        self.assertEqual(self.sarif.read_bytes(), before)

    def test_WAIVE_ONE_AC01_all_or_nothing(self) -> None:
        self.ok("findings", "waive", SPEC, "F1", "--type", "wont-fix", "--by", "A", "--reason", "x")
        for bad in ("F1", "F9"):
            before = self.sarif.read_bytes()
            code, out, err = self.text(
                "findings", "waive", SPEC, "F2", bad, "--type", "wont-fix", "--by", "A",
                "--reason", "y",
            )  # fmt: skip
            self.assertEqual(code, 1, (out, err))
            self.assertIn(bad, out + err)
            self.assertEqual(self.sarif.read_bytes(), before)
        payload = self.ok(
            "findings", "waive", SPEC, "F2", "F2", "--type", "accepted-risk", "--by", "A",
            "--reason", "z",
        )  # fmt: skip
        self.assertEqual(sum(1 for f in payload["findings"] if f["status"] == "waived"), 2)

    def test_WAIVE_ONE_AC01_advisory_form_unchanged(self) -> None:
        self.assertEqual(owner_mod.ADVISORY_USAGE, "/specone:waive <advisory ID> <reason>")
        argv = owner_mod.waive_argv("GHSA-aaaa-bbbb-cccc not reachable", lambda _w: False)
        self.assertEqual(argv, ["audit", "waive", "GHSA-aaaa-bbbb-cccc", "--reason=not reachable"])


class WaiveShownAC02Test(WaiveCase):
    """WAIVE-ONE-AC02: the type is shown wherever a waiver is shown."""

    def waive_each(self) -> None:
        for fid, kind in zip(("F1", "F2", "F3"), TYPES, strict=True):
            self.ok(
                "findings", "waive", SPEC, fid, "--type", kind, "--by", "A", "--reason",
                f"reason {fid}",
            )  # fmt: skip

    def test_WAIVE_ONE_AC02_list_text_shows_type(self) -> None:
        self.waive_each()
        code, out, _err = self.text("findings", "list", SPEC)
        self.assertEqual(code, 0, out)
        for fid, kind in zip(("F1", "F2", "F3"), TYPES, strict=True):
            line = next(x for x in out.splitlines() if x.startswith(fid + " "))
            self.assertIn(kind, line)
            self.assertIn(f"reason {fid}", line)

    def test_WAIVE_ONE_AC02_metrics_counts_types(self) -> None:
        self.waive_each()
        payload = self.ok("metrics", "record", SPEC)
        self.assertEqual(check(payload, load_schema("metrics-1")), [], payload)
        found = payload["summary"]["findings"]
        self.assertEqual(found["by_status"], {"open": 0, "fixed": 0, "waived": 3})
        self.assertEqual(
            found["waived_by_type"],
            {"false-positive": 1, "accepted-risk": 1, "wont-fix": 1, "untyped": 0},
        )
        self.assertTrue(
            payload["review_text"].endswith(
                "open 0, fixed 0, waived 3. Waived: false-positive 1, accepted-risk 1, wont-fix 1."
            ),
            payload["review_text"],
        )

    def test_WAIVE_ONE_AC02_old_waiver_without_type_is_untyped(self) -> None:
        self.ok("findings", "waive", SPEC, "F1", "--type", "wont-fix", "--by", "A", "--reason", "r")
        self.ok("findings", "waive", SPEC, "F2", "--type", "wont-fix", "--by", "A", "--reason", "r")
        data = json.loads(self.sarif.read_text("utf-8"))
        props = data["runs"][0]["results"][1]["properties"]
        props["waiver"] = {"by": "Old", "at": "2026-01-02T00:00:00Z", "reason": "old"}
        self.sarif.write_text(json.dumps(data), encoding="utf-8")
        payload = self.ok("metrics", "record", SPEC)
        self.assertEqual(check(payload, load_schema("metrics-1")), [], payload)
        found = payload["summary"]["findings"]
        self.assertEqual(
            found["waived_by_type"],
            {"false-positive": 0, "accepted-risk": 0, "wont-fix": 1, "untyped": 1},
        )
        self.assertEqual(sum(found["waived_by_type"].values()), found["by_status"]["waived"])
        self.assertTrue(
            payload["review_text"].endswith(
                "waived 2. Waived: false-positive 0, accepted-risk 0, wont-fix 1, untyped 1."
            ),
            payload["review_text"],
        )
        code, out, _err = self.text("findings", "list", SPEC)
        self.assertEqual(code, 0, out)
        line = next(x for x in out.splitlines() if x.startswith("F2 "))
        self.assertIn("(untyped)", line)

    def test_WAIVE_ONE_AC02_no_waived_part_at_zero(self) -> None:
        summary = {
            "findings": {
                "by_severity": {"blocker": 0, "major": 0, "minor": 1, "nit": 0},
                "by_lens": {"task": 1},
                "by_status": {"open": 1, "fixed": 0, "waived": 0},
                "waived_by_type": {"false-positive": 0, "accepted-risk": 0, "wont-fix": 0},
            }
        }
        self.assertTrue(metrics.review_text(summary).endswith("open 1, fixed 0, waived 0."))

    def test_WAIVE_ONE_AC02_schema_and_done_skill(self) -> None:
        schema = json.dumps(load_schema("metrics-1"))
        self.assertIn("waived_by_type", schema)
        status = load_schema("metrics-1")["properties"]["summary"]["properties"]["findings"][
            "properties"
        ]["by_status"]
        self.assertIn("accepted", status["properties"])
        self.assertNotIn("accepted", status["required"])
        done = flat((SKILLS / "done" / "SKILL.md").read_text("utf-8"))
        section = done[done.index("`## Waivers`") :][:300]
        self.assertIn("type", section)


class AcceptRemovedAC03Test(WaiveCase):
    """WAIVE-ONE-AC03: accept is removed with a clear message."""

    def test_WAIVE_ONE_AC03_findings_accept_exits_2(self) -> None:
        before = self.sarif.read_bytes()
        code, out, err = self.text("findings", "accept", SPEC, "F1", "F2")
        self.assertEqual(code, 2, (out, err))
        self.assertIn("removed", out + err)
        self.assertIn(
            f"specone findings waive {SPEC} F1 F2 --type accepted-risk --reason <text>", out + err
        )
        self.assertEqual(self.sarif.read_bytes(), before)

    def test_WAIVE_ONE_AC03_owner_accept_exits_2(self) -> None:
        before = self.sarif.read_bytes()
        code, out, err = self.owner("accept", f"{SPEC} F1\n")
        self.assertEqual(code, 2, (out, err))
        self.assertIn(f"/specone:waive {SPEC} F1 accepted-risk <reason>", out + err)
        self.assertEqual(self.sarif.read_bytes(), before)

    def test_WAIVE_ONE_AC03_help_and_steps_never_name_accept(self) -> None:
        for argv in (["findings", "--help"], ["--help"], ["owner", "--help"]):
            _code, out, err = run_cli(argv)
            self.assertIsNone(re.search(r"\baccept\b|/specone:accept", out + err), argv)
        self.add_finding_major()
        _code, payload = self.cli("state", "set", SPEC, "done", "--by", "specone", "--note", "x")
        majors = [r for r in payload.get("refusals", []) if r["code"] == "open_majors"]
        self.assertTrue(majors, payload)
        self.assertNotIn("accept", majors[0]["message"])
        self.assertIn(f"specone findings waive {SPEC} F1 --type", majors[0]["message"])

    def add_finding_major(self) -> None:
        data = json.loads(self.sarif.read_text("utf-8"))
        data["runs"][0]["results"][0]["properties"]["severity"] = "major"
        self.sarif.write_text(json.dumps(data), encoding="utf-8")

    def test_WAIVE_ONE_AC03_next_blocker_names_waive_with_type(self) -> None:
        data = json.loads(self.sarif.read_text("utf-8"))
        data["runs"][0]["results"][0]["properties"]["severity"] = "blocker"
        self.sarif.write_text(json.dumps(data), encoding="utf-8")
        payload = self.ok("next", SPEC)
        self.assertEqual(
            payload["cli_command"],
            f"specone findings waive {SPEC} F1 --type <type> --reason <text>",
        )
        self.assertNotIn("accept", json.dumps(payload))


class OldAcceptedAC04Test(WaiveCase):
    """WAIVE-ONE-AC04: old accepted findings load as accepted-risk waivers."""

    def make_old(self, acceptance: object) -> None:
        data = json.loads(self.sarif.read_text("utf-8"))
        props = data["runs"][0]["results"][0]["properties"]
        props.update(status="accepted", acceptance=acceptance, waiver=None, severity="blocker")
        self.sarif.write_text(json.dumps(data), encoding="utf-8")

    def test_WAIVE_ONE_AC04_reads_as_waived(self) -> None:
        self.make_old({"by": "Old", "at": "2026-01-02T00:00:00Z"})
        payload = self.ok("findings", "list", SPEC)
        first = payload["findings"][0]
        self.assertEqual(first["status"], "waived")
        self.assertEqual(
            first["waiver"],
            {
                "by": "Old",
                "at": "2026-01-02T00:00:00Z",
                "type": "accepted-risk",
                "reason": "accepted in review",
            },
        )
        self.assertEqual(payload["open_blockers"], [])
        summary = self.ok("metrics", "record", SPEC)["summary"]["findings"]
        self.assertEqual(summary["by_status"]["waived"], 1)
        self.assertEqual(summary["waived_by_type"]["accepted-risk"], 1)
        code, out, err = self.text(
            "findings", "waive", SPEC, "F1", "--type", "wont-fix", "--by", "A", "--reason", "x"
        )
        self.assertEqual(code, 1, (out, err))
        self.assertIn("F1", out + err)

    def test_WAIVE_ONE_AC04_next_write_stores_waived_form(self) -> None:
        self.make_old({"by": "Old", "at": "2026-01-02T00:00:00Z"})
        before = self.props()["F1"]["properties"]
        self.ok("findings", "waive", SPEC, "F2", "--type", "wont-fix", "--by", "A", "--reason", "x")
        after = self.props()["F1"]["properties"]
        self.assertEqual(after["status"], "waived")
        self.assertEqual(after["waiver"]["type"], "accepted-risk")
        self.assertNotIn("acceptance", after)
        rest = ("status", "acceptance", "waiver")
        self.assertEqual(
            {k: v for k, v in before.items() if k not in rest},
            {k: v for k, v in after.items() if k not in rest},
        )

    def test_WAIVE_ONE_AC04_open_with_null_acceptance_lists_valid(self) -> None:
        data = json.loads(self.sarif.read_text("utf-8"))
        data["runs"][0]["results"][0]["properties"]["acceptance"] = None
        self.sarif.write_text(json.dumps(data), encoding="utf-8")
        payload = self.ok("findings", "list", SPEC)
        self.assertEqual(check(payload, load_schema("findings-1")), [], payload)
        self.assertEqual(payload["findings"][0]["status"], "open")
        self.assertNotIn("acceptance", payload["findings"][0])

    def test_WAIVE_ONE_AC04_broken_acceptance_clean_error(self) -> None:
        self.make_old("not an object")
        code, out, err = self.text("findings", "list", SPEC)
        self.assertEqual(code, 1, (out, err))
        self.assertIn("not a SARIF file written by specone", out + err)
        self.assertNotIn("Traceback", out + err)


def user_texts() -> dict[str, str]:
    """Every skill file, portable copy and user doc AC05 names."""
    paths = [*SKILLS.rglob("*.md"), *PORTABLE.rglob("*.md")]
    paths += [REPO / "README.md", REPO / "docs" / "guide.md", REPO / "docs" / "cli-json.md"]
    return {str(p.relative_to(REPO)): p.read_text("utf-8") for p in paths}


class SkillsDocsAC05Test(DoneCase):
    """WAIVE-ONE-AC05: skills and docs name one waive command with three types."""

    def test_WAIVE_ONE_AC05_two_owner_skills(self) -> None:
        self.assertFalse((SKILLS / "accept").exists())
        owners = sorted(
            p.parent.name
            for p in SKILLS.glob("*/SKILL.md")
            if "disable-model-invocation: true" in p.read_text("utf-8")
        )
        self.assertEqual(owners, ["approve", "waive"])

    def test_WAIVE_ONE_AC05_no_accept_command_named(self) -> None:
        for name, text in user_texts().items():
            self.assertNotIn("/specone:accept", text, name)
            for line in flat(text).split(". "):
                if "findings accept" in line or "owner accept" in line:
                    self.assertIn("removed", line, (name, line))

    def test_WAIVE_ONE_AC05_waive_skill_hint_and_types(self) -> None:
        text = (SKILLS / "waive" / "SKILL.md").read_text("utf-8")
        hint = (
            'argument-hint: "<ID> <finding>... <false-positive|accepted-risk|wont-fix> '
            '<reason> | <advisory ID> <reason>"'
        )
        self.assertIn(hint, text)
        body = flat(text)
        for words in (
            "`false-positive` (the finding is wrong)",
            "`accepted-risk` (it is real, and we accept the risk)",
            "`wont-fix` (it is real, and we will not fix it)",
        ):
            self.assertIn(words, body)

    def test_WAIVE_ONE_AC05_why_not_fix_asks_type_and_reason(self) -> None:
        question = (
            "Why not fix <id>? Type false-positive, accepted-risk or wont-fix, then the reason."
        )
        copies = [*SKILLS.glob("*/questions.md"), *PORTABLE.glob("*/questions.md")]
        self.assertTrue(copies)
        for path in copies:
            text = flat(path.read_text("utf-8").replace("\r\n", "\n"))
            self.assertIn(question, text, path)
            self.assertIn("`<ID>: <type> <reason>`", text, path)
        for findings in (
            SKILLS / "review" / "findings.md",
            PORTABLE / "specone-review" / "findings.md",
        ):
            text = flat(findings.read_text("utf-8"))
            self.assertIn("<ID> <id> <type> <their reason>", text, findings)
            self.assertIn('--type <type> --reason "<their reason>"', text, findings)


class HelpAC06Test(DoneCase):
    """WAIVE-ONE-AC06: help lists commands; status keeps the next step."""

    DESCRIPTION = (
        "description: List Specone's main commands. Use when the user asks what Specone can "
        "do or asks to see all CLI commands."
    )

    def copies(self) -> dict[str, tuple[str, str]]:
        plugin = (SKILLS / "help" / "SKILL.md").read_text("utf-8")
        return {
            "plugin": (plugin, "`/specone:status`"),
            "portable": (portable_skill_text("help"), "`specone-status`"),
        }

    def test_WAIVE_ONE_AC06_help_lists_commands_only(self) -> None:
        for name, (text, status) in self.copies().items():
            text = text.replace("\r\n", "\n")
            self.assertIn(self.DESCRIPTION, text, name)
            self.assertNotIn("Run `specone next", text, name)
            self.assertNotIn("## Tell the human the next step", text, name)
            self.assertNotIn("end every reply with exactly one `Next:` line", flat(text), name)
            for line in text.splitlines():
                self.assertFalse(line.strip().startswith("Next:"), (name, line))
            self.assertIn(f"See what to do next: {status}", flat(text), name)
            self.assertIn("/specone:spec <idea>" if name == "plugin" else "specone-spec", text)

    def test_WAIVE_ONE_AC06_status_keeps_one_next(self) -> None:
        text = flat((SKILLS / "status" / "SKILL.md").read_text("utf-8"))
        self.assertIn("exactly one `Next:` line", text)


class GuardAC07Test(DoneCase):
    """WAIVE-ONE-AC07: the guard still refuses the old command."""

    def test_WAIVE_ONE_AC07_accept_denied_names_waive(self) -> None:
        for command in (
            "specone findings accept DEMO F1 --json",
            "python3 -m specone owner accept",
            ".specone/bin/specone owner accept <<'E'\nDEMO F1\nE",
        ):
            refused, reason = denied(bash(command))
            self.assertTrue(refused, command)
            self.assertIn(USAGE, reason, command)
            self.assertNotIn("/specone:accept", reason, command)

    def test_WAIVE_ONE_AC07_other_rules_unchanged(self) -> None:
        refused, reason = denied(bash("specone approve DEMO"))
        self.assertTrue(refused)
        self.assertIn("/specone:approve", reason)
