"""Tests for the specone rule that `specone init` adds (spec: INIT-NUDGE).

Every test name carries the AC it covers. `specone.init` is loaded inside the
tests (through `init_module`), so a missing function fails only the tests that
need it. The AGENTS.md template text is compared after joining whitespace, so
the line wrap of the sentence does not matter; the bytes of the two template
copies are compared as they are.
"""

from __future__ import annotations

import contextlib
import errno
import json
import os
import stat
import tempfile
import unittest
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from tests.support import POSIX_ONLY, copy_fixture, run_cli
from tests.test_init import (
    TEMPLATES,
    InitTestCase,
    clean_env,
    copy_cli,
    init_module,
    run_script,
    snapshot,
    temp_dir,
    write_files,
)

SMALL_EDITS = "Small edits (typos, renames, docs) need no spec."
NAMING_SENTENCE = (
    "Start a feature with the skill `specone-spec <idea>` and a bug with `specone-fix <bug>`."
)
CLI_AGENTS = TEMPLATES / "AGENTS.md"
TEMPLATE_COPIES = (CLI_AGENTS,)


def flat(text: str) -> str:
    """Joins all whitespace runs into one space, so line wraps do not count."""
    return " ".join(text.split())


class AgentsTemplateTests(InitTestCase):
    """INIT-NUDGE-AC02: AGENTS.md says small edits need no spec."""

    def test_INIT_NUDGE_AC02_one_template_copy(self) -> None:
        # INIT-NUDGE-AC02 (amended by FINISH-TOUCHES-AC02): the CLI copy is the one template.
        self.assertTrue(CLI_AGENTS.is_file())
        self.assertFalse((TEMPLATES.parents[3] / "templates" / "AGENTS.md").exists())

    def test_INIT_NUDGE_AC02_sentence_right_after_naming_sentence(self) -> None:
        # INIT-NUDGE-AC02: the exact sentence comes right after the sentence that
        # names `specone-spec <idea>` and `specone-fix <bug>`, once.
        for path in TEMPLATE_COPIES:
            with self.subTest(copy=str(path)):
                text = flat(path.read_text(encoding="utf-8"))
                self.assertIn(NAMING_SENTENCE, text, f"{path} lost the naming sentence")
                self.assertEqual(
                    text.count(SMALL_EDITS), 1, f"{path} must hold {SMALL_EDITS!r} once"
                )
                self.assertIn(
                    f"{NAMING_SENTENCE} {SMALL_EDITS}",
                    text,
                    f"{path}: {SMALL_EDITS!r} is not right after the naming sentence",
                )

    def test_INIT_NUDGE_AC02_no_rule_markers_and_specone_marker_stays(self) -> None:
        # INIT-NUDGE-AC02: no `specone:rule` markers in AGENTS.md; the
        # `<!-- specone -->` marker line stays.
        for path in TEMPLATE_COPIES:
            with self.subTest(copy=str(path)):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("specone:rule", text)
                self.assertIn("<!-- specone -->", text.splitlines())

    def test_INIT_NUDGE_AC02_created_agents_md_has_sentence(self) -> None:
        # INIT-NUDGE-AC02: `specone init` creates AGENTS.md with the sentence and
        # without rule markers.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root)
            self.assertIn("AGENTS.md", payload["created"])
            agents = (root / "AGENTS.md").read_text(encoding="utf-8")
            self.assertEqual(agents, CLI_AGENTS.read_text(encoding="utf-8"))
            self.assertIn(f"{NAMING_SENTENCE} {SMALL_EDITS}", flat(agents))
            self.assertNotIn("specone:rule", agents)

    def test_INIT_NUDGE_AC02_shown_section_has_sentence_existing_file_unchanged(self) -> None:
        # INIT-NUDGE-AC02 (amended by INIT-AGENTS-AC03): the section for an existing
        # AGENTS.md has the sentence; a dry run shows it, a real run appends it and
        # leaves the team's bytes before it unchanged.
        init = init_module()
        existing = b"# Our own agent notes\r\n\r\nKeep it short.\r\n"
        with temp_dir() as tmp:
            root = write_files(copy_fixture("monorepo", tmp), {"AGENTS.md": existing})
            payload = self.init_ok(root, "--dry-run")
            section = payload["agents_section"]
            self.assertIsNotNone(section)
            self.assertEqual(section, init.agents_section(CLI_AGENTS.read_text(encoding="utf-8")))
            self.assertIn(f"{NAMING_SENTENCE} {SMALL_EDITS}", flat(section))
            self.assertNotIn("specone:rule", section)
            self.assertEqual((root / "AGENTS.md").read_bytes(), existing)
            code, out, _err = run_cli(["--root", str(root), "init", "--dry-run"])
            self.assertEqual(code, 0, out)
            self.assertIn(SMALL_EDITS, flat(out))
            self.init_ok(root)
            written = (root / "AGENTS.md").read_bytes()
            self.assertTrue(written.startswith(existing + b"\r\n<!-- specone -->\r\n"), written)
            self.assertIn(SMALL_EDITS, flat(written.decode("utf-8")))


OPEN = "<!-- specone:rule -->"
CLOSE = "<!-- /specone:rule -->"
RULE_TEXT = (
    "For a new feature or a behaviour change, start with `{spec} <idea>`; for a bug, "
    "`{fix} <bug>`. Small edits (typos, renames, docs) need no spec."
)
PLUGIN_RULE = RULE_TEXT.format(spec="/specone:spec", fix="/specone:fix")
SKILL_RULE = RULE_TEXT.format(spec="/specone-spec", fix="/specone-fix")
PLUGIN_BLOCK = f"{OPEN}\n{PLUGIN_RULE}\n{CLOSE}\n"
SKILL_BLOCK = f"{OPEN}\n{SKILL_RULE}\n{CLOSE}\n"
CLAUDE_MD = "CLAUDE.md"
DOT_CLAUDE_MD = ".claude/CLAUDE.md"
APP = {"app.py": "print(1)\n"}


