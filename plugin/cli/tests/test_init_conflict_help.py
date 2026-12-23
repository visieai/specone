"""Tests for the skill conflict fix (spec: INIT-CONFLICT-HELP).

A `skills_conflict` names the exact `specone init ... --replace-skills`
command (AC01); the flag replaces each conflicting `specone-*` folder and
keeps the old one under `.specone/backup/` (AC02); links, files, folders
outside the project and leftovers of a failed update stay conflicts (AC03);
a failed replace loses nothing (AC04). Runs init in-process against a
temporary skills folder (see `SkillUpgradeTestCase`), with a fixed clock.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest import mock

from specone import tools as tools_module
from tests.support import POSIX_ONLY, run_cli
from tests.test_tools import (
    AGENTS_DIR,
    ALPHA,
    ALPHA_NOW,
    BETA,
    BETA_NOW,
    BETA_V1,
    SkillUpgradeTestCase,
    folder_files,
    snapshot,
    try_symlink,
    write_bytes,
)

STAMP = "20261222T120000Z"
LAUNCHER = ".specone/bin/specone"
BACKUP_BASE = ".specone/backup/skills"
BACKUP_ROOT = f"{BACKUP_BASE}/{STAMP}"
FLAT = ".agents__skills"
ALPHA_BACKUP = f"{BACKUP_ROOT}/{FLAT}/specone-alpha"
BETA_BACKUP = f"{BACKUP_ROOT}/{FLAT}/specone-beta"
GAMMA = f"{AGENTS_DIR}/specone-gamma"
GAMMA_NOW = {"SKILL.md": b"---\nname: specone-gamma\n---\ngamma now\n"}
# Changed SKILL.md, added notes.md, removed references/r.md.
ALPHA_EDITED = {"SKILL.md": b"---\nname: specone-alpha\n---\nmy edits\n", "notes.md": b"mine\n"}
BETA_EDITED = {"SKILL.md": b"---\nname: specone-beta\n---\nmy beta\n"}
TEAM_SKILL = f"{AGENTS_DIR}/my-skill"


class ConflictHelpTestCase(SkillUpgradeTestCase):
    """Adds a third skill (gamma), a fixed clock and conflict helpers."""

    def setUp(self) -> None:
        super().setUp()
        write_bytes(self.skills / "specone-gamma", GAMMA_NOW)
        clock = mock.patch("specone.tools.utc_stamp", return_value=STAMP, create=True)
        clock.start()
        self.addCleanup(clock.stop)

    def conflict(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Returns the one `skills_conflict` warning."""
        found: list[dict[str, Any]] = [
            w for w in payload["warnings"] if w["code"] == "skills_conflict"
        ]
        self.assertEqual(len(found), 1, payload["warnings"])
        return found[0]

    def items(self, payload: Mapping[str, Any], path: str) -> list[dict[str, Any]]:
        """Returns the payload's tool items for one path."""
        return [i for i in payload["tools"] if i["path"] == path]

    def line(self, text: str, path: str) -> str:
        """Returns the one report line about a skill path."""
        found = [ln for ln in text.splitlines() if f" {path} (" in ln]
        self.assertEqual(len(found), 1, text)
        return found[0].strip()

    def run_init(self, *args: str) -> tuple[int, str]:
        """Runs text init and returns the exit code and stdout plus stderr."""
        code, out, err = run_cli(["--root", str(self.root), "init", *args])
        return code, out + err

    def backup_stamps(self) -> list[str]:
        """Lists the folders under `.specone/backup/skills`."""
        base = self.root / BACKUP_BASE
        return sorted(p.name for p in base.iterdir()) if base.is_dir() else []


@contextmanager
def failing(name: str, when: Callable[..., bool]) -> Iterator[list[str]]:
    """Patches `os.<name>` (or `shutil.copytree`) to fail when `when(*args)` holds.

    Yields:
        The first argument of every failed call.
    """
    owner: Any = shutil if name == "copytree" else os
    real = getattr(owner, name)
    failed: list[str] = []

    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if when(*args):
            failed.append(os.fspath(args[0]))
            raise OSError(f"{name} failed")
        return real(*args, **kwargs)

    target = "shutil.copytree" if name == "copytree" else f"os.{name}"
    with mock.patch(target, side_effect=wrapper):
        yield failed


