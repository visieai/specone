"""Tests for `specone guard`, the plugin's PreToolUse hook (spec: SECRET-GUARD).

The hook gets Claude Code's PreToolUse JSON on stdin. It refuses a call that
names a secret file (the CLI's own secret list) with a `deny` decision, and
lets everything else through without output.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

CLI_DIR = Path(__file__).resolve().parents[1]
SRC = CLI_DIR / "src"
PLUGIN = CLI_DIR.parent
HOOKS = PLUGIN / "hooks" / "hooks.json"
GUARD_TOOLS = ("Read", "Grep", "Glob", "Edit", "Write", "MultiEdit", "NotebookEdit", "Bash")


def guard(payload: Any, cwd: Path | None = None) -> tuple[int, str, str]:
    """Runs `specone guard` with a hook payload on stdin.

    Args:
        payload: A dict (sent as JSON) or a raw string.
        cwd: The folder to run in (default: a fresh temp folder).

    Returns:
        The exit code, stdout and stderr.
    """
    data = payload if isinstance(payload, str) else json.dumps(payload)
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [sys.executable, "-m", "specone", "guard"],
            input=data,
            capture_output=True,
            text=True,
            cwd=cwd or tmp,
            env={**os.environ, "PYTHONPATH": str(SRC)},
            timeout=30,
            check=False,
        )
    return proc.returncode, proc.stdout, proc.stderr


def call(tool: str, **tool_input: Any) -> dict[str, Any]:
    """A PreToolUse payload for one tool call."""
    return {
        "session_id": "s",
        "hook_event_name": "PreToolUse",
        "cwd": "/project",
        "tool_name": tool,
        "tool_input": tool_input,
    }


class GuardCase(unittest.TestCase):
    """Helpers for reading the hook's decision."""

    def assert_denied(self, payload: dict[str, Any], name: str) -> None:
        code, out, _err = guard(payload)
        self.assertEqual(code, 0, out)
        decision = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn(name, decision["permissionDecisionReason"])
        self.assertIn("yourself", decision["permissionDecisionReason"])

    def assert_allowed(self, payload: Any, cwd: Path | None = None) -> None:
        code, out, _err = guard(payload, cwd)
        self.assertEqual((code, out.strip()), (0, ""))


class FileToolsAC01Test(GuardCase):
    """SECRET-GUARD-AC01: file tools are refused on secret files."""

    def test_SECRET_GUARD_AC01_read_edit_write_refused(self) -> None:
        cases = [
            (call("Read", file_path="/project/.env"), ".env"),
            (call("Read", file_path="/project/.env.local"), ".env.local"),
            (call("Edit", file_path="deploy/key.pem", old_string="a", new_string="b"), "key.pem"),
            (call("Write", file_path="/home/u/.ssh/id_rsa", content="x"), "id_rsa"),
            (call("MultiEdit", file_path="config/credentials.json", edits=[]), "credentials.json"),
            (call("NotebookEdit", notebook_path="/project/.npmrc", new_source="x"), ".npmrc"),
            (call("Read", file_path="/project/.ENV.local"), ".ENV.local"),
        ]
        for payload, name in cases:
            with self.subTest(tool=payload["tool_name"], name=name):
                self.assert_denied(payload, name)

    def test_SECRET_GUARD_AC01_path_folder_and_project_patterns_refused(self) -> None:
        # SECRET-GUARD-AC01 (amended with SECRET-LIST): the list's path and folder
        # patterns and the project's `[secrets] files` entries are refused too.
        cases = [
            (call("Read", file_path="deploy/.kube/config"), ".kube/config"),
            (call("Edit", file_path="/home/u/.ssh/config", old_string="a", new_string="b"),
             ".ssh/config"),
        ]  # fmt: skip
        for payload, name in cases:
            with self.subTest(name=name):
                self.assert_denied(payload, name)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".specone").mkdir()
            (root / ".specone" / "config.toml").write_text(
                '[secrets]\nfiles = ["certs/"]\n', encoding="utf-8"
            )
            payload = call("Read", file_path="certs/a.crt")
            payload["cwd"] = str(root)
            self.assert_denied(payload, "certs/a.crt")
            self.assert_allowed({**payload, "tool_input": {"file_path": "src/a.crt"}})

    def test_SECRET_GUARD_AC01_subagent_call_refused_too(self) -> None:
        payload = {**call("Read", file_path=".env"), "agent_id": "a1", "agent_type": "test-writer"}
        self.assert_denied(payload, ".env")


