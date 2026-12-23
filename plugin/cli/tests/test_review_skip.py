"""Tests that a re-review is skipped when none of the spec's kept files changed (spec: REVIEW-SKIP).

`findings scope` reuses the last review when no file changed since it is a
kept file of the spec by REVIEW-SCOPE-AC02, also for a spec with no `code`
and no `tests` (AC01); uncommitted work blocks reuse only when it is kept,
or, for a spec with no entries, when it is a feature file (AC02); the done
guard and the spec sync use the same function (AC03).
"""

from __future__ import annotations

from pathlib import Path
from unittest import mock

from tests.flow_support import spec_rel, write_state
from tests.test_review_reuse import NOTHING_TEXT, OTHER, REUSE_TEXT, SECRET_NAME, ReuseCase
from tests.test_workflow import SPEC

MINE = f"feat({SPEC}): mine"
THEIRS = f"feat({OTHER}): theirs"


class SkipCase(ReuseCase):
    """DEMO and a second spec OTHER; DEMO reviewed by both lenses at commit C."""

    def reviewed(self, code: str = "", tests: str | None = None) -> Path:
        """DEMO with the given entries (none by default), reviewed at commit C."""
        root = self.branch()
        extra = f"code: {code}\n" if code else ""
        extra += f"tests: {tests}\n" if tests else ""
        self.set_front(root, extra)
        self.commit(root, {"lib/c.py": "c = 1\n"}, MINE)
        self.add(root, [], lens="spec-compliance")
        self.add(root, [], lens="security")
        return root


class ReuseAC01Test(SkipCase):
    """REVIEW-SKIP-AC01: reuse when no kept file changed."""

    def test_REVIEW_SKIP_AC01_other_specs_change_reuses_with_or_without_entries(self) -> None:
        # REVIEW-SKIP-AC01: only another spec's commit changed files: reuse, also with no entries.
        for code in ("", "[src/a.py]"):
            with self.subTest(code=code):
                root = self.reviewed(code)
                self.commit(root, {"src/b.py": "y = 2\n"}, THEIRS)
                self.assertIs(self.reuse(root), True)
                self.assertIn(REUSE_TEXT, self.text(root))

    def test_REVIEW_SKIP_AC01_a_kept_file_blocks_reuse(self) -> None:
        # REVIEW-SKIP-AC01: a file kept by REVIEW-SCOPE-AC02 (from C) turns reuse off.
        cases = {
            "own commit": ({"src/b.py": "y = 2\n"}, MINE),
            "names an AC": ({"src/b.py": f"# {SPEC}-AC01\n"}, THEIRS),
            "no scope": ({"src/b.py": "y = 2\n"}, "chore: tidy"),
            "touched by own commit before C": ({"lib/c.py": "c = 2\n"}, THEIRS),
        }
        for name, (files, message) in cases.items():
            with self.subTest(case=name):
                root = self.reviewed()
                self.commit(root, files, message)
                self.assertIs(self.reuse(root), False, name)

    def test_REVIEW_SKIP_AC01_other_reuse_cases_stay_false(self) -> None:
        # REVIEW-SKIP-AC01: config, a secret file, `--base` and `--full` keep
        # reuse false for a spec with no entries.
        config = {".specone/config.toml": "# changed\n"}
        for name, files in (("config", config), ("secret", {SECRET_NAME: "TOKEN=x\n"})):
            with self.subTest(case=name):
                root = self.reviewed()
                self.commit(root, files, THEIRS)
                self.assertIs(self.reuse(root), False, name)
        root = self.reviewed()
        self.commit(root, {"src/b.py": "y = 2\n"}, THEIRS)
        self.assertIs(self.reuse(root, "--base", "main"), False)
        self.assertIs(self.reuse(root, "--full"), False)

    def test_REVIEW_SKIP_AC01_done_files_never_block(self) -> None:
        # REVIEW-SKIP-AC01: B's spec.md (ACs unchanged), pr.md and changes/*.md.
        root = self.reviewed()
        path = root / spec_rel(SPEC)
        text = path.read_text("utf-8").replace("Why this exists.", "Why this exists now.")
        files = {
            spec_rel(SPEC): text,
            spec_rel(SPEC, "pr.md"): "pr\n",
            spec_rel(SPEC, "changes/note.md"): "note\n",
        }
        self.commit(root, files, f"docs({SPEC}): done")
        self.assertIs(self.reuse(root), True)
        self.commit(root, {spec_rel(SPEC, "notes.txt"): "n\n"}, THEIRS)
        self.assertIs(self.reuse(root), False)

    def test_REVIEW_SKIP_AC01_failed_git_call_no_reuse(self) -> None:
        # REVIEW-SKIP-AC01: a failed git call of the kept-file check gives reuse false.
        from specone import secrets

        real = secrets.git

        def failing_log(root: Path, *args: str) -> bytes | None:
            return None if "log" in args else real(root, *args)

        root = self.reviewed()
        self.commit(root, {"src/b.py": "y = 2\n"}, THEIRS)
        with mock.patch.object(secrets, "git", failing_log):
            self.assertIs(self.reuse(root), False)

    def test_REVIEW_SKIP_AC01_nothing_changed_text(self) -> None:
        # REVIEW-SKIP-AC01: with no change, the text is REVIEW-REUSE-AC01's second one.
        root = self.reviewed()
        self.assertIs(self.reuse(root), True)
        self.assertIn(NOTHING_TEXT, self.text(root))


