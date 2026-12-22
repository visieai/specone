"""Tests for EARLY-SYNC: the spec sync runs right after green and is reused.

AC01: `findings scope --full` gives `diff_sha256` (the own-file part of the
full diff) and `sync_reuse`. AC02: `--synced <sha>` records a clean sync.
AC03: the review step starts the sync agent. AC04: verify reuses a clean
sync.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from tests.flow_support import spec_rel, state_file
from tests.git_support import git
from tests.schema_check import check, load_schema
from tests.support import run_cli
from tests.test_flow_trim import section, skill_copies
from tests.test_full_diff import SECRET_LINE, FullDiffCase
from tests.test_workflow import SPEC

SYNCED_CALL = "`specone findings scope <ID> --full --synced <diff_sha256> --json`"


def own_part(diff_text: str, files: set[str]) -> str:
    """The sections of a unified diff that belong to the given files, in order."""
    chunks = diff_text.split("diff --git ")
    kept = []
    for chunk in chunks[1:]:
        header = chunk.split("\n", 1)[0]
        name = header.split(" b/", 1)[-1]
        if name in files:
            kept.append("diff --git " + chunk)
    return "".join(kept)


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

    def scope_ok(self, root: Path, *extra: str) -> dict[str, Any]:
        code, payload = self.full(root, *extra)
        self.assertEqual(code, 0, payload)
        self.assertIn("diff_sha256", payload)
        self.assertIn("sync_reuse", payload)
        return payload

    def state_bytes(self, root: Path) -> bytes | None:
        path = state_file(root, SPEC)
        return path.read_bytes() if path.exists() else None

    def synced(self, root: Path) -> dict[str, Any]:
        sha = self.scope_ok(root)["diff_sha256"]
        self.assertIsNotNone(sha)
        return self.scope_ok(root, "--synced", sha)


class DiffHashAC01Test(SyncCase):
    """EARLY-SYNC-AC01: `diff_sha256` is the hash of the own-file part."""

    def test_EARLY_SYNC_AC01_hash_of_own_file_part(self) -> None:
        # EARLY-SYNC-AC01: only src/a.py (a `code` entry) counts, not src/b.py.
        root = self.setup_branch()
        payload = self.scope_ok(root)
        text = (root / payload["diff_file"]).read_text("utf-8")
        self.assertIn("src/b.py", text)
        part = own_part(text, {"src/a.py"})
        self.assertIn("x = 10", part)
        self.assertNotIn("y = 10", part)
        self.assertEqual(payload["diff_sha256"], hashlib.sha256(part.encode()).hexdigest())
        self.assertIs(payload["sync_reuse"], False)  # no last_sync yet
        self.assertEqual(check(payload, load_schema("findings-scope-1")), [], payload)

    def test_EARLY_SYNC_AC01_no_entries_hash_whole_diff(self) -> None:
        # EARLY-SYNC-AC01, Constraints: no `code` and no `tests` hashes the whole full diff.
        root = self.setup_branch("")
        payload = self.scope_ok(root)
        text = (root / payload["diff_file"]).read_bytes()
        self.assertEqual(payload["diff_sha256"], hashlib.sha256(text).hexdigest())

    def test_EARLY_SYNC_AC01_null_without_diff_or_own_part(self) -> None:
        # EARLY-SYNC-AC01: null when `diff_file` is null or the own part is empty.
        root = self.branch()
        self.entries(root)
        self.commit(root, {".env.local": SECRET_LINE + "\n"})
        payload = self.scope_ok(root)
        self.assertIsNone(payload["diff_file"])
        self.assertIsNone(payload["diff_sha256"])
        self.assertIs(payload["sync_reuse"], False)
        self.commit(root, {"src/b.py": "y = 11\n"})
        payload = self.scope_ok(root)
        self.assertIsNotNone(payload["diff_file"])
        self.assertIsNone(payload["diff_sha256"])
        self.assertIs(payload["sync_reuse"], False)


class SyncReuseAC01Test(SyncCase):
    """EARLY-SYNC-AC01: when `sync_reuse` is true."""

    def test_EARLY_SYNC_AC01_reuse_survives_other_spec_commit(self) -> None:
        # EARLY-SYNC-AC01: another spec's commit on the shared branch keeps reuse.
        root = self.setup_branch()
        self.assertIs(self.synced(root)["sync_reuse"], True)
        self.assertIs(self.scope_ok(root)["sync_reuse"], True)
        self.commit(
            root,
            {"src/b.py": "y = 12\n", "specs/features/other/spec.md": "other\n"},
            "feat(OTHER): its work",
        )
        self.assertIs(self.scope_ok(root)["sync_reuse"], True)

    def test_EARLY_SYNC_AC01_own_file_change_clears_reuse(self) -> None:
        # EARLY-SYNC-AC01: any change in the spec's own files.
        root = self.setup_branch()
        self.synced(root)
        (root / "src" / "a.py").write_text("x = 13\n", encoding="utf-8")  # uncommitted counts
        self.assertIs(self.scope_ok(root)["sync_reuse"], False)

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

    def test_EARLY_SYNC_AC01_schema_has_both_fields(self) -> None:
        # EARLY-SYNC-AC01: the schema names both fields and requires them.
        schema = load_schema("findings-scope-1")
        for name in ("diff_sha256", "sync_reuse"):
            with self.subTest(field=name):
                self.assertIn(name, schema["properties"])
                self.assertIn(name, schema["required"])


class SyncedAC02Test(SyncCase):
    """EARLY-SYNC-AC02: `--synced` records only a clean sync of the current diff."""

    def test_EARLY_SYNC_AC02_records_last_sync(self) -> None:
        # EARLY-SYNC-AC02
        root = self.setup_branch()
        sha = self.scope_ok(root)["diff_sha256"]
        payload = self.scope_ok(root, "--synced", sha)
        self.assertIs(payload["sync_reuse"], True)
        last = json.loads(state_file(root, SPEC).read_text("utf-8"))["last_sync"]
        self.assertEqual(last["diff_sha256"], sha)
        self.assertEqual(last["commit"], git(root, "rev-parse", "HEAD").strip())
        self.assertRegex(last["ac_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(last["at"], r"^\d{4}-\d{2}-\d{2}T")
        code, state = self.cli(root, "state", "get", SPEC)
        self.assertEqual(code, 0, state)
        self.assertEqual(check(state, load_schema("state-1")), [], state)

    def test_EARLY_SYNC_AC02_text_says_recorded_not_reused(self) -> None:
        # EARLY-SYNC-AC02: the call that records the sync does not claim a reuse.
        root = self.setup_branch()
        sha = self.scope_ok(root)["diff_sha256"]
        args = ["--root", str(root), "findings", "scope", SPEC, "--full"]
        code, out, _err = run_cli([*args, "--synced", sha])
        self.assertEqual(code, 0, out)
        self.assertIn("clean spec sync recorded", out)
        self.assertNotIn("spec sync reused", out)
        code, out, _err = run_cli(args)
        self.assertEqual(code, 0, out)
        self.assertIn("spec sync reused (no change since the clean sync)", out)

    def test_EARLY_SYNC_AC02_refuses_stale_null_or_bad_hash(self) -> None:
        # EARLY-SYNC-AC02: exit 1 naming the reason; nothing written.
        root = self.setup_branch()
        sha = self.scope_ok(root)["diff_sha256"]
        (root / "src" / "a.py").write_text("x = 14\n", encoding="utf-8")  # the diff moved on
        for given, reason in ((sha, "differs"), ("zz" * 32, "64 hex"), ("abc", "64 hex")):
            with self.subTest(given=given):
                before = self.state_bytes(root)
                code, payload = self.full(root, "--synced", given)
                self.assertEqual(code, 1, payload)
                self.assertIn(reason, json.dumps(payload))
                self.assertEqual(self.state_bytes(root), before)

    def test_EARLY_SYNC_AC02_refuses_null_hash(self) -> None:
        # EARLY-SYNC-AC02: a null `diff_sha256` records nothing.
        root = self.branch()
        self.entries(root)
        self.commit(root, {"src/b.py": "y = 15\n"})
        before = self.state_bytes(root)
        code, payload = self.full(root, "--synced", "a" * 64)
        self.assertEqual(code, 1, payload)
        self.assertIn("null", json.dumps(payload))
        self.assertEqual(self.state_bytes(root), before)

    def test_EARLY_SYNC_AC02_usage_errors(self) -> None:
        # EARLY-SYNC-AC02: without --full exit 2 naming both; with --base or
        # --task, FULL-DIFF-AC03.
        root = self.setup_branch()
        before = self.state_bytes(root)
        code, payload = self.cli(root, "findings", "scope", SPEC, "--synced", "a" * 64)
        self.assertEqual(code, 2, payload)
        text = json.dumps(payload)
        self.assertIn("--synced", text)
        self.assertIn("--full", text)
        for extra in (("--base", "main"), ("--task", "1.1")):
            with self.subTest(extra=extra):
                code, payload = self.full(root, "--synced", "a" * 64, *extra)
                self.assertEqual(code, 2, payload)
                self.assertIn(extra[0], json.dumps(payload))
        self.assertEqual(self.state_bytes(root), before)

    def test_EARLY_SYNC_AC02_state_schema_has_last_sync(self) -> None:
        # EARLY-SYNC-AC02: `last_sync` follows state-1.
        props = load_schema("state-1")["properties"]
        self.assertIn("last_sync", props)
        prop = props["last_sync"]
        for name in ("diff_sha256", "ac_sha256", "commit", "at"):
            with self.subTest(field=name):
                self.assertIn(name, prop["properties"])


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
        # EARLY-SYNC-AC03: no base, a non-clean result, a refused --synced.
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
                sync = section(text, "3. **Spec sync", "4. **Pass")
                self.assertTrue(sync, "verify spec sync step missing")
                self.assertIn("`sync_reuse`", sync)
                self.assertIn('"spec sync reused (no change since the clean sync)"', sync)
                self.assertIn(SYNCED_CALL, sync)
                # The old skip rule is gone: no `reuse`, `base_from` or open-findings test.
                self.assertNotIn("`reuse` true", sync)
                self.assertNotIn("base_from", sync)
                self.assertNotIn("spec-compliance finding", sync)
