"""Tests for MORE-LOCKFILES: `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml`.

Every test name carries the AC it covers. `specone stack detect` and
`specone audit` run in process with a fake OSV (`tests/osv_records.py`), so
no test touches the network; the tree walk is also called directly where it
names parents. Skill and doc checks match meaning on whitespace-joined text.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from specone import audit_checks
from specone.stack import locks
from tests.flow_support import with_linked_parts
from tests.osv_records import FakeOsv
from tests.speed import assert_same_cost
from tests.test_audit_inputs import record
from tests.test_audit_no_fix import norm, step
from tests.test_fix_deps_init import Case, sent
from tests.test_skill_wording import copies as skill_copies
from tests.test_stack import open_spy

REG = "https://registry.npmjs.org"
PRIVATE_NPM = "https://npm.acme.example"
REPO = Path(__file__).resolve().parents[3]
INDIRECT_ID = "GHSA-more-0000-aaaa"  # made up, like every record here


def tgz(name: str, version: str, host: str = REG) -> str:
    """A registry tarball URL in npm's shape."""
    return f"{host}/{name}/-/{name}-{version}.tgz"


NPM_DEPS = {"minimist": "1.2.0", "aliased": "npm:minimist@0.0.8", "corp": "^1.0.0"}
NPM_LOCK = json.dumps(
    {
        "name": "web",
        "lockfileVersion": 3,
        "packages": {
            "": {"name": "web", "dependencies": NPM_DEPS},
            "node_modules/minimist": {
                "version": "1.2.0",
                "resolved": tgz("minimist", "1.2.0"),
                "dependencies": {"wordwrap": "^0.0.2"},
            },
            "node_modules/wordwrap": {
                "version": "0.0.2",
                "resolved": tgz("wordwrap", "0.0.2"),
            },
            "node_modules/aliased": {
                "name": "minimist",
                "version": "0.0.8",
                "resolved": tgz("minimist", "0.0.8"),
            },
            "node_modules/corp": {
                "version": "1.0.0",
                "resolved": tgz("corp", "1.0.0", PRIVATE_NPM),
            },
        },
    }
)
NPM_PACKAGE = json.dumps({"name": "web", "dependencies": NPM_DEPS})


def lock_with(name: str, version: str) -> str:
    """A v3 npm lock with one direct package."""
    return json.dumps(
        {
            "lockfileVersion": 3,
            "packages": {
                "": {"dependencies": {name: "^" + version}},
                f"node_modules/{name}": {"version": version, "resolved": tgz(name, version)},
            },
        }
    )


def package(deps: dict[str, str], **extra: str) -> str:
    """A `package.json` with these dependencies."""
    return json.dumps({"name": "x", "dependencies": deps, **extra})


def indirect_fake() -> FakeOsv:
    """A fake OSV with one advisory for the indirect `wordwrap` 0.0.2."""
    return FakeOsv(
        hits={("npm", "wordwrap", "0.0.2"): [INDIRECT_ID]},
        records={INDIRECT_ID: record(INDIRECT_ID, "npm", "wordwrap", "0.0.3")},
    )


def warnings_of(payload: dict[str, Any], code: str) -> list[dict[str, Any]]:
    """The warnings with one code."""
    return [w for w in payload.get("warnings", []) if w.get("code") == code]


class LockCase(Case):
    """Helpers shared by the AC tests."""

    def dep(self, payload: dict[str, Any], app: str, name: str) -> dict[str, Any]:
        """One app's dependency in a `specone.stack/1` payload."""
        for item in payload["apps"]:
            if app in (item["name"], item["path"]):
                for dep in item["dependencies"]:
                    if dep["name"] == name:
                        return dict(dep)
        self.fail(f"{app}/{name} not found")

    def app(self, payload: dict[str, Any], name: str) -> dict[str, Any]:
        """One app of a `specone.stack/1` payload."""
        return dict(next(a for a in payload["apps"] if name in (a["name"], a["path"])))


