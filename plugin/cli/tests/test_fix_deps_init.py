"""Tests for the audit, init and validate fixes of the v0.30.0 audit (spec: FIX-DEPS-INIT).

Every test name carries the AC it covers. The code under test is reached
through the CLI in-process (`run_cli`) or imported inside the test, so missing
behavior fails an assertion, not the load of this file. No test touches the
network: `AuditTestCase` patches the OSV transport, and tests that need OSV
answers pass the fake in `tests/osv_records.py`. Failure messages stay short
and never quote captured output.
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import tempfile
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import spec_rel, write_state
from tests.osv_records import FakeOsv
from tests.support import POSIX_ONLY, make_project, run_cli
from tests.test_audit import AuditTestCase, audit
from tests.test_req_wording import GOOD, req_spec

CLI_DIR = Path(__file__).resolve().parents[1]


def flat(text: str) -> str:
    """Collapses every run of white space to one space (tests check meaning, not layout)."""
    return " ".join(text.split())


def parse(out: str) -> dict[str, Any]:
    """Parses one JSON object from stdout; an empty dict when it is not one."""
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def snapshot(root: Path) -> dict[str, bytes | None]:
    """Maps every path below `root` to its bytes (None for a folder)."""
    found: dict[str, bytes | None] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        found[rel] = None if path.is_dir() else path.read_bytes()
    return found


def table_row(text: str, name: str) -> list[str] | None:
    """Gives the cells of the Markdown table row whose first cell is `name`."""
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.lstrip().startswith("|") and cells and cells[0] == name:
            return cells
    return None


class Case(AuditTestCase):
    """Temporary folders and CLI helpers; the OSV transport fails unless faked."""

    longMessage = False  # short failure messages only, never captured output

    def tmp(self) -> Path:
        """Creates a resolved temporary folder removed after the test."""
        return Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def project(self, files: Mapping[str, str | bytes]) -> Path:
        """Writes a project (with an empty config unless one is given)."""
        return make_project(self.tmp(), files)

    def audit_json(self, root: Path, fake: FakeOsv) -> tuple[int, dict[str, Any]]:
        """Runs `specone audit --json` with a fake OSV."""
        code, out, _err = self.cli(root, "--json", fake=fake)
        return code, parse(out)

    def stack_json(self, root: Path) -> dict[str, Any]:
        """Runs `specone stack detect --json` and returns the payload."""
        code, out, _err = run_cli(["--root", str(root), "stack", "detect", "--json"])
        self.assertEqual(code, 0, "stack detect failed")
        return parse(out)

    def stack_files(self, root: Path, app: str) -> str:
        """Writes the app's stack files and returns stack.md plus stack-deps.md."""
        code, _out, _err = run_cli(
            ["--root", str(root), "stack", "detect", "--app", app, "--write"]
        )
        self.assertEqual(code, 0, "stack detect --write failed")
        folder = root / ".specone" / "knowledge" / "apps" / app
        return "\n".join(
            (folder / n).read_text(encoding="utf-8")
            for n in ("stack.md", "stack-deps.md")
            if (folder / n).is_file()
        )

    def dependency(self, payload: Mapping[str, Any], name: str) -> dict[str, Any]:
        """Finds one dependency in a `specone.stack/1` payload."""
        for app in payload.get("apps", []):
            for dep in app.get("dependencies", []):
                if dep.get("name") == name:
                    return dict(dep)
        self.fail(f"dependency {name} not in stack output")

    def init(self, root: Path, *extra: str) -> tuple[int, dict[str, Any], str]:
        """Runs `specone init --json`; returns the code, payload and all output."""
        code, out, err = run_cli(["--root", str(root), "init", "--json", *extra])
        return code, parse(out), out + err


def sent(fake: FakeOsv) -> set[tuple[str, str, str]]:
    """The `(ecosystem, name, version)` queries sent to the fake OSV."""
    found: set[tuple[str, str, str]] = set()
    for body in fake.batch_calls():
        assert isinstance(body, dict)
        for query in body["queries"]:
            package = query["package"]
            found.add((package["ecosystem"], package["name"], query["version"]))
    return found


# --- FIX-DEPS-INIT-AC01: hash-pinned requirements files are read ----------------

HEX_A, HEX_B, HEX_C, HEX_D = ("a" * 64, "b" * 64, "c" * 64, "d" * 64)
# CRLF line ends; certifi spans lines 1-3, idna starts on line 4 and the last
# line (5) ends in a backslash with nothing after it.
HASHED = (
    f"certifi==2024.2.2 \\\r\n"
    f"    --hash=sha256:{HEX_A} \\\r\n"
    f"    --hash=sha256:{HEX_B}\r\n"
    f"idna==3.6 --hash=sha256:{HEX_C} \\\r\n"
    f"    --hash=sha256:{HEX_D} \\"
).encode()
HASHED_FILES: dict[str, str | bytes] = {"api/requirements.txt": HASHED}
HASHED_VERSIONS = {"certifi": ("2024.2.2", 1), "idna": ("3.6", 4)}


