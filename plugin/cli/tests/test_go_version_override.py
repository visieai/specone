"""Tests for `[audit] go_version` in `specone audit` (spec: GO-VERSION-OVERRIDE).

Every test name carries the AC it covers. No test touches the network or
runs a real `go`: the GO-AUDIT base class patches the transport and every
`go` call, and OSV answers come from the fake in `tests/osv_records.py`.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Any, cast

from tests.flow_support import portable_skill_text, with_linked_parts
from tests.osv_records import FakeOsv
from tests.schema_check import check, load_schema
from tests.test_audit import chdir, temp_dir, write
from tests.test_audit_go_stdlib import (
    STDLIB_ID,
    STDLIB_RECORD,
    StdlibCase,
    go_mod,
    skill_texts,
    stdlib,
    stdlib_queries,
)
from tests.test_skill_wording import copies as skill_copies

CONFIG = ".specone/config.toml"
ERROR = (
    '[audit] go_version must be a Go release version in quotes, such as "1.23.4"'
    " (digits only: <major>.<minor> or <major>.<minor>.<patch>)"
)
MODULE = "github.com/single/one"


def config(value: str) -> str:
    """A config with `[audit] go_version = <value>` (the TOML text as given)."""
    return f"[audit]\ngo_version = {value}\n"


TWO_APPS = {
    CONFIG: config('"1.23.4"'),
    "b/go.mod": go_mod("go 1.22", "toolchain go1.22.3", module="example.com/b"),
    "a/go.mod": go_mod("go 1.21", f"require {MODULE} v1.2.3", module="example.com/a"),
}


def item(app: str, version: str = "1.23.4", written: str = "1.23.4") -> dict[str, Any]:
    """The `go_stdlib` item of an app checked at the configured version."""
    return {
        "app": app,
        "version": version,
        "directive": "config",
        "written": written,
        "source": CONFIG,
        "line": None,
    }


class OverrideAC01(StdlibCase):
    """GO-VERSION-OVERRIDE-AC01: the setting replaces the go.mod version."""

    def test_GO_VERSION_OVERRIDE_AC01_one_query_and_items_for_every_app(self) -> None:
        # GO-VERSION-OVERRIDE-AC01: one stdlib query at the setting, go.mod lines
        # unused; one `config` item per app, sorted; module queries unchanged.
        code, payload, fake = self.audit_json(TWO_APPS)
        self.assertEqual(code, 0)
        self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.23.4")])
        self.assertEqual(stdlib(payload), [item("a"), item("b")])
        sent = [
            q["package"]["name"]
            for _m, _p, b in fake.calls
            for q in cast(dict[str, Any], b)["queries"]
        ]
        self.assertIn(MODULE, sent)
        self.assertEqual(check(payload, load_schema("audit-1")), [])

    def test_GO_VERSION_OVERRIDE_AC01_minor_sends_dot_zero_and_lower_is_used(self) -> None:
        # GO-VERSION-OVERRIDE-AC01: "1.23" sends 1.23.0; a setting lower than
        # go.mod is used as written, with no warning.
        files = {CONFIG: config('"1.20"'), "svc/go.mod": go_mod("go 1.22")}
        _code, payload, fake = self.audit_json(files)
        self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.20.0")])
        self.assertEqual(stdlib(payload), [item("svc", "1.20.0", "1.20")])
        self.assertEqual(payload["warnings"], [])

    def test_GO_VERSION_OVERRIDE_AC01_text_line_per_item(self) -> None:
        # GO-VERSION-OVERRIDE-AC01: the text run sends the same query and says
        # where the version came from.
        fake = FakeOsv(hits={}, records={})
        out = self.audit_text(TWO_APPS, fake)
        self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.23.4")])
        for app in ("a", "b"):
            self.assertIn(
                f"Go standard library 1.23.4 for {app} "
                "(from [audit] go_version, .specone/config.toml)",
                out,
            )

    def test_GO_VERSION_OVERRIDE_AC01_advisory_apps_and_sarif_without_line(self) -> None:
        # GO-VERSION-OVERRIDE-AC01: the advisory lists every app with its own
        # go.mod and no line; its SARIF results point at that go.mod with no line.
        fake = FakeOsv(
            hits={("Go", "stdlib", "1.23.4"): [STDLIB_ID]}, records={STDLIB_ID: STDLIB_RECORD}
        )
        with temp_dir() as tmp:
            root = write(tmp, {**TWO_APPS, "in.json": '{"findings": []}'})
            with chdir(root):
                code, out, _err = self.cli(
                    root, "--sarif", "r.sarif", "--input", "in.json", "--json", fake=fake
                )
            sarif = json.loads((root / "r.sarif").read_text(encoding="utf-8"))
        self.assertEqual(code, 0, out)
        [advisory] = json.loads(out)["advisories"]
        self.assertEqual(
            advisory["apps"],
            [
                {"app": "a", "source": "a/go.mod", "line": None},
                {"app": "b", "source": "b/go.mod", "line": None},
            ],
        )
        locations = [r["locations"][0]["physicalLocation"] for r in sarif["runs"][0]["results"]]
        self.assertEqual(
            [(p["artifactLocation"]["uri"], "region" in p) for p in locations],
            [("a/go.mod", False), ("b/go.mod", False)],
        )

    def test_GO_VERSION_OVERRIDE_AC01_unusable_or_unreadable_go_mod_still_checked(self) -> None:
        # GO-VERSION-OVERRIDE-AC01: no usable go line, or a go.mod that is not
        # UTF-8: the app still gets its item and the query, no stdlib row;
        # `manifest_invalid` stays.
        fake = FakeOsv(hits={}, records={})
        with temp_dir() as tmp:
            write(tmp, {CONFIG: config('"1.23.4"'), "a/go.mod": go_mod("go 1.21rc2")})
            (tmp / "b").mkdir()
            (tmp / "b" / "go.mod").write_bytes(b"module x\n\ngo 1.22\n\xff\xfe\n")
            code, out, _err = self.cli(tmp, "--json", fake=fake)
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(stdlib_queries(fake), [("Go", "stdlib", "1.23.4")])
        self.assertEqual(stdlib(payload), [item("a"), item("b")])
        self.assertEqual(self.stdlib_row(payload), [])
        self.assertIn("manifest_invalid", [w["code"] for w in payload["warnings"]])

    def test_GO_VERSION_OVERRIDE_AC01_key_absent_same_as_today(self) -> None:
        # GO-VERSION-OVERRIDE-AC01: no key, or no `[audit]` table, gives today's
        # result byte for byte.
        files = {"svc/go.mod": go_mod("go 1.22", "toolchain go1.22.3")}
        _code, today, _fake = self.audit_json(files)
        self.assertEqual(stdlib(today)[0]["directive"], "toolchain")
        for text in ("[audit]\nprivate_packages = []\n", "[updates]\ncheck = false\n"):
            with self.subTest(config=text):
                _code, payload, _fake = self.audit_json({**files, CONFIG: text})
                self.assertEqual(json.dumps(payload), json.dumps(today))

    def test_GO_VERSION_OVERRIDE_AC01_no_go_app_no_query(self) -> None:
        # GO-VERSION-OVERRIDE-AC01: no Go app: no stdlib query, `go_stdlib: []`.
        files = {CONFIG: config('"1.23.4"'), "api/requirements.txt": "requests==2.19.0\n"}
        _code, payload, fake = self.audit_json(files)
        self.assertEqual(stdlib_queries(fake), [])
        self.assertEqual(stdlib(payload), [])


BAD_VALUES = (
    "1.23",
    '["1.23.4"]',
    "true",
    '""',
    '"go1.23.4"',
    '"v1.23.4"',
    '"1.23rc1"',
    '"1"',
    '"1.23.4.1"',
    '" 1.23.4"',
    '"1.23. 4"',
    '"1.' + "1" * 70 + '"',
)


class BadValueAC02(StdlibCase):
    """GO-VERSION-OVERRIDE-AC02: a bad value stops the audit before anything is sent."""

    def test_GO_VERSION_OVERRIDE_AC02_bad_value_exits_1_nothing_sent(self) -> None:
        # GO-VERSION-OVERRIDE-AC02: every bad value exits 1 with the error, with
        # or without a Go app, and sends nothing.
        for value in BAD_VALUES:
            for app in ({"svc/go.mod": go_mod("go 1.22")}, {"api/requirements.txt": "x==1\n"}):
                with self.subTest(value=value, app=list(app)):
                    code, payload, fake = self.audit_json({CONFIG: config(value), **app})
                    self.assertEqual(code, 1)
                    self.assertEqual(payload["schema"], "specone.error/1")
                    self.assertEqual(payload["error"], ERROR)
                    self.assertEqual(fake.calls, [])

    def test_GO_VERSION_OVERRIDE_AC02_non_ascii_digits_are_a_bad_value(self) -> None:
        # GO-VERSION-OVERRIDE-AC02: digits only means ASCII digits; Arabic-Indic
        # or full-width digits exit 1 with the error and send nothing.
        for value in ('"\u0661.\u0662\u0663.\u0664"', '"1.\uff12\uff13.4"'):
            with self.subTest(value=value):
                files = {CONFIG: config(value), "svc/go.mod": go_mod("go 1.22")}
                code, payload, fake = self.audit_json(files)
                self.assertEqual(code, 1)
                self.assertEqual(payload["error"], ERROR)
                self.assertEqual(fake.calls, [])

    def test_GO_VERSION_OVERRIDE_AC02_text_run_and_no_report(self) -> None:
        # GO-VERSION-OVERRIDE-AC02: the text run exits 1 with the message, and a
        # report run writes no report.
        fake = FakeOsv(hits={}, records={})
        files = {
            CONFIG: config("1.23"),
            "svc/go.mod": go_mod("go 1.22"),
            "in.json": '{"findings": []}',
        }
        with temp_dir() as tmp:
            root = write(tmp, files)
            code, _out, err = self.cli(root, fake=fake)
            self.assertEqual(code, 1)
            self.assertIn(ERROR, err)
            with chdir(root):
                code, _out, _err = self.cli(root, "--sarif", "r.sarif", "--input", "in.json")
            self.assertEqual(code, 1)
            self.assertFalse((root / "r.sarif").exists())
        self.assertEqual(fake.calls, [])


class SkillAC03(unittest.TestCase):
    """GO-VERSION-OVERRIDE-AC03: the security skill never touches go.mod for a `config` row."""

    def each(self, *patterns: str) -> None:
        """Asserts each pattern is in both copies of the skill."""
        for label, text in skill_texts().items():
            for pattern in patterns:
                with self.subTest(copy=label, pattern=pattern):
                    self.assertRegex(text, re.compile(pattern, re.I))

    def test_GO_VERSION_OVERRIDE_AC03_step4_item(self) -> None:
        # GO-VERSION-OVERRIDE-AC03: step 4 shows a `config` item from the setting.
        self.each(re.escape('"Go standard library <version> for <app>, from [audit] go_version"'))

    def test_GO_VERSION_OVERRIDE_AC03_fix_line_no_command(self) -> None:
        # GO-VERSION-OVERRIDE-AC03: the fix line; not in the upgrade plan; no
        # command, no go.mod edit, no config edit.
        self.each(
            re.escape(
                '"build with Go <upgrade_to> or later, then set [audit] go_version to <upgrade_to>"'
            ),
            r"directive `config`[^.]*not in the upgrade plan[^.]*no command is run",
            r"no `go get toolchain@\.\.\.`, no go\.mod edit and no config edit",
        )

    def test_GO_VERSION_OVERRIDE_AC03_open_item_and_other_directives(self) -> None:
        # GO-VERSION-OVERRIDE-AC03: the open item's fix command; `upgrade_to: null`
        # keeps AUDIT-NO-FIX; `toolchain` or `go` items keep today's handling.
        self.each(
            r"`(/specone:|specone-)fix "
            + re.escape(
                "build with Go <upgrade_to> or later, then set [audit] go_version "
                "to <upgrade_to> (<advisory ID>)`"
            ),
            r"with `upgrade_to: null`[^.]*AUDIT-NO-FIX[^.]*unchanged",
            r"directive `toolchain` or `go` keeps",
        )

    def test_GO_VERSION_OVERRIDE_AC03_portable_equals_rendered(self) -> None:
        # GO-VERSION-OVERRIDE-AC03: the portable copy equals the rendered plugin
        # skill, and a CRLF checkout reads the same text.
        portable = skill_copies("security")["portable"]
        self.assertEqual(
            Path(portable).read_text(encoding="utf-8"), portable_skill_text("security")
        )
        for label, path in skill_copies("security").items():
            crlf = with_linked_parts(Path(path)).replace("\n", "\r\n")
            with self.subTest(copy=label):
                self.assertIn("from [audit] go_version", " ".join(crlf.split()))


class FixTextAC03(StdlibCase):
    """GO-VERSION-OVERRIDE-AC03: the open item's fix command from the setting."""

    def test_GO_VERSION_OVERRIDE_AC03_next_fix_command_names_the_setting(self) -> None:
        fake = FakeOsv(
            hits={("Go", "stdlib", "1.22.0"): [STDLIB_ID]}, records={STDLIB_ID: STDLIB_RECORD}
        )
        files = {**TWO_APPS, CONFIG: config('"1.22"')}
        _code, payload, _fake = self.audit_json(files, fake)
        self.assertIn(
            f"build with Go 1.22.5 or later, then set [audit] go_version to 1.22.5 ({STDLIB_ID})",
            payload["next"],
        )


class FixTextNoAppsAC03(unittest.TestCase):
    """GO-VERSION-OVERRIDE-AC03: the setting text needs at least one app."""

    def test_GO_VERSION_OVERRIDE_AC03_no_apps_gives_plain_go_text(self) -> None:
        # GO-VERSION-OVERRIDE-AC03 (v0.32 final re-audit): a stdlib advisory with
        # missing or empty `apps` names no setting (`all([])` is True).
        from specone.audit import STDLIB, fix_text

        base = {"ecosystem": "Go", "package": STDLIB, "upgrade_to": "1.22.5", "id": STDLIB_ID}
        extras: list[dict[str, Any]] = [{}, {"apps": []}]
        for apps in extras:
            with self.subTest(apps=apps):
                self.assertEqual(
                    fix_text({**base, **apps}), f"use Go 1.22.5 or later ({STDLIB_ID})"
                )


if __name__ == "__main__":
    unittest.main()