# --- MORE-LOCKFILES-AC01: npm-shrinkwrap.json is read as package-lock.json ----


class ShrinkwrapAC01(LockCase):
    """MORE-LOCKFILES-AC01: `npm-shrinkwrap.json` is read as `package-lock.json`."""

    def run_named(self, lock_name: str) -> tuple[str, set[tuple[str, str, str]]]:
        """Audits the npm project with its lock under one name; output with the name replaced."""
        root = self.project({"package.json": NPM_PACKAGE, lock_name: NPM_LOCK})
        fake = indirect_fake()
        _code, data = self.audit_json(root, fake)
        self.assertEqual(warnings_of(data, "lock_unsupported"), [])
        data.pop("generated_at", None)
        text = json.dumps(data, sort_keys=True).replace(lock_name, "LOCK")
        return text.replace(root.name, "ROOT"), sent(fake)

    def test_MORE_LOCKFILES_AC01_same_output_as_package_lock(self) -> None:
        # Also PRIVATE-REGISTRY-AC01: a private npm-shrinkwrap.json entry is not sent.
        shrink, shrink_sent = self.run_named("npm-shrinkwrap.json")
        plain, plain_sent = self.run_named("package-lock.json")
        self.assertEqual(shrink, plain)
        self.assertEqual(shrink_sent, plain_sent)
        self.assertEqual(
            shrink_sent,
            {
                ("npm", "minimist", "1.2.0"),
                ("npm", "minimist", "0.0.8"),
                ("npm", "wordwrap", "0.0.2"),
            },
        )
        self.assertIn('"via": ["minimist"]', shrink)
        self.assertIn('"reason": "private registry"', shrink)

    def test_MORE_LOCKFILES_AC01_shrinkwrap_wins_in_one_folder_nearest_folder_first(self) -> None:
        root = self.project(
            {
                "app/package.json": package({"lodash": "^4.17.0"}),
                "app/npm-shrinkwrap.json": lock_with("lodash", "4.17.20"),
                "app/package-lock.json": "{not json",
                "npm-shrinkwrap.json": lock_with("lodash", "4.17.1"),
                "sub/package.json": package({"lodash": "^4.17.0"}),
                "sub/package-lock.json": lock_with("lodash", "4.17.21"),
            }
        )
        payload = self.stack_json(root)
        dep = self.dep(payload, "app", "lodash")
        self.assertEqual(
            (dep["resolved"], dep["resolved_from"]), ("4.17.20", "npm-shrinkwrap.json")
        )
        self.assertNotIn("package-lock.json", json.dumps(self.app(payload, "app")))
        self.assertNotIn("app/package-lock.json", json.dumps(payload["warnings"]))
        sub = self.dep(payload, "sub", "lodash")
        self.assertEqual((sub["resolved"], sub["resolved_from"]), ("4.17.21", "package-lock.json"))

    def test_MORE_LOCKFILES_AC01_v1_direct_only_and_package_manager(self) -> None:
        v1 = json.dumps({"lockfileVersion": 1, "dependencies": {"lodash": {"version": "4.17.20"}}})
        root = self.project(
            {
                "one/package.json": package({"lodash": "^4.17.0"}),
                "one/npm-shrinkwrap.json": v1,
                "two/package.json": package({"lodash": "^4.17.0"}, packageManager="npm@10.2.0"),
                "two/npm-shrinkwrap.json": lock_with("lodash", "4.17.21"),
            }
        )
        payload = self.stack_json(root)
        two = self.app(payload, "two")
        self.assertEqual(two["package_manager"]["name"], "npm")
        self.assertEqual(self.dep(payload, "two", "lodash")["resolved_from"], "npm-shrinkwrap.json")
        self.assertEqual(self.app(payload, "one")["package_manager"]["name"], "npm")
        _code, data = self.audit_json(root, FakeOsv(hits={}, records={}))
        direct_only = [w["message"] for w in warnings_of(data, "lock_direct_only")]
        self.assertEqual(
            direct_only,
            [
                "one/npm-shrinkwrap.json: npm lockfile has no v2 packages tree; "
                "checked direct dependencies only"
            ],
        )