class HashedRequirementsAC01Test(Case):
    """FIX-DEPS-INIT-AC01: pinned versions, line numbers, OSV queries and stack.md."""

    def test_FIX_DEPS_INIT_AC01_stack_detect_reads_pinned_versions_and_lines(self) -> None:
        # FIX-DEPS-INIT-AC01: `stack detect` resolves the pins; each dependency
        # keeps the line number of its first line.
        payload = self.stack_json(self.project(HASHED_FILES))
        for name, (version, line) in HASHED_VERSIONS.items():
            with self.subTest(name=name):
                dep = self.dependency(payload, name)
                self.assertEqual(dep.get("resolved"), version, f"{name} version")
                self.assertEqual(dep.get("line"), line, f"{name} line")

    def test_FIX_DEPS_INIT_AC01_audit_sends_pinned_versions_to_osv(self) -> None:
        # FIX-DEPS-INIT-AC01: both packages are checked against OSV with the
        # pinned versions; none is listed as not checkable; nothing crashes.
        fake = FakeOsv()
        code, payload = self.audit_json(self.project(HASHED_FILES), fake)
        self.assertEqual(code, 0, "audit exit code")
        queries = sent(fake)
        for name, (version, _line) in HASHED_VERSIONS.items():
            self.assertIn(("PyPI", name, version), queries, f"{name} not sent")
        unchecked = {row.get("name") for row in payload.get("not_checkable", [])}
        self.assertEqual(unchecked & set(HASHED_VERSIONS), set(), "listed as not checkable")

    def test_FIX_DEPS_INIT_AC01_audit_usage_names_first_line(self) -> None:
        # FIX-DEPS-INIT-AC01: the OSV query of each package points at its first line.
        from specone.stack.detect import detect

        root = self.project(HASHED_FILES)
        queries, _ = audit().collect(detect(root))
        for name, (version, line) in HASHED_VERSIONS.items():
            with self.subTest(name=name):
                usage = queries.get(audit().Query("PyPI", name, version))
                self.assertIsNotNone(usage, f"{name} has no query")
                self.assertEqual([u["line"] for u in usage or []], [line], f"{name} line")

    def test_FIX_DEPS_INIT_AC01_stack_md_records_pinned_versions(self) -> None:
        # FIX-DEPS-INIT-AC01: the written stack files record the clean versions.
        text = self.stack_files(self.project(HASHED_FILES), "api")
        self.assertNotIn("--hash", text, "hash text in stack files")
        for name, (version, _line) in HASHED_VERSIONS.items():
            with self.subTest(name=name):
                row = table_row(text, name)
                self.assertIsNotNone(row, f"{name} row missing")
                self.assertIn(version, row or [], f"{name} version not recorded")
                self.assertFalse(any("\\" in cell for cell in row or []), f"{name} junk")


# --- FIX-DEPS-INIT-AC02: direct non-registry dependencies stay private -----------

NPM_PACKAGE = (
    '{"name": "web", "dependencies": {"lodash": "^4.17.20", "priv": "github:acme/priv"}}\n'
)
PRIVATE_TEXT = ("acme", "codeload", "abc123", "1.0.0", "github")

LOCK_CASES: dict[str, tuple[str, dict[str, str], tuple[str, str, str]]] = {
    "package-lock.json": (
        "web",
        {
            "web/package.json": NPM_PACKAGE,
            "web/package-lock.json": json.dumps(
                {
                    "name": "web",
                    "lockfileVersion": 3,
                    "packages": {
                        "": {
                            "name": "web",
                            "dependencies": {"lodash": "^4.17.20", "priv": "github:acme/priv"},
                        },
                        "node_modules/lodash": {
                            "version": "4.17.20",
                            "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.17.20.tgz",
                        },
                        "node_modules/priv": {
                            "version": "1.0.0",
                            "resolved": "git+ssh://git@github.com/acme/priv.git#abc123",
                        },
                    },
                }
            ),
        },
        ("npm", "lodash", "4.17.20"),
    ),
    "pnpm-lock.yaml": (
        "web",
        {
            "web/package.json": NPM_PACKAGE,
            "web/pnpm-lock.yaml": """lockfileVersion: '9.0'

importers:

  .:
    dependencies:
      lodash:
        specifier: ^4.17.20
        version: 4.17.20
      priv:
        specifier: github:acme/priv
        version: https://codeload.github.com/acme/priv/tar.gz/abc123

packages:

  lodash@4.17.20:
    resolution: {integrity: sha512-AAAA}

  priv@https://codeload.github.com/acme/priv/tar.gz/abc123:
    resolution: {tarball: https://codeload.github.com/acme/priv/tar.gz/abc123}
    version: 1.0.0

snapshots:

  lodash@4.17.20: {}

  priv@https://codeload.github.com/acme/priv/tar.gz/abc123: {}
""",
        },
        ("npm", "lodash", "4.17.20"),
    ),
    "yarn.lock": (
        "web",
        {
            "web/package.json": NPM_PACKAGE,
            "web/yarn.lock": """# THIS IS AN AUTOGENERATED FILE. DO NOT EDIT THIS FILE DIRECTLY.
# yarn lockfile v1


lodash@^4.17.20:
  version "4.17.20"
  resolved "https://registry.yarnpkg.com/lodash/-/lodash-4.17.20.tgz#aaaa"
  integrity sha512-AAAA

"priv@github:acme/priv":
  version "1.0.0"
  resolved "https://codeload.github.com/acme/priv/tar.gz/abc123"
""",
        },
        ("npm", "lodash", "4.17.20"),
    ),
    "uv.lock": (
        "api",
        {
            "api/pyproject.toml": (
                '[project]\nname = "api"\nversion = "0.1.0"\n'
                'dependencies = ["requests>=2.31", "priv"]\n\n'
                '[tool.uv.sources]\npriv = { git = "https://github.com/acme/priv" }\n'
            ),
            "api/uv.lock": """version = 1
requires-python = ">=3.11"

[[package]]
name = "api"
version = "0.1.0"
source = { editable = "." }
dependencies = [{ name = "requests" }, { name = "priv" }]

[[package]]
name = "requests"
version = "2.31.0"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "priv"
version = "1.0.0"
source = { git = "https://github.com/acme/priv?rev=abc123#abc123" }
""",
        },
        ("PyPI", "requests", "2.31.0"),
    ),
    "poetry.lock": (
        "api",
        {
            "api/pyproject.toml": (
                '[tool.poetry]\nname = "api"\nversion = "0.1.0"\n\n'
                '[tool.poetry.dependencies]\npython = "^3.11"\nrequests = "^2.31"\n'
                'priv = { git = "https://github.com/acme/priv.git" }\n'
            ),
            "api/poetry.lock": """[[package]]
name = "requests"
version = "2.31.0"
optional = false
python-versions = ">=3.7"

[[package]]
name = "priv"
version = "1.0.0"
optional = false
python-versions = "*"

[package.source]
type = "git"
url = "https://github.com/acme/priv.git"
reference = "HEAD"
resolved_reference = "abc123"

[metadata]
lock-version = "2.0"
python-versions = "^3.11"
content-hash = "0"
""",
        },
        ("PyPI", "requests", "2.31.0"),
    ),
    "pdm.lock": (
        "api",
        {
            "api/pyproject.toml": (
                '[project]\nname = "api"\nversion = "0.1.0"\n'
                'dependencies = ["requests>=2.31", "priv"]\n'
            ),
            "api/pdm.lock": """# This file is @generated by PDM.

[metadata]
groups = ["default"]
strategy = ["inherit_metadata"]
lock_version = "4.4.1"
content_hash = "sha256:0000"

[[package]]
name = "requests"
version = "2.31.0"
requires_python = ">=3.7"
groups = ["default"]

[[package]]
name = "priv"
version = "1.0.0"
git = "https://github.com/acme/priv.git"
revision = "abc123"
groups = ["default"]
""",
        },
        ("PyPI", "requests", "2.31.0"),
    ),
    "Pipfile.lock": (
        "api",
        {
            "api/Pipfile": (
                '[[source]]\nurl = "https://pypi.org/simple"\nverify_ssl = true\nname = "pypi"\n\n'
                '[packages]\nrequests = "*"\n'
                'priv = {git = "https://github.com/acme/priv.git", ref = "abc123"}\n'
            ),
            "api/Pipfile.lock": json.dumps(
                {
                    "_meta": {
                        "hash": {"sha256": "0000"},
                        "pipfile-spec": 6,
                        "requires": {},
                        "sources": [
                            {"name": "pypi", "url": "https://pypi.org/simple", "verify_ssl": True}
                        ],
                    },
                    "default": {
                        "requests": {
                            "hashes": ["sha256:aaaa"],
                            "index": "pypi",
                            "version": "==2.31.0",
                        },
                        "priv": {
                            "git": "https://github.com/acme/priv.git",
                            "ref": "abc123",
                            "version": "==1.0.0",
                        },
                    },
                    "develop": {},
                },
                indent=4,
            ),
        },
        ("PyPI", "requests", "2.31.0"),
    ),
}