def git_add_line(out: str) -> list[str]:
    """Returns the paths of the `git add` line of the text report's next steps."""
    line = next((ln for ln in out.splitlines() if "commit: git add " in ln), None)
    if line is None:
        return []
    return line.split("commit: git add ", 1)[1].split()


class ClaudeRuleTests(InitTestCase):
    """INIT-NUDGE-AC01: CLAUDE.md gets the rule."""

    def listed(self, payload: dict[str, Any], rel: str) -> list[str]:
        """Names the lists of `specone.init/1` that hold `rel`."""
        return [key for key in ("created", "updated", "skipped") if rel in payload[key]]

    def text(self, root: Path, *extra: str) -> str:
        """Runs `specone init` with the text report and returns stdout."""
        code, out, _err = run_cli(["--root", str(root), "init", *extra])
        self.assertEqual(code, 0, out)
        return out

    # Given cases

    def test_INIT_NUDGE_AC01_tools_claude_creates_claude_md_skill_form(self) -> None:
        # INIT-NUDGE-AC01: `--tools claude` (plugin not enabled) puts `claude` in the
        # tools line, so CLAUDE.md is created with `@AGENTS.md`, a blank line, then
        # the block in the `/specone-spec` form.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", APP)
            payload = self.init_ok(root, "--tools", "claude")
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["created"])
            self.assertEqual(
                (root / CLAUDE_MD).read_bytes(), f"@AGENTS.md\n\n{SKILL_BLOCK}".encode()
            )
            self.assertFalse((root / DOT_CLAUDE_MD).exists())

    def test_INIT_NUDGE_AC01_claude_folder_only_gives_plugin_form(self) -> None:
        # INIT-NUDGE-AC01: only a `.claude/` folder (a user-scope plugin cannot be
        # seen) gives the `/specone:spec` plugin form.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", APP)
            (root / ".claude").mkdir()
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["created"])
            self.assertEqual(
                (root / CLAUDE_MD).read_text(encoding="utf-8"), f"@AGENTS.md\n\n{PLUGIN_BLOCK}"
            )

    def test_INIT_NUDGE_AC01_recorded_claude_tools_line_gives_skill_form(self) -> None:
        # INIT-NUDGE-AC01: `claude` recorded in the config's tools line (no --tools
        # on this run) is the Given and gives the skill form.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", APP)
            self.init_ok(root, "--tools", "claude")
            self.assertTrue((root / CLAUDE_MD).is_file(), "init wrote no CLAUDE.md")
            (root / CLAUDE_MD).unlink()
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["created"])
            self.assertTrue((root / CLAUDE_MD).read_text(encoding="utf-8").endswith(SKILL_BLOCK))

    def test_INIT_NUDGE_AC01_form_does_not_follow_this_runs_tools(self) -> None:
        # INIT-NUDGE-AC01: a re-run with other `--tools` values gives the same block
        # (skipped); the file is not changed.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", APP)
            self.init_ok(root, "--tools", "claude")
            self.assertTrue((root / CLAUDE_MD).is_file(), "init wrote no CLAUDE.md")
            before = (root / CLAUDE_MD).read_bytes()
            self.assertIn(SKILL_BLOCK.encode(), before)
            for tools in ("codex", "cursor", "claude"):
                with self.subTest(tools=tools):
                    again = self.init_ok(root, "--tools", tools)
                    self.assertEqual(self.listed(again, CLAUDE_MD), ["skipped"])
                    self.assertEqual((root / CLAUDE_MD).read_bytes(), before)
            again = self.init_ok(root)
            self.assertEqual(self.listed(again, CLAUDE_MD), ["skipped"])

    def test_INIT_NUDGE_AC01_skill_entry_gives_skill_form(self) -> None:
        # INIT-NUDGE-AC01: a `.claude/skills/specone-spec` entry (no tools line, plugin
        # not enabled) gives the skill form.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/skills/specone-spec/SKILL.md": "x\n"})
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["created"])
            self.assertTrue((root / CLAUDE_MD).read_text(encoding="utf-8").endswith(SKILL_BLOCK))

    def test_INIT_NUDGE_AC01_enabled_plugin_gives_plugin_form(self) -> None:
        # INIT-NUDGE-AC01: when `.claude/settings.json` enables the specone plugin,
        # the plugin form is written, also with `--tools claude` or a skill entry.
        settings = json.dumps({"enabledPlugins": {"specone@specone": True}})
        cases = (
            ({".claude/settings.json": settings}, ("--tools", "claude")),
            (
                {
                    ".claude/settings.json": settings,
                    ".claude/skills/specone-spec/SKILL.md": "x\n",
                },
                (),
            ),
        )
        for files, extra in cases:
            with self.subTest(extra=extra), temp_dir() as tmp:
                root = write_files(tmp / "proj", {**APP, **files})
                payload = self.init_ok(root, *extra)
                self.assertEqual(self.listed(payload, CLAUDE_MD), ["created"])
                text = (root / CLAUDE_MD).read_text(encoding="utf-8")
                self.assertEqual(text, f"@AGENTS.md\n\n{PLUGIN_BLOCK}")

    def test_INIT_NUDGE_AC01_plugin_launcher_creates_plugin_form(self) -> None:
        # INIT-NUDGE-AC01: an init run whose launcher mode is `plugin` (CLI-INIT-AC05)
        # is the Given even with no `.claude/` folder; the plugin form is written.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", APP)
            version = tmp / "pcache" / "cache" / "market" / "specone" / "0.0.1"
            cli = copy_cli(version / "cli")
            write_files(version, {".claude-plugin/plugin.json": '{"name": "specone"}'})
            env = clean_env(CLAUDE_CONFIG_DIR=str(tmp / "empty-config"))
            code, out = run_script(cli, ["--root", str(root), "init", "--json"], env, tmp)
            self.assertEqual(code, 0, out)
            payload = json.loads(out)
            self.assertEqual(payload["launcher"]["mode"], "plugin")
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["created"])
            self.assertEqual(
                (root / CLAUDE_MD).read_text(encoding="utf-8"), f"@AGENTS.md\n\n{PLUGIN_BLOCK}"
            )

    def test_INIT_NUDGE_AC01_no_claude_setup_no_claude_md(self) -> None:
        # INIT-NUDGE-AC01: without the Given (no claude, no `.claude/`, launcher not
        # `plugin`), no CLAUDE.md is written or listed.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", APP)
            payload = self.init_ok(root, "--tools", "codex")
            self.assertNotEqual(payload["launcher"]["mode"], "plugin")
            self.assertEqual(self.listed(payload, CLAUDE_MD), [])
            self.assertFalse((root / CLAUDE_MD).exists())

    # Target file choice

    def test_INIT_NUDGE_AC01_dot_claude_claude_md_is_target_when_root_missing(self) -> None:
        # INIT-NUDGE-AC01: no root CLAUDE.md but `.claude/CLAUDE.md` exists: that file
        # gets the block; no root CLAUDE.md is created.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, DOT_CLAUDE_MD: "# Team\n"})
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, DOT_CLAUDE_MD), ["updated"])
            self.assertEqual(self.listed(payload, CLAUDE_MD), [])
            self.assertFalse((root / CLAUDE_MD).exists())
            self.assertEqual(
                (root / DOT_CLAUDE_MD).read_text(encoding="utf-8"), f"# Team\n\n{PLUGIN_BLOCK}"
            )

    def test_INIT_NUDGE_AC01_root_claude_md_wins_over_dot_claude(self) -> None:
        # INIT-NUDGE-AC01: when both exist, the root CLAUDE.md is the target and
        # `.claude/CLAUDE.md` is left as it is.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj", {**APP, CLAUDE_MD: "# Root\n", DOT_CLAUDE_MD: "# Team\n"}
            )
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["updated"])
            self.assertEqual(self.listed(payload, DOT_CLAUDE_MD), [])
            self.assertEqual((root / DOT_CLAUDE_MD).read_text(encoding="utf-8"), "# Team\n")
            self.assertEqual(
                (root / CLAUDE_MD).read_text(encoding="utf-8"), f"# Root\n\n{PLUGIN_BLOCK}"
            )

    # Append, replace, same text

    def test_INIT_NUDGE_AC01_appends_after_blank_line_rest_unchanged(self) -> None:
        # INIT-NUDGE-AC01: a file without markers gets the block at its end after a
        # blank line, also when it already imports `@AGENTS.md` (no second import);
        # a file with no final newline still ends with exactly one newline.
        cases = {
            "plain": ("# Mine\n\nKeep it.\n", f"# Mine\n\nKeep it.\n\n{PLUGIN_BLOCK}"),
            "imports": ("@AGENTS.md\n", f"@AGENTS.md\n\n{PLUGIN_BLOCK}"),
            "no final newline": ("# Mine", f"# Mine\n\n{PLUGIN_BLOCK}"),
        }
        for name, (before, after) in cases.items():
            with self.subTest(case=name), temp_dir() as tmp:
                root = write_files(tmp / "proj", {**APP, ".claude/x": "", CLAUDE_MD: before})
                payload = self.init_ok(root)
                self.assertEqual(self.listed(payload, CLAUDE_MD), ["updated"])
                self.assertEqual((root / CLAUDE_MD).read_text(encoding="utf-8"), after)

    def test_INIT_NUDGE_AC01_empty_file_gets_block_without_blank_line(self) -> None:
        # INIT-NUDGE-AC01: an empty file gets the block with no blank line before it.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": "", CLAUDE_MD: ""})
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["updated"])
            self.assertEqual((root / CLAUDE_MD).read_text(encoding="utf-8"), PLUGIN_BLOCK)

    def test_INIT_NUDGE_AC01_replaces_only_text_between_markers(self) -> None:
        # INIT-NUDGE-AC01: a file with one pair of markers gets only the text between
        # them replaced; the lines before and after stay as they are.
        before = f"# Mine\n\n{OPEN}\nold rule\nsecond old line\n{CLOSE}\n\n## After\nkeep\n"
        after = f"# Mine\n\n{PLUGIN_BLOCK}\n## After\nkeep\n"
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": "", CLAUDE_MD: before})
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["updated"])
            self.assertEqual((root / CLAUDE_MD).read_text(encoding="utf-8"), after)

    def test_INIT_NUDGE_AC01_skill_form_replaces_plugin_form(self) -> None:
        # INIT-NUDGE-AC01: when the form changes (now `claude` in the tools line), the
        # text between the markers is replaced with the skill form.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": ""})
            self.init_ok(root)
            self.assertTrue((root / CLAUDE_MD).is_file(), "init wrote no CLAUDE.md")
            self.assertTrue((root / CLAUDE_MD).read_text(encoding="utf-8").endswith(PLUGIN_BLOCK))
            payload = self.init_ok(root, "--tools", "claude")
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["updated"])
            self.assertEqual(
                (root / CLAUDE_MD).read_text(encoding="utf-8"), f"@AGENTS.md\n\n{SKILL_BLOCK}"
            )

    def test_INIT_NUDGE_AC01_same_text_is_skipped(self) -> None:
        # INIT-NUDGE-AC01: when replacing gives the same text, the file is listed as
        # skipped and not changed; a second init run leaves every file as it is.
        existing = f"# Mine\n\n{PLUGIN_BLOCK}\nmore\n".encode()
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": "", CLAUDE_MD: existing})
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["skipped"])
            self.assertEqual((root / CLAUDE_MD).read_bytes(), existing)
            before = snapshot(root)
            again = self.init_ok(root)
            self.assertEqual(self.listed(again, CLAUDE_MD), ["skipped"])
            self.assertEqual(snapshot(root), before)

    def test_INIT_NUDGE_AC01_replace_ends_with_exactly_one_newline(self) -> None:
        # INIT-NUDGE-AC01 (Constraints: "A written file ends with exactly one
        # newline"): on replace, several trailing newlines and a missing final
        # newline both give a file that ends with exactly one newline.
        cases = {
            "newlines after close": (
                f"# Mine\n\n{OPEN}\nold rule\n{CLOSE}\n\n\n",
                f"# Mine\n\n{PLUGIN_BLOCK}",
            ),
            "newlines after text": (
                f"# Mine\n\n{OPEN}\nold rule\n{CLOSE}\nafter\n\n\n",
                f"# Mine\n\n{PLUGIN_BLOCK}after\n",
            ),
            "no final newline": (
                f"# Mine\n\n{OPEN}\nold rule\n{CLOSE}",
                f"# Mine\n\n{PLUGIN_BLOCK}",
            ),
        }
        for name, (before, after) in cases.items():
            with self.subTest(case=name), temp_dir() as tmp:
                root = write_files(tmp / "proj", {**APP, ".claude/x": "", CLAUDE_MD: before})
                payload = self.init_ok(root)
                self.assertEqual(self.listed(payload, CLAUDE_MD), ["updated"])
                self.assertEqual((root / CLAUDE_MD).read_text(encoding="utf-8"), after)

    def test_INIT_NUDGE_AC01_marker_after_non_newline_separator_is_no_marker_line(
        self,
    ) -> None:
        # INIT-NUDGE-AC01: lines are split on `\n` only. Marker text after a form
        # feed, vertical tab or U+2028 on the same line is not a marker line, so
        # the file has no markers: the block is appended and the bytes before it
        # are kept.
        for name, sep in {"form feed": "\x0c", "vertical tab": "\x0b", "U+2028": "\u2028"}.items():
            existing = f"note{sep}{OPEN}\nold rule\nend{sep}{CLOSE}\n".encode()
            with self.subTest(case=name), temp_dir() as tmp:
                root = write_files(tmp / "proj", {**APP, ".claude/x": "", CLAUDE_MD: existing})
                payload = self.init_ok(root)
                self.assertEqual(self.listed(payload, CLAUDE_MD), ["updated"])
                data = (root / CLAUDE_MD).read_bytes()
                self.assertTrue(data.startswith(existing), "the original bytes must be kept")
                self.assertEqual(data, existing + b"\n" + PLUGIN_BLOCK.encode())

    # CRLF

    def test_INIT_NUDGE_AC01_crlf_markers_match_and_line_ends_kept(self) -> None:
        # INIT-NUDGE-AC01 (Constraints): markers match after trailing whitespace is
        # stripped, so CRLF files work; existing line ends are kept and added lines
        # use `\n`.
        before = f"# Mine\r\n{OPEN}  \r\nold rule\r\n{CLOSE}\r\nafter\r\n".encode()
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": "", CLAUDE_MD: before})
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["updated"])
            data = (root / CLAUDE_MD).read_bytes()
            head = f"# Mine\r\n{OPEN}  \r\n".encode()
            tail = f"{CLOSE}\r\nafter\r\n".encode()
            self.assertTrue(data.startswith(head), data)
            self.assertTrue(data.endswith(tail), data)
            middle = data[len(head) : len(data) - len(tail)].decode("utf-8")
            self.assertEqual(middle.rstrip("\r\n"), PLUGIN_RULE)
            self.assertEqual(data.count(OPEN.encode()), 1)

    def test_INIT_NUDGE_AC01_crlf_same_text_skipped(self) -> None:
        # INIT-NUDGE-AC01: a CRLF file whose block already holds the rule is skipped
        # and its bytes are unchanged.
        existing = f"# Mine\r\n\r\n{OPEN}\r\n{PLUGIN_RULE}\r\n{CLOSE}\r\n".encode()
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": "", CLAUDE_MD: existing})
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["skipped"])
            self.assertEqual((root / CLAUDE_MD).read_bytes(), existing)

    def test_INIT_NUDGE_AC01_crlf_append_keeps_existing_bytes(self) -> None:
        # INIT-NUDGE-AC01: appending to a CRLF file keeps its bytes; the added blank
        # line and block use `\n`.
        existing = b"# Mine\r\nKeep it.\r\n"
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": "", CLAUDE_MD: existing})
            payload = self.init_ok(root)
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["updated"])
            self.assertEqual(
                (root / CLAUDE_MD).read_bytes(), existing + b"\n" + PLUGIN_BLOCK.encode()
            )

    # --dry-run and the report

    def test_INIT_NUDGE_AC01_dry_run_lists_and_writes_nothing(self) -> None:
        # INIT-NUDGE-AC01: with --dry-run nothing is written; the JSON lists the file
        # in created or updated and the report says would create or would update.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": ""})
            before = snapshot(root)
            payload = self.init_ok(root, "--dry-run")
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["created"])
            out = self.text(root, "--dry-run")
            self.assertIn(f"would create {CLAUDE_MD}", out.splitlines())
            self.assertEqual(snapshot(root), before)
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": "", CLAUDE_MD: "# Mine\n"})
            before = snapshot(root)
            payload = self.init_ok(root, "--dry-run")
            self.assertEqual(self.listed(payload, CLAUDE_MD), ["updated"])
            out = self.text(root, "--dry-run")
            self.assertIn(f"would update {CLAUDE_MD}", out.splitlines())
            self.assertEqual(snapshot(root), before)

    def test_INIT_NUDGE_AC01_text_report_lists_file(self) -> None:
        # INIT-NUDGE-AC01: the text report lists the file as created, then skipped.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": ""})
            self.assertIn(f"created {CLAUDE_MD}", self.text(root).splitlines())
            self.assertIn(f"skipped {CLAUDE_MD}", self.text(root).splitlines())

    def test_INIT_NUDGE_AC01_git_add_line_names_created_or_updated_file(self) -> None:
        # INIT-NUDGE-AC01: when init created or updated the file, the `git add` line
        # of the next steps names it.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, ".claude/x": ""})
            self.assertIn(CLAUDE_MD, git_add_line(self.text(root)))
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, DOT_CLAUDE_MD: "# Team\n"})
            added = git_add_line(self.text(root))
            self.assertIn(DOT_CLAUDE_MD, added)
            self.assertNotIn(CLAUDE_MD, added)


