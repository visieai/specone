"""Tests for EARLY-SYNC: the spec sync runs right after green and is reused.

AC01: `findings scope --full` gives `sync_reuse`, true while no own file and
no AC changed since the recorded clean sync's commit (REVIEW-REUSE's rule).
AC02: `findings synced` records a clean sync (`last_sync`). AC03: the review
step starts the sync agent. AC04: verify reuses a clean sync.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tests.flow_support import spec_md, spec_rel, state_file, write_state
from tests.git_support import git
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli
from tests.test_flow_trim import section, skill_copies
from tests.test_full_diff import FullDiffCase
from tests.test_workflow import SPEC

SYNCED_CALL = "`specone findings synced <ID> --json`"


class SyncCase(FullDiffCase):
    """DEMO on `feat/demo` with `code: [src/a.py]` and `tests: [tests/t.py]`."""

    def entries(self, root: Path, extra: str = "code: [src/a.py]\ntests: [tests/t.py]\n") -> None:
        path = root / spec_rel(SPEC)
        text = path.read_text("utf-8")
        path.write_text(text.replace("owner: tester\n", f"owner: tester\n{extra}", 1), "utf-8")
        self.commit(root, {}, "entries")

    def setup_branch(self, extra: str | None = None) -> Path:
        root = self.branch()
        if extra is None:
            self.entries(root)
        elif extra:
            self.entries(root, extra)
        self.commit(root, {"src/a.py": "x = 10\n", "src/b.py": "y = 10\n"}, "feat(DEMO): work")
        return root

    def scope_ok(self, root: Path) -> dict[str, Any]:
        code, payload = self.full(root)
        self.assertEqual(code, 0, payload)
        self.assertIn("sync_reuse", payload)
        return payload

    def state_bytes(self, root: Path) -> bytes | None:
        path = state_file(root, SPEC)
        return path.read_bytes() if path.exists() else None

    def synced(self, root: Path) -> dict[str, Any]:
        code, payload = self.cli(root, "findings", "synced", SPEC)
        self.assertEqual(code, 0, payload)
        return payload

    def last_sync(self, root: Path) -> dict[str, Any]:
        last: dict[str, Any] = json.loads(state_file(root, SPEC).read_text("utf-8"))["last_sync"]
        return last


class SyncReuseAC01Test(SyncCase):
    """EARLY-SYNC-AC01: when `sync_reuse` is true."""

    def test_EARLY_SYNC_AC01_false_without_last_sync(self) -> None:
        # EARLY-SYNC-AC01: no recorded clean sync, no reuse; the result follows the schema.
        root = self.setup_branch()
        payload = self.scope_ok(root)
        self.assertIs(payload["sync_reuse"], False)
        self.assertEqual(check(payload, load_schema("findings-scope-1")), [], payload)

    def test_EARLY_SYNC_AC01_reuse_survives_other_spec_commit(self) -> None:
        # EARLY-SYNC-AC01: another spec's commit on the shared branch keeps reuse.
        root = self.setup_branch()
        self.synced(root)
        self.assertIs(self.scope_ok(root)["sync_reuse"], True)
        self.commit(
            root,
            {"src/b.py": "y = 12\n", "specs/features/other/spec.md": "other\n"},
            "feat(OTHER): its work",
        )
        self.assertIs(self.scope_ok(root)["sync_reuse"], True)

    def test_EARLY_SYNC_AC01_own_file_change_clears_reuse(self) -> None:
        # EARLY-SYNC-AC01: any change in the spec's own files, committed or not.
        cases = {
            "uncommitted code": ("src/a.py", False),
            "committed test": ("tests/t.py", True),
            "own folder": (spec_rel(SPEC, "notes.txt"), True),
        }
        for name, (rel, commit) in cases.items():
            with self.subTest(case=name):
                root = self.setup_branch()
                self.synced(root)
                if commit:
                    self.commit(root, {rel: "changed = 1\n"})
                else:
                    (root / rel).write_text("x = 13\n", encoding="utf-8")
                self.assertIs(self.scope_ok(root)["sync_reuse"], False, name)

    def test_EARLY_SYNC_AC01_ac_change_clears_reuse(self) -> None:
        # EARLY-SYNC-AC01: an AC change (an amend after a mismatch).
        root = self.setup_branch()
        self.synced(root)
        path = root / spec_rel(SPEC)
        text = path.read_text("utf-8")
        path.write_text(text.replace("it works", "it works well", 1), "utf-8")
        self.commit(root, {}, "docs(DEMO): amend")
        self.assertIs(self.scope_ok(root)["sync_reuse"], False)

    def test_EARLY_SYNC_AC01_other_sections_keep_reuse(self) -> None:
        # EARLY-SYNC-AC01, Constraints: edits outside the ACs and tests keep reuse.
        root = self.setup_branch()
        self.synced(root)
        path = root / spec_rel(SPEC)
        text = path.read_text("utf-8")
        path.write_text(text.replace("Why this exists.", "Why this exists now."), "utf-8")
        self.commit(root, {}, "docs(DEMO): purpose")
        self.assertIs(self.scope_ok(root)["sync_reuse"], True)

    def test_EARLY_SYNC_AC01_no_entries_reuse_only_when_nothing_changed(self) -> None:
        # EARLY-SYNC-AC01, Constraints: no `code` and no `tests`: as REVIEW-REUSE.
        root = self.setup_branch("")
        self.synced(root)
        self.assertIs(self.scope_ok(root)["sync_reuse"], True)
        self.commit(root, {"src/b.py": "y = 20\n"})
        self.assertIs(self.scope_ok(root)["sync_reuse"], False)

    def test_EARLY_SYNC_AC01_failed_diff_clears_reuse(self) -> None:
        # EARLY-SYNC-AC01: a `last_sync` commit git cannot diff from never reuses.
        root = self.setup_branch()
        self.synced(root)
        record = self.last_sync(root)
        for commit in ("0" * 40, "--output=x"):
            with self.subTest(commit=commit):
                state = json.loads(state_file(root, SPEC).read_text("utf-8"))
                state["last_sync"] = {**record, "commit": commit}
                state_file(root, SPEC).write_text(json.dumps(state), "utf-8")
                self.assertIs(self.scope_ok(root)["sync_reuse"], False)

    def test_EARLY_SYNC_AC01_schema_has_sync_reuse_and_no_hash(self) -> None:
        # EARLY-SYNC-AC01: the schema requires `sync_reuse`; no diff hash is reported.
        schema = load_schema("findings-scope-1")
        self.assertIn("sync_reuse", schema["properties"])
        self.assertIn("sync_reuse", schema["required"])
        self.assertNotIn("diff_sha256", schema["properties"])


class SyncedAC02Test(SyncCase):
    """EARLY-SYNC-AC02: `findings synced` records only a clean sync."""

    def test_EARLY_SYNC_AC02_records_last_sync(self) -> None:
        # EARLY-SYNC-AC02: commit = HEAD, the AC hash and the time; review.sarif untouched.
        root = self.setup_branch()
        sarif = root / spec_rel(SPEC, "review.sarif")
        before = sarif.read_bytes() if sarif.exists() else None
        payload = self.synced(root)
        last = self.last_sync(root)
        self.assertEqual(last["commit"], git(root, "rev-parse", "HEAD").strip())
        self.assertRegex(last["ac_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(last["at"], r"^\d{4}-\d{2}-\d{2}T")
        self.assertNotIn("diff_sha256", last)
        self.assertEqual(sarif.read_bytes() if sarif.exists() else None, before)
        self.assertIs(self.scope_ok(root)["sync_reuse"], True)
        self.assertEqual(payload["last_sync"], last)
        self.assertEqual(check(payload, load_schema("findings-sync-1")), [], payload)
        code, state = self.cli(root, "state", "get", SPEC)
        self.assertEqual(code, 0, state)
        self.assertEqual(check(state, load_schema("state-1")), [], state)

    def test_EARLY_SYNC_AC02_text_says_recorded(self) -> None:
        # EARLY-SYNC-AC02: the record says so; the next full scope says reused.
        root = self.setup_branch()
        code, out, _err = run_cli(["--root", str(root), "findings", "synced", SPEC])
        self.assertEqual(code, 0, out)
        self.assertIn("clean spec sync recorded", out)
        code, out, _err = run_cli(["--root", str(root), "findings", "scope", SPEC, "--full"])
        self.assertEqual(code, 0, out)
        self.assertIn("spec sync reused (no change since the clean sync)", out)

    def test_EARLY_SYNC_AC02_refuses_uncommitted_own_files(self) -> None:
        # EARLY-SYNC-AC02: exit 1 naming the reason; nothing written.
        cases = {"code": "src/a.py", "test": "tests/t.py", "own folder": spec_rel(SPEC, "x.txt")}
        for name, rel in cases.items():
            with self.subTest(case=name):
                root = self.setup_branch()
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("x = 14\n", encoding="utf-8")
                before = self.state_bytes(root)
                code, payload = self.cli(root, "findings", "synced", SPEC)
                self.assertEqual(code, 1, payload)
                self.assertIn("uncommitted", json.dumps(payload))
                self.assertEqual(self.state_bytes(root), before)

    def test_EARLY_SYNC_AC02_other_uncommitted_file_still_records(self) -> None:
        # EARLY-SYNC-AC02: an uncommitted file outside the spec's own files does not block.
        root = self.setup_branch()
        (root / "src" / "b.py").write_text("y = 30\n", encoding="utf-8")
        self.synced(root)
        self.assertIn("last_sync", json.loads(state_file(root, SPEC).read_text("utf-8")))

    def test_EARLY_SYNC_AC02_refuses_without_a_commit(self) -> None:
        # EARLY-SYNC-AC02: no commit: exit 1 naming the reason; nothing written.
        root = make_project(self.tmp(), {spec_rel(SPEC): spec_md(SPEC)})
        git(root, "init", "-q", "-b", "main")
        write_state(root, SPEC, state="reviewing")
        before = self.state_bytes(root)
        code, payload = self.cli(root, "findings", "synced", SPEC)
        self.assertEqual(code, 1, payload)
        self.assertIn("no commit", json.dumps(payload))
        self.assertEqual(self.state_bytes(root), before)

    def test_EARLY_SYNC_AC02_state_schema_has_last_sync(self) -> None:
        # EARLY-SYNC-AC02: `last_sync` follows state-1, with no diff hash.
        prop = load_schema("state-1")["properties"]["last_sync"]
        for name in ("ac_sha256", "commit", "at"):
            with self.subTest(field=name):
                self.assertIn(name, prop["properties"])
        self.assertNotIn("diff_sha256", prop["properties"])


def review_text() -> dict[str, str]:
    """The review skill's SKILL.md plus findings.md, plugin and portable copy."""
    main = skill_copies("review")
    parts = skill_copies("review", "findings.md")
    return {name: main[name] + " " + parts[name] for name in main}


