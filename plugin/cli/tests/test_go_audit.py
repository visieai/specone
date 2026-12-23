"""Tests for Go modules in `specone audit` (spec: GO-AUDIT).

Every test name carries the AC it covers. No test touches the network: the
base class patches `specone.audit.http_fetch` to fail, and tests that need
OSV answers pass the fake in `tests/osv_records.py`. New code is reached
through the existing entry points (`detect`, `collect`, `specone audit`) or
looked up inside the test, so missing Go support fails as an assertion.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping
from typing import Any
from unittest import mock

from tests.osv_records import DEFAULT_HITS, RECORDS, REQUESTS_GHSA, FakeOsv
from tests.schema_check import check, load_schema
from tests.support import run_cli
from tests.test_audit import AuditTestCase, FakeGo, audit, temp_dir, write

SINGLE = "github.com/single/one"
BLOCK = "github.com/block/two"
INDIRECT = "github.com/indirect/three"
PSEUDO = "github.com/pseudo/four"
PSEUDO_VERSION = "v0.0.0-20240101000000-abcdef123456"
OLD = "github.com/old/five"
NEW = "github.com/new/five"
LOCAL = "github.com/local/six"
SUM_ONLY_VERSION = "v1.1.0"  # in go.sum, outside the build list: never queried
GO_ID = "GO-2099-0001"  # made up, like every record in osv_records.py
SINGLE_LINE = 5  # the line of `require github.com/single/one v1.2.3` in GO_MOD

GO_MOD = (
    "module example.com/svc\n"  # 1
    "\n"  # 2
    "go 1.22\n"  # 3
    "\n"  # 4
    f"require {SINGLE} v1.2.3\n"  # 5
    "\n"  # 6
    "require (\n"  # 7
    f"\t{BLOCK} v0.4.0\n"  # 8
    f"\t{INDIRECT} v1.0.0 // indirect\n"  # 9
    f"\t{PSEUDO} {PSEUDO_VERSION}\n"  # 10
    f"\t{OLD} v1.1.0\n"  # 11
    f"\t{LOCAL} v1.0.0\n"  # 12
    ")\n"  # 13
    "\n"  # 14
    f"replace {OLD} => {NEW} v1.5.0\n"  # 15
    f"replace {LOCAL} => ../local\n"  # 16
)

GO_SUM = (
    f"{SINGLE} v1.2.3 h1:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=\n"
    f"{SINGLE} v1.2.3/go.mod h1:BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=\n"
    f"{SINGLE} {SUM_ONLY_VERSION}/go.mod h1:CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC=\n"
    f"{BLOCK} v0.4.0 h1:DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD=\n"
    f"{BLOCK} v0.4.0 h1:DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD=\n"
    f"{BLOCK} v0.4.0/go.mod h1:EEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEE=\n"
    f"{INDIRECT} v1.0.0 h1:FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF=\n"
    f"{PSEUDO} {PSEUDO_VERSION} h1:GGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG=\n"
    f"{NEW} v1.5.0 h1:HHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHH=\n"
)

GO_RECORD: dict[str, Any] = {
    "id": GO_ID,
    "summary": "single/one reads past a buffer",
    "aliases": ["CVE-2099-0009"],
    "database_specific": {"severity": "HIGH", "cwe_ids": ["CWE-125"]},
    "affected": [
        {
            "package": {"ecosystem": "Go", "name": SINGLE},
            "ranges": [
                {
                    "type": "SEMVER",
                    "events": [{"introduced": "0"}, {"fixed": "1.2.4"}],
                }
            ],
        }
    ],
}


def go_project(with_sum: bool = True) -> dict[str, str]:
    """Builds a project with a Go app `svc` and a Python app `api`.

    Args:
        with_sum: Whether `svc/go.sum` is written.

    Returns:
        Root-relative paths mapped to file text.
    """
    files = {
        "svc/go.mod": GO_MOD,
        "svc/main.go": "package main\n",
        "api/requirements.txt": "requests==2.19.0\n",
    }
    if with_sum:
        files["svc/go.sum"] = GO_SUM
    return files


def go_queries(queries: Mapping[Any, Any]) -> set[tuple[str, str, str]]:
    """Gives the `(ecosystem, name, version)` of the non-PyPI, non-npm queries."""
    return {(q.ecosystem, q.name, q.version) for q in queries if q.ecosystem not in ("PyPI", "npm")}


class GoAuditTestCase(AuditTestCase):
    """Shared helpers for the GO-AUDIT tests.

    AUDIT-TRANSITIVE-AC06 (fix F18): the fixtures have a `// indirect` module,
    so the audit asks for `go mod graph`; `subprocess.run` and
    `subprocess.Popen` (AUDIT-TRANSITIVE-AC07) answer every `go` call with a
    missing-tool error, so no test runs a real `go`.
    """

    def setUp(self) -> None:
        """Keeps the no-network patch and answers every `go` call with a fake."""
        super().setUp()
        self.go = FakeGo(error=FileNotFoundError(2, "No such file or directory", "go"))
        for target, fake in (("subprocess.run", self.go), ("subprocess.Popen", self.go.popen)):
            patcher = mock.patch(target, fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def detection(self, files: Mapping[str, str]) -> Any:
        """Runs stack detection on a temporary project."""
        from specone.stack.detect import detect

        with temp_dir() as tmp:
            return detect(write(tmp, files))

    def go_deps(self, detection: Any) -> dict[str, Any]:
        """Gives the Go app's dependencies by name."""
        app = next((a for a in detection.apps if a.name == "svc"), None)
        if app is None:
            self.fail("the Go app svc was not detected")
        return {d.name: d for d in app.dependencies if d.ecosystem == "go"}

    def run_json(self, files: Mapping[str, str], fake: FakeOsv) -> tuple[int, dict[str, Any], str]:
        """Runs `specone audit --json` and parses the payload."""
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
        try:
            payload = json.loads(out)
        except ValueError:
            self.fail(f"specone audit --json gave no JSON (exit {code}): {err[-300:]}")
        return code, payload, err