# --- MORE-LOCKFILES-AC02: bun.lock gives direct versions, the tree and the manager


def bun_entry(spec: str, registry: str = "", info: dict[str, Any] | None = None) -> list[Any]:
    """A `bun.lock` registry entry: `[spec, registry, info, integrity]`."""
    return [spec, registry, info or {}, "sha512-x"]


WEB_DEPS = {
    "lodash": "^4.17.0",
    "express": "^4.18.0",
    "aliased": "npm:minimist@0.0.8",
    "local": "file:../local",
    "gh": "github:x/y",
    "shared": "workspace:*",
    "linked": "link:foo",
    "corp": "^1.0.0",
    "plain": "^2.0.0",
}
BUN_PACKAGES: dict[str, Any] = {
    "lodash": bun_entry("lodash@4.17.21"),
    "web/lodash": bun_entry("lodash@4.17.20"),
    "express": bun_entry(
        "express@4.18.0",
        info={
            "dependencies": {"body-parser": "1.0.0", "@x/y": "^1.0.0"},
            "optionalDependencies": {"opt": "^1.0.0"},
            "peerDependencies": {"peer": "^1.0.0"},
        },
    ),
    "express/body-parser": bun_entry("body-parser@1.0.0", info={"dependencies": {"qs": "^6"}}),
    "body-parser": bun_entry("body-parser@9.9.9"),
    "qs": bun_entry("qs@6.0.0"),
    "@x/y": bun_entry("@x/y@1.0.0", info={"dependencies": {"z": "^1"}}),
    "@x/y/z": bun_entry("z@1.0.0"),
    "z": bun_entry("z@9.0.0"),
    "opt": bun_entry("opt@1.0.0"),
    "peer": bun_entry("peer@1.0.0"),
    "aliased": bun_entry("minimist@0.0.8"),
    "local": ["local@file:../local", {}],
    "gh": ["gh@github:x/y#abc", {}, "x-y-abc"],
    "shared": ["shared@workspace:packages/shared"],
    "linked": ["linked@link:foo"],
    "corp": bun_entry("corp@1.0.0", f"{PRIVATE_NPM}/", {"dependencies": {"hidden": "^1"}}),
    "hidden": bun_entry("hidden@1.0.0"),
    "plain": bun_entry("plain@2.0.0"),
    "web": ["web@workspace:packages/web"],
}


def trailing_commas(text: str) -> str:
    """Writes JSON as Bun does, with a comma after each last item and a comment."""
    text = re.sub(r"(\n\s*)([}\]])", r",\1\2", text)
    return "// written by bun\n" + text


def bun_lock(packages: dict[str, Any] | None = None, version: object = 1) -> str:
    """A root `bun.lock` with workspaces `""` and `packages/web`."""
    data = {
        "lockfileVersion": version,
        "workspaces": {
            "": {"name": "mono", "dependencies": {"lodash": "^4.17.0"}},
            "packages/web": {"name": "web", "dependencies": WEB_DEPS},
        },
        "packages": BUN_PACKAGES if packages is None else packages,
    }
    return trailing_commas(json.dumps(data, indent=2)) + "\n"


def bun_project(**extra: str) -> dict[str, str]:
    """A Bun monorepo: root app `mono` and the app `packages/web`."""
    return {
        "package.json": json.dumps({"name": "mono", "dependencies": {"lodash": "^4.17.0"}}),
        "packages/web/package.json": json.dumps({"name": "web", "dependencies": WEB_DEPS}),
        "bun.lock": bun_lock(),
        **extra,
    }