class UncommittedAC02Test(SkipCase):
    """REVIEW-SKIP-AC02: uncommitted work outside the spec's lists."""

    def test_REVIEW_SKIP_AC02_entries_spec_blocks_only_on_a_kept_file(self) -> None:
        # REVIEW-SKIP-AC02: unrelated uncommitted work reuses; a kept one does not.
        root = self.reviewed("[src/a.py]")
        (root / "src/b.py").write_text("y = 3\n", encoding="utf-8")
        (root / "lib/new.py").write_text("n = 1\n", encoding="utf-8")
        self.assertIs(self.reuse(root), True)
        (root / "lib/new.py").write_text(f"# {SPEC}-AC01\n", encoding="utf-8")
        self.assertIs(self.reuse(root), False)

    def test_REVIEW_SKIP_AC02_no_entries_any_uncommitted_feature_file_blocks(self) -> None:
        # REVIEW-SKIP-AC02: a spec with no entries cannot tell the owner of uncommitted work.
        for tracked in (True, False):
            with self.subTest(tracked=tracked):
                root = self.reviewed()
                self.commit(root, {"src/b.py": "y = 2\n"}, THEIRS)
                rel = "src/b.py" if tracked else "lib/new.py"
                (root / rel).write_text("z = 9\n", encoding="utf-8")
                self.assertIs(self.reuse(root), False)


class SharedAC03Test(SkipCase):
    """REVIEW-SKIP-AC03: the done guard and the spec sync use the same rule."""

    def test_REVIEW_SKIP_AC03_done_guard_accepts_and_dirty_tree_refused(self) -> None:
        # REVIEW-SKIP-AC03: no done_review_missing; uncommitted feature files still refuse.
        root = self.reviewed()
        self.commit(root, {"src/b.py": "y = 2\n"}, THEIRS)
        self.assertTrue(self.at_head(root))
        self.assertNotIn("done_review_missing", self.done_refusals(root))
        self.commit(root, {"src/b.py": "y = 3\n"}, "chore: tidy")
        self.assertFalse(self.at_head(root))
        (root / "src/b.py").write_text("y = 4\n", encoding="utf-8")
        self.assertIn("done_uncommitted", self.done_refusals(root))

    def test_REVIEW_SKIP_AC03_sync_reuse_by_the_same_rule(self) -> None:
        # REVIEW-SKIP-AC03: a clean sync is reused when only another spec's commit changed files.
        root = self.reviewed()
        code, payload = self.cli(root, "findings", "synced", SPEC)
        self.assertEqual(code, 0, payload)
        self.commit(root, {"src/b.py": "y = 2\n"}, THEIRS)
        self.assertIs(self.scope(root, "--full")["sync_reuse"], True)
        self.commit(root, {"src/b.py": "y = 3\n"}, MINE)
        self.assertIs(self.scope(root, "--full")["sync_reuse"], False)

    def test_REVIEW_SKIP_AC03_one_shared_function(self) -> None:
        # REVIEW-SKIP-AC03: scope, the done guard and the sync ask one function.
        from specone import findings

        root = self.reviewed()
        self.cli(root, "findings", "synced", SPEC)
        self.commit(root, {"src/b.py": "y = 2\n"}, THEIRS)
        with mock.patch.object(findings, "review_untouched", return_value=False) as shared:
            self.assertIs(self.reuse(root), False)
            self.assertFalse(self.at_head(root))
            self.assertIs(self.scope(root, "--full")["sync_reuse"], False)
        self.assertGreaterEqual(shared.call_count, 3)


class NextSpeedTest(SkipCase):
    """QA-MASS-AC05 (speed, D0023): `next` asks git each spec-free question once per run."""

    def test_QA_MASS_AC05_next_runs_each_review_diff_once(self) -> None:
        # QA-MASS-AC05: a verifying spec reviewed at an older commit costs one
        # `git diff` per question, not one per `review_at_head` call or lens;
        # the REVIEW-SKIP-AC03 answer is unchanged, and nothing is kept between runs.
        from specone import secrets

        root = self.reviewed()
        write_state(root, SPEC, state="verifying", lane="quick")
        self.commit(root, {"src/b.py": "y = 2\n"}, THEIRS)
        real = secrets.run_quietly
        calls: list[list[str]] = []

        def counted(cmd: list[str], *args: object, **kwargs: object) -> object:
            calls.append([str(part) for part in cmd])
            return real(cmd, *args, **kwargs)  # type: ignore[arg-type]

        for command in (["next"], ["next", SPEC]):
            with self.subTest(command=command):
                calls.clear()
                with mock.patch.object(secrets, "run_quietly", counted):
                    code, payload = self.cli(root, *command)
                self.assertEqual(code, 0, payload)
                self.assertIn("verify (tests", payload["reason"])
                renames = [c for c in calls if "--find-copies-harder" in c]
                names = [c for c in calls if "--name-only" in c and "diff" in c]
                self.assertEqual(len(renames), 1, renames)
                self.assertEqual(len(names), 1, names)
        self.commit(root, {"src/b.py": "y = 3\n"}, "chore: tidy")
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertIn("run the review (none is current)", payload["reason"])
