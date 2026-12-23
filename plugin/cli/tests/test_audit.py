"""Tests for `specone audit`: OSV dependency check and the SARIF report (CLI-AUDIT).

No test touches the network: every test class patches `specone.audit.http_fetch`
to fail, and tests that need OSV answers pass the fake in
`tests/osv_records.py`. `specone.audit` is imported inside the tests, so a
missing module fails only the tests that need it.
"""

from __future__ import annotations

import contextlib
import email.message
import importlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from collections.abc import Iterator, Mapping
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar
from unittest import mock

from specone import __version__
from specone.secrets import is_secret
from tests.osv_records import (
    CVSS_CRITICAL,
    LODASH_CVE,
    LODASH_ID,
    MODERATE_ID,
    RECORDS,
    REQUESTS_GHSA,
    REQUESTS_PYSEC,
    UNRATED_ID,
    WITHDRAWN_ID,
    FakeOsv,
    _affected,
)
from tests.schema_check import check, load_schema
from tests.support import run_cli
from tests.test_stack import open_spy

MARKER = "NOT-A-REAL-SECRET"
SAMPLE_AC = "DEMO" + "-AC" + "01"  # built from parts (CLI-TRACE design Risks)
DATE = "2099-02-03"

PROJECT: dict[str, str] = {
    "api/db.py": "x = 1\n" * 60,  # findings name real files and lines (owner plan C.3)
    "api/requirements.txt": "requests==2.19.0\nfastapi>=0.110\n",
    "web/package.json": '{"name": "web", "dependencies": {"lodash": "^4.17.20"}}\n',
    "web/package-lock.json": (
        '{"lockfileVersion": 3, "packages": {"": {"name": "web"}, '
        '"node_modules/lodash": {"version": "4.17.20"}}}\n'
    ),
}


def audit() -> ModuleType:
    """Imports `specone.audit`."""
    return importlib.import_module("specone.audit")


@contextlib.contextmanager
def temp_dir() -> Iterator[Path]:
    """Creates a resolved temporary folder."""
    with tempfile.TemporaryDirectory() as name:
        yield Path(name).resolve()


def write(root: Path, files: Mapping[str, str]) -> Path:
    """Writes files below `root` (no config) and returns `root`."""
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@contextlib.contextmanager
def chdir(path: Path) -> Iterator[None]:
    """Changes the current folder for the block."""
    old = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


def code_finding(**fields: Any) -> dict[str, Any]:
    """Builds a valid security code finding; a value of `...` removes the key."""
    data: dict[str, Any] = {
        "lens": "security",
        "severity": "blocker",
        "slug": "sql-injection",
        "file": "api/db.py",
        "line": 42,
        "ac": None,
        "summary": "User input reaches the SQL query.",
        "evidence": "api/db.py:42 builds the query with an f-string.",
        "verified": False,
        "cwe": "CWE-89",
        "fix": "Use a bound parameter.",
    }
    for key, value in fields.items():
        if value is ...:
            data.pop(key, None)
        else:
            data[key] = value
    return data


class AuditTestCase(unittest.TestCase):
    """Base class: the real transport fails in every test (no network)."""

    def setUp(self) -> None:
        """Patches `http_fetch` to fail, so no test reaches the network."""

        def no_network(method: str, path: str, body: object | None) -> object:
            raise AssertionError(f"network call in a test: {method} {path}")

        patcher = mock.patch.object(audit(), "http_fetch", no_network)
        patcher.start()
        self.addCleanup(patcher.stop)
        # `go env GOPRIVATE` answers "unset" (AUDIT-PRIVATE-AC03), so a Go
        # project gives the same result with or without a real `go` installed.
        go_env = mock.patch.object(audit(), "go_env_private", lambda: ("", None), create=True)
        go_env.start()
        self.addCleanup(go_env.stop)

    def cli(
        self, root: Path, *args: str, fake: Any = None, date: str = DATE
    ) -> tuple[int, str, str]:
        """Runs `specone audit` with a fake transport."""
        module = audit()
        with contextlib.ExitStack() as stack:
            if fake is not None:
                stack.enter_context(mock.patch.object(module, "http_fetch", fake))
            stack.enter_context(mock.patch.object(module, "today_utc", lambda: date))
            return run_cli(["--root", str(root), "audit", *args])


class CollectTest(AuditTestCase):
    """CLI-AUDIT-AC01: dependencies become OSV queries."""

    def detection(self, files: Mapping[str, str]) -> Any:
        from specone.stack.detect import detect

        with temp_dir() as tmp:
            return detect(write(tmp, files))

    def test_CLI_AUDIT_AC01_collect_python_and_node_queries(self) -> None:
        # CLI-AUDIT-AC01: Python gives PyPI, Node gives npm, with the resolved version.
        queries, _ = audit().collect(self.detection(PROJECT))
        keys = {(q.ecosystem, q.name, q.version) for q in queries}
        self.assertEqual(keys, {("PyPI", "requests", "2.19.0"), ("npm", "lodash", "4.17.20")})
        usage = queries[audit().Query("npm", "lodash", "4.17.20")]
        self.assertEqual(usage, [{"app": "web", "source": "web/package.json", "line": 1}])

    def test_CLI_AUDIT_AC01_same_package_in_two_apps_queried_once(self) -> None:
        # CLI-AUDIT-AC01: one query for the same version in two apps, fanned out.
        files = {
            "a/requirements.txt": "requests==2.19.0\n",
            "b/requirements.txt": "flask==3.0.0\nrequests==2.19.0\n",
        }
        queries, _ = audit().collect(self.detection(files))
        query = audit().Query("PyPI", "requests", "2.19.0")
        self.assertEqual(len([q for q in queries if q.name == "requests"]), 1)
        self.assertEqual([u["app"] for u in queries[query]], ["a", "b"])
        self.assertEqual(queries[query][1], {"app": "b", "source": "b/requirements.txt", "line": 2})

    def test_CLI_AUDIT_AC01_unresolved_dependency_not_checkable(self) -> None:
        # CLI-AUDIT-AC01: no resolved version means not checkable, with the reason.
        _, not_checkable = audit().collect(self.detection(PROJECT))
        self.assertEqual(
            not_checkable,
            [
                {
                    "app": "api",
                    "name": "fastapi",
                    "ecosystem": "python",
                    "constraint": ">=0.110",
                    "source": "api/requirements.txt",
                    "line": 2,
                    "reason": "no resolved version",
                }
            ],
        )

    def test_CLI_AUDIT_AC01_secret_files_never_opened(self) -> None:
        # CLI-AUDIT-AC01 (Constraints): denylisted files are never opened.
        files = dict(PROJECT)
        files["api/.env"] = f"TOKEN={MARKER}\n"
        files["web/.npmrc"] = f"//registry.invalid/:_authToken={MARKER}\n"
        with temp_dir() as tmp:
            root = write(tmp, files)
            with open_spy() as opened:
                code, out, err = self.cli(root, "--json", fake=FakeOsv())
        self.assertEqual(code, 0, err)
        self.assertEqual([p for p in opened if is_secret(Path(p).name)], [])
        self.assertNotIn(MARKER, out + err)

    def test_CLI_AUDIT_AC01_non_registry_versions_not_sent(self) -> None:
        # CLI-AUDIT-AC01 (Constraints, D0019): git URLs, local paths and links are
        # never sent to OSV; they are not checkable, with any token masked.
        token = "ghp_" + "B" * 36
        files = {
            "web/package.json": (
                '{"name": "web", "dependencies": {"lodash": "^4.17.20", '
                f'"priv": "git+https://{token}@github.com/acme/priv.git", '
                '"local": "file:../secret-dir"}}\n'
            ),
            "web/package-lock.json": (
                '{"lockfileVersion": 1, "dependencies": {'
                '"lodash": {"version": "4.17.20"}, '
                f'"priv": {{"version": "git+https://{token}@github.com/acme/priv.git#abc123"}}, '
                '"local": {"version": "file:../secret-dir"}}}\n'
            ),
        }
        queries, not_checkable = audit().collect(self.detection(files))
        self.assertEqual({q.name for q in queries}, {"lodash"})
        sent = json.dumps([q.version for q in queries])
        self.assertNotIn("git+", sent)
        self.assertNotIn("file:", sent)
        rows = {d["name"]: d for d in not_checkable}
        self.assertEqual(set(rows), {"priv", "local"})
        self.assertNotIn(token, json.dumps(not_checkable))
        with temp_dir() as tmp:
            fake = FakeOsv()
            code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
        self.assertEqual(code, 0, err)
        body = json.dumps(fake.batch_calls())
        for leaked in (token, "file:../secret-dir", "github.com/acme"):
            self.assertNotIn(leaked, body)
        self.assertNotIn(token, out)  # the local output masks the token too
        mod = audit()
        for value, ok in (
            ("4.17.20", True),
            ("1!2.0.post1", True),
            ("2.0.0-rc.1", True),
            ("git+https://x@h/r.git", False),
            ("file:../x", False),
            ("link:../x", False),
            ("github:acme/x", False),
            ("https://h/x.tgz", False),
            ("npm:lodash@4.17.20", False),
            ("", False),
        ):
            with self.subTest(value):
                self.assertEqual(mod.registry_version(value), ok)

    def test_CLI_AUDIT_AC01_odd_resolved_value_not_checkable(self) -> None:
        # CLI-AUDIT-AC01 (D0019): a resolved value that is no registry version
        # (from any reader) is listed, masked, and never queried.
        from types import SimpleNamespace

        dep = SimpleNamespace(
            name="priv",
            ecosystem="node",
            constraint="git+https://user:pw@h/r.git",
            resolved="git+https://user:pw@h/r.git#x",
            source="package.json",
            line=3,
            direct_url=False,
        )
        detection = SimpleNamespace(
            apps=[SimpleNamespace(name="web", path=".", dependencies=[dep])]
        )
        queries, rows = audit().collect(detection)
        self.assertEqual(queries, {})
        self.assertEqual(rows[0]["reason"], "not a registry version")
        self.assertEqual(rows[0]["constraint"], "git+https://***@h/r.git")

    def test_CLI_AUDIT_AC01_lock_readers_drop_non_registry_values(self) -> None:
        # CLI-AUDIT-AC01 (D0019): lockfile readers never return git URLs or paths.
        from specone.stack import locks

        lock = json.dumps(
            {
                "lockfileVersion": 1,
                "dependencies": {
                    "a": {"version": "1.0.0"},
                    "b": {"version": "git+https://t@h/r.git#x"},
                    "c": {"version": "file:../c"},
                    "d": {"version": "github:o/r#x"},
                },
            }
        )
        # CLI-AUDIT-AC01: only registry values are versions. FIX-DEPS-INIT-AC02
        # marks a non-registry entry "" so no package.json pin replaces it.
        self.assertEqual(
            locks.read_package_lock(lock, ""), {"a": "1.0.0", "b": "", "c": "", "d": ""}
        )
        for value in ("link:../x", "file:../x", "git+https://h/r.git", "https://h/x.tgz"):
            with self.subTest(value):
                self.assertIsNone(locks._pnpm_version(value))
        self.assertEqual(locks._pnpm_version("1.2.3(react@18.0.0)"), "1.2.3")


class PureLogicTest(unittest.TestCase):
    """CLI-AUDIT-AC01: version order, CVSS score and advisory fields."""

    def test_CLI_AUDIT_AC01_version_key_order(self) -> None:
        # CLI-AUDIT-AC01: numeric order; pre-release before release; None when unparsable.
        key = audit().version_key
        ordered = ["1.2.9", "1.2.10", "2.0.0a1", "2.0.0b2", "2.0.0rc1", "2.0.0", "2.0.1"]
        self.assertEqual(sorted(ordered, key=key), ordered)
        self.assertEqual(key("1.0"), key("1.0.0"))
        self.assertLess(key("3.0.0-alpha.1"), key("3.0.0"))
        self.assertEqual(key("v1.2.3"), key("1.2.3"))
        for bad in ("", "abc", "1.0.post1", "1!2.0", "1.0+local", "latest"):
            with self.subTest(bad=bad):
                self.assertIsNone(key(bad))

    def test_CLI_AUDIT_AC01_cvss3_base_score(self) -> None:
        # CLI-AUDIT-AC01: CVSS 3.x base scores as published by FIRST.
        score = audit().cvss3_score
        cases = {
            CVSS_CRITICAL: 9.8,
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H": 10.0,
            "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:C/C:H/I:N/A:N": 6.8,
            "CVSS:3.0/AV:N/AC:L/PR:N/UI:R/S:U/C:L/I:L/A:N": 5.4,
            "CVSS:3.1/AV:L/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H": 7.8,
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:H": 7.5,
            "CVSS:3.1/AV:N/AC:L/PR:H/UI:R/S:C/C:L/I:L/A:N": 4.8,
            "CVSS:3.1/AV:P/AC:H/PR:H/UI:R/S:U/C:N/I:N/A:N": 0.0,
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H/E:P": 9.8,
        }
        for vector, expected in cases.items():
            with self.subTest(vector=vector):
                self.assertEqual(score(vector), expected)
        for bad in (
            "",
            "CVSS:2.0/AV:N",
            "AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H",
            "CVSS:3.1/AV:X/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H/A:L",
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H/junk",
        ):
            with self.subTest(bad=bad):
                self.assertIsNone(score(bad))

    def test_CLI_AUDIT_AC01_fixed_versions_and_upgrade_to(self) -> None:
        # CLI-AUDIT-AC01: fixed from ECOSYSTEM/SEMVER ranges of the matching
        # package only, sorted; upgrade_to is the lowest fix above the version.
        mod = audit()
        lodash = mod.advisory(RECORDS[LODASH_ID], mod.Query("npm", "lodash", "4.17.20"))
        self.assertEqual(lodash["fixed"], ["4.17.21"])  # GIT and lodash-es ignored
        self.assertEqual(lodash["upgrade_to"], "4.17.21")
        unrated = mod.advisory(RECORDS[UNRATED_ID], mod.Query("PyPI", "requests", "2.19.0"))
        self.assertEqual(unrated["fixed"], ["2.0.0", "2.25.1"])
        self.assertEqual(unrated["upgrade_to"], "2.25.1")
        ghsa = mod.advisory(RECORDS[REQUESTS_GHSA], mod.Query("PyPI", "requests", "2.19.0"))
        self.assertEqual(ghsa["fixed"], ["2.20.0", "3.0.0a1"])  # name `Requests` matches
        self.assertEqual(ghsa["upgrade_to"], "2.20.0")
        none_above = mod.advisory(RECORDS[UNRATED_ID], mod.Query("PyPI", "requests", "2.26.0"))
        self.assertIsNone(none_above["upgrade_to"])
        odd_version = mod.advisory(RECORDS[UNRATED_ID], mod.Query("PyPI", "requests", "2.19+x"))
        self.assertIsNone(odd_version["upgrade_to"])
        odd_fix = dict(RECORDS[UNRATED_ID])
        odd_fix["affected"] = [
            {
                "package": {"ecosystem": "PyPI", "name": "requests"},
                "ranges": [{"type": "ECOSYSTEM", "events": [{"fixed": "2.20.post1"}]}],
            }
        ]
        odd = mod.advisory(odd_fix, mod.Query("PyPI", "requests", "2.19.0"))
        self.assertEqual(odd["fixed"], ["2.20.post1"])
        self.assertIsNone(odd["upgrade_to"])
        empty = mod.advisory({"id": "X-1"}, mod.Query("npm", "a", "1.0.0"))
        self.assertEqual((empty["fixed"], empty["upgrade_to"], empty["cwe"]), ([], None, []))
        self.assertEqual(empty["summary"], "")
        self.assertEqual(empty["url"], "https://osv.dev/vulnerability/X-1")

    def test_CLI_AUDIT_AC01_severity_sources(self) -> None:
        # CLI-AUDIT-AC01: database severity first (MODERATE is medium), then CVSS v3, else unknown.
        mod = audit()
        query = mod.Query("npm", "lodash", "4.17.20")
        lodash = mod.advisory(RECORDS[LODASH_ID], query)
        self.assertEqual(
            lodash["severity"], {"level": "high", "source": "database", "vectors": [CVSS_CRITICAL]}
        )
        self.assertEqual(lodash["cwe"], ["CWE-1321"])
        moderate = mod.advisory(RECORDS[MODERATE_ID], query)
        self.assertEqual(moderate["severity"]["level"], "medium")
        ghsa = mod.advisory(RECORDS[REQUESTS_GHSA], query)
        self.assertEqual(ghsa["severity"]["level"], "critical")
        self.assertEqual(ghsa["severity"]["source"], "cvss_v3")
        unrated = mod.advisory(RECORDS[UNRATED_ID], query)
        self.assertEqual(unrated["severity"], {"level": "unknown", "source": None, "vectors": []})
        v2_only = {
            "id": "X-2",
            "database_specific": {"severity": "SOMETHING"},
            "severity": [{"type": "CVSS_V2", "score": "AV:N/AC:L/Au:N/C:P/I:P/A:P"}],
        }
        result = mod.advisory(v2_only, query)
        self.assertEqual(result["severity"]["level"], "unknown")
        self.assertEqual(result["severity"]["vectors"], ["AV:N/AC:L/Au:N/C:P/I:P/A:P"])
        for vector, level in (
            ("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:H", "high"),
            ("CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:U/C:L/I:L/A:N", "medium"),
            ("CVSS:3.1/AV:L/AC:H/PR:H/UI:R/S:U/C:L/I:N/A:N", "low"),
            ("CVSS:3.1/AV:P/AC:H/PR:H/UI:R/S:U/C:N/I:N/A:N", "unknown"),
        ):
            with self.subTest(vector=vector):
                rec = {"id": "X-3", "severity": [{"type": "CVSS_V3", "score": vector}]}
                self.assertEqual(mod.advisory(rec, query)["severity"]["level"], level)
        for word, level in (("CRITICAL", "critical"), ("low", "low"), ("Medium", "medium")):
            rated: dict[str, Any] = {"id": "X-4", "database_specific": {"severity": word}}
            self.assertEqual(mod.advisory(rated, query)["severity"]["level"], level)

    def test_CLI_AUDIT_AC01_withdrawn_and_alias_pairs(self) -> None:
        # CLI-AUDIT-AC01: withdrawn records dropped; an alias pair listed once.
        mod = audit()
        fake = FakeOsv()
        query = mod.Query("PyPI", "requests", "2.19.0")
        found = mod.lookup([query], fetch=fake)
        ids = [a["id"] for a in found[query]]
        self.assertNotIn(WITHDRAWN_ID, ids)
        self.assertNotIn(REQUESTS_PYSEC, ids)  # the GHSA copy has a severity
        self.assertIn(REQUESTS_GHSA, ids)
        self.assertIn(UNRATED_ID, ids)
        ghsa = next(a for a in found[query] if a["id"] == REQUESTS_GHSA)
        self.assertEqual(ghsa["aliases"], [REQUESTS_PYSEC])
        # Without severity on either side: GHSA wins, then the lowest ID.
        records: dict[str, dict[str, Any]] = {
            "PYSEC-1": {"id": "PYSEC-1", "aliases": ["GHSA-zz"]},
            "GHSA-zz": {"id": "GHSA-zz", "aliases": []},
            "OSV-2": {"id": "OSV-2", "aliases": ["OSV-1"]},
            "OSV-1": {"id": "OSV-1"},
        }
        key = ("PyPI", "requests", "2.19.0")
        fake = FakeOsv(hits={key: list(records)}, records=records)
        found = mod.lookup([query], fetch=fake)
        self.assertEqual(sorted(a["id"] for a in found[query]), ["GHSA-zz", "OSV-1"])