class BunLockAC02(LockCase):
    """MORE-LOCKFILES-AC02: `bun.lock` gives direct versions, the tree and the manager."""

    def test_MORE_LOCKFILES_AC02_manager_and_workspace_versions(self) -> None:
        payload = self.stack_json(self.project(bun_project()))
        self.assertEqual(self.app(payload, "web")["package_manager"]["name"], "bun")
        lodash = self.dep(payload, "web", "lodash")
        self.assertEqual(
            (lodash["resolved"], lodash["resolved_from"]), ("4.17.20", "../../bun.lock")
        )
        self.assertEqual(self.dep(payload, "web", "express")["resolved"], "4.18.0")
        self.assertEqual(self.dep(payload, ".", "lodash")["resolved"], "4.17.21")
        manager = self.stack_json(
            self.project(
                {
                    "package.json": package({"plain": "^2.0.0"}, packageManager="bun@1.2.3"),
                    "bun.lock": bun_lock(),
                }
            )
        )["apps"][0]["package_manager"]
        self.assertEqual((manager["name"], manager["version"]), ("bun", "1.2.3"))

    def test_MORE_LOCKFILES_AC02_tree_walk_lists_with_parents(self) -> None:
        text = bun_lock()
        private = locks.private_entries("bun.lock", text, locks.PUBLIC_HOSTS, "packages/web")
        tree = locks.transitive_packages(
            "bun.lock", text, "packages/web", set(WEB_DEPS), private=private.walk
        )
        self.assertEqual(
            tree,
            {
                ("body-parser", "1.0.0"): {"express"},
                ("qs", "6.0.0"): {"express"},
                ("@x/y", "1.0.0"): {"express"},
                ("z", "1.0.0"): {"express"},
                ("opt", "1.0.0"): {"express"},
                ("peer", "1.0.0"): {"express"},
            },
        )

    def test_MORE_LOCKFILES_AC02_non_registry_entries_never_queried(self) -> None:
        root = self.project(bun_project())
        payload = self.stack_json(root)
        for name in ("local", "gh", "shared", "linked"):
            with self.subTest(name=name):
                dep = self.dep(payload, "web", name)
                self.assertEqual((dep["resolved"], dep["resolved_from"]), (None, "../../bun.lock"))
        fake = FakeOsv(hits={}, records={})
        _code, data = self.audit_json(root, fake)
        names = {name for _eco, name, _version in sent(fake)}
        self.assertFalse(names & {"local", "gh", "shared", "linked", "web"})
        reasons = {r["name"]: r["reason"] for r in data["not_checkable"] if r["app"] == "web"}
        self.assertEqual(reasons.get("gh"), "not a registry entry")

    def test_MORE_LOCKFILES_AC02_alias_queried_by_real_name(self) -> None:
        fake = FakeOsv(hits={}, records={})
        self.audit_json(self.project(bun_project()), fake)
        self.assertIn(("npm", "minimist", "0.0.8"), sent(fake))
        self.assertNotIn("aliased", json.dumps(fake.calls))

    def test_MORE_LOCKFILES_AC02_registry_field_and_unrecorded_source(self) -> None:
        # Also PRIVATE-REGISTRY-AC01: a bun.lock entry from a private registry is not sent.
        config = '[audit]\nprivate_packages = ["plain"]\n'
        fake = FakeOsv(hits={}, records={})
        _code, data = self.audit_json(
            self.project(bun_project(**{".specone/config.toml": config})), fake
        )
        names = {name for _eco, name, _version in sent(fake)}
        self.assertFalse(names & {"corp", "hidden", "plain"})
        self.assertIn("express", names)
        reasons = {r["name"]: r["reason"] for r in data["not_checkable"] if r["app"] == "web"}
        self.assertEqual(reasons.get("corp"), "private registry")

    def test_MORE_LOCKFILES_AC02_bun_lockb_never_opened(self) -> None:
        root = self.project(bun_project())
        (root / "bun.lockb").write_bytes(b"\xff\xfe\x00bun\x80binary")
        # SECURITY-CHECKS-AC02 (amend): the secret value scan reads every listed
        # file; with no scan budget left, only the lockfile code could open it.
        with open_spy() as opened, mock.patch.object(audit_checks, "SCAN_CAP", 0):
            _code, data = self.audit_json(root, FakeOsv(hits={}, records={}))
        self.assertEqual([p for p in opened if p.endswith("bun.lockb")], [])
        web = [w for w in warnings_of(data, "lock_unsupported") if w["app"] == "web"]
        self.assertEqual(
            [w["message"] for w in web],
            ["bun.lockb: this lockfile is not read; versions come from bun.lock and may differ"],
        )

    def test_MORE_LOCKFILES_AC02_bun_lock_parsed_once_per_text(self) -> None:
        text = bun_lock() + "\n"  # a text no other test parsed
        with mock.patch("json.loads", wraps=json.loads) as loads:
            locks.read_bun_lock(text, "packages/web", ["lodash"])
            locks.bun_aliases(text, "packages/web")
            private = locks.private_entries("bun.lock", text, locks.PUBLIC_HOSTS, "packages/web")
            locks.transitive_packages(
                "bun.lock", text, "packages/web", set(WEB_DEPS), private=private.walk
            )
        self.assertEqual(loads.call_count, 1)