class ConflictHelpAC01Test(ConflictHelpTestCase):
    """INIT-CONFLICT-HELP-AC01: the warning names the fix."""

    def test_INIT_CONFLICT_HELP_AC01_json_and_text_name_the_exact_command(self) -> None:
        # INIT-CONFLICT-HELP-AC01: with --tools codex the warning and the text note name
        # `<launcher> init --tools codex --replace-skills`, the backup folder and the
        # by-hand way; code, files and exit 0 are unchanged; nothing is written.
        self.place(ALPHA, ALPHA_EDITED)
        self.place(BETA, BETA_NOW)
        before = snapshot(self.root / ALPHA)
        payload = self.init_ok(self.root, "--tools", "codex")
        warning = self.conflict(payload)
        self.assertEqual(warning["files"], [ALPHA])
        command = f"{LAUNCHER} init --tools codex --replace-skills"
        self.assertIn(command, warning["message"])
        self.assertIn(".specone/backup/", warning["message"])
        self.assertIn("remove", warning["message"])
        text = self.init_text(self.root, "--tools", "codex")
        self.assertIn(command, text)
        self.assertIn(".specone/backup/", text)
        self.assertIn("remove it", text)
        self.assertEqual(snapshot(self.root / ALPHA), before)
        self.assertEqual(self.backup_stamps(), [])

    def test_INIT_CONFLICT_HELP_AC01_command_follows_the_run(self) -> None:
        # INIT-CONFLICT-HELP-AC01: the same --tools list when given; a plain init (tools
        # from the config) gets the command without --tools.
        self.place(ALPHA, ALPHA_EDITED)
        payload = self.init_ok(self.root, "--tools", "codex,cursor")
        message = self.conflict(payload)["message"]
        self.assertIn(f"{LAUNCHER} init --tools codex,cursor --replace-skills", message)
        plain = self.init_ok(self.root)
        message = self.conflict(plain)["message"]
        self.assertIn(f"{LAUNCHER} init --replace-skills", message)
        self.assertNotIn("--tools", message)
        self.assertIn(f"{LAUNCHER} init --replace-skills", self.init_text(self.root))

    def test_INIT_CONFLICT_HELP_AC01_unreplaceable_conflicts_named_with_reason(self) -> None:
        # INIT-CONFLICT-HELP-AC01 / AC03: a plain file and a link are named with their
        # reason and a by-hand step; --replace-skills is not offered for them alone.
        (self.root / AGENTS_DIR).mkdir(parents=True)
        (self.root / ALPHA).write_text("a plain file\n", "utf-8")
        write_bytes(self.root / "elsewhere" / "specone-beta", BETA_EDITED)
        if not try_symlink(self.root / BETA, self.root / "elsewhere" / "specone-beta"):
            self.skipTest("symlinks are not available")
        before = snapshot(self.root)
        code, payload, err = self.init(self.root, "--tools", "codex")
        self.assertEqual(code, 0, (payload, err))
        warning = self.conflict(payload)
        self.assertEqual(sorted(warning["files"]), sorted([ALPHA, BETA]))
        message = warning["message"]
        self.assertNotIn("--replace-skills", message)
        for path, reason in ((ALPHA, "not a folder"), (BETA, "a link")):
            lines = [ln for ln in message.splitlines() if path in ln]
            self.assertTrue(lines, message)
            self.assertIn(reason, lines[0])
            self.assertIn("run init again", lines[0])
        after = snapshot(self.root)
        for rel in (ALPHA, BETA, "elsewhere/specone-beta/SKILL.md"):
            self.assertEqual(after[rel], before[rel])

    def test_INIT_CONFLICT_HELP_AC01_leftover_keeps_its_restore_step(self) -> None:
        # INIT-CONFLICT-HELP-AC01: next to a replaceable conflict, a SWAP-ROLLBACK-FAIL
        # leftover keeps its own restore step.
        self.place(ALPHA, ALPHA_EDITED)
        staging = f"{AGENTS_DIR}/.specone-beta-k3x9q2"
        write_bytes(self.root / staging / "old", BETA_V1)
        message = self.conflict(self.init_ok(self.root, "--tools", "codex"))["message"]
        self.assertIn("--replace-skills", message)
        self.assertIn(f"mv {staging}/old {BETA}", message)


