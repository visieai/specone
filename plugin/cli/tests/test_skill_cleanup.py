"""Tests for removing skills a release no longer ships (spec: SKILL-CLEANUP).

`specone init` removes an untouched copy of a retired `specone-*` skill
(AC01), keeps and reports an edited one, which `--replace-skills` moves to
the backup (AC02), removes only init's own dangling links to a retired skill
(AC03), and loses nothing when a step fails (AC04). Runs init in-process
against a temporary skills folder and release list (see
`SkillUpgradeTestCase`), with a fixed clock.
"""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
from pathlib import Path
from typing import Any
from unittest import mock

from specone import tools as tools_module
from tests.support import POSIX_ONLY
from tests.test_init_conflict_help import (
    BACKUP_BASE,
    BACKUP_ROOT,
    FLAT,
    LAUNCHER,
    ConflictHelpTestCase,
    failing,
)
from tests.test_tools import (
    AGENTS_DIR,
    ALPHA_NOW,
    BETA,
    BETA_NOW,
    RELEASES,
    folder_files,
    release_map,
    snapshot,
    try_symlink,
    write_bytes,
)

CLAUDE_DIR = ".claude/skills"
OLD_V1 = {"SKILL.md": b"---\nname: specone-old\n---\nold one\n", "references/r.md": b"o1\n"}
OLD_V2 = {"SKILL.md": b"---\nname: specone-old\n---\nold two\n", "references/r.md": b"o2\n"}
GONE_V1 = {"SKILL.md": b"---\nname: specone-gone\n---\ngone one\n"}
OLD = f"{AGENTS_DIR}/specone-old"
GONE = f"{AGENTS_DIR}/specone-gone"
OLD_BACKUP = f"{BACKUP_ROOT}/{FLAT}/specone-old"
CLEAN_RELEASES = {
    **RELEASES,
    "specone-old": [release_map(OLD_V1), release_map(OLD_V2)],
    "specone-gone": [release_map(GONE_V1)],
}
NOT_SHIPPED = "no longer shipped by specone"
DIFFERS = f": {NOT_SHIPPED}, and it differs from every release; left as is"


def entries(folder: Path) -> list[tuple[str, int, int, int]]:
    """Lists every entry below a folder by lstat (type, size, mtime); never opens one."""
    found = []
    for current, dirs, names in os.walk(folder, followlinks=False):
        for name in dirs + names:
            info = os.lstat(Path(current) / name)
            rel = (Path(current) / name).relative_to(folder).as_posix()
            found.append((rel, stat.S_IFMT(info.st_mode), info.st_size, info.st_mtime_ns))
    return sorted(found)


def unlock(*paths: Path) -> None:
    """Makes locked test folders listable again, so the temp folder can be removed."""
    for path in paths:
        if os.path.lexists(path):
            path.chmod(0o755)