# --- MORE-LOCKFILES-AC03: pylock.toml gives direct versions and every package --

PYLOCK = """lock-version = "1.0"
created-by = "uv"

[[packages]]
name = "Requests"
version = "2.19.0"
index = "https://pypi.org/simple"

[[packages]]
name = "requests"
version = "2.31.0"
index = "https://pypi.org/simple"

[[packages]]
name = "urllib3"
version = "1.24.0"
marker = "python_version < '3.8'"
sdist = { url = "https://files.pythonhosted.org/p/urllib3-1.24.0.tar.gz" }

[[packages]]
name = "urllib3"
version = "1.26.0"
marker = "python_version >= '3.8'"
wheels = [{ url = "https://files.pythonhosted.org/p/urllib3-1.26.0-py3-none-any.whl" }]

[[packages]]
name = "mylib"
version = "0.1.0"
vcs = { type = "git", url = "https://github.com/x/mylib", commit-id = "abc" }

[[packages]]
name = "localpkg"
directory = { path = "../localpkg" }

[[packages]]
name = "tarball"
version = "1.0.0"
archive = { url = "https://example.com/tarball-1.0.0.tar.gz" }

[[packages]]
name = "corp"
version = "2.0.0"
index = "https://pypi.acme.example/simple"

[[packages]]
name = "nourl"
version = "3.0.0"
"""
PYPROJECT = """[project]
name = "api"
version = "0.1.0"
dependencies = ["requests>=2", "mylib", "localpkg", "corp"]
"""
UV_INDEX = '\n[[tool.uv.index]]\nname = "acme"\nurl = "https://pypi.acme.example/simple"\n'