class ConflictHelpAC02Test(ConflictHelpTestCase):
    """INIT-CONFLICT-HELP-AC02: --replace-skills replaces and keeps a backup."""

    def place_mixed(self) -> None:
        """Alpha edited, beta an old release, gamma current, plus a team skill."""
        self.place(ALPHA, ALPHA_EDITED)
        self.place(BETA, BETA_V1)
        self.place(GAMMA, GAMMA_NOW)
        write_bytes(self.root / TEAM_SKILL, {"SKILL.md": b"team\n"})

    def test_INIT_CONFLICT_HELP_AC02_replaces_conflict_and_keeps_backup(self) -> None:
        # INIT-CONFLICT-HELP-AC02: alpha's folder is moved whole (same inode, links kept
        # as links) to the flattened backup path; the current skill is copied in;
        # method update with `backup`; the release copy beta is updated without a
        # backup; gamma and my-skill are untouched; exit 0.
        self.place_mixed()
        outside = self.root.parent / "outside.txt"
        outside.write_text("keep\n", "utf-8")
        linked = try_symlink(self.root / ALPHA / "link.md", outside)
        old_inode = os.lstat(self.root / ALPHA).st_ino
        old_alpha = snapshot(self.root / ALPHA)
        keep = {p: snapshot(self.root / p) for p in (GAMMA, TEAM_SKILL)}
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        alpha = self.items(payload, ALPHA)
        self.assertEqual(
            [(i["method"], i.get("backup")) for i in alpha], [("update", ALPHA_BACKUP)]
        )
        self.assertEqual([i["method"] for i in self.items(payload, BETA)], ["update"])
        self.assertNotIn("backup", self.items(payload, BETA)[0])
        self.assertEqual(self.items(payload, GAMMA)[0]["method"], "unchanged")
        self.assertNotIn(ALPHA, self.conflicts(payload))
        self.assertFalse((self.root / ALPHA).is_symlink())
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        self.assertEqual(folder_files(self.root / BETA), BETA_NOW)
        backup = self.root / ALPHA_BACKUP
        self.assertEqual(os.lstat(backup).st_ino, old_inode)
        self.assertEqual(snapshot(backup), old_alpha)
        if linked:
            self.assertTrue((backup / "link.md").is_symlink())
        self.assertEqual(outside.read_text("utf-8"), "keep\n")
        for path, before in keep.items():
            self.assertEqual(snapshot(self.root / path), before)
        self.assertEqual(self.hidden_entries(), [])
        self.assertEqual(self.backup_stamps(), [STAMP])

    def test_INIT_CONFLICT_HELP_AC02_text_line_names_backup(self) -> None:
        # INIT-CONFLICT-HELP-AC02: the text line reads
        # `updated <path> (<tools>): old copy kept in <backup>`.
        self.place_mixed()
        text = self.init_text(self.root, "--tools", "codex", "--replace-skills")
        self.assertEqual(
            self.line(text, ALPHA), f"updated {ALPHA} (codex): old copy kept in {ALPHA_BACKUP}"
        )
        self.assertNotIn("conflict", text)

    def test_INIT_CONFLICT_HELP_AC02_source_inside_project_still_copies(self) -> None:
        # INIT-CONFLICT-HELP-AC02: with the skills inside the project (a submodule),
        # where a new target would be a link, the replaced skill is a copy.
        inner = self.root / "vendor" / "specone" / "templates" / "skills"
        shutil.copytree(self.skills, inner)
        self.place(ALPHA, ALPHA_EDITED)
        with mock.patch("specone.tools.portable_skills_dir", return_value=inner):
            payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        self.assertEqual(self.items(payload, ALPHA)[0]["method"], "update")
        self.assertFalse((self.root / ALPHA).is_symlink())
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        self.assertEqual(folder_files(self.root / ALPHA_BACKUP), ALPHA_EDITED)

    def test_INIT_CONFLICT_HELP_AC02_shared_path_replaced_once(self) -> None:
        # INIT-CONFLICT-HELP-AC02: codex and cursor share .agents/skills: one replace,
        # one backup, both items `update` with the same backup.
        self.place(ALPHA, ALPHA_EDITED)
        payload = self.init_ok(self.root, "--tools", "codex,cursor", "--replace-skills")
        self.assertEqual(
            [(i["tool"], i["method"], i.get("backup")) for i in self.items(payload, ALPHA)],
            [("codex", "update", ALPHA_BACKUP), ("cursor", "update", ALPHA_BACKUP)],
        )
        self.assertEqual(os.listdir(self.root / BACKUP_ROOT / FLAT), ["specone-alpha"])
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)

    @POSIX_ONLY
    def test_INIT_CONFLICT_HELP_AC02_two_paths_same_real_folder_replaced_once(self) -> None:
        # INIT-CONFLICT-HELP-AC02: `.claude -> .agents` makes two tool paths one real
        # folder: it is replaced once with one backup, and the second path is
        # reported `update` with the same backup (the re-check does not fail it).
        self.place(ALPHA, ALPHA_EDITED)
        self.place(BETA, BETA_NOW)
        self.place(GAMMA, GAMMA_NOW)
        (self.root / ".claude").symlink_to(".agents")
        code, payload, err = self.init(self.root, "--tools", "codex,claude", "--replace-skills")
        self.assertEqual(code, 0, (payload, err))
        alpha = [i for i in payload["tools"] if i["path"].endswith("/specone-alpha")]
        self.assertEqual(len(alpha), 2, payload["tools"])
        self.assertEqual({i["method"] for i in alpha}, {"update"})
        self.assertEqual(len({i["backup"] for i in alpha}), 1)
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        self.assertEqual(self.backup_stamps(), [STAMP])
        flats = list((self.root / BACKUP_ROOT).iterdir())
        self.assertEqual(len(flats), 1)
        self.assertEqual([p.name for p in flats[0].iterdir()], ["specone-alpha"])

    def test_INIT_CONFLICT_HELP_AC02_existing_backup_name_gets_suffix(self) -> None:
        # INIT-CONFLICT-HELP-AC02: an existing backup folder name gets -2, -3, ...; an
        # earlier backup is never overwritten or merged into.
        write_bytes(self.root / BACKUP_ROOT, {"old.md": b"first\n"})
        write_bytes(self.root / f"{BACKUP_ROOT}-2", {"old.md": b"second\n"})
        self.place(ALPHA, ALPHA_EDITED)
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        wanted = f"{BACKUP_ROOT}-3/{FLAT}/specone-alpha"
        self.assertEqual(self.items(payload, ALPHA)[0]["backup"], wanted)
        self.assertEqual(folder_files(self.root / wanted), ALPHA_EDITED)
        self.assertEqual(folder_files(self.root / BACKUP_ROOT), {"old.md": b"first\n"})
        self.assertEqual(folder_files(self.root / f"{BACKUP_ROOT}-2"), {"old.md": b"second\n"})

    def test_INIT_CONFLICT_HELP_AC02_suffix_taken_at_apply_counts_on(self) -> None:
        # INIT-CONFLICT-HELP-AC02: when the planned name (<stamp>-3) is taken by the time
        # the old copy moves, the next free number is used (-4), not a stacked -3-2.
        write_bytes(self.root / BACKUP_ROOT, {"old.md": b"first\n"})
        write_bytes(self.root / f"{BACKUP_ROOT}-2", {"old.md": b"second\n"})
        self.place(ALPHA, ALPHA_EDITED)
        real_apply = tools_module.apply_tools

        def apply_after_race(root: Path, *args: Any, **kwargs: Any) -> Any:
            write_bytes(self.root / f"{BACKUP_ROOT}-3", {"old.md": b"third\n"})
            return real_apply(root, *args, **kwargs)

        with mock.patch("specone.tools.apply_tools", side_effect=apply_after_race):
            payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        wanted = f"{BACKUP_ROOT}-4/{FLAT}/specone-alpha"
        self.assertEqual(self.items(payload, ALPHA)[0]["backup"], wanted)
        self.assertEqual(folder_files(self.root / wanted), ALPHA_EDITED)
        self.assertEqual(folder_files(self.root / f"{BACKUP_ROOT}-3"), {"old.md": b"third\n"})

    def test_INIT_CONFLICT_HELP_AC02_dry_run_names_backup_and_writes_nothing(self) -> None:
        # INIT-CONFLICT-HELP-AC02: --replace-skills --dry-run reports `would update` with
        # the backup path it would use and writes nothing (no backup folder).
        self.place(ALPHA, ALPHA_EDITED)
        before = snapshot(self.root)
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills", "--dry-run")
        self.assertEqual(
            [(i["method"], i.get("backup")) for i in self.items(payload, ALPHA)],
            [("update", ALPHA_BACKUP)],
        )
        text = self.init_text(self.root, "--tools", "codex", "--replace-skills", "--dry-run")
        line = self.line(text, ALPHA)
        self.assertTrue(line.startswith(f"would update {ALPHA} (codex)"), line)
        self.assertIn(ALPHA_BACKUP, line)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(os.path.lexists(self.root / ".specone"))

    def test_INIT_CONFLICT_HELP_AC02_no_tools_writes_nothing(self) -> None:
        # INIT-CONFLICT-HELP-AC02: no --tools and no recorded tools: nothing is written,
        # the text says what to pass, exit 0.
        before = snapshot(self.root)
        code, text = self.run_init("--replace-skills")
        self.assertEqual(code, 0, text)
        self.assertIn("no tools to check; pass --tools <list>", text)
        self.assertEqual(snapshot(self.root), before)
        code, payload, err = self.init(self.root, "--replace-skills")
        self.assertEqual(code, 0, (payload, err))
        self.assertEqual(payload["tools"], [])
        # The JSON names the same message as a `no_tools` warning.
        found = [w for w in payload["warnings"] if w["code"] == "no_tools"]
        self.assertEqual([w["message"] for w in found], ["no tools to check; pass --tools <list>"])
        self.assertEqual(snapshot(self.root), before)

    def test_INIT_CONFLICT_HELP_AC02_backups_are_git_ignored(self) -> None:
        # INIT-CONFLICT-HELP-AC02: every init lists `backup/` in `.specone/.gitignore`
        # (a new file, and an older file without it); the project's own
        # `.gitignore` is never touched.
        project_ignore = b"node_modules/\n"
        (self.root / ".gitignore").write_bytes(project_ignore)
        ignore = self.root / ".specone/.gitignore"

        def patterns() -> list[str]:
            return [ln.strip() for ln in ignore.read_text("utf-8").splitlines()]

        self.init_ok(self.root, "--tools", "codex")
        self.assertIn("backup/", patterns())
        ignore.write_text("# mine\n*.lock\nstate/\n", "utf-8")
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        self.assertIn(".specone/.gitignore", payload["updated"])
        self.assertIn("backup/", patterns())
        self.assertIn("# mine", patterns())
        self.assertEqual((self.root / ".gitignore").read_bytes(), project_ignore)