class SearchAndShellAC02Test(GuardCase):
    """SECRET-GUARD-AC02: searches and shell commands that name a secret file."""

    def test_SECRET_GUARD_AC02_grep_and_glob_naming_a_secret(self) -> None:
        cases = [
            (call("Grep", pattern="KEY", path="/project/.env"), ".env"),
            (call("Grep", pattern="KEY", glob=".env*"), ".env"),
            (call("Glob", pattern="**/*.pem"), ".pem"),
            (call("Glob", pattern="secrets/id_ed25519*"), "id_ed25519"),
        ]
        for payload, name in cases:
            with self.subTest(payload=payload["tool_input"]):
                self.assert_denied(payload, name)

    def test_SECRET_GUARD_AC02_shell_commands_naming_a_secret(self) -> None:
        for command, name in [
            ("cat .env", ".env"),
            ("cp .env /tmp/x", ".env"),
            ("echo x > .env", ".env"),
            ("echo x >.env.local", ".env.local"),
            ('source "./.env"', ".env"),
            ("tail -n 5 config/credentials.yml && ls", "credentials.yml"),
            ("cat .env*", ".env"),
        ]:
            with self.subTest(command=command):
                self.assert_denied(call("Bash", command=command), name)

    def test_SECRET_GUARD_AC02_hidden_names_are_refused(self) -> None:
        # SECRET-GUARD-AC02 (v0.7 security review, CWE-184): inner wildcards,
        # `NAME=value` words and a harmless-named link to a secret are refused.
        for command in ("cat .e?v", "cat ./[.]env", "cat ./*.p?m", "X=.env sh -c 'cat $X'"):
            with self.subTest(command=command):
                code, out, _err = guard(call("Bash", command=command))
                self.assertEqual(code, 0)
                self.assertIn('"deny"', out)
        for command in ("ls *", "cat *.md", "ls .*", "grep -r TODO ."):
            with self.subTest(command=command):
                self.assert_allowed(call("Bash", command=command))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("X=1\n", encoding="utf-8")
            (root / "notes.txt").symlink_to(root / ".env")
            payload = call("Read", file_path="notes.txt")
            payload["cwd"] = str(root)
            code, out, _err = guard(payload)
            self.assertIn('"deny"', out)
            self.assertIn(".env", out)

    def test_SECRET_GUARD_AC02_other_commands_and_searches_allowed(self) -> None:
        for payload in [
            call("Bash", command="ls -la"),
            call("Bash", command="cat README.md"),
            call("Bash", command="grep -r TODO src"),
            call("Bash", command="python -m pytest -q"),
            call("Grep", pattern="API_KEY", path="src"),
            call("Glob", pattern="**/*.py"),
            call("Read", file_path="/project/env.py"),
            call("Edit", file_path="settings.py", old_string="a", new_string="b"),
        ]:
            with self.subTest(payload=payload["tool_input"]):
                self.assert_allowed(payload)


