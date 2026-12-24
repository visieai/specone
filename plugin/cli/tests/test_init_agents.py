"""Tests for INIT-AGENTS.

A plain init sets up the agents it finds and adds the specone section to an
existing AGENTS.md.
"""

from __future__ import annotations

import os
import tempfile
import tomllib
import unittest
import unittest.mock
from pathlib import Path

from tests.support import run_cli
from tests.test_init import TEMPLATES, InitTestCase, init_module

AGENTS_DIR = ".agents/skills"


def project(
    tmp: str, files: dict[str, str], folders: tuple[str, ...] = (), name: str = "proj"
) -> Path:
    """A small Python project with the given files and folders."""
    root = Path(tmp) / name
    root.mkdir()
    (root / "app.py").write_text("", encoding="utf-8")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    for rel in folders:
        (root / rel).mkdir(parents=True, exist_ok=True)
    return root


def block(newline: str = "\n") -> str:
    """The comment-marked specone block init appends (INIT-AGENTS-AC03)."""
    template = (TEMPLATES / "AGENTS.md").read_text(encoding="utf-8")
    text = f"<!-- specone -->\n{init_module().agents_section(template)}<!-- /specone -->\n"
    return text.replace("\n", newline)


class DetectAC01(InitTestCase):
    """INIT-AGENTS-AC01: a plain init sets up the agents it finds."""

    def test_INIT_AGENTS_AC01_detected_tools_planned_and_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {".github/copilot-instructions.md": "x\n"}, (".cursor",))
            payload = self.init_ok(root)
            self.assertEqual(
                payload["tools_detected"],
                [
                    {"tool": "cursor", "marker": ".cursor"},
                    {"tool": "copilot", "marker": ".github/copilot-instructions.md"},
                ],
            )
            self.assertEqual({i["tool"] for i in payload["tools"]}, {"cursor", "copilot"})
            self.assertTrue((root / AGENTS_DIR / "specone-spec" / "SKILL.md").is_file())
            config = tomllib.loads((root / ".specone/config.toml").read_text(encoding="utf-8"))
            self.assertEqual(config["tools"], ["cursor", "copilot"])

    def test_INIT_AGENTS_AC01_same_plan_as_tools_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            a = project(tmp, {}, (".codex",), name="a")
            b = project(tmp, {}, (), name="b")
            plain = self.init_ok(a, "--dry-run")
            given = self.init_ok(b, "--dry-run", "--tools", "codex")
            strip = [(i["tool"], i["path"], i["method"]) for i in plain["tools"]]
            self.assertEqual(strip, [(i["tool"], i["path"], i["method"]) for i in given["tools"]])
            self.assertFalse((a / AGENTS_DIR).exists())
            self.assertFalse((a / ".specone").exists())

    def test_INIT_AGENTS_AC01_text_line_and_no_marker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"opencode.json": "{}\n"}, (".opencode",))
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            self.assertIn("detected: opencode (from opencode.json); pass --tools to choose", out)
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {}, (".claude", ".zed"))
            payload = self.init_ok(root)
            self.assertEqual(payload["tools_detected"], [])
            self.assertEqual(payload["tools"], [])

    def test_INIT_AGENTS_AC01_broken_link_does_not_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {}, ())
            os.symlink(root / "missing", root / ".windsurf")
            self.assertEqual(self.init_ok(root, "--dry-run")["tools_detected"], [])


class ToolsOffAC02(InitTestCase):
    """INIT-AGENTS-AC02: an explicit or recorded tool list turns detection off."""

    def test_INIT_AGENTS_AC02_explicit_and_recorded_tools_win(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {".github/copilot-instructions.md": "x\n"}, (".cursor",))
            first = self.init_ok(root, "--tools", "codex")
            self.assertEqual(first["tools_detected"], [])
            self.assertEqual({i["tool"] for i in first["tools"]}, {"codex"})
            again = self.init_ok(root)
            self.assertEqual(again["tools_detected"], [])
            self.assertEqual({i["tool"] for i in again["tools"]}, {"codex"})


