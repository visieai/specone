"""Tests for AUDIT-SAFE-INSTALL: unread-lockfile warnings and script-free Node installs.

Every test name carries the AC it covers. AC01 and AC02 run `specone audit
--json` on temporary projects with a fake OSV (no network). AC03 and AC04
read both copies of the security skill (and of the fix skill) with line
endings and wrapping normalized and match the meaning of each rule, case
ignored, never the layout.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import with_linked_parts
from tests.schema_check import check, load_schema
from tests.test_audit import (
    PNPM_V6_LOCK,
    AuditTestCase,
    FakeGo,
    fake_for,
    go_tool,
    temp_dir,
    write,
)
from tests.test_audit_no_fix import norm, step
from tests.test_skill_wording import copies as skill_copies
from tests.test_stack import open_spy

LODASH = ("npm", "lodash", "4.17.20")
REQUESTS = ("PyPI", "requests", "2.19.0")
EXACT_PKG = '{"name": "x", "dependencies": {"lodash": "4.17.20"}}\n'
RANGE_PKG = '{"name": "x", "dependencies": {"lodash": "^4.17.20"}}\n'
NPM_V3 = json.dumps(
    {
        "name": "x",
        "lockfileVersion": 3,
        "packages": {
            "": {"name": "x", "dependencies": {"lodash": "^4.17.20"}},
            "node_modules/lodash": {
                "version": "4.17.20",
                "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.17.20.tgz",
            },
        },
    }
)
PNPM_V5 = """lockfileVersion: 5.4

specifiers:
  lodash: ^4.17.20

dependencies:
  lodash: 4.17.20

packages:

  /lodash/4.17.20:
    resolution: {integrity: sha512-AAAA}
    dev: false