class NeverBreaksAC03Test(GuardCase):
    """SECRET-GUARD-AC03: everything else goes on; the hook never breaks a session."""

    def test_SECRET_GUARD_AC03_bad_input_is_allowed(self) -> None:
        for payload in [
            "not json",
            "",
            "[1, 2]",
            {"tool_name": "Read"},
            {"tool_name": "Read", "tool_input": "x"},
            {"tool_name": "Bash", "tool_input": {"command": 'echo "unclosed'}},
            {"tool_name": "Unknown", "tool_input": {"file_path": ".env"}},
        ]:
            with self.subTest(payload=payload):
                self.assert_allowed(payload)

    def test_SECRET_GUARD_AC03_broken_project_config_does_not_block(self) -> None:
        # A broken config must not turn into exit 2, which Claude Code reads as "block".
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".specone").mkdir()
            (root / ".specone" / "config.toml").write_text("not = [valid", encoding="utf-8")
            self.assert_allowed(call("Read", file_path="README.md"), cwd=root)

    def test_SECRET_GUARD_AC03_does_no_waiting_work(self) -> None:
        # SECRET-GUARD-AC03 (amended 2026-12-23, and with SECRET-LIST-AC06): the
        # hook does not wait. It reads only the hook input and the project's
        # `.specone/config.toml`, and starts no network call or other process, so
        # a busy machine cannot slow it down. No wall-clock limit is checked.
        import importlib
        import io
        from unittest import mock

        from specone.guard import hook_main

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / ".specone").mkdir()
        config = root / ".specone" / "config.toml"
        config.write_text('[secrets]\nfiles = ["certs/"]\n', encoding="utf-8")
        (root / "src").mkdir()

        def in_project(payload: dict[str, Any]) -> dict[str, Any]:
            return {**payload, "cwd": str(root / "src")}

        payloads: list[Any] = [
            call("Read", file_path="README.md"),
            call("Edit", file_path="settings.py", old_string="a", new_string="b"),
            call("Grep", pattern="API_KEY", path="src"),
            call("Glob", pattern="**/*.py"),
            call("Bash", command="ls -la"),
            call("Bash", command="python -m pytest -q"),
            # An allowed `specone <command> --help --force` reads no CLI source file.
            call("Bash", command="specone state --help --force"),
            in_project(call("Read", file_path="README.md")),
            in_project(call("Bash", command="cat main.py")),
            in_project(call("Bash", command="specone state --help --force")),
            "not json",
            "",
            {"tool_name": "Read"},
            {"tool_name": "Bash", "tool_input": {"command": 'echo "unclosed'}},
        ]
        real_os_open = os.open
        opened: list[str] = []

        def os_open(path: Any, *args: Any, **kwargs: Any) -> int:
            # The one file the hook may read: the project's config.
            if os.path.realpath(path) != os.path.realpath(config):
                raise AssertionError(f"os.open {path}")
            opened.append(str(path))
            return real_os_open(path, *args, **kwargs)

        # Reading anything but stdin, network calls, new processes and sleeping.
        watched = [
            "builtins.open",
            "io.open",
            "os.scandir",
            "os.listdir",
            "os.system",
            "os.popen",
            "os.fork",
            "os.posix_spawn",
            "os.posix_spawnp",
            "os.execv",
            "os.execve",
            "subprocess.Popen",
            "socket.socket",
            "socket.create_connection",
            "socket.getaddrinfo",
            "time.sleep",
        ]
        present = [
            target
            for target in watched
            if hasattr(importlib.import_module(target.rsplit(".", 1)[0]), target.rsplit(".", 1)[1])
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                data = payload if isinstance(payload, str) else json.dumps(payload)
                stdin, stdout = io.StringIO(data), io.StringIO()
                patches = [mock.patch(t, side_effect=AssertionError(t)) for t in present]
                mocks = [patch.start() for patch in patches]
                opener = mock.patch("os.open", side_effect=os_open)
                opener.start()
                opened.clear()
                try:
                    code = hook_main(stdin, stdout)
                finally:
                    opener.stop()
                    for patch in reversed(patches):
                        patch.stop()
                used = [t for t, m in zip(present, mocks, strict=True) if m.called]
                self.assertEqual(used, [])
                in_root = isinstance(payload, dict) and payload.get("cwd") == str(root / "src")
                # Inside the project the config is read once; elsewhere nothing.
                self.assertEqual(len(opened), 1 if in_root else 0, opened)
                self.assertEqual(code, 0)
                self.assertEqual(stdout.getvalue(), "")
                # The whole hook input was read.
                self.assertEqual(stdin.read(), "")

    def test_SECRET_GUARD_AC03_command_names_need_no_source_read(self) -> None:
        # SECRET-GUARD-AC03: the command names the `--force` check needs are a
        # constant in the hook, equal to the CLI's registered commands, so the
        # hook never reads the CLI's source files.
        from specone import guard
        from specone.command import command_module_names, registered_commands

        found = {name for m in command_module_names() for name in registered_commands(m)}
        self.assertEqual(set(guard.COMMAND_NAMES), found)

    def test_SECRET_GUARD_AC03_hook_loads_no_other_command(self) -> None:
        # SECRET-GUARD-AC03 (v0.7 review): the hook runs before every tool call,
        # so importing the CLI entry point must not import every command module.
        code = "import sys, specone.cli; print('specone.workflow' in sys.modules)"
        out = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONPATH": str(SRC)},
            check=True,
        ).stdout.strip()
        self.assertEqual(out, "False")