class PylockAC03(LockCase):
    """MORE-LOCKFILES-AC03: `pylock.toml` gives direct versions and every locked package."""

    def test_MORE_LOCKFILES_AC03_direct_versions_and_every_package(self) -> None:
        root = self.project({"api/pyproject.toml": PYPROJECT, "api/pylock.toml": PYLOCK})
        payload = self.stack_json(root)
        requests = self.dep(payload, "api", "requests")
        self.assertEqual(
            (requests["resolved"], requests["resolved_from"]), ("2.19.0", "pylock.toml")
        )
        fake = FakeOsv(hits={}, records={})
        self.audit_json(root, fake)
        self.assertEqual(
            sent(fake),
            {
                ("PyPI", "requests", "2.19.0"),
                ("PyPI", "urllib3", "1.24.0"),
                ("PyPI", "urllib3", "1.26.0"),
                ("PyPI", "nourl", "3.0.0"),
            },
        )
        tree = locks.transitive_packages("pylock.toml", PYLOCK, "", {"requests"})
        self.assertEqual((tree or {}).get(("urllib3", "1.24.0")), set())

    def test_MORE_LOCKFILES_AC03_non_registry_entries_marked(self) -> None:
        root = self.project({"api/pyproject.toml": PYPROJECT, "api/pylock.toml": PYLOCK})
        payload = self.stack_json(root)
        for name in ("mylib", "localpkg"):
            with self.subTest(name=name):
                dep = self.dep(payload, "api", name)
                self.assertEqual((dep["resolved"], dep["resolved_from"]), (None, "pylock.toml"))
        fake = FakeOsv(hits={}, records={})
        _code, data = self.audit_json(root, fake)
        names = {name for _eco, name, _version in sent(fake)}
        self.assertFalse(names & {"mylib", "localpkg", "tarball"})
        reasons = {r["name"]: r["reason"] for r in data["not_checkable"]}
        self.assertEqual(reasons.get("mylib"), "not a registry entry")

    def test_MORE_LOCKFILES_AC03_local_file_path_is_not_a_registry_entry(self) -> None:
        # MORE-LOCKFILES-AC03: an entry whose sdist or wheel is a local `path`, with
        # no `index`, is not a registry entry and is never sent.
        local = (
            '\n[[packages]]\nname = "acme-core"\nversion = "1.0.0"\n'
            'sdist = { path = "dist/acme_core-1.0.0.tar.gz" }\n'
            '\n[[packages]]\nname = "acme-wheel"\nversion = "2.0.0"\n'
            'wheels = [{ path = "dist/acme_wheel-2.0.0-py3-none-any.whl" }]\n'
        )
        pyproject = PYPROJECT.replace('"corp"]', '"corp", "acme-core"]')
        root = self.project({"api/pyproject.toml": pyproject, "api/pylock.toml": PYLOCK + local})
        dep = self.dep(self.stack_json(root), "api", "acme-core")
        self.assertEqual((dep["resolved"], dep["resolved_from"]), (None, "pylock.toml"))
        fake = FakeOsv(hits={}, records={})
        self.audit_json(root, fake)
        names = {name for _eco, name, _version in sent(fake)}
        self.assertFalse(names & {"acme-core", "acme-wheel"})

    def test_MORE_LOCKFILES_AC03_recorded_source_and_private_index(self) -> None:
        # Also PRIVATE-REGISTRY-AC02: a pylock.toml entry from a private index is not sent.
        root = self.project({"api/pyproject.toml": PYPROJECT + UV_INDEX, "api/pylock.toml": PYLOCK})
        fake = FakeOsv(hits={}, records={})
        _code, data = self.audit_json(root, fake)
        self.assertEqual(
            sent(fake),
            {
                ("PyPI", "requests", "2.19.0"),
                ("PyPI", "urllib3", "1.24.0"),
                ("PyPI", "urllib3", "1.26.0"),
            },
        )
        reasons = {r["name"]: r["reason"] for r in data["not_checkable"]}
        self.assertEqual(reasons.get("corp"), "private registry")
        self.assertEqual(len(warnings_of(data, "registry_unrecorded")), 1)

    def test_PRIVATE_REGISTRY_AC02_pylock_private_file_urls_not_sent(self) -> None:
        # PRIVATE-REGISTRY-AC02 (review F25): an entry with no index whose sdist or
        # wheels URLs are on a private host is not sent either.
        lock = (
            'lock-version = "1.0"\n\n[[packages]]\nname = "requests"\nversion = "2.19.0"\n'
            'index = "https://pypi.org/simple"\n\n[[packages]]\nname = "corpsd"\n'
            'version = "1.0.0"\n'
            'sdist = { url = "https://pypi.acme.example/p/corpsd-1.0.0.tar.gz" }\n'
            '\n[[packages]]\nname = "corpwh"\nversion = "1.1.0"\n'
            'wheels = [{ url = "https://pypi.acme.example/p/corpwh-1.1.0-py3-none-any.whl" }]\n'
        )
        pyproject = PYPROJECT.replace('"mylib", "localpkg", "corp"', '"corpsd", "corpwh"')
        root = self.project({"api/pyproject.toml": pyproject + UV_INDEX, "api/pylock.toml": lock})
        fake = FakeOsv(hits={}, records={})
        _code, data = self.audit_json(root, fake)
        self.assertEqual(sent(fake), {("PyPI", "requests", "2.19.0")})
        reasons = {r["name"]: r["reason"] for r in data["not_checkable"]}
        self.assertEqual(reasons.get("corpsd"), "private registry")
        self.assertEqual(reasons.get("corpwh"), "private registry")

    def test_MORE_LOCKFILES_AC03_tool_lock_wins_and_named_variants_unread(self) -> None:
        uv = (
            'version = 1\n\n[[package]]\nname = "requests"\nversion = "2.20.0"\n'
            'source = { registry = "https://pypi.org/simple" }\n'
        )
        root = self.project(
            {
                "api/pyproject.toml": PYPROJECT,
                "api/uv.lock": uv,
                "api/pylock.toml": "[[[ broken",
                "api/pylock.dev.toml": "",
            }
        )
        # SECURITY-CHECKS-AC02 (amend): as above, the value scan is left out here.
        with open_spy() as opened, mock.patch.object(audit_checks, "SCAN_CAP", 0):
            _code, data = self.audit_json(root, FakeOsv(hits={}, records={}))
        self.assertEqual([p for p in opened if re.search(r"pylock(\.dev)?\.toml$", p)], [])
        self.assertEqual(
            [w["files"] for w in warnings_of(data, "lock_unsupported")], [["api/pylock.dev.toml"]]
        )
        self.assertNotIn("api/pylock.toml", json.dumps(data["warnings"]))


