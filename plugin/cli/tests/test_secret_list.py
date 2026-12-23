"""Tests for the grown secret list and `[secrets] files` (spec: SECRET-LIST).

Every test name carries the AC it covers. Secret-named files exist only in
temporary folders, with fake values; no real secret is ever written or read.
The hook runs in-process (`guard.hook_main`) with a hook payload whose `cwd`
is a temporary project.
"""

from __future__ import annotations

import ast
import builtins
import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from specone import secrets
from tests.git_support import git
from tests.osv_records import FakeOsv
from tests.support import make_project, run_cli
from tests.test_audit import AuditTestCase
from tests.test_full_diff import FullDiffCase
from tests.test_workflow import SPEC

REPO = Path(__file__).resolve().parents[3]
SRC = REPO / "plugin" / "cli" / "src" / "specone"
CONFIG = ".specone/config.toml"

OLD_LIST = (
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*",
    "credentials*", ".npmrc", ".netrc", ".pypirc",
)  # fmt: skip
NEW_PATTERNS = (
    ".yarnrc.yml", ".git-credentials", "pip.conf", "pip.ini", "*.tfvars", "*.tfstate",
    ".pgpass", ".dockercfg", ".docker/config.json", ".kube/config", "*.jks", "*.keystore",
    ".ssh/", ".aws/", "secrets/",
)  # fmt: skip
EXAMPLES = (".env.example", ".env.sample", ".env.template")
AC04_FILES = ["certs/", "*.secret.txt", "/config/prod.yaml", "!pip.conf", "!tools/.env.ci"]
AC04_CONFIG = "[secrets]\nfiles = " + json.dumps(AC04_FILES) + "\n"


def rules_for(root: Path | str | None, files: Any = None, **extra: Any) -> Any:
    """Rules for a project root whose `[secrets] files` is `files` (None: no table)."""
    config: dict[str, Any] = dict(extra)
    if files is not None:
        config["secrets"] = {"files": files}
    return secrets.parse_rules(config, root)


@contextlib.contextmanager
def temp_root() -> Iterator[Path]:
    """A resolved temporary folder."""
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp).resolve()


@contextlib.contextmanager
def open_spy() -> Iterator[list[str]]:
    """Records every path passed to `open` (builtins, io and os) while active."""
    opened: list[str] = []
    real_builtin, real_io, real_os = builtins.open, io.open, os.open

    def record(file: Any) -> None:
        if isinstance(file, str | bytes | os.PathLike):
            opened.append(os.fsdecode(file))

    def spy_builtin(file: Any, *args: Any, **kwargs: Any) -> Any:
        record(file)
        return real_builtin(file, *args, **kwargs)

    def spy_io(file: Any, *args: Any, **kwargs: Any) -> Any:
        record(file)
        return real_io(file, *args, **kwargs)

    def spy_os(path: Any, *args: Any, **kwargs: Any) -> Any:
        record(path)
        return real_os(path, *args, **kwargs)

    with (
        mock.patch.object(builtins, "open", spy_builtin),
        mock.patch.object(io, "open", spy_io),
        mock.patch.object(os, "open", spy_os),
    ):
        yield opened


def write(root: Path, files: dict[str, str]) -> Path:
    """Writes files below `root` and returns `root`."""
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# --------------------------------------------------------------------------- AC01


class ListAC01Test(unittest.TestCase):
    """SECRET-LIST-AC01: the built-in list holds the new name patterns."""

    def test_SECRET_LIST_AC01_list_is_the_27_patterns_in_order(self) -> None:
        # SECRET-LIST-MORE-AC01: the list goes on after these 27.
        self.assertEqual(tuple(secrets.DENYLIST[:27]), OLD_LIST + NEW_PATTERNS)

    def test_SECRET_LIST_AC01_new_names_are_secret_in_any_case(self) -> None:
        names = (
            ".yarnrc.yml", ".git-credentials", "pip.conf", "pip.ini", "prod.tfvars",
            "prod.auto.tfvars", "terraform.tfstate", ".pgpass", ".dockercfg", "app.jks",
            "release.keystore", "PIP.CONF", "Prod.TFVARS",
        )  # fmt: skip
        for name in names:
            with self.subTest(name=name):
                self.assertTrue(secrets.is_secret(name))
                self.assertTrue(secrets.is_secret(f"deep/er/{name}"))

    def test_SECRET_LIST_AC01_lookalikes_are_not_secret(self) -> None:
        names = (
            # SECRET-LIST-MORE-AC01: two former look-alikes are now secret.
            "pip.config", "variables.tf", "prod.tfvars.example", "config.json", "config",
            "jks.txt", "keystore.md", "secrets.py",
        )  # fmt: skip
        for name in names:
            with self.subTest(name=name):
                self.assertFalse(secrets.is_secret(name))

    def test_SECRET_LIST_AC01_no_other_module_keeps_a_copy(self) -> None:
        # The patterns live only in secrets.py; every other module uses DENYLIST.
        for path in sorted(SRC.rglob("*.py")):
            if path.name == "secrets.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            literals = {
                node.value
                for node in ast.walk(tree)
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
            }
            with self.subTest(module=path.name):
                self.assertEqual(sorted(literals & set(OLD_LIST + NEW_PATTERNS)), [])


# --------------------------------------------------------------------------- AC02


class ExamplesAC02Test(unittest.TestCase):
    """SECRET-LIST-AC02: the three example env files are allowed."""

    def test_SECRET_LIST_AC02_example_env_files_allowed(self) -> None:
        self.assertEqual(tuple(secrets.ENV_EXAMPLES), EXAMPLES)
        allowed = (
            ".env.example",
            ".env.sample",
            ".env.template",
            ".ENV.Example",
            "app/.env.sample",
        )
        refused = (".env", ".env.local", ".env.production", ".env.example.local", ".env.examples")
        for name in allowed:
            with self.subTest(name=name):
                self.assertFalse(secrets.is_secret(name))
        for name in refused:
            with self.subTest(name=name):
                self.assertTrue(secrets.is_secret(name))

    def test_SECRET_LIST_AC02_exception_only_for_the_built_in_env_pattern(self) -> None:
        with temp_root() as root:
            for entry in (".env.example", "*.sample", "app/"):
                with self.subTest(entry=entry):
                    rules = rules_for(root, [entry])
                    name = {"*.sample": ".env.sample", "app/": "app/.env.example"}.get(entry, entry)
                    self.assertTrue(secrets.is_secret(name, rules))
            # Under a built-in folder pattern an example env file is still secret.
            self.assertTrue(secrets.is_secret("secrets/.env.example"))


# --------------------------------------------------------------------------- AC03