class NonRegistryDirectAC02Test(Case):
    """FIX-DEPS-INIT-AC02: a direct git, folder, file or URL dependency is never sent."""

    def test_FIX_DEPS_INIT_AC02_never_sent_registry_entries_still_sent(self) -> None:
        # FIX-DEPS-INIT-AC02: one non-registry direct dependency per lockfile kind.
        for kind, (_app, files, registry) in LOCK_CASES.items():
            with self.subTest(lockfile=kind):
                fake = FakeOsv()
                code, _payload = self.audit_json(self.project(files), fake)
                self.assertEqual(code, 0, "audit exit code")
                queries = sent(fake)
                self.assertEqual({q for q in queries if q[1] == "priv"}, set(), "priv sent")
                self.assertIn(registry, queries, "registry entry not sent")

    def test_FIX_DEPS_INIT_AC02_listed_not_checkable_by_name_only(self) -> None:
        # FIX-DEPS-INIT-AC02: a name-only `not_checkable` row: no URL, path or version.
        for kind, (app, files, _registry) in LOCK_CASES.items():
            with self.subTest(lockfile=kind):
                _code, payload = self.audit_json(self.project(files), FakeOsv())
                rows = [r for r in payload.get("not_checkable", []) if r.get("name") == "priv"]
                self.assertEqual(len(rows), 1, "priv not listed once")
                row = rows[0]
                self.assertEqual(row.get("app"), app, "app")
                self.assertIsNone(row.get("constraint"), "constraint not null")
                dumped = json.dumps(row)
                for private in PRIVATE_TEXT:
                    self.assertNotIn(private, dumped, f"row holds {private}")

    def test_FIX_DEPS_INIT_AC02_text_report_shows_no_private_text(self) -> None:
        # FIX-DEPS-INIT-AC02: the text report names the dependency only.
        for kind, (_app, files, _registry) in LOCK_CASES.items():
            with self.subTest(lockfile=kind):
                code, out, err = self.cli(self.project(files), fake=FakeOsv())
                self.assertEqual(code, 0, "audit exit code")
                self.assertIn("priv", out + err, "priv not listed")
                for private in ("acme", "codeload", "abc123", "1.0.0"):
                    self.assertNotIn(private, out + err, f"report holds {private}")

    def test_FIX_DEPS_INIT_AC02_stack_records_no_version(self) -> None:
        # FIX-DEPS-INIT-AC02: stack output and stack.md record no version for it.
        for kind, (app, files, _registry) in LOCK_CASES.items():
            with self.subTest(lockfile=kind):
                root = self.project(files)
                dep = self.dependency(self.stack_json(root), "priv")
                self.assertIsNone(dep.get("resolved"), "resolved version recorded")
                row = table_row(self.stack_files(root, app), "priv")
                self.assertIsNotNone(row, "priv row missing")
                self.assertNotIn("1.0.0", " ".join(row or []), "version in stack.md")


# --- FIX-DEPS-INIT-AC03: init handles non-BMP names and deep settings JSON --------

EMOJI = "\U0001f600"