SKIP_CODE = "claude_md_skipped"
GIVEN = {**APP, ".claude/x": ""}


class UnsafeClaudeMdTests(InitTestCase):
    """INIT-NUDGE-AC04: an unsafe CLAUDE.md is left as it is."""

    def assert_left_alone(self, root: Path, rel: str, why: str, *extra: str) -> dict[str, Any]:
        """Runs init and checks: `rel` is skipped, one `claude_md_skipped` warning.

        The warning message must say why (it holds `why`) and must hold no
        absolute path of the project, since stored output carries no local paths.

        Args:
            root: The project root.
            rel: The target path (POSIX, relative to `root`).
            why: A fragment the message must hold (the reason for this case).
            *extra: Extra arguments after `init`.

        Returns:
            The decoded payload.
        """
        payload = self.init_ok(root, *extra)
        lists = [key for key in ("created", "updated", "skipped") if rel in payload[key]]
        self.assertEqual(lists, ["skipped"], f"{rel} must be listed as skipped only")
        found = [w for w in payload["warnings"] if w["code"] == SKIP_CODE]
        self.assertEqual(len(found), 1, f"want one {SKIP_CODE} warning: {payload['warnings']}")
        self.assertEqual(found[0]["files"], [rel])
        self.assertIsInstance(found[0]["message"], str)
        message = found[0]["message"]
        self.assertIn(why, message, "the warning must say why")
        for local in {str(root), str(root.resolve())}:
            self.assertNotIn(local, message, "the warning must hold no absolute path")
        return payload

    def assert_bytes_left(self, root: Path, files: dict[str, bytes], why: str) -> None:
        """Runs init on `files` (plus the Given) and checks CLAUDE.md is unchanged."""
        write_files(root, {**GIVEN, **files})
        self.assert_left_alone(root, CLAUDE_MD, why)
        self.assertEqual((root / CLAUDE_MD).read_bytes(), files[CLAUDE_MD])

    @POSIX_ONLY  # symlinks
    def test_INIT_NUDGE_AC04_symlink_left_alone(self) -> None:
        # INIT-NUDGE-AC04: a CLAUDE.md that is a symlink (to a file inside the
        # project) is not changed and not replaced.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**GIVEN, "real.md": "# Real\n"})
            (root / CLAUDE_MD).symlink_to(root / "real.md")
            self.assert_left_alone(root, CLAUDE_MD, "symlink")
            self.assertTrue((root / CLAUDE_MD).is_symlink())
            self.assertEqual(os.readlink(root / CLAUDE_MD), str(root / "real.md"))
            self.assertEqual((root / "real.md").read_bytes(), b"# Real\n")

    @POSIX_ONLY  # symlinks
    def test_INIT_NUDGE_AC04_dangling_symlink_left_alone(self) -> None:
        # INIT-NUDGE-AC04 (Constraints): a dangling symlink is not "missing"; it is
        # left alone, no file is created through it.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", GIVEN)
            (root / CLAUDE_MD).symlink_to(root / "gone.md")
            self.assert_left_alone(root, CLAUDE_MD, "symlink")
            self.assertTrue((root / CLAUDE_MD).is_symlink())
            self.assertFalse((root / "gone.md").exists())
            self.assertFalse((root / DOT_CLAUDE_MD).exists())

    def test_INIT_NUDGE_AC04_directory_left_alone(self) -> None:
        # INIT-NUDGE-AC04: a CLAUDE.md that is not a regular file (a folder) is left
        # as it is.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**GIVEN, f"{CLAUDE_MD}/inner.md": "x\n"})
            self.assert_left_alone(root, CLAUDE_MD, "not a regular file")
            self.assertTrue((root / CLAUDE_MD).is_dir())
            self.assertEqual(sorted(p.name for p in (root / CLAUDE_MD).iterdir()), ["inner.md"])
            self.assertEqual((root / CLAUDE_MD / "inner.md").read_bytes(), b"x\n")

    @POSIX_ONLY  # needs os.mkfifo
    def test_INIT_NUDGE_AC04_fifo_left_alone(self) -> None:
        # INIT-NUDGE-AC04: a CLAUDE.md that is a FIFO (not a regular file) is left
        # as it is and never opened.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", GIVEN)
            os.mkfifo(root / CLAUDE_MD)
            self.assert_left_alone(root, CLAUDE_MD, "not a regular file")
            self.assertFalse((root / CLAUDE_MD).is_file())

    @POSIX_ONLY  # file modes
    def test_INIT_NUDGE_AC04_unreadable_left_alone(self) -> None:
        # INIT-NUDGE-AC04: a CLAUDE.md that cannot be read is left as it is.
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root can read a mode 000 file")
        existing = b"# Mine\n"
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**GIVEN, CLAUDE_MD: existing})
            (root / CLAUDE_MD).chmod(0)
            try:
                self.assert_left_alone(root, CLAUDE_MD, "cannot be read")
            finally:
                (root / CLAUDE_MD).chmod(0o644)
            self.assertEqual((root / CLAUDE_MD).read_bytes(), existing)

    def test_INIT_NUDGE_AC04_not_utf8_left_alone(self) -> None:
        # INIT-NUDGE-AC04: a CLAUDE.md that is not UTF-8 is left as it is.
        with temp_dir() as tmp:
            self.assert_bytes_left(tmp / "proj", {CLAUDE_MD: b"# Caf\xe9\n\xff\xfe\n"}, "not UTF-8")

    def test_INIT_NUDGE_AC04_over_read_limit_left_alone(self) -> None:
        # INIT-NUDGE-AC04: a CLAUDE.md larger than the `read_text_bounded` limit is
        # left as it is.
        from specone.secrets import MAX_TEXT_BYTES

        big = b"# Big\n" + b"a" * MAX_TEXT_BYTES + b"\n"
        with temp_dir() as tmp:
            # The warning says the file is too large, not a generic read error.
            self.assert_bytes_left(tmp / "proj", {CLAUDE_MD: big}, "larger than")

    @POSIX_ONLY  # symlinks
    def test_INIT_NUDGE_AC04_claude_folder_outside_root_left_alone(self) -> None:
        # INIT-NUDGE-AC04: `.claude` symlinked outside the project makes
        # `.claude/CLAUDE.md` resolve outside the root; it is left as it is.
        existing = b"# Outside\n"
        with temp_dir() as tmp:
            outside = write_files(tmp / "outside", {"CLAUDE.md": existing})
            root = write_files(tmp / "proj", APP)
            (root / ".claude").symlink_to(outside, target_is_directory=True)
            self.assert_left_alone(root, DOT_CLAUDE_MD, "outside the project", "--tools", "claude")
            self.assertEqual((outside / "CLAUDE.md").read_bytes(), existing)
            self.assertFalse((root / CLAUDE_MD).exists())

    def test_INIT_NUDGE_AC04_bad_markers_left_alone(self) -> None:
        # INIT-NUDGE-AC04: an unpaired, repeated or out-of-order marker line leaves
        # the file as it is (one case each).
        cases = {
            "open only": f"# Mine\n{OPEN}\nold\n",
            "close only": f"# Mine\nold\n{CLOSE}\n",
            "repeated": f"{OPEN}\na\n{CLOSE}\n{OPEN}\nb\n{CLOSE}\n",
            "open twice": f"{OPEN}\n{OPEN}\na\n{CLOSE}\n",
            "out of order": f"# Mine\n{CLOSE}\nold\n{OPEN}\n",
        }
        for name, text in cases.items():
            with self.subTest(case=name), temp_dir() as tmp:
                self.assert_bytes_left(tmp / "proj", {CLAUDE_MD: text.encode()}, "marker")

    def test_INIT_NUDGE_AC04_dot_claude_bad_markers_left_alone(self) -> None:
        # INIT-NUDGE-AC04: the same holds when `.claude/CLAUDE.md` is the target.
        existing = f"# Team\n{OPEN}\nold\n".encode()
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**APP, DOT_CLAUDE_MD: existing})
            self.assert_left_alone(root, DOT_CLAUDE_MD, "marker")
            self.assertEqual((root / DOT_CLAUDE_MD).read_bytes(), existing)
            self.assertFalse((root / CLAUDE_MD).exists())

    # Races and write errors after the plan (write_claude_md, INIT-NUDGE-AC04).

    @contextlib.contextmanager
    def after_plan(self, change: Callable[[], object]) -> Iterator[None]:
        """Runs `change` right after `apply_plan`, before CLAUDE.md is written."""
        module = init_module()
        original = module.apply_plan

        def wrapper(root: Path, plan: Any) -> list[str]:
            unwritten: list[str] = original(root, plan)  # INIT-AGENTS-AC03: paths left unwritten
            change()
            return unwritten

        with mock.patch.object(module, "apply_plan", wrapper):
            yield

    def assert_no_temp(self, folder: Path) -> None:
        """No `.CLAUDE.md.*` temp file is left in `folder`."""
        left = [p.name for p in folder.iterdir() if p.name.startswith(".CLAUDE.md.")]
        self.assertEqual(left, [], "a temp file was left behind")

    def test_INIT_NUDGE_AC04_create_file_appeared_after_plan_left_alone(self) -> None:
        # INIT-NUDGE-AC04: a CLAUDE.md that appears between the plan and the write
        # is not overwritten.
        theirs = b"# Theirs\n"
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", GIVEN)
            with self.after_plan(lambda: (root / CLAUDE_MD).write_bytes(theirs)):
                self.assert_left_alone(root, CLAUDE_MD, "appeared")
            self.assertEqual((root / CLAUDE_MD).read_bytes(), theirs)

    def test_INIT_NUDGE_AC04_create_open_denied_left_alone(self) -> None:
        # INIT-NUDGE-AC04: when CLAUDE.md cannot be created (permission denied),
        # nothing is created and the warning says it cannot be written.
        real_open = os.open

        def fake_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
            if os.path.basename(os.fspath(path)) == CLAUDE_MD:
                raise PermissionError(errno.EACCES, "Permission denied")
            return real_open(path, flags, *args, **kwargs)

        with temp_dir() as tmp:
            root = write_files(tmp / "proj", GIVEN)
            with mock.patch("os.open", fake_open):
                self.assert_left_alone(root, CLAUDE_MD, "cannot be written")
            self.assertFalse(os.path.lexists(root / CLAUDE_MD))

    def test_INIT_NUDGE_AC04_create_write_error_left_alone(self) -> None:
        # INIT-NUDGE-AC04: a write error while filling a new CLAUDE.md (disk full)
        # gives a skip with a warning, not a traceback, and leaves no half file.
        real_open = os.open
        real_fdopen = os.fdopen
        ours: set[int] = set()

        class FailingHandle:
            def __init__(self, handle: Any) -> None:
                self.handle = handle

            def __enter__(self) -> FailingHandle:
                return self

            def __exit__(self, *exc: object) -> None:
                self.handle.close()

            def write(self, data: bytes) -> int:
                raise OSError(errno.ENOSPC, "No space left on device")

            def close(self) -> None:
                self.handle.close()

        def fake_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
            fd = real_open(path, flags, *args, **kwargs)
            if os.path.basename(os.fspath(path)) == CLAUDE_MD:
                ours.add(fd)
            return fd

        def fake_fdopen(fd: int, *args: Any, **kwargs: Any) -> Any:
            handle = real_fdopen(fd, *args, **kwargs)
            return FailingHandle(handle) if fd in ours else handle

        with temp_dir() as tmp:
            root = write_files(tmp / "proj", GIVEN)
            with mock.patch("os.open", fake_open), mock.patch("os.fdopen", fake_fdopen):
                self.assert_left_alone(root, CLAUDE_MD, "cannot be written")
            self.assertTrue(ours, "the test did not reach the CLAUDE.md write")
            self.assertFalse(os.path.lexists(root / CLAUDE_MD), "a half-written file was left")

    @POSIX_ONLY  # symlinks
    def test_INIT_NUDGE_AC04_update_became_symlink_after_plan_left_alone(self) -> None:
        # INIT-NUDGE-AC04: a CLAUDE.md swapped for a symlink after the plan is not
        # followed or replaced; the symlink and its target stay as they are.
        target = b"# Target\n"

        def swap() -> None:
            (root / CLAUDE_MD).unlink()
            (root / CLAUDE_MD).symlink_to(root / "real.md")

        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**GIVEN, CLAUDE_MD: "# Mine\n", "real.md": target})
            with self.after_plan(swap):
                self.assert_left_alone(root, CLAUDE_MD, "symlink")
            self.assertTrue((root / CLAUDE_MD).is_symlink())
            self.assertEqual(os.readlink(root / CLAUDE_MD), str(root / "real.md"))
            self.assertEqual((root / "real.md").read_bytes(), target)

    def test_INIT_NUDGE_AC04_update_temp_or_replace_error_left_alone(self) -> None:
        # INIT-NUDGE-AC04: when the temp file cannot be made or the rename fails,
        # the original bytes stay and no temp file is left in the folder.
        existing = b"# Mine\n"
        real_mkstemp = tempfile.mkstemp
        real_replace = os.replace

        def fake_mkstemp(*args: Any, **kwargs: Any) -> tuple[int, str]:
            if str(kwargs.get("prefix", "")).startswith(".CLAUDE.md"):
                raise OSError(errno.EACCES, "Permission denied")
            return real_mkstemp(*args, **kwargs)

        def fake_replace(src: Any, dst: Any, *args: Any, **kwargs: Any) -> None:
            if os.path.basename(os.fspath(dst)) == CLAUDE_MD:
                raise OSError(errno.EXDEV, "Cross-device link")
            real_replace(src, dst, *args, **kwargs)

        cases: dict[str, Any] = {
            "mkstemp": mock.patch("tempfile.mkstemp", fake_mkstemp),
            "replace": mock.patch("os.replace", fake_replace),
        }
        for name, patcher in cases.items():
            with self.subTest(case=name), temp_dir() as tmp:
                root = write_files(tmp / "proj", {**GIVEN, CLAUDE_MD: existing})
                with patcher:
                    self.assert_left_alone(root, CLAUDE_MD, "cannot be written")
                self.assertEqual((root / CLAUDE_MD).read_bytes(), existing)
                self.assert_no_temp(root)

    @POSIX_ONLY  # file modes
    def test_INIT_NUDGE_AC04_update_read_only_left_alone(self) -> None:
        # INIT-NUDGE-AC04: a read-only CLAUDE.md (mode 0444) cannot be written, so
        # it is left as it is; the rename must not replace it.
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root can write a mode 0444 file")
        existing = b"# Mine\n"
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {**GIVEN, CLAUDE_MD: existing})
            (root / CLAUDE_MD).chmod(0o444)
            try:
                self.assert_left_alone(root, CLAUDE_MD, "cannot be written")
                self.assertEqual((root / CLAUDE_MD).read_bytes(), existing)
                self.assertEqual(stat.S_IMODE((root / CLAUDE_MD).stat().st_mode), 0o444)
                self.assert_no_temp(root)
            finally:
                (root / CLAUDE_MD).chmod(0o644)