class ConflictHelpAC03Test(ConflictHelpTestCase):
    """INIT-CONFLICT-HELP-AC03: only specone's own real folders inside the project."""

    @POSIX_ONLY
    def test_INIT_CONFLICT_HELP_AC03_link_and_file_stay_conflicts(self) -> None:
        # INIT-CONFLICT-HELP-AC03: a symlink (to a folder inside the project) and a plain
        # file stay conflicts with --replace-skills, nothing at or behind them changes,
        # the text lines end with `: not replaced (<reason>)`; exit 0.
        write_bytes(self.root / "elsewhere" / "specone-alpha", ALPHA_EDITED)
        (self.root / AGENTS_DIR).mkdir(parents=True)
        (self.root / ALPHA).symlink_to(self.root / "elsewhere" / "specone-alpha")
        (self.root / BETA).write_text("a plain file\n", "utf-8")
        before = snapshot(self.root)
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        self.assertEqual(self.items(payload, ALPHA)[0]["method"], "conflict")
        self.assertEqual(self.items(payload, BETA)[0]["method"], "conflict")
        warning = self.conflict(payload)
        self.assertEqual(sorted(warning["files"]), sorted([ALPHA, BETA]))
        self.assertIn("a link", warning["message"])
        self.assertIn("not a folder", warning["message"])
        text = self.init_text(self.root, "--tools", "codex", "--replace-skills")
        self.assertTrue(self.line(text, ALPHA).endswith(": not replaced (a link)"), text)
        self.assertTrue(self.line(text, BETA).endswith(": not replaced (not a folder)"), text)
        after = snapshot(self.root)
        for rel in (ALPHA, BETA, "elsewhere/specone-alpha/SKILL.md"):
            self.assertEqual(after[rel], before[rel])
        self.assertFalse(os.path.lexists(self.root / ".specone" / "backup"))

    @POSIX_ONLY
    def test_INIT_CONFLICT_HELP_AC03_tool_folder_outside_project_untouched(self) -> None:
        # INIT-CONFLICT-HELP-AC03: `.agents -> ../elsewhere` resolves outside the
        # project: alpha stays a conflict, reason named, nothing outside changes.
        outside = self.root.parent / "elsewhere"
        write_bytes(outside / "skills" / "specone-alpha", ALPHA_EDITED)
        (self.root / ".agents").symlink_to(outside)
        before = snapshot(outside)
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        self.assertEqual(self.items(payload, ALPHA)[0]["method"], "conflict")
        self.assertIn("outside the project", self.conflict(payload)["message"])
        text = self.init_text(self.root, "--tools", "codex", "--replace-skills")
        self.assertTrue(
            self.line(text, ALPHA).endswith(": not replaced (outside the project)"), text
        )
        self.assertEqual(snapshot(outside), before)

    def test_INIT_CONFLICT_HELP_AC03_leftover_stays_conflict(self) -> None:
        # INIT-CONFLICT-HELP-AC03: a SWAP-ROLLBACK-FAIL-AC02 leftover stays a conflict
        # with --replace-skills; its line ends with `: not replaced (<reason>)` and its
        # restore step is still named.
        staging = f"{AGENTS_DIR}/.specone-beta-k3x9q2"
        write_bytes(self.root / staging / "old", BETA_V1)
        before = snapshot(self.root / staging)
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        self.assertEqual(self.items(payload, BETA)[0]["method"], "conflict")
        self.assertIn(BETA, self.conflicts(payload))
        text = self.init_text(self.root, "--tools", "codex", "--replace-skills")
        self.assertRegex(self.line(text, BETA), r": not replaced \([^)]+\)$")
        self.assertIn(f"mv {staging}/old {BETA}", text)
        self.assertFalse(os.path.lexists(self.root / BETA))
        self.assertEqual(snapshot(self.root / staging), before)

    def assert_backup_dir_refused(self, bad: str) -> None:
        """Runs --replace-skills and asserts exit 1 naming `bad`, nothing written."""
        self.place(ALPHA, ALPHA_EDITED)
        before = snapshot(self.root)
        code, text = self.run_init("--tools", "codex", "--replace-skills")
        self.assertEqual(code, 1, text)
        self.assertIn(bad, text)
        self.assertEqual(snapshot(self.root), before)

    @POSIX_ONLY
    def test_INIT_CONFLICT_HELP_AC03_backup_folder_link_refused(self) -> None:
        # INIT-CONFLICT-HELP-AC03: `.specone/backup` is a link (outside the project):
        # exit 1 before any skill moves, the path named, nothing written.
        outside = self.root.parent / "elsewhere"
        outside.mkdir()
        (self.root / ".specone").mkdir()
        (self.root / ".specone" / "backup").symlink_to(outside)
        self.assert_backup_dir_refused(".specone/backup")
        self.assertEqual(list(outside.iterdir()), [])

    def test_INIT_CONFLICT_HELP_AC03_backup_folder_not_a_folder_refused(self) -> None:
        # INIT-CONFLICT-HELP-AC03: `.specone/backup/skills` is a plain file: exit 1,
        # the path named, nothing written.
        write_bytes(self.root / ".specone" / "backup", {"skills": b"not a folder\n"})
        self.assert_backup_dir_refused(".specone/backup/skills")