# --- MORE-LOCKFILES-AC04: a broken or newer lockfile fails as today -----------

BROKEN = {
    "bunjson/bun.lock": '{"lockfileVersion": 1, "packages": {,,}',
    "bunpkgs/bun.lock": '{"lockfileVersion": 1, "workspaces": {}, "packages": []}',
    "bunws/bun.lock": '{"lockfileVersion": 1, "workspaces": "x", "packages": {}}',
    "bunver/bun.lock": '{"lockfileVersion": 2, "workspaces": {}, "packages": {}}',
    "bunempty/bun.lock": "",
    "shrinkempty/npm-shrinkwrap.json": "",
}
BROKEN_PY = {
    "pytoml/pylock.toml": "[[[ broken",
    "pynover/pylock.toml": '[[packages]]\nname = "requests"\nversion = "2.19.0"\n',
    "pymajor/pylock.toml": 'lock-version = "2.0"\n',
    "pyempty/pylock.toml": "",
}


class BrokenAC04(LockCase):
    """MORE-LOCKFILES-AC04: a broken or newer lockfile fails as today."""

    def test_MORE_LOCKFILES_AC04_unreadable_files_warn_and_fall_back(self) -> None:
        files: dict[str, str] = {}
        for rel, text in BROKEN.items():
            folder = rel.split("/")[0]
            files[rel] = text
            files[f"{folder}/package.json"] = package({"lodash": "4.17.20"})
        for rel, text in BROKEN_PY.items():
            folder = rel.split("/")[0]
            files[rel] = text
            files[f"{folder}/requirements.txt"] = "requests==2.19.0\n"
        payload = self.stack_json(self.project(files))
        invalid = {tuple(w["files"]) for w in warnings_of(payload, "manifest_invalid")}
        for rel in [*BROKEN, *BROKEN_PY]:
            folder = rel.split("/")[0]
            with self.subTest(file=rel):
                self.assertIn((rel,), invalid)
                name = "lodash" if rel in BROKEN else "requests"
                dep = self.dep(payload, folder, name)
                self.assertNotEqual(dep["resolved_from"], rel.split("/")[1])
                self.assertIsNotNone(dep["resolved"])

    def test_MORE_LOCKFILES_AC04_tree_failure_and_edge_limit(self) -> None:
        root = self.project(bun_project())
        fake = FakeOsv(hits={}, records={})
        with mock.patch.object(locks, "LOCK_TREE_MAX_EDGES", 1):
            _code, data = self.audit_json(root, fake)
        tree = [w for w in warnings_of(data, "lock_tree_unreadable") if w["app"] == "web"]
        self.assertEqual([w["files"] for w in tree], [["bun.lock"]])
        self.assertIn(("npm", "express", "4.18.0"), sent(fake))
        self.assertNotIn(("npm", "qs", "6.0.0"), sent(fake))

    def test_MORE_LOCKFILES_AC04_hostile_bun_lock_fails_fast(self) -> None:
        # An unterminated string or comment is unreadable, in linear time.
        opener = "/" + "*"  # a comment start, never closed

        def read(texts: list[str]) -> None:
            for text in texts:
                with self.assertRaises(ValueError):
                    locks.read_bun_lock(text, "", ["lodash"])

        # The same amount of text, in 32 short files or one long file: linear code
        # gives about 1, quadratic about 32. Sizes n and 4 * n gave linear code up
        # to 14 (not 4) on the macOS and Windows runners, too close to 16.
        for unit in ('"\\', opener + "q"):
            with self.subTest(start=unit):
                assert_same_cost(self, read, [unit * 500] * 32, [unit * 16_000])

    def test_MORE_LOCKFILES_AC04_crlf_and_minor_lock_version(self) -> None:
        def detect(crlf: bool) -> dict[str, Any]:
            files = {
                **bun_project(),
                "api/pyproject.toml": PYPROJECT,
                "api/pylock.toml": PYLOCK.replace('"1.0"', '"1.1"'),
            }
            if crlf:
                files = {k: v.replace("\n", "\r\n") for k, v in files.items()}
            payload = self.stack_json(self.project(files))
            return {a["path"]: a["dependencies"] for a in payload["apps"]}

        lf, crlf = detect(False), detect(True)
        self.assertEqual(lf, crlf)
        found = {d["name"]: d["resolved"] for d in lf["api"]}
        self.assertEqual(found["requests"], "2.19.0")