class LookupTest(AuditTestCase):
    """CLI-AUDIT-AC01: the OSV calls."""

    def test_CLI_AUDIT_AC01_batch_chunks_and_page_tokens(self) -> None:
        # CLI-AUDIT-AC01: at most 1,000 queries per batch; page tokens followed.
        mod = audit()
        queries = [mod.Query("npm", f"pkg{i}", "1.0.0") for i in range(1001)]
        fake = FakeOsv(hits={}, records={})
        found = mod.lookup(queries, fetch=fake)
        sizes = [len(b["queries"]) for b in fake.batch_calls()]  # type: ignore[index]
        self.assertEqual(sizes, [1000, 1])
        self.assertEqual(len(found), 1001)
        self.assertTrue(all(v == [] for v in found.values()))
        body = fake.batch_calls()[0]
        self.assertEqual(
            body["queries"][0],  # type: ignore[index]
            {"package": {"name": "pkg0", "ecosystem": "npm"}, "version": "1.0.0"},
        )
        paged = FakeOsv(page_size=1)
        query = mod.Query("npm", "lodash", "4.17.20")
        found = mod.lookup([query], fetch=paged)
        self.assertEqual(sorted(a["id"] for a in found[query]), sorted([LODASH_ID, MODERATE_ID]))
        batches = paged.batch_calls()
        self.assertEqual(len(batches), 2)
        self.assertEqual(batches[1]["queries"][0]["page_token"], "1")  # type: ignore[index]

    def test_CLI_AUDIT_AC01_each_id_fetched_once_stable_order(self) -> None:
        # CLI-AUDIT-AC01: an ID found for two queries is fetched once; output
        # order does not depend on the answer order.
        mod = audit()
        q1 = mod.Query("npm", "lodash", "4.17.20")
        q2 = mod.Query("npm", "lodash", "4.17.19")
        hits = {
            ("npm", "lodash", "4.17.20"): [MODERATE_ID, LODASH_ID],
            ("npm", "lodash", "4.17.19"): [LODASH_ID],
        }
        fake = FakeOsv(hits=hits)
        found = mod.lookup([q1, q2], fetch=fake)
        self.assertEqual(
            sorted(fake.vuln_calls()), [f"/vulns/{LODASH_ID}", f"/vulns/{MODERATE_ID}"]
        )
        reverse = FakeOsv(hits={k: list(reversed(v)) for k, v in hits.items()})
        again = mod.lookup([q2, q1], fetch=reverse)
        self.assertEqual(found, again)
        self.assertEqual([a["id"] for a in found[q1]], sorted([LODASH_ID, MODERATE_ID]))

    def test_CLI_AUDIT_AC01_page_tokens_bounded(self) -> None:
        # CLI-AUDIT-AC01: an endless or repeated page token is a bad answer (exit 1),
        # never a hang.
        mod = audit()
        query = mod.Query("npm", "lodash", "4.17.20")
        count = {"n": 0}

        def endless(method: str, path: str, body: object | None) -> object:
            count["n"] += 1
            return {"results": [{"vulns": [], "next_page_token": f"t{count['n']}"}]}

        with self.assertRaises(mod.OsvError):
            mod.lookup([query], fetch=endless)
        self.assertLessEqual(count["n"], mod.MAX_PAGES)

        def repeating(method: str, path: str, body: object | None) -> object:
            return {"results": [{"vulns": [], "next_page_token": "same"}]}

        with self.assertRaises(mod.OsvError):
            mod.lookup([query], fetch=repeating)

    def run_failing(self, fake: Any) -> tuple[int, str, str]:
        with temp_dir() as tmp:
            return self.cli(write(tmp, PROJECT), "--json", fake=fake)

    def test_CLI_AUDIT_AC01_no_network_exits_1_with_message(self) -> None:
        # CLI-AUDIT-AC01: no network gives exit 1 and a clear message, no traceback.
        def fail(error: BaseException) -> Any:
            def fetch(method: str, path: str, body: object | None) -> object:
                raise error

            return fetch

        mod = audit()
        for error in (mod.OsvError("no route"),):
            with self.subTest(error=error):
                code, out, err = self.run_failing(fail(error))
                self.assertEqual(code, 1)
                payload = json.loads(out)
                self.assertEqual(payload["schema"], "specone.error/1")
                self.assertIn(
                    "cannot reach the OSV database at https://api.osv.dev", payload["error"]
                )
                self.assertIn("check the network and run again", payload["error"])
                self.assertNotIn("Traceback", out + err)
        # Through the real transport: urlopen fails.
        for error in (urllib.error.URLError("no route"), TimeoutError("timed out"), OSError("x")):
            with self.subTest(error=error), temp_dir() as tmp:
                root = write(tmp, PROJECT)
                with (
                    mock.patch("urllib.request.urlopen", side_effect=error),
                    mock.patch.object(mod, "http_fetch", mod._http_fetch),
                ):
                    code, out, err = run_cli(["--root", str(root), "audit"])
                self.assertEqual(code, 1)
                self.assertIn("cannot reach the OSV database", err)
                self.assertNotIn("Traceback", out + err)

    def test_CLI_AUDIT_AC01_bad_osv_answers_exit_1(self) -> None:
        # CLI-AUDIT-AC01: HTTP 503, an oversized or invalid body and an
        # unexpected answer shape give exit 1 with the message.
        mod = audit()
        bodies: list[tuple[int, bytes]] = [
            (503, b"{}"),
            (200, b"not json"),
            (200, b"x" * (mod.MAX_BODY + 1)),
        ]
        for status, body in bodies:
            with self.subTest(status=status, size=len(body)), temp_dir() as tmp:
                root = write(tmp, PROJECT)
                with (
                    mock.patch("urllib.request.urlopen", return_value=FakeResponse(status, body)),
                    mock.patch.object(mod, "http_fetch", mod._http_fetch),
                ):
                    code, out, _err = run_cli(["--root", str(root), "audit", "--json"])
                self.assertEqual(code, 1)
                self.assertIn("cannot reach the OSV database", json.loads(out)["error"])
        http_error = urllib.error.HTTPError(
            "https://api.osv.dev/v1/querybatch",
            503,
            "down",
            email.message.Message(),
            io.BytesIO(b""),
        )
        self.addCleanup(http_error.close)
        with temp_dir() as tmp:
            root = write(tmp, PROJECT)
            with (
                mock.patch("urllib.request.urlopen", side_effect=http_error),
                mock.patch.object(mod, "http_fetch", mod._http_fetch),
            ):
                code, out, _err = run_cli(["--root", str(root), "audit", "--json"])
            self.assertEqual(code, 1)
            self.assertIn("HTTP 503", json.loads(out)["error"])
        shapes: list[Any] = [
            lambda m, p, b: [],
            lambda m, p, b: {"results": [{}]} if p == "/querybatch" else {},
            lambda m, p, b: {"results": "x"},
            lambda m, p, b: {"results": [{"vulns": [{"id": 3}]}, {}]},
            lambda m, p, b: {"results": [{"vulns": "x"}, {}]},
            lambda m, p, b: {"results": ["x", {}]},
            lambda m, p, b: {"results": [{"vulns": [], "next_page_token": 5}, {}]},
            lambda m, p, b: (
                {"results": [{"vulns": [{"id": "A-1"}]}, {}]} if p == "/querybatch" else []
            ),
        ]
        for answer in shapes:
            with self.subTest(answer=answer):
                code, out, _err = self.run_failing(FakeOsv(answer=answer))
                self.assertEqual(code, 1)
                self.assertIn("unexpected answer", json.loads(out)["error"])

    def test_CLI_AUDIT_AC01_only_osv_host_contacted(self) -> None:
        # CLI-AUDIT-AC01 (Constraints): only api.osv.dev, a specone User-Agent,
        # and only package names and versions are sent.
        mod = audit()
        requests: list[Any] = []

        def urlopen(request: Any, timeout: float) -> FakeResponse:
            requests.append((request, timeout))
            if request.full_url.endswith("/querybatch"):
                return FakeResponse(
                    200, json.dumps({"results": [{"vulns": [{"id": "A/1"}]}]}).encode()
                )
            return FakeResponse(200, json.dumps({"id": "A/1"}).encode())

        with mock.patch("urllib.request.urlopen", urlopen):
            query = mod.Query("npm", "lodash", "4.17.20")
            found = mod.lookup([query], fetch=mod._http_fetch)
        self.assertEqual([a["id"] for a in found[query]], ["A/1"])
        urls = [r.full_url for r, _ in requests]
        self.assertEqual(urls, [f"{mod.OSV_API}/querybatch", f"{mod.OSV_API}/vulns/A%2F1"])
        self.assertTrue(all(u.startswith("https://api.osv.dev/v1/") for u in urls))
        for request, timeout in requests:
            self.assertEqual(request.get_header("User-agent"), f"specone/{__version__}")
            self.assertEqual(timeout, 30)
        sent = json.loads(requests[0][0].data)
        self.assertEqual(
            sent,
            {
                "queries": [
                    {"package": {"name": "lodash", "ecosystem": "npm"}, "version": "4.17.20"}
                ]
            },
        )
        self.assertIsNone(requests[1][0].data)
        with self.assertRaises(ValueError):
            mod._http_fetch("GET", "https://evil.invalid/x", None)


class FakeResponse:
    """A fake `urlopen` answer."""

    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self.body = body

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]

    def __enter__(self) -> FakeResponse:
        """Returns the answer itself."""
        return self

    def __exit__(self, *args: object) -> None:
        """Closes nothing."""
        return None


class JsonOutputTest(AuditTestCase):
    """CLI-AUDIT-AC01: `specone audit --json` and the text output."""

    def test_CLI_AUDIT_AC01_json_lists_advisories_and_matches_schema(self) -> None:
        # CLI-AUDIT-AC01: each advisory has ID, severity and fixed versions;
        # not checkable listed; stack warnings passed through; sorted; exit 0.
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, PROJECT), "--json", fake=FakeOsv())
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(check(payload, load_schema("audit-1")), [])
        self.assertEqual(payload["schema"], "specone.audit/1")
        self.assertEqual(payload["checked"], 2)
        ids = [a["id"] for a in payload["advisories"]]
        # critical, then high, then medium, then unknown
        self.assertEqual(ids, [REQUESTS_GHSA, LODASH_ID, MODERATE_ID, UNRATED_ID])
        lodash = payload["advisories"][1]
        self.assertEqual(lodash["aliases"], [LODASH_CVE])
        self.assertEqual(lodash["fixed"], ["4.17.21"])
        self.assertEqual(lodash["apps"], [{"app": "web", "source": "web/package.json", "line": 1}])
        self.assertEqual(
            (lodash["package"], lodash["ecosystem"], lodash["version"]),
            ("lodash", "npm", "4.17.20"),
        )
        self.assertEqual([n["name"] for n in payload["not_checkable"]], ["fastapi"])
        codes = {w["code"] for w in payload["warnings"]}
        self.assertIn("runtime_missing", codes)
        self.assertIsNone(payload["report"])
        self.assertEqual(payload["errors"], [])

    def test_CLI_AUDIT_AC01_text_output(self) -> None:
        # CLI-AUDIT-AC01: one line per advisory and per not checkable dependency.
        with temp_dir() as tmp:
            code, out, _err = self.cli(write(tmp, PROJECT), fake=FakeOsv())
        self.assertEqual(code, 0)
        self.assertIn(f"high lodash 4.17.20 {LODASH_ID} fixed: 4.17.21", out)
        self.assertIn(f"unknown requests 2.19.0 {UNRATED_ID} fixed: 2.0.0, 2.25.1", out)
        self.assertIn(
            "not checkable: api fastapi >=0.110 (api/requirements.txt:2): no resolved version", out
        )
        self.assertIn("checked 2 dependency version(s), 4 advisory(ies)", out)
        # The user is told what left the machine (D0019 amendment).
        self.assertIn("sent 2 package name(s) and version(s) to api.osv.dev", out)
        with temp_dir() as tmp:
            empty = {"a/requirements.txt": "flask==3.0.0\n"}
            code, out, _err = self.cli(write(tmp, empty), fake=FakeOsv())
        self.assertEqual(code, 0)
        self.assertIn("checked 1 dependency version(s), 0 advisory(ies)", out)
        with temp_dir() as tmp:
            code, out, _err = self.cli(tmp, fake=FakeOsv())
        self.assertEqual(code, 0)
        self.assertIn("no_apps", out)
        nofix = {
            "a/requirements.txt": "requests==2.26.0\n",
        }
        hits = {("PyPI", "requests", "2.26.0"): [UNRATED_ID]}
        with temp_dir() as tmp:
            code, out, _err = self.cli(write(tmp, nofix), fake=FakeOsv(hits=hits))
        self.assertIn(f"{UNRATED_ID} fixed: 2.0.0, 2.25.1", out)


class ReportTest(AuditTestCase):
    """CLI-AUDIT-AC02: `specone audit --sarif` with the code findings and waivers."""

    def run_report(
        self,
        data: Any,
        *,
        fake: Any = None,
        sarif: str = "out/secure.sarif",
        files: Mapping[str, str] | None = None,
    ) -> tuple[int, str, str, Path, dict[str, Any] | None]:
        with temp_dir() as tmp:
            root = write(tmp, PROJECT if files is None else files)
            (root / "input.json").write_text(json.dumps(data), encoding="utf-8")
            with chdir(root):
                code, out, err = self.cli(
                    root,
                    "--sarif",
                    sarif,
                    "--input",
                    "input.json",
                    "--json",
                    fake=fake or FakeOsv(),
                )
            path = root / sarif
            written = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
            return code, out, err, path, written

    def test_CLI_AUDIT_AC02_invalid_finding_names_field_writes_nothing(self) -> None:
        # CLI-AUDIT-AC02: a bad field gives exit 1, names the field, writes nothing.
        cases = {
            "severity": code_finding(severity="huge"),
            "slug": code_finding(slug="Bad Slug"),
            "file": code_finding(file=...),
            "ac": code_finding(ac=SAMPLE_AC),
            "colour": code_finding(colour="red"),
            "cwe": code_finding(cwe="89"),
            "lens": code_finding(lens="style"),
        }
        for field, item in cases.items():
            with self.subTest(field=field):
                code, out, _err, path, written = self.run_report({"findings": [item]})
                self.assertEqual(code, 1, out)
                payload = json.loads(out)
                self.assertEqual(check(payload, load_schema("audit-1")), [])
                self.assertIn(field, [e["field"] for e in payload["errors"]])
                self.assertIsNone(written)
                self.assertFalse(path.parent.exists())
        code, out, _err, _path, _w = self.run_report([code_finding(), code_finding(severity="x")])
        self.assertEqual(json.loads(out)["errors"][0]["index"], 1)
        for raw in ("{", '{"findings": 3}', '{"findings": [], "waivers": 3}', '"x"'):
            with self.subTest(raw=raw), temp_dir() as tmp:
                root = write(tmp, PROJECT)
                (root / "in.json").write_text(raw, encoding="utf-8")
                code, out, _err = self.cli(
                    root,
                    "--sarif",
                    str(root / "o.sarif"),
                    "--input",
                    str(root / "in.json"),
                    "--json",
                )
                self.assertEqual(code, 1)
                self.assertFalse((root / "o.sarif").exists())

    def test_CLI_AUDIT_AC02_invented_file_or_line_refused(self) -> None:
        # CLI-AUDIT-AC02 (owner plan C.3, recheck round 2): like `findings add`.
        for item, field in (
            (code_finding(file="api/invented.py"), "file"),
            (code_finding(line=99), "line"),
        ):
            with self.subTest(field=field):
                code, out, _err, _path, written = self.run_report({"findings": [item]})
                self.assertEqual(code, 1, out)
                self.assertIn(field, [e["field"] for e in json.loads(out)["errors"]])
                self.assertIsNone(written)

    def test_CLI_AUDIT_AC02_invalid_input_makes_no_osv_call(self) -> None:
        # CLI-AUDIT-AC02: input is checked before the OSV lookup.
        fake = FakeOsv()
        code, out, _err, _path, _w = self.run_report(
            {
                "findings": [code_finding(severity="x")],
                "waivers": [{"id": "F9", "by": "a", "reason": "b"}],
            },
            fake=fake,
        )
        self.assertEqual(code, 1)
        self.assertEqual(fake.calls, [])
        fields = [e["field"] for e in json.loads(out)["errors"]]
        self.assertEqual(fields, ["severity", "waiver.id"])
        _code, text_out, _ = self._text_errors()
        self.assertIn("finding 1: severity:", text_out)
        self.assertIn("waiver 1: id:", text_out)
        self.assertIn("nothing was written", text_out)

    def _text_errors(self) -> tuple[int, str, str]:
        with temp_dir() as tmp:
            root = write(tmp, PROJECT)
            data = {
                "findings": [code_finding(severity="x")],
                "waivers": [{"id": "F9", "by": "a", "reason": "b"}],
            }
            (root / "in.json").write_text(json.dumps(data), encoding="utf-8")
            return self.cli(
                root, "--sarif", str(root / "o.sarif"), "--input", str(root / "in.json")
            )

    def test_CLI_AUDIT_AC02_secret_values_masked(self) -> None:
        # CLI-AUDIT-AC02: secret values in summary and evidence are masked as in CLI-FINDINGS-AC01.
        token = "ghp_" + "A" * 36
        item = code_finding(summary=f"token {token} in code", evidence=f"line has {token}")
        code, out, _err, _path, written = self.run_report({"findings": [item]})
        self.assertEqual(code, 0, out)
        assert written is not None
        text = json.dumps(written)
        self.assertNotIn(token, text)
        self.assertIn("token *** in code", text)

    def test_CLI_AUDIT_AC02_secret_values_masked_in_fix_and_waivers(self) -> None:
        # CLI-AUDIT-AC02 (D0019): `fix` and the waiver name and reason are masked too.
        token = "ghp_" + "C" * 36
        data = {
            "findings": [code_finding(fix=f"rotate {token}")],
            "waivers": [{"id": "F1", "by": "Dev", "reason": f"old key {token}"}],
        }
        code, out, _err, _path, written = self.run_report(data)
        self.assertEqual(code, 0, out)
        assert written is not None
        self.assertNotIn(token, json.dumps(written))
        self.assertNotIn(token, out)

    def test_CLI_AUDIT_AC02_waiver_checks(self) -> None:
        # CLI-AUDIT-AC02: each waiver problem is named.
        check_waivers = audit().check_waivers
        ok = {"id": "F1", "by": "Dev", "reason": "test data only"}
        self.assertEqual(check_waivers([ok], 1, None), [])
        self.assertEqual(check_waivers([{"id": LODASH_ID, "by": "a", "reason": "b"}], 0, None), [])
        ids = {LODASH_ID: LODASH_ID, LODASH_CVE: LODASH_ID}
        self.assertEqual(check_waivers([{"id": LODASH_CVE, "by": "a", "reason": "b"}], 0, ids), [])

        def fields(raw: object, n: int = 1, adv: Any = ids) -> list[tuple[int | None, str]]:
            return [(e.index, e.field) for e in check_waivers(raw, n, adv)]

        self.assertEqual(fields({"x": 1}), [(None, "waivers")])
        self.assertEqual(fields(["x"]), [(0, "waiver")])
        self.assertEqual(fields([{"id": "F2", "by": "a", "reason": "b"}]), [(0, "waiver.id")])
        self.assertEqual(fields([{"id": "F0", "by": "a", "reason": "b"}]), [(0, "waiver.id")])
        self.assertEqual(fields([{"id": 3, "by": "a", "reason": "b"}]), [(0, "waiver.id")])
        self.assertEqual(
            fields([{"id": "GHSA-none", "by": "a", "reason": "b"}]), [(0, "waiver.id")]
        )
        self.assertEqual(fields([{"id": "F1", "by": " ", "reason": "b"}]), [(0, "waiver.by")])
        self.assertEqual(fields([{"id": "F1", "by": "a", "reason": ""}]), [(0, "waiver.reason")])
        self.assertEqual(
            fields([{"id": "F1", "by": "a", "reason": "b", "x": 1}]), [(0, "waiver.x")]
        )
        self.assertEqual(
            fields([ok, dict(ok)]),
            [(1, "waiver.id")],
        )
        self.assertEqual(
            fields(
                [
                    {"id": LODASH_ID, "by": "a", "reason": "b"},
                    {"id": LODASH_CVE, "by": "a", "reason": "b"},
                ],
                0,
            ),
            [(1, "waiver.id")],
        )

    def test_CLI_AUDIT_AC02_unknown_advisory_waiver_writes_nothing(self) -> None:
        # CLI-AUDIT-AC02: an advisory waiver that fails after the lookup writes nothing.
        data = {
            "findings": [code_finding()],
            "waivers": [{"id": "GHSA-gone-gone-gone", "by": "a", "reason": "b"}],
        }
        fake = FakeOsv()
        code, out, _err, path, written = self.run_report(data, fake=fake)
        self.assertEqual(code, 1)
        self.assertTrue(fake.calls)
        self.assertIsNone(written)
        self.assertFalse(path.exists())
        self.assertEqual([e["field"] for e in json.loads(out)["errors"]], ["waiver.id"])

    def test_CLI_AUDIT_AC02_sarif_holds_findings_and_advisories(self) -> None:
        # CLI-AUDIT-AC02: valid SARIF 2.1.0 with the code findings and the advisories.
        code, out, err, _path, written = self.run_report(
            {"findings": [code_finding()], "waivers": []}
        )
        self.assertEqual(code, 0, out + err)
        assert written is not None
        self.assertEqual(check(written, SARIF_SUBSET), [])
        self.assertEqual(written["version"], "2.1.0")
        run = written["runs"][0]
        self.assertEqual(run["tool"]["driver"]["name"], "specone")
        rules = [r["ruleId"] for r in run["results"]]
        self.assertEqual(rules[0], "security/sql-injection")
        self.assertEqual(
            rules[1:],
            [
                f"dependencies/{REQUESTS_GHSA.lower()}",
                f"dependencies/{LODASH_ID.lower()}",
                f"dependencies/{MODERATE_ID.lower()}",
                f"dependencies/{UNRATED_ID.lower()}",
            ],
        )
        first = run["results"][0]
        self.assertEqual(first["properties"]["cwe"], "CWE-89")
        self.assertEqual(first["properties"]["fix"], "Use a bound parameter.")
        self.assertEqual(first["properties"]["id"], "F1")
        self.assertEqual(
            first["locations"][0]["physicalLocation"],
            {"artifactLocation": {"uri": "api/db.py"}, "region": {"startLine": 42}},
        )
        lodash = run["results"][2]
        props = lodash["properties"]
        self.assertEqual(props["cwe"], "CWE-1321")
        self.assertEqual(props["fix"], "upgrade lodash to 4.17.21")
        self.assertEqual(
            props["evidence"], f"OSV {LODASH_ID} affects lodash 4.17.20; fixed in 4.17.21"
        )
        self.assertEqual(props["summary"], "lodash 4.17.20: Prototype pollution in lodash")
        self.assertEqual(props["advisory"]["id"], LODASH_ID)
        self.assertFalse(props["verified"])
        self.assertEqual(
            lodash["locations"][0]["physicalLocation"],
            {"artifactLocation": {"uri": "web/package.json"}, "region": {"startLine": 1}},
        )
        unrated = run["results"][4]["properties"]
        self.assertIsNone(unrated["cwe"])
        self.assertEqual(unrated["summary"], f"requests 2.19.0: {UNRATED_ID}")
        payload = json.loads(out)
        self.assertEqual(check(payload, load_schema("audit-1")), [])
        self.assertEqual(
            payload["report"],
            {
                "path": "out/secure.sarif",
                "results": 5,
                "code_findings": 1,
                "advisories": 4,
                "waived": 0,
            },
        )

    def test_CLI_AUDIT_AC02_advisory_severity_mapping(self) -> None:
        # CLI-AUDIT-AC02: critical blocker, high major, medium minor, low nit, unknown major.
        mod = audit()
        expected = {
            "critical": "blocker",
            "high": "major",
            "medium": "minor",
            "low": "nit",
            "unknown": "major",
        }
        for level, severity in expected.items():
            adv = mod.advisory({"id": "GHSA-x"}, mod.Query("npm", "a", "1.0.0"))
            adv["severity"]["level"] = level
            adv["apps"] = [{"app": "w", "source": "w/package.json", "line": None}]
            items = mod.advisory_findings(adv)
            self.assertEqual(items[0]["severity"], severity)
            self.assertEqual(items[0]["fix"], "no fixed version published")
            self.assertIn("fixed in no fixed version", items[0]["evidence"])
            self.assertIsNone(items[0]["line"])
        long_id = "X-" + "a" * 80 + "_b"
        adv = mod.advisory({"id": long_id}, mod.Query("npm", "a", "1.0.0"))
        adv["apps"] = [{"app": "w", "source": "package.json", "line": 3}]
        slug = mod.advisory_findings(adv)[0]["slug"]
        self.assertLessEqual(len(slug), 64)
        self.assertRegex(slug, r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

    def test_CLI_AUDIT_AC02_waived_items_record_name_reason_date(self) -> None:
        # CLI-AUDIT-AC02: waived findings and advisories record by, reason and the UTC date.
        data = {
            "findings": [code_finding(), code_finding(slug="xss", severity="minor")],
            "waivers": [
                {"id": "F2", "by": "Dev", "reason": "admin only page"},
                {"id": LODASH_CVE, "by": "Dev", "reason": "not reachable"},
            ],
        }
        code, out, _err, _path, written = self.run_report(data)
        self.assertEqual(code, 0, out)
        assert written is not None
        results = written["runs"][0]["results"]
        waived = {r["properties"]["id"]: r for r in results if "suppressions" in r}
        self.assertEqual(sorted(waived), ["F2", LODASH_ID])
        for result, reason in (
            (waived["F2"], "admin only page"),
            (waived[LODASH_ID], "not reachable"),
        ):
            # An advisory's waiver also has its stored `until` (WAIVER-STORE-AC01).
            shown = {k: result["properties"]["waiver"][k] for k in ("by", "reason", "at")}
            self.assertEqual(shown, {"by": "Dev", "reason": reason, "at": DATE})
            self.assertEqual(result["properties"]["status"], "waived")
            self.assertEqual(
                result["suppressions"],
                [{"kind": "external", "status": "accepted", "justification": reason}],
            )
        open_ids = [r["properties"]["id"] for r in results if "suppressions" not in r]
        self.assertIn("F1", open_ids)
        self.assertEqual(json.loads(out)["report"]["waived"], 2)
        self.assertRegex(audit().today_utc(), r"^\d{4}-\d{2}-\d{2}$")

    def test_CLI_AUDIT_AC02_sarif_and_input_paths_checked(self) -> None:
        # CLI-AUDIT-AC02: --sarif outside the root or on a secret name is refused;
        # a secret --input is refused before it is opened; parents created.
        for sarif in ("../outside.sarif", "out/.env", "/elsewhere/x.sarif"):
            with self.subTest(sarif=sarif):
                code, out, _err, _path, _w = self.run_report({"findings": []}, sarif=sarif)
                self.assertEqual(code, 1)
                self.assertIn(sarif.split("/")[-1], json.loads(out)["error"])
        with temp_dir() as tmp:
            root = write(tmp, PROJECT)
            (root / ".env").write_text(f"TOKEN={MARKER}\n", encoding="utf-8")
            with open_spy() as opened, chdir(root):
                code, out, err = self.cli(root, "--sarif", "r.sarif", "--input", ".env", "--json")
            self.assertEqual(code, 1)
            self.assertNotIn(MARKER, out + err)
            self.assertEqual([p for p in opened if is_secret(Path(p).name)], [])
            self.assertIn(".env", json.loads(out)["error"])
            code, out, _err = self.cli(
                root,
                "--sarif",
                str(root / "r.sarif"),
                "--input",
                str(root / "missing.json"),
                "--json",
            )
            self.assertEqual(code, 1)
            self.assertIn("cannot read", json.loads(out)["error"])
        code, out, _err, _path, written = self.run_report({"findings": []}, sarif="a/b/c/r.sarif")
        self.assertEqual(code, 0, out)
        self.assertIsNotNone(written)
        with temp_dir() as tmp:
            root = write(tmp, PROJECT)
            data = json.dumps([code_finding()])
            with mock.patch("sys.stdin", io.StringIO(data)), chdir(root):
                code, out, err = self.cli(
                    root, "--sarif", "r.sarif", "--input", "-", fake=FakeOsv()
                )
            self.assertEqual(code, 0, err)
            self.assertIn("report: r.sarif", out)
            self.assertIn("1 code finding(s)", out)

    def test_CLI_AUDIT_AC02_flag_pairs_are_usage_errors(self) -> None:
        # CLI-AUDIT-AC02: --sarif needs --input and the reverse (exit 2).
        with temp_dir() as tmp:
            root = write(tmp, PROJECT)
            for args in (("--sarif", "x.sarif"), ("--input", "in.json")):
                with self.subTest(args=args):
                    code, _out, err = self.cli(root, *args)
                    self.assertEqual(code, 2)
                    self.assertIn("--sarif and --input go together", err)

    def test_CLI_AUDIT_AC02_uses_findings_check_and_mapping(self) -> None:
        # CLI-AUDIT-AC02 (Constraints): the checks and SARIF mapping are CLI-FINDINGS'.
        import specone.findings as findings

        real_check = findings.check_findings
        real_result = findings.sarif_result
        with (
            mock.patch.object(findings, "check_findings", side_effect=real_check) as checked,
            mock.patch.object(findings, "sarif_result", side_effect=real_result) as mapped,
        ):
            code, out, _err, _path, _w = self.run_report({"findings": [code_finding()]})
        self.assertEqual(code, 0, out)
        checked.assert_called_once()
        self.assertEqual(checked.call_args.kwargs, {"lens": "security", "ac_ids": ()})
        self.assertEqual(mapped.call_count, 5)
        self.assertFalse(hasattr(audit(), "sarif_result"))
        self.assertFalse(hasattr(audit(), "check_findings"))


# The SARIF 2.1.0 required fields used by specone, in the subset schema_check supports.
SARIF_SUBSET: dict[str, Any] = {
    "type": "object",
    "required": ["version", "runs"],
    "properties": {
        "version": {"const": "2.1.0"},
        "$schema": {"type": "string"},
        "runs": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["tool", "results"],
                "properties": {
                    "tool": {
                        "type": "object",
                        "required": ["driver"],
                        "properties": {
                            "driver": {
                                "type": "object",
                                "required": ["name"],
                                "properties": {"name": {"type": "string"}},
                            }
                        },
                    },
                    "results": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["message", "ruleId", "level"],
                            "properties": {
                                "message": {
                                    "type": "object",
                                    "required": ["text"],
                                    "properties": {"text": {"type": "string"}},
                                },
                                "level": {"enum": ["none", "note", "warning", "error"]},
                                "ruleId": {"type": "string"},
                                "suppressions": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "required": ["kind"],
                                        "properties": {"kind": {"enum": ["inSource", "external"]}},
                                    },
                                },
                            },
                        },
                    },
                },
            },
        },
    },
}