class PluginHookAC05Test(unittest.TestCase):
    """SECRET-GUARD-AC05: the plugin ships the hook."""

    def test_SECRET_GUARD_AC05_hooks_json_runs_guard_for_the_tools(self) -> None:
        data = json.loads(HOOKS.read_text(encoding="utf-8"))
        entries = data["hooks"]["PreToolUse"]
        commands = [
            (entry.get("matcher", ""), hook.get("command", ""), hook.get("args"))
            for entry in entries
            for hook in entry["hooks"]
        ]
        # FIX-BATCH-FOUR review F2: shell form, so a Claude Code without `args` support
        # never runs specone without the `guard` subcommand (which would allow all).
        guard_entries = [(m, c) for m, c, a in commands if c.endswith(" guard")]
        self.assertEqual(len(guard_entries), 1, commands)
        self.assertTrue(all(a is None for _m, _c, a in commands), commands)
        matcher, command = guard_entries[0]
        self.assertEqual(command, '"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" guard')
        self.assertEqual(matcher.split("|"), list(GUARD_TOOLS))
        # The existing Superpowers hook stays.
        self.assertIn("PostToolUse", data["hooks"])


if __name__ == "__main__":
    unittest.main()


class LongCommandAC03Test(unittest.TestCase):
    """SECRET-GUARD-AC03: very long Bash commands are still decided (no time limit)."""

    def decide(self, command: str) -> str:
        import io

        from specone.guard import hook_main

        payload = json.dumps(call("Bash", command=command))
        out = io.StringIO()
        self.assertEqual(hook_main(io.StringIO(payload), out), 0)
        return out.getvalue()

    def test_SECRET_GUARD_AC03_long_token_is_decided(self) -> None:
        # SECRET-GUARD-AC03: one 400 KB word is decided, and a secret file named
        # after it is still refused (amended 2026-12-23: no wall-clock limit).
        self.assertIn('"deny"', self.decide("echo " + "a" * 400_000 + " ; cat .env"))
        self.assertEqual(self.decide("echo " + "a" * 400_000), "")

    def test_SECRET_GUARD_AC03_unclosed_brackets_stay_linear(self) -> None:
        # SECRET-GUARD-AC03 (release audit): a word full of unclosed `[` is matched
        # with each such `[` escaped, so fnmatch never rescans the word (checked,
        # not timed), and the command is still refused.
        import fnmatch
        from unittest import mock

        seen: list[str] = []
        real = fnmatch.fnmatchcase

        def spy(name: str, pattern: str) -> bool:
            seen.append(pattern)
            return real(name, pattern)

        word = "[a" * 30_000
        secret = "." + "env"
        with mock.patch("fnmatch.fnmatchcase", spy):
            self.assertIn('"deny"', self.decide(f"echo {word} ; cat {secret}"))
            self.assertIn('"deny"', self.decide(f"echo {word} ; specone approve A"))
        self.assertTrue(seen)
        for pattern in seen:
            self.assertNotIn("[", pattern[pattern.rfind("]") + 1 :])

    def test_SECRET_GUARD_AC03_many_words_and_inner_quotes(self) -> None:
        # SECRET-GUARD-AC02, AC03 (review): a padded command still finds a secret
        # name written with inner quotes or a backslash, and 200,000 short words
        # are decided (amended 2026-12-23: no wall-clock limit).
        pad = "# " + "a" * 70_000 + "\n"
        for word in ('x=".env"', './".env"', '.e""nv', ".e\\nv"):
            with self.subTest(word=word):
                self.assertIn('"deny"', self.decide(pad + "cat " + word))
        self.assertEqual(self.decide("a " * 200_000), "")
        self.assertEqual(self.decide(" ".join(str(i) for i in range(70_000))), "")
        self.assertIn('"deny"', self.decide(pad + 'cat "C:\\proj\\.env"'))

    def test_SECRET_GUARD_AC03_only_candidate_words_checked(self) -> None:
        # SECRET-GUARD-AC03: in a long command only words that could name a secret
        # file get the full check (counted, not timed).
        from unittest import mock

        from specone import guard

        calls: list[str] = []
        real = guard.secret_name

        def counted(value: str, *args: Any, **kwargs: Any) -> str | None:
            calls.append(value)
            return real(value, *args, **kwargs)

        with mock.patch.object(guard, "secret_name", counted):
            out = self.decide(" ".join(str(i) for i in range(70_000)) + " cat .env")
        self.assertIn('"deny"', out)
        self.assertLess(len(calls), 10)