class OddInputAC03Test(Case):
    """FIX-DEPS-INIT-AC03: emoji folders, an emoji CLI path and deep settings JSON."""

    def test_FIX_DEPS_INIT_AC03_emoji_app_folder_gives_valid_config(self) -> None:
        # FIX-DEPS-INIT-AC03: config.toml parses with tomllib and keeps the path.
        root = self.tmp() / "proj"
        (root / f"web{EMOJI}").mkdir(parents=True)
        (root / f"web{EMOJI}" / "package.json").write_text('{"name": "web"}\n', encoding="utf-8")
        code, _payload, _all = self.init(root)
        self.assertEqual(code, 0, "init exit code")
        text = (root / ".specone" / "config.toml").read_text(encoding="utf-8")
        try:
            config = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            self.fail("config.toml does not parse")
        paths = [a.get("path") for a in config.get("apps", []) if isinstance(a, dict)]
        self.assertIn(f"web{EMOJI}", paths, "app path")

    @POSIX_ONLY
    def test_FIX_DEPS_INIT_AC03_launcher_finds_cli_with_emoji_path(self) -> None:
        # FIX-DEPS-INIT-AC03: the launcher runs a CLI whose path has a non-BMP
        # character; `--version` exits 0.
        tmp = self.tmp()
        cli = tmp / f"cli{EMOJI}"
        (cli / "bin").mkdir(parents=True)
        shutil.copy(CLI_DIR / "bin" / "specone", cli / "bin" / "specone")
        (cli / "src").symlink_to(CLI_DIR / "src", target_is_directory=True)
        root = tmp / "proj"
        root.mkdir()
        (root / "pyproject.toml").write_text('[project]\nname = "p"\n', encoding="utf-8")
        from specone import init as init_module

        with mock.patch.object(init_module, "default_cli_bin", lambda: cli / "bin" / "specone"):
            code, _payload, _all = self.init(root)
        self.assertEqual(code, 0, "init exit code")
        launcher = root / ".specone" / "bin" / "specone"
        self.assertTrue(launcher.is_file(), "launcher not written")
        hidden = {"SPECONE_CLI", "CLAUDE_PLUGIN_ROOT", "CLAUDE_CONFIG_DIR", "PYTHONPATH"}
        hidden.add("CLAUDE_CODE_PLUGIN_CACHE_DIR")
        env = {k: v for k, v in os.environ.items() if k not in hidden}
        proc = subprocess.run(
            [str(launcher), "--version"],
            capture_output=True,
            env=env,
            cwd=root,
            timeout=60,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, "launcher --version did not exit 0")

    def test_FIX_DEPS_INIT_AC03_deep_settings_json_warns_and_is_kept(self) -> None:
        # FIX-DEPS-INIT-AC03: a settings file nested 100,000 levels deep (arrays,
        # then objects): exit 0, `claude_settings_invalid`, byte-identical, no traceback.
        depth = 100_000
        bodies = {
            "arrays": "[" * depth + "]" * depth,
            "objects": '{"a":' * depth + "1" + "}" * depth,
        }
        for shape, body in bodies.items():
            with self.subTest(shape=shape):
                root = self.tmp() / "proj"
                (root / ".claude").mkdir(parents=True)
                (root / "pyproject.toml").write_text('[project]\nname = "p"\n', encoding="utf-8")
                settings = root / ".claude" / "settings.json"
                settings.write_bytes(body.encode())
                code, payload, output = self.init(root, "--tools", "claude")
                self.assertEqual(code, 0, "init exit code")
                codes = [w.get("code") for w in payload.get("warnings", [])]
                self.assertIn("claude_settings_invalid", codes, "warning missing")
                self.assertEqual(settings.read_bytes(), body.encode(), "settings changed")
                self.assertNotIn("Traceback", output, "traceback printed")
                self.assertNotIn("internal error", output, "internal error printed")


# --- FIX-DEPS-INIT-AC04: a cut-off OSV reply reads as "cannot reach" -------------

AUDIT_PROJECT = {"api/requirements.txt": "requests==2.19.0\n"}


class CutOffReplyAC04Test(Case):
    """FIX-DEPS-INIT-AC04: IncompleteRead and BadStatusLine from urlopen."""

    def errors(self) -> list[BaseException]:
        """A reply that ends early and one with a bad status line."""
        return [http.client.IncompleteRead(b'{"res'), http.client.BadStatusLine("HTTX/9 ?")]

    def run_real_transport(self, error: BaseException, *args: str) -> tuple[int, str, str]:
        """Runs `specone audit` through the real transport with urlopen failing."""
        mod = audit()
        root = self.project(AUDIT_PROJECT)
        with (
            mock.patch("urllib.request.urlopen", side_effect=error),
            mock.patch.object(mod, "http_fetch", mod._http_fetch),
        ):
            return run_cli(["--root", str(root), "audit", *args])

    def test_FIX_DEPS_INIT_AC04_json_error_says_cannot_reach(self) -> None:
        # FIX-DEPS-INIT-AC04: exit 1, the error starts "cannot reach the OSV database".
        for error in self.errors():
            with self.subTest(error=type(error).__name__):
                code, out, err = self.run_real_transport(error, "--json")
                self.assertEqual(code, 1, "exit code")
                message = str(parse(out).get("error", ""))
                self.assertTrue(
                    message.startswith("cannot reach the OSV database"), "message start"
                )
                self.assertNotIn("Traceback", out + err, "traceback printed")
                self.assertNotIn("internal error", out + err, "internal error printed")

    def test_FIX_DEPS_INIT_AC04_text_error_says_cannot_reach(self) -> None:
        # FIX-DEPS-INIT-AC04: the text output gives the same message, no traceback.
        for error in self.errors():
            with self.subTest(error=type(error).__name__):
                code, out, err = self.run_real_transport(error)
                self.assertEqual(code, 1, "exit code")
                self.assertIn("cannot reach the OSV database", err, "message missing")
                self.assertNotIn("Traceback", out + err, "traceback printed")
                self.assertNotIn("internal error", out + err, "internal error printed")


# --- FIX-DEPS-INIT-AC05: app names and paths cannot leave the project ------------

GOOD_ENTRY = "[[apps]]\nname = 'good'\npath = 'good'\n"
BAD_ENTRIES = {
    "name with /": ("a/b", "bad"),
    "name with backslash": ("a\\b", "bad"),
    "name with colon": ("a:b", "bad"),
    "name .": (".", "bad"),
    "name ..": ("..", "bad"),
    "absolute path": ("bad", "/etc"),
    "drive path backslash": ("bad", "C:\\x"),
    "drive path slash": ("bad", "C:/x"),
    "path with backslash": ("bad", "a\\b"),
    "path with .. part": ("bad", "a/../b"),
}
INVALID = "config: [[apps]] entry 2 has an invalid name or path"
COMMANDS: dict[str, tuple[str, ...]] = {
    "init": ("init", "--json"),
    "validate": ("validate", "--json"),
    "stack detect": ("stack", "detect", "--write", "--json"),
}