class PackagesAC03Test(AuditTestCase):
    """CLI-AUDIT-AC03: one upgrade per package; direct dependencies only."""

    def test_CLI_AUDIT_AC03_upgrade_to_fixes_all_advisories(self) -> None:
        mod = audit()

        def adv(ident: str, fixed: list[str], upgrade: str | None) -> dict[str, Any]:
            return {
                "id": ident,
                "package": "requests",
                "ecosystem": "PyPI",
                "version": "2.19.0",
                "fixed": fixed,
                "upgrade_to": upgrade,
            }

        rows = mod.packages(
            [adv("A-1", ["2.20.0"], "2.20.0"), adv("A-2", ["2.0.0", "2.25.1"], "2.25.1")]
        )
        self.assertEqual(
            rows,
            [
                {
                    "name": "requests",
                    "ecosystem": "PyPI",
                    "version": "2.19.0",
                    "advisories": ["A-1", "A-2"],
                    "upgrade_to": "2.25.1",
                    "upgrade_major": False,  # AUDIT-MAJOR-AC01: 2.19.0 -> 2.25.1 is not major
                }
            ],
        )
        rows = mod.packages([adv("A-1", ["2.20.0"], "2.20.0"), adv("A-3", [], None)])
        self.assertIsNone(rows[0]["upgrade_to"])
        self.assertEqual(mod.packages([]), [])

    def test_CLI_AUDIT_AC03_json_packages_and_text_line(self) -> None:
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, PROJECT), "--json", fake=FakeOsv())
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(check(payload, load_schema("audit-1")), [])
        names = [p["name"] for p in payload["packages"]]
        self.assertEqual(sorted(names), names)
        for row in payload["packages"]:
            mine = [a for a in payload["advisories"] if a["package"] == row["name"]]
            self.assertEqual(sorted(a["id"] for a in mine), row["advisories"])
        with temp_dir() as tmp:
            code, out, _err = self.cli(write(tmp, PROJECT), fake=FakeOsv())
        self.assertIn("checked direct dependencies only", out)


# AUDIT-MAJOR: made-up advisories (like every record in osv_records.py).
GO_MODULE = "github.com/golf/seven"
MAJOR_CASES: list[tuple[str, str, str, str, list[str], str | None, bool | None]] = [
    # (id, ecosystem, package, installed, fixed, upgrade_to, upgrade_major), AC01 order
    ("MAJ-2099-1", "PyPI", "alpha", "1.4.2", ["1.4.3"], "1.4.3", False),
    ("MAJ-2099-2", "PyPI", "bravo", "1.4.2", ["2.0.0"], "2.0.0", True),
    ("MAJ-2099-3", "PyPI", "charlie", "0.4.2", ["0.5.0"], "0.5.0", True),
    ("MAJ-2099-4", "PyPI", "delta", "0.4.2", ["0.4.3"], "0.4.3", False),
    ("MAJ-2099-5", "Go", GO_MODULE, "v1.2.0", ["v1.3.0"], "v1.3.0", False),
    ("MAJ-2099-6", "PyPI", "echo", "1.4.2", [], None, None),
]
MULTI_CASES: list[tuple[str, str, list[str]]] = [
    # (id, package, fixed): two advisories per package version
    ("MAJ-2099-7", "multi", ["1.4.3"]),
    ("MAJ-2099-8", "multi", ["2.0.0"]),
    ("MAJ-2099-9", "duo", ["1.4.3"]),
    ("MAJ-2099-10", "duo", ["1.4.4"]),
]


def major_record(ident: str, ecosystem: str, name: str, fixed: list[str]) -> dict[str, Any]:
    """Builds a made-up OSV record with an `introduced: 0` range."""
    return {
        "id": ident,
        "summary": f"made-up issue in {name}",
        "affected": [_affected(ecosystem, name, fixed)],
    }


def major_project() -> tuple[dict[str, str], FakeOsv]:
    """Builds the AUDIT-MAJOR-AC01 project (Python and Go apps) and its fake OSV."""
    pins = [c for c in MAJOR_CASES if c[1] == "PyPI"]
    lines = [f"{name}=={version}" for _i, _e, name, version, *_ in pins]
    lines += ["multi==1.4.2", "duo==1.4.2"]
    go_mod = f"module example.com/svc\n\ngo 1.22\n\nrequire {GO_MODULE} v1.2.0\n"
    go_sum = f"{GO_MODULE} v1.2.0 h1:{'A' * 43}=\n{GO_MODULE} v1.2.0/go.mod h1:{'B' * 43}=\n"
    files = {
        "api/requirements.txt": "\n".join(lines) + "\n",
        "svc/go.mod": go_mod,
        "svc/go.sum": go_sum,
        "svc/main.go": "package main\n",
    }
    hits: dict[tuple[str, str, str], list[str]] = {}
    records: dict[str, dict[str, Any]] = {}
    for ident, ecosystem, name, version, fixed, _up, _major in MAJOR_CASES:
        hits[(ecosystem, name, version)] = [ident]
        records[ident] = major_record(ident, ecosystem, name, fixed)
    for ident, name, fixed in MULTI_CASES:
        hits.setdefault(("PyPI", name, "1.4.2"), []).append(ident)
        records[ident] = major_record(ident, "PyPI", name, fixed)
    return files, FakeOsv(hits=hits, records=records)


class UpgradeMajorAC01Test(AuditTestCase):
    """AUDIT-MAJOR-AC01: `upgrade_major` on advisories and `packages[]` rows."""

    def payload(self) -> dict[str, Any]:
        """Runs `specone audit --json` on the AC01 project."""
        files, fake = major_project()
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
        self.assertEqual(code, 0, err)
        return dict(json.loads(out))

    def test_AUDIT_MAJOR_AC01_advisories_mark_major_jumps(self) -> None:
        # AUDIT-MAJOR-AC01: false, true, true, false, false (Go v prefix), null.
        payload = self.payload()
        by_id = {a["id"]: a for a in payload["advisories"]}
        for ident, _eco, name, _version, _fixed, upgrade, major in MAJOR_CASES:
            with self.subTest(package=name):
                self.assertIn(ident, by_id, f"no advisory for {name}")
                item = by_id[ident]
                self.assertEqual(item["upgrade_to"], upgrade)
                self.assertIn("upgrade_major", item, "advisory has no upgrade_major")
                self.assertIs(item["upgrade_major"], major)

    def test_AUDIT_MAJOR_AC01_two_advisory_package_row_is_major(self) -> None:
        # AUDIT-MAJOR-AC01: the row's own version and upgrade_to (1.4.2 -> 2.0.0) give true.
        payload = self.payload()
        rows = {(r["name"], r["version"]): r for r in payload["packages"]}
        multi = rows[("multi", "1.4.2")]
        self.assertEqual(multi["advisories"], ["MAJ-2099-7", "MAJ-2099-8"])
        self.assertEqual(multi["upgrade_to"], "2.0.0")
        self.assertIn("upgrade_major", multi, "packages[] row has no upgrade_major")
        self.assertIs(multi["upgrade_major"], True)
        self.assertIs(rows[("duo", "1.4.2")]["upgrade_major"], False)
        self.assertIsNone(rows[("echo", "1.4.2")]["upgrade_major"])  # upgrade_to null
        for row in payload["packages"]:
            with self.subTest(row=row["name"]):
                self.assertIn("upgrade_major", row)

    def test_AUDIT_MAJOR_AC01_payload_matches_schema_with_required_field(self) -> None:
        # AUDIT-MAJOR-AC01 (Constraints): required boolean-or-null on advisories and rows.
        schema = load_schema("audit-1")
        for key in ("advisories", "packages"):
            with self.subTest(key=key):
                items = schema["properties"][key]["items"]
                self.assertIn("upgrade_major", items["properties"], f"{key}: not in the schema")
                self.assertIn("upgrade_major", items["required"], f"{key}: not required")
                kinds = items["properties"]["upgrade_major"]["type"]
                self.assertEqual(sorted(kinds), ["boolean", "null"])
        payload = self.payload()
        self.assertEqual(check(payload, schema), [])
        self.assertEqual(payload["schema"], "specone.audit/1")

    def test_AUDIT_MAJOR_AC01_text_marks_major_upgrade_lines(self) -> None:
        # AUDIT-MAJOR-AC01: `(major)` on each upgrade line whose upgrade_major is true.
        files, fake = major_project()
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, files), fake=fake)
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        self.assertIn("upgrade multi 1.4.2 to 2.0.0 (fixes 2) (major)", lines)
        self.assertIn("upgrade duo 1.4.2 to 1.4.4 (fixes 2)", lines)

    def test_AUDIT_MAJOR_AC01_major_rule_edge_cases(self) -> None:
        # AUDIT-MAJOR-AC01 (Constraints): a missing number counts as 0; 0.0.x is
        # not marked; versions that cannot be compared give null.
        mod = audit()
        cases = [
            ("1", ["2.0"], "2.0", True),
            ("0", ["0.1"], "0.1", True),
            ("0.0.1", ["0.0.2"], "0.0.2", False),
            ("1.0+local", ["2.0.0"], None, None),
        ]
        for version, fixed, upgrade, major in cases:
            with self.subTest(version=version, fixed=fixed):
                record = major_record("MAJ-2099-11", "PyPI", "kilo", fixed)
                item = mod.advisory(record, mod.Query("PyPI", "kilo", version))
                self.assertEqual(item["upgrade_to"], upgrade)
                self.assertIn("upgrade_major", item, "advisory has no upgrade_major")
                self.assertIs(item["upgrade_major"], major)

    def test_AUDIT_MAJOR_AC01_row_uses_own_version_and_upgrade_to(self) -> None:
        # AUDIT-MAJOR-AC01 (Constraints): the row's flag comes from its own version
        # and upgrade_to, not from its advisories' flags; null when upgrade_to is null.
        mod = audit()

        def adv(
            ident: str, version: str, upgrade: str | None, major: bool | None
        ) -> dict[str, Any]:
            return {
                "id": ident,
                "package": "lima",
                "ecosystem": "npm",
                "version": version,
                "fixed": [upgrade] if upgrade else [],
                "upgrade_to": upgrade,
                "upgrade_major": major,
            }

        rows = mod.packages(
            [adv("A-1", "1.4.2", "1.4.3", False), adv("A-2", "1.4.2", "2.0.0", True)]
        )
        self.assertIs(rows[0].get("upgrade_major", "missing"), True)
        rows = mod.packages(
            [adv("A-1", "1.4.2", "1.4.3", False), adv("A-2", "1.4.2", "1.5.0", False)]
        )
        self.assertIs(rows[0].get("upgrade_major", "missing"), False)
        rows = mod.packages([adv("A-1", "1.4.2", "2.0.0", True), adv("A-3", "1.4.2", None, None)])
        self.assertIsNone(rows[0].get("upgrade_major", "missing"))
        # flags on the advisories are ignored: the row works its own out
        rows = mod.packages([adv("A-1", "0.4.2", "0.5.0", False)])
        self.assertIs(rows[0].get("upgrade_major", "missing"), True)


REPO = Path(__file__).resolve().parents[3]
SECURITY_DOC = REPO / "docs" / "security.md"