class GoQueriesAC01Test(GoAuditTestCase):
    """GO-AUDIT-AC01: Go modules become OSV queries with the ecosystem `Go`."""

    def test_GO_AUDIT_AC01_go_sum_and_require_give_go_queries(self) -> None:
        # GO-AUDIT-AC01: single-line and block require, `// indirect`, and
        # `replace X => Y vZ` (Y vZ queried) give `Go` queries, versions as written;
        # go.sum `/go.mod` lines and versions outside require are not queried.
        queries, _ = audit().collect(self.detection(go_project()))
        self.assertEqual(
            go_queries(queries),
            {
                ("Go", SINGLE, "v1.2.3"),
                ("Go", BLOCK, "v0.4.0"),
                ("Go", INDIRECT, "v1.0.0"),
                ("Go", PSEUDO, PSEUDO_VERSION),
                ("Go", NEW, "v1.5.0"),
            },
        )
        self.assertNotIn(("Go", SINGLE, SUM_ONLY_VERSION), go_queries(queries))
        self.assertNotIn(("Go", OLD, "v1.1.0"), go_queries(queries))
        usage = queries[audit().Query("Go", SINGLE, "v1.2.3")]
        self.assertEqual(usage, [{"app": "svc", "source": "svc/go.mod", "line": SINGLE_LINE}])

    def test_GO_AUDIT_AC01_dependencies_groups_and_resolved_from(self) -> None:
        # GO-AUDIT-AC01: `// indirect` goes to group `indirect`; a version found in
        # go.sum is resolved from go.sum, declared in go.mod.
        deps = self.go_deps(self.detection(go_project()))
        for name in (SINGLE, BLOCK, INDIRECT, PSEUDO):
            self.assertIn(name, deps, f"{name} missing from the Go dependencies")
        self.assertEqual(deps[INDIRECT].group, "indirect")
        self.assertNotEqual(deps[BLOCK].group, "indirect")
        self.assertNotEqual(deps[SINGLE].group, "indirect")
        self.assertEqual(deps[SINGLE].source, "go.mod")
        self.assertEqual(deps[SINGLE].line, SINGLE_LINE)
        self.assertEqual(deps[SINGLE].resolved, "v1.2.3")
        self.assertEqual(deps[SINGLE].resolved_from, "go.sum")

    def test_GO_AUDIT_AC01_read_go_sum_skips_go_mod_lines_and_dedupes(self) -> None:
        # GO-AUDIT-AC01: go.sum gives each (module, version) once; `/go.mod` lines skipped.
        from specone.stack import locks

        read_go_sum = getattr(locks, "read_go_sum", None)
        if read_go_sum is None:
            self.fail("specone.stack.locks.read_go_sum missing")
        found = read_go_sum(GO_SUM)
        self.assertEqual(
            set(found),
            {
                (SINGLE, "v1.2.3"),
                (BLOCK, "v0.4.0"),
                (INDIRECT, "v1.0.0"),
                (PSEUDO, PSEUDO_VERSION),
                (NEW, "v1.5.0"),
            },
        )
        self.assertNotIn((SINGLE, SUM_ONLY_VERSION), set(found))

    def test_GO_AUDIT_AC01_batch_body_sends_ecosystem_go(self) -> None:
        # GO-AUDIT-AC01: the OSV batch query names the ecosystem `Go`.
        fake = FakeOsv()
        code, _payload, err = self.run_json(go_project(), fake)
        self.assertEqual(code, 0, err)
        sent = [
            (q["package"]["ecosystem"], q["package"]["name"], q["version"])
            for body in fake.batch_calls()
            if isinstance(body, dict)
            for q in body["queries"]
        ]
        self.assertIn(("Go", SINGLE, "v1.2.3"), sent)
        self.assertIn(("Go", NEW, "v1.5.0"), sent)
        self.assertNotIn(("Go", OLD, "v1.1.0"), sent)

    def test_GO_AUDIT_AC01_go_advisory_like_python_and_npm(self) -> None:
        # GO-AUDIT-AC01: a Go advisory has the same fields as a PyPI and an npm
        # one, with fixed versions and upgrade_to, and the payload fits the schema.
        files = go_project()
        files["web/package.json"] = '{"name": "web", "dependencies": {"lodash": "^4.17.20"}}\n'
        files["web/package-lock.json"] = (
            '{"lockfileVersion": 3, "packages": {"": {"name": "web"}, '
            '"node_modules/lodash": {"version": "4.17.20"}}}\n'
        )
        hits = dict(DEFAULT_HITS)
        hits[("Go", SINGLE, "v1.2.3")] = [GO_ID]
        records = dict(RECORDS)
        records[GO_ID] = GO_RECORD
        code, payload, err = self.run_json(files, FakeOsv(hits=hits, records=records))
        self.assertEqual(code, 0, err)
        self.assertEqual(check(payload, load_schema("audit-1")), [])
        by_id = {a["id"]: a for a in payload["advisories"]}
        self.assertIn(GO_ID, by_id, "no advisory for the Go module")
        go = by_id[GO_ID]
        python = by_id[REQUESTS_GHSA]
        node = next(a for a in payload["advisories"] if a["ecosystem"] == "npm")
        self.assertEqual(set(go), set(python))
        self.assertEqual(set(go), set(node))
        self.assertEqual((go["package"], go["ecosystem"], go["version"]), (SINGLE, "Go", "v1.2.3"))
        self.assertEqual(go["fixed"], ["1.2.4"])
        self.assertEqual(go["upgrade_to"], "v1.2.4")  # `go get` form (AUDIT-INPUTS-AC09)
        self.assertEqual(go["severity"]["level"], "high")
        self.assertEqual(go["cwe"], ["CWE-125"])
        self.assertEqual(go["apps"], [{"app": "svc", "source": "svc/go.mod", "line": SINGLE_LINE}])