class ReviewSyncAC03Test(FullDiffCase):
    """EARLY-SYNC-AC03: the review step runs the sync right after green."""

    def test_EARLY_SYNC_AC03_starts_sync_agent(self) -> None:
        # EARLY-SYNC-AC03: the full scope, `sync_reuse`, a fresh sync-mode agent
        # with only the spec path, ACs and full diff, in the reviewers' message.
        for name, text in review_text().items():
            with self.subTest(copy=name):
                self.assertEqual(len(skill_copies("review")), 2)
                low = text.lower()
                for needle in (
                    "`specone findings scope <ID> --full --json`",
                    "`sync_reuse`",
                    "`specone:reviewer-spec-compliance`",
                    "sync mode",
                    "same message as the reviewers",
                    "`reuse` true never skips the sync",
                    "inline after the two lenses",
                ):
                    self.assertIn(needle, text)
                self.assertIn("one line", low)

    def test_EARLY_SYNC_AC03_failure_paths(self) -> None:
        # EARLY-SYNC-AC03: no base, a non-clean result, a refused record.
        for name, text in review_text().items():
            with self.subTest(copy=name):
                for needle in (
                    '"spec sync deferred to verify: <error>"',
                    SYNCED_CALL,
                    "empty `mismatches` list",
                    "**Blocked and handoff**",
                    "records nothing",
                    "not repeated in this round",
                    '"no code change found for the ACs"',
                ):
                    self.assertIn(needle, text)

    def test_EARLY_SYNC_AC03_mismatch_choices_and_order(self) -> None:
        # EARLY-SYNC-AC03: the owner's choice, asked with the review's questions,
        # recorded with --step review; "change the spec" wins; one move otherwise.
        for name, text in review_text().items():
            with self.subTest(copy=name):
                for needle in (
                    "**Mismatches**",
                    "--step review",
                    "change the code",
                    "change the spec",
                    "`spec_review`",
                    "`blocked`",
                    "review fixes <ids>; spec sync: <refs>",
                    "stay open findings",
                    "same file and line",
                ):
                    self.assertIn(needle, text)
                # The portable copy names the command as the skill `specone-spec`.
                spec_cmd = "`/specone:spec <ID>`" if name == "plugin" else "`specone-spec <ID>`"
                self.assertIn(spec_cmd, text)


class VerifyReuseAC04Test(FullDiffCase):
    """EARLY-SYNC-AC04: verify reuses a clean sync."""

    def test_EARLY_SYNC_AC04_skip_only_on_sync_reuse(self) -> None:
        # EARLY-SYNC-AC04
        for name, text in skill_copies("verify").items():
            with self.subTest(copy=name):
                sync = section(text, "**Spec sync", "**Pass")
                self.assertTrue(sync, "verify spec sync step missing")
                self.assertIn("`sync_reuse`", sync)
                self.assertIn('"spec sync reused (no change since the clean sync)"', sync)
                self.assertIn(SYNCED_CALL, sync)
                # The old skip rule is gone: no `reuse`, `base_from` or open-findings test.
                self.assertNotIn("`reuse` true", sync)
                self.assertNotIn("base_from", sync)
                self.assertNotIn("spec-compliance finding", sync)