class SecurityDocAC03Test(unittest.TestCase):
    """AUDIT-MAJOR-AC03: `docs/security.md` with the CI recipe, linked from docs/README.md."""

    def doc(self) -> str:
        """Reads `docs/security.md`, or fails when it is missing."""
        if not SECURITY_DOC.is_file():
            self.fail("docs/security.md missing")
        return SECURITY_DOC.read_text(encoding="utf-8")

    def workflow(self) -> str:
        """Gives the fenced YAML block that runs on pull requests."""
        blocks = re.findall(r"```ya?ml\n(.*?)```", self.doc(), flags=re.DOTALL)
        found = [b for b in blocks if "pull_request" in b]
        if not found:
            self.fail("docs/security.md has no YAML recipe that runs on pull_request")
        return str(found[0])

    def test_AUDIT_MAJOR_AC03_says_what_the_audit_checks(self) -> None:
        # AUDIT-MAJOR-AC03: for npm and Python every locked package with an npm
        # v2/v3 package-lock.json, uv.lock or poetry.lock, else direct
        # dependencies only; every go.mod require line for Go; against OSV;
        # what upgrade_major means.
        text = re.sub(r"\s+", " ", self.doc())  # facts, not layout
        for needle in (
            "specone audit",
            "direct dependencies",
            "Python",
            "npm",
            "go.mod",
            "package-lock.json",
            "uv.lock",
            "poetry.lock",
            # AUDIT-MAJOR-AC03 (reworded 2026-12-19): each lockfile whose
            # dependencies the audit reads is named on the page.
            "pnpm-lock.yaml",
            "yarn.lock",
            "pdm.lock",
            "Pipfile.lock",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        flat_checks = re.sub(r"\s+", " ", text)
        self.assertRegex(flat_checks, r"(?i)every locked package")
        self.assertRegex(flat_checks, r"(?i)npm v2 or v3 `package-lock\.json`")
        self.assertRegex(
            flat_checks, r"(?i)any other lockfile, or none, only the direct dependencies"
        )
        self.assertIn("require", text)
        self.assertIn("OSV", text)
        self.assertIn("upgrade_major", text)
        # What upgrade_major means: the first number changes, or both versions
        # start with 0 and the second number changes; null without upgrade_to or
        # when the versions cannot be compared.
        flat = re.sub(r"\s+", " ", text)
        self.assertRegex(flat, r"(?i)first (version )?number changes")
        self.assertRegex(flat, r"(?i)both versions start with `?0`?")
        self.assertRegex(flat, r"(?i)second number changes")
        self.assertRegex(flat, r"(?i)`null`[^.]{0,20}no `upgrade_to`")
        self.assertRegex(flat, r"(?i)cannot be compared")

    def test_AUDIT_MAJOR_AC03_ci_recipe_runs_audit_and_uploads_sarif(self) -> None:
        # AUDIT-MAJOR-AC03 (Constraints): pinned pip install on setup-python,
        # `[]` on stdin to `specone audit --sarif <path> --input -`, SARIF upload
        # with the permission it needs; no uv.
        yaml = self.workflow()
        self.assertIn("actions/setup-python", yaml)
        self.assertRegex(
            yaml,
            r"pip install \"?git\+https://github\.com/visieai/specone\.git@"
            r"(<tag>|v\d+\.\d+\.\d+)#subdirectory=plugin/cli",
        )
        self.assertRegex(yaml, r"specone audit --sarif \S+ --input -")
        self.assertIn("[]", yaml)
        self.assertIn("github/codeql-action/upload-sarif", yaml)
        self.assertIn("security-events: write", yaml)
        self.assertNotRegex(yaml, r"\buvx?\b")

    def test_AUDIT_MAJOR_AC03_says_when_the_job_fails(self) -> None:
        # AUDIT-MAJOR-AC03: advisories do not fail the job (exit 0, Security tab);
        # OSV unreachable fails it (exit 1).
        text = self.doc()
        self.assertRegex(text, r"(?i)(does not|doesn't|never) fail")
        self.assertRegex(text, r"(?i)exits? (with )?(code )?`?0`?")
        self.assertRegex(text, r"(?i)exits? (with )?(code )?`?1`?")
        self.assertIn("Security tab", text)
        self.assertRegex(text, r"(?i)OSV[^.]*(cannot be reached|unreachable|can't be reached)")

    def test_AUDIT_MAJOR_AC04_upload_skipped_on_dependabot_pull_requests(self) -> None:
        # AUDIT-MAJOR-AC04: the upload step's `if:` also requires the actor is not
        # dependabot[bot]; the audit step has no such condition; the notes say so.
        yaml = self.workflow()
        steps = re.split(r"\n\s*- ", yaml)
        upload = [st for st in steps if "upload-sarif" in st]
        audit = [st for st in steps if "specone audit" in st]
        self.assertTrue(upload and audit)
        # Layout-free: a one-line `if:` and a folded `if: >-` block are the same
        # condition, so whitespace and the fold marker are normalized first.
        step = re.sub(r"\s+", " ", upload[0]).replace(">-", "")
        self.assertIn("if:", step)
        self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", step)
        self.assertIn("github.actor != 'dependabot[bot]'", step)
        self.assertNotIn("dependabot", audit[0])
        notes = re.sub(r"\s+", " ", self.doc().split("## When the job fails", 1)[-1])
        dependabot = [line for line in notes.split(" - ") if "Dependabot" in line]
        self.assertEqual(len(dependabot), 1)
        self.assertRegex(dependabot[0], r"(?i)read-only")
        self.assertRegex(dependabot[0], r"(?i)skips the upload")
        self.assertRegex(dependabot[0], r"(?i)audit still runs")

    def test_AUDIT_MAJOR_AC03_docs_readme_links_the_page(self) -> None:
        # AUDIT-MAJOR-AC03: docs/README.md links security.md.
        index = (REPO / "docs" / "README.md").read_text(encoding="utf-8")
        self.assertRegex(index, r"\]\((\./)?security\.md\)")


# --- AUDIT-TRANSITIVE: locked packages pulled in by direct dependencies --------------
# Made-up advisories (like every record in osv_records.py).


def tarball(name: str, version: str) -> str:
    """Builds an npm registry tarball URL for a lock entry."""
    return f"https://registry.npmjs.org/{name}/-/{name}-{version}.tgz"


def npm_entry(name: str, version: str, **deps: Any) -> dict[str, Any]:
    """Builds a registry `packages` entry of a v2/v3 package-lock.json."""
    entry: dict[str, Any] = {"version": version, "resolved": tarball(name, version)}
    entry.update(deps)
    return entry


def npm_lock(version: int) -> str:
    """Builds the AUDIT-TRANSITIVE-AC01 `web/package-lock.json` (v2 or v3).

    express pulls in qs 6.10.0, body-parser (with its own nested qs 6.11.0),
    cookie, debug (also direct), a git package and a linked package;
    cookie-parser pulls in cookie too; `orphan` is reached by nothing.
    """
    packages: dict[str, Any] = {
        "": {
            "name": "web",
            "version": "1.0.0",
            "dependencies": {
                "express": "^4.18.0",
                "cookie-parser": "^1.4.0",
                "debug": "^2.6.0",
            },
        },
        "node_modules/express": npm_entry(
            "express",
            "4.18.2",
            dependencies={
                "body-parser": "1.20.0",
                "cookie": "0.4.1",
                "debug": "2.6.9",
                "gitdep": "github:acme/gitdep",
                "localdep": "file:../localdep",
                "qs": "6.10.0",
            },
        ),
        "node_modules/body-parser": npm_entry(
            "body-parser", "1.20.0", dependencies={"qs": "6.11.0"}
        ),
        "node_modules/body-parser/node_modules/qs": npm_entry("qs", "6.11.0"),
        "node_modules/qs": npm_entry("qs", "6.10.0"),
        "node_modules/cookie-parser": npm_entry(
            "cookie-parser", "1.4.6", dependencies={"cookie": "0.4.1"}
        ),
        "node_modules/cookie": npm_entry("cookie", "0.4.1"),
        "node_modules/debug": npm_entry("debug", "2.6.9"),
        "node_modules/gitdep": {
            "version": "1.0.0",
            "resolved": "git+ssh://git@github.com/acme/gitdep.git#abc123",
        },
        "node_modules/localdep": {"resolved": "../localdep", "link": True},
        "../localdep": {"name": "localdep", "version": "1.0.0"},
        "node_modules/orphan": npm_entry("orphan", "1.0.0"),
    }
    data: dict[str, Any] = {"name": "web", "lockfileVersion": version, "packages": packages}
    if version == 2:
        data["dependencies"] = {}  # the v1 section v2 keeps; the tree comes from `packages`
    return json.dumps(data, indent=2) + "\n"


NPM_PACKAGE_JSON = (
    '{"name": "web", "dependencies": {"express": "^4.18.0", '
    '"cookie-parser": "^1.4.0", "debug": "^2.6.0"}}\n'
)
NPM_DIRECT = {
    ("npm", "express", "4.18.2"),
    ("npm", "cookie-parser", "1.4.6"),
    ("npm", "debug", "2.6.9"),
}
NPM_TRANSITIVE = {
    ("npm", "body-parser", "1.20.0"): ["express"],
    ("npm", "qs", "6.10.0"): ["express"],
    ("npm", "qs", "6.11.0"): ["express"],
    ("npm", "cookie", "0.4.1"): ["cookie-parser", "express"],
}

UV_PYPROJECT = (
    '[project]\nname = "api"\nversion = "0.1.0"\ndependencies = ["fastapi>=0.100", "httpx>=0.27"]\n'
)
UV_LOCK = """version = 1
requires-python = ">=3.11"

[[package]]
name = "api"
version = "0.1.0"
source = { editable = "." }
dependencies = [{ name = "fastapi" }, { name = "httpx" }]

[[package]]
name = "fastapi"
version = "0.110.0"
source = { registry = "https://pypi.org/simple" }
dependencies = [{ name = "starlette" }, { name = "pydantic" }]

[[package]]
name = "starlette"
version = "0.36.3"
source = { registry = "https://pypi.org/simple" }
dependencies = [{ name = "anyio" }]

[[package]]
name = "pydantic"
version = "2.6.0"
source = { registry = "https://pypi.org/simple" }
dependencies = [{ name = "Pydantic_Core" }]

[[package]]
name = "pydantic-core"
version = "2.16.1"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "anyio"
version = "4.2.0"
source = { registry = "https://pypi.org/simple" }
dependencies = [{ name = "localpkg" }, { name = "gitpkg" }]

[[package]]
name = "localpkg"
version = "0.1.0"
source = { directory = "../localpkg" }

[[package]]
name = "gitpkg"
version = "1.0.0"
source = { git = "https://github.com/acme/gitpkg?rev=abc#abc123" }

[[package]]
name = "httpx"
version = "0.27.0"
source = { registry = "https://pypi.org/simple" }
dependencies = [{ name = "anyio" }]

[[package]]
name = "orphan"
version = "1.0.0"
source = { registry = "https://pypi.org/simple" }
"""
UV_DIRECT = {("PyPI", "fastapi", "0.110.0"), ("PyPI", "httpx", "0.27.0")}
UV_TRANSITIVE = {
    ("PyPI", "starlette", "0.36.3"): ["fastapi"],
    ("PyPI", "pydantic", "2.6.0"): ["fastapi"],
    ("PyPI", "pydantic-core", "2.16.1"): ["fastapi"],
    ("PyPI", "anyio", "4.2.0"): ["fastapi", "httpx"],
}

POETRY_PYPROJECT = (
    '[tool.poetry]\nname = "svc"\nversion = "0.1.0"\n\n'
    '[tool.poetry.dependencies]\npython = "^3.11"\nrequests = "^2.31"\n'
)
POETRY_LOCK = """[[package]]
name = "requests"
version = "2.31.0"
optional = false
python-versions = ">=3.7"

[package.dependencies]
certifi = ">=2017.4.17"
urllib3 = ">=1.21.1,<3"

[[package]]
name = "certifi"
version = "2023.7.22"
optional = false
python-versions = ">=3.6"

[package.dependencies]
gitthing = "*"

[[package]]
name = "urllib3"
version = "1.26.0"
optional = false
python-versions = ">=3.7"

[[package]]
name = "gitthing"
version = "1.0.0"
optional = false
python-versions = "*"

[package.source]
type = "git"
url = "https://github.com/acme/gitthing.git"
reference = "main"
resolved_reference = "abc123"

[[package]]
name = "orphan"
version = "1.0.0"
optional = false
python-versions = "*"

[metadata]
lock-version = "2.0"
python-versions = "^3.11"
content-hash = "0"
"""
POETRY_DIRECT = {("PyPI", "requests", "2.31.0")}
POETRY_TRANSITIVE = {
    ("PyPI", "certifi", "2023.7.22"): ["requests"],
    ("PyPI", "urllib3", "1.26.0"): ["requests"],
}
NEVER_SENT = ("orphan", "gitdep", "localdep", "localpkg", "gitpkg", "gitthing", "web", "api", "svc")


def transitive_project(npm_version: int = 3) -> dict[str, str]:
    """Builds the AUDIT-TRANSITIVE-AC01 project: npm, uv and Poetry apps."""
    return {
        "web/package.json": NPM_PACKAGE_JSON,
        "web/package-lock.json": npm_lock(npm_version),
        "api/pyproject.toml": UV_PYPROJECT,
        "api/uv.lock": UV_LOCK,
        "svc/pyproject.toml": POETRY_PYPROJECT,
        "svc/poetry.lock": POETRY_LOCK,
    }


def hit_id(key: tuple[str, str, str]) -> str:
    """Names the made-up advisory for one package version."""
    _eco, name, version = key
    return f"TRN-2099-{name.replace('/', '-')}-{version}"


def fake_for(keys: Any) -> FakeOsv:
    """Builds a fake OSV with one made-up advisory per package version."""
    hits: dict[tuple[str, str, str], list[str]] = {}
    records: dict[str, dict[str, Any]] = {}
    for key in keys:
        ident = hit_id(key)
        hits[key] = [ident]
        records[ident] = major_record(ident, key[0], key[1], [])
    return FakeOsv(hits=hits, records=records)


def sent_keys(fake: FakeOsv) -> set[tuple[str, str, str]]:
    """Lists every package `(ecosystem, name, version)` sent to the fake OSV.

    The Go standard library query each Go app adds (AUDIT-GO-STDLIB-AC01) is
    left out: these tests name packages, and `test_audit_go_stdlib` checks it.
    """
    keys: set[tuple[str, str, str]] = set()
    for body in fake.batch_calls():
        assert isinstance(body, dict)
        for query in body["queries"]:
            package = query["package"]
            if (package["ecosystem"], package["name"]) != ("Go", "stdlib"):
                keys.add((package["ecosystem"], package["name"], query["version"]))
    return keys


class TransitiveAC01Test(AuditTestCase):
    """AUDIT-TRANSITIVE-AC01: locked packages are checked and their parents named."""

    ALL: ClassVar[dict[tuple[str, str, str], list[str]]] = {
        **{k: [] for k in NPM_DIRECT | UV_DIRECT | POETRY_DIRECT},
        **NPM_TRANSITIVE,
        **UV_TRANSITIVE,
        **POETRY_TRANSITIVE,
    }
    TRANSITIVE: ClassVar[dict[tuple[str, str, str], list[str]]] = {
        **NPM_TRANSITIVE,
        **UV_TRANSITIVE,
        **POETRY_TRANSITIVE,
    }
    LOCKS: ClassVar[dict[str, str]] = {
        "npm": "web/package-lock.json",
        "uv": "api/uv.lock",
        "poetry": "svc/poetry.lock",
    }

    def run_json(self, files: Mapping[str, str], fake: FakeOsv) -> dict[str, Any]:
        """Runs `specone audit --json` and returns the payload."""
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
        self.assertEqual(code, 0, err)
        return dict(json.loads(out))

    def test_AUDIT_TRANSITIVE_AC01_locked_registry_packages_sent_to_osv(self) -> None:
        # AUDIT-TRANSITIVE-AC01: npm v2 and v3, uv.lock and poetry.lock: every
        # reachable registry package (nested npm versions each their own query)
        # goes to OSV with the direct ones; `checked` counts them too.
        for version in (2, 3):
            with self.subTest(lockfileVersion=version):
                fake = fake_for(self.ALL)
                payload = self.run_json(transitive_project(version), fake)
                self.assertEqual(sent_keys(fake), set(self.ALL))
                self.assertEqual(payload["checked"], len(self.ALL))

    def test_AUDIT_TRANSITIVE_AC01_non_registry_workspace_untraced_not_sent(self) -> None:
        # AUDIT-TRANSITIVE-AC01 (Constraints): git, path, directory and link
        # entries, the project itself and untraced lock entries are never sent,
        # and a non-registry transitive entry is not listed in `not_checkable`.
        fake = fake_for(self.ALL)
        payload = self.run_json(transitive_project(), fake)
        names = {name for _eco, name, _v in sent_keys(fake)}
        self.assertTrue(names, "nothing was sent to OSV")
        for name in NEVER_SENT:
            with self.subTest(name=name):
                self.assertNotIn(name, names)
        body = json.dumps(fake.batch_calls())
        for leaked in ("github.com/acme", "../localdep", "../localpkg"):
            self.assertNotIn(leaked, body)
        listed = {row["name"] for row in payload["not_checkable"]}
        self.assertEqual(listed & {"gitdep", "localdep", "localpkg", "gitpkg", "gitthing"}, set())
        self.assertIn(("PyPI", "anyio", "4.2.0"), sent_keys(fake))  # the walk reached it

    def test_AUDIT_TRANSITIVE_AC01_advisories_and_rows_carry_transitive_and_via(self) -> None:
        # AUDIT-TRANSITIVE-AC01: `transitive` true with the sorted parent names in
        # `via` for a locked package; false with `via: []` for a direct one.
        payload = self.run_json(transitive_project(), fake_for(self.ALL))
        by_key = {(a["ecosystem"], a["package"], a["version"]): a for a in payload["advisories"]}
        rows = {(r["ecosystem"], r["name"], r["version"]): r for r in payload["packages"]}
        for key, via in self.ALL.items():
            with self.subTest(package=key):
                self.assertIn(key, by_key, f"no advisory for {key}")
                for kind, item in (("advisory", by_key[key]), ("row", rows[key])):
                    self.assertIn("transitive", item, f"{kind} has no transitive")
                    self.assertIn("via", item, f"{kind} has no via")
                    self.assertIs(item["transitive"], key in self.TRANSITIVE)
                    self.assertEqual(item["via"], via)

    def test_AUDIT_TRANSITIVE_AC01_transitive_apps_name_the_lockfile(self) -> None:
        # AUDIT-TRANSITIVE-AC01: a transitive package's `apps[].source` is the
        # lockfile path from the project root and `line` is null; a direct one
        # keeps its manifest line.
        payload = self.run_json(transitive_project(), fake_for(self.ALL))
        by_key = {(a["ecosystem"], a["package"], a["version"]): a for a in payload["advisories"]}
        expected = {
            **{k: ("web", self.LOCKS["npm"]) for k in NPM_TRANSITIVE},
            **{k: ("api", self.LOCKS["uv"]) for k in UV_TRANSITIVE},
            **{k: ("svc", self.LOCKS["poetry"]) for k in POETRY_TRANSITIVE},
        }
        for key, (app, lock) in expected.items():
            with self.subTest(package=key):
                self.assertIn(key, by_key, f"no advisory for {key}")
                self.assertEqual(by_key[key]["apps"], [{"app": app, "source": lock, "line": None}])
        debug = by_key.get(("npm", "debug", "2.6.9"))
        self.assertIsNotNone(debug, "no advisory for the direct debug")
        assert debug is not None
        self.assertEqual([u["source"] for u in debug["apps"]], ["web/package.json"])
        self.assertIsInstance(debug["apps"][0]["line"], int)

    def test_AUDIT_TRANSITIVE_AC01_schema_requires_transitive_and_via(self) -> None:
        # AUDIT-TRANSITIVE-AC01 (Constraints): required on every advisory and
        # `packages[]` row; the payload still matches `specone.audit/1`.
        schema = load_schema("audit-1")
        for key in ("advisories", "packages"):
            with self.subTest(key=key):
                items = schema["properties"][key]["items"]
                for field in ("transitive", "via"):
                    self.assertIn(field, items["properties"], f"{key}.{field} not in the schema")
                    self.assertIn(field, items["required"], f"{key}.{field} not required")
                self.assertEqual(items["properties"]["transitive"]["type"], "boolean")
                self.assertEqual(items["properties"]["via"]["type"], "array")
                self.assertEqual(items["properties"]["via"]["items"]["type"], "string")
        payload = self.run_json(transitive_project(), fake_for(self.ALL))
        self.assertEqual(check(payload, schema), [])
        self.assertEqual(payload["schema"], "specone.audit/1")

    def test_AUDIT_TRANSITIVE_AC01_text_names_parents_and_drops_direct_only(self) -> None:
        # AUDIT-TRANSITIVE-AC01: `(via <names>)` on a transitive advisory line,
        # none on a direct one; every npm and Python app has a supported lock,
        # so "checked direct dependencies only" is left out.
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, transitive_project()), fake=fake_for(self.ALL))
        self.assertEqual(code, 0, err)
        lines = out.splitlines()

        def line_of(key: tuple[str, str, str]) -> str:
            found = [line for line in lines if hit_id(key) in line and "fixed:" in line]
            self.assertEqual(len(found), 1, f"no advisory line for {key}: {out}")
            return found[0]

        self.assertTrue(
            line_of(("npm", "cookie", "0.4.1")).endswith("(via cookie-parser, express)")
        )
        self.assertTrue(line_of(("PyPI", "anyio", "4.2.0")).endswith("(via fastapi, httpx)"))
        self.assertTrue(line_of(("npm", "qs", "6.11.0")).endswith("(via express)"))
        self.assertNotIn("(via", line_of(("npm", "debug", "2.6.9")))
        self.assertIn(f"checked {len(self.ALL)} dependency version(s)", out)
        self.assertNotIn("checked direct dependencies only", out)

    def test_AUDIT_TRANSITIVE_AC01_shared_lock_keeps_each_apps_own_tree(self) -> None:
        # AUDIT-TRANSITIVE-AC01 (Constraints): a shared root lockfile (npm
        # workspaces) never gives an app another app's packages; workspace
        # members are never sent; `via` is the sorted union across apps; a
        # version that is direct in any app is `transitive: false`.
        lock = {
            "name": "mono",
            "lockfileVersion": 3,
            "packages": {
                "": {"name": "mono", "workspaces": ["a", "b"]},
                "a": {"name": "a", "version": "1.0.0", "dependencies": {"left-pad": "^1.3.0"}},
                "b": {
                    "name": "b",
                    "version": "1.0.0",
                    "dependencies": {"is-odd": "^3.0.0", "is-number": "^7.0.0"},
                },
                "node_modules/a": {"resolved": "a", "link": True},
                "node_modules/b": {"resolved": "b", "link": True},
                "node_modules/left-pad": npm_entry(
                    "left-pad", "1.3.0", dependencies={"is-number": "^7.0.0", "ms": "^2.1.0"}
                ),
                "node_modules/is-odd": npm_entry(
                    "is-odd", "3.0.1", dependencies={"is-number": "^6.0.0", "ms": "^2.1.0"}
                ),
                "node_modules/is-odd/node_modules/is-number": npm_entry("is-number", "6.0.0"),
                "node_modules/is-number": npm_entry("is-number", "7.0.0"),
                "node_modules/ms": npm_entry("ms", "2.1.3"),
                "node_modules/kind-of": npm_entry("kind-of", "6.0.3"),
            },
        }
        files = {
            "package-lock.json": json.dumps(lock, indent=2) + "\n",
            "a/package.json": '{"name": "a", "dependencies": {"left-pad": "^1.3.0"}}\n',
            "b/package.json": (
                '{"name": "b", "dependencies": {"is-odd": "^3.0.0", "is-number": "^7.0.0"}}\n'
            ),
        }
        keys = {
            ("npm", "left-pad", "1.3.0"),
            ("npm", "is-odd", "3.0.1"),
            ("npm", "is-number", "7.0.0"),
            ("npm", "is-number", "6.0.0"),
            ("npm", "ms", "2.1.3"),
        }
        fake = fake_for(keys)
        payload = self.run_json(files, fake)
        self.assertEqual(sent_keys(fake), keys)  # never a, b, mono or the untraced kind-of
        by_key = {(a["ecosystem"], a["package"], a["version"]): a for a in payload["advisories"]}
        six = by_key[("npm", "is-number", "6.0.0")]
        self.assertEqual(six.get("via"), ["is-odd"])
        self.assertIs(six.get("transitive"), True)
        self.assertEqual(six["apps"], [{"app": "b", "source": "package-lock.json", "line": None}])
        ms = by_key[("npm", "ms", "2.1.3")]
        self.assertEqual(ms.get("via"), ["is-odd", "left-pad"])
        self.assertEqual({u["app"] for u in ms["apps"]}, {"a", "b"})
        seven = by_key[("npm", "is-number", "7.0.0")]
        self.assertIs(seven.get("transitive"), False)  # direct in b, locked under left-pad in a
        self.assertEqual(
            sorted((u["app"], u["source"]) for u in seven["apps"]),
            [("a", "package-lock.json"), ("b", "b/package.json")],
        )

    def test_AUDIT_TRANSITIVE_AC01_lock_tree_function(self) -> None:
        # AUDIT-TRANSITIVE-AC01: `locks.transitive_packages` returns each
        # reachable registry version with its direct parents.
        from specone.stack import locks

        tree = getattr(locks, "transitive_packages", None)
        self.assertIsNotNone(tree, "locks.transitive_packages is missing")
        assert tree is not None
        got = tree("uv.lock", UV_LOCK, "", {"fastapi", "httpx"})
        self.assertEqual(
            {key: set(parents) for key, parents in got.items()},
            {
                ("starlette", "0.36.3"): {"fastapi"},
                ("pydantic", "2.6.0"): {"fastapi"},
                ("pydantic-core", "2.16.1"): {"fastapi"},
                ("anyio", "4.2.0"): {"fastapi", "httpx"},
            },
        )
        legacy = json.dumps({"lockfileVersion": 1, "dependencies": {"a": {"version": "1.0.0"}}})
        self.assertIsNone(tree("package-lock.json", legacy, "", {"a"}))


