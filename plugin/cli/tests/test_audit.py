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
import tempfile
import unittest
import urllib.error
from collections.abc import Iterator, Mapping
from pathlib import Path
from types import ModuleType
from typing import Any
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
        self.assertEqual(locks.read_package_lock(lock, ""), {"a": "1.0.0"})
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
            self.assertEqual(
                result["properties"]["waiver"], {"by": "Dev", "reason": reason, "at": DATE}
            )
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


if __name__ == "__main__":
    unittest.main()
