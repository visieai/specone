"""Tests for the Go standard library check in `specone audit` (spec: AUDIT-GO-STDLIB).

Every test name carries the AC it covers. No test touches the network or
runs a real `go`: the GO-AUDIT base class patches the transport and every
`go` call, and OSV answers come from the fake in `tests/osv_records.py`.
"""

from __future__ import annotations

import json
import re
import unittest
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import portable_skill_text, with_linked_parts
from tests.osv_records import FakeOsv
from tests.schema_check import check, load_schema
from tests.test_audit import temp_dir, write
from tests.test_go_audit import GoAuditTestCase
from tests.test_skill_wording import copies as skill_copies

STDLIB_ID = "GO-2099-0100"  # made up, like every record in osv_records.py
STDLIB_RECORD: dict[str, Any] = {
    "id": STDLIB_ID,
    "summary": "net/http reads past a header",
    "aliases": ["CVE-2099-0100"],
    "database_specific": {"severity": "HIGH"},
    "affected": [
        {
            "package": {"ecosystem": "Go", "name": "stdlib"},
            "ranges": [
                {
                    "type": "SEMVER",
                    "events": [{"introduced": "0"}, {"fixed": "1.22.5"}],
                }
            ],
        }
    ],
}


def go_mod(*lines: str, module: str = "example.com/svc") -> str:
    """A go.mod with the module line and the given lines, one per line."""
    return "\n".join([f"module {module}", "", *lines]) + "\n"


def stdlib_queries(fake: FakeOsv) -> list[tuple[str, str, str]]:
    """The `stdlib` queries the fake OSV got, in order, as (ecosystem, name, version)."""
    found = []
    for method, path, body in fake.calls:
        if method == "POST" and path == "/querybatch" and isinstance(body, dict):
            for query in body["queries"]:
                package = query["package"]
                if package["name"] == "stdlib":
                    found.append((package["ecosystem"], package["name"], query["version"]))
    return found