class TransitiveAC02Test(AuditTestCase):
    """AUDIT-TRANSITIVE-AC02: npm v1 and pnpm v5 locks or no lock stay direct-only; Go."""

    PNPM_V5_LOCK = """lockfileVersion: 5.4

specifiers:
  lodash: ^4.17.20

dependencies:
  lodash: 4.17.20

packages:

  /lodash/4.17.20:
    resolution: {integrity: sha512-AAAA}
    dependencies:
      ms: 2.1.3
    dev: false

  /ms/2.1.3:
    resolution: {integrity: sha512-BBBB}
    dev: false
"""
    NPM_V1_LOCK = json.dumps(
        {
            "name": "web",
            "lockfileVersion": 1,
            "dependencies": {
                "lodash": {"version": "4.17.20", "requires": {"ms": "^2.1.3"}},
                "ms": {"version": "2.1.3"},
            },
        }
    )
    PACKAGE_JSON = '{"name": "web", "dependencies": {"lodash": "^4.17.20"}}\n'
    LODASH = ("npm", "lodash", "4.17.20")
    REQUESTS = ("PyPI", "requests", "2.19.0")
    CASES: ClassVar[dict[str, tuple[dict[str, str], tuple[str, str, str]]]] = {
        "pnpm v5": ({"web/package.json": PACKAGE_JSON, "web/pnpm-lock.yaml": PNPM_V5_LOCK}, LODASH),
        "npm v1": (
            {"web/package.json": PACKAGE_JSON, "web/package-lock.json": NPM_V1_LOCK},
            LODASH,
        ),
        "python no lock": ({"api/requirements.txt": "requests==2.19.0\n"}, REQUESTS),
        "npm no lock": (
            {"web/package.json": '{"name": "web", "dependencies": {"lodash": "4.17.20"}}\n'},
            LODASH,
        ),
    }

    def test_AUDIT_TRANSITIVE_AC02_other_locks_check_direct_only(self) -> None:
        # AUDIT-TRANSITIVE-AC02: an npm v1 lock, a pnpm lockfileVersion below 6,
        # or no lockfile (npm or Python): only the direct dependency is sent;
        # its advisory and row have `transitive: false` and `via: []`.
        for case, (files, direct) in self.CASES.items():
            with self.subTest(case=case):
                locked_only = "ms" if direct[0] == "npm" else "urllib3"
                fake = fake_for({direct})
                with temp_dir() as tmp:
                    code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
                self.assertEqual(code, 0, err)
                payload = json.loads(out)
                self.assertEqual(sent_keys(fake), {direct})
                self.assertNotIn(locked_only, {name for _e, name, _v in sent_keys(fake)})
                self.assertEqual(payload["checked"], 1)
                items = payload["advisories"] + payload["packages"]
                self.assertEqual(len(items), 2)
                for item in items:
                    self.assertIs(item.get("transitive", "missing"), False)
                    self.assertEqual(item.get("via", "missing"), [])
                self.assertEqual(check(payload, load_schema("audit-1")), [])
        from specone.stack import locks

        # AUDIT-TRANSITIVE-AC02: a pnpm lockfileVersion below 6 gives no tree.
        self.assertIsNone(
            locks.transitive_packages("pnpm-lock.yaml", self.PNPM_V5_LOCK, ".", {"lodash"})
        )

    def test_AUDIT_TRANSITIVE_AC02_direct_only_line_kept_by_todays_rule(self) -> None:
        # AUDIT-TRANSITIVE-AC02: the line "checked direct dependencies only" is
        # printed when an npm or Python app has no supported lock, also next to
        # an app that has one; no `(via` on a direct advisory line.
        for case, (files, direct) in self.CASES.items():
            with self.subTest(case=case):
                with temp_dir() as tmp:
                    code, out, err = self.cli(write(tmp, files), fake=fake_for({direct}))
                self.assertEqual(code, 0, err)
                self.assertIn("checked direct dependencies only", out)
                self.assertNotIn("(via", out)
        mixed = {
            "web/package.json": NPM_PACKAGE_JSON,
            "web/package-lock.json": npm_lock(3),
            "api/requirements.txt": "requests==2.19.0\n",
        }
        keys = {*NPM_DIRECT, *NPM_TRANSITIVE, self.REQUESTS}
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, mixed), fake=fake_for(keys))
        self.assertEqual(code, 0, err)
        self.assertIn("checked direct dependencies only", out)
        self.assertIn(f"checked {len(keys)} dependency version(s)", out)  # tree still checked

    def test_AUDIT_TRANSITIVE_AC02_go_indirect_is_transitive_without_via(self) -> None:
        # AUDIT-TRANSITIVE-AC02: with no `go` tool on PATH, every go.mod `require`
        # is checked as before; a `// indirect` module has `transitive: true`,
        # `via: []`; the others `transitive: false`, `via: []`; sources stay
        # go.mod lines; `warnings` gets one `go_graph_unavailable` naming the app.
        direct, indirect = "github.com/golf/direct", "github.com/golf/indirect"
        go_mod = (
            "module example.com/svc\n"  # 1
            "\n"  # 2
            "go 1.22\n"  # 3
            "\n"  # 4
            "require (\n"  # 5
            f"\t{direct} v1.2.0\n"  # 6
            f"\t{indirect} v1.0.0 // indirect\n"  # 7
            ")\n"  # 8
        )
        go_sum = (
            f"{direct} v1.2.0 h1:{'A' * 43}=\n"
            f"{direct} v1.2.0/go.mod h1:{'B' * 43}=\n"
            f"{indirect} v1.0.0 h1:{'C' * 43}=\n"
            f"{indirect} v1.0.0/go.mod h1:{'D' * 43}=\n"
        )
        files = {"svc/go.mod": go_mod, "svc/go.sum": go_sum, "svc/main.go": "package main\n"}
        keys = {("Go", direct, "v1.2.0"), ("Go", indirect, "v1.0.0")}
        fake = fake_for(keys)
        go = FakeGo(error=FileNotFoundError(2, "No such file or directory", "go"))
        with temp_dir() as tmp, go_tool(go, present=False):
            code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(sent_keys(fake), keys)
        self.assertEqual(payload["checked"], 3)  # + one Go stdlib query (AUDIT-GO-STDLIB-AC01)
        by_name = {a["package"]: a for a in payload["advisories"]}
        rows = {r["name"]: r for r in payload["packages"]}
        for name, transitive, line in ((direct, False, 6), (indirect, True, 7)):
            with self.subTest(module=name):
                for item in (by_name[name], rows[name]):
                    self.assertIs(item.get("transitive", "missing"), transitive)
                    self.assertEqual(item.get("via", "missing"), [])
                self.assertEqual(
                    by_name[name]["apps"], [{"app": "svc", "source": "svc/go.mod", "line": line}]
                )
        graph = [w for w in payload["warnings"] if w.get("code") == "go_graph_unavailable"]
        self.assertEqual(len(graph), 1, f"no go_graph_unavailable warning: {payload['warnings']}")
        self.assertIn("svc", json.dumps(graph[0]))
        self.assertEqual(check(payload, load_schema("audit-1")), [])


# --- AUDIT-TRANSITIVE fixes: unreadable trees, uv extras, work cap ------------------

UV_EXTRAS_PYPROJECT = (
    '[project]\nname = "api"\nversion = "0.1.0"\ndependencies = ["fastapi[standard]>=0.100"]\n'
)
UV_EXTRAS_LOCK = """version = 1
requires-python = ">=3.11"

[[package]]
name = "api"
version = "0.1.0"
source = { virtual = "." }
dependencies = [{ name = "fastapi", extra = ["standard"] }]

[[package]]
name = "fastapi"
version = "0.110.0"
source = { registry = "https://pypi.org/simple" }
dependencies = [{ name = "starlette" }, { name = "xpkg", extra = ["e"] }]

[package.optional-dependencies]
standard = [{ name = "uvicorn" }]
all = [{ name = "ujson" }]

[[package]]
name = "starlette"
version = "0.36.3"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "xpkg"
version = "1.0.0"
source = { registry = "https://pypi.org/simple" }

[package.optional-dependencies]
e = [{ name = "ypkg" }]
f = [{ name = "zpkg" }]

[[package]]
name = "uvicorn"
version = "0.27.0"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "ujson"
version = "5.9.0"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "ypkg"
version = "2.0.0"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "zpkg"
version = "3.0.0"
source = { registry = "https://pypi.org/simple" }
"""


def web_only() -> dict[str, str]:
    """The npm app of the AUDIT-TRANSITIVE-AC01 project alone."""
    return {"web/package.json": NPM_PACKAGE_JSON, "web/package-lock.json": npm_lock(3)}


def uv_only() -> dict[str, str]:
    """The uv app of the AUDIT-TRANSITIVE-AC01 project alone."""
    return {"api/pyproject.toml": UV_PYPROJECT, "api/uv.lock": UV_LOCK}


class TransitiveFixAC01Test(AuditTestCase):
    """AUDIT-TRANSITIVE-AC01: unreadable or too big trees warn; uv extras are followed."""

    CASES: ClassVar[dict[str, tuple[str, set[tuple[str, str, str]], set[Any]]]] = {
        "npm": ("web/package-lock.json", NPM_DIRECT, set(NPM_TRANSITIVE)),
        "uv": ("api/uv.lock", UV_DIRECT, set(UV_TRANSITIVE)),
    }

    def files_for(self, case: str) -> dict[str, str]:
        """Gives the one-app project of a case."""
        return web_only() if case == "npm" else uv_only()

    def assert_direct_only_with_warning(
        self, case: str, files: dict[str, str], patcher: Any
    ) -> None:
        """Runs JSON and text audits under `patcher`; checks direct-only plus the warning."""
        lock, direct, transitive = self.CASES[case]
        fake = fake_for(direct | transitive)
        with temp_dir() as tmp:
            write(tmp, files)
            with patcher():
                code, out, err = self.cli(tmp, "--json", fake=fake)
            self.assertEqual(code, 0, err)
            payload = json.loads(out)
            self.assertEqual(sent_keys(fake), direct, "the app is not direct-only")
            self.assertEqual(payload["checked"], len(direct))
            warnings = [w for w in payload["warnings"] if w.get("code") == "lock_tree_unreadable"]
            self.assertEqual(
                len(warnings), 1, f"no lock_tree_unreadable warning: {payload['warnings']}"
            )
            self.assertIn(lock, warnings[0]["message"])
            self.assertEqual(check(payload, load_schema("audit-1")), [])
            with patcher():
                code, text, err = self.cli(tmp, fake=fake_for(direct))
        self.assertEqual(code, 0, err)
        self.assertIn("checked direct dependencies only", text)
        self.assertIn("lock_tree_unreadable", text)
        self.assertNotIn("(via", text)

    def test_AUDIT_TRANSITIVE_AC01_unreadable_tree_warns_and_stays_direct_only(self) -> None:
        # AUDIT-TRANSITIVE-AC01 (fix F1): a supported lockfile whose tree cannot
        # be walked keeps the direct-only path for that app, adds a
        # `lock_tree_unreadable` warning naming the lockfile, and prints the
        # direct-only line.
        module = audit()
        self.assertTrue(hasattr(module, "transitive_packages"))

        def broken(*_args: Any, **_kwargs: Any) -> Any:
            raise ValueError("tree shape not walkable")

        for case in self.CASES:
            with self.subTest(case=case):
                self.assert_direct_only_with_warning(
                    case,
                    self.files_for(case),
                    lambda: mock.patch.object(module, "transitive_packages", broken),
                )

    def test_AUDIT_TRANSITIVE_AC01_walk_over_cap_is_unreadable_tree(self) -> None:
        # AUDIT-TRANSITIVE-AC01 (fix F5): a lockfile whose walk needs more than
        # `LOCK_TREE_MAX_EDGES` edges is treated like an unreadable tree.
        from specone.stack import locks

        self.assertTrue(
            hasattr(locks, "LOCK_TREE_MAX_EDGES"), "locks.LOCK_TREE_MAX_EDGES is missing"
        )
        for case in self.CASES:
            with self.subTest(case=case):
                self.assert_direct_only_with_warning(
                    case,
                    self.files_for(case),
                    lambda: mock.patch.object(locks, "LOCK_TREE_MAX_EDGES", 5),
                )

    def test_AUDIT_TRANSITIVE_AC01_shared_big_subtree_is_complete(self) -> None:
        # AUDIT-TRANSITIVE-AC01 (fix F5): many direct dependencies sharing one
        # big subtree still give every package with all its parents.
        from specone.stack import locks

        direct = [f"d{i:02d}" for i in range(40)]
        chain = ["core", *[f"c{i:03d}" for i in range(150)]]
        packages: dict[str, Any] = {
            "": {"name": "web", "dependencies": {d: "^1.0.0" for d in direct}},
        }
        for d in direct:
            packages[f"node_modules/{d}"] = npm_entry(d, "1.0.0", dependencies={"core": "^1.0.0"})
        for here, after in zip(chain, [*chain[1:], None], strict=True):
            deps = {"dependencies": {after: "^1.0.0"}} if after else {}
            packages[f"node_modules/{here}"] = npm_entry(here, "1.0.0", **deps)
        text = json.dumps({"name": "web", "lockfileVersion": 3, "packages": packages})
        got = locks.transitive_packages("package-lock.json", text, "", set(direct))
        self.assertIsNotNone(got)
        assert got is not None
        self.assertEqual(
            {key: set(parents) for key, parents in got.items()},
            {(name, "1.0.0"): set(direct) for name in chain},
        )

    def test_AUDIT_TRANSITIVE_AC01_uv_extras_stay_with_their_workspace_member(self) -> None:
        # AUDIT-TRANSITIVE-AC01 (Constraints): in a shared uv workspace lock,
        # extras one member requests never add packages to another member's tree.
        from specone.stack import locks

        lock = "\n".join(
            [
                "version = 1",
                "[[package]]",
                'name = "api"',
                'version = "0.1.0"',
                'source = { editable = "api" }',
                'dependencies = [{ name = "fastapi", extra = ["standard"] }]',
                "[[package]]",
                'name = "web"',
                'version = "0.1.0"',
                'source = { editable = "web" }',
                'dependencies = [{ name = "fastapi" }]',
                "[[package]]",
                'name = "fastapi"',
                'version = "0.110.0"',
                'source = { registry = "https://pypi.org/simple" }',
                'dependencies = [{ name = "starlette" }]',
                "[package.optional-dependencies]",
                'standard = [{ name = "uvicorn" }]',
                "[[package]]",
                'name = "starlette"',
                'version = "0.36.0"',
                'source = { registry = "https://pypi.org/simple" }',
                "[[package]]",
                'name = "uvicorn"',
                'version = "0.27.0"',
                'source = { registry = "https://pypi.org/simple" }',
                "",
            ]
        )
        web = locks.transitive_packages("uv.lock", lock, "web", {"fastapi"})
        api = locks.transitive_packages("uv.lock", lock, "api", {"fastapi"})
        assert web is not None and api is not None
        self.assertEqual(web, {("starlette", "0.36.0"): {"fastapi"}})
        self.assertEqual(
            api,
            {("starlette", "0.36.0"): {"fastapi"}, ("uvicorn", "0.27.0"): {"fastapi"}},
        )

    def test_AUDIT_TRANSITIVE_AC01_uv_requested_extras_followed(self) -> None:
        # AUDIT-TRANSITIVE-AC01 (fix F3): a uv.lock extra the project requests
        # (`fastapi[standard]`) pulls in its optional dependencies (uvicorn,
        # via fastapi); an extra nobody requests (`all`: ujson) does not; an
        # extra requested on a transitive edge (`xpkg[e]`) is followed too.
        files = {"api/pyproject.toml": UV_EXTRAS_PYPROJECT, "api/uv.lock": UV_EXTRAS_LOCK}
        expected = {
            ("PyPI", "fastapi", "0.110.0"),
            ("PyPI", "starlette", "0.36.3"),
            ("PyPI", "xpkg", "1.0.0"),
            ("PyPI", "uvicorn", "0.27.0"),
            ("PyPI", "ypkg", "2.0.0"),
        }
        fake = fake_for(expected | {("PyPI", "ujson", "5.9.0"), ("PyPI", "zpkg", "3.0.0")})
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        sent = sent_keys(fake)
        self.assertIn(("PyPI", "uvicorn", "0.27.0"), sent, "requested extra not followed")
        self.assertIn(("PyPI", "ypkg", "2.0.0"), sent, "extra on a transitive edge not followed")
        self.assertNotIn(("PyPI", "ujson", "5.9.0"), sent, "unrequested extra followed")
        self.assertNotIn(("PyPI", "zpkg", "3.0.0"), sent, "unrequested extra followed")
        self.assertEqual(sent, expected)
        by_name = {a["package"]: a for a in payload["advisories"]}
        for name in ("uvicorn", "ypkg"):
            with self.subTest(package=name):
                self.assertIs(by_name[name].get("transitive"), True)
                self.assertEqual(by_name[name].get("via"), ["fastapi"])


# --- AUDIT-TRANSITIVE extension: pnpm, yarn, PDM, Pipfile.lock and Go parents -------
# Each Node lockfile locks the AC01 npm tree: express and cookie-parser are
# direct; express pulls in body-parser (with its own qs 6.11.0), qs 6.10.0,
# cookie and a git package; cookie-parser pulls in cookie; `orphan` is reached
# by nothing; `shared` is a workspace (or `file:`) entry.

NODE_PACKAGE_JSON = (
    '{"name": "web", "dependencies": {"express": "^4.18.0", '
    '"cookie-parser": "^1.4.0", "shared": "workspace:*"}}\n'
)
NODE_DIRECT = {("npm", "express", "4.18.2"), ("npm", "cookie-parser", "1.4.6")}
NODE_NEVER_SENT = ("orphan", "gitdep", "shared", "localdep", "web")
NODE_PY_LEAKS = ("github.com/acme", "codeload", "../localpkg", "../localdep", "packages/shared")

PNPM_V6_LOCK = """lockfileVersion: '6.0'

settings:
  autoInstallPeers: true
  excludeLinksFromLockfile: false

importers:

  .:
    dependencies:
      cookie-parser:
        specifier: ^1.4.0
        version: 1.4.6(cookie@0.4.1)
      express:
        specifier: ^4.18.0
        version: 4.18.2
      shared:
        specifier: workspace:*
        version: link:../shared

packages:

  /body-parser@1.20.0:
    resolution: {integrity: sha512-AAAA}
    engines: {node: '>= 0.8'}
    dependencies:
      qs: 6.11.0
    dev: false

  /cookie-parser@1.4.6(cookie@0.4.1):
    resolution: {integrity: sha512-BBBB}
    dependencies:
      cookie: 0.4.1
    dev: false

  /cookie@0.4.1:
    resolution: {integrity: sha512-CCCC}
    dev: false

  /express@4.18.2:
    resolution: {integrity: sha512-DDDD}
    dependencies:
      body-parser: 1.20.0
      cookie: 0.4.1
      gitdep: github.com/acme/gitdep/abc123
      qs: 6.10.0
    dev: false

  /orphan@1.0.0:
    resolution: {integrity: sha512-EEEE}
    dev: false

  /qs@6.10.0:
    resolution: {integrity: sha512-FFFF}
    dev: false

  /qs@6.11.0:
    resolution: {integrity: sha512-GGGG}
    dev: false

  github.com/acme/gitdep/abc123:
    resolution: {tarball: https://codeload.github.com/acme/gitdep/tar.gz/abc123}
    name: gitdep
    version: 1.0.0
    dev: false
"""

PNPM_V9_LOCK = """lockfileVersion: '9.0'

settings:
  autoInstallPeers: true
  excludeLinksFromLockfile: false

importers:

  .:
    dependencies:
      cookie-parser:
        specifier: ^1.4.0
        version: 1.4.6(cookie@0.4.1)
      express:
        specifier: ^4.18.0
        version: 4.18.2
      shared:
        specifier: workspace:*
        version: link:../shared

packages:

  body-parser@1.20.0:
    resolution: {integrity: sha512-AAAA}
    engines: {node: '>= 0.8'}

  cookie-parser@1.4.6:
    resolution: {integrity: sha512-BBBB}

  cookie@0.4.1:
    resolution: {integrity: sha512-CCCC}

  express@4.18.2:
    resolution: {integrity: sha512-DDDD}

  gitdep@https://codeload.github.com/acme/gitdep/tar.gz/abc123:
    resolution: {tarball: https://codeload.github.com/acme/gitdep/tar.gz/abc123}
    version: 1.0.0

  orphan@1.0.0:
    resolution: {integrity: sha512-EEEE}

  qs@6.10.0:
    resolution: {integrity: sha512-FFFF}

  qs@6.11.0:
    resolution: {integrity: sha512-GGGG}

snapshots:

  body-parser@1.20.0:
    dependencies:
      qs: 6.11.0

  cookie-parser@1.4.6(cookie@0.4.1):
    optionalDependencies:
      cookie: 0.4.1

  cookie@0.4.1: {}

  express@4.18.2:
    dependencies:
      body-parser: 1.20.0
      cookie: 0.4.1
      gitdep: https://codeload.github.com/acme/gitdep/tar.gz/abc123
      qs: 6.10.0

  gitdep@https://codeload.github.com/acme/gitdep/tar.gz/abc123: {}

  orphan@1.0.0: {}

  qs@6.10.0: {}

  qs@6.11.0: {}
"""