class GoOddVersionsAC02Test(GoAuditTestCase):
    """GO-AUDIT-AC02: missing or odd versions do not fail the audit."""

    def test_GO_AUDIT_AC02_pseudo_version_queried_as_written(self) -> None:
        # GO-AUDIT-AC02: a pseudo-version is sent to OSV exactly as written.
        fake = FakeOsv()
        code, payload, err = self.run_json(go_project(), fake)
        self.assertEqual(code, 0, err)
        versions = [
            q["version"]
            for body in fake.batch_calls()
            if isinstance(body, dict)
            for q in body["queries"]
            if q["package"]["name"] == PSEUDO
        ]
        self.assertEqual(versions, [PSEUDO_VERSION])
        self.assertNotIn(PSEUDO, [n["name"] for n in payload["not_checkable"]])

    def test_GO_AUDIT_AC02_local_replace_not_checkable_with_note(self) -> None:
        # GO-AUDIT-AC02: `replace X => ../local` is skipped and listed in not_checkable.
        _, not_checkable = audit().collect(self.detection(go_project()))
        rows = [r for r in not_checkable if r["app"] == "svc"]
        self.assertEqual([r["name"] for r in rows], [LOCAL])
        self.assertEqual(rows[0]["ecosystem"], "go")
        self.assertEqual(rows[0]["source"], "svc/go.mod")
        self.assertEqual(rows[0]["reason"], "no resolved version")
        fake = FakeOsv()
        code, _payload, err = self.run_json(go_project(), fake)
        self.assertEqual(code, 0, err)
        sent = json.dumps(fake.batch_calls())
        self.assertNotIn(LOCAL, sent)
        self.assertNotIn("../local", sent)

    def test_GO_AUDIT_AC02_no_go_sum_warns_lock_missing_exit_0(self) -> None:
        # GO-AUDIT-AC02: no go.sum gives a `lock_missing` warning, not an error;
        # require versions are still checked, resolved from go.mod.
        files = go_project(with_sum=False)
        fake = FakeOsv()
        code, payload, err = self.run_json(files, fake)
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["errors"], [])
        self.assertEqual(check(payload, load_schema("audit-1")), [])
        missing = [w for w in payload["warnings"] if w["code"] == "lock_missing"]
        self.assertEqual(len(missing), 1, payload["warnings"])
        self.assertEqual(missing[0]["app"], "svc")
        queries, _ = audit().collect(self.detection(files))
        self.assertIn(("Go", SINGLE, "v1.2.3"), go_queries(queries))
        deps = self.go_deps(self.detection(files))
        self.assertIn(SINGLE, deps, "go.mod require not read without go.sum")
        self.assertEqual(deps[SINGLE].resolved_from, "go.mod")