class AgentsFileAC03(InitTestCase):
    """INIT-AGENTS-AC03: an existing AGENTS.md gets the specone section."""

    def test_INIT_AGENTS_AC03_block_appended_rest_unchanged(self) -> None:
        cases = {
            "lf": (b"# Ours\n\nRule one.\n", b"# Ours\n\nRule one.\n\n" + block().encode()),
            "no-newline": (b"# Ours", b"# Ours\n\n" + block().encode()),
            "empty": (b"", block().encode()),
            "crlf": (b"# Ours\r\nRule.\r\n", b"# Ours\r\nRule.\r\n\r\n" + block("\r\n").encode()),
        }
        for name, (before, after) in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as tmp:
                root = project(tmp, {})
                (root / "AGENTS.md").write_bytes(before)
                payload = self.init_ok(root)
                self.assertEqual((root / "AGENTS.md").read_bytes(), after)
                self.assertIn("AGENTS.md", payload["updated"])
                self.assertIsNone(payload["agents_section"])
                again = self.init_ok(root)
                self.assertIn("AGENTS.md", again["skipped"])
                self.assertEqual((root / "AGENTS.md").read_bytes(), after)

    def test_INIT_AGENTS_AC03_text_and_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"AGENTS.md": "# Ours\n"})
            code, out, _err = run_cli(["--root", str(root), "init", "--dry-run"])
            self.assertEqual(code, 0, out)
            self.assertIn("<!-- specone -->", out)
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "# Ours\n")
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            self.assertIn("AGENTS.md", out)
            self.assertNotIn("add this section", out)

    def test_INIT_AGENTS_AC03_launcher_named_is_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"AGENTS.md": "Run .specone/bin/specone next.\n"})
            payload = self.init_ok(root)
            self.assertIn("AGENTS.md", payload["skipped"])
            self.assertEqual(
                (root / "AGENTS.md").read_text(encoding="utf-8"), "Run .specone/bin/specone next.\n"
            )

    def test_INIT_AGENTS_AC03_link_or_bad_utf8_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"real.md": "# Ours\n"})
            os.symlink(root / "real.md", root / "AGENTS.md")
            payload = self.init_ok(root)
            self.assertIsNotNone(payload["agents_section"])
            self.assertEqual((root / "real.md").read_text(encoding="utf-8"), "# Ours\n")
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {})
            (root / "AGENTS.md").write_bytes(b"\xff\xfe bad\n")
            payload = self.init_ok(root)
            self.assertIsNotNone(payload["agents_section"])
            self.assertEqual((root / "AGENTS.md").read_bytes(), b"\xff\xfe bad\n")

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "needs POSIX file modes, not root")
    def test_INIT_AGENTS_AC03_unwritable_falls_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"AGENTS.md": "# Ours\n"})
            os.chmod(root / "AGENTS.md", 0o444)
            try:
                payload = self.init_ok(root)
                self.assertIsNotNone(payload["agents_section"])
                self.assertIn("AGENTS.md", payload["skipped"])
                self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "# Ours\n")
            finally:
                os.chmod(root / "AGENTS.md", 0o644)


class AgentsWriteFailureAC03(unittest.TestCase):
    """INIT-AGENTS-AC03 (review F1): a write that fails half way leaves the file as it was."""

    def test_INIT_AGENTS_AC03_failed_write_keeps_old_bytes(self) -> None:
        init = init_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"AGENTS.md": "# Ours\nKeep me.\n"})
            plan = init.InitPlan(
                (init.PlannedFile("AGENTS.md", "update", "# Ours\nKeep me.\n\nNEW\n", None),),
                (),
                "## specone\n",
                None,
                "common",
                (),
            )
            real_open = open

            class Broken:
                def __init__(self, handle: object) -> None:
                    self.handle = handle

                def __enter__(self) -> Broken:
                    return self

                def __exit__(self, *exc: object) -> None:
                    self.handle.close()  # type: ignore[attr-defined]

                def __getattr__(self, name: str) -> object:
                    return getattr(self.handle, name)

                def write(self, data: object) -> int:
                    self.handle.write(data[:2])  # type: ignore[attr-defined,index]
                    self.handle.flush()  # type: ignore[attr-defined]
                    raise OSError(28, "No space left on device")

            def fake_open(path: object, mode: str = "r", *args: object, **kwargs: object) -> object:
                handle = real_open(path, mode, *args, **kwargs)  # type: ignore[call-overload]
                return (
                    Broken(handle)
                    if str(path).endswith("AGENTS.md") and "r" not in mode
                    else handle
                )

            with unittest.mock.patch("builtins.open", fake_open):
                unwritten = init.apply_plan(root, plan)
            self.assertEqual(unwritten, ["AGENTS.md"])
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "# Ours\nKeep me.\n")

    def test_INIT_AGENTS_AC03_failed_flush_keeps_old_bytes(self) -> None:
        # INIT-AGENTS-AC03 (fix 2026-12-24): a flush that fails after part of the
        # block reached the disk; like a buffered file, truncate flushes first.
        init = init_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp, {"AGENTS.md": "# Ours\n"})
            plan = init.InitPlan(
                (init.PlannedFile("AGENTS.md", "update", "# Ours\n\nNEW\n", None),),
                (),
                "## specone\n",
                None,
                "common",
                (),
            )
            real_open = open

            class FullDisk:
                def __init__(self, handle: object) -> None:
                    self.handle = handle
                    self.pending = b""

                def __enter__(self) -> FullDisk:
                    return self

                def __exit__(self, *exc: object) -> None:
                    self.handle.close()  # type: ignore[attr-defined]

                def write(self, data: bytes) -> int:
                    self.pending += data
                    return len(data)

                def flush(self) -> None:
                    self.handle.write(self.pending[:2])  # type: ignore[attr-defined]
                    self.handle.flush()  # type: ignore[attr-defined]
                    self.pending = self.pending[2:]
                    raise OSError(28, "No space left on device")

                def truncate(self, size: int) -> int:
                    self.flush()
                    return 0  # pragma: no cover - flush always raises

            def fake_open(path: object, mode: str = "r", *args: object, **kwargs: object) -> object:
                handle = real_open(path, mode, *args, **kwargs)  # type: ignore[call-overload]
                return (
                    FullDisk(handle)
                    if str(path).endswith("AGENTS.md") and "r" not in mode
                    else handle
                )

            with unittest.mock.patch("builtins.open", fake_open):
                unwritten = init.apply_plan(root, plan)
            self.assertEqual(unwritten, ["AGENTS.md"])
            self.assertEqual((root / "AGENTS.md").read_bytes(), b"# Ours\n")


if __name__ == "__main__":
    unittest.main()