# yarn names no workspace or `file:` package directly: the direct audit is not
# under test here; the lockfiles hold such entries for the walk to skip.
YARN_PACKAGE_JSON = (
    '{"name": "web", "dependencies": {"express": "^4.18.0", "cookie-parser": "^1.4.0"}}\n'
)
YARN_V1_LOCK = """# THIS IS AN AUTOGENERATED FILE. DO NOT EDIT THIS FILE DIRECTLY.
# yarn lockfile v1


body-parser@1.20.0:
  version "1.20.0"
  resolved "https://registry.yarnpkg.com/body-parser/-/body-parser-1.20.0.tgz#aaaa"
  integrity sha512-AAAA
  dependencies:
    qs "6.11.0"

cookie-parser@^1.4.0:
  version "1.4.6"
  resolved "https://registry.yarnpkg.com/cookie-parser/-/cookie-parser-1.4.6.tgz#bbbb"
  integrity sha512-BBBB
  dependencies:
    localdep "file:../localdep"
  optionalDependencies:
    cookie "0.4.1"

cookie@0.4.1:
  version "0.4.1"
  resolved "https://registry.yarnpkg.com/cookie/-/cookie-0.4.1.tgz#cccc"
  integrity sha512-CCCC

express@^4.18.0:
  version "4.18.2"
  resolved "https://registry.yarnpkg.com/express/-/express-4.18.2.tgz#dddd"
  integrity sha512-DDDD
  dependencies:
    body-parser "1.20.0"
    cookie "0.4.1"
    gitdep "github:acme/gitdep"
    qs "6.10.0"

"gitdep@github:acme/gitdep":
  version "1.0.0"
  resolved "https://codeload.github.com/acme/gitdep/tar.gz/abc123"

"localdep@file:../localdep":
  version "1.0.0"

orphan@^1.0.0:
  version "1.0.0"
  resolved "https://registry.yarnpkg.com/orphan/-/orphan-1.0.0.tgz#eeee"
  integrity sha512-EEEE

qs@6.10.0:
  version "6.10.0"
  resolved "https://registry.yarnpkg.com/qs/-/qs-6.10.0.tgz#ffff"
  integrity sha512-FFFF

qs@6.11.0:
  version "6.11.0"
  resolved "https://registry.yarnpkg.com/qs/-/qs-6.11.0.tgz#gggg"
  integrity sha512-GGGG
"""

YARN_BERRY_LOCK = """# This file is generated by running "yarn install" inside your project.
# Manual changes might be lost - proceed with caution!

__metadata:
  version: 6
  cacheKey: 8

"body-parser@npm:1.20.0":
  version: 1.20.0
  resolution: "body-parser@npm:1.20.0"
  dependencies:
    qs: 6.11.0
  checksum: aaaa
  languageName: node
  linkType: hard

"cookie-parser@npm:^1.4.0":
  version: 1.4.6
  resolution: "cookie-parser@npm:1.4.6"
  dependencies:
    cookie: 0.4.1
  checksum: bbbb
  languageName: node
  linkType: hard

"cookie@npm:0.4.1":
  version: 0.4.1
  resolution: "cookie@npm:0.4.1"
  checksum: cccc
  languageName: node
  linkType: hard

"express@npm:^4.18.0":
  version: 4.18.2
  resolution: "express@npm:4.18.2"
  dependencies:
    body-parser: 1.20.0
    cookie: 0.4.1
    gitdep: "github:acme/gitdep"
    qs: 6.10.0
  checksum: dddd
  languageName: node
  linkType: hard

"gitdep@github:acme/gitdep":
  version: 1.0.0
  resolution: "gitdep@https://github.com/acme/gitdep.git#commit=abc123"
  checksum: hhhh
  languageName: node
  linkType: hard

"orphan@npm:^1.0.0":
  version: 1.0.0
  resolution: "orphan@npm:1.0.0"
  checksum: eeee
  languageName: node
  linkType: hard

"qs@npm:6.10.0":
  version: 6.10.0
  resolution: "qs@npm:6.10.0"
  checksum: ffff
  languageName: node
  linkType: hard

"qs@npm:6.11.0":
  version: 6.11.0
  resolution: "qs@npm:6.11.0"
  checksum: gggg
  languageName: node
  linkType: hard

"shared@workspace:packages/shared":
  version: 0.0.0-use.local
  resolution: "shared@workspace:packages/shared"
  languageName: unknown
  linkType: soft

"web@workspace:.":
  version: 0.0.0-use.local
  resolution: "web@workspace:."
  dependencies:
    cookie-parser: ^1.4.0
    express: ^4.18.0
    shared: "workspace:*"
  languageName: unknown
  linkType: soft
"""

PDM_PYPROJECT = (
    '[project]\nname = "api"\nversion = "0.1.0"\n'
    'dependencies = ["requests>=2.31", "httpx[socks]>=0.27"]\n'
)
PDM_LOCK = """# This file is @generated by PDM.
# It is not intended for manual editing.

[metadata]
groups = ["default"]
strategy = ["inherit_metadata"]
lock_version = "4.4.1"
content_hash = "sha256:0000"

[[package]]
name = "anyio"
version = "4.2.0"
requires_python = ">=3.8"
summary = "High level compatibility layer"
groups = ["default"]
dependencies = [
    "idna>=2.8",
    "sniffio>=1.1",
]

[[package]]
name = "certifi"
version = "2023.7.22"
requires_python = ">=3.6"
summary = "Mozilla's CA bundle"
groups = ["default"]

[[package]]
name = "charset-normalizer"
version = "3.3.2"
requires_python = ">=3.7.0"
summary = "The Real First Universal Charset Detector"
groups = ["default"]

[[package]]
name = "gitlib"
version = "1.0.0"
git = "https://github.com/acme/gitlib.git"
revision = "abc123"
summary = "A git dependency"
groups = ["default"]

[[package]]
name = "httpx"
version = "0.27.0"
requires_python = ">=3.8"
summary = "The next generation HTTP client."
groups = ["default"]
dependencies = [
    "anyio",
    "certifi",
]

[[package]]
name = "httpx"
version = "0.27.0"
extras = ["socks"]
requires_python = ">=3.8"
summary = "The next generation HTTP client."
groups = ["default"]
dependencies = [
    "httpx==0.27.0",
    "socksio==1.*",
]

[[package]]
name = "idna"
version = "3.6"
requires_python = ">=3.5"
summary = "Internationalized Domain Names in Applications (IDNA)"
groups = ["default"]

[[package]]
name = "localpkg"
version = "0.1.0"
path = "../localpkg"
editable = true
summary = "A local path dependency"
groups = ["default"]

[[package]]
name = "orphan"
version = "1.0.0"
summary = "Reached by nothing"
groups = ["default"]

[[package]]
name = "pyopenssl"
version = "24.0.0"
summary = "Only for requests[security], which nobody asks for"
groups = ["default"]

[[package]]
name = "requests"
version = "2.31.0"
requires_python = ">=3.7"
summary = "Python HTTP for Humans."
groups = ["default"]
dependencies = [
    'certifi>=2017.4.17; python_version >= "3.7"',
    "Charset_Normalizer<4,>=2",
    "urllib3<3,>=1.21.1",
]

[[package]]
name = "requests"
version = "2.31.0"
extras = ["security"]
requires_python = ">=3.7"
summary = "Python HTTP for Humans."
groups = ["default"]
dependencies = [
    "requests==2.31.0",
    "pyopenssl>=0.14",
]

[[package]]
name = "sniffio"
version = "1.3.0"
requires_python = ">=3.7"
summary = "Sniff out which async library your code is running under"
groups = ["default"]

[[package]]
name = "socksio"
version = "1.0.0"
requires_python = ">=3.6"
summary = "Sans-I/O implementation of SOCKS4, SOCKS4A, and SOCKS5."
groups = ["default"]

[[package]]
name = "urllib3"
version = "2.0.7"
requires_python = ">=3.7"
summary = "HTTP library with thread-safe connection pooling"
groups = ["default"]
dependencies = [
    "gitlib @ git+https://github.com/acme/gitlib.git@abc123",
    "localpkg",
]
"""
PDM_DIRECT = {("PyPI", "requests", "2.31.0"), ("PyPI", "httpx", "0.27.0")}
PDM_TRANSITIVE = {
    ("PyPI", "certifi", "2023.7.22"): ["httpx", "requests"],
    ("PyPI", "charset-normalizer", "3.3.2"): ["requests"],
    ("PyPI", "urllib3", "2.0.7"): ["requests"],
    ("PyPI", "anyio", "4.2.0"): ["httpx"],
    ("PyPI", "idna", "3.6"): ["httpx"],
    ("PyPI", "sniffio", "1.3.0"): ["httpx"],
    ("PyPI", "socksio", "1.0.0"): ["httpx"],  # only through the `httpx[socks]` entry
}
PDM_NEVER_SENT = ("gitlib", "localpkg", "orphan", "pyopenssl", "api")

PIPFILE = """[[source]]
url = "https://pypi.org/simple"
verify_ssl = true
name = "pypi"

[packages]
requests = "*"

[dev-packages]
pytest = "*"
"""
PIPFILE_LOCK = json.dumps(
    {
        "_meta": {
            "hash": {"sha256": "0000"},
            "pipfile-spec": 6,
            "requires": {"python_version": "3.11"},
            "sources": [{"name": "pypi", "url": "https://pypi.org/simple", "verify_ssl": True}],
        },
        "default": {
            "requests": {
                "hashes": ["sha256:aaaa"],
                "index": "pypi",
                "markers": "python_version >= '3.7'",
                "version": "==2.31.0",
            },
            "urllib3": {"hashes": ["sha256:bbbb"], "index": "pypi", "version": "==2.0.7"},
            "gitlib": {
                "git": "https://github.com/acme/gitlib.git",
                "ref": "abc123",
                "version": "==1.0.0",
            },
            "localpkg": {"editable": True, "path": "../localpkg", "version": "==0.1.0"},
            "tarpkg": {
                "file": "https://files.example.com/tarpkg-1.0.0.tar.gz",
                "version": "==1.0.0",
            },
        },
        "develop": {
            "pytest": {"hashes": ["sha256:cccc"], "index": "pypi", "version": "==8.0.0"},
            "iniconfig": {"hashes": ["sha256:dddd"], "index": "pypi", "version": "==2.0.0"},
        },
    },
    indent=4,
)
PIPFILE_DIRECT = {("PyPI", "requests", "2.31.0"), ("PyPI", "pytest", "8.0.0")}
PIPFILE_TRANSITIVE = {("PyPI", "urllib3", "2.0.7"), ("PyPI", "iniconfig", "2.0.0")}
PIPFILE_NEVER_SENT = ("gitlib", "localpkg", "tarpkg")


class TransitiveExtAC04Test(AuditTestCase):
    """AUDIT-TRANSITIVE-AC04: pnpm, yarn and PDM lockfiles name their parents."""

    # case -> (files, root-relative lockfile, app, direct keys, transitive keys -> via, never sent)
    CASES: ClassVar[
        dict[
            str,
            tuple[
                dict[str, str],
                str,
                str,
                set[tuple[str, str, str]],
                dict[tuple[str, str, str], list[str]],
                tuple[str, ...],
            ],
        ]
    ] = {
        "pnpm v6": (
            {"web/package.json": NODE_PACKAGE_JSON, "web/pnpm-lock.yaml": PNPM_V6_LOCK},
            "web/pnpm-lock.yaml",
            "web",
            NODE_DIRECT,
            NPM_TRANSITIVE,
            NODE_NEVER_SENT,
        ),
        "pnpm v9": (
            {"web/package.json": NODE_PACKAGE_JSON, "web/pnpm-lock.yaml": PNPM_V9_LOCK},
            "web/pnpm-lock.yaml",
            "web",
            NODE_DIRECT,
            NPM_TRANSITIVE,
            NODE_NEVER_SENT,
        ),
        "yarn v1": (
            {"web/package.json": YARN_PACKAGE_JSON, "web/yarn.lock": YARN_V1_LOCK},
            "web/yarn.lock",
            "web",
            NODE_DIRECT,
            NPM_TRANSITIVE,
            NODE_NEVER_SENT,
        ),
        "yarn berry": (
            {"web/package.json": YARN_PACKAGE_JSON, "web/yarn.lock": YARN_BERRY_LOCK},
            "web/yarn.lock",
            "web",
            NODE_DIRECT,
            NPM_TRANSITIVE,
            NODE_NEVER_SENT,
        ),
        "pdm": (
            {"api/pyproject.toml": PDM_PYPROJECT, "api/pdm.lock": PDM_LOCK},
            "api/pdm.lock",
            "api",
            PDM_DIRECT,
            PDM_TRANSITIVE,
            PDM_NEVER_SENT,
        ),
    }

    def run_json(self, files: Mapping[str, str], fake: FakeOsv) -> dict[str, Any]:
        """Runs `specone audit --json` and returns the payload."""
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
        self.assertEqual(code, 0, err)
        return dict(json.loads(out))

    def test_AUDIT_TRANSITIVE_AC04_locked_registry_packages_sent(self) -> None:
        # AUDIT-TRANSITIVE-AC04: pnpm v6/v9, yarn v1/berry and pdm.lock (with
        # an entry locked for the requested `httpx[socks]` extra): every
        # reachable registry package goes to OSV with the direct ones, nested
        # versions each their own query; `checked` counts them too.
        for case, (files, _lock, _app, direct, transitive, _never) in self.CASES.items():
            with self.subTest(case=case):
                expected = direct | set(transitive)
                fake = fake_for(expected)
                payload = self.run_json(files, fake)
                self.assertEqual(sent_keys(fake), expected)
                self.assertEqual(payload["checked"], len(expected))

    def test_AUDIT_TRANSITIVE_AC04_non_registry_workspace_untraced_not_sent(self) -> None:
        # AUDIT-TRANSITIVE-AC04 (Constraints): git, `file:`, path, editable and
        # workspace entries, the project itself, an unrequested extra entry
        # (`requests[security]`) and untraced entries are never sent; a
        # non-registry transitive entry is not listed in `not_checkable`.
        for case, (files, _lock, _app, direct, transitive, never) in self.CASES.items():
            with self.subTest(case=case):
                fake = fake_for(direct | set(transitive))
                payload = self.run_json(files, fake)
                names = {name for _eco, name, _v in sent_keys(fake)}
                for name in never:
                    self.assertNotIn(name, names)
                body = json.dumps(fake.batch_calls())
                for leaked in NODE_PY_LEAKS:
                    self.assertNotIn(leaked, body)
                listed = {row["name"] for row in payload["not_checkable"]}
                self.assertEqual(listed & {"gitdep", "gitlib", "localpkg", "orphan"}, set())
                some = next(iter(transitive))
                self.assertIn(some, sent_keys(fake), "the walk reached nothing")

    def test_AUDIT_TRANSITIVE_AC04_rows_carry_transitive_via_and_lockfile(self) -> None:
        # AUDIT-TRANSITIVE-AC04: as AC01 says: `transitive` true with the sorted
        # parents in `via` (false and `[]` for a direct one); a transitive
        # package's `apps[]` is the lockfile path with `line` null.
        for case, (files, lock, app, direct, transitive, _never) in self.CASES.items():
            with self.subTest(case=case):
                payload = self.run_json(files, fake_for(direct | set(transitive)))
                by_key = {
                    (a["ecosystem"], a["package"], a["version"]): a for a in payload["advisories"]
                }
                rows = {(r["ecosystem"], r["name"], r["version"]): r for r in payload["packages"]}
                for key, via in {**{k: [] for k in direct}, **transitive}.items():
                    self.assertIn(key, by_key, f"{case}: no advisory for {key}")
                    self.assertIn(key, rows, f"{case}: no packages[] row for {key}")
                    for item in (by_key[key], rows[key]):
                        self.assertIs(item.get("transitive", "missing"), key in transitive)
                        self.assertEqual(item.get("via", "missing"), via)
                    if key in transitive:
                        self.assertEqual(
                            by_key[key]["apps"], [{"app": app, "source": lock, "line": None}]
                        )
                self.assertEqual(check(payload, load_schema("audit-1")), [])

    def test_AUDIT_TRANSITIVE_AC04_text_names_parents_and_drops_direct_only(self) -> None:
        # AUDIT-TRANSITIVE-AC04: `(via <names>)` on a transitive advisory line,
        # none on a direct one; every npm and Python app has a lockfile this
        # spec reads, so "checked direct dependencies only" is left out.
        for case, (files, _lock, _app, direct, transitive, _never) in self.CASES.items():
            with self.subTest(case=case):
                keys = direct | set(transitive)
                with temp_dir() as tmp:
                    code, out, err = self.cli(write(tmp, files), fake=fake_for(keys))
                self.assertEqual(code, 0, err)
                lines = out.splitlines()
                for key in keys:
                    found = [line for line in lines if hit_id(key) in line and "fixed:" in line]
                    self.assertEqual(len(found), 1, f"{case}: no advisory line for {key}: {out}")
                    if key in transitive:
                        self.assertTrue(
                            found[0].endswith(f"(via {', '.join(transitive[key])})"), found[0]
                        )
                    else:
                        self.assertNotIn("(via", found[0])
                self.assertIn(f"checked {len(keys)} dependency version(s)", out)
                self.assertNotIn("checked direct dependencies only", out)


class TransitiveExtAC05Test(AuditTestCase):
    """AUDIT-TRANSITIVE-AC05: Pipfile.lock packages are checked without parents."""

    FILES: ClassVar[dict[str, str]] = {"api/Pipfile": PIPFILE, "api/Pipfile.lock": PIPFILE_LOCK}
    KEYS: ClassVar[set[tuple[str, str, str]]] = PIPFILE_DIRECT | PIPFILE_TRANSITIVE

    def test_AUDIT_TRANSITIVE_AC05_locked_packages_sent_without_parents(self) -> None:
        # AUDIT-TRANSITIVE-AC05: every registry entry of `default` and `develop`
        # the Pipfile does not name is sent; its rows have `transitive: true`,
        # `via: []`, source the Pipfile.lock path and `line` null; git, path and
        # file entries are never sent.
        fake = fake_for(self.KEYS)
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, self.FILES), "--json", fake=fake)
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(sent_keys(fake), self.KEYS)
        self.assertEqual(payload["checked"], len(self.KEYS))
        names = {name for _eco, name, _v in sent_keys(fake)}
        for name in PIPFILE_NEVER_SENT:
            self.assertNotIn(name, names)
        body = json.dumps(fake.batch_calls())
        for leaked in ("github.com/acme", "../localpkg", "files.example.com"):
            self.assertNotIn(leaked, body)
        by_key = {(a["ecosystem"], a["package"], a["version"]): a for a in payload["advisories"]}
        rows = {(r["ecosystem"], r["name"], r["version"]): r for r in payload["packages"]}
        for key in self.KEYS:
            with self.subTest(package=key):
                self.assertIn(key, by_key, f"no advisory for {key}")
                for item in (by_key[key], rows[key]):
                    self.assertIs(item.get("transitive", "missing"), key in PIPFILE_TRANSITIVE)
                    self.assertEqual(item.get("via", "missing"), [])
                if key in PIPFILE_TRANSITIVE:
                    self.assertEqual(
                        by_key[key]["apps"],
                        [{"app": "api", "source": "api/Pipfile.lock", "line": None}],
                    )
        self.assertEqual(check(payload, load_schema("audit-1")), [])

    def test_AUDIT_TRANSITIVE_AC05_text_adds_no_via(self) -> None:
        # AUDIT-TRANSITIVE-AC05: the text output lists the transitive Pipfile.lock
        # packages without a `(via ...)`.
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, self.FILES), fake=fake_for(self.KEYS))
        self.assertEqual(code, 0, err)
        for key in PIPFILE_TRANSITIVE:
            with self.subTest(package=key):
                found = [line for line in out.splitlines() if hit_id(key) in line]
                self.assertTrue(found, f"no advisory line for {key}: {out}")
                self.assertNotIn("(via", " ".join(found))
        self.assertIn(f"checked {len(self.KEYS)} dependency version(s)", out)


# --- AUDIT-TRANSITIVE-AC06: Go parents from a faked `go mod graph` -------------------
# No test runs a real `go`: `subprocess.run` and `subprocess.Popen` are replaced
# for the `go` call and PATH holds only a temporary folder (with a stand-in `go`
# file, or empty).

REAL_RUN = subprocess.run
REAL_POPEN = subprocess.Popen
GO_ENV = {
    "GOPROXY": "off",
    "GOWORK": "off",
    "GOFLAGS": "",
    "GOTOOLCHAIN": "local",
    # AUDIT-TRANSITIVE-AC06 (fix F19): no user `go env -w` file, no VCS fetch,
    # and no inherited private or insecure module patterns.
    "GOENV": "off",
    "GOVCS": "*:off",
    "GOPRIVATE": "",
    "GONOPROXY": "",
    "GONOSUMDB": "",
    "GOINSECURE": "",
}


# The longest a fake `go` process blocks before it gives up on its own, so a
# graph reader that never kills it cannot hang the test run.
FAKE_GO_HANG_MAX = 5.0
# The most bytes an endless fake `go mod graph` output gives before it ends on
# its own, so a reader with no byte limit still finishes (and fails the test).
FAKE_GO_ENDLESS_MAX = 4 * 1024 * 1024
GO_NOISE_LINE = b"github.com/golf/noise@v1.0.0 github.com/golf/mid@v0.3.0\n"