ODD_LINE_REQUIRE = 6  # `require <module> v1.0.0 extra`: three words
ODD_LINE_UNSAFE = 9  # a require whose module has a character outside a module path
ODD_LINE_REPLACE = 12  # a replace whose target has a character outside a module path
UNSAFE_MODULE = "github.com/evil/x;rm"
UNSAFE_TARGET = "github.com/evil/y$HOME"

ODD_GO_MOD = (
    "module example.com/svc\n"  # 1
    "\n"  # 2
    "go 1.22\n"  # 3
    "\n"  # 4
    f"require {SINGLE} v1.2.3\n"  # 5
    f"require {BLOCK} v0.4.0 extra\n"  # 6
    "\n"  # 7
    "require (\n"  # 8
    f"\t{UNSAFE_MODULE} v1.0.0\n"  # 9
    ")\n"  # 10
    "\n"  # 11
    f"replace {SINGLE} => {UNSAFE_TARGET} v1.5.0\n"  # 12
)


class GoReviewFixesTest(GoAuditTestCase):
    """Task-review fixes for GO-AUDIT-AC01 and GO-AUDIT-AC02 (design task 3.1)."""

    def test_GO_AUDIT_AC02_init_json_lock_missing_matches_init_schema(self) -> None:
        # GO-AUDIT-AC02: `specone init --json` on a Go app with requires and no
        # go.sum exits 0, reports `lock_missing`, and the payload fits init-1.
        with temp_dir() as tmp:
            root = write(tmp, go_project(with_sum=False))
            code, out, err = run_cli(["--root", str(root), "init", "--json"])
        try:
            payload = json.loads(out)
        except ValueError:
            self.fail(f"specone init --json gave no JSON (exit {code}): {err[-300:]}")
        self.assertEqual(code, 0, payload)
        missing = [w for w in payload.get("warnings", []) if w.get("code") == "lock_missing"]
        self.assertEqual([w.get("app") for w in missing], ["svc"], payload.get("warnings"))
        self.assertEqual(check(payload, load_schema("init-1")), [], "payload does not match init-1")

    def test_GO_AUDIT_AC02_odd_go_mod_lines_warn_manifest_invalid(self) -> None:
        # GO-AUDIT-AC02: a require or replace line with an odd shape or an unsafe
        # token gives a `manifest_invalid` warning naming go.mod and the line,
        # without echoing the value; the good require is still read.
        files = go_project()
        files["svc/go.mod"] = ODD_GO_MOD
        detection = self.detection(files)
        invalid = [w for w in detection.warnings if w.code == "manifest_invalid" and w.app == "svc"]
        self.assertTrue(invalid, "no manifest_invalid warning for odd go.mod lines")
        for warning in invalid:
            self.assertEqual(warning.files, ("svc/go.mod",))
        text = "\n".join(w.message for w in invalid)
        self.assertIn("go.mod", text)
        for line in (ODD_LINE_REQUIRE, ODD_LINE_UNSAFE, ODD_LINE_REPLACE):
            self.assertIn(f"line {line}", text, f"line {line} not named: {text}")
        for value in (UNSAFE_MODULE, UNSAFE_TARGET, "extra", ";rm", "$HOME"):
            self.assertNotIn(value, text, "a go.mod value is echoed in the warning")
        self.assertIn(SINGLE, self.go_deps(detection))

    def test_GO_AUDIT_AC02_good_go_mod_gives_no_manifest_invalid(self) -> None:
        # GO-AUDIT-AC02: the well-formed go.mod (block, indirect, replace, local
        # replace) gives no `manifest_invalid` warning.
        detection = self.detection(go_project())
        codes = [w.code for w in detection.warnings if w.app == "svc"]
        self.assertNotIn("manifest_invalid", codes)

    def test_GO_AUDIT_AC01_audit_text_not_direct_only_with_go_indirect(self) -> None:
        # GO-AUDIT-AC01: when Go `// indirect` modules were checked, the text
        # report does not say "direct dependencies only".
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, go_project()), fake=FakeOsv())
        self.assertEqual(code, 0, err)
        self.assertIn("checked", out)
        self.assertNotIn("direct dependencies only", out + err)

    def test_AUDIT_TRANSITIVE_AC06_go_audit_tests_run_no_real_go(self) -> None:
        # AUDIT-TRANSITIVE-AC06 (fix F18): an audit of the `// indirect` fixture
        # reaches only the fake `go`: any `go mod graph` call lands in the fake,
        # which answers "missing tool", so one `go_graph_unavailable` warning
        # names svc and the same modules are checked.
        self.assertIs(subprocess.run, self.go, "subprocess.run is not the fake go")
        self.assertEqual(subprocess.Popen, self.go.popen, "subprocess.Popen is not the fake go")
        code, payload, err = self.run_json(go_project(), FakeOsv())
        self.assertEqual(code, 0, err)
        graph = [w for w in payload["warnings"] if w.get("code") == "go_graph_unavailable"]
        self.assertEqual(len(graph), 1, f"warnings: {payload['warnings']}")
        self.assertIn("svc", json.dumps(graph[0]))
        self.assertLessEqual(len(self.go.calls), 1, f"go calls: {self.go.calls}")