RULE_OFF = "[init]\nrule = false\n"
OFF_LINE = "rule: off ([init] rule = false)"


def with_config(root: Path, table: str) -> Path:
    """Writes `.specone/config.toml` holding only `table` below `root`."""
    return write_files(root, {".specone/config.toml": table})


class RuleOffTests(InitTestCase):
    """INIT-NUDGE-AC03: the rule can be turned off."""

    def assert_off(self, payload: dict[str, Any], *rels: str) -> None:
        """Checks `rule` is off, no `rels` in any list and no skip warning."""
        self.assertEqual(payload.get("rule"), "off", "specone.init/1 must have rule: off")
        for rel in rels:
            lists = [key for key in ("created", "updated", "skipped") if rel in payload[key]]
            self.assertEqual(lists, [], f"{rel} must be in no list when the rule is off")
        codes = [w["code"] for w in payload["warnings"]]
        self.assertNotIn(SKIP_CODE, codes)

    def test_INIT_NUDGE_AC03_off_creates_no_claude_md(self) -> None:
        # INIT-NUDGE-AC03: with `[init] rule = false` and the AC01 Given (a `.claude/`
        # folder, or `--tools claude`), no CLAUDE.md is created or listed.
        for extra in ((), ("--tools", "claude")):
            with self.subTest(extra=extra), temp_dir() as tmp:
                root = with_config(write_files(tmp / "proj", GIVEN), RULE_OFF)
                payload = self.init_ok(root, *extra)
                self.assert_off(payload, CLAUDE_MD, DOT_CLAUDE_MD)
                self.assertFalse((root / CLAUDE_MD).exists())
                self.assertFalse((root / DOT_CLAUDE_MD).exists())

    def test_INIT_NUDGE_AC03_off_leaves_existing_claude_md(self) -> None:
        # INIT-NUDGE-AC03: an existing CLAUDE.md (without a block, with an old block,
        # with bad markers) or `.claude/CLAUDE.md` is left byte for byte, unlisted,
        # with no `claude_md_skipped` warning.
        cases = {
            "no block": (CLAUDE_MD, b"# Mine\n"),
            "old block": (CLAUDE_MD, f"# Mine\n\n{OPEN}\nold rule\n{CLOSE}\n".encode()),
            "bad markers": (CLAUDE_MD, f"# Mine\n{OPEN}\nold\n".encode()),
            "crlf": (CLAUDE_MD, b"# Mine\r\nKeep it.\r\n"),
            "dot claude": (DOT_CLAUDE_MD, b"# Team\n"),
        }
        for name, (rel, existing) in cases.items():
            with self.subTest(case=name), temp_dir() as tmp:
                root = write_files(tmp / "proj", {**GIVEN, rel: existing})
                with_config(root, RULE_OFF)
                payload = self.init_ok(root)
                self.assert_off(payload, CLAUDE_MD, DOT_CLAUDE_MD)
                self.assertEqual((root / rel).read_bytes(), existing)
                if rel == DOT_CLAUDE_MD:
                    self.assertFalse((root / CLAUDE_MD).exists())

    def test_INIT_NUDGE_AC03_off_dry_run_json(self) -> None:
        # INIT-NUDGE-AC03: with --dry-run the JSON also has rule: off and no CLAUDE.md
        # entry; nothing is written.
        with temp_dir() as tmp:
            root = with_config(write_files(tmp / "proj", GIVEN), RULE_OFF)
            before = snapshot(root)
            payload = self.init_ok(root, "--dry-run")
            self.assert_off(payload, CLAUDE_MD, DOT_CLAUDE_MD)
            self.assertEqual(snapshot(root), before)

    def test_INIT_NUDGE_AC03_off_report_line_also_dry_run(self) -> None:
        # INIT-NUDGE-AC03: for a project set up for Claude Code, the text report has
        # the line `rule: off ([init] rule = false)`, also with --dry-run, and does not
        # list CLAUDE.md.
        for extra in (("--dry-run",), ()):
            with self.subTest(extra=extra), temp_dir() as tmp:
                root = with_config(write_files(tmp / "proj", GIVEN), RULE_OFF)
                code, out, _err = run_cli(["--root", str(root), "init", *extra])
                self.assertEqual(code, 0, out)
                lines = [ln.strip() for ln in out.splitlines()]
                self.assertIn(OFF_LINE, lines, "the report must say the rule is off")
                for verb in ("created", "updated", "skipped", "would create", "would update"):
                    self.assertNotIn(f"{verb} {CLAUDE_MD}", lines)
                self.assertNotIn(CLAUDE_MD, git_add_line(out))
                self.assertFalse((root / CLAUDE_MD).exists())

    def test_INIT_NUDGE_AC03_rule_on_by_default(self) -> None:
        # INIT-NUDGE-AC03: no config, or a config without `[init] rule`, gives
        # rule: on, and the AC01 Given still gets CLAUDE.md; no off line.
        for config in (None, "specs_dir = 'specs/features'\n", "[init]\n"):
            with self.subTest(config=config), temp_dir() as tmp:
                root = write_files(tmp / "proj", GIVEN)
                if config is not None:
                    with_config(root, config)
                payload = self.init_ok(root, "--dry-run")
                self.assertEqual(payload.get("rule"), "on")
                self.assertIn(CLAUDE_MD, payload["created"])
                code, out, _err = run_cli(["--root", str(root), "init", "--dry-run"])
                self.assertEqual(code, 0, out)
                self.assertNotIn(OFF_LINE, [ln.strip() for ln in out.splitlines()])

    def test_INIT_NUDGE_AC03_non_boolean_values_count_as_on(self) -> None:
        # INIT-NUDGE-AC03: any value other than the TOML boolean false counts as on:
        # true, the string "false", 0, "off", an array, a table.
        values = ("true", '"false"', "0", '"off"', "[false]", "{ value = false }")
        for value in values:
            with self.subTest(value=value), temp_dir() as tmp:
                root = with_config(write_files(tmp / "proj", GIVEN), f"[init]\nrule = {value}\n")
                payload = self.init_ok(root)
                self.assertEqual(payload.get("rule"), "on")
                self.assertEqual(
                    [k for k in ("created", "updated", "skipped") if CLAUDE_MD in payload[k]],
                    ["created"],
                )
                self.assertEqual(
                    (root / CLAUDE_MD).read_text(encoding="utf-8"), f"@AGENTS.md\n\n{PLUGIN_BLOCK}"
                )

    def test_INIT_NUDGE_AC03_off_rule_only_in_init_table(self) -> None:
        # INIT-NUDGE-AC03: only `[init] rule = false` turns it off; a top-level
        # `rule = false` or another table's `rule = false` does not.
        for config in ("rule = false\n", "[quick]\nrule = false\n"):
            with self.subTest(config=config), temp_dir() as tmp:
                root = with_config(write_files(tmp / "proj", GIVEN), config)
                payload = self.init_ok(root, "--dry-run")
                self.assertEqual(payload.get("rule"), "on")
                self.assertIn(CLAUDE_MD, payload["created"])

    def test_INIT_NUDGE_AC03_agents_template_not_affected(self) -> None:
        # INIT-NUDGE-AC03: with the rule off, AGENTS.md is still the full template
        # (with the small-edits sentence), and the shown section for an existing
        # AGENTS.md has it too.
        with temp_dir() as tmp:
            root = with_config(write_files(tmp / "proj", GIVEN), RULE_OFF)
            payload = self.init_ok(root)
            self.assertEqual(payload.get("rule"), "off")
            self.assertIn("AGENTS.md", payload["created"])
            agents = (root / "AGENTS.md").read_text(encoding="utf-8")
            self.assertEqual(agents, CLI_AGENTS.read_text(encoding="utf-8"))
            self.assertIn(SMALL_EDITS, flat(agents))
        with temp_dir() as tmp:
            existing = b"# Our own agent notes\n"
            root = write_files(tmp / "proj", {**GIVEN, "AGENTS.md": existing})
            with_config(root, RULE_OFF)
            payload = self.init_ok(root)
            self.assertEqual(payload.get("rule"), "off")
            # INIT-AGENTS-AC03: the section is appended, small-edits sentence included.
            written = (root / "AGENTS.md").read_bytes()
            self.assertTrue(written.startswith(existing + b"\n<!-- specone -->\n"), written)
            self.assertIn(SMALL_EDITS, flat(written.decode("utf-8")))


if __name__ == "__main__":
    unittest.main()