class FakeGoStream(io.RawIOBase):
    """The stdout of a fake `go` process: endless graph lines, or none until killed."""

    def __init__(self, process: FakeGoProcess, *, endless: bool) -> None:
        """Keeps the process (to see a kill) and whether the output never ends."""
        super().__init__()
        self.process = process
        self.endless = endless
        self.given = 0

    def readable(self) -> bool:
        """Tells io that this stream can be read."""
        return True

    def readinto(self, buffer: Any) -> int:
        """Gives graph lines (endless) or blocks until the process is killed (hang).

        A `late` process writes nothing for `late` seconds, then ends its
        output but keeps running until killed (AUDIT-TRANSITIVE-AC08).
        """
        if self.process.owner.late:
            time.sleep(self.process.owner.late)
            return 0
        if not self.endless:
            # A pipe held by a child of `go` stays open after the kill.
            release = self.process.held_event if self.process.owner.holder else None
            (release or self.process.killed_event).wait(FAKE_GO_HANG_MAX)
            return 0
        if self.process.killed or self.given >= FAKE_GO_ENDLESS_MAX:
            return 0
        size = len(buffer)
        line = self.process.owner.noise_line
        chunk = (line * (size // len(line) + 1))[:size]
        buffer[:size] = chunk
        self.given += size
        self.process.owner.bytes_read += size
        return size

    def read(self, size: int | None = -1) -> bytes:
        """Gives at most `size` bytes in one read, as a pipe does."""
        if size is None or size < 0:
            return self.readall()
        buffer = bytearray(size)
        count = self.readinto(buffer)
        return bytes(buffer[:count])


class FakeGoProcess:
    """A fake `subprocess.Popen` for `go mod graph`: output, exit code, kill and wait."""

    def __init__(self, owner: FakeGo, args: Any) -> None:
        """Builds the stdout: the graph text, an endless stream, or one that hangs."""
        self.owner = owner
        self.args = args
        self.started = time.monotonic()
        self.killed = False
        self.kill_time: float | None = None
        self.reaped = False
        self.killed_event = threading.Event()
        self.held_event = threading.Event()
        self.stdin = None
        self.stderr = None
        self.returncode: int | None = None
        self.stdout: Any
        if owner.endless or owner.hang or owner.late:
            self.stdout = FakeGoStream(self, endless=owner.endless)
        else:
            data = owner.stdout.encode()
            owner.bytes_read += len(data)
            self.stdout = io.BytesIO(data)
            self.returncode = owner.returncode

    def poll(self) -> int | None:
        """Gives the exit code, or None while the process still runs."""
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        """Waits for the end; a process that never ends times out until killed.

        With `kill_delay`, a killed process ends only that long after the kill.
        """
        try:
            return self._wait(timeout)
        finally:
            self.owner.last_wait_end = time.monotonic() - self.started

    def _wait(self, timeout: float | None) -> int:
        """Does the wait of `wait`; sets `reaped` when a killed process is waited for."""
        if self.returncode is not None:
            if self.killed:
                self.reaped = True
            return self.returncode
        limit = FAKE_GO_HANG_MAX if timeout is None else min(timeout, FAKE_GO_HANG_MAX)
        if self.killed and self.kill_time is not None:
            left = self.owner.kill_delay - (time.monotonic() - self.kill_time)
            if left > limit:
                time.sleep(limit)
                raise subprocess.TimeoutExpired(self.args, limit)
            time.sleep(max(0.0, left))
            self.returncode = -9
            self.reaped = True
            return self.returncode
        if not self.killed_event.wait(limit):
            raise subprocess.TimeoutExpired(self.args, timeout or limit)
        return self._wait(timeout)

    def kill(self) -> None:
        """Ends the process and records the kill."""
        self.killed = True
        self.owner.killed = True
        self.owner.kill_after = time.monotonic() - self.started
        self.kill_time = time.monotonic()
        self.killed_event.set()
        if self.returncode is None and not self.owner.kill_delay:
            self.returncode = -9


class FakeGo:
    """Stands in for `go mod graph`; every other program runs for real.

    AUDIT-TRANSITIVE-AC06, AC07: answers `subprocess.run` and
    `subprocess.Popen` calls of the Go tool. `endless` gives an output that
    never ends (graph lines until killed); `hang` gives a process that writes
    nothing and never ends until killed; `holder` is a hang whose pipe stays
    open after the kill (a child of `go` holds it); `late` ends the output
    after that many seconds but never exits until killed; `newline` is the
    line end of the endless output; `kill_delay` is how long a killed
    process takes to end.
    """

    def __init__(
        self,
        stdout: str = "",
        returncode: int = 0,
        error: BaseException | None = None,
        *,
        endless: bool = False,
        hang: bool = False,
        holder: bool = False,
        late: float = 0.0,
        newline: bytes = b"\n",
        kill_delay: float = 0.0,
    ) -> None:
        """Keeps the answer: the graph text and exit code, or an error to raise."""
        self.stdout = stdout
        self.returncode = returncode
        self.error = error
        self.endless = endless
        self.hang = hang or holder
        self.holder = holder
        self.late = late
        self.noise_line = GO_NOISE_LINE.replace(b"\n", newline)
        self.kill_after: float | None = None
        self.kill_delay = kill_delay
        self.last_wait_end: float | None = None
        self.calls: list[tuple[Any, dict[str, Any]]] = []
        self.popen_calls: list[tuple[Any, dict[str, Any]]] = []
        self.processes: list[FakeGoProcess] = []
        self.killed = False
        self.bytes_read = 0

    @staticmethod
    def is_go(args: Any) -> bool:
        """Tells whether a `subprocess.run` or `Popen` call runs the Go tool."""
        if isinstance(args, str):
            return "go mod graph" in args or args.split()[:1] == ["go"]
        argv = [str(a) for a in args]
        return bool(argv) and Path(argv[0]).name in ("go", "go.exe")

    def __call__(self, args: Any, *rest: Any, **kwargs: Any) -> Any:
        """Answers a `go` call; passes any other call to the real `subprocess.run`."""
        if not self.is_go(args):
            return REAL_RUN(args, *rest, **kwargs)
        self.calls.append((args, kwargs))
        if self.error is not None:
            raise self.error
        if self.hang:
            raise subprocess.TimeoutExpired(args, kwargs.get("timeout") or 30)
        text = bool(
            kwargs.get("text") or kwargs.get("universal_newlines") or kwargs.get("encoding")
        )
        stdout = self.stdout
        self.bytes_read += len(stdout.encode())
        out: str | bytes = stdout if text else stdout.encode()
        err: str | bytes = "go: graph failed\n" if self.returncode else ""
        return subprocess.CompletedProcess(
            args, self.returncode, out, err if text else str(err).encode()
        )

    def popen(self, args: Any, *rest: Any, **kwargs: Any) -> Any:
        """Starts a fake `go` process; passes any other call to the real `Popen`."""
        if not self.is_go(args):
            return REAL_POPEN(args, *rest, **kwargs)
        self.calls.append((args, kwargs))
        self.popen_calls.append((args, kwargs))
        if self.error is not None:
            raise self.error
        process = FakeGoProcess(self, args)
        self.processes.append(process)
        return process


@contextlib.contextmanager
def go_time_limit(seconds: float) -> Iterator[None]:
    """Sets the Go graph time limit, with a tenth of it kept for the wait after a kill."""
    with (
        mock.patch.object(audit(), "GO_GRAPH_TIMEOUT", seconds),
        mock.patch.object(audit(), "GO_REAP_TIMEOUT", seconds / 10),
    ):
        yield


@contextlib.contextmanager
def go_tool(fake: FakeGo, *, present: bool = True) -> Iterator[Path]:
    """Puts only a temporary folder on PATH (with a stand-in `go` when present)."""
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name).resolve()
        if present:
            program = folder / "go"
            program.write_text("#!/bin/sh\nexit 97\n", encoding="utf-8")
            program.chmod(0o755)
        with (
            mock.patch.dict(os.environ, {"PATH": str(folder)}),
            mock.patch("subprocess.run", fake),
            mock.patch("subprocess.Popen", fake.popen),
        ):
            yield folder


GO_ALPHA, GO_BRAVO = "github.com/golf/alpha", "github.com/golf/bravo"
GO_XRAY, GO_YANKEE, GO_MID = "github.com/golf/xray", "github.com/golf/yankee", "github.com/golf/mid"
GO_MOD = (
    "module example.com/svc\n"
    "\n"
    "go 1.22\n"
    "\n"
    "require (\n"
    f"\t{GO_ALPHA} v1.2.0\n"
    f"\t{GO_BRAVO} v1.5.0\n"
    ")\n"
    "\n"
    "require (\n"
    f"\t{GO_XRAY} v1.0.0 // indirect\n"
    f"\t{GO_YANKEE} v0.4.0 // indirect\n"
    ")\n"
)
GO_SUM = "".join(
    f"{path} {version} h1:{letter * 43}=\n{path} {version}/go.mod h1:{letter * 43}=\n"
    for path, version, letter in (
        (GO_ALPHA, "v1.2.0", "A"),
        (GO_BRAVO, "v1.5.0", "B"),
        (GO_XRAY, "v1.0.0", "C"),
        (GO_YANKEE, "v0.4.0", "D"),
    )
)
# alpha@v1.2.0 reaches xray through mid (at another xray version); bravo@v1.5.0
# reaches xray directly; only bravo@v1.4.0 and alpha@v1.1.0, nodes no direct
# go.mod version reaches, lead to yankee; the main module is never a parent.
GO_GRAPH = (
    f"example.com/svc {GO_ALPHA}@v1.2.0\n"
    f"example.com/svc {GO_BRAVO}@v1.5.0\n"
    f"example.com/svc {GO_XRAY}@v1.0.0\n"
    f"example.com/svc {GO_YANKEE}@v0.4.0\n"
    "example.com/svc go@1.22\n"
    f"{GO_ALPHA}@v1.2.0 {GO_MID}@v0.3.0\n"
    f"{GO_ALPHA}@v1.2.0 go@1.20\n"
    f"{GO_MID}@v0.3.0 {GO_XRAY}@v0.9.0\n"
    f"{GO_MID}@v0.3.0 {GO_ALPHA}@v1.2.0\n"
    f"{GO_BRAVO}@v1.5.0 {GO_XRAY}@v1.0.0\n"
    f"{GO_BRAVO}@v1.4.0 {GO_YANKEE}@v0.4.0\n"
    f"{GO_ALPHA}@v1.1.0 {GO_YANKEE}@v0.3.0\n"
)
GO_KEYS = {
    ("Go", GO_ALPHA, "v1.2.0"),
    ("Go", GO_BRAVO, "v1.5.0"),
    ("Go", GO_XRAY, "v1.0.0"),
    ("Go", GO_YANKEE, "v0.4.0"),
}
GO_FILES = {"svc/go.mod": GO_MOD, "svc/go.sum": GO_SUM, "svc/main.go": "package main\n"}


class GoGraphTestCase(AuditTestCase):
    """Runs the audit of the Go fixture with a faked `go` (AUDIT-TRANSITIVE-AC06, AC07)."""

    def run_go(
        self, go: FakeGo, files: Mapping[str, str] = GO_FILES, *, present: bool = True
    ) -> tuple[dict[str, Any], FakeOsv, Path, dict[str, bytes]]:
        """Runs `specone audit --json` with a faked Go tool.

        Returns:
            The payload, the fake OSV, the project root (gone after the call)
            and the go.mod and go.sum bytes (checked unchanged after the audit).
        """
        fake = fake_for(GO_KEYS)
        with temp_dir() as tmp, go_tool(go, present=present):
            write(tmp, files)
            before = {rel: (tmp / rel).read_bytes() for rel in ("svc/go.mod", "svc/go.sum")}
            code, out, err = self.cli(tmp, "--json", fake=fake)
            after = {rel: (tmp / rel).read_bytes() for rel in ("svc/go.mod", "svc/go.sum")}
        self.assertEqual(code, 0, err)
        self.assertEqual(after, before, "go.mod or go.sum changed")
        return dict(json.loads(out)), fake, tmp, before

    def marks(self, payload: dict[str, Any]) -> dict[str, list[tuple[Any, Any]]]:
        """Gives each module's `(transitive, via)` on its advisory and its row."""
        found: dict[str, list[tuple[Any, Any]]] = {}
        for item in payload["advisories"]:
            found.setdefault(item["package"], []).append(
                (item.get("transitive", "missing"), item.get("via", "missing"))
            )
        for item in payload["packages"]:
            found.setdefault(item["name"], []).append(
                (item.get("transitive", "missing"), item.get("via", "missing"))
            )
        return found


class TransitiveGoAC06Test(GoGraphTestCase):
    """AUDIT-TRANSITIVE-AC06 and AC02: Go names the parents of indirect modules."""

    def test_AUDIT_TRANSITIVE_AC06_indirect_via_from_graph_node_by_node(self) -> None:
        # AUDIT-TRANSITIVE-AC06: xray's `via` is the sorted direct modules whose
        # `D@<go.mod version>` node reaches an xray node by graph edges (alpha
        # through mid, bravo directly); yankee is reached only from other
        # versions of alpha and bravo, so it keeps `via: []` with no warning.
        payload, _fake, _tmp, _bytes = self.run_go(FakeGo(GO_GRAPH))
        marks = self.marks(payload)
        expected = {
            GO_ALPHA: (False, []),
            GO_BRAVO: (False, []),
            GO_XRAY: (True, [GO_ALPHA, GO_BRAVO]),
            GO_YANKEE: (True, []),
        }
        for module, mark in expected.items():
            with self.subTest(module=module):
                self.assertEqual(marks.get(module), [mark, mark])
        codes = [w.get("code") for w in payload["warnings"]]
        self.assertNotIn("go_graph_unavailable", codes)
        self.assertEqual(check(payload, load_schema("audit-1")), [])

    def test_AUDIT_TRANSITIVE_AC06_same_modules_sent_files_unchanged(self) -> None:
        # AUDIT-TRANSITIVE-AC06: the modules checked are still exactly the go.mod
        # `require` lines (never mid or xray v0.9.0 from the graph), sources stay
        # go.mod lines, and go.mod and go.sum are byte-identical afterwards.
        payload, fake, _tmp, _bytes = self.run_go(FakeGo(GO_GRAPH))
        self.assertEqual(sent_keys(fake), GO_KEYS)
        self.assertEqual(
            payload["checked"], len(GO_KEYS) + 1
        )  # + one Go stdlib query (AUDIT-GO-STDLIB-AC01)
        for item in payload["advisories"]:
            with self.subTest(module=item["package"]):
                self.assertEqual([u["source"] for u in item["apps"]], ["svc/go.mod"])
                self.assertIsInstance(item["apps"][0]["line"], int)

    def test_AUDIT_TRANSITIVE_AC06_graph_run_offline_without_shell(self) -> None:
        # AUDIT-TRANSITIVE-AC06 (Constraints): `go mod graph` runs once, as a
        # list of arguments with no shell, in the app's module folder, with
        # GOPROXY=off, GOWORK=off, GOFLAGS empty, GOTOOLCHAIN=local and a
        # 30-second limit; fix F19: also GOENV=off, GOVCS='*:off' and GOPRIVATE,
        # GONOPROXY, GONOSUMDB, GOINSECURE empty, even when the caller's
        # environment sets them.
        go = FakeGo(GO_GRAPH)
        inherited = {
            "GOPRIVATE": "example.com/*",
            "GONOPROXY": "example.com/*",
            "GONOSUMDB": "example.com/*",
            "GOINSECURE": "example.com/*",
            "GOVCS": "*:git",
            "GOENV": "user-go.env",
        }
        # AUDIT-TRANSITIVE-AC07: the call is a `subprocess.Popen` (read in
        # chunks), not a `subprocess.run` that holds the whole output.
        with mock.patch.dict(os.environ, inherited):
            _payload, _fake, tmp, _bytes = self.run_go(go)
        self.assertEqual(len(go.popen_calls), 1, f"go Popen calls: {go.popen_calls}")
        self.assertEqual(go.calls, go.popen_calls, f"go run through subprocess.run: {go.calls}")
        args, kwargs = go.popen_calls[0]
        self.assertIsInstance(args, list | tuple, "the go command is not a list of arguments")
        self.assertEqual([str(a) for a in args][1:], ["mod", "graph"])
        self.assertFalse(kwargs.get("shell", False), "go mod graph runs through a shell")
        self.assertIs(kwargs.get("stdout"), subprocess.PIPE, "go stdout is not a pipe")
        self.assertIsNotNone(kwargs.get("cwd"), "no cwd for go mod graph")
        self.assertEqual(Path(kwargs["cwd"]).resolve(), (tmp / "svc").resolve())
        self.assertEqual(audit().GO_GRAPH_TIMEOUT, 30)
        env = kwargs.get("env")
        self.assertIsInstance(env, dict, "no env for go mod graph")
        assert isinstance(env, dict)
        for key, value in GO_ENV.items():
            with self.subTest(variable=key):
                self.assertEqual(env.get(key), value)

    def test_AUDIT_TRANSITIVE_AC02_graph_unavailable_warns_once(self) -> None:
        # AUDIT-TRANSITIVE-AC02: a missing `go` tool, a non-zero exit, a timeout
        # or a graph over `LOCK_TREE_MAX_EDGES` edges: the same modules are
        # checked, every `via` is `[]`, and one `go_graph_unavailable` warning
        # names the Go app.
        from specone.stack import locks

        cases: dict[str, tuple[FakeGo, bool, Any]] = {
            "missing tool": (
                FakeGo(error=FileNotFoundError(2, "No such file or directory", "go")),
                False,
                contextlib.nullcontext,
            ),
            "non-zero exit": (FakeGo(GO_GRAPH, returncode=1), True, contextlib.nullcontext),
            "timeout": (
                FakeGo(hang=True),
                True,
                lambda: go_time_limit(0.2),
            ),
            "too many edges": (
                FakeGo(GO_GRAPH),
                True,
                lambda: mock.patch.object(locks, "LOCK_TREE_MAX_EDGES", 2),
            ),
        }
        for case, (go, present, patcher) in cases.items():
            with self.subTest(case=case), patcher():
                payload, fake, _tmp, _bytes = self.run_go(go, present=present)
                self.assertEqual(sent_keys(fake), GO_KEYS)
                marks = self.marks(payload)
                for module in (GO_XRAY, GO_YANKEE):
                    self.assertEqual(marks.get(module), [(True, []), (True, [])])
                for module in (GO_ALPHA, GO_BRAVO):
                    self.assertEqual(marks.get(module), [(False, []), (False, [])])
                graph = [w for w in payload["warnings"] if w.get("code") == "go_graph_unavailable"]
                self.assertEqual(len(graph), 1, f"warnings: {payload['warnings']}")
                self.assertIn("svc", json.dumps(graph[0]))
                self.assertEqual(check(payload, load_schema("audit-1")), [])

    def test_AUDIT_TRANSITIVE_AC06_no_graph_without_indirect_module(self) -> None:
        # AUDIT-TRANSITIVE-AC06 (Constraints): `go mod graph` runs only for a Go
        # app with a checked `// indirect` module; without one there is no call
        # and no warning.
        go_mod = f"module example.com/svc\n\ngo 1.22\n\nrequire {GO_ALPHA} v1.2.0\n"
        files = {"svc/go.mod": go_mod, "svc/go.sum": GO_SUM, "svc/main.go": "package main\n"}
        go = FakeGo(GO_GRAPH)
        payload, fake, _tmp, _bytes = self.run_go(go, files)
        self.assertEqual(sent_keys(fake), {("Go", GO_ALPHA, "v1.2.0")})
        self.assertEqual(go.calls, [])
        self.assertNotIn("go_graph_unavailable", [w.get("code") for w in payload["warnings"]])

    def test_AUDIT_TRANSITIVE_AC06_graph_output_over_edge_limit_unavailable(self) -> None:
        # AUDIT-TRANSITIVE-AC06 (fix F21): `go mod graph` output with more than
        # `LOCK_TREE_MAX_EDGES` lines is an oversized graph, even when the walk
        # from the direct nodes would stay small: one `go_graph_unavailable`
        # warning, every `via` is `[]`, the same modules are checked.
        from specone.stack import locks

        noise = "".join(f"github.com/golf/noise{i}@v1.0.0 {GO_MID}@v0.3.0\n" for i in range(40))
        with mock.patch.object(locks, "LOCK_TREE_MAX_EDGES", 30):
            payload, fake, _tmp, _bytes = self.run_go(FakeGo(GO_GRAPH + noise))
        self.assertEqual(sent_keys(fake), GO_KEYS)
        graph = [w for w in payload["warnings"] if w.get("code") == "go_graph_unavailable"]
        self.assertEqual(len(graph), 1, f"no go_graph_unavailable warning: {payload['warnings']}")
        self.assertIn("svc", json.dumps(graph[0]))
        marks = self.marks(payload)
        for module in (GO_XRAY, GO_YANKEE):
            self.assertEqual(marks.get(module), [(True, []), (True, [])])

    def test_AUDIT_TRANSITIVE_AC06_graph_stderr_discarded(self) -> None:
        # AUDIT-TRANSITIVE-AC06 (fix F21): the `go mod graph` call sends its
        # stderr to DEVNULL, so Go's error text is never held in memory.
        go = FakeGo(GO_GRAPH)
        self.run_go(go)
        self.assertEqual(len(go.popen_calls), 1, f"go Popen calls: {go.popen_calls}")
        _args, kwargs = go.popen_calls[0]
        self.assertIs(
            kwargs.get("stderr", "missing"),
            subprocess.DEVNULL,
            f"stderr is not DEVNULL: {kwargs.get('stderr', 'missing')!r}",
        )

    def test_AUDIT_TRANSITIVE_AC06_graph_killed_after_time_limit(self) -> None:
        # AUDIT-TRANSITIVE-AC06 (Constraints): `go mod graph` has a 30-second
        # limit; a process that never ends is killed at the limit (patched
        # small here) and the app gets one `go_graph_unavailable` warning.
        # The limit holds by the clock, also when a child of `go` keeps the
        # pipe open after the kill (fix F27, F29): the run ends well before the
        # fake gives up on its own.
        self.assertEqual(audit().GO_GRAPH_TIMEOUT, 30)
        for case, go in {"hang": FakeGo(hang=True), "pipe held": FakeGo(holder=True)}.items():
            with self.subTest(case=case):
                start = time.monotonic()
                with go_time_limit(0.2):
                    payload, fake, _tmp, _bytes = self.run_go(go)
                elapsed = time.monotonic() - start
                self.assertLess(elapsed, FAKE_GO_HANG_MAX / 2, f"the run took {elapsed:.1f} s")
                self.assertEqual(len(go.popen_calls), 1, f"go Popen calls: {go.popen_calls}")
                self.assertTrue(go.killed, "the go process that never ends was not killed")
                self.assertEqual(sent_keys(fake), GO_KEYS)
                graph = [w for w in payload["warnings"] if w.get("code") == "go_graph_unavailable"]
                self.assertEqual(len(graph), 1, f"warnings: {payload['warnings']}")
                marks = self.marks(payload)
                for module in (GO_XRAY, GO_YANKEE):
                    self.assertEqual(marks.get(module), [(True, []), (True, [])])


class TransitiveGoAC07Test(GoGraphTestCase):
    """AUDIT-TRANSITIVE-AC07: the Go graph output is read with a byte limit."""

    LIMIT = 1024
    # The most a reader may take past the limit: one read chunk of a pipe.
    CHUNK_SLACK = 64 * 1024

    def unavailable(self, payload: dict[str, Any], fake: FakeOsv) -> None:
        """Checks one warning, `via: []` everywhere and the same modules sent."""
        self.assertEqual(sent_keys(fake), GO_KEYS)
        self.assertEqual(
            payload["checked"], len(GO_KEYS) + 1
        )  # + one Go stdlib query (AUDIT-GO-STDLIB-AC01)
        graph = [w for w in payload["warnings"] if w.get("code") == "go_graph_unavailable"]
        self.assertEqual(len(graph), 1, f"warnings: {payload['warnings']}")
        self.assertIn("svc", json.dumps(graph[0]))
        marks = self.marks(payload)
        for module in (GO_XRAY, GO_YANKEE):
            self.assertEqual(marks.get(module), [(True, []), (True, [])])
        for module in (GO_ALPHA, GO_BRAVO):
            self.assertEqual(marks.get(module), [(False, []), (False, [])])
        self.assertEqual(check(payload, load_schema("audit-1")), [])

    def test_AUDIT_TRANSITIVE_AC07_byte_limit_is_16_mib(self) -> None:
        # AUDIT-TRANSITIVE-AC07: the byte limit on the graph output is 16 MiB.
        self.assertEqual(
            getattr(audit(), "GO_GRAPH_MAX_BYTES", None),
            16 * 1024 * 1024,
            "audit.GO_GRAPH_MAX_BYTES is not 16 MiB",
        )

    def test_AUDIT_TRANSITIVE_AC07_output_over_byte_limit_stops_and_kills(self) -> None:
        # AUDIT-TRANSITIVE-AC07: an output that never ends is read only up to
        # the byte limit (plus at most one chunk), the `go` process is killed,
        # the app gets one `go_graph_unavailable` warning, indirect modules
        # keep `via: []` and the same modules are checked.
        go = FakeGo(endless=True)
        with mock.patch.object(audit(), "GO_GRAPH_MAX_BYTES", self.LIMIT, create=True):
            payload, fake, _tmp, _bytes = self.run_go(go)
        self.assertEqual(len(go.popen_calls), 1, f"go Popen calls: {go.popen_calls}")
        self.assertTrue(go.killed, "the go process was not killed at the byte limit")
        self.assertLessEqual(
            go.bytes_read,
            self.LIMIT + self.CHUNK_SLACK,
            f"read {go.bytes_read} bytes past a {self.LIMIT}-byte limit",
        )
        self.unavailable(payload, fake)

    def test_AUDIT_TRANSITIVE_AC07_output_over_line_limit_unavailable(self) -> None:
        # AUDIT-TRANSITIVE-AC07: an output under the byte limit but over
        # `LOCK_TREE_MAX_EDGES` lines also gives one `go_graph_unavailable`
        # warning, `via: []` and the same modules, read through Popen.
        from specone.stack import locks

        # Reading stops at the line limit and `go` is ended (fix F26, F30):
        # an endless output is read only up to the limit plus one chunk.
        go = FakeGo(endless=True)
        with mock.patch.object(locks, "LOCK_TREE_MAX_EDGES", 30):
            payload, fake, _tmp, _bytes = self.run_go(go)
        self.assertEqual(len(go.popen_calls), 1, f"go Popen calls: {go.popen_calls}")
        self.assertTrue(go.killed, "the go process was not killed at the line limit")
        self.assertLessEqual(
            go.bytes_read,
            31 * len(GO_NOISE_LINE) + self.CHUNK_SLACK,
            f"read {go.bytes_read} bytes past a 30-line limit",
        )
        self.unavailable(payload, fake)

    def test_AUDIT_TRANSITIVE_AC07_output_under_limit_names_parents(self) -> None:
        # AUDIT-TRANSITIVE-AC07: a graph under both limits, read through Popen
        # and not killed, still names the AC06 parents with no warning.
        go = FakeGo(GO_GRAPH)
        payload, fake, _tmp, _bytes = self.run_go(go)
        self.assertEqual(len(go.popen_calls), 1, f"go Popen calls: {go.popen_calls}")
        self.assertFalse(go.killed, "a graph under the limits was killed")
        self.assertEqual(sent_keys(fake), GO_KEYS)
        marks = self.marks(payload)
        self.assertEqual(marks.get(GO_XRAY), [(True, [GO_ALPHA, GO_BRAVO])] * 2)
        self.assertEqual(marks.get(GO_YANKEE), [(True, [])] * 2)
        codes = [w.get("code") for w in payload["warnings"]]
        self.assertNotIn("go_graph_unavailable", codes)


class TransitiveGoAC08Test(GoGraphTestCase):
    """AUDIT-TRANSITIVE-AC08: one time limit for the Go graph run, no process left behind."""

    CHUNK_SLACK = 64 * 1024

    def unavailable(self, payload: dict[str, Any], fake: FakeOsv) -> None:
        """Checks one `go_graph_unavailable` warning, `via: []` and the same modules."""
        self.assertEqual(sent_keys(fake), GO_KEYS)
        graph = [w for w in payload["warnings"] if w.get("code") == "go_graph_unavailable"]
        self.assertEqual(len(graph), 1, f"warnings: {payload['warnings']}")
        marks = self.marks(payload)
        for module in (GO_XRAY, GO_YANKEE):
            self.assertEqual(marks.get(module), [(True, []), (True, [])])

    def test_AUDIT_TRANSITIVE_AC08_read_and_wait_share_one_limit(self) -> None:
        # AUDIT-TRANSITIVE-AC08: a `go` that writes slowly (most of the limit)
        # and then does not exit is killed at one limit counted from its
        # start, not after a second full wait.
        limit = 1.0
        go = FakeGo(late=0.8 * limit)
        with go_time_limit(limit):
            payload, fake, _tmp, _bytes = self.run_go(go)
        self.assertTrue(go.killed, "the go process that never exits was not killed")
        assert go.kill_after is not None
        self.assertLess(
            go.kill_after, limit + 0.4, f"go was killed {go.kill_after:.2f} s after its start"
        )
        self.unavailable(payload, fake)

    def test_AUDIT_TRANSITIVE_AC08_wait_after_kill_inside_one_limit(self) -> None:
        # AUDIT-TRANSITIVE-AC08 (fix F34): a `go` that ends slowly after the
        # kill is waited for only within the one limit: every wait for `go`
        # ends by the limit counted from its start, not up to a second later.
        limit = 1.0
        go = FakeGo(hang=True, kill_delay=0.6)
        with go_time_limit(limit):
            payload, fake, _tmp, _bytes = self.run_go(go)
        self.assertTrue(go.killed, "the go process that never ends was not killed")
        assert go.last_wait_end is not None
        self.assertLess(
            go.last_wait_end,
            limit + 0.15,
            f"the last wait for go ended {go.last_wait_end:.2f} s after its start",
        )
        self.unavailable(payload, fake)

    def test_AUDIT_TRANSITIVE_AC08_killed_go_is_waited_for(self) -> None:
        # AUDIT-TRANSITIVE-AC08: a `go` that specone kills at the time limit,
        # with its pipe held by a child, or at the byte limit is waited for
        # after the kill (the line-limit kill goes through the same `_end`).
        from specone.stack import locks

        cases: dict[str, tuple[FakeGo, dict[str, float]]] = {
            "hang": (FakeGo(hang=True), {"GO_GRAPH_TIMEOUT": 0.2, "GO_REAP_TIMEOUT": 0.02}),
            "pipe held": (FakeGo(holder=True), {"GO_GRAPH_TIMEOUT": 0.2, "GO_REAP_TIMEOUT": 0.02}),
            "byte limit": (FakeGo(endless=True), {"GO_GRAPH_MAX_BYTES": 1024}),
        }
        for case, (go, patches) in cases.items():
            with self.subTest(case=case), contextlib.ExitStack() as stack:
                for name, value in patches.items():
                    stack.enter_context(mock.patch.object(audit(), name, value))
                stack.enter_context(mock.patch.object(locks, "LOCK_TREE_MAX_EDGES", 10**6))
                payload, fake, _tmp, _bytes = self.run_go(go)
                self.assertTrue(go.killed, "go was not killed")
                self.assertTrue(
                    all(p.reaped for p in go.processes if p.killed),
                    "a killed go process was not waited for",
                )
                self.unavailable(payload, fake)

    def test_AUDIT_TRANSITIVE_AC08_cr_lines_count_toward_line_limit(self) -> None:
        # AUDIT-TRANSITIVE-AC08: an endless output whose lines end in `\r` is
        # cut at the AC07 line limit like one whose lines end in `\n`.
        from specone.stack import locks

        go = FakeGo(endless=True, newline=b"\r")
        with mock.patch.object(locks, "LOCK_TREE_MAX_EDGES", 30):
            payload, fake, _tmp, _bytes = self.run_go(go)
        self.assertTrue(go.killed, "the go process was not killed at the line limit")
        self.assertLessEqual(
            go.bytes_read,
            31 * len(GO_NOISE_LINE) + self.CHUNK_SLACK,
            f"read {go.bytes_read} bytes past a 30-line limit of \\r lines",
        )
        self.unavailable(payload, fake)


# --- AUDIT-TRANSITIVE review fixes F15, F16, F20, F22 --------------------------------

YARN_PATCH = "patch:ms@npm%3A2.1.3#./.yarn/patches/ms-npm-2.1.3-abc.patch"
YARN_BERRY_PATCH_LOCK = (
    YARN_BERRY_LOCK.replace(
        "    qs: 6.10.0\n  checksum: dddd",
        "    qs: 6.10.0\n"
        f'    ms: "{YARN_PATCH}::locator=web%40workspace%3A."\n'
        '    gen: "exec:gen.js"\n'
        "  checksum: dddd",
    )
    + f"""
"ms@npm:2.1.3":
  version: 2.1.3
  resolution: "ms@npm:2.1.3"
  dependencies:
    tiny: 1.0.0
  checksum: iiii
  languageName: node
  linkType: hard

"ms@{YARN_PATCH}::locator=web%40workspace%3A.":
  version: 2.1.3
  resolution: "ms@{YARN_PATCH}::version=2.1.3&hash=abc123&locator=web%40workspace%3A."
  dependencies:
    tiny: 1.0.0
  checksum: jjjj
  languageName: node
  linkType: hard

"tiny@npm:1.0.0":
  version: 1.0.0
  resolution: "tiny@npm:1.0.0"
  checksum: kkkk
  languageName: node
  linkType: hard

"gen@exec:gen.js":
  version: 1.0.0
  resolution: "gen@exec:gen.js#exec:gen.js::hash=mmmm&locator=web%40workspace%3A."
  dependencies:
    execchild: 1.0.0
  languageName: node
  linkType: hard

"execchild@npm:1.0.0":
  version: 1.0.0
  resolution: "execchild@npm:1.0.0"
  checksum: llll
  languageName: node
  linkType: hard
"""
)
YARN_V1_PATCH_LOCK = (
    YARN_V1_LOCK.replace(
        '    qs "6.10.0"\n',
        '    qs "6.10.0"\n    ms "patch:ms@npm:2.1.3#./patches/ms.patch"\n    gen "exec:gen.js"\n',
    )
    + """
ms@2.1.3:
  version "2.1.3"
  resolved "https://registry.yarnpkg.com/ms/-/ms-2.1.3.tgz#iiii"
  integrity sha512-IIII
  dependencies:
    tiny "1.0.0"

tiny@1.0.0:
  version "1.0.0"
  resolved "https://registry.yarnpkg.com/tiny/-/tiny-1.0.0.tgz#kkkk"
  integrity sha512-KKKK

"gen@exec:gen.js":
  version "1.0.0"
  dependencies:
    execchild "1.0.0"

execchild@1.0.0:
  version "1.0.0"
  resolved "https://registry.yarnpkg.com/execchild/-/execchild-1.0.0.tgz#llll"
  integrity sha512-LLLL
"""
)
YARN_PATCHED = {("npm", "ms", "2.1.3"): ["express"], ("npm", "tiny", "1.0.0"): ["express"]}

# Runs in a child process, so a slow walk can be stopped: builds a crafted
# yarn.lock (one entry with 50,000 header specs, one entry naming each of them
# as a child, 2,000 direct dependencies) and times `transitive_packages`.
YARN_WORK_SCRIPT = r"""
import json, sys, time
sys.path.insert(0, sys.argv[1])
from specone.stack import locks
n, d = 50_000, 2_000
reg = "https://registry.yarnpkg.com"
lines = ["# yarn lockfile v1", ""]
lines.append(", ".join(f"big@^1.{i}.0" for i in range(n)) + ":")
lines += ['  version "1.0.0"', f'  resolved "{reg}/big/-/big-1.0.0.tgz#aa"', ""]
lines += ["hub@^1.0.0:", '  version "1.0.0"', f'  resolved "{reg}/hub/-/hub-1.0.0.tgz#bb"']
lines.append("  dependencies:")
lines += [f'    big "^1.{i}.0"' for i in range(n)]
lines.append("")
for j in range(d):
    lines += [f"d{j}@^1.0.0:", '  version "1.0.0"', f'  resolved "{reg}/d{j}/-/d{j}-1.0.0.tgz#cc"']
    lines += ["  dependencies:", '    hub "^1.0.0"', ""]
text = "\n".join(lines) + "\n"
resolved = {f"d{j}": "1.0.0" for j in range(d)}
start = time.monotonic()
try:
    locks.transitive_packages("yarn.lock", text, ".", set(resolved), resolved=resolved)
    outcome = "tree"
except ValueError:
    outcome = "ValueError"
print(json.dumps({"elapsed": time.monotonic() - start, "outcome": outcome}))
"""


PDM_WORK_SCRIPT = r"""
import json, sys, time
sys.path.insert(0, sys.argv[1])
from specone.stack import locks
n, d = 50_000, 100_000
lines = ['[metadata]', 'lock_version = "4.4.1"', '']
deps = ", ".join('"big>=1"' for _ in range(d))
lines += ['[[package]]', 'name = "hub"', 'version = "1.0.0"', f'dependencies = [{deps}]', '']
for i in range(n):
    lines += ['[[package]]', 'name = "big"', f'version = "1.{i}.0"', '']
text = "\n".join(lines) + "\n"
start = time.monotonic()
try:
    locks.transitive_packages("pdm.lock", text, ".", {"hub"}, extras={})
    outcome = "tree"
except ValueError:
    outcome = "ValueError"
print(json.dumps({"elapsed": time.monotonic() - start, "outcome": outcome}))
"""


class TransitiveReviewFixesTest(AuditTestCase):
    """AUDIT-TRANSITIVE-AC02 and AC04: review fixes F15, F16, F20 and F22."""

    def test_AUDIT_TRANSITIVE_AC02_text_go_indirect_drops_direct_only_line(self) -> None:
        # AUDIT-TRANSITIVE-AC02 (fix F15): an npm app and a Python app with no
        # lockfile, plus a Go app with a checked `// indirect` module whose graph
        # cannot be listed (no `go` tool): the text output leaves out "checked
        # direct dependencies only", as GO-AUDIT does.
        files = {
            **GO_FILES,
            "web/package.json": '{"name": "web", "dependencies": {"lodash": "4.17.20"}}\n',
            "api/requirements.txt": "requests==2.19.0\n",
        }
        keys = {*GO_KEYS, ("npm", "lodash", "4.17.20"), ("PyPI", "requests", "2.19.0")}
        go = FakeGo(error=FileNotFoundError(2, "No such file or directory", "go"))
        with temp_dir() as tmp, go_tool(go, present=False):
            code, out, err = self.cli(write(tmp, files), fake=fake_for(keys))
        self.assertEqual(code, 0, err)
        self.assertIn(
            f"checked {len(keys) + 1} dependency version(s)", out
        )  # + one Go stdlib query (AUDIT-GO-STDLIB-AC01)
        self.assertIn("go_graph_unavailable", out)
        self.assertNotIn("checked direct dependencies only", out)

    def test_AUDIT_TRANSITIVE_AC04_yarn_patch_walked_exec_never_sent(self) -> None:
        # AUDIT-TRANSITIVE-AC04 (fix F16): a yarn `patch:` dependency (v1 and
        # berry) is walked into its `npm:` package, which is sent once with its
        # own children; an `exec:` entry and what only it reaches are never sent.
        expected = NODE_DIRECT | set(NPM_TRANSITIVE) | set(YARN_PATCHED)
        locks = {"yarn v1": YARN_V1_PATCH_LOCK, "yarn berry": YARN_BERRY_PATCH_LOCK}
        for case, lock in locks.items():
            with self.subTest(case=case):
                fake = fake_for(expected | {("npm", "gen", "1.0.0"), ("npm", "execchild", "1.0.0")})
                files = {"web/package.json": YARN_PACKAGE_JSON, "web/yarn.lock": lock}
                with temp_dir() as tmp:
                    code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
                self.assertEqual(code, 0, err)
                payload = json.loads(out)
                sent: list[tuple[str, str, str]] = []
                for body in fake.batch_calls():
                    assert isinstance(body, dict)
                    sent += [
                        (q["package"]["ecosystem"], q["package"]["name"], q["version"])
                        for q in body["queries"]
                    ]
                self.assertEqual(sent.count(("npm", "ms", "2.1.3")), 1, f"sent: {sent}")
                names = {name for _eco, name, _v in sent}
                self.assertNotIn("gen", names, "the exec: entry was sent")
                self.assertNotIn("execchild", names, "an entry only exec: reaches was sent")
                self.assertEqual(set(sent), expected)
                rows = {(r["ecosystem"], r["name"], r["version"]): r for r in payload["packages"]}
                for key, via in YARN_PATCHED.items():
                    self.assertIs(rows[key].get("transitive", "missing"), True)
                    self.assertEqual(rows[key].get("via", "missing"), via)
                self.assertEqual(check(payload, load_schema("audit-1")), [])

    def test_AUDIT_TRANSITIVE_AC04_crafted_yarn_lock_bounded_work(self) -> None:
        # AUDIT-TRANSITIVE-AC04 (fix F20): a crafted yarn.lock (an entry with
        # 50,000 header specs, another naming each as a child, 2,000 direct
        # dependencies) finishes within 20 seconds (slow CI runners), with a tree or the edge-limit
        # ValueError; the fixture is built in code, never stored on disk.
        from specone.stack import locks

        src = str(Path(locks.__file__).resolve().parents[2])
        try:
            done = subprocess.run(
                [sys.executable, "-c", YARN_WORK_SCRIPT, src],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except subprocess.TimeoutExpired:
            self.fail("transitive_packages on the crafted yarn.lock ran over 30 s")
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        result = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertIn(result["outcome"], ("tree", "ValueError"))
        self.assertLess(result["elapsed"], 20.0, f"walk took {result['elapsed']:.1f} s")

    def test_AUDIT_TRANSITIVE_AC04_crafted_pdm_lock_bounded_work(self) -> None:
        # AUDIT-TRANSITIVE-AC04 (fix F25): a crafted pdm.lock (one entry with
        # 100,000 equal dependency strings, 50,000 entries of that name)
        # finishes within 20 seconds (slow CI runners), with a tree or the edge-limit ValueError.
        from specone.stack import locks

        src = str(Path(locks.__file__).resolve().parents[2])
        try:
            done = subprocess.run(
                [sys.executable, "-c", PDM_WORK_SCRIPT, src],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except subprocess.TimeoutExpired:
            self.fail("transitive_packages on the crafted pdm.lock ran over 30 s")
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        result = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertIn(result["outcome"], ("tree", "ValueError"))
        self.assertLess(result["elapsed"], 20.0, f"walk took {result['elapsed']:.1f} s")

    def test_AUDIT_TRANSITIVE_AC04_bad_pyproject_keeps_pdm_tree(self) -> None:
        # AUDIT-TRANSITIVE-AC04 (fix F23): a wrongly typed
        # `[tool.pdm.dev-dependencies]` in the app's pyproject.toml does not
        # drop a readable pdm.lock's tree: its packages are still sent and no
        # `lock_tree_unreadable` warning blames the lockfile.
        pyproject = PDM_PYPROJECT + '\n[tool.pdm]\ndev-dependencies = "not a table"\n'
        files = {"api/pyproject.toml": pyproject, "api/pdm.lock": PDM_LOCK}
        fake = fake_for(PDM_DIRECT | set(PDM_TRANSITIVE))
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        # With no readable extras, only the `httpx[socks]` entry's socksio is
        # out of reach; every other locked package is still sent.
        extras_only = {("PyPI", "socksio", "1.0.0")}
        sent = sent_keys(fake)
        self.assertTrue(set(PDM_TRANSITIVE) - extras_only <= sent)
        self.assertFalse(extras_only & sent)
        codes = [w.get("code") for w in payload["warnings"]]
        self.assertNotIn("lock_tree_unreadable", codes)

    def test_AUDIT_TRANSITIVE_AC04_pnpm_long_lock_version_not_echoed(self) -> None:
        # AUDIT-TRANSITIVE-AC04 (fix F22): a `pnpm-lock.yaml` whose
        # `lockfileVersion` is 5,000 `x` characters gives one
        # `lock_tree_unreadable` warning naming the lockfile; its message is
        # under 300 characters and does not repeat the raw value.
        raw = "x" * 5000
        lock = PNPM_V6_LOCK.replace("lockfileVersion: '6.0'", f"lockfileVersion: '{raw}'", 1)
        self.assertIn(raw, lock)
        files = {"web/package.json": NODE_PACKAGE_JSON, "web/pnpm-lock.yaml": lock}
        fake = fake_for(NODE_DIRECT | set(NPM_TRANSITIVE))
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, files), "--json", fake=fake)
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        warnings = [w for w in payload["warnings"] if w.get("code") == "lock_tree_unreadable"]
        self.assertEqual(len(warnings), 1, f"warnings: {str(payload['warnings'])[:400]}")
        message = warnings[0]["message"]
        self.assertIn("web/pnpm-lock.yaml", message)
        self.assertLess(len(message), 300, f"message is {len(message)} chars")
        self.assertNotIn("x" * 50, message)


if __name__ == "__main__":
    unittest.main()