class PathsAC03Test(unittest.TestCase):
    """SECRET-LIST-AC03: path and folder patterns match only inside that folder."""

    SECRET = (
        ".docker/config.json", "deploy/.KUBE/Config", ".ssh/config", "infra/.aws/config",
        "k8s/secrets/db.yaml", "secrets/a/b/token.txt",
    )  # fmt: skip
    PLAIN = (
        "config.json", "docker/config.json", ".docker/sub/config.json",
        ".docker/config.json.bak", ".kube/config.yaml", "ssh/config", "src/secrets.py",
        "my-secrets/x.txt", "secrets",
    )  # fmt: skip

    def test_SECRET_LIST_AC03_relative_and_absolute_paths(self) -> None:
        with temp_root() as root:
            rules = rules_for(root)
            for rel in self.SECRET:
                for form in (rel, str(root / rel), rel.replace("/", "\\")):
                    with self.subTest(path=form):
                        self.assertTrue(secrets.is_secret(form, rules))
            for rel in self.PLAIN:
                for form in (rel, str(root / rel), rel.replace("/", "\\")):
                    with self.subTest(path=form):
                        self.assertFalse(secrets.is_secret(form, rules))

    def test_SECRET_LIST_AC03_outside_the_project_every_folder_counts(self) -> None:
        with temp_root() as root:
            rules = rules_for(root)
            for path in ("~/.ssh/known_hosts", "C:\\Users\\u\\.kube\\config", "/home/u/.aws/x"):
                with self.subTest(path=path):
                    self.assertTrue(secrets.is_secret(path, rules))

    def test_SECRET_LIST_AC03_only_folders_below_the_root_count(self) -> None:
        with temp_root() as tmp:
            root = tmp / "srv" / "secrets" / "app"
            write(root, {CONFIG: "", "src/main.py": "x = 1\n"})
            rules = secrets.load_rules(root / "src")
            self.assertFalse(secrets.is_secret(root / "src" / "main.py", rules))
            self.assertTrue(secrets.is_secret(tmp / "srv" / "secrets" / "other.txt", rules))
            self.assertTrue(secrets.is_secret(root / "secrets" / "x.txt", rules))

    def test_SECRET_LIST_AC03_no_project_uses_the_current_folder(self) -> None:
        with temp_root() as tmp:
            here = tmp / "secrets" / "work"
            here.mkdir(parents=True)
            rules = secrets.load_rules(here)
            self.assertFalse(secrets.is_secret(here / "a.txt", rules))
            self.assertTrue(secrets.is_secret(tmp / "secrets" / "a.txt", rules))

    def test_SECRET_LIST_AC03_bare_names_never_match_path_patterns(self) -> None:
        for name in ("config", "config.json", ".ssh", "secrets", ".aws"):
            with self.subTest(name=name):
                self.assertFalse(secrets.is_secret(name))

    def test_SECRET_LIST_AC03_shown_path_names_the_folder(self) -> None:
        self.assertEqual(secrets.secret_match("deploy/.kube/config"), ".kube/config")
        self.assertEqual(secrets.secret_match("/home/u/.ssh/config"), ".ssh/config")
        self.assertEqual(secrets.secret_match("k8s/secrets/db.yaml"), "secrets/db.yaml")
        self.assertIsNone(secrets.secret_match("src/app.py"))

    def test_SECRET_LIST_AC03_callers_pass_paths_not_names(self) -> None:
        # Every CLI caller passes its path, never only `.name`.
        for path in sorted(SRC.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            with self.subTest(module=path.name):
                self.assertNotRegex(text, r"is_secret\([^()]*\.name\)")


# --------------------------------------------------------------------------- AC04


class ConfigAC04Test(unittest.TestCase):
    """SECRET-LIST-AC04: projects add or allow files with `[secrets] files`."""

    def test_SECRET_LIST_AC04_adding_and_allowing_entries(self) -> None:
        with temp_root() as root:
            rules = rules_for(root, AC04_FILES)
            self.assertIsNone(rules.error)
            for rel in ("certs/server.crt", "deploy/certs/x.pem2", "a.secret.txt",
                        "deep/b.SECRET.TXT", "config/prod.yaml", "app/pip.conf",
                        "tools/.env.prod", "CERTS/x"):  # fmt: skip
                with self.subTest(secret=rel):
                    self.assertTrue(secrets.is_secret(rel, rules))
                    self.assertTrue(secrets.is_secret(root / rel, rules))
            for rel in ("deploy/config/prod.yaml", "pip.conf", "tools/.env.ci", "PIP.CONF"):
                with self.subTest(plain=rel):
                    self.assertFalse(secrets.is_secret(rel, rules))
                    self.assertFalse(secrets.is_secret(root / rel, rules))

    def test_SECRET_LIST_AC04_gitignore_glob_forms(self) -> None:
        with temp_root() as root:
            rules = rules_for(root, ["a/**/b[0-9].txt", "?.tok", "**/build/"])
            for rel in ("a/b1.txt", "a/x/y/b2.txt", "x.tok", "src/build/out.txt"):
                with self.subTest(secret=rel):
                    self.assertTrue(secrets.is_secret(rel, rules))
            for rel in ("a/bx.txt", "z/a/b1.txt", "xy.tok", "builds/x"):
                with self.subTest(plain=rel):
                    self.assertFalse(secrets.is_secret(rel, rules))

    def test_SECRET_LIST_AC04_last_matching_entry_decides(self) -> None:
        with temp_root() as root:
            self.assertTrue(
                secrets.is_secret("pip.conf", rules_for(root, ["!pip.conf", "pip.conf"]))
            )
            self.assertFalse(
                secrets.is_secret("pip.conf", rules_for(root, ["pip.conf", "!pip.conf"]))
            )

    def test_SECRET_LIST_AC04_no_table_or_empty_list_is_the_built_in_list(self) -> None:
        with temp_root() as root:
            for rules in (rules_for(root), rules_for(root, [])):
                self.assertIsNone(rules.error)
                self.assertTrue(secrets.is_secret("pip.conf", rules))
                self.assertFalse(secrets.is_secret("certs/a.crt", rules))

    def test_SECRET_LIST_AC04_commands_apply_the_project_entries(self) -> None:
        # The walker every command uses leaves out the project's added files.
        with temp_root() as root:
            write(root, {CONFIG: AC04_CONFIG, "certs/a.crt": "x", "src/a.py": "x = 1\n",
                         "pip.conf": "[global]\n"})  # fmt: skip
            with secrets.active(secrets.load_rules(root)):
                listed = {p.relative_to(root).as_posix() for p in secrets.walk_files(root)}
            self.assertIn("src/a.py", listed)
            self.assertIn("pip.conf", listed)
            self.assertNotIn("certs/a.crt", listed)
            listed = {p.relative_to(root).as_posix() for p in secrets.walk_files(root)}
            self.assertNotIn("pip.conf", listed)  # the active rules ended with the block


# --------------------------------------------------------------------------- AC05

KEY_MESSAGE = (
    "[secrets] files: `!deploy/server.pem` is not allowed: `!` never opens a key file "
    "(`*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore`, `id_rsa*`, `id_ed25519*` "
    "or a file under `.ssh/`)"
)
PATTERN_MESSAGE = (
    "[secrets] files: `!*.key` is not allowed: `!` takes one exact file path, so a "
    "pattern can never open every matching secret file"
)


class FailSafeAC05Test(unittest.TestCase):
    """SECRET-LIST-AC05: a bad or unreadable setting fails safe."""

    def test_SECRET_LIST_AC05_bad_values_are_reported(self) -> None:
        bad: list[Any] = [
            "certs/", ["certs/", 3], ["certs/", ""], ["a\nb"], ["a\0b"], ["x"] * 201,
            ["!*.key"], ["!.env.*"], ["!../x"], ["!/abs"], ["!certs/"],
            ["!deploy/server.pem"], ["!.ssh/config"],
        ]  # fmt: skip
        with temp_root() as root:
            for value in bad:
                with self.subTest(value=value if len(value) < 10 else "201 entries"):
                    rules = rules_for(root, value)
                    self.assertIsNotNone(rules.error)
                    self.assertTrue(rules.error.startswith("[secrets]"), rules.error)
            self.assertEqual(rules_for(root, ["!*.key"]).error, PATTERN_MESSAGE)
            self.assertEqual(rules_for(root, ["!deploy/server.pem"]).error, KEY_MESSAGE)
            not_table = secrets.parse_rules({"secrets": ["certs/"]}, root)
            self.assertIsNotNone(not_table.error)

    def test_SECRET_LIST_AC05_long_pattern_is_an_error_and_matching_stays_fast(self) -> None:
        # SECRET-LIST-AC05 (review F12): an entry over 256 characters is a
        # config error naming it; a crafted pattern within the bound matches
        # in linear time, as Git's wildmatch does.
        import time

        with temp_root() as root:
            long_entry = "a" * 257
            rules = rules_for(root, ["certs/", long_entry])
            self.assertIsNotNone(rules.error)
            self.assertIn(f"`{long_entry}`", rules.error)
            self.assertIn("256 characters", rules.error)
            self.assertTrue(secrets.is_secret("certs/a.crt", rules))
            self.assertIsNone(rules_for(root, ["a" * 256]).error)
            crafted = "*a" * 8 + "b"
            for entry in (crafted, "/" + crafted, "x/**/" + crafted + "/"):
                rules = rules_for(root, [entry])
                self.assertIsNone(rules.error)
                started = time.monotonic()
                self.assertFalse(secrets.is_secret("x/" + "a" * 50 + "/" + "a" * 50, rules))
                self.assertLess(time.monotonic() - started, 0.5, entry)
            self.assertTrue(secrets.is_secret("a" * 20 + "b", rules_for(root, [crafted])))

    def test_SECRET_LIST_AC05_bad_entry_turns_off_every_allow(self) -> None:
        with temp_root() as root:
            rules = rules_for(root, ["certs/", "!pip.conf", "!*.key"])
            self.assertTrue(secrets.is_secret("pip.conf", rules))
            self.assertTrue(secrets.is_secret("certs/a.crt", rules))
            self.assertTrue(secrets.is_secret("pip.conf", rules_for(root, ["!pip.conf", 7])))

    def test_SECRET_LIST_AC05_specone_files_never_hidden(self) -> None:
        with temp_root() as root:
            rules = rules_for(root, ["*.md", "specs/", "*.toml", ".specone/", "*.json"])
            for rel in (".specone/config.toml", "specs/features/x/spec.md",
                        "specs/features/x/design.md", "specs/features/x/state.json",
                        "specs/features/x/review.sarif", ".specone/state/x.json"):  # fmt: skip
                with self.subTest(kept=rel):
                    self.assertFalse(secrets.is_secret(rel, rules))
            self.assertTrue(secrets.is_secret("docs/a.md", rules))
            self.assertTrue(secrets.is_secret("specs/features/x/notes.txt", rules))
            self.assertEqual(
                set(rules.ignored), {"*.md", "specs/", "*.toml", ".specone/", "*.json"}
            )
            self.assertEqual(rules_for(root, ["certs/"]).ignored, ())

    def test_SECRET_LIST_AC05_validate_reports_error_and_ignored_entries(self) -> None:
        with temp_root() as root:
            make_project(root, {CONFIG: '[secrets]\nfiles = ["*.md", "!*.key"]\n'})
            code, out, _err = run_cli(["--root", str(root), "validate", "--json"])
            issues = json.loads(out)["issues"]
            invalid = [i for i in issues if i["code"] == "secrets_config_invalid"]
            self.assertEqual(len(invalid), 1, issues)
            self.assertEqual(invalid[0]["severity"], "error")
            self.assertEqual(invalid[0]["message"], PATTERN_MESSAGE)
            self.assertEqual(code, 1)
            ignored = [i for i in issues if i["code"] == "secrets_entry_ignored"]
            self.assertEqual(len(ignored), 1, issues)
            self.assertEqual(ignored[0]["severity"], "warning")
            self.assertIn("*.md", ignored[0]["message"])

    def test_SECRET_LIST_AC05_init_warns_and_goes_on(self) -> None:
        with temp_root() as root:
            make_project(root, {CONFIG: '[secrets]\nfiles = ["!deploy/server.pem"]\n',
                                "pyproject.toml": '[project]\nname = "p"\n'})  # fmt: skip
            code, out, _err = run_cli(["--root", str(root), "init", "--json"])
            self.assertEqual(code, 0, out)
            warnings = [w for w in json.loads(out)["warnings"]
                        if w["code"] == "secrets_config_invalid"]  # fmt: skip
            self.assertEqual([w["message"] for w in warnings], [KEY_MESSAGE])

    def hook(self, root: Path, payload: dict[str, Any]) -> tuple[int, str]:
        from specone.guard import hook_main

        out = io.StringIO()
        data = json.dumps({**payload, "cwd": str(root)})
        return hook_main(io.StringIO(data), out), out.getvalue()

    def test_SECRET_LIST_AC05_hook_uses_built_in_list_on_a_bad_config(self) -> None:
        read_cert = {"tool_name": "Read", "tool_input": {"file_path": "certs/a.crt"}}
        read_env = {"tool_name": "Read", "tool_input": {"file_path": ".env"}}
        good = '[secrets]\nfiles = ["certs/"]\n'
        cases = {
            "missing": None,
            "invalid": "not = [valid\n",
            "large": good + "# " + "x" * 1_000_001 + "\n",
            "link": "link",
        }
        if hasattr(os, "geteuid") and os.geteuid() != 0:
            cases["unreadable"] = "unreadable"
        for name, text in cases.items():
            with self.subTest(config=name), temp_root() as root:
                (root / ".specone").mkdir()
                config = root / CONFIG
                if text == "link":
                    (root / "real.toml").write_text(good, encoding="utf-8")
                    config.symlink_to(root / "real.toml")
                elif text == "unreadable":
                    config.write_text(good, encoding="utf-8")
                    config.chmod(0)  # removed with its folder; no write needed
                elif text is not None:
                    config.write_text(text, encoding="utf-8")
                self.assertEqual(self.hook(root, read_cert), (0, ""))
                code, out = self.hook(root, read_env)
                self.assertEqual(code, 0)
                self.assertIn('"deny"', out)


# --------------------------------------------------------------------------- AC06


class HookAC06Test(unittest.TestCase):
    """SECRET-LIST-AC06: the hook refuses the new files."""

    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        write(self.root, {CONFIG: AC04_CONFIG})

    def decide(self, tool: str, cwd: Path | None = None, **tool_input: Any) -> str:
        from specone.guard import hook_main

        payload = {"tool_name": tool, "tool_input": tool_input, "cwd": str(cwd or self.root)}
        out = io.StringIO()
        self.assertEqual(hook_main(io.StringIO(json.dumps(payload)), out), 0)
        return out.getvalue()

    def reason(self, out: str) -> str:
        self.assertTrue(out, "the call was allowed")
        decision = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        return str(decision["permissionDecisionReason"])

    def test_SECRET_LIST_AC06_file_tools_refused(self) -> None:
        cases = {
            ".git-credentials": ".git-credentials",
            "infra/prod.tfvars": "prod.tfvars",
            "terraform.tfstate": "terraform.tfstate",
            "~/.ssh/config": ".ssh/config",
            "~/.kube/config": ".kube/config",
            "certs/server.crt": "certs/server.crt",
        }
        tools: list[tuple[str, dict[str, Any]]] = [
            ("Read", {}),
            ("Edit", {"old_string": "a", "new_string": "b"}),
            ("Write", {"content": "x"}),
            ("MultiEdit", {"edits": []}),
        ]
        for path, shown in cases.items():
            for tool, extra in tools:
                with self.subTest(path=path, tool=tool):
                    reason = self.reason(self.decide(tool, file_path=path, **extra))
                    self.assertIn(shown, reason)
                    self.assertIn("yourself", reason)
            with self.subTest(path=path, tool="NotebookEdit"):
                self.assertIn(shown, self.reason(self.decide("NotebookEdit", notebook_path=path)))

    def test_SECRET_LIST_AC06_globs_and_patterns_refused(self) -> None:
        for value, shown in (("pip.conf", "pip.conf"), (".kube/config", ".kube/config"),
                             ("**/.docker/config.json", ".docker/config.json"),
                             ("secrets/", "secrets/")):  # fmt: skip
            with self.subTest(value=value):
                self.assertIn(shown, self.reason(self.decide("Grep", pattern="x", glob=value)))
                self.assertIn(shown, self.reason(self.decide("Glob", pattern=value)))

    def test_SECRET_LIST_AC06_shell_words_refused(self) -> None:
        for command, shown in (
            ("cat ~/.aws/config", ".aws/config"),
            ("cat .docker\\config.json", ".docker/config.json"),
            ("ls .kube/config*", ".kube/config"),
            ("cat k8s/secrets/db.yaml", "secrets/db.yaml"),
            ("cp release.keystore /tmp/x", "release.keystore"),
        ):
            with self.subTest(command=command):
                self.assertIn(shown, self.reason(self.decide("Bash", command=command)))

    def test_SECRET_LIST_AC06_reason_never_names_only_config(self) -> None:
        reason = self.reason(self.decide("Read", file_path="deploy/.kube/config"))
        self.assertIn(".kube/config", reason)
        self.assertNotRegex(reason, r"(?<![/\w.])config matches")

    def test_SECRET_LIST_AC06_long_command_with_project_entry(self) -> None:
        from specone.guard import MAX_COMMAND

        command = "echo " + "a " * (MAX_COMMAND // 2) + "; cat certs/server.crt"
        self.assertIn("certs/server.crt", self.reason(self.decide("Bash", command=command)))

    def test_SECRET_LIST_AC06_agent_writes_of_secrets_setting_refused(self) -> None:
        config = ".specone/config.toml"
        calls: list[tuple[str, dict[str, Any]]] = [
            ("Edit", {"file_path": config, "old_string": "x",
                      "new_string": '[secrets]\nfiles = []'}),
            ("Edit", {"file_path": str(self.root / config), "old_string": "files = [",
                      "new_string": "files = ['!.env', "}),
            ("Write", {"file_path": config, "content": 'autonomy = "balanced"\n'}),
            ("MultiEdit", {"file_path": config, "edits": [
                {"old_string": "a", "new_string": "[secrets]"}]}),
            ("Bash", {"command": "echo 'files = []' >> .specone/config.toml"}),
            ("Bash", {"command": "printf x | tee .specone/config.toml"}),
            ("Bash", {"command": "sed -i 's/a/b/' .specone/config.toml"}),
            ("Bash", {"command": "cp /tmp/c.toml .specone/config.toml"}),
            ("Bash", {"command": "mv other.toml .specone/config.toml"}),
        ]  # fmt: skip
        for tool, tool_input in calls:
            with self.subTest(tool=tool, tool_input=tool_input):
                reason = self.reason(self.decide(tool, **tool_input))
                self.assertIn("[secrets]", reason)
                self.assertIn("user", reason)
        (self.root / config).write_text('autonomy = "a"\n' + AC04_CONFIG, encoding="utf-8")
        allowed = self.decide(
            "Edit", file_path=config, old_string='autonomy = "a"', new_string='autonomy = "b"'
        )
        self.assertEqual(allowed, "")

    def test_SECRET_LIST_AC06_secrets_change_refused_however_spelled(self) -> None:
        # Review findings F1-F3 (task 2.3): the change is judged by the parsed
        # `[secrets]` value after the edit, not by the word alone.
        config = ".specone/config.toml"
        (self.root / config).write_text(
            AC04_CONFIG + "\n[audit]\nschedule = false\n", encoding="utf-8"
        )
        escaped = '"\\u0073ecrets"'  # TOML reads this quoted key as `secrets`
        bare = self.root / "bare"
        write(bare, {config: 'autonomy = "a"\n'})
        calls: list[tuple[str, dict[str, Any], Path]] = [
            ("Edit", {"file_path": config, "old_string": '"]\n\n[audit]',
                      "new_string": '", "!.env"]\n\n[audit]'}, self.root),
            ("Write", {"file_path": config,
                       "content": f'autonomy = "a"\n[{escaped}]\nfiles = ["!.env"]\n'}, bare),
            ("Edit", {"file_path": config, "old_string": 'autonomy = "a"',
                      "new_string": f'{escaped}.files = ["!.env"]'}, bare),
            # F15: another project's config is judged by its own `[secrets]` value.
            ("Edit", {"file_path": str(bare / config), "old_string": 'autonomy = "a"',
                      "new_string": f'{escaped}.files = ["!.env"]'}, self.root / "sub"),
        ]  # fmt: skip
        (self.root / "sub").mkdir()
        # F9 (task 2.3): a link of another name to the config, and an edit whose
        # old text the hook cannot find, are refused too.
        (self.root / "x.toml").symlink_to(self.root / config)
        calls += [
            ("Edit", {"file_path": "x.toml", "old_string": '"certs/", ',
                      "new_string": '"certs/", "!tools/.env.ci", '}, self.root),
            ("Edit", {"file_path": config, "old_string": "not in the file",
                      "new_string": "x"}, self.root),
        ]  # fmt: skip
        for tool, tool_input, cwd in calls:
            with self.subTest(tool=tool, tool_input=tool_input):
                reason = self.reason(self.decide(tool, cwd=cwd, **tool_input))
                self.assertIn("[secrets]", reason)
        self.assertEqual(
            self.decide("Edit", cwd=bare, file_path=config, old_string='"a"', new_string='"b"'),
            "",
        )

    def test_SECRET_LIST_AC06_other_project_config_edit_keeping_secrets_allowed(self) -> None:
        # SECRET-LIST-AC06 (review F15): an edit of another project's config
        # that leaves its parsed `[secrets]` value unchanged is allowed, as for
        # this project's config; one that changes it, or a config the hook
        # cannot read (a link), is refused.
        config = ".specone/config.toml"
        with temp_root() as other:
            write(other, {config: 'autonomy = "a"\n[secrets]\nfiles = ["certs/"]\n'})
            path = str(other / config)
            self.assertEqual(
                self.decide("Edit", file_path=path, old_string='"a"', new_string='"b"'), ""
            )
            self.assertEqual(
                self.decide(
                    "MultiEdit", file_path=path, edits=[{"old_string": '"a"', "new_string": '"b"'}]
                ),
                "",
            )
            for old, new in (('"certs/"', '"keys/"'), ('"certs/"', '"certs/", "!pip.conf"')):
                with self.subTest(old=old, new=new):
                    reason = self.reason(
                        self.decide("Edit", file_path=path, old_string=old, new_string=new)
                    )
                    self.assertIn("[secrets]", reason)
            self.reason(self.decide("Write", file_path=path, content='autonomy = "a"\n'))
            linked = other / "linked"
            (linked / ".specone").mkdir(parents=True)
            (linked / config).symlink_to(other / config)
            self.reason(
                self.decide(
                    "Edit", file_path=str(linked / config), old_string='"a"', new_string='"b"'
                )
            )

    def test_SECRET_GUARD_AC02_bash_quoting_braces_and_folder_globs_refused(self) -> None:
        # End review (security F1-F3): bash's `$'...'` and `$"..."` quoting, brace
        # lists and a wildcard in a folder part still name the secret file.
        env = ".e" + "nv"
        for command in (
            f"cat $'{env}'",
            "cat $'.e\\x6ev'",
            f'cat $"{env}"',
            "cat .{e" + "nv,x}",
            "cat ~/.kub?/config",
            "cat ~/.ss?/known_hosts",
            "cat secret?/db.txt",
        ):
            with self.subTest(command=command):
                self.reason(self.decide("Bash", command=command))
        for command in ("cat {README,notes}.md", "cat */config.json", "ls $HOME/src"):
            with self.subTest(command=command):
                self.assertEqual(self.decide("Bash", command=command), "")
        # Second pass: past the brace limits, or in a very long command, a braced
        # word is matched as a pattern; `$'...'` is decoded in a long command too.
        for command in (
            "echo {1..300} && cat .{e" + "nv,x}",
            "echo {1..300} && cat .{e,/}nv",
            "echo {1..300} && cat {a/.e,b}nv",
            "echo {1..300} && cat .{e," + "q" * 5000 + "}nv",
            "echo {1..300} && cat .{e," + "q" * 5000 + "}n?",
            "echo " + "a " * 40000 + "&& cat $'.e\\x6ev'",
        ):
            with self.subTest(command=command[:40]):
                self.assertIn(".e" + "nv", self.reason(self.decide("Bash", command=command)))

    def test_SECRET_GUARD_AC01_config_link_move_and_restore_refused(self) -> None:
        # End review (security F4, F5): a link of another name to the config, and
        # moving, emptying or restoring it, would change `[secrets]` too.
        (self.root / "c.toml").symlink_to(self.root / CONFIG)
        for command in (
            "printf 'files = [1]' >> c.toml",
            "ln -s .specone/config.toml c2",
            "mv .specone/config.toml old.toml",
            "truncate -s0 .specone/config.toml",
            "git checkout HEAD~1 -- .specone/config.toml",
            # Second pass: the config's folder (also as a glob) and `git -C`.
            "ln -s .specone s && printf x >> s/config.toml",
            "mv .specone old",
            "rm -rf .specone",
            "git -C .specone restore config.toml",
            "ln -s .speco?e s && printf x >> s/config.toml",
            "rm -rf .speco?e",
        ):
            with self.subTest(command=command):
                self.assertIn("[secrets]", self.reason(self.decide("Bash", command=command)))
        # End review (SECRET-LIST-AC05): a folder above the config is no config write.
        allowed = (
            "cp .specone/config.toml /tmp/x.toml",
            "cp notes.txt .",
            "rm -rf build",
            "git restore .",
            "git checkout -- .",
            "mv notes.txt .",
            "chmod -R u+w .",
        )
        for command in allowed:
            with self.subTest(command=command):
                self.assertEqual(self.decide("Bash", command=command), "")

    def test_SECRET_LIST_AC06_link_target_checked(self) -> None:
        with temp_root() as home:
            target = home / ".ssh" / "id_x"
            target.parent.mkdir()
            target.write_text("fake\n", encoding="utf-8")
            (self.root / "notes.txt").symlink_to(target)
            self.reason(self.decide("Read", file_path="notes.txt"))

    def test_SECRET_LIST_AC06_link_to_secret_folder_resolved(self) -> None:
        # SECRET-LIST-AC06 (review F13): a file reached through a link to a
        # secret folder is refused, by a file tool and as a Bash word.
        write(self.root, {"certs/a.crt": "fake\n", "src/a.py": "x = 1\n"})
        (self.root / "public").symlink_to(self.root / "certs", target_is_directory=True)
        (self.root / "code").symlink_to(self.root / "src", target_is_directory=True)
        self.reason(self.decide("Read", file_path="public/a.crt"))
        self.reason(self.decide("Bash", command="cat public/a.crt"))
        self.reason(self.decide("Bash", command=f"cat {self.root}/public/a.crt"))
        self.assertEqual(self.decide("Bash", command="cat code/a.py"), "")

    def test_SECRET_LIST_AC06_ordinary_and_allowed_files_pass(self) -> None:
        for path in (".env.example", "config.json", "docker/config.json", "src/secrets.py",
                     "pip.conf", str(self.root / "pip.conf")):  # fmt: skip
            with self.subTest(path=path):
                self.assertEqual(self.decide("Read", file_path=path), "")
        self.assertEqual(self.decide("Grep", pattern="x", path="pip.conf"), "")
        self.assertEqual(self.decide("Bash", command="cat pip.conf"), "")
        self.assertEqual(self.decide("Bash", command="cat package.json"), "")
        # From a sub-folder, `pip.conf` is `sub/pip.conf`, which no `!` entry allows.
        (self.root / "sub").mkdir()
        self.reason(self.decide("Bash", cwd=self.root / "sub", command="cat pip.conf"))

    def test_SECRET_LIST_AC06_ordinary_extension_wildcards_pass(self) -> None:
        # SECRET-LIST-AC06 (release audit): `*.json`, `*.yml`, `*.ini` and `*.conf`
        # also match ordinary files, so they stay allowed; `*.pem` and `.e?v` do not.
        globs = ("*.json", "**/*.json", "*.yml", ".github/workflows/*.yml", "*.ini", "*.conf")
        for glob in globs:
            with self.subTest(glob=glob):
                self.assertEqual(self.decide("Glob", pattern=glob), "")
                self.assertEqual(self.decide("Grep", pattern="x", glob=glob), "")
                self.assertEqual(self.decide("Bash", command=f"ls {glob}"), "")
        for glob in ("*.pem", ".e" + "?v"):
            with self.subTest(glob=glob):
                self.reason(self.decide("Glob", pattern=glob))
                self.reason(self.decide("Grep", pattern="x", glob=glob))
                self.reason(self.decide("Bash", command=f"ls {glob}"))

    def test_SECRET_LIST_AC06_allow_entry_not_applied_after_cd(self) -> None:
        # SECRET-LIST-AC06 (release audit): after `cd`, `pip.conf` may be another
        # folder's file, so the `!pip.conf` entry does not allow it.
        self.assertEqual(self.decide("Bash", command="cat pip.conf"), "")
        for command in ("cd sub && cat pip.conf", "cd /etc; cat pip.conf",
                        "pushd sub && cat pip.conf"):  # fmt: skip
            with self.subTest(command=command):
                self.assertIn("pip.conf", self.reason(self.decide("Bash", command=command)))

    def test_SECRET_LIST_AC06_reads_only_the_input_and_the_config(self) -> None:
        sub = self.root / "src"
        sub.mkdir()
        with open_spy() as opened:
            self.decide("Read", cwd=sub, file_path="main.py")
        self.assertEqual([os.path.realpath(p) for p in opened],
                         [os.path.realpath(self.root / CONFIG)])  # fmt: skip


# --------------------------------------------------------------------------- AC07

AC07_SECRET = (
    ".git-credentials", "infra/prod.tfvars", ".docker/config.json", ".aws/config",
    "k8s/secrets/db.yaml", "certs/a.crt",
)  # fmt: skip
AC07_PLAIN = ("src/app.py", "config.json", ".env.example")


class ScopeAC07Test(FullDiffCase):
    """SECRET-LIST-AC07: the review diff leaves secret files out."""

    def test_SECRET_LIST_AC07_scope_lists_secret_paths_only(self) -> None:
        root = self.repo()
        config = (root / CONFIG).read_text(encoding="utf-8")
        self.commit(root, {CONFIG: config + "\n" + AC04_CONFIG}, "config")
        git(root, "checkout", "-q", "-b", "feat/demo")
        files = {path: f"value = marker-{n}-7731\n" for n, path in
                 enumerate((*AC07_SECRET, *AC07_PLAIN))}  # fmt: skip
        self.commit(root, files, "feat(DEMO): files\n\nTask: 1.1")
        code, payload = self.cli(root, "findings", "scope", SPEC, "--full")
        self.assertEqual(code, 0, payload)
        self.assertEqual(sorted(payload["secret_files"]), sorted(AC07_SECRET))
        text = (root / payload["diff_file"]).read_text(encoding="utf-8")
        for n, path in enumerate((*AC07_SECRET, *AC07_PLAIN)):
            with self.subTest(path=path):
                if path in AC07_SECRET:
                    self.assertNotIn(f"marker-{n}-7731", text)
                else:
                    self.assertIn(f"marker-{n}-7731", text)

    def test_SECRET_LIST_AC05_scope_warns_on_a_bad_setting(self) -> None:
        root = self.repo()
        config = (root / CONFIG).read_text(encoding="utf-8")
        self.commit(root, {CONFIG: config + '\n[secrets]\nfiles = ["!*.key"]\n'}, "config")
        git(root, "checkout", "-q", "-b", "feat/demo")
        self.commit(root, {"src/a.py": "x = 3\n"}, "feat(DEMO): a\n\nTask: 1.1")
        code, payload = self.cli(root, "findings", "scope", SPEC, "--full")
        self.assertEqual(code, 0, payload)
        warnings = [w for w in payload.get("warnings", []) if w["code"] == "secrets_config_invalid"]
        self.assertEqual([w["message"] for w in warnings], [PATTERN_MESSAGE])
        # Task review 2.2: the text output shows the warning too.
        _code, text, _err = run_cli(["--root", str(root), "findings", "scope", SPEC, "--full"])
        self.assertIn(f"warning: secrets_config_invalid: {PATTERN_MESSAGE}", text)


TOKEN_FILES = {
    ".yarnrc.yml": "npmAuthToken: fake-7731\n",
    "web/.yarnrc.yml": "npmAuthToken: fake-7731\n",
    "pip.conf": "[global]\nindex-url = https://u:fake-7731@pkgs.invalid/simple\n",
    "api/pip.ini": "[global]\nindex-url = https://u:fake-7731@pkgs.invalid/simple\n",
    ".aws/config": "[default]\nregion = x\n",
}
APPS = {
    "web/package.json": '{"name": "web", "dependencies": {"lodash": "^4.17.20"}}\n',
    "web/package-lock.json": (
        '{"lockfileVersion": 3, "packages": {"": {"name": "web"}, '
        '"node_modules/lodash": {"version": "4.17.20"}}}\n'
    ),
    "pn/package.json": '{"name": "pn", "dependencies": {"left-pad": "1.3.0"}}\n',
    "pn/pnpm-lock.yaml": (
        "lockfileVersion: '9.0'\n\nimporters:\n\n  .:\n    dependencies:\n      left-pad:\n"
        "        specifier: 1.3.0\n        version: 1.3.0\n\npackages:\n\n  left-pad@1.3.0:\n"
        "    resolution: {integrity: sha512-x}\n\nsnapshots:\n\n  left-pad@1.3.0: {}\n"
    ),
    "api/requirements.txt": "requests==2.19.0\n",
    "api/app.py": "x = 1\n",
    ".env.example": "API_URL=\n",
}


class ReadersAC07Test(AuditTestCase):
    """SECRET-LIST-AC07: context, map, knowledge and audit open no token file."""

    def project(self, files: dict[str, str]) -> Path:
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        return make_project(root, files)

    def token_opened(self, opened: list[str]) -> list[str]:
        names = {"pip.conf", "pip.ini", ".yarnrc.yml"}
        return [p for p in opened if Path(p).name in names or "/.aws/" in p.replace("\\", "/")]

    def audit(self, root: Path) -> dict[str, Any]:
        code, out, err = self.cli(root, "--json", fake=FakeOsv())
        self.assertIn(code, (0, 1), err)
        payload: dict[str, Any] = json.loads(out)
        return payload

    def test_SECRET_LIST_AC07_no_token_file_opened(self) -> None:
        root = self.project({**APPS, **TOKEN_FILES})
        with open_spy() as opened:
            self.audit(root)
            run_cli(["--root", str(root), "map", "--json", *TOKEN_FILES, "api/app.py"])
            run_cli(["--root", str(root), "context", "--json", "NOPE"])
            run_cli(["--root", str(root), "knowledge", "--json"])
            run_cli(["--root", str(root), "stack", "detect", "--json"])
        self.assertEqual(self.token_opened(opened), [])
        self.assertEqual([p for p in opened if Path(p).name.lower().startswith(".env")], [])

    def test_SECRET_LIST_AC07_reader_resolves_links_to_secret_folders(self) -> None:
        # SECRET-LIST-AC07 (review F13): a CLI read of a file reached through
        # a link to a secret folder (built-in or added) is refused.
        root = self.project({CONFIG: AC04_CONFIG, "certs/a.crt": "fake\n", "src/a.py": "x\n"})
        hidden = "." + "aws"
        write(root, {f"{hidden}/config": "fake\n"})
        (root / "public").symlink_to(root / "certs", target_is_directory=True)
        (root / "keys").symlink_to(root / hidden, target_is_directory=True)
        (root / "code").symlink_to(root / "src", target_is_directory=True)
        with secrets.active(secrets.load_rules(root)):
            for rel in ("public/a.crt", "keys/config"):
                with self.subTest(rel=rel), self.assertRaises(PermissionError):
                    secrets.read_bounded(root / rel, 100)
            self.assertEqual(secrets.read_bounded(root / "code" / "a.py", 100), b"x\n")

    def test_SECRET_LIST_AC07_cached_folder_links_still_refused(self) -> None:
        # SECRET-LIST-AC07 (review F13): resolved folders are cached per command,
        # so every file of a linked secret folder, and a folder that becomes a
        # link before the next command, is still refused.
        files = {"certs/a.crt": "1\n", "certs/b.crt": "2\n", "certs/d/c.crt": "3\n"}
        root = self.project({CONFIG: AC04_CONFIG, **files, "pub/a.txt": "ok\n"})
        (root / "public").symlink_to(root / "certs", target_is_directory=True)
        with secrets.active(secrets.load_rules(root)):
            self.assertEqual(secrets.read_bounded(root / "pub" / "a.txt", 100), b"ok\n")
            for rel in ("public/a.crt", "public/b.crt", "public/d/c.crt"):
                with self.subTest(rel=rel), self.assertRaises(PermissionError):
                    secrets.read_bounded(root / rel, 100)
        (root / "pub" / "a.txt").unlink()
        (root / "pub").rmdir()
        (root / "pub").symlink_to(root / "certs", target_is_directory=True)
        with secrets.active(secrets.load_rules(root)), self.assertRaises(PermissionError):
            secrets.read_bounded(root / "pub" / "a.crt", 100)

    def test_SECRET_LIST_AC07_audit_result_equals_the_result_without_them(self) -> None:
        with_files = self.audit(self.project({**APPS, **TOKEN_FILES}))
        without = self.audit(self.project(APPS))
        self.assertEqual(with_files, without)

    def test_SECRET_LIST_AC07_user_entries_hide_locks_and_settings(self) -> None:
        # A lockfile a user entry makes secret is never opened and counts as absent.
        config = '[secrets]\nfiles = ["web/package-lock.json"]\n'
        root = self.project({**APPS, CONFIG: config})
        with open_spy() as opened:
            hidden = self.audit(root)
        self.assertFalse(any(p.endswith("package-lock.json") for p in opened), opened)
        absent = {k: v for k, v in APPS.items() if k != "web/package-lock.json"}
        self.assertEqual(hidden, self.audit(self.project({**absent, CONFIG: config})))
        # A setting file a user entry makes secret is never opened; its packages are withheld.
        setting = {**APPS, "pn/pnpm-workspace.yaml": "packages: ['.']\n",
                   CONFIG: '[secrets]\nfiles = ["pnpm-workspace.yaml"]\n'}  # fmt: skip
        root = self.project(setting)
        fake = FakeOsv()
        with open_spy() as opened:
            _code, out, err = self.cli(root, "--json", fake=fake)
        self.assertFalse(any(p.endswith("pnpm-workspace.yaml") for p in opened), opened)
        sent = {q["package"]["name"] for body in fake.batch_calls()
                for q in body["queries"]}  # type: ignore[index]  # fmt: skip
        self.assertNotIn("left-pad", sent, out + err)
        self.assertIn("lodash", sent)

    def test_SECRET_LIST_AC05_audit_warns_on_a_bad_setting(self) -> None:
        root = self.project({**APPS, CONFIG: '[secrets]\nfiles = ["!*.key"]\n'})
        payload = self.audit(root)
        warnings = [w for w in payload["warnings"] if w["code"] == "secrets_config_invalid"]
        self.assertEqual([w["message"] for w in warnings], [PATTERN_MESSAGE])


# --------------------------------------------------------------------------- AC08

OLD_RULES = [f"{tool}({p})" for p in OLD_LIST for tool in ("Read", "Edit")]


def rule_form(pattern: str) -> str:
    """The deny rule form of one built-in pattern."""
    if pattern.endswith("/"):
        return f"**/{pattern}**"
    if "/" in pattern:
        return f"**/{pattern}"
    return pattern


EXPECTED_RULES = [
    f"{tool}({form})"
    for form in [
        # SECRET-LIST-MORE-AC01: the whole built-in list, then the entries.
        *(rule_form(p) for p in secrets.DENYLIST),
        "**/certs/**",
        "*.secret.txt",
        "/config/prod.yaml",
    ]
    for tool in ("Read", "Edit")
]


class InitAC08Test(unittest.TestCase):
    """SECRET-LIST-AC08: init writes deny rules for the list and the added entries."""

    def project(self, files: dict[str, str]) -> Path:
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        return make_project(root, {"pyproject.toml": '[project]\nname = "p"\n', **files})

    def init(self, root: Path) -> dict[str, Any]:
        code, out, err = run_cli(["--root", str(root), "init", "--tools", "claude", "--json"])
        self.assertEqual(code, 0, out + err)
        payload: dict[str, Any] = json.loads(out)
        return payload

    def deny(self, root: Path) -> list[str]:
        data = json.loads((root / ".claude/settings.json").read_text(encoding="utf-8"))
        rules: list[str] = data["permissions"]["deny"]
        return rules

    def test_SECRET_LIST_AC08_rules_in_list_then_config_order(self) -> None:
        root = self.project({CONFIG: AC04_CONFIG})
        self.init(root)
        self.assertEqual(self.deny(root), EXPECTED_RULES)
        self.assertEqual(len(EXPECTED_RULES), 2 * len(secrets.DENYLIST) + 6)

    def test_SECRET_LIST_AC08_rerun_appends_only_missing_rules(self) -> None:
        mine = ["Bash(rm:*)", *OLD_RULES, "Read(**/.ssh/**)", "Read(my.txt)"]
        root = self.project({CONFIG: AC04_CONFIG, ".claude/settings.json": json.dumps(
            {"model": "x", "permissions": {"deny": mine}})})  # fmt: skip
        self.init(root)
        rules = self.deny(root)
        self.assertEqual(rules[: len(mine)], mine)
        self.assertEqual(sorted(set(rules)), sorted(set(mine) | set(EXPECTED_RULES)))
        self.assertEqual(len(rules), len(set(rules)))
        before = (root / ".claude/settings.json").read_bytes()
        payload = self.init(root)
        self.assertEqual((root / ".claude/settings.json").read_bytes(), before)
        self.assertNotIn(".claude/settings.json", payload["created"] + payload["updated"])
        # Removing a config entry never removes its rule.
        (root / CONFIG).write_text("", encoding="utf-8")
        self.init(root)
        self.assertIn("Read(**/certs/**)", self.deny(root))

    def test_SECRET_LIST_AC08_entry_hiding_specone_files_gets_no_rule(self) -> None:
        root = self.project({CONFIG: '[secrets]\nfiles = ["*.md", "certs/"]\n'})
        payload = self.init(root)
        rules = self.deny(root)
        self.assertNotIn("Read(*.md)", rules)
        self.assertNotIn("Edit(*.md)", rules)
        self.assertIn("Read(**/certs/**)", rules)
        ignored = [w for w in payload["warnings"] if w["code"] == "secrets_entry_ignored"]
        self.assertEqual(len(ignored), 1, payload["warnings"])
        self.assertIn("*.md", ignored[0]["message"])

    def test_SECRET_LIST_AC08_allowed_file_still_denied_warns(self) -> None:
        root = self.project({CONFIG: AC04_CONFIG, ".env.example": "A=\n",
                             "pip.conf": "[global]\n"})  # fmt: skip
        payload = self.init(root)
        warnings = [w for w in payload["warnings"] if w["code"] == "secret_allow_denied"]
        by_file = {w["files"][0]: w["message"] for w in warnings}
        self.assertEqual(sorted(by_file), [".env.example", "pip.conf"])
        self.assertIn("Read(.env.*)", by_file[".env.example"])
        self.assertIn("Read(pip.conf)", by_file["pip.conf"])
        self.assertIn("Read(.env.*)", self.deny(root))  # the rule is kept

    def test_SECRET_LIST_AC08_invalid_settings_left_as_is(self) -> None:
        root = self.project({CONFIG: AC04_CONFIG, ".claude/settings.json": "{not json"})
        payload = self.init(root)
        self.assertEqual((root / ".claude/settings.json").read_text(), "{not json")
        self.assertIn("claude_settings_invalid", [w["code"] for w in payload["warnings"]])


# --------------------------------------------------------------------------- AC09

SETTING_PHRASE = "the `[secrets] files` entries in `.specone/config.toml`"


def flat(text: str) -> str:
    """Joins all whitespace into single spaces."""
    return " ".join(text.split())


def ticked(text: str) -> list[str]:
    """The backticked items of a text, in order."""
    return re.findall(r"`([^`]+)`", text)


def in_order(items: list[str], wanted: tuple[str, ...]) -> bool:
    """Whether `wanted` appear in `items` in that order."""
    at = 0
    for item in items:
        if at < len(wanted) and item.rstrip("/") == wanted[at].rstrip("/"):
            at += 1
    return at == len(wanted)


class DocsAC09Test(unittest.TestCase):
    """SECRET-LIST-AC09: skills, agents and docs name the list and its limits."""

    def test_SECRET_LIST_AC09_shared_block_names_list_examples_and_setting(self) -> None:
        spec = (REPO / "specs/features/plugin-base/spec.md").read_text(encoding="utf-8")
        block = flat(spec.split("```text shared:secret-files", 1)[1].split("```", 1)[0])
        self.assertEqual(ticked(block)[: len(secrets.DENYLIST)], list(secrets.DENYLIST))
        for name in EXAMPLES:
            self.assertIn(f"`{name}`", block)
        self.assertIn(SETTING_PHRASE, block)
        for path in sorted((REPO / "plugin/skills").glob("*/SKILL.md")):
            text = flat(path.read_text(encoding="utf-8"))
            if "Never open secret files" in text:
                with self.subTest(skill=path.parent.name):
                    self.assertEqual(text.count(block), 1)

    def test_SECRET_LIST_AC09_every_agent_line_names_the_list(self) -> None:
        folders = [REPO / "plugin/agents", SRC / "templates"]
        found = 0
        for folder in folders:
            for path in sorted(folder.rglob("*.md")):
                text = flat(path.read_text(encoding="utf-8"))
                for line in re.findall(r"Never (?:read|open) secret files.*?(?:\. |$)", text):
                    found += 1
                    with self.subTest(file=str(path.relative_to(REPO))):
                        items = ticked(line)
                        self.assertTrue(in_order(items, tuple(secrets.DENYLIST)), line)
                        for name in EXAMPLES:
                            self.assertIn(f"`{name}`", line)
                        self.assertIn(SETTING_PHRASE, line)
        self.assertGreater(found, 10)

    def test_SECRET_LIST_AC09_install_doc(self) -> None:
        text = (REPO / "docs/install.md").read_text(encoding="utf-8")
        section = flat(text.split("## Secret files", 1)[1].split("\n## ", 1)[0])
        self.assertTrue(in_order(ticked(section), tuple(secrets.DENYLIST)), section)
        for name in EXAMPLES:
            self.assertIn(f"`{name}`", section)
        self.assertIn("[secrets] files", section)
        self.assertRegex(section, r"`pip\.conf`[^.]*refused[^.]*`!<path>`")

    def test_SECRET_LIST_AC09_security_doc_says_what_the_hook_blocks(self) -> None:
        text = (REPO / "docs/security.md").read_text(encoding="utf-8")
        section = flat(text.split("## Secret files", 1)[1].split("\n## ", 1)[0])
        self.assertRegex(section.lower(), r"not an os-level block")
        self.assertIn("sandbox.filesystem.denyRead", section)
        self.assertRegex(section.lower(), r"script|program")
        self.assertRegex(section.lower(), r"file tools")
        whole = flat(text)
        sentence = re.search(r"never reads (.*?)\.(?: |$)", whole)
        self.assertIsNotNone(sentence)
        for name in (".npmrc", ".yarnrc.yml", "pip.conf"):
            self.assertIn(f"`{name}`", sentence.group(1) if sentence else "")

    def test_SECRET_LIST_AC09_guide_has_the_setting_row(self) -> None:
        text = (REPO / "docs/guide.md").read_text(encoding="utf-8")
        rows = [line for line in text.splitlines() if line.startswith("| `[secrets]` `files`")]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        for word in ("`!`", "`**`", "`/`", "secrets_config_invalid", "built-in list"):
            self.assertIn(word, row)

    def test_SECRET_LIST_AC09_readme_and_architecture(self) -> None:
        readme = flat((REPO / "README.md").read_text(encoding="utf-8"))
        self.assertRegex(readme, r"Secrets stay out:\*\*[^.]*keys, credentials and token files")
        arch = flat((REPO / "plugin/cli/ARCHITECTURE.md").read_text(encoding="utf-8"))
        self.assertIn("[secrets] files", arch)
        self.assertIn("secret_match", arch)

    def test_SECRET_LIST_AC09_route_skills_stay_under_the_trim_limit(self) -> None:
        from tests.test_skill_trim import TRIMMED_BYTES, route_bytes

        self.assertLessEqual(route_bytes(), TRIMMED_BYTES * 1.1)


if __name__ == "__main__":
    unittest.main()