def stdlib(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The payload's `go_stdlib` list (an assertion failure when it is missing)."""
    if "go_stdlib" not in payload:
        raise AssertionError("the audit payload has no go_stdlib field")
    items: list[dict[str, Any]] = payload["go_stdlib"]
    return items


class StdlibCase(GoAuditTestCase):
    """Runs `specone audit` on small Go projects."""

    def audit_json(
        self, files: Mapping[str, str], fake: FakeOsv | None = None, *args: str
    ) -> tuple[int, dict[str, Any], FakeOsv]:
        """Runs `specone audit --json` with a fake OSV; returns exit, payload and the fake."""
        fake = fake or FakeOsv(hits={}, records={})
        with temp_dir() as tmp:
            code, out, err = self.cli(write(tmp, files), "--json", *args, fake=fake)
        try:
            payload = json.loads(out)
        except ValueError:
            self.fail(f"no JSON (exit {code}): {err[-300:]}")
        return code, payload, fake

    def audit_text(self, files: Mapping[str, str], fake: FakeOsv | None = None) -> str:
        """Runs `specone audit` (text) with a fake OSV."""
        fake = fake or FakeOsv(hits={}, records={})
        with temp_dir() as tmp:
            _code, out, _err = self.cli(write(tmp, files), fake=fake)
        return out

    def stdlib_row(self, payload: Mapping[str, Any]) -> list[dict[str, Any]]:
        """The `not_checkable` rows for the standard library."""
        return [r for r in payload["not_checkable"] if r["name"] == "stdlib"]


class OneQueryAC01(StdlibCase):
    """AUDIT-GO-STDLIB-AC01: one stdlib query per Go app, and it says which version."""

    def test_AUDIT_GO_STDLIB_AC01_toolchain_line_is_sent(self) -> None:
        # AUDIT-GO-STDLIB-AC01: `toolchain go1.22.3` above `go 1.22` sends 1.22.3.
        files = {"svc/go.mod": go_mod("go 1.22", "toolchain go1.22.3")}
        code, payload, fake = self.audit_json(files)
        self.assertEqual(code, 0)
        self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.22.3")])
        self.assertEqual(
            stdlib(payload),
            [
                {
                    "app": "svc",
                    "version": "1.22.3",
                    "directive": "toolchain",
                    "written": "go1.22.3",
                    "source": "svc/go.mod",
                    "line": 4,
                }
            ],
        )
        self.assertEqual(check(payload, load_schema("audit-1")), [])

    def test_AUDIT_GO_STDLIB_AC01_go_line_minor_sends_dot_zero(self) -> None:
        # AUDIT-GO-STDLIB-AC01: `go 1.22` sends `1.22.0`; `go 1.16` sends `1.16.0`.
        for written, sent in (("1.22", "1.22.0"), ("1.16", "1.16.0"), ("1.21.4", "1.21.4")):
            with self.subTest(go=written):
                _code, payload, fake = self.audit_json({"go.mod": go_mod(f"go {written}")})
                self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", sent)])
                item = stdlib(payload)[0]
                self.assertEqual(
                    (item["directive"], item["written"], item["source"], item["line"]),
                    ("go", written, "go.mod", 3),
                )

    def test_AUDIT_GO_STDLIB_AC01_versions_compare_by_number(self) -> None:
        # AUDIT-GO-STDLIB-AC01: `1.22.10` is higher than `1.22.9`; `1.22` equals `1.22.0`.
        cases = (
            (("go 1.22.9", "toolchain go1.22.10"), ("toolchain", "1.22.10")),
            (("go 1.22", "toolchain go1.22.0"), ("toolchain", "1.22.0")),
        )
        for lines, want in cases:
            with self.subTest(lines=lines):
                _code, payload, _fake = self.audit_json({"go.mod": go_mod(*lines)})
                item = stdlib(payload)[0]
                self.assertEqual((item["directive"], item["version"]), want)

    def test_AUDIT_GO_STDLIB_AC01_advisory_row_and_sarif_location(self) -> None:
        # AUDIT-GO-STDLIB-AC01: a stdlib advisory is a direct Go row at the line used,
        # in `packages[]`, with `upgrade_to`, and counted once in `checked`.
        fake = FakeOsv(
            hits={("Go", "stdlib", "1.22.3"): [STDLIB_ID]}, records={STDLIB_ID: STDLIB_RECORD}
        )
        files = {
            "a/go.mod": go_mod("go 1.22", "toolchain go1.22.3", module="example.com/a"),
            "b/go.mod": go_mod("go 1.22.3", module="example.com/b"),
        }
        _code, payload, fake = self.audit_json(files, fake)
        self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.22.3")])
        self.assertEqual(payload["checked"], 1)
        [item] = payload["advisories"]
        self.assertEqual((item["package"], item["version"]), ("stdlib", "1.22.3"))
        self.assertEqual((item["transitive"], item["via"]), (False, []))
        self.assertEqual(item["upgrade_to"], "1.22.5")
        self.assertEqual(
            item["apps"],
            [
                {"app": "a", "source": "a/go.mod", "line": 4},
                {"app": "b", "source": "b/go.mod", "line": 3},
            ],
        )
        [row] = payload["packages"]
        self.assertEqual((row["name"], row["upgrade_to"]), ("stdlib", "1.22.5"))
        self.assertEqual([i["app"] for i in stdlib(payload)], ["a", "b"])
        self.assertEqual(check(payload, load_schema("audit-1")), [])

    def test_AUDIT_GO_STDLIB_AC01_different_versions_one_query_each(self) -> None:
        # AUDIT-GO-STDLIB-AC01: apps on different versions give one query each.
        files = {
            "a/go.mod": go_mod("go 1.21", module="example.com/a"),
            "b/go.mod": go_mod("go 1.22", module="example.com/b"),
        }
        _code, payload, fake = self.audit_json(files)
        self.assertEqual(
            sorted(stdlib_queries(fake)), [("Go", "stdlib", "1.21.0"), ("Go", "stdlib", "1.22.0")]
        )
        self.assertEqual(payload["checked"], 2)

    def test_AUDIT_GO_STDLIB_AC01_text_line_per_item(self) -> None:
        # AUDIT-GO-STDLIB-AC01: one text line per item, and the sent count includes it.
        out = self.audit_text({"svc/go.mod": go_mod("go 1.22", "toolchain go1.22.3")})
        self.assertIn(
            "Go standard library 1.22.3 for svc (from the toolchain line, svc/go.mod:4)", out
        )
        self.assertIn("sent 1 package name(s) and version(s)", out)

    def test_AUDIT_GO_STDLIB_AC01_no_go_app_no_query(self) -> None:
        # AUDIT-GO-STDLIB-AC01: no Go app: no stdlib query, `go_stdlib: []`, no text line.
        files = {"api/requirements.txt": "requests==2.19.0\n"}
        _code, payload, fake = self.audit_json(files)
        self.assertEqual(stdlib_queries(fake), [])
        self.assertEqual(stdlib(payload), [])
        self.assertNotIn("Go standard library", self.audit_text(files))


class OddVersionsAC02(StdlibCase):
    """AUDIT-GO-STDLIB-AC02: missing, odd or unreadable Go versions."""

    def test_AUDIT_GO_STDLIB_AC02_odd_toolchain_uses_go_line(self) -> None:
        # AUDIT-GO-STDLIB-AC02: a toolchain that is not `go` plus a release version,
        # or is lower than the go line, is not used.
        for toolchain in ("go1.21rc2", "default", "go1.22.3-custom", "1.22.3", "go1.21.9"):
            with self.subTest(toolchain=toolchain):
                files = {"go.mod": go_mod("go 1.22", f"toolchain {toolchain}")}
                _code, payload, fake = self.audit_json(files)
                self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.22.0")])
                self.assertEqual(stdlib(payload)[0]["directive"], "go")

    def test_AUDIT_GO_STDLIB_AC02_toolchain_when_go_line_unusable(self) -> None:
        # AUDIT-GO-STDLIB-AC02: `go 1.21rc2` with `toolchain go1.22.3` sends the toolchain.
        files = {"go.mod": go_mod("go 1.21rc2", "toolchain go1.22.3")}
        _code, payload, fake = self.audit_json(files)
        self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.22.3")])
        self.assertEqual(stdlib(payload)[0]["directive"], "toolchain")

    def test_AUDIT_GO_STDLIB_AC02_no_usable_version_gives_a_row(self) -> None:
        # AUDIT-GO-STDLIB-AC02: no usable line: no query, one `not_checkable` row,
        # and the modules are still checked.
        module = "github.com/single/one"
        for lines in ((), ("go 1.21rc2",), ("go go1.22",), ("go 1",), ("go 1.22 1.23",)):
            with self.subTest(lines=lines):
                files = {"svc/go.mod": go_mod(*lines, f"require {module} v1.2.3")}
                code, payload, fake = self.audit_json(files)
                self.assertEqual(code, 0)
                self.assertEqual(stdlib_queries(fake), [])
                self.assertEqual(stdlib(payload), [])
                self.assertEqual(
                    self.stdlib_row(payload),
                    [
                        {
                            "app": "svc",
                            "name": "stdlib",
                            "ecosystem": "go",
                            "constraint": None,
                            "source": "svc/go.mod",
                            "line": None,
                            "reason": "no released Go version in the go or toolchain line",
                        }
                    ],
                )
                self.assertEqual(payload["checked"], 1, "the module is still checked")

    def test_AUDIT_GO_STDLIB_AC02_unreadable_go_mod_gives_the_row(self) -> None:
        # AUDIT-GO-STDLIB-AC02: a go.mod that is not UTF-8 gives the row next to
        # `manifest_invalid`; exit 0.
        with temp_dir() as tmp:
            (tmp / "svc").mkdir()
            (tmp / "svc" / "go.mod").write_bytes(b"module x\n\ngo 1.22\n\xff\xfe\n")
            code, out, _err = self.cli(tmp, "--json", fake=FakeOsv(hits={}, records={}))
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(len(self.stdlib_row(payload)), 1)
        self.assertIn("manifest_invalid", [w["code"] for w in payload["warnings"]])

    def test_AUDIT_GO_STDLIB_AC02_first_lines_only_not_in_blocks(self) -> None:
        # AUDIT-GO-STDLIB-AC02: only the first go and toolchain lines count; a line
        # inside a require block never does.
        text = go_mod(
            "go 1.21",
            "go 1.23",
            "require (",
            "\ttoolchain go1.30.0",
            ")",
        )
        _code, _payload, fake = self.audit_json({"go.mod": text})
        self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.21.0")])

    def test_AUDIT_GO_STDLIB_AC02_go_work_not_read_and_crlf_same(self) -> None:
        # AUDIT-GO-STDLIB-AC02: go.work is not read; CRLF gives the same query and line.
        lf = go_mod("go 1.22", "toolchain go1.22.3")
        files = {"svc/go.mod": lf, "go.work": "go 1.25\n\nuse ./svc\n"}
        _code, lf_payload, fake = self.audit_json(files)
        self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.22.3")])
        crlf = {"svc/go.mod": lf.replace("\n", "\r\n")}
        _code, crlf_payload, fake = self.audit_json(crlf)
        self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.22.3")])
        self.assertEqual(stdlib(crlf_payload), stdlib(lf_payload))


class OfflinePrivateAC03(StdlibCase):
    """AUDIT-GO-STDLIB-AC03: offline, private settings and re-runs."""

    def test_AUDIT_GO_STDLIB_AC03_offline_exits_1_writes_nothing(self) -> None:
        # AUDIT-GO-STDLIB-AC03: offline: today's OSV error, exit 1, no report.
        def offline(method: str, path: str, body: object | None) -> object:
            raise OSError("offline")

        with temp_dir() as tmp:
            write(tmp, {"go.mod": go_mod("go 1.22")})
            code, _out, _err = self.cli(tmp, "--json", fake=offline)
            self.assertEqual(code, 1)
            self.assertFalse((tmp / ".specone" / "reports").exists())

    def test_AUDIT_GO_STDLIB_AC03_goprivate_never_withholds_stdlib(self) -> None:
        # AUDIT-GO-STDLIB-AC03: no GOPRIVATE pattern moves the stdlib query, `*` too.
        for value in ("*", "stdlib", "std*"):
            with self.subTest(goprivate=value), mock.patch.dict("os.environ", {"GOPRIVATE": value}):
                _code, payload, fake = self.audit_json({"go.mod": go_mod("go 1.22")})
                self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.22.0")])
                self.assertEqual(self.stdlib_row(payload), [])

    def test_AUDIT_GO_STDLIB_AC03_no_go_command_and_same_rerun(self) -> None:
        # AUDIT-GO-STDLIB-AC03: no Go command finds the version (go.mod read as text),
        # a re-run gives the same queries and list, and a failed `go mod graph`
        # still sends the stdlib query.
        files = {
            "go.mod": go_mod("go 1.22", "require github.com/indirect/three v1.0.0 // indirect")
        }
        first = self.audit_json(files)
        second = self.audit_json(files)
        self.assertEqual(stdlib_queries(first[2]), stdlib_queries(second[2]))

        def shown(payload: Mapping[str, Any]) -> list[tuple[Any, ...]]:
            # The root app is named after its (temporary) folder, so leave the name out.
            return [
                (i["version"], i["directive"], i["written"], i["source"], i["line"])
                for i in stdlib(payload)
            ]

        self.assertEqual(shown(first[1]), shown(second[1]))
        self.assertIn(("Go", "stdlib", "1.22.0"), stdlib_queries(first[2]))
        for args, _kwargs in self.go.calls + self.go.popen_calls:
            self.assertNotIn("version", [str(a) for a in args])


SECURITY = "security"


def skill_texts() -> dict[str, str]:
    """Both copies of the security skill with their linked parts, whitespace joined."""
    return {
        label: " ".join(with_linked_parts(Path(p)).split())
        for label, p in skill_copies(SECURITY).items()
    }


class SkillAC04(unittest.TestCase):
    """AUDIT-GO-STDLIB-AC04: the security skill shows and fixes a stdlib advisory."""

    def each(self, *patterns: str, absent: tuple[str, ...] = ()) -> None:
        """Asserts each pattern is in (and each `absent` one out of) both copies."""
        for label, text in skill_texts().items():
            for pattern in patterns:
                with self.subTest(copy=label, pattern=pattern):
                    self.assertRegex(text, re.compile(pattern, re.I))
            for pattern in absent:
                with self.subTest(copy=label, absent=pattern):
                    self.assertNotRegex(text, re.compile(pattern, re.I))

    def test_AUDIT_GO_STDLIB_AC04_step4_shows_the_go_version(self) -> None:
        # AUDIT-GO-STDLIB-AC04: step 4 says what is checked for Go and shows each
        # `go_stdlib` item and each stdlib `not_checkable` row, also with no advisory.
        self.each(
            re.escape(
                "For Go, every go.mod `require` is checked, and the Go standard library "
                "at the version in `go_stdlib`"
            ),
            re.escape('"Go standard library <version> for <app>, from the <directive> line"'),
            r"stdlib `not_checkable` row[^.]*reason[^.]*also when there is no advisory",
        )

    def test_AUDIT_GO_STDLIB_AC04_name_and_fix_line(self) -> None:
        # AUDIT-GO-STDLIB-AC04: the item is "Go standard library (stdlib)" and its fix
        # is "use Go <upgrade_to> or later".
        self.each(r'"Go standard library \(stdlib\)"', r'"use Go <upgrade_to> or later"')

    def test_AUDIT_GO_STDLIB_AC04_only_go_get_toolchain(self) -> None:
        # AUDIT-GO-STDLIB-AC04: the only command is `go get toolchain@go<upgrade_to>`
        # in each app's folder; never `go get stdlib@` or `go mod tidy` for this row;
        # then the CI and Docker note.
        self.each(
            r"`go get toolchain@go<upgrade_to>`[^.]*app's folder[^.]*once per app",
            r"never `go get stdlib@\.\.\.` and never `go mod tidy` for (this|a stdlib) row",
            r"CI, Docker images and deploys must also build with Go <upgrade_to> or later",
        )

    def test_AUDIT_GO_STDLIB_AC04_one_plan_row_per_app_no_release_age(self) -> None:
        # AUDIT-GO-STDLIB-AC04: one upgrade-plan row per app; no 14-day note for it.
        self.each(
            r"stdlib row is one row of the upgrade plan per app",
            r"14-day release-age note does not apply to (it|a stdlib row)",
        )

    def test_AUDIT_GO_STDLIB_AC04_old_go_and_no_fix_and_failure(self) -> None:
        # AUDIT-GO-STDLIB-AC04: below 1.21.0 no command and an open item; no fixed
        # version goes to the AUDIT-NO-FIX mitigate/waive question; a failed
        # `go get toolchain` leaves an open item.
        self.each(
            r"`upgrade_to` (is )?lower than 1\.21\.0[^.]*no `go get toolchain` command",
            r"Go before 1\.21 ignores the `toolchain` line",
            r'"no fixed Go version published"',
            r"`stdlib` row `replace` is not offered: `mitigate` and `waive` only",
            r"failed `go get toolchain@\.\.\.`[^.]*open item",
        )

    def test_AUDIT_GO_STDLIB_AC04_portable_equals_rendered(self) -> None:
        # AUDIT-GO-STDLIB-AC04: the portable copy equals the rendered plugin skill,
        # and a CRLF checkout reads the same text.
        portable = skill_copies(SECURITY)["portable"]
        self.assertEqual(Path(portable).read_text(encoding="utf-8"), portable_skill_text(SECURITY))
        for label, path in skill_copies(SECURITY).items():
            crlf = with_linked_parts(Path(path)).replace("\n", "\r\n")
            with self.subTest(copy=label):
                self.assertIn('"use Go <upgrade_to> or later"', " ".join(crlf.split()))


class FixTextAC04(StdlibCase):
    """AUDIT-GO-STDLIB-AC04: the stdlib advisory's fix text names the Go version."""

    def test_AUDIT_GO_STDLIB_AC04_next_says_use_go_not_upgrade_stdlib(self) -> None:
        fake = FakeOsv(
            hits={("Go", "stdlib", "1.22.0"): [STDLIB_ID]}, records={STDLIB_ID: STDLIB_RECORD}
        )
        _code, payload, _fake = self.audit_json({"go.mod": go_mod("go 1.22")}, fake)
        self.assertIn(f"use Go 1.22.5 or later ({STDLIB_ID})", payload["next"])
        self.assertNotIn("upgrade stdlib", payload["next"])


if __name__ == "__main__":
    unittest.main()