"""
NODE_PACKAGE_JSON = (
    '{"name": "web", "dependencies": {"express": "^4.18.0", '
    '"cookie-parser": "^1.4.0", "shared": "workspace:*"}}\n'
)
LOCK_CODES = ("lock_tree_unreadable", "lock_unsupported", "lock_direct_only")


def npm_lock(version: object = 3, *, packages: bool = True, v1: bool = False) -> str:
    """Builds an npm lock that names lodash 4.17.20 in the chosen shape."""
    data: dict[str, Any] = {"name": "x"}
    if version is not None:
        data["lockfileVersion"] = version
    if packages:
        data["packages"] = json.loads(NPM_V3)["packages"]
    if v1:
        data["dependencies"] = {"lodash": {"version": "4.17.20"}}
    return json.dumps(data)


def named(files: dict[str, str]) -> dict[str, str]:
    """Names each Node app after its folder (the app name comes from `package.json`)."""
    out = dict(files)
    for rel, text in files.items():
        if rel.endswith("/package.json"):
            data = json.loads(text)
            data["name"] = rel.rsplit("/", 2)[-2]
            out[rel] = json.dumps(data) + "\n"
    return out


def by_code(payload: dict[str, Any], code: str) -> list[dict[str, Any]]:
    """The warnings with one code."""
    return [w for w in payload["warnings"] if w.get("code") == code]


def of_app(payload: dict[str, Any], code: str, app: str) -> list[dict[str, Any]]:
    """The warnings with one code for one app."""
    return [w for w in by_code(payload, code) if w.get("app") == app]


class AuditCase(AuditTestCase):
    """Runs `specone audit --json` on a written project."""

    def run_audit(self, files: dict[str, str], keys: Any = (LODASH, REQUESTS)) -> dict[str, Any]:
        """Writes the files, runs the audit with a fake OSV and returns the payload."""
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, named(files)), "--json", fake=fake_for(set(keys)))
        self.assertEqual(code, 0, err)
        payload: dict[str, Any] = json.loads(out)
        self.assertEqual(check(payload, load_schema("audit-1")), [])
        return payload


class UnreadLockfilesAC01(AuditCase):
    """AUDIT-SAFE-INSTALL-AC01: unread lockfiles are named in `warnings`."""

    FILES: dict[str, str] = {  # noqa: RUF012
        "bunl/package.json": EXACT_PKG,
        "bunl/bun.lock": '{\r\n  "lockfileVersion": 0,\r\n',
        "bunb/package.json": EXACT_PKG,
        "bunb/bun.lockb": "\x00\x01binary\x02",
        "shrink/package.json": EXACT_PKG,
        "shrink/npm-shrinkwrap.json": "{not json",
        "both/package.json": RANGE_PKG,
        "both/npm-shrinkwrap.json": "",
        "both/package-lock.json": NPM_V3,
        "pya/requirements.txt": "requests==2.19.0\n",
        "pya/pylock.toml": "lock-version = '1.0'\n",
        "pyb/requirements.txt": "requests==2.19.0\n",
        "pyb/pylock.dev.toml": "[[[ malformed",
        "nodeps/package.json": '{"name": "nodeps"}\n',
        "nodeps/bun.lock": "",
        "gosvc/go.mod": "module example.com/gosvc\n\ngo 1.22\n",
        "gosvc/main.go": "package main\n",
        "gosvc/bun.lock": "",
        "gosvc/pylock.toml": "",
    }
    EXPECTED: dict[str, tuple[str, str]] = {  # noqa: RUF012
        "bunl": (
            "bunl/bun.lock",
            "bunl/bun.lock: this lockfile is not read; only exact versions in "
            "bunl/package.json are checked",
        ),
        "bunb": (
            "bunb/bun.lockb",
            "bunb/bun.lockb: this lockfile is not read; only exact versions in "
            "bunb/package.json are checked",
        ),
        "shrink": (
            "shrink/npm-shrinkwrap.json",
            "shrink/npm-shrinkwrap.json: this lockfile is not read; only exact versions in "
            "shrink/package.json are checked",
        ),
        "both": (
            "both/npm-shrinkwrap.json",
            "both/npm-shrinkwrap.json: this lockfile is not read; versions come from "
            "both/package-lock.json and may differ",
        ),
        "pya": (
            "pya/pylock.toml",
            "pya/pylock.toml: this lockfile is not read; only exact versions in "
            "pya/requirements.txt are checked",
        ),
        "pyb": (
            "pyb/pylock.dev.toml",
            "pyb/pylock.dev.toml: this lockfile is not read; only exact versions in "
            "pyb/requirements.txt are checked",
        ),
    }

    def test_AUDIT_SAFE_INSTALL_AC01_one_warning_per_app_and_file(self) -> None:
        # AUDIT-SAFE-INSTALL-AC01: one `lock_unsupported` per app and unread
        # file, `files` the one root-relative file, the message by whether a
        # supported lockfile is used too.
        payload = self.run_audit(self.FILES)
        found = by_code(payload, "lock_unsupported")
        got = {w["app"]: (w["files"], w["message"]) for w in found}
        self.assertEqual(len(found), len(self.EXPECTED), found)
        for app, (file, message) in self.EXPECTED.items():
            with self.subTest(app=app):
                self.assertEqual(got.get(app), ([file], message))

    def test_AUDIT_SAFE_INSTALL_AC01_no_deps_and_go_apps_never_warn(self) -> None:
        # AUDIT-SAFE-INSTALL-AC01: an app with no npm or Python dependencies
        # and a Go app get no `lock_unsupported`.
        payload = self.run_audit(self.FILES)
        for app in ("nodeps", "gosvc"):
            with self.subTest(app=app):
                self.assertEqual(of_app(payload, "lock_unsupported", app), [])
                self.assertEqual(of_app(payload, "lock_direct_only", app), [])

    def test_AUDIT_SAFE_INSTALL_AC01_unread_files_never_opened(self) -> None:
        # AUDIT-SAFE-INSTALL-AC01: the file is matched by name only, never
        # opened, so empty, binary, malformed or CRLF files give no error.
        with temp_dir() as tmp:
            root = write(tmp, named(self.FILES))
            (root / "bunb/bun.lockb").write_bytes(b"\xff\xfe\x00bun\x80binary")
            with open_spy() as opened:
                code, out, err = self.cli(root, "--json", fake=fake_for({LODASH, REQUESTS}))
        self.assertEqual(code, 0, err)
        unread = re.compile(r"(bun\.lockb?|npm-shrinkwrap\.json|pylock(\.[^./]+)?\.toml)$")
        self.assertEqual([p for p in opened if unread.search(p)], [])
        self.assertEqual(json.loads(out)["errors"], [])

    def test_AUDIT_SAFE_INSTALL_AC01_results_otherwise_unchanged(self) -> None:
        # AUDIT-SAFE-INSTALL-AC01: checked, not_checkable, advisories,
        # packages and the exit code stay as without the unread files.
        unread = re.compile(r"(bun\.lockb?|npm-shrinkwrap\.json|pylock(\.[^./]+)?\.toml)$")
        without = {k: v for k, v in self.FILES.items() if not unread.search(k)}
        before, after = self.run_audit(without), self.run_audit(self.FILES)
        for key in ("checked", "not_checkable", "advisories", "packages", "errors"):
            with self.subTest(key=key):
                self.assertEqual(after[key], before[key])
        self.assertEqual(by_code(before, "lock_unsupported"), [])

    def test_AUDIT_SAFE_INSTALL_AC01_root_lock_warns_for_each_app_below(self) -> None:
        # AUDIT-SAFE-INSTALL-AC01: the file is found with find_up, so a root
        # `bun.lock` warns once for each Node app below it.
        files = {
            "bun.lock": "",
            "apps/one/package.json": EXACT_PKG,
            "apps/two/package.json": EXACT_PKG,
        }
        payload = self.run_audit(files, keys={LODASH})
        found = by_code(payload, "lock_unsupported")
        self.assertEqual(sorted(w["app"] for w in found), ["one", "two"], found)
        for warning in found:
            self.assertEqual(warning["files"], ["bun.lock"])
            self.assertTrue(warning["message"].startswith("bun.lock: this lockfile is not read"))

    def test_AUDIT_SAFE_INSTALL_AC01_pylock_names_match_pep751(self) -> None:
        # AUDIT-SAFE-INSTALL-AC01: `pylock.toml` and every `pylock.<name>.toml`
        # match; other names do not.
        files = {
            "api/requirements.txt": "requests==2.19.0\n",
            "api/pylock.toml": "",
            "api/pylock.prod.toml": "",
            "api/pylock.toml.bak": "",
            "api/mypylock.toml": "",
        }
        payload = self.run_audit(files, keys={REQUESTS})
        names = sorted(w["files"][0] for w in by_code(payload, "lock_unsupported"))
        self.assertEqual(names, ["api/pylock.prod.toml", "api/pylock.toml"])


class DirectOnlyAC02(AuditCase):
    """AUDIT-SAFE-INSTALL-AC02: direct-only apps are named in `warnings`."""

    NPM_MSG = "{}: npm lockfile has no v2 packages tree; checked direct dependencies only"
    FILES: dict[str, str] = {  # noqa: RUF012
        "npmv1/package.json": RANGE_PKG,
        "npmv1/package-lock.json": npm_lock(1, packages=False, v1=True),
        "npmnov/package.json": RANGE_PKG,
        "npmnov/package-lock.json": npm_lock(None),
        "npmstr/package.json": RANGE_PKG,
        "npmstr/package-lock.json": npm_lock("3"),
        "npmv2/package.json": RANGE_PKG,
        "npmv2/package-lock.json": npm_lock(2, packages=False, v1=True),
        "pnpmv5/package.json": RANGE_PKG,
        "pnpmv5/pnpm-lock.yaml": PNPM_V5,
        "pnpmnov/package.json": RANGE_PKG,
        "pnpmnov/pnpm-lock.yaml": PNPM_V5.split("\n", 1)[1],
        "nodeonly/package.json": EXACT_PKG,
        "pyreq/requirements.txt": "requests==2.19.0\n",
        "pyboth/pyproject.toml": (
            '[project]\nname = "pyboth"\nversion = "1.0"\ndependencies = ["requests==2.19.0"]\n'
        ),
        "pyboth/requirements.txt": "fastapi==0.110.0\n",
        "pnpmpm/package.json": (
            '{"name": "x", "packageManager": "pnpm@8.15.0", '
            '"dependencies": {"lodash": "4.17.20"}}\n'
        ),
        "pnpmpm/package-lock.json": NPM_V3,
        "stale/package.json": EXACT_PKG.replace("lodash", "left-pad").replace("4.17.20", "1.3.0"),
        "stale/package-lock.json": NPM_V3,
        "treed/package.json": RANGE_PKG,
        "treed/package-lock.json": NPM_V3,
        "nodeps/package.json": '{"name": "nodeps"}\n',
    }
    EXPECTED: dict[str, tuple[list[str], str]] = {  # noqa: RUF012
        "npmv1": (["npmv1/package-lock.json"], NPM_MSG.format("npmv1/package-lock.json")),
        "npmnov": (["npmnov/package-lock.json"], NPM_MSG.format("npmnov/package-lock.json")),
        "npmstr": (["npmstr/package-lock.json"], NPM_MSG.format("npmstr/package-lock.json")),
        "npmv2": (["npmv2/package-lock.json"], NPM_MSG.format("npmv2/package-lock.json")),
        "pnpmv5": (
            ["pnpmv5/pnpm-lock.yaml"],
            "pnpmv5/pnpm-lock.yaml: pnpm lockfileVersion 5.4 (below 6); "
            "checked direct dependencies only",
        ),
        "pnpmnov": (
            ["pnpmnov/pnpm-lock.yaml"],
            "pnpmnov/pnpm-lock.yaml: pnpm lockfileVersion unknown; "
            "checked direct dependencies only",
        ),
        "nodeonly": (
            ["nodeonly/package.json"],
            "nodeonly/package.json: no lockfile used; only exact versions in "
            "nodeonly/package.json are checked",
        ),
        "pyreq": (
            ["pyreq/requirements.txt"],
            "pyreq/requirements.txt: no lockfile used; only exact versions in "
            "pyreq/requirements.txt are checked",
        ),
        "pyboth": (
            ["pyboth/pyproject.toml", "pyboth/requirements.txt"],
            "pyboth/pyproject.toml: no lockfile used; only exact versions in "
            "pyboth/pyproject.toml are checked",
        ),
        "pnpmpm": (
            ["pnpmpm/package.json"],
            "pnpmpm/package.json: no lockfile used; only exact versions in "
            "pnpmpm/package.json are checked",
        ),
        "stale": (
            ["stale/package.json"],
            "stale/package.json: no lockfile used; only exact versions in "
            "stale/package.json are checked",
        ),
    }

    def test_AUDIT_SAFE_INSTALL_AC02_one_warning_per_app_and_ecosystem(self) -> None:
        # AUDIT-SAFE-INSTALL-AC02: one `lock_direct_only` per direct-only app
        # with the lockfile, or the manifests, and the message for its case.
        payload = self.run_audit(self.FILES, keys={LODASH, REQUESTS, ("npm", "left-pad", "1.3.0")})
        found = by_code(payload, "lock_direct_only")
        got = {w["app"]: (w["files"], w["message"]) for w in found}
        for app, expected in self.EXPECTED.items():
            with self.subTest(app=app):
                self.assertEqual(got.get(app), expected)
        self.assertEqual(len(found), len(self.EXPECTED), found)

    def test_AUDIT_SAFE_INSTALL_AC02_read_tree_and_no_deps_get_none(self) -> None:
        # AUDIT-SAFE-INSTALL-AC02: an app whose tree is read, or with no npm
        # or Python dependencies, gets neither warning; an unused lockfile
        # gets no warning of its own.
        payload = self.run_audit(self.FILES, keys={LODASH, REQUESTS, ("npm", "left-pad", "1.3.0")})
        for app in ("treed", "nodeps"):
            for code in ("lock_direct_only", "lock_unsupported"):
                with self.subTest(app=app, code=code):
                    self.assertEqual(of_app(payload, code, app), [])
        named = [f for w in payload["warnings"] for f in w["files"]]
        self.assertNotIn("pnpmpm/package-lock.json", named)
        self.assertNotIn("stale/package-lock.json", named)

    def test_AUDIT_SAFE_INSTALL_AC02_unreadable_tree_gets_no_direct_only(self) -> None:
        # AUDIT-SAFE-INSTALL-AC02: an app with `lock_tree_unreadable` gets no
        # `lock_direct_only` for that lockfile.
        lock = PNPM_V6_LOCK.replace("lockfileVersion: '6.0'", "lockfileVersion: 'abc'", 1)
        files = {"web/package.json": NODE_PACKAGE_JSON, "web/pnpm-lock.yaml": lock}
        payload = self.run_audit(files, keys=set())
        self.assertEqual(
            len(of_app(payload, "lock_tree_unreadable", "web")), 1, payload["warnings"]
        )
        self.assertEqual(of_app(payload, "lock_direct_only", "web"), [])

    def test_AUDIT_SAFE_INSTALL_AC02_detection_warning_gets_no_direct_only(self) -> None:
        # AUDIT-SAFE-INSTALL-AC02: a supported lockfile that could not be
        # parsed in stack detection gives no `lock_direct_only` for the app.
        files = {
            "web/package.json": EXACT_PKG,
            "web/package-lock.json": "{not json",
            "api/requirements.txt": "requests==2.19.0\n",
            "api/uv.lock": "[[[ not toml",
        }
        payload = self.run_audit(files)
        named = {f for w in payload["warnings"] for f in w["files"]}
        self.assertIn("web/package-lock.json", named, payload["warnings"])
        self.assertIn("api/uv.lock", named, payload["warnings"])
        for app in ("web", "api"):
            with self.subTest(app=app):
                self.assertEqual(of_app(payload, "lock_direct_only", app), [])

    def test_AUDIT_SAFE_INSTALL_AC02_unsupported_alone_without_supported_lock(self) -> None:
        # AUDIT-SAFE-INSTALL-AC02: an app with `lock_unsupported` and no
        # supported lockfile gets that warning only.
        files = {"web/package.json": EXACT_PKG, "web/bun.lock": ""}
        payload = self.run_audit(files, keys={LODASH})
        self.assertEqual(len(of_app(payload, "lock_unsupported", "web")), 1)
        self.assertEqual(of_app(payload, "lock_direct_only", "web"), [])

    def test_AUDIT_SAFE_INSTALL_AC02_unsupported_with_unused_supported_lock(self) -> None:
        # AUDIT-SAFE-INSTALL-AC02: an unread lockfile beside a supported one
        # that no version came from still gives "no lockfile used".
        files = {
            "web/package.json": EXACT_PKG.replace("lodash", "left-pad").replace("4.17.20", "1.3.0"),
            "web/package-lock.json": NPM_V3,
            "web/bun.lock": "",
        }
        payload = self.run_audit(files, keys={LODASH})
        self.assertEqual(len(of_app(payload, "lock_unsupported", "web")), 1)
        direct = of_app(payload, "lock_direct_only", "web")
        self.assertEqual([w["files"] for w in direct], [["web/package.json"]])
        self.assertIn("no lockfile used", direct[0]["message"])

    def test_AUDIT_SAFE_INSTALL_AC02_text_line_as_today(self) -> None:
        # AUDIT-SAFE-INSTALL-AC02: "checked direct dependencies only" is
        # printed exactly when today: not with every tree read, yes with a
        # direct-only app.
        treed = {"web/package.json": RANGE_PKG, "web/package-lock.json": NPM_V3}
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, treed), fake=fake_for({LODASH}))
        self.assertEqual(code, 0, err)
        self.assertNotIn("checked direct dependencies only", out)
        self.assertNotIn("lock_direct_only", out)
        with temp_dir() as tmp:
            code, out, err = self.cli(
                write(tmp, {"api/requirements.txt": "requests==2.19.0\n"}),
                fake=fake_for({REQUESTS}),
            )
        self.assertEqual(code, 0, err)
        self.assertEqual(out.count("checked direct dependencies only"), 1, out)
        self.assertIn("lock_direct_only", out)

    def test_AUDIT_SAFE_INSTALL_AC02_order_and_stable(self) -> None:
        # AUDIT-SAFE-INSTALL-AC02: the lock warnings follow the detection
        # warnings, precede `go_graph_unavailable`, are sorted by (app path,
        # node then python, file, code) and are the same on every run.
        go_mod = (
            "module example.com/svc\n\ngo 1.22\n\nrequire (\n"
            "\tgithub.com/golf/indirect v1.0.0 // indirect\n)\n"
        )
        go_sum = (
            f"github.com/golf/indirect v1.0.0 h1:{'C' * 43}=\n"
            f"github.com/golf/indirect v1.0.0/go.mod h1:{'D' * 43}=\n"
        )
        files = {
            **self.FILES,
            "mix/package.json": EXACT_PKG,
            "mix/requirements.txt": "requests==2.19.0\n",
            "mix/bun.lock": "",
            "bad/package.json": EXACT_PKG,
            "bad/package-lock.json": "{not json",
            "aaa/package.json": NODE_PACKAGE_JSON,
            "aaa/pnpm-lock.yaml": PNPM_V6_LOCK.replace(
                "lockfileVersion: '6.0'", "lockfileVersion: 'abc'", 1
            ),
            "svc/go.mod": go_mod,
            "svc/go.sum": go_sum,
            "svc/main.go": "package main\n",
        }
        keys = {LODASH, REQUESTS, ("npm", "left-pad", "1.3.0")}
        runs = []
        for _ in range(2):
            go = FakeGo(error=FileNotFoundError(2, "No such file or directory", "go"))
            with temp_dir() as tmp, go_tool(go, present=False):
                code, out, err = self.cli(write(tmp, named(files)), "--json", fake=fake_for(keys))
            self.assertEqual(code, 0, err)
            runs.append(json.loads(out)["warnings"])
        self.assertEqual(runs[0], runs[1])
        warnings = runs[0]
        codes = [w["code"] for w in warnings]
        lock_at = [i for i, c in enumerate(codes) if c in LOCK_CODES]
        other_at = [
            i for i, c in enumerate(codes) if c not in (*LOCK_CODES, "go_graph_unavailable")
        ]
        go_at = [i for i, c in enumerate(codes) if c == "go_graph_unavailable"]
        self.assertTrue(other_at, "no detection warning in the fixture")
        self.assertEqual(len(go_at), 1, codes)
        self.assertLess(max(other_at), min(lock_at))
        self.assertLess(max(lock_at), go_at[0])
        lock = [warnings[i] for i in lock_at]
        self.assertIn("lock_tree_unreadable", codes)

        python = re.compile(
            r"(requirements\.txt|pyproject\.toml|uv\.lock|poetry\.lock|pdm\.lock"
            r"|Pipfile(\.lock)?|pylock[^/]*\.toml)$"
        )

        def key(w: dict[str, Any]) -> tuple[Any, ...]:
            # The app folders here are top-level, so the app name is its path.
            eco = 1 if python.search(w["files"][0]) else 0
            return (w["app"], eco, w["files"], w["code"])

        self.assertEqual(lock, sorted(lock, key=key))
        mix = [(w["code"], w["files"][0]) for w in lock if w["app"] == "mix"]
        self.assertEqual(
            mix,
            [
                ("lock_unsupported", "mix/bun.lock"),
                ("lock_direct_only", "mix/requirements.txt"),
            ],
        )


def skill_texts(name: str) -> dict[str, str]:
    """Both copies of one skill, whitespace joined."""
    return {label: norm(with_linked_parts(Path(p))) for label, p in skill_copies(name).items()}


class SkillCase(unittest.TestCase):
    """Runs one check on both copies of a skill."""

    def each(
        self, skill: str, pick: int | None, *patterns: str, absent: tuple[str, ...] = ()
    ) -> None:
        """Asserts the patterns are in (and `absent` out of) one step, or all, of both copies."""
        for label, text in skill_texts(skill).items():
            part = text if pick is None else step(text, pick)
            for pattern in patterns:
                with self.subTest(copy=label, pattern=pattern):
                    self.assertRegex(part, re.compile(pattern, re.I))
            for pattern in absent:
                with self.subTest(copy=label, absent=pattern):
                    self.assertNotRegex(part, re.compile(pattern, re.I))


class SkillWarningsAC03(SkillCase):
    """AUDIT-SAFE-INSTALL-AC03: the skill shows unread and direct-only lockfiles."""

    def test_AUDIT_SAFE_INSTALL_AC03_step4_names_unread_lockfiles(self) -> None:
        # AUDIT-SAFE-INSTALL-AC03: step 4 names the unread lockfiles.
        self.each(
            "security",
            4,
            r"`bun\.lock`, `bun\.lockb`, `npm-shrinkwrap\.json`, `pylock\.toml` and "
            r"`pylock\.<name>\.toml` are not read",
        )

    def test_AUDIT_SAFE_INSTALL_AC03_step4_names_direct_only_cases(self) -> None:
        # AUDIT-SAFE-INSTALL-AC03: an npm lock with no v2 tree, a pnpm lock
        # below v6 and no lockfile give the direct-only check.
        self.each(
            "security",
            4,
            r"npm lock with no v2 tree, a pnpm lock below v6 and no lockfile "
            r"\(for example `requirements\.txt` only\)[^.]*direct-only check",
        )

    def test_AUDIT_SAFE_INSTALL_AC03_warnings_shown_as_given(self) -> None:
        # AUDIT-SAFE-INSTALL-AC03: every `lock_unsupported` and
        # `lock_direct_only` warning is shown with the CLI's message, never
        # reworded or left out, also when nothing vulnerable was found; the
        # skill never reads a lockfile itself.
        self.each(
            "security",
            4,
            r"every `lock_unsupported` and `lock_direct_only` warning",
            r"message as the CLI gives it",
            r"never reworded",
            r"never left out",
            r"also when nothing (vulnerable )?was found",
            r"never read a lockfile yourself",
            r"only the CLI's `warnings`",
        )

    def test_AUDIT_SAFE_INSTALL_AC03_error_path_unchanged(self) -> None:
        # AUDIT-SAFE-INSTALL-AC03: exit 1 keeps today's error path.
        self.each(
            "security",
            4,
            r"Exit 1 with `specone\.error/1`",
            r"the dependency check could not run: <the CLI's error>",
        )


NODE_COMMANDS = (
    r"`npm install --ignore-scripts <pkg>@<v>`",
    r"`npm install --ignore-scripts`",
    r"`pnpm add --ignore-scripts <pkg>@<v>`",
    r"`pnpm install --ignore-scripts`",
    r"`yarn add --ignore-scripts <pkg>@<v>`",
    r"`yarn install --ignore-scripts`",
    r"`yarn add --mode=skip-build <pkg>@<v>`",
    r"`yarn install --mode=skip-build`",
)
OLD_COMMANDS = (
    r"`npm install <pkg>@<v>`",
    r"`pnpm add <pkg>@<v>`",
    r"`yarn add <pkg>@<v>`",
    r"then `npm install`",
    r"then `pnpm install`",
    r"then `yarn install`",
)
YARN_RULE = (
    r"`packageManager`'s `yarn@<v>`",
    r"`yarn --version`",
    r"`COREPACK_ENABLE_DOWNLOAD_PROMPT=0`",
    r"10-second",
    r"installs nothing for that package",
    r'"Not fixed: yarn version unknown"',
)


class NodeInstallAC04(SkillCase):
    """AUDIT-SAFE-INSTALL-AC04: Node installs run without install scripts."""

    def test_AUDIT_SAFE_INSTALL_AC04_commands_carry_the_script_flag(self) -> None:
        # AUDIT-SAFE-INSTALL-AC04: npm, pnpm, yarn 1 and yarn 2+ commands for
        # upgrades and override installs skip install scripts; no bare form.
        self.each("security", 6, *NODE_COMMANDS, absent=OLD_COMMANDS)

    def test_AUDIT_SAFE_INSTALL_AC04_overrides_use_the_flagged_install(self) -> None:
        # AUDIT-SAFE-INSTALL-AC04: the install after an npm `overrides`, yarn
        # `resolutions` or pnpm override edit is the flagged install.
        self.each(
            "security",
            6,
            r"`\"overrides\"[^`]*`[^;]*then the Node install",
            r"`\"resolutions\"[^`]*`[^;]*then the Node install",
            r"pnpm, `overrides:`[^;]*then the Node install",
        )

    def test_AUDIT_SAFE_INSTALL_AC04_yarn_version_rule(self) -> None:
        # AUDIT-SAFE-INSTALL-AC04: the yarn major from `packageManager`, else
        # a bounded `yarn --version`; unknown installs nothing.
        self.each("security", 6, *YARN_RULE)

    def test_AUDIT_SAFE_INSTALL_AC04_question_names_the_rebuild(self) -> None:
        # AUDIT-SAFE-INSTALL-AC04: every Node upgrade question says once that
        # scripts will not run and names the rebuild command and its scope.
        self.each(
            "security",
            6,
            r"every Node upgrade question, (also|including) the major-version question and "
            r"the upgrade plan",
            r'"Install scripts will not run\. To run the scripts of <pkg> after checking it: '
            r'<command>"',
            r"`npm rebuild <pkg>`",
            r"`pnpm rebuild <pkg>`",
            r"`yarn rebuild <pkg>` \(yarn 2 or later\)",
            r"\(new packages it pulls in need `<manager> rebuild` with no name\)",
            r"To run install scripts after checking: `yarn install --force` "
            r"\(re-runs every package's scripts\)",
            r"never run (that|the) rebuild command (itself|yourself)",
        )

    def test_AUDIT_SAFE_INSTALL_AC04_other_manager_and_failed_install(self) -> None:
        # AUDIT-SAFE-INSTALL-AC04: another manager gets no install; a failed
        # install is shown, nothing is undone and the advisory stays open;
        # a plan row that stops is skipped and the rest still run.
        self.each(
            "security",
            6,
            r'"specone has no upgrade command for <manager>; upgrade <pkg> to <v> by hand"',
            r"(for example|such as) `bun`",
            r"error is shown",
            r"no other command is run to undo",
            r'"Not fixed: install failed"',
            r"later run proposes the same upgrade again",
            r'"Not fixed: yarn version unknown" or the no-command text is skipped like a '
            r"failed install",
        )

    def test_AUDIT_SAFE_INSTALL_AC04_python_and_go_unchanged(self) -> None:
        # AUDIT-SAFE-INSTALL-AC04: Python and Go commands do not change.
        self.each(
            "security",
            6,
            r"then `uv lock`",
            r"then `pdm lock`",
            r'`poetry add "<package>>=<upgrade_to>"`',
            r'`pipenv install "<package>>=<upgrade_to>"`',
            r"`go get <module>@<upgrade_to>`, then `go mod tidy`",
        )

    def test_AUDIT_SAFE_INSTALL_AC04_fix_skill_uses_the_same_rule(self) -> None:
        # AUDIT-SAFE-INSTALL-AC04: `/specone:fix` Node installs for an
        # `upgrade <package> to <version>` fix use the same commands and the
        # same yarn-version rule.
        self.each(
            "fix",
            None,
            r"`upgrade <package> to <version>`",
            *NODE_COMMANDS,
            *YARN_RULE,
            r'"Install scripts will not run',
        )


if __name__ == "__main__":
    unittest.main()