def apps_config(name: str, path: str) -> str:
    """A config with one good `[[apps]]` entry and a second one (TOML literal strings)."""
    return f"{GOOD_ENTRY}\n[[apps]]\nname = '{name}'\npath = '{path}'\n"


class AppNameRuleAC05Test(Case):
    """FIX-DEPS-INIT-AC05: init, validate and stack detect refuse a bad entry."""

    def apps_project(self, name: str, path: str) -> Path:
        """Writes a project whose config has the given second `[[apps]]` entry."""
        files: dict[str, str | bytes] = {
            ".specone/config.toml": apps_config(name, path),
            "good/pyproject.toml": '[project]\nname = "good"\n',
            "bad/pyproject.toml": '[project]\nname = "bad"\n',
        }
        if ".." not in path.split("/") and not path.startswith("/") and ":" not in path:
            files[f"{path}/pyproject.toml"] = '[project]\nname = "x"\n'
        return self.project(files)

    def test_FIX_DEPS_INIT_AC05_bad_entry_exits_1_and_changes_nothing(self) -> None:
        # FIX-DEPS-INIT-AC05: each bad name or path, for each command: exit 1,
        # the message, and no file created or changed.
        for label, (name, path) in BAD_ENTRIES.items():
            for command, argv in COMMANDS.items():
                with self.subTest(entry=label, command=command):
                    root = self.apps_project(name, path)
                    before = snapshot(root)
                    code, out, err = run_cli(["--root", str(root), *argv])
                    self.assertEqual(code, 1, "exit code")
                    self.assertIn(INVALID, flat(out + err), "message missing")
                    self.assertEqual(snapshot(root), before, "files changed")

    def test_FIX_DEPS_INIT_AC05_name_with_two_dots_stays_valid(self) -> None:
        # FIX-DEPS-INIT-AC05: `a..b` is a valid name and path.
        for command, argv in COMMANDS.items():
            with self.subTest(command=command):
                root = self.apps_project("a..b", "a..b")
                code, out, err = run_cli(["--root", str(root), *argv])
                self.assertNotIn("invalid name or path", out + err, "a..b refused")
                self.assertEqual(code, 0, "exit code")


# --- FIX-DEPS-INIT-AC06: a spec that names two apps gets a warning ---------------

MULTI = "MULTI"
CONTROL = "CTRL"
TWO_APPS = (
    "[[apps]]\nname = 'web'\npath = 'web'\ntest = 'python3 -m unittest'\n\n"
    "[[apps]]\nname = 'api'\npath = 'api'\ntest = 'python3 -m unittest'\n"
)
FIRST_NO_TEST = (
    "[[apps]]\nname = 'web'\npath = 'web'\n\n"
    "[[apps]]\nname = 'api'\npath = 'api'\ntest = 'python3 -m unittest'\n"
)


class MultiAppHelpers(Case):
    """Project and validate helpers shared by the AC06 test classes."""

    def multi_project(self, specs: Mapping[str, tuple[str, str]], config: str = TWO_APPS) -> Path:
        """Writes specs (ID -> (extra front matter, state)) with their state files."""
        files: dict[str, str | bytes] = {".specone/config.toml": config}
        for spec_id, (front, _state) in specs.items():
            files[spec_rel(spec_id)] = req_spec(spec_id, f"- {GOOD}\n", extra_front=front)
        root = self.project(files)
        for spec_id, (_front, state) in specs.items():
            write_state(root, spec_id, state=state)
        return root

    def validate(self, root: Path) -> tuple[int, dict[str, Any]]:
        """Runs `specone validate --json`."""
        code, out, _err = run_cli(["validate", "--root", str(root), "--json"])
        payload = parse(out)
        self.assertEqual(payload.get("schema"), "specone.validate/1", "validate payload")
        return code, payload

    def warnings(self, payload: Mapping[str, Any], spec_id: str) -> list[dict[str, Any]]:
        """The `multi_app_tests` issues of one spec."""
        return [
            issue
            for issue in payload.get("issues", [])
            if issue.get("code") == "multi_app_tests" and issue.get("spec_id") == spec_id
        ]


