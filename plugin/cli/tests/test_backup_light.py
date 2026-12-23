"""Tests for the lighter `--replace-skills` backup (spec: BACKUP-LIGHT).

The INIT-CONFLICT-HELP and SKILL-CLEANUP tests stay the proof of the backup
results (AC01); these add when the backup folder is made and cleaned (AC01),
the whole-folder move without a re-check (AC02) and the plain line of a later
init (AC03). Init runs in-process with a fixed clock (`ConflictHelpTestCase`).
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any
from unittest import mock

from specone import tools as tools_module
from tests.support import POSIX_ONLY
from tests.test_init_conflict_help import (
    ALPHA_BACKUP,
    ALPHA_EDITED,
    BACKUP_BASE,
    BACKUP_ROOT,
    BETA_BACKUP,
    BETA_EDITED,
    ConflictHelpTestCase,
    failing,
)
from tests.test_skill_cleanup import unlock
from tests.test_tools import ALPHA, ALPHA_NOW, BETA, BETA_NOW, folder_files, snapshot

OLDER = f"{BACKUP_BASE}/20250101T000000Z"


class BackupLightAC01Test(ConflictHelpTestCase):
    """BACKUP-LIGHT-AC01: the backup folder is made at the first move, cleaned on failure."""

    def test_BACKUP_LIGHT_AC01_backup_made_at_first_move(self) -> None:
        # BACKUP-LIGHT-AC01: while the new copy is written (before the old copy moves)
        # no backup folder exists; after the move it holds the old copy.
        self.place(ALPHA, ALPHA_EDITED)
        seen: list[bool] = []
        real = shutil.copytree

        def watch(src: Any, dst: Any, *args: Any, **kwargs: Any) -> Any:
            seen.append(os.path.lexists(self.root / ".specone" / "backup"))
            return real(src, dst, *args, **kwargs)

        with mock.patch("shutil.copytree", side_effect=watch):
            self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        self.assertEqual(seen[:1], [False])
        self.assertEqual(folder_files(self.root / ALPHA_BACKUP), ALPHA_EDITED)

    def test_BACKUP_LIGHT_AC01_undone_move_removes_only_this_runs_folders(self) -> None:
        # BACKUP-LIGHT-AC01: the move into place fails and the old copy is moved back:
        # it is at its path again, the folders this run made are removed, an earlier
        # backup stays.
        self.place(ALPHA, ALPHA_EDITED)
        self.place(OLDER, {"old.md": b"first\n"})
        target = str(self.root / ALPHA)
        with failing("replace", lambda *a: os.fspath(a[1]) == target and "new" in str(a[0])):
            code, text = self.run_init("--tools", "codex", "--replace-skills")
        self.assertEqual(code, 1, text)
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_EDITED)
        self.assertEqual(self.backup_stamps(), [Path(OLDER).name])
        self.assertEqual(folder_files(self.root / OLDER), {"old.md": b"first\n"})


class BackupLightAC02Test(ConflictHelpTestCase):
    """BACKUP-LIGHT-AC02: a conflicting folder is moved whole, without a re-check."""

    @POSIX_ONLY
    def test_BACKUP_LIGHT_AC02_unlistable_current_skill_replaced(self) -> None:
        # BACKUP-LIGHT-AC02: a current-skill conflict with a subfolder that cannot be
        # listed is replaced like any real folder; the old copy moves whole.
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root can list every folder")
        self.place(ALPHA, {**ALPHA_EDITED, "locked/x.md": b"x\n"})
        locked = self.root / ALPHA / "locked"
        backup_locked = self.root / ALPHA_BACKUP / "locked"
        self.addCleanup(unlock, locked, backup_locked)
        locked.chmod(0)
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        self.assertEqual(
            [(i["method"], i.get("backup")) for i in self.items(payload, ALPHA)],
            [("update", ALPHA_BACKUP)],
        )
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        self.assertTrue(backup_locked.is_dir())

    def test_BACKUP_LIGHT_AC02_target_gone_fails_and_moves_nothing_else(self) -> None:
        # BACKUP-LIGHT-AC02: alpha is gone when it should move: exit 1 naming it,
        # beta (also planned for the backup) is not moved, no backup is left.
        self.place(ALPHA, ALPHA_EDITED)
        self.place(BETA, BETA_EDITED)
        real = tools_module.apply_tools

        def remove_then_apply(*args: Any, **kwargs: Any) -> Any:
            shutil.rmtree(self.root / ALPHA)
            return real(*args, **kwargs)

        with mock.patch.object(tools_module, "apply_tools", side_effect=remove_then_apply):
            code, text = self.run_init("--tools", "codex", "--replace-skills")
        self.assertEqual(code, 1, text)
        self.assertIn("specone-alpha", text)
        self.assertEqual(folder_files(self.root / BETA), BETA_EDITED)
        self.assertEqual(self.backup_stamps(), [])


class BackupLightAC03Test(ConflictHelpTestCase):
    """BACKUP-LIGHT-AC03: after a double failure a later init reports a plain placement."""

    def test_BACKUP_LIGHT_AC03_later_init_plain_line(self) -> None:
        # BACKUP-LIGHT-AC03: beta missing, its old copy in the backup (what a double
        # failure leaves): plain init places beta with the usual line, no backup note,
        # and the backup is unchanged.
        self.place(BETA_BACKUP, BETA_EDITED)
        before = snapshot(self.root / BACKUP_ROOT)
        text = self.init_text(self.root, "--tools", "codex")
        self.assertEqual(self.line(text, BETA), f"copied {BETA} (codex)")
        self.assertEqual(folder_files(self.root / BETA), BETA_NOW)
        self.assertEqual(snapshot(self.root / BACKUP_ROOT), before)