class CleanupTestCase(ConflictHelpTestCase):
    """Adds two retired skills (old, gone) to the release list."""

    def setUp(self) -> None:
        super().setUp()
        self.write_releases(CLEAN_RELEASES)

    def current(self, folder: str = AGENTS_DIR) -> None:
        """Places the current skills as unchanged copies in a tool folder."""
        for name, files in (
            ("specone-alpha", ALPHA_NOW),
            ("specone-beta", BETA_NOW),
            ("specone-gamma", folder_files(self.skills / "specone-gamma")),
        ):
            self.place(f"{folder}/{name}", files)

    def link_text(self, rel: str, name: str = "specone-old") -> str:
        """The relative link init writes from a target's folder to a skill."""
        return os.path.relpath(self.skills / name, (self.root / rel).parent.resolve())

    def init_fails(self, *args: str) -> str:
        """Runs text init, asserts exit 1, returns the output."""
        code, text = self.run_init(*args)
        self.assertEqual(code, 1, text)
        return text

    def first(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Returns the first tool item for OLD, or {} when there is none."""
        found = self.items(payload, OLD)
        return found[0] if found else {}

    def staging(self) -> list[str]:
        """Lists hidden `-rm-` staging folders in `.agents/skills`."""
        return [n for n in self.hidden_entries() if "-rm-" in n]


class CleanupAC01Test(CleanupTestCase):
    """SKILL-CLEANUP-AC01: untouched retired copies are removed."""

    def test_SKILL_CLEANUP_AC01_untouched_copy_removed(self) -> None:
        # SKILL-CLEANUP-AC01: a copy equal to an earlier release of a retired skill is
        # removed, item {tool, path, method: remove}, not in skills_conflict, exit 0;
        # a second run reports no item for it and changes nothing.
        self.current()
        self.place(OLD, OLD_V2)
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertIn({"tool": "codex", "path": OLD, "method": "remove"}, payload["tools"])
        self.assertNotIn(OLD, self.conflicts(payload))
        self.assertFalse(os.path.lexists(self.root / OLD))
        self.assertEqual(self.hidden_entries(), [])
        before = snapshot(self.root / AGENTS_DIR)
        again = self.init_ok(self.root, "--tools", "codex")
        self.assertNotIn(OLD, self.methods(again))
        self.assertEqual(snapshot(self.root / AGENTS_DIR), before)

    def test_SKILL_CLEANUP_AC01_text_line(self) -> None:
        # SKILL-CLEANUP-AC01: the text line reads `removed <path> (<tools>): no longer
        # shipped by specone`.
        self.place(OLD, OLD_V1)
        _code, text = self.run_init("--tools", "codex")
        self.assertEqual(self.line(text, OLD), f"removed {OLD} (codex): {NOT_SHIPPED}")

    def test_SKILL_CLEANUP_AC01_empty_folder_removed(self) -> None:
        # SKILL-CLEANUP-AC01: an empty retired folder counts as untouched.
        (self.root / OLD).mkdir(parents=True)
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertEqual(self.methods(payload).get(OLD), "remove")
        self.assertFalse(os.path.lexists(self.root / OLD))

    def test_SKILL_CLEANUP_AC01_recorded_tools_rechecked(self) -> None:
        # SKILL-CLEANUP-AC01: a plain `specone init` re-checks the recorded tools.
        self.init_ok(self.root, "--tools", "codex")
        self.place(OLD, OLD_V1)
        payload = self.init_ok(self.root)
        self.assertEqual(self.methods(payload).get(OLD), "remove")
        self.assertFalse(os.path.lexists(self.root / OLD))

    def test_SKILL_CLEANUP_AC01_shared_path_removed_once_reported_per_tool(self) -> None:
        # SKILL-CLEANUP-AC01: `.agents/skills` shared by codex and cursor: one removal,
        # one `remove` item per tool, one text line naming both tools.
        self.place(OLD, OLD_V1)
        payload = self.init_ok(self.root, "--tools", "codex,cursor")
        items = self.items(payload, OLD)
        self.assertEqual(
            items,
            [
                {"tool": "codex", "path": OLD, "method": "remove"},
                {"tool": "cursor", "path": OLD, "method": "remove"},
            ],
        )
        self.assertFalse(os.path.lexists(self.root / OLD))
        self.place(OLD, OLD_V1)
        _code, text = self.run_init("--tools", "codex,cursor")
        self.assertEqual(self.line(text, OLD), f"removed {OLD} (codex, cursor): {NOT_SHIPPED}")

    def test_SKILL_CLEANUP_AC01_linked_tool_folder_removed_once(self) -> None:
        # SKILL-CLEANUP-AC01: `.agents -> .claude`: both paths are one real folder; it
        # is removed once and each tool's item is `remove`.
        self.current(CLAUDE_DIR)
        self.place(f"{CLAUDE_DIR}/specone-old", OLD_V1)
        if not try_symlink(self.root / ".agents", Path(".claude")):
            self.skipTest("symlinks are not available")
        moves: list[str] = []
        real_replace = os.replace

        def counting(src: Any, dst: Any) -> None:
            if "specone-old" in os.fspath(src):
                moves.append(os.fspath(src))
            real_replace(src, dst)

        with mock.patch("os.replace", side_effect=counting):
            payload = self.init_ok(self.root, "--tools", "claude,codex")
        methods = self.methods(payload)
        self.assertEqual(methods.get(f"{CLAUDE_DIR}/specone-old"), "remove")
        self.assertEqual(methods.get(OLD), "remove")
        self.assertEqual(len(moves), 1, moves)
        self.assertFalse(os.path.lexists(self.root / CLAUDE_DIR / "specone-old"))

    def test_SKILL_CLEANUP_AC01_dry_run_writes_nothing(self) -> None:
        # SKILL-CLEANUP-AC01: with --dry-run the item is `remove`, the text says
        # `would remove`, and nothing is written or removed.
        self.current()
        self.place(OLD, OLD_V1)
        self.init_ok(self.root, "--tools", "codex", "--dry-run")
        before = snapshot(self.root)
        payload = self.init_ok(self.root, "--tools", "codex", "--dry-run")
        self.assertEqual(self.methods(payload).get(OLD), "remove")
        _code, text = self.run_init("--tools", "codex", "--dry-run")
        self.assertEqual(self.line(text, OLD), f"would remove {OLD} (codex): {NOT_SHIPPED}")
        self.assertEqual(snapshot(self.root), before)

    def test_SKILL_CLEANUP_AC01_other_folders_not_touched(self) -> None:
        # SKILL-CLEANUP-AC01: current skills, `specone-*` names not in the hash list and
        # other skills are not reported or changed; nothing is read from them.
        self.current()
        write_bytes(self.root / AGENTS_DIR / "specone-mine", {"SKILL.md": b"mine\n"})
        write_bytes(self.root / AGENTS_DIR / "my-skill", {"SKILL.md": b"team\n"})
        write_bytes(self.root / AGENTS_DIR / "speckit-plan", {"SKILL.md": b"kit\n"})
        before = snapshot(self.root / AGENTS_DIR)
        real = tools_module._release_hashes
        read: list[str] = []

        def spy(folder: Path, *args: Any, **kwargs: Any) -> Any:
            read.append(Path(folder).name)
            return real(folder, *args, **kwargs)

        with mock.patch.object(tools_module, "_release_hashes", side_effect=spy):
            payload = self.init_ok(self.root, "--tools", "codex")
        for name in ("specone-mine", "my-skill", "speckit-plan"):
            self.assertNotIn(f"{AGENTS_DIR}/{name}", self.methods(payload))
            self.assertNotIn(name, read)
        self.assertEqual(set(self.methods(payload).values()), {"unchanged"})
        self.assertEqual(snapshot(self.root / AGENTS_DIR), before)

    def test_SKILL_CLEANUP_AC01_bad_hash_list_removes_nothing(self) -> None:
        # SKILL-CLEANUP Constraints: an invalid hash list knows no retired name.
        self.place(OLD, OLD_V1)
        self.releases.write_text("not json", "utf-8")
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertNotIn(OLD, self.methods(payload))
        self.assertEqual(folder_files(self.root / OLD), OLD_V1)

    def test_SKILL_CLEANUP_AC01_other_tool_folder_not_scanned(self) -> None:
        # SKILL-CLEANUP Constraints: only the tools of this run are scanned.
        self.init_ok(self.root, "--tools", "cline")
        self.place(".cline/skills/specone-old", OLD_V1)
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertNotIn(".cline/skills/specone-old", self.methods(payload))
        self.assertEqual(folder_files(self.root / ".cline/skills/specone-old"), OLD_V1)


class CleanupAC02Test(CleanupTestCase):
    """SKILL-CLEANUP-AC02: edited retired copies are kept and reported."""

    def assert_kept(self, files: dict[str, bytes] | None = None) -> None:
        """Runs init and asserts OLD is a reported conflict left as it is."""
        before = entries(self.root / OLD)
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertEqual(self.methods(payload).get(OLD), "conflict")
        warning = self.conflict(payload)
        self.assertIn(OLD, warning["files"])
        self.assertIn(f"{LAUNCHER} init --tools codex --replace-skills", warning["message"])
        _code, text = self.run_init("--tools", "codex")
        line = self.line(text, OLD)
        self.assertTrue(line.startswith(f"conflict {OLD} (codex)"), line)
        self.assertTrue(line.endswith(DIFFERS), line)
        self.assertEqual(entries(self.root / OLD), before)
        if files is not None:
            self.assertEqual(folder_files(self.root / OLD), files)

    def test_SKILL_CLEANUP_AC02_changed_file_kept(self) -> None:
        # SKILL-CLEANUP-AC02: a changed file makes the folder a conflict.
        edited = {**OLD_V1, "SKILL.md": b"my edits\n"}
        self.place(OLD, edited)
        self.assert_kept(edited)

    def test_SKILL_CLEANUP_AC02_warning_says_retired_skill_not_put_back(self) -> None:
        # SKILL-CLEANUP-AC02: the `skills_conflict` note for an edited retired
        # copy says init does not put the skill back (tools.conflict_warning).
        self.place(OLD, {**OLD_V1, "SKILL.md": b"my edits\n"})
        message = self.conflict(self.init_ok(self.root, "--tools", "codex"))["message"]
        self.assertIn("a skill specone no longer ships is not put back", message)
        self.assertNotIn("run init again to replace it", message)

    def test_SKILL_CLEANUP_AC02_crlf_kept(self) -> None:
        # SKILL-CLEANUP-AC02: CRLF line ends are a change (exact bytes).
        crlf = {k: v.replace(b"\n", b"\r\n") for k, v in OLD_V1.items()}
        self.place(OLD, crlf)
        self.assert_kept(crlf)

    def test_SKILL_CLEANUP_AC02_added_removed_and_mixed_kept(self) -> None:
        # SKILL-CLEANUP-AC02: an added `.DS_Store` or user file, a removed file, or
        # files mixed from two releases match no release.
        cases = {
            "ds_store": {**OLD_V1, ".DS_Store": b"x"},
            "user file": {**OLD_V1, "notes.md": b"mine\n"},
            "removed": {"SKILL.md": OLD_V1["SKILL.md"]},
            "mixed": {"SKILL.md": OLD_V1["SKILL.md"], "references/r.md": OLD_V2["references/r.md"]},
        }
        for name, files in cases.items():
            with self.subTest(name):
                self.place(OLD, files)
                self.assert_kept(files)

    @POSIX_ONLY
    def test_SKILL_CLEANUP_AC02_link_and_fifo_inside_kept(self) -> None:
        # SKILL-CLEANUP-AC02: a folder holding a link or a non-regular file is a
        # conflict; neither is opened.
        self.place(OLD, OLD_V1)
        os.symlink("/nonexistent/secret", self.root / OLD / "link.md")
        self.assert_kept()
        self.place(OLD, OLD_V1)
        os.mkfifo(self.root / OLD / "pipe")
        self.assert_kept()

    @POSIX_ONLY
    def test_SKILL_CLEANUP_AC02_replace_skills_moves_link_and_fifo_unopened(self) -> None:
        # SKILL-CLEANUP-AC02: with --replace-skills a folder holding a link and a FIFO
        # is moved whole to the backup; the link stays a link, the FIFO a FIFO, and
        # neither is opened (opening the FIFO would block).
        self.place(OLD, OLD_V1)
        os.symlink("/nonexistent/secret", self.root / OLD / "link.md")
        os.mkfifo(self.root / OLD / "pipe")
        before = entries(self.root / OLD)
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        self.assertEqual(self.first(payload).get("method"), "remove")
        self.assertEqual(self.first(payload).get("backup"), OLD_BACKUP)
        self.assertFalse(os.path.lexists(self.root / OLD))
        moved = self.root / OLD_BACKUP
        self.assertEqual(entries(moved), before)
        self.assertEqual(os.readlink(moved / "link.md"), "/nonexistent/secret")
        self.assertTrue(stat.S_ISFIFO(os.lstat(moved / "pipe").st_mode))

    @POSIX_ONLY
    def test_SKILL_CLEANUP_AC02_unlistable_folder_kept_and_moved(self) -> None:
        # SKILL-CLEANUP-AC02: a folder with a part that cannot be listed is a conflict;
        # --replace-skills moves it whole.
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root can list every folder")
        self.place(OLD, OLD_V1)
        locked = self.root / OLD / "references"
        backup_locked = self.root / OLD_BACKUP / "references"
        self.addCleanup(unlock, locked, backup_locked)
        locked.chmod(0)
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertEqual(self.methods(payload).get(OLD), "conflict")
        self.assertIn(OLD, self.conflict(payload)["files"])
        moved = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        self.assertEqual(self.first(moved).get("backup"), OLD_BACKUP)
        self.assertFalse(os.path.lexists(self.root / OLD))
        self.assertTrue(backup_locked.is_dir())

    def test_SKILL_CLEANUP_AC02_replace_skills_moves_to_backup(self) -> None:
        # SKILL-CLEANUP-AC02: --replace-skills moves the folder whole to the backup,
        # puts nothing in its place, method `remove` with `backup`, text line
        # `removed <path> (<tools>): old copy kept in <backup>`.
        edited = {**OLD_V1, "notes.md": b"mine\n"}
        self.place(OLD, edited)
        inode = os.stat(self.root / OLD).st_ino
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills")
        self.assertIn(
            {"tool": "codex", "path": OLD, "method": "remove", "backup": OLD_BACKUP},
            payload["tools"],
        )
        self.assertNotIn(OLD, self.conflicts(payload))
        self.assertFalse(os.path.lexists(self.root / OLD))
        self.assertEqual(folder_files(self.root / OLD_BACKUP), edited)
        self.assertEqual(os.stat(self.root / OLD_BACKUP).st_ino, inode)
        self.place(OLD, edited)
        with mock.patch("specone.tools.utc_stamp", return_value="20261222T130000Z"):
            _code, text = self.run_init("--tools", "codex", "--replace-skills")
        later = f"{BACKUP_BASE}/20261222T130000Z/{FLAT}/specone-old"
        self.assertEqual(self.line(text, OLD), f"removed {OLD} (codex): old copy kept in {later}")

    def test_SKILL_CLEANUP_AC02_replace_skills_dry_run(self) -> None:
        # SKILL-CLEANUP-AC02: --replace-skills --dry-run reports `would remove` with the
        # backup path and writes nothing.
        self.place(OLD, {**OLD_V1, "notes.md": b"mine\n"})
        before = snapshot(self.root)
        payload = self.init_ok(self.root, "--tools", "codex", "--replace-skills", "--dry-run")
        self.assertEqual(self.first(payload).get("backup"), OLD_BACKUP)
        self.assertEqual(self.methods(payload).get(OLD), "remove")
        _code, text = self.run_init("--tools", "codex", "--replace-skills", "--dry-run")
        line = self.line(text, OLD)
        self.assertTrue(line.startswith(f"would remove {OLD} (codex)"), line)
        self.assertIn(OLD_BACKUP, line)
        self.assertEqual(snapshot(self.root), before)


class CleanupAC03Test(CleanupTestCase):
    """SKILL-CLEANUP-AC03: links to a retired skill."""

    def make_link(self, rel: str, text: str) -> None:
        """Makes a link at a root-relative path, or skips the test."""
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        if not try_symlink(self.root / rel, Path(text)):
            self.skipTest("symlinks are not available")

    def test_SKILL_CLEANUP_AC03_dangling_init_link_removed(self) -> None:
        # SKILL-CLEANUP-AC03: init's own relative link to the retired skill, which
        # no longer exists, is removed (the entry only), method `remove`.
        self.make_link(OLD, self.link_text(OLD))
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertEqual(self.methods(payload).get(OLD), "remove")
        self.assertFalse(os.path.lexists(self.root / OLD))
        self.assertNotIn(OLD, self.conflicts(payload))

    def test_SKILL_CLEANUP_AC03_link_file_removed(self) -> None:
        # SKILL-CLEANUP-AC03: a clone without symlinks holds the link text as a small
        # plain file; it is removed.
        (self.root / AGENTS_DIR).mkdir(parents=True)
        (self.root / OLD).write_text(self.link_text(OLD), "utf-8")
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertEqual(self.methods(payload).get(OLD), "remove")
        self.assertFalse(os.path.lexists(self.root / OLD))

    def assert_link_conflict(self, reason: str) -> None:
        """Asserts OLD is a conflict named with its reason, never changed."""
        self.current()
        before = snapshot(self.root / AGENTS_DIR)
        for extra in ((), ("--replace-skills",)):
            payload = self.init_ok(self.root, "--tools", "codex", *extra)
            self.assertEqual(self.methods(payload).get(OLD), "conflict")
            self.assertIn(OLD, self.conflicts(payload))
            self.assertNotIn("backup", self.first(payload))
            _code, text = self.run_init("--tools", "codex", *extra)
            self.assertIn(reason, self.line(text, OLD))
        self.assertEqual(snapshot(self.root / AGENTS_DIR), before)
        self.assertEqual(self.backup_stamps(), [])

    def test_SKILL_CLEANUP_AC03_link_to_existing_target_is_conflict(self) -> None:
        # SKILL-CLEANUP-AC03: a link whose target exists is never removed or followed.
        write_bytes(self.root / "mine" / "specone-old", {"SKILL.md": b"mine\n"})
        self.make_link(OLD, "../../mine/specone-old")
        self.assert_link_conflict("a link")
        self.assertEqual(folder_files(self.root / "mine" / "specone-old"), {"SKILL.md": b"mine\n"})

    def test_SKILL_CLEANUP_AC03_moved_submodule_link_is_conflict(self) -> None:
        # SKILL-CLEANUP-AC03: a dangling link with other text (an earlier location of
        # the skills folder) is a conflict.
        self.make_link(OLD, "../../old-place/templates/skills/specone-old")
        self.assert_link_conflict("a link")

    def test_SKILL_CLEANUP_AC03_other_plain_file_is_conflict(self) -> None:
        # SKILL-CLEANUP-AC03: a plain file with any other content is a conflict.
        (self.root / AGENTS_DIR).mkdir(parents=True)
        (self.root / OLD).write_text("my notes\n", "utf-8")
        self.assert_link_conflict("not a folder")


class CleanupAC04Test(CleanupTestCase):
    """SKILL-CLEANUP-AC04: a failed removal loses nothing."""

    def setUp(self) -> None:
        super().setUp()
        self.current()
        self.place(GONE, GONE_V1)
        self.place(OLD, OLD_V1)

    def test_SKILL_CLEANUP_AC04_changed_since_planning_left(self) -> None:
        # SKILL-CLEANUP-AC04: a copy changed between planning and the move is left as
        # it is and init exits 1 naming it.
        real = tools_module.apply_tools

        def edit_then_apply(*args: Any, **kwargs: Any) -> Any:
            (self.root / OLD / "late.md").write_text("late\n", "utf-8")
            return real(*args, **kwargs)

        with mock.patch.object(tools_module, "apply_tools", side_effect=edit_then_apply):
            text = self.init_fails("--tools", "codex")
        self.assertIn(OLD, text)
        self.assertIn("changed since planning", text)
        self.assertEqual(folder_files(self.root / OLD), {**OLD_V1, "late.md": b"late\n"})
        self.assertEqual(self.staging(), [])

    def test_SKILL_CLEANUP_AC04_staging_folder_fails(self) -> None:
        # SKILL-CLEANUP-AC04: making the hidden staging folder fails: the copy stays,
        # init exits 1 naming the skill and the error.
        real = tempfile.mkdtemp

        def fail_rm(*args: Any, **kwargs: Any) -> str:
            if "-rm-" in str(kwargs.get("prefix", "")):
                raise OSError("mkdtemp failed")
            return str(real(*args, **kwargs))

        with mock.patch("tempfile.mkdtemp", side_effect=fail_rm):
            text = self.init_fails("--tools", "codex")
        self.assertIn("specone-gone", text)
        self.assertIn("mkdtemp failed", text)
        self.assertEqual(folder_files(self.root / GONE), GONE_V1)
        self.assertEqual(folder_files(self.root / OLD), OLD_V1)

    def test_SKILL_CLEANUP_AC04_failed_move_names_removed_so_far(self) -> None:
        # SKILL-CLEANUP-AC04: the second move fails: the first copy stays removed, the
        # error names it, the second copy stays in place, nothing later is removed.
        target = str(self.root / OLD)
        with failing("replace", lambda *a: os.fspath(a[0]) == target) as failed:
            text = self.init_fails("--tools", "codex")
        self.assertTrue(failed)
        self.assertIn("specone-old", text)
        self.assertIn("replace failed", text)
        self.assertIn(GONE, text)
        self.assertFalse(os.path.lexists(self.root / GONE))
        self.assertEqual(folder_files(self.root / OLD), OLD_V1)
        self.assertEqual(self.staging(), [])

    def test_SKILL_CLEANUP_AC04_staging_removal_fails(self) -> None:
        # SKILL-CLEANUP-AC04: removing the staging folder fails: exit 1 naming the
        # hidden folder and that it can be deleted; no `specone-gone` entry is left in
        # the skills folder, only inside `.specone-gone-rm-<suffix>`; a later release
        # that ships the name again places it fresh.
        real = shutil.rmtree

        def fail_rm(path: Any, *args: Any, **kwargs: Any) -> None:
            if "-rm-" in Path(path).name:
                raise OSError("rmtree failed")
            real(path, *args, **kwargs)

        with mock.patch("shutil.rmtree", side_effect=fail_rm):
            text = self.init_fails("--tools", "codex")
        hidden = self.staging()
        self.assertEqual(len(hidden), 1, hidden)
        self.assertTrue(hidden[0].startswith(".specone-gone-rm-"), hidden)
        self.assertIn(f"{AGENTS_DIR}/{hidden[0]}", text)
        self.assertIn("can be deleted", text)
        self.assertFalse(os.path.lexists(self.root / GONE))
        self.assertEqual(folder_files(self.root / AGENTS_DIR / hidden[0] / "specone-gone"), GONE_V1)
        self.assertEqual(folder_files(self.root / OLD), OLD_V1)
        write_bytes(self.skills / "specone-gone", {"SKILL.md": b"back\n"})
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertIn(self.methods(payload).get(GONE), ("copy", "link"))

    def edited(self) -> None:
        """Makes OLD an edited copy, so --replace-skills moves it to the backup."""
        self.place(OLD, {**OLD_V1, "notes.md": b"mine\n"})

    def assert_backup_failed(self, text: str) -> None:
        """Asserts exit-1 text naming the skill, the copy in place, no backup left."""
        self.assertIn("specone-old", text)
        self.assertEqual(folder_files(self.root / OLD), {**OLD_V1, "notes.md": b"mine\n"})
        self.assertEqual(self.backup_stamps(), [])

    def test_SKILL_CLEANUP_AC04_backup_folder_fails(self) -> None:
        # SKILL-CLEANUP-AC04: with --replace-skills, making the backup folder fails:
        # the copy stays, no empty backup folder, exit 1 naming the skill.
        self.edited()
        backup = str(self.root / BACKUP_BASE)
        with failing("mkdir", lambda *a: os.fspath(a[0]).startswith(backup)) as failed:
            text = self.init_fails("--tools", "codex", "--replace-skills")
        self.assertTrue(failed)
        self.assert_backup_failed(text)

    def test_SKILL_CLEANUP_AC04_move_into_backup_fails(self) -> None:
        # SKILL-CLEANUP-AC04: the move into the backup fails: the copy stays, the empty
        # backup folder is removed, exit 1 naming the skill.
        self.edited()
        target = str(self.root / OLD)
        with failing("replace", lambda *a: os.fspath(a[0]) == target) as failed:
            text = self.init_fails("--tools", "codex", "--replace-skills")
        self.assertTrue(failed)
        self.assert_backup_failed(text)

    def test_SKILL_CLEANUP_AC04_backup_changed_since_planning_moved_whole(self) -> None:
        # SKILL-CLEANUP-AC04 as amended by BACKUP-LIGHT-AC02: with --replace-skills a copy
        # changed since planning is moved whole to the backup with its changes, nothing
        # is put in its place and init exits 0.
        self.edited()
        real = tools_module.apply_tools

        def edit_then_apply(*args: Any, **kwargs: Any) -> Any:
            (self.root / OLD / "late.md").write_text("late\n", "utf-8")
            return real(*args, **kwargs)

        with mock.patch.object(tools_module, "apply_tools", side_effect=edit_then_apply):
            code, text = self.run_init("--tools", "codex", "--replace-skills")
        self.assertEqual(code, 0, text)
        self.assertTrue((self.root / OLD_BACKUP / "late.md").is_file())
        self.assertFalse(os.path.lexists(self.root / OLD))

    def test_SKILL_CLEANUP_AC04_failed_write_removes_nothing(self) -> None:
        # SKILL-CLEANUP-AC04: when a copy of a current skill fails, no retired copy is
        # removed and init exits 1 as before.
        shutil.rmtree(self.root / BETA)
        with failing("copytree", lambda *a: Path(os.fspath(a[0])).name == "specone-beta"):
            text = self.init_fails("--tools", "codex")
        self.assertIn(BETA, text)
        self.assertEqual(folder_files(self.root / GONE), GONE_V1)
        self.assertEqual(folder_files(self.root / OLD), OLD_V1)