class MultiAppAC06Test(MultiAppHelpers):
    """FIX-DEPS-INIT-AC06: `multi_app_tests` for a spec in progress naming two apps."""

    def test_FIX_DEPS_INIT_AC06_two_apps_without_spec_test_warn(self) -> None:
        # FIX-DEPS-INIT-AC06: the warning names the first app and the others.
        root = self.multi_project({MULTI: ("app: [web, api]\n", "implementing")})
        _code, payload = self.validate(root)
        found = self.warnings(payload, MULTI)
        self.assertEqual(len(found), 1, "one multi_app_tests warning")
        issue = found[0]
        self.assertEqual(issue.get("severity"), "warning", "severity")
        message = flat(str(issue.get("message", "")))
        self.assertIn("tests run for app web only", message, "first app")
        self.assertIn("not for api", message, "other apps")
        self.assertIn("set a spec-level test", message, "hint")

    def test_FIX_DEPS_INIT_AC06_every_other_app_is_named(self) -> None:
        # FIX-DEPS-INIT-AC06: with three apps, both others are named.
        config = TWO_APPS + "\n[[apps]]\nname = 'jobs'\npath = 'jobs'\ntest = 'true'\n"
        root = self.multi_project({MULTI: ("app: [web, api, jobs]\n", "implementing")}, config)
        _code, payload = self.validate(root)
        found = self.warnings(payload, MULTI)
        self.assertEqual(len(found), 1, "one multi_app_tests warning")
        message = flat(str(found[0].get("message", "")))
        self.assertIn("tests run for app web only", message, "first app")
        for other in ("api", "jobs"):
            self.assertIn(other, message.split("only", 1)[-1], f"{other} not named")

    def test_FIX_DEPS_INIT_AC06_first_app_without_test_says_no_tests_run(self) -> None:
        # FIX-DEPS-INIT-AC06: when the first app has no `test`, no app's tests run.
        root = self.multi_project({MULTI: ("app: [web, api]\n", "implementing")}, FIRST_NO_TEST)
        _code, payload = self.validate(root)
        found = self.warnings(payload, MULTI)
        self.assertEqual(len(found), 1, "one multi_app_tests warning")
        message = flat(str(found[0].get("message", ""))).lower()
        self.assertIn("no app", message, "no-test wording")
        self.assertNotIn("tests run for app web only", message, "claims web tests run")

    def test_FIX_DEPS_INIT_AC06_warning_keeps_exit_code(self) -> None:
        # FIX-DEPS-INIT-AC06: the same spec with one app exits the same.
        single = self.multi_project({MULTI: ("app: web\n", "implementing")})
        expected, _payload = self.validate(single)
        root = self.multi_project({MULTI: ("app: [web, api]\n", "implementing")})
        code, payload = self.validate(root)
        self.assertEqual(len(self.warnings(payload, MULTI)), 1, "warning missing")
        self.assertEqual(code, expected, "exit code changed")

    def test_FIX_DEPS_INIT_AC06_no_warning_with_spec_test_or_when_closed(self) -> None:
        # FIX-DEPS-INIT-AC06: a spec-level `test`, `done` or `cancelled` gives no
        # warning; a control spec in the same project does get one.
        subjects = {
            "spec test": ("app: [web, api]\ntest: python3 -m unittest\n", "implementing"),
            "done": ("app: [web, api]\n", "done"),
            "cancelled": ("app: [web, api]\n", "cancelled"),
        }
        for label, subject in subjects.items():
            with self.subTest(case=label):
                root = self.multi_project(
                    {MULTI: subject, CONTROL: ("app: [web, api]\n", "implementing")}
                )
                _code, payload = self.validate(root)
                self.assertEqual(self.warnings(payload, MULTI), [], "subject warned")
                self.assertEqual(len(self.warnings(payload, CONTROL)), 1, "control not warned")


# --- FIX-DEPS-INIT-AC07: generated reports are not committed ---------------------

GITIGNORE = ".specone/.gitignore"


class ReportsIgnoredAC07Test(Case):
    """FIX-DEPS-INIT-AC07: `.specone/.gitignore` holds `reports/`."""

    def base(self) -> Path:
        """A project folder with one Python app and no config."""
        root = self.tmp() / "proj"
        root.mkdir()
        (root / "pyproject.toml").write_text('[project]\nname = "p"\n', encoding="utf-8")
        return root

    def lines(self, root: Path) -> list[str]:
        """The stripped lines of `.specone/.gitignore`."""
        return [ln.strip() for ln in (root / GITIGNORE).read_text(encoding="utf-8").splitlines()]

    def test_FIX_DEPS_INIT_AC07_new_gitignore_has_reports(self) -> None:
        # FIX-DEPS-INIT-AC07: a created file has the line `reports/`.
        root = self.base()
        code, payload, _all = self.init(root)
        self.assertEqual(code, 0, "init exit code")
        self.assertIn(GITIGNORE, payload.get("created", []), "gitignore not created")
        self.assertIn("reports/", self.lines(root), "reports/ missing")

    def test_FIX_DEPS_INIT_AC07_rerun_adds_reports_and_keeps_user_lines(self) -> None:
        # FIX-DEPS-INIT-AC07: a rerun adds the missing line; user lines stay.
        root = self.base()
        self.assertEqual(self.init(root)[0], 0, "first init exit code")
        old = "# mine\nmy-cache/\n*.lock\nstate/\n*.handoff.md\n"
        (root / GITIGNORE).write_text(old, encoding="utf-8")
        code, payload, _all = self.init(root)
        self.assertEqual(code, 0, "second init exit code")
        self.assertIn(GITIGNORE, payload.get("updated", []), "gitignore not updated")
        lines = self.lines(root)
        self.assertIn("reports/", lines, "reports/ missing")
        for kept in ("# mine", "my-cache/", "*.lock", "state/", "*.handoff.md"):
            self.assertIn(kept, lines, f"{kept} lost")

    def test_FIX_DEPS_INIT_AC07_file_with_reports_is_unchanged(self) -> None:
        # FIX-DEPS-INIT-AC07: a file that already has every line is left byte-identical.
        root = self.base()
        self.assertEqual(self.init(root)[0], 0, "first init exit code")
        full = "# mine\nreports/\n*.lock\nstate/\n*.handoff.md\nbackup/\n"
        (root / GITIGNORE).write_text(full, encoding="utf-8")
        code, payload, _all = self.init(root)
        self.assertEqual(code, 0, "second init exit code")
        self.assertEqual((root / GITIGNORE).read_text(encoding="utf-8"), full, "file changed")
        self.assertNotIn(GITIGNORE, payload.get("updated", []), "listed as updated")


# --- review fixes ----------------------------------------------------------------

PIN_PACKAGE = '{"name": "web", "dependencies": {"lodash": "^4.17.20", "my-lib": "1.0.0"}}\n'
PIN_PRIVATE = ("acme", "abc123", "1.0.0", "libs")
LODASH_LOCK = {
    "version": "4.17.20",
    "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.17.20.tgz",
}


def npm_pin_lock(entry: dict[str, Any]) -> str:
    """A package-lock.json whose `my-lib` entry is the given one."""
    return json.dumps(
        {
            "name": "web",
            "lockfileVersion": 3,
            "packages": {
                "": {
                    "name": "web",
                    "dependencies": {"lodash": "^4.17.20", "my-lib": "1.0.0"},
                },
                "node_modules/lodash": LODASH_LOCK,
                "node_modules/my-lib": entry,
                "libs/my-lib": {"name": "my-lib", "version": "1.0.0"},
            },
        }
    )