# --- MORE-LOCKFILES-AC05: skill and docs name what is read --------------------


def skill_texts() -> dict[str, str]:
    """Both copies of the security skill, whitespace joined."""
    return {k: norm(with_linked_parts(Path(p))) for k, p in skill_copies("security").items()}


def doc(name: str) -> str:
    """One doc, whitespace joined."""
    return norm((REPO / "docs" / name).read_text(encoding="utf-8"))


class WordingAC05(unittest.TestCase):
    """MORE-LOCKFILES-AC05: skill and docs name what is read."""

    READ = (r"`npm-shrinkwrap\.json`", r"`bun\.lock`", r"`pylock\.toml`")
    UNREAD = r"only `bun\.lockb` and `pylock\.<name>\.toml` are not read"

    def test_MORE_LOCKFILES_AC05_skill_and_docs_name_read_and_unread(self) -> None:
        texts = {f"skill {k}": step(v, 4) for k, v in skill_texts().items()}
        texts |= {"cli-json": doc("cli-json.md"), "security": doc("security.md")}
        for label, text in texts.items():
            for pattern in (*self.READ, self.UNREAD):
                with self.subTest(text=label, pattern=pattern):
                    self.assertRegex(text, re.compile(pattern, re.I))
        for label, text in skill_texts().items():
            with self.subTest(copy=label):
                self.assertRegex(step(text, 4), r"every `lock_unsupported` and `lock_direct_only`")

    def test_MORE_LOCKFILES_AC05_security_doc_names_private_sources(self) -> None:
        text = doc("security.md")
        for pattern in (
            r"registry field of each `bun\.lock` entry|`bun\.lock`[^.]*registry",
            r"`pylock\.toml`[^.]*`index`[^.]*file URLs",
            r"`bunfig\.toml`",
        ):
            with self.subTest(pattern=pattern):
                self.assertRegex(text, re.compile(pattern, re.I))
        self.assertRegex(text, re.compile(r"never reads [^;]{0,80}`bunfig\.toml`", re.I))


if __name__ == "__main__":
    unittest.main()
