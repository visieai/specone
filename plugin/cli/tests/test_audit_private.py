"""Tests for never sending possibly private packages to OSV (spec: AUDIT-PRIVATE).

Every test name carries the AC it covers. `specone audit --json` runs
in-process with a fake OSV transport (`tests/osv_records.py`), so no test
touches the network, and no test runs a real `go`: `go env GOPRIVATE` is
answered by a stand-in (`go_env_private`), or `subprocess.Popen` is faked
for the tests of that runner itself.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from tests.osv_records import FakeOsv
from tests.test_audit import PDM_LOCK, PDM_PYPROJECT, PNPM_V9_LOCK, audit
from tests.test_fix_deps_init import Case, sent

CONFIG = ".specone/config.toml"
PRIVATE_URL = "https://tok@pkgs.acme.example/simple"
NEVER_SHOWN = ("acme.example", "tok@", "https://")  # no URL, host or user info


def config(*lines: str) -> str:
    """A `.specone/config.toml` with an `[audit]` table holding the given lines."""
    return "[audit]\n" + "".join(f"{line}\n" for line in lines)


NAMED = config('private_packages = ["@acme/*", "Acme_Core", "github.com/acme/*", "left-pad"]')

NPM_PACKAGE = json.dumps(
    {
        "name": "web",
        "dependencies": {
            "@acme/ui": "^1.0.0",
            "left-pad": "^1.3.0",
            "left-pad-x": "^1.0.0",
            "parent": "^1.0.0",
            "@acme/unlocked": "^2.0.0",
        },
    }
)


def npm_lock() -> str:
    """A v3 package-lock: `parent` pulls in `@acme/inner`, which pulls in `deep-x`."""
    reg = "https://registry.npmjs.org"
    V = "1.0.0"  # noqa: N806 - the version in each tarball name
    return json.dumps(
        {
            "name": "web",
            "lockfileVersion": 3,
            "packages": {
                "": {"name": "web"},
                "node_modules/@acme/ui": {
                    "version": "1.0.0",
                    "resolved": f"{reg}/@acme/ui/-/ui-{V}.tgz",
                },
                "node_modules/left-pad": {
                    "version": "1.3.0",
                    "resolved": f"{reg}/left-pad/-/left-pad-1.3.0.tgz",
                },
                "node_modules/left-pad-x": {
                    "version": "1.0.0",
                    "resolved": f"{reg}/left-pad-x/-/left-pad-x-{V}.tgz",
                },
                "node_modules/parent": {
                    "version": "1.0.0",
                    "resolved": f"{reg}/parent/-/parent-{V}.tgz",
                    "dependencies": {"@acme/inner": "^1.0.0"},
                },
                "node_modules/@acme/inner": {
                    "version": "1.0.0",
                    "resolved": f"{reg}/@acme/inner/-/inner-{V}.tgz",
                    "dependencies": {"deep-x": "^1.0.0"},
                },
                "node_modules/deep-x": {
                    "version": "1.0.0",
                    "resolved": f"{reg}/deep-x/-/deep-x-{V}.tgz",
                },
            },
        }
    )


GO_MOD = (
    "module example.com/svc\n\ngo 1.22\n\nrequire (\n"
    "\tgithub.com/acme/billing/v2 v2.1.0\n"
    "\tgithub.com/acme/deep v1.0.0 // indirect\n"
    "\tgithub.com/public/lib v1.4.0\n"
    ")\n"
)


def names(fake: FakeOsv) -> set[str]:
    """The package names sent to the fake OSV."""
    return {name for _eco, name, _version in sent(fake)}


def rows(payload: dict[str, Any], reason: str = "private registry") -> dict[str, dict[str, Any]]:
    """The `not_checkable` rows with one reason, by name."""
    return {r["name"]: r for r in payload["not_checkable"] if r["reason"] == reason}


def codes(payload: dict[str, Any]) -> list[str]:
    """The warning codes, in output order."""
    return [w["code"] for w in payload["warnings"]]


class PrivateCase(Case):
    """Runs `specone audit --json` with a fake OSV and a stand-in `go env`."""

    def run_audit(
        self, files: dict[str, str | bytes], go_env: tuple[str | None, str | None] = ("", None)
    ) -> tuple[int, dict[str, Any], FakeOsv, str]:
        """Writes a project, runs the audit and returns exit, payload, fake and stdout."""
        root = self.project(files)
        fake = FakeOsv(hits={}, records={})
        with mock.patch.object(audit(), "go_env_private", lambda: go_env, create=True):
            code, out, _err = self.cli(root, "--json", fake=fake)
        return code, json.loads(out), fake, out

    def one(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        """The one item of a list (fails when there is not exactly one)."""
        self.assertEqual(len(items), 1, "not one warning")
        return items[0]

    def no_secret_shown(self, out: str) -> None:
        """No URL, host or user info from the settings is in the output."""
        for text in NEVER_SHOWN:
            self.assertNotIn(text, out)


# --- AUDIT-PRIVATE-AC01 ------------------------------------------------------


class NamedAC01(PrivateCase):
    """AUDIT-PRIVATE-AC01: `[audit] private_packages` keeps named packages out."""

    def files(self) -> dict[str, str | bytes]:
        return {
            CONFIG: NAMED,
            "web/package.json": NPM_PACKAGE,
            "web/package-lock.json": npm_lock(),
            "api/requirements.txt": "acme-core==1.0.0\nrequests==2.31.0\n",
            "svc/go.mod": GO_MOD,
        }

    def test_AUDIT_PRIVATE_AC01_named_packages_are_in_no_query(self) -> None:
        # AUDIT-PRIVATE-AC01: prefix and exact entries, PEP 503 for Python,
        # every ecosystem; `left-pad-x` is still checked.
        code, payload, fake, _out = self.run_audit(self.files())
        self.assertEqual(code, 0)
        sent_names = names(fake)
        for name in ("@acme/ui", "acme-core", "github.com/acme/billing/v2", "left-pad"):
            with self.subTest(name=name):
                self.assertNotIn(name, sent_names)
        self.assertIn("left-pad-x", sent_names)
        self.assertIn("requests", sent_names)
        self.assertIn("github.com/public/lib", sent_names)
        self.assertNotIn("github.com/acme/deep", sent_names, "an // indirect module matches too")
        withheld = rows(payload)
        for name in ("@acme/ui", "acme-core", "github.com/acme/billing/v2", "left-pad"):
            with self.subTest(row=name):
                self.assertIn(name, withheld)
                self.assertIsNone(withheld[name]["constraint"])

    def test_AUDIT_PRIVATE_AC01_tree_match_skipped_and_walk_stops(self) -> None:
        # AUDIT-PRIVATE-AC01: a matching tree package has no row, and nothing
        # below it is sent.
        _code, payload, fake, _out = self.run_audit(self.files())
        sent_names = names(fake)
        self.assertIn("parent", sent_names)
        self.assertNotIn("@acme/inner", sent_names)
        self.assertNotIn("deep-x", sent_names)
        self.assertNotIn("@acme/inner", {r["name"] for r in payload["not_checkable"]})

    def test_AUDIT_PRIVATE_AC01_match_wins_over_other_reasons(self) -> None:
        # AUDIT-PRIVATE-AC01: an unlocked matching dependency is `private registry`,
        # not `no resolved version`.
        _code, payload, _fake, _out = self.run_audit(self.files())
        row = rows(payload).get("@acme/unlocked")
        self.assertIsNotNone(row)
        assert row is not None
        self.assertIsNone(row["constraint"])
        self.assertNotIn("@acme/unlocked", rows(payload, "no resolved version"))

    def test_AUDIT_PRIVATE_AC01_missing_or_empty_changes_nothing(self) -> None:
        # AUDIT-PRIVATE-AC01: no table, no key or `[]` sends every package.
        for text in ("", "[audit]\n", config("private_packages = []")):
            with self.subTest(config=text):
                files = self.files()
                files[CONFIG] = text
                _code, payload, fake, _out = self.run_audit(files)
                self.assertIn("@acme/ui", names(fake))
                self.assertIn("acme-core", names(fake))
                self.assertNotIn("@acme/ui", rows(payload))

    def test_AUDIT_PRIVATE_AC01_bad_value_exits_1_before_osv(self) -> None:
        # AUDIT-PRIVATE-AC01: a value that is not a list of names exits 1 with
        # nothing sent, and the error names the key.
        bad = (
            '"@acme/*"',
            "[1]",
            '[""]',
            '[" "]',
            '["a b"]',
            '["a,b"]',
            '["a*b"]',
            '["*"]',
            '["**"]',
        )
        for value in bad:
            with self.subTest(value=value):
                root = self.project(
                    {CONFIG: config(f"private_packages = {value}"), "web/package.json": "{}"}
                )
                fake = FakeOsv(hits={}, records={})
                code, out, _err = self.cli(root, "--json", fake=fake)
                self.assertEqual(code, 1)
                self.assertEqual(fake.calls, [])
                payload = json.loads(out)
                self.assertEqual(payload["schema"], "specone.error/1")
                self.assertIn("[audit] private_packages", payload["error"])

    def test_AUDIT_PRIVATE_AC01_public_registries_and_named_both_checked_first(self) -> None:
        # AUDIT-PRIVATE-AC01: a bad `public_registries` and a bad `private_packages`
        # are both checked before detection: either one exits 1, nothing sent.
        for lines in (
            ('public_registries = ["a b"]', 'private_packages = ["ok"]'),
            ('public_registries = ["npm.acme.example"]', 'private_packages = ["*"]'),
        ):
            with self.subTest(lines=lines):
                root = self.project({CONFIG: config(*lines), "web/package.json": "{}"})
                fake = FakeOsv(hits={}, records={})
                code, _out, _err = self.cli(root, "--json", fake=fake)
                self.assertEqual(code, 1)
                self.assertEqual(fake.calls, [])


# --- AUDIT-PRIVATE-AC02 ------------------------------------------------------

PNPM_PACKAGE = (
    '{"name": "web", "dependencies": {"express": "^4.18.0", "cookie-parser": "^1.4.0"}}\n'
)


DEPS = ("pub", "corp", "bare")


class SettingsAC02(PrivateCase):
    """AUDIT-PRIVATE-AC02: a private setting withholds packages with no recorded source."""

    def test_AUDIT_PRIVATE_AC02_pnpm_registry_withholds_unrecorded(self) -> None:
        # AUDIT-PRIVATE-AC02: `pnpm-workspace.yaml` names a private registry and
        # `pnpm-lock.yaml` records no source: nothing of that app is sent.
        files: dict[str, str | bytes] = {
            CONFIG: "",
            "web/package.json": PNPM_PACKAGE,
            "web/pnpm-lock.yaml": PNPM_V9_LOCK,
            "web/pnpm-workspace.yaml": (
                "packages:\n  - '.'\n# registry: https://ignored.example\n"
                f"registry: {PRIVATE_URL}\n"
            ),
        }
        code, payload, fake, out = self.run_audit(files)
        self.assertEqual(code, 0)
        self.assertEqual({n for n in names(fake) if n != "stdlib"}, set())
        self.assertEqual(set(rows(payload)), {"express", "cookie-parser"})
        warning = self.one([w for w in payload["warnings"] if w["code"] == "registry_unrecorded"])
        self.assertEqual(warning["app"], "web")
        self.assertEqual(warning["files"], ["web/pnpm-workspace.yaml"])
        self.assertRegex(
            warning["message"],
            r"^web/pnpm-workspace\.yaml: a private registry or index is set and "
            r"web/pnpm-lock\.yaml does not record each package's source; \d+ packages not sent$",
        )
        self.no_secret_shown(out)

    def test_AUDIT_PRIVATE_AC02_registries_block_and_public_only(self) -> None:
        # AUDIT-PRIVATE-AC02: a `registries` block with a private scope host counts;
        # only public hosts change nothing.
        private = "registries:\n  default: https://registry.npmjs.org/\n  '@acme': https://npm.acme.example/\n"
        public = "registries:\n  default: https://registry.npmjs.org/\n"
        for text, withheld in ((private, True), (public, False)):
            with self.subTest(withheld=withheld):
                files: dict[str, str | bytes] = {
                    CONFIG: "",
                    "web/package.json": PNPM_PACKAGE,
                    "web/pnpm-lock.yaml": PNPM_V9_LOCK,
                    "web/pnpm-workspace.yaml": text,
                }
                _code, payload, fake, _out = self.run_audit(files)
                self.assertEqual("express" in names(fake), not withheld)
                self.assertEqual("registry_unrecorded" in codes(payload), withheld)

    def test_AUDIT_PRIVATE_AC02_requirements_index_withholds_pins(self) -> None:
        # AUDIT-PRIVATE-AC02: `--index-url` on a private host; pins have no lockfile
        # entry, so they are withheld; the message names "the pins".
        files: dict[str, str | bytes] = {
            CONFIG: "",
            "api/requirements.txt": f"--index-url {PRIVATE_URL}\nrequests==2.31.0\n",
        }
        _code, payload, fake, out = self.run_audit(files)
        self.assertNotIn("requests", names(fake))
        self.assertIn("requests", rows(payload))
        warning = self.one([w for w in payload["warnings"] if w["code"] == "registry_unrecorded"])
        self.assertEqual(warning["files"], ["api/requirements.txt"])
        self.assertIn(
            "the pins does not record each package's source; 1 packages not sent",
            warning["message"],
        )
        self.no_secret_shown(out)

    def test_AUDIT_PRIVATE_AC02_requirements_option_forms(self) -> None:
        # AUDIT-PRIVATE-AC02: `-i`, `--index-url=` and `--extra-index-url` all count;
        # a public index alone changes nothing.
        for line, withheld in (
            ("-i https://pkgs.acme.example/simple", True),
            ("--index-url=https://pkgs.acme.example/simple", True),
            ("--extra-index-url https://pkgs.acme.example/simple", True),
            ("--extra-index-url ../wheels", True),
            ("-ihttps://pkgs.acme.example/simple", True),
            ("-i https://pypi.org/simple", False),
        ):
            with self.subTest(line=line):
                files: dict[str, str | bytes] = {
                    CONFIG: "",
                    "api/requirements.txt": f"{line}\nrequests==2.31.0\n",
                }
                _code, _payload, fake, _out = self.run_audit(files)
                self.assertEqual("requests" in names(fake), not withheld)

    def test_AUDIT_PRIVATE_AC02_pdm_source_withholds_pdm_lock(self) -> None:
        # AUDIT-PRIVATE-AC02: `[[tool.pdm.source]]` on a private host; `pdm.lock`
        # records no source, so its direct and tree packages are not sent.
        pyproject = PDM_PYPROJECT + f'\n[[tool.pdm.source]]\nname = "acme"\nurl = "{PRIVATE_URL}"\n'
        files: dict[str, str | bytes] = {
            CONFIG: "",
            "api/pyproject.toml": pyproject,
            "api/pdm.lock": PDM_LOCK,
        }
        _code, payload, fake, out = self.run_audit(files)
        self.assertEqual({n for n in names(fake) if n != "stdlib"}, set())
        self.assertEqual(set(rows(payload)), {"requests", "httpx"})
        warning = self.one([w for w in payload["warnings"] if w["code"] == "registry_unrecorded"])
        self.assertIn("api/pdm.lock does not record each package's source", warning["message"])
        self.no_secret_shown(out)

    def test_AUDIT_PRIVATE_AC02_recorded_source_judged_by_source(self) -> None:
        # AUDIT-PRIVATE-AC02: with a private `[[tool.uv.index]]`, a uv.lock entry
        # that records `pypi.org` is still sent; one from the private index is not.
        pyproject = (
            '[project]\nname = "api"\nversion = "0.1.0"\n'
            'dependencies = ["requests>=2", "inhouse>=1"]\n\n'
            f'[[tool.uv.index]]\nname = "acme"\nurl = "{PRIVATE_URL}"\n'
        )
        uv_lock = (
            "version = 1\n\n"
            '[[package]]\nname = "api"\nversion = "0.1.0"\nsource = { editable = "." }\n'
            'dependencies = [{ name = "requests" }, { name = "inhouse" }]\n\n'
            '[[package]]\nname = "requests"\nversion = "2.31.0"\n'
            'source = { registry = "https://pypi.org/simple" }\n\n'
            '[[package]]\nname = "inhouse"\nversion = "1.0.0"\n'
            'source = { registry = "https://pkgs.acme.example/simple" }\n'
        )
        files: dict[str, str | bytes] = {
            CONFIG: "",
            "api/pyproject.toml": pyproject,
            "api/uv.lock": uv_lock,
        }
        _code, payload, fake, _out = self.run_audit(files)
        self.assertIn("requests", names(fake))
        self.assertNotIn("inhouse", names(fake))
        self.assertNotIn("registry_unrecorded", codes(payload))

    def test_AUDIT_PRIVATE_AC02_newer_lockfiles_record_a_source(self) -> None:
        # AUDIT-PRIVATE-AC02 (audit F2): under a private setting, `npm-shrinkwrap.json`
        # `resolved`, a `bun.lock` registry item and a `pylock.toml` `index` record
        # a source: a public one is sent, a private one and a missing one are not.
        npm_reg = "https://registry.npmjs.org/"

        def tgz(name: str) -> str:
            return f"{name}/-/{name}-1.0.0.tgz"

        workspace = f"packages:\n  - '.'\nregistry: {PRIVATE_URL}\n"
        shrinkwrap = json.dumps(
            {
                "lockfileVersion": 3,
                "packages": {
                    "": {"name": "web"},
                    "node_modules/pub": {"version": "1.0.0", "resolved": f"{npm_reg}{tgz('pub')}"},
                    "node_modules/corp": {
                        "version": "1.0.0",
                        "resolved": f"{PRIVATE_URL}/{tgz('corp')}",
                    },
                    "node_modules/bare": {"version": "1.0.0"},
                },
            }
        )
        bun = json.dumps(
            {
                "lockfileVersion": 1,
                "workspaces": {"": {"name": "web", "dependencies": dict.fromkeys(DEPS, "^1")}},
                "packages": {
                    "pub": ["pub@1.0.0", npm_reg, {}, "sha512-x"],
                    "corp": ["corp@1.0.0", f"{PRIVATE_URL}/", {}, "sha512-x"],
                    "bare": ["bare@1.0.0", "", {}, "sha512-x"],
                },
            }
        )
        pylock = (
            'lock-version = "1.0"\n\n'
            '[[packages]]\nname = "pub"\nversion = "1.0.0"\nindex = "https://pypi.org/simple"\n\n'
            f'[[packages]]\nname = "corp"\nversion = "1.0.0"\nindex = "{PRIVATE_URL}"\n\n'
            '[[packages]]\nname = "bare"\nversion = "1.0.0"\n'
        )
        package = json.dumps({"name": "web", "dependencies": dict.fromkeys(DEPS, "^1")})
        pyproject = (
            '[project]\nname = "api"\nversion = "0.1.0"\ndependencies = ["pub", "corp", "bare"]\n'
            f'\n[[tool.uv.index]]\nname = "acme"\nurl = "{PRIVATE_URL}"\n'
        )
        projects: dict[str, dict[str, str | bytes]] = {
            "npm-shrinkwrap.json": {
                "web/package.json": package,
                "web/npm-shrinkwrap.json": shrinkwrap,
                "web/pnpm-workspace.yaml": workspace,
            },
            "bun.lock": {
                "web/package.json": package,
                "web/bun.lock": bun,
                "web/pnpm-workspace.yaml": workspace,
            },
            "pylock.toml": {"api/pyproject.toml": pyproject, "api/pylock.toml": pylock},
        }
        for lock, files in projects.items():
            with self.subTest(lock=lock):
                _code, payload, fake, out = self.run_audit({CONFIG: "", **files})
                self.assertEqual(names(fake) & set(DEPS), {"pub"})
                self.assertEqual(set(rows(payload)), {"corp", "bare"})
                self.no_secret_shown(out)

    def test_AUDIT_PRIVATE_AC02_unreadable_setting_fails_closed(self) -> None:
        # AUDIT-PRIVATE-AC02: a setting file that cannot be parsed counts as private,
        # and the message says it could not be read.
        files: dict[str, str | bytes] = {
            CONFIG: "",
            "api/pyproject.toml": PDM_PYPROJECT + "[tool.pdm\n",
            "api/requirements.txt": "requests==2.31.0\n",
        }
        _code, payload, fake, _out = self.run_audit(files)
        self.assertNotIn("requests", names(fake))
        warning = self.one([w for w in payload["warnings"] if w["code"] == "registry_unrecorded"])
        self.assertTrue(warning["message"].endswith("; api/pyproject.toml could not be read"))
        self.assertIn("api/pyproject.toml", warning["files"])

    def test_AUDIT_PRIVATE_AC02_workspace_root_setting_counts(self) -> None:
        # AUDIT-PRIVATE-AC02: the setting is read in the lockfile's folder (a
        # workspace root) too.
        files: dict[str, str | bytes] = {
            CONFIG: "",
            "package.json": '{"name": "root", "private": true}\n',
            "pnpm-workspace.yaml": f"packages:\n  - 'web'\nregistry: {PRIVATE_URL}\n",
            "pnpm-lock.yaml": PNPM_V9_LOCK.replace("\n  .:\n", "\n  web:\n", 1),
            "web/package.json": PNPM_PACKAGE,
        }
        _code, payload, fake, _out = self.run_audit(files)
        self.assertNotIn("express", names(fake))
        warning = [w for w in payload["warnings"] if w["code"] == "registry_unrecorded"]
        self.assertTrue(warning)
        self.assertIn("pnpm-workspace.yaml", warning[0]["files"])

    def test_AUDIT_PRIVATE_AC02_no_setting_changes_nothing(self) -> None:
        # AUDIT-PRIVATE-AC02: no setting: the pins are sent as before, no warning.
        files: dict[str, str | bytes] = {CONFIG: "", "api/requirements.txt": "requests==2.31.0\n"}
        _code, payload, fake, _out = self.run_audit(files)
        self.assertIn("requests", names(fake))
        self.assertNotIn("registry_unrecorded", codes(payload))


# --- AUDIT-PRIVATE-AC03 ------------------------------------------------------

GO_ONLY: dict[str, str | bytes] = {CONFIG: "", "svc/go.mod": GO_MOD}


class GoEnvAC03(PrivateCase):
    """AUDIT-PRIVATE-AC03: `GOPRIVATE` from `go env`."""

    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("GOPRIVATE", None)

    def test_AUDIT_PRIVATE_AC03_go_env_value_withholds_modules(self) -> None:
        # AUDIT-PRIVATE-AC03: the `go env` value is matched like GOPRIVATE.
        _code, payload, fake, _out = self.run_audit(dict(GO_ONLY), ("github.com/acme/*", None))
        self.assertNotIn("github.com/acme/billing/v2", names(fake))
        self.assertIn("github.com/public/lib", names(fake))
        self.assertIn("github.com/acme/billing/v2", rows(payload))

    def test_AUDIT_PRIVATE_AC03_env_wins_and_no_go_app_no_run(self) -> None:
        # AUDIT-PRIVATE-AC03: a non-empty GOPRIVATE in the environment wins; with
        # no Go app, `go` is not run.
        calls: list[int] = []

        def counted() -> tuple[str, None]:
            calls.append(1)
            return "", None

        with mock.patch.dict(os.environ, {"GOPRIVATE": "github.com/acme/*"}):
            root = self.project(dict(GO_ONLY))
            with mock.patch.object(audit(), "go_env_private", counted, create=True):
                self.cli(root, "--json", fake=FakeOsv(hits={}, records={}))
        root = self.project({CONFIG: "", "api/requirements.txt": "requests==2.31.0\n"})
        with mock.patch.object(audit(), "go_env_private", counted, create=True):
            self.cli(root, "--json", fake=FakeOsv(hits={}, records={}))
        self.assertEqual(calls, [])

    def test_AUDIT_PRIVATE_AC03_empty_answer_changes_nothing(self) -> None:
        # AUDIT-PRIVATE-AC03: an empty answer sends every module, with no warning.
        _code, payload, fake, _out = self.run_audit(dict(GO_ONLY), ("", None))
        self.assertIn("github.com/acme/billing/v2", names(fake))
        self.assertNotIn("goprivate_unread", codes(payload))

    def test_AUDIT_PRIVATE_AC03_malformed_value_exits_1(self) -> None:
        # AUDIT-PRIVATE-AC03: a malformed pattern from `go env` exits 1 before any
        # OSV call, naming GOPRIVATE and go env.
        code, payload, fake, _out = self.run_audit(dict(GO_ONLY), ("github.com/[", None))
        self.assertEqual(code, 1)
        self.assertEqual(fake.calls, [])
        self.assertIn("GOPRIVATE", payload["error"])
        self.assertIn("go env", payload["error"])

    def test_AUDIT_PRIVATE_AC03_failed_run_sends_no_go_module(self) -> None:
        # AUDIT-PRIVATE-AC03: `go` found but failing: no Go module is sent, each is
        # listed, one `goprivate_unread` warning; npm still checked.
        files = dict(GO_ONLY)
        files["web/package.json"] = '{"name": "web", "dependencies": {"lodash": "4.17.20"}}\n'
        failed = (None, getattr(audit(), "GO_ENV_FAILED", None))
        _code, payload, fake, _out = self.run_audit(files, failed)
        self.assertEqual({e for e, _n, _v in sent(fake)} - {"Go"}, {"npm"})
        self.assertFalse(any(n.startswith("github.com/") for n in names(fake)))
        self.assertEqual(
            {"github.com/acme/billing/v2", "github.com/acme/deep", "github.com/public/lib"},
            {n for n, r in rows(payload).items() if r["ecosystem"] == "go"},
        )
        warning = self.one([w for w in payload["warnings"] if w["code"] == "goprivate_unread"])
        self.assertEqual(
            warning,
            {
                "code": "goprivate_unread",
                "app": None,
                "files": ["svc/go.mod"],
                "message": "GOPRIVATE could not be read from go env; no Go module was sent; "
                "set GOPRIVATE in the environment",
            },
        )

    def test_AUDIT_PRIVATE_AC03_go_not_found_uses_the_environment(self) -> None:
        # AUDIT-PRIVATE-AC03: `go` not on PATH: modules are sent (judged by the
        # environment only) and one warning says so.
        missing = (None, getattr(audit(), "GO_ENV_NOT_FOUND", None))
        _code, payload, fake, _out = self.run_audit(dict(GO_ONLY), missing)
        self.assertIn("github.com/acme/billing/v2", names(fake))
        warning = self.one([w for w in payload["warnings"] if w["code"] == "goprivate_unread"])
        self.assertEqual(
            warning["message"], "go not found; GOPRIVATE set with go env -w was not read"
        )
        self.assertIsNone(warning["app"])


class FakeProc:
    """A fake `subprocess.Popen` for `go env GOPRIVATE`."""

    def __init__(self, stdout: bytes, code: int = 0) -> None:
        self.stdout = io.BytesIO(stdout)
        self.returncode = code

    def wait(self, timeout: float | None = None) -> int:
        return self.returncode

    def poll(self) -> int:
        return self.returncode

    def kill(self) -> None:
        """Nothing to kill."""


class GoEnvRunnerAC03(unittest.TestCase):
    """AUDIT-PRIVATE-AC03: how `go env GOPRIVATE` runs."""

    def run_go_env(self, proc: Any) -> tuple[tuple[str | None, str | None], list[Any]]:
        """Runs `go_env_private` with a fake `go` on PATH and a fake Popen."""
        calls: list[Any] = []

        def popen(args: Any, **kwargs: Any) -> Any:
            calls.append((args, kwargs))
            if isinstance(proc, BaseException):
                raise proc
            return proc

        with (
            mock.patch.object(audit(), "find_program", lambda name: f"/bin/{name}"),
            mock.patch("subprocess.Popen", popen),
        ):
            runner: Any = getattr(audit(), "go_env_private", None)
            self.assertIsNotNone(runner, "audit has no go_env_private")
            return runner(), calls

    def test_AUDIT_PRIVATE_AC03_runs_go_env_safely(self) -> None:
        # AUDIT-PRIVATE-AC03: list arguments, system temp folder, GOTOOLCHAIN=local,
        # GOFLAGS= and GOENV kept, stdin closed, stderr discarded; CRLF trimmed.
        with mock.patch.dict(os.environ, {"GOENV": "/x/env", "GOFLAGS": "-mod=mod"}):
            result, calls = self.run_go_env(FakeProc(b"github.com/acme/*\r\n"))
        self.assertEqual(result, ("github.com/acme/*", None))
        [(args, kwargs)] = calls
        self.assertEqual(args, ["/bin/go", "env", "GOPRIVATE"])
        self.assertNotIn("shell", kwargs)
        self.assertEqual(Path(kwargs["cwd"]), Path(tempfile.gettempdir()))
        self.assertEqual(kwargs["env"]["GOTOOLCHAIN"], "local")
        self.assertEqual(kwargs["env"]["GOFLAGS"], "")
        self.assertEqual(kwargs["env"]["GOENV"], "/x/env")
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)

    def test_AUDIT_PRIVATE_AC03_failures_are_reported(self) -> None:
        # AUDIT-PRIVATE-AC03: non-zero exit, output over 64 KiB, not UTF-8 or an
        # OS error are failures; `go` not on PATH is "not found".
        failed = getattr(audit(), "GO_ENV_FAILED", None)
        for label, proc in (
            ("exit 1", FakeProc(b"", 1)),
            ("too large", FakeProc(b"x" * (64 * 1024 + 1))),
            ("not UTF-8", FakeProc(b"\xff\xfe")),
            ("OS error", OSError("boom")),
        ):
            with self.subTest(case=label):
                result, _calls = self.run_go_env(proc)
                self.assertEqual(result, (None, failed))
        with mock.patch.object(audit(), "find_program", lambda name: None):
            self.assertEqual(
                getattr(audit(), "go_env_private", lambda: None)(),
                (None, getattr(audit(), "GO_ENV_NOT_FOUND", None)),
            )

    def test_AUDIT_PRIVATE_AC03_time_limit_is_ten_seconds(self) -> None:
        # AUDIT-PRIVATE-AC03: the run has a 10-second limit and a 64 KiB cap.
        self.assertEqual(getattr(audit(), "GO_ENV_TIMEOUT", None), 10)
        self.assertEqual(getattr(audit(), "GO_ENV_MAX_BYTES", None), 64 * 1024)


# --- warning order (Constraints, AUDIT-SAFE-INSTALL) -------------------------


class WarningOrderAC02(PrivateCase):
    """AUDIT-PRIVATE-AC02, AC03: one warning order for `audit`."""

    def test_AUDIT_PRIVATE_AC02_registry_then_goprivate_then_graph(self) -> None:
        # AUDIT-PRIVATE-AC02: lockfile warnings, then `registry_unrecorded`, then
        # `goprivate_unread`, then `go_graph_unavailable`.
        files: dict[str, str | bytes] = {
            CONFIG: "",
            "api/requirements.txt": f"-i {PRIVATE_URL}\nrequests==2.31.0\n",
            "svc/go.mod": GO_MOD,
        }
        with mock.patch.object(audit(), "find_program", lambda name: None):
            _code, payload, _fake, _out = self.run_audit(
                files, (None, getattr(audit(), "GO_ENV_NOT_FOUND", None))
            )
        order = [
            c
            for c in codes(payload)
            if c
            in (
                "lock_direct_only",
                "registry_unrecorded",
                "goprivate_unread",
                "go_graph_unavailable",
            )
        ]
        self.assertEqual(
            order,
            ["lock_direct_only", "registry_unrecorded", "goprivate_unread", "go_graph_unavailable"],
        )


# --- AUDIT-PRIVATE-AC04 ------------------------------------------------------

REPO = Path(__file__).resolve().parents[3]


def doc(name: str) -> str:
    """One docs page, whitespace joined."""
    return " ".join((REPO / "docs" / name).read_text(encoding="utf-8").split())


class DocsAC04(Case):
    """AUDIT-PRIVATE-AC04: the docs say what is read and what is still sent."""

    def test_AUDIT_PRIVATE_AC04_cli_json_names_settings_and_warnings(self) -> None:
        # AUDIT-PRIVATE-AC04: cli-json.md names the key, the settings, go env and
        # both warnings.
        text = doc("cli-json.md")
        for needle in (
            "[audit] private_packages",
            "pnpm-workspace.yaml",
            "--extra-index-url",
            "[[tool.uv.index]]",
            "[[tool.pdm.source]]",
            "go env GOPRIVATE",
            "registry_unrecorded",
            "goprivate_unread",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_AUDIT_PRIVATE_AC04_security_limits_updated(self) -> None:
        # AUDIT-PRIVATE-AC04: the Limits no longer say these are always sent or
        # unread; they name what is still sent and the files never read.
        text = doc("security.md")
        limits = text.split("Limits:", 1)[1].split("## ", 1)[0]
        self.assertNotIn("Only the `GOPRIVATE` environment variable is read", limits)
        self.assertNotIn(
            "a `requirements.txt` do not record the registry, so their packages are sent", limits
        )
        self.assertIn("yarn berry", limits)
        self.assertIn("[audit] private_packages", limits)
        for name in (".npmrc", ".yarnrc.yml", "pip.conf"):
            self.assertIn(name, limits)

    def test_AUDIT_PRIVATE_AC04_guide_troubleshooting_install(self) -> None:
        # AUDIT-PRIVATE-AC04: guide row, troubleshooting advice, install network note.
        guide = doc("guide.md")
        self.assertRegex(guide, r"`\[audit\]` `private_packages`[^|]*\|[^|]*\|[^|]*@acme/\*")
        trouble = doc("troubleshooting.md")
        self.assertIn("registry_unrecorded", trouble)
        self.assertIn("download.pytorch.org", trouble)
        self.assertIn("private_packages", trouble)
        install = doc("install.md")
        self.assertIn("[audit] private_packages", install)
        self.assertIn("go env", install)