def pnpm_pin_lock(value: str) -> str:
    """A pnpm-lock.yaml whose `my-lib` importer version is the given value."""
    return f"""lockfileVersion: '9.0'

importers:

  .:
    dependencies:
      lodash:
        specifier: ^4.17.20
        version: 4.17.20
      my-lib:
        specifier: 1.0.0
        version: {value}

packages:

  lodash@4.17.20:
    resolution: {{integrity: sha512-AAAA}}

snapshots:

  lodash@4.17.20: {{}}
"""


def yarn_pin_lock(resolved: str) -> str:
    """A yarn.lock whose `my-lib@1.0.0` entry resolves to the given place."""
    return f"""# yarn lockfile v1


lodash@^4.17.20:
  version "4.17.20"
  resolved "https://registry.yarnpkg.com/lodash/-/lodash-4.17.20.tgz#aaaa"
  integrity sha512-AAAA

my-lib@1.0.0:
  version "1.0.0"
  resolved "{resolved}"
"""


GIT_URL = "git+ssh://git@github.com/acme/my-lib.git#abc123"
PIN_CASES: dict[str, dict[str, str]] = {
    "package-lock link": {
        "web/package-lock.json": npm_pin_lock({"resolved": "libs/my-lib", "link": True}),
    },
    "package-lock file": {
        "web/package-lock.json": npm_pin_lock(
            {"version": "1.0.0", "resolved": "file:../libs/my-lib"}
        ),
    },
    "package-lock git": {
        "web/package-lock.json": npm_pin_lock({"version": "1.0.0", "resolved": GIT_URL}),
    },
    "pnpm link": {"web/pnpm-lock.yaml": pnpm_pin_lock("link:../libs/my-lib")},
    "pnpm file": {"web/pnpm-lock.yaml": pnpm_pin_lock("file:../libs/my-lib")},
    "yarn file": {"web/yarn.lock": yarn_pin_lock("file:../libs/my-lib")},
    "yarn git": {"web/yarn.lock": yarn_pin_lock(GIT_URL)},
}


def pin_files(case: str) -> dict[str, str | bytes]:
    """The project files of one exact-pin case."""
    return {"web/package.json": PIN_PACKAGE, **PIN_CASES[case]}


UV_AGREE = """version = 1
requires-python = ">=3.11"

[[package]]
name = "api"
version = "0.1.0"
source = { editable = "." }
dependencies = [{ name = "top" }]

[[package]]
name = "top"
version = "1.0.0"
source = { registry = "https://pypi.org/simple" }
dependencies = [{ name = "nosrc" }, { name = "reg" }, { name = "gitdep" }, { name = "pathdep" }]

[[package]]
name = "nosrc"
version = "2.0.0"

[[package]]
name = "reg"
version = "3.0.0"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "gitdep"
version = "4.0.0"
source = { git = "https://github.com/acme/gitdep?rev=abc123#abc123" }

[[package]]
name = "pathdep"
version = "5.0.0"
source = { path = "../pathdep" }
"""

PIPFILE_GIT = {
    "api/Pipfile": (
        '[[source]]\nurl = "https://pypi.org/simple"\nverify_ssl = true\nname = "pypi"\n\n'
        '[packages]\nrequests = "*"\n'
        'priv = {git = "https://github.com/acme/priv.git", ref = "abc123"}\n'
    ),
    "api/Pipfile.lock": json.dumps(
        {
            "_meta": {"hash": {"sha256": "0000"}, "pipfile-spec": 6, "requires": {}},
            "default": {
                "requests": {"hashes": ["sha256:aaaa"], "index": "pypi", "version": "==2.31.0"},
                "priv": {"git": "https://github.com/acme/priv.git", "ref": "abc123"},
            },
            "develop": {},
        }
    ),
}

LAUNCHER_TMPL = CLI_DIR / "src" / "specone" / "templates" / "launcher.tmpl"