class ConflictHelpAC04Test(ConflictHelpTestCase):
    """INIT-CONFLICT-HELP-AC04: a failed replace loses nothing."""

    def under_backup(self, *args: Any) -> bool:
        """Tells whether a call's path is under `.specone/backup`."""
        path: str = os.fspath(args[-1] if len(args) > 1 else args[0])
        return path.startswith(str(self.root / ".specone" / "backup"))

    def assert_failed_before_move(self, code: int, text: str, failed: list[str]) -> None:
        """Asserts exit 1 naming alpha, the old copy in place, no staging, no backup."""
        self.assertTrue(failed, "the patched step never ran")
        self.assertEqual(code, 1, text)
        self.assertIn("specone-alpha", text)
        self.assertIn("failed", text)
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_EDITED)
        self.assertEqual(self.hidden_entries(), [])
        self.assertEqual(self.backup_stamps(), [])

    def test_INIT_CONFLICT_HELP_AC04_backup_folder_fails(self) -> None:
        # INIT-CONFLICT-HELP-AC04: making the backup folder fails: old copy in place.
        self.place(ALPHA, ALPHA_EDITED)
        with failing("mkdir", lambda *a: self.under_backup(a[0])) as failed:
            code, text = self.run_init("--tools", "codex", "--replace-skills")
        self.assert_failed_before_move(code, text, failed)

    def test_INIT_CONFLICT_HELP_AC04_new_copy_fails(self) -> None:
        # INIT-CONFLICT-HELP-AC04: writing the new copy into staging fails.
        self.place(ALPHA, ALPHA_EDITED)
        with failing("copytree", lambda *a: Path(a[0]).name == "specone-alpha") as failed:
            code, text = self.run_init("--tools", "codex", "--replace-skills")
        self.assert_failed_before_move(code, text, failed)

    def test_INIT_CONFLICT_HELP_AC04_move_to_backup_fails(self) -> None:
        # INIT-CONFLICT-HELP-AC04: moving the old copy to the backup fails.
        self.place(ALPHA, ALPHA_EDITED)
        with failing("replace", lambda *a: self.under_backup(*a)) as failed:
            code, text = self.run_init("--tools", "codex", "--replace-skills")
        self.assert_failed_before_move(code, text, failed)

    def test_INIT_CONFLICT_HELP_AC04_move_into_place_fails_puts_old_back(self) -> None:
        # INIT-CONFLICT-HELP-AC04: the move into place fails: the old copy is moved
        # back from the backup, no staging or empty backup left, exit 1.
        self.place(ALPHA, ALPHA_EDITED)
        target = str(self.root / ALPHA)
        moves: list[str] = []

        def into_place(*args: Any) -> bool:
            if os.fspath(args[1]) == target and not moves:
                moves.append(os.fspath(args[0]))
                return True
            return False

        with failing("replace", into_place) as failed:
            code, text = self.run_init("--tools", "codex", "--replace-skills")
        self.assert_failed_before_move(code, text, failed)

    def test_INIT_CONFLICT_HELP_AC04_double_failure_names_restore_line(self) -> None:
        # INIT-CONFLICT-HELP-AC04: alpha is replaced; for beta both the move into place
        # and the move back fail: staging removed, exit 1 naming beta's backup folder,
        # alpha (already replaced) with its backup and the restore line. A later plain
        # init places beta fresh (its line: BACKUP-LIGHT-AC03) and keeps the backup.
        self.place(ALPHA, ALPHA_EDITED)
        self.place(BETA, BETA_EDITED)
        target = str(self.root / BETA)
        with failing("replace", lambda *a: os.fspath(a[1]) == target) as failed:
            code, text = self.run_init("--tools", "codex", "--replace-skills")
        self.assertGreaterEqual(len(failed), 2, failed)
        self.assertEqual(code, 1, text)
        self.assertEqual(self.hidden_entries(), [])
        self.assertFalse(os.path.lexists(self.root / BETA))
        self.assertEqual(folder_files(self.root / BETA_BACKUP), BETA_EDITED)
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        self.assertIn(BACKUP_ROOT, text)
        self.assertIn(f"remove {BETA} if present, then run: mv {BETA_BACKUP} {BETA}", text)
        self.assertIn(ALPHA, text)
        self.assertIn(ALPHA_BACKUP, text)
        self.assertNotIn(str(self.root), text)
        again = self.init_text(self.root)
        self.assertEqual(folder_files(self.root / BETA), BETA_NOW)
        self.assertNotIn(BETA_BACKUP, self.line(again, BETA))
        self.assertEqual(folder_files(self.root / BETA_BACKUP), BETA_EDITED)

    def test_INIT_CONFLICT_HELP_AC04_second_copy_fails_first_stays_replaced(self) -> None:
        # INIT-CONFLICT-HELP-AC04: two conflicts, the second fails at each step: the
        # first stays replaced with its backup, the error names it, no later item
        # (gamma, a fresh target) is written.
        steps: dict[str, tuple[str, Callable[..., bool]]] = {
            "copy": ("copytree", lambda *a: Path(a[0]).name == "specone-beta"),
            "backup move": (
                "replace",
                lambda *a: os.fspath(a[1]).endswith(f"{FLAT}/specone-beta"),
            ),
            "into place": ("replace", lambda *a: os.fspath(a[1]) == str(self.root / BETA)),
        }
        for step, (name, when) in steps.items():
            with self.subTest(step=step):
                shutil.rmtree(self.root)
                self.root.mkdir()
                self.place(ALPHA, ALPHA_EDITED)
                self.place(BETA, BETA_EDITED)
                with failing(name, when) as failed:
                    code, text = self.run_init("--tools", "codex", "--replace-skills")
                self.assertTrue(failed)
                self.assertEqual(code, 1, text)
                self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
                self.assertEqual(folder_files(self.root / ALPHA_BACKUP), ALPHA_EDITED)
                self.assertIn(ALPHA_BACKUP, text)
                self.assertFalse(os.path.lexists(self.root / GAMMA))
                if step != "into place":
                    self.assertEqual(folder_files(self.root / BETA), BETA_EDITED)

    def test_INIT_CONFLICT_HELP_AC04_changed_since_planning_moved_whole(self) -> None:
        # INIT-CONFLICT-HELP-AC04 as amended by BACKUP-LIGHT-AC02: a copy changed between
        # planning and the move is moved whole to the backup with its changes, the
        # current skill is put in place and init exits 0.
        self.place(ALPHA, ALPHA_EDITED)
        real = shutil.copytree

        def edit_then_copy(src: Any, dst: Any, *args: Any, **kwargs: Any) -> Any:
            if Path(src).name == "specone-alpha":
                (self.root / ALPHA / "late.md").write_text("late\n", "utf-8")
            return real(src, dst, *args, **kwargs)

        with mock.patch("shutil.copytree", side_effect=edit_then_copy):
            code, text = self.run_init("--tools", "codex", "--replace-skills")
        self.assertEqual(code, 0, text)
        self.assertNotIn("changed since planning", text)
        self.assertEqual(
            folder_files(self.root / ALPHA_BACKUP), {**ALPHA_EDITED, "late.md": b"late\n"}
        )
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        self.assertEqual(self.hidden_entries(), [])