class ReviewFixesTest(Case):
    """Review findings F1 and F3-F6 of FIX-DEPS-INIT (AC02, AC03)."""

    def rows(self, payload: Mapping[str, Any], name: str) -> list[dict[str, Any]]:
        """The `not_checkable` rows of one dependency."""
        return [r for r in payload.get("not_checkable", []) if r.get("name") == name]

    def test_FIX_DEPS_INIT_AC02_exact_pin_with_non_registry_lock_entry_never_sent(self) -> None:
        # FIX-DEPS-INIT-AC02 (F1): `"my-lib": "1.0.0"` locked as a link, file or
        # git entry is not sent to OSV; lodash still is.
        for case in PIN_CASES:
            with self.subTest(case=case):
                fake = FakeOsv()
                code, _payload = self.audit_json(self.project(pin_files(case)), fake)
                self.assertEqual(code, 0, "audit exit code")
                queries = sent(fake)
                self.assertEqual({q for q in queries if q[1] == "my-lib"}, set(), "my-lib sent")
                self.assertIn(("npm", "lodash", "4.17.20"), queries, "lodash not sent")

    def test_FIX_DEPS_INIT_AC02_exact_pin_with_non_registry_lock_entry_name_only(self) -> None:
        # FIX-DEPS-INIT-AC02 (F1): one name-only row, reason "not a registry entry".
        for case in PIN_CASES:
            with self.subTest(case=case):
                _code, payload = self.audit_json(self.project(pin_files(case)), FakeOsv())
                rows = self.rows(payload, "my-lib")
                self.assertEqual(len(rows), 1, "my-lib not listed once")
                self.assertEqual(rows[0].get("reason"), "not a registry entry", "reason")
                self.assertIsNone(rows[0].get("constraint"), "constraint not null")
                dumped = json.dumps(rows[0])
                for private in PIN_PRIVATE:
                    self.assertNotIn(private, dumped, f"row holds {private}")

    def test_FIX_DEPS_INIT_AC02_exact_pin_with_non_registry_lock_entry_no_stack_version(
        self,
    ) -> None:
        # FIX-DEPS-INIT-AC02 (F1): stack output and stack.md record no version.
        for case in PIN_CASES:
            with self.subTest(case=case):
                root = self.project(pin_files(case))
                dep = self.dependency(self.stack_json(root), "my-lib")
                self.assertIsNone(dep.get("resolved"), "resolved version recorded")
                row = table_row(self.stack_files(root, "web"), "my-lib")
                self.assertIsNotNone(row, "my-lib row missing")
                cells = row or []
                self.assertGreater(len(cells), 3, "row too short")
                self.assertNotIn("1.0.0", cells[3] if len(cells) > 3 else "", "resolved cell")

    def test_FIX_DEPS_INIT_AC02_uv_lock_reader_agrees_with_transitive_walk(self) -> None:
        # FIX-DEPS-INIT-AC02 (F3): read_python_lock marks the same uv.lock entries
        # non-registry as the transitive walk leaves out: no source, registry,
        # git and path sources.
        try:
            from specone.stack import locks
        except ImportError:
            self.fail("specone.stack.locks missing")
        read = locks.read_python_lock("uv.lock", UV_AGREE)
        tree = locks.transitive_packages("uv.lock", UV_AGREE, "", {"top"}) or {}
        versions = {"nosrc": "2.0.0", "reg": "3.0.0", "gitdep": "4.0.0", "pathdep": "5.0.0"}
        for name, version in versions.items():
            with self.subTest(entry=name):
                self.assertIn(name, read, "entry not read")
                registry_in_read = read.get(name) != ""
                registry_in_walk = (name, version) in tree
                self.assertEqual(registry_in_read, registry_in_walk, "reader and walk disagree")

    def test_FIX_DEPS_INIT_AC02_pipfile_versionless_git_entry_name_only(self) -> None:
        # FIX-DEPS-INIT-AC02 (F5): a Pipfile.lock git entry without `version`
        # gets the name-only "not a registry entry" row.
        fake = FakeOsv()
        code, payload = self.audit_json(self.project(PIPFILE_GIT), fake)
        self.assertEqual(code, 0, "audit exit code")
        self.assertEqual({q for q in sent(fake) if q[1] == "priv"}, set(), "priv sent")
        rows = self.rows(payload, "priv")
        self.assertEqual(len(rows), 1, "priv not listed once")
        self.assertEqual(rows[0].get("reason"), "not a registry entry", "reason")
        self.assertIsNone(rows[0].get("constraint"), "constraint not null")
        dumped = json.dumps(rows[0])
        for private in ("acme", "abc123", "github"):
            self.assertNotIn(private, dumped, f"row holds {private}")

    def test_FIX_DEPS_INIT_AC02_unlocked_dependency_keeps_old_row(self) -> None:
        # FIX-DEPS-INIT-AC02 (F6): with no lockfile, `github:acme/priv` keeps the
        # pre-change row: reason "no resolved version", masked constraint shown.
        files: dict[str, str | bytes] = {"web/package.json": NPM_PACKAGE}
        _code, payload = self.audit_json(self.project(files), FakeOsv())
        rows = self.rows(payload, "priv")
        self.assertEqual(len(rows), 1, "priv not listed once")
        self.assertEqual(rows[0].get("reason"), "no resolved version", "reason changed")
        self.assertEqual(rows[0].get("constraint"), "github:acme/priv", "constraint changed")

    def test_FIX_DEPS_INIT_AC03_launcher_keeps_lone_surrogate_target(self) -> None:
        # FIX-DEPS-INIT-AC03 (F4): a TARGET with a lone surrogate (non-UTF-8 POSIX
        # path) loads without error and keeps the path as given.
        target = "/home/u/a\udcffb/cli"
        text = LAUNCHER_TMPL.read_text(encoding="utf-8")
        text = text.replace("{{MODE}}", json.dumps("file")).replace(
            "{{TARGET}}", json.dumps(target)
        )
        body, _sep, _rest = text.rpartition("\nmain()")
        namespace: dict[str, Any] = {"__name__": "launcher_under_test"}
        raised = False
        try:
            exec(compile(body + "\n", "launcher.tmpl", "exec"), namespace)  # noqa: S102
        except UnicodeError:
            raised = True
        self.assertFalse(raised, "launcher raised at import")
        self.assertEqual(namespace.get("TARGET"), target, "TARGET changed")


class MultiAppReviewTest(MultiAppHelpers):
    """Review findings F2 and F7 of FIX-DEPS-INIT (AC06)."""

    def test_FIX_DEPS_INIT_AC06_first_configured_app_is_named(self) -> None:
        # FIX-DEPS-INIT-AC06 (F2): with `app: [missing, api]` the warning names
        # api, the app whose tests run (as workflow.app_for picks it).
        root = self.multi_project({MULTI: ("app: [missing, api]\n", "implementing")})
        _code, payload = self.validate(root)
        found = self.warnings(payload, MULTI)
        self.assertEqual(len(found), 1, "one multi_app_tests warning")
        message = flat(str(found[0].get("message", "")))
        self.assertIn("tests run for app api only", message, "api not named")

    def test_FIX_DEPS_INIT_AC06_blank_spec_test_still_warns(self) -> None:
        # FIX-DEPS-INIT-AC06 (F2): a blank `test: "  "` counts as no spec test.
        front = 'app: [web, api]\ntest: "  "\n'
        root = self.multi_project({MULTI: (front, "implementing")})
        _code, payload = self.validate(root)
        found = self.warnings(payload, MULTI)
        self.assertEqual(len(found), 1, "blank test hid the warning")

    def test_FIX_DEPS_INIT_AC06_legacy_spec_warns(self) -> None:
        # FIX-DEPS-INIT-AC06 (F7): a spec with no state.json naming two apps and
        # no spec test warns too; only done and cancelled are exempt.
        files: dict[str, str | bytes] = {
            ".specone/config.toml": TWO_APPS,
            spec_rel(MULTI): req_spec(MULTI, f"- {GOOD}\n", extra_front="app: [web, api]\n"),
        }
        root = self.project(files)
        self.assertFalse((root / spec_rel(MULTI, "state.json")).exists(), "state file present")
        _code, payload = self.validate(root)
        found = self.warnings(payload, MULTI)
        self.assertEqual(len(found), 1, "legacy spec not warned")
