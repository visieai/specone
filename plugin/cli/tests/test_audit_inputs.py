"""Tests for audit reading every input it is given (spec: AUDIT-INPUTS).

Every test name carries the AC it covers. `specone audit` runs in-process
with a fake OSV transport (`tests/osv_records.py`), so no test touches the
network; pure steps (`issue_text`, `advisory`) are called directly.
"""

from __future__ import annotations

import json
from typing import Any

from tests.osv_records import FakeOsv
from tests.test_audit import audit
from tests.test_fix_deps_init import Case, parse, sent, snapshot

REG = "https://registry.npmjs.org"
MINIMIST_A = "GHSA-mini-0000-aaaa"  # made up, like every record here
MINIMIST_B = "GHSA-mini-0000-bbbb"
SECRET_NAME = "." + "env"  # a denylisted name, built so no command names it
CONTROL = ("\x1b", "\r", "\u202e", "\x85")


def record(
    record_id: str, ecosystem: str, name: str, fixed: str, summary: str = "s"
) -> dict[str, Any]:
    """One made-up OSV record with one `fixed` event."""
    return {
        "id": record_id,
        "summary": summary,
        "aliases": [],
        "affected": [
            {
                "package": {"ecosystem": ecosystem, "name": name},
                "ranges": [
                    {"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": fixed}]}
                ],
            }
        ],
    }


def npm_project(extra_deps: dict[str, str], extra_entries: dict[str, Any]) -> dict[str, str]:
    """A Node app whose `aliased` dependency is `npm:minimist@0.0.8`, plus extras."""
    deps = {"aliased": "npm:minimist@0.0.8", **extra_deps}
    entries = {
        "": {"name": "web", "dependencies": deps},
        "node_modules/aliased": {
            "name": "minimist",
            "version": "0.0.8",
            "resolved": f"{REG}/minimist/-/minimist-0.0.8.tgz",
        },
        **extra_entries,
    }
    lock = {"name": "web", "lockfileVersion": 3, "packages": entries}
    return {
        "package.json": json.dumps({"name": "web", "dependencies": deps}),
        "package-lock.json": json.dumps(lock),
    }


def minimist_fake() -> FakeOsv:
    """A fake OSV with two minimist advisories for 0.0.8."""
    return FakeOsv(
        hits={("npm", "minimist", "0.0.8"): [MINIMIST_A, MINIMIST_B]},
        records={
            MINIMIST_A: record(MINIMIST_A, "npm", "minimist", "0.2.1"),
            MINIMIST_B: record(MINIMIST_B, "npm", "minimist", "1.2.6"),
        },
    )


class AliasTest(Case):
    """AUDIT-INPUTS-AC01: an npm alias is checked under its real name."""

    def test_AUDIT_INPUTS_AC01_osv_gets_the_real_name_never_the_alias(self) -> None:
        root = self.project(npm_project({}, {}))
        fake = minimist_fake()
        code, _data = self.audit_json(root, fake)
        self.assertEqual(code, 0)
        self.assertEqual(sent(fake), {("npm", "minimist", "0.0.8")})
        self.assertNotIn("aliased", json.dumps(fake.calls))

    def test_AUDIT_INPUTS_AC01_rows_text_issue_and_fix_name_the_alias(self) -> None:
        root = self.project(npm_project({}, {}))
        _code, data = self.audit_json(root, minimist_fake())
        self.assertEqual({a["id"] for a in data["advisories"]}, {MINIMIST_A, MINIMIST_B})
        for item in [*data["advisories"], *data["packages"]]:
            self.assertEqual(
                (item.get("package", item.get("name")), item["version"], item.get("alias")),
                ("minimist", "0.0.8", "aliased"),
            )
        _code, text, _err = self.cli(root, fake=minimist_fake())
        self.assertIn("minimist (installed as aliased) 0.0.8", text)
        _code, out, _err = self.cli(root, "--issue", "--json", fake=minimist_fake())
        issue = parse(out)["issue"]
        self.assertIn("| `minimist (installed as aliased)` |", issue)
        self.assertIn(f"upgrade minimist (installed as aliased) to 1.2.6 ({MINIMIST_B})", issue)

    def test_AUDIT_INPUTS_AC01_other_entries_keep_todays_handling(self) -> None:
        private = "https://npm.acme.example/secret/-/secret-1.0.0.tgz"
        files = npm_project(
            {"noname": "1.0.0", "privalias": "npm:secret@1.0.0"},
            {
                "node_modules/noname": {"version": "1.0.0", "resolved": f"{REG}/n/-/n-1.0.0.tgz"},
                "node_modules/privalias": {
                    "name": "secret",
                    "version": "1.0.0",
                    "resolved": private,
                },
            },
        )
        fake = FakeOsv(hits={}, records={})
        _code, data = self.audit_json(self.project(files), fake)
        self.assertIn(("npm", "noname", "1.0.0"), sent(fake))
        names = {name for _eco, name, _version in sent(fake)}
        self.assertFalse(names & {"secret", "privalias"})
        rows = {r["name"]: r["reason"] for r in data["not_checkable"]}
        self.assertEqual(rows.get("privalias"), "private registry")


INCLUDING = "\n".join(
    [
        "-r requirements/base.txt",  # 1
        "--requirement more.txt",  # 2
        "-r missing.txt",  # 3
        "-r ../../outside.txt",  # 4
        "-r https://tok@host.example.com/r.txt",  # 5
        "jinja2==2.11.2",  # 6
        "",
    ]
)

INCLUDE_FILES = {
    "requirements.txt": INCLUDING,
    "requirements/base.txt": "urllib3==1.26.4\n-r ../requirements.txt\n-r sub.txt\n",
    "requirements/sub.txt": "certifi==2019.1.1\n",
    "more.txt": "idna==2.8\n",
}


class IncludeTest(Case):
    """AUDIT-INPUTS-AC02: included requirements files are read or named."""

    def test_AUDIT_INPUTS_AC02_included_pins_are_checked_and_listed(self) -> None:
        root = self.project(INCLUDE_FILES)
        fake = FakeOsv(hits={}, records={})
        self.audit_json(root, fake)
        self.assertTrue({("PyPI", "urllib3", "1.26.4"), ("PyPI", "jinja2", "2.11.2")} <= sent(fake))
        dep = self.dependency(self.stack_json(root), "urllib3")
        self.assertEqual(
            (dep["source"], dep["line"], dep["group"]), ("requirements/base.txt", 1, "main")
        )

    def test_AUDIT_INPUTS_AC02_each_file_read_once_relative_to_its_folder(self) -> None:
        stack = self.stack_json(self.project(INCLUDE_FILES))
        names = [d["name"] for app in stack["apps"] for d in app["dependencies"]]
        self.assertEqual(sorted(names), ["certifi", "idna", "jinja2", "urllib3"])
        self.assertEqual(self.dependency(stack, "certifi")["source"], "requirements/sub.txt")

    def test_AUDIT_INPUTS_AC02_unread_includes_are_named_never_opened(self) -> None:
        root = self.project(INCLUDE_FILES)
        fake = FakeOsv(hits={}, records={})
        _code, data = self.audit_json(root, fake)
        found = [w for w in data["warnings"] if w["code"] == "requirements_include_unread"]
        self.assertEqual(len(found), 3)
        for warning, line, include in zip(
            found,
            (3, 4, 5),
            ("missing.txt", "../../outside.txt", "<URL>"),
            strict=True,
        ):
            self.assertEqual(warning["files"], ["requirements.txt"])
            self.assertIn(f"requirements.txt:{line}:", warning["message"])
            self.assertIn(include, warning["message"])
        self.assertNotIn("host.example.com", json.dumps(data))

    def test_AUDIT_INPUTS_AC02_unreadable_include_fails_closed(self) -> None:
        # AUDIT-INPUTS-AC02 with AUDIT-PRIVATE-AC02's rule for every file the
        # stack reads: an included file that exists but cannot be read counts
        # as private, so the app's packages with no recorded source are withheld.
        root = self.project(
            {"requirements.txt": "-r base.txt\nrequests==2.31.0\n", "base.txt": b"\xff\xfe\x00"}
        )
        fake = FakeOsv(hits={}, records={})
        _code, data = self.audit_json(root, fake)
        self.assertNotIn("requests", {name for _eco, name, _version in sent(fake)})
        found = [w for w in data["warnings"] if w["code"] == "registry_unrecorded"]
        self.assertEqual(len(found), 1, data["warnings"])
        self.assertIn("base.txt", found[0]["files"])
        self.assertTrue(found[0]["message"].endswith("; base.txt could not be read"), found[0])

    def test_AUDIT_INPUTS_AC02_secret_include_counts_as_unreadable(self) -> None:
        # AUDIT-INPUTS-AC02 (amended 2026-12-23): an include on the secret list
        # (built-in patterns or a `[secrets] files` entry) is never read; it
        # counts as unreadable, so the app is private and nothing is sent.
        hidden = "deps/" + "private" + ".txt"
        for include, config in (
            (SECRET_NAME, ""),
            (hidden, f'[secrets]\nfiles = ["{hidden}"]\n'),
        ):
            with self.subTest(include=include):
                root = self.project(
                    {
                        ".specone/config.toml": config,
                        "requirements.txt": f"-r {include}\nrequests==2.31.0\n",
                        include: "leaked==1.0\n",
                    }
                )
                fake = FakeOsv(hits={}, records={})
                _code, data = self.audit_json(root, fake)
                names = {name for _eco, name, _version in sent(fake)}
                self.assertFalse(names & {"requests", "leaked"}, names)
                codes = [w["code"] for w in data["warnings"]]
                self.assertIn("requirements_include_unread", codes)
                self.assertNotIn("leaked", json.dumps(fake.calls))
                found = [w for w in data["warnings"] if w["code"] == "registry_unrecorded"]
                self.assertEqual(len(found), 1, data["warnings"])
                self.assertIn(include, found[0]["files"])
                self.assertNotIn("leaked", json.dumps(data))


URL_LINES = "\n".join(
    [
        "url-pkg @ https://u:tok@host.example.com/p.whl",  # 1
        "-e git+https://host.example.com/r.git#egg=vcs-pkg",  # 2
        "git+https://host.example.com/s.git",  # 3
        "-e .",  # 4
        "-e ./libs/x",  # 5
        "./dist/p.whl",  # 6
        "file-pkg @ file:///opt/pkgs/f.whl",  # 7
        "",
    ]
)


class UrlLineTest(Case):
    """AUDIT-INPUTS-AC03: URL and VCS requirement lines are listed, not dropped."""

    def run_urls(self) -> tuple[dict[str, Any], FakeOsv, str]:
        root = self.project({"requirements.txt": URL_LINES})
        fake = FakeOsv(hits={}, records={})
        _code, out, _err = self.cli(root, "--json", fake=fake)
        _code, text, _err = self.cli(root, fake=fake)
        return parse(out), fake, out + text

    def test_AUDIT_INPUTS_AC03_named_url_lines_are_not_checkable_rows(self) -> None:
        data, fake, _out = self.run_urls()
        rows = {r["name"]: r for r in data["not_checkable"]}
        self.assertEqual(set(rows), {"url-pkg", "vcs-pkg", "file-pkg"})
        for row in rows.values():
            self.assertEqual((row["reason"], row["constraint"]), ("not a registry version", None))
        self.assertEqual(sent(fake), set())

    def test_AUDIT_INPUTS_AC03_unnamed_line_warns_and_no_url_is_shown(self) -> None:
        data, _fake, out = self.run_urls()
        found = [w for w in data["warnings"] if w["code"] == "requirement_unnamed"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["files"], ["requirements.txt"])
        self.assertIn("requirements.txt:3", found[0]["message"])
        for text in ("host.example.com", "u:tok@", "https://", "/opt/pkgs/f.whl"):
            self.assertNotIn(text, out)


def report_input(root: Any) -> str:
    """Writes a valid empty `--input` file and returns its path."""
    path = root / "in.json"
    path.write_text('{"findings": []}', encoding="utf-8")
    return str(path)


class SarifPathTest(Case):
    """AUDIT-INPUTS-AC04, AC05: `--sarif` paths are checked before any OSV call."""

    def sarif(
        self, files: dict[str, str], target: str
    ) -> tuple[int, str, FakeOsv, Any, dict[str, bytes | None]]:
        root = self.project({"requirements.txt": "jinja2==2.11.2\n", **files})
        source = report_input(root)
        before = snapshot(root)
        fake = FakeOsv(hits={}, records={})
        path = target if target == "-" else str(root / target)
        code, out, err = self.cli(root, "--sarif", path, "--input", source, "--json", fake=fake)
        return code, out + err, fake, root, before

    def test_AUDIT_INPUTS_AC04_folder_parent_file_and_dash_exit_2(self) -> None:
        cases = {
            "reports": "is a folder",
            "index.js/x.sarif": "a parent is a file",
            "-": "--sarif needs a file path; it does not write to stdout",
        }
        for target, reason in cases.items():
            with self.subTest(target=target):
                files = {"reports/keep.txt": "k", "index.js": "x"}
                code, out, _fake, _root, _before = self.sarif(files, target)
                self.assertEqual(code, 2)
                self.assertIn(reason, out)
                self.assertIn(target.split("/")[0], out)

    def test_AUDIT_INPUTS_AC04_project_root_is_a_folder_exit_2(self) -> None:
        # AUDIT-INPUTS-AC04: `--sarif .` names the root folder: exit 2, "is a folder".
        code, out, fake, _root, _before = self.sarif({}, ".")
        self.assertEqual(code, 2, out)
        self.assertIn("is a folder", out)
        self.assertEqual(fake.calls, [])

    def test_AUDIT_INPUTS_AC04_no_osv_call_and_nothing_written(self) -> None:
        for target in ("reports", "index.js/x.sarif", "-"):
            with self.subTest(target=target):
                files = {"reports/keep.txt": "k", "index.js": "x"}
                _code, _out, fake, root, before = self.sarif(files, target)
                self.assertEqual(fake.calls, [])
                self.assertEqual(snapshot(root), before)

    def test_AUDIT_INPUTS_AC05_only_a_specone_report_is_replaced(self) -> None:
        own = {"runs": [{"tool": {"driver": {"name": "specone"}}, "results": []}]}
        code, _out, fake, root, _before = self.sarif({"old.sarif": json.dumps(own)}, "old.sarif")
        self.assertEqual(code, 0)
        self.assertTrue(fake.calls)
        log = json.loads((root / "old.sarif").read_text(encoding="utf-8"))
        self.assertEqual(log["runs"][0]["properties"]["source"], "specone audit")

    def test_AUDIT_INPUTS_AC05_any_other_file_is_refused_unchanged(self) -> None:
        other = {"runs": [{"tool": {"driver": {"name": "semgrep"}}}]}
        cases = {
            "package.json": '{"name": "web"}',
            "empty.sarif": "",
            "other.sarif": json.dumps(other),
            "big.sarif": " " * (1024 * 1024 + 1),
        }
        for name, content in cases.items():
            with self.subTest(name=name):
                code, out, fake, root, before = self.sarif({name: content}, name)
                self.assertEqual(code, 2)
                self.assertIn(
                    "exists and is not a specone SARIF report; pick another path or delete it",
                    out,
                )
                self.assertEqual(fake.calls, [])
                self.assertEqual(snapshot(root), before)


def advisories(count: int, cell: int) -> dict[str, Any]:
    """A payload with `count` advisories whose package cells are `cell` long."""
    items = [
        {
            "package": f"p{i}".ljust(cell, "x"),
            "version": "1.0.0",
            "id": f"GHSA-{i:04d}-0000-0000",
            "fixed": ["1.0.1"],
            "upgrade_to": "1.0.1",
        }
        for i in range(count)
    ]
    return {"checked": count, "not_checkable": [], "advisories": items}


class IssueCapTest(Case):
    """AUDIT-INPUTS-AC06: the issue text never passes 60,000 characters."""

    def test_AUDIT_INPUTS_AC06_whole_text_at_most_60000(self) -> None:
        for count, cell in ((3000, 8), (900, 200)):
            with self.subTest(count=count):
                text = audit().issue_text(advisories(count, cell))
                self.assertLessEqual(len(text), 60_000)
                self.assertIn("## How to fix", text)

    def test_AUDIT_INPUTS_AC06_cut_line_counts_left_rows_and_commands_match(self) -> None:
        text = audit().issue_text(advisories(3000, 8))
        shown = [line for line in text.splitlines() if line.startswith("| `")]
        commands = [line for line in text.splitlines() if line.startswith("- `/specone:fix")]
        self.assertIn(f"... and {3000 - len(shown)} more; run specone audit locally", text)
        self.assertEqual(len(commands), len(shown))


class AppMissingTest(Case):
    """AUDIT-INPUTS-AC07: a missing `[[apps]]` folder gives a warning."""

    CONFIG = '[[apps]]\nname = "zz"\npath = "nowhere"\n\n[[apps]]\nname = "ff"\npath = "afile"\n'

    def test_AUDIT_INPUTS_AC07_each_bad_path_warns(self) -> None:
        root = self.project({".specone/config.toml": self.CONFIG, "afile": "x"})
        code, data = self.audit_json(root, FakeOsv(hits={}, records={}))
        self.assertEqual(code, 0)
        found = {w["app"]: w for w in data["warnings"] if w["code"] == "app_missing"}
        self.assertEqual(
            found["zz"]["message"],
            "zz: [[apps]] path nowhere is not a folder; fix the path in .specone/config.toml",
        )
        self.assertIn("ff: [[apps]] path afile is not a folder", found["ff"]["message"])

    def test_AUDIT_INPUTS_AC07_text_prints_warning_and_exits_0(self) -> None:
        root = self.project({".specone/config.toml": self.CONFIG, "afile": "x"})
        code, text, _err = self.cli(root, fake=FakeOsv(hits={}, records={}))
        self.assertEqual(code, 0)
        self.assertIn("warning: app_missing: zz: [[apps]] path nowhere is not a folder", text)


INJECT_ID = "GHSA-inj0-0000-0000"
INJECTED = "4.99.0|`x\n## injected"


def inject_fake() -> FakeOsv:
    """A fake whose `requests` record holds line breaks and control characters."""
    item = record(INJECT_ID, "PyPI", "requests", INJECTED, "a\rb\x1b[31mc\u202ed")
    return FakeOsv(hits={("PyPI", "requests", "2.19.0"): [INJECT_ID]}, records={INJECT_ID: item})


class OneLineTest(Case):
    """AUDIT-INPUTS-AC08: text output keeps each item on one line."""

    def test_AUDIT_INPUTS_AC08_controls_become_spaces_in_text(self) -> None:
        root = self.project({"requirements.txt": "requests==2.19.0\n"})
        _code, text, _err = self.cli(root, fake=inject_fake())
        self.assertIn("fixed: 4.99.0|`x ## injected", text)
        self.assertFalse(any(line.startswith("## injected") for line in text.splitlines()))
        self.assertFalse(any(c in text for c in CONTROL))
        self.assertEqual(audit().one_line("a\x00b\x7fc\x9bd\u2066e\u2028f"), "a b c d e f")

    def test_AUDIT_INPUTS_AC08_json_keeps_osv_values(self) -> None:
        root = self.project({"requirements.txt": "requests==2.19.0\n"})
        _code, data = self.audit_json(root, inject_fake())
        self.assertEqual(data["advisories"][0]["fixed"], [INJECTED])


TEXT_MODULE = "golang.org/x/text"
GO_ID = "GO-2099-0101"


class GoVersionTest(Case):
    """AUDIT-INPUTS-AC09: Go module upgrades keep the `v`."""

    def test_AUDIT_INPUTS_AC09_upgrade_to_and_fix_texts_have_v(self) -> None:
        go_mod = f"module example.com/svc\n\ngo 1.22\n\nrequire {TEXT_MODULE} v0.3.0\n"
        go_sum = f"{TEXT_MODULE} v0.3.0 h1:AAAA=\n{TEXT_MODULE} v0.3.0/go.mod h1:BBBB=\n"
        root = self.project({"go.mod": go_mod, "go.sum": go_sum})
        fake = FakeOsv(
            hits={("Go", TEXT_MODULE, "v0.3.0"): [GO_ID]},
            records={GO_ID: record(GO_ID, "Go", TEXT_MODULE, "0.3.8")},
        )
        _code, data = self.audit_json(root, fake)
        item = data["advisories"][0]
        self.assertEqual((item["upgrade_to"], data["packages"][0]["upgrade_to"]), ("v0.3.8",) * 2)
        want = f"upgrade {TEXT_MODULE} to v0.3.8"
        self.assertIn(want, data["next"])
        self.assertIn(want, audit().issue_text(data))
        log = audit().report([], data["advisories"], [])
        self.assertIn(want, json.dumps(log))

    def test_AUDIT_INPUTS_AC09_fixed_kept_no_double_v_stdlib_plain(self) -> None:
        module = audit()
        query = module.Query("Go", TEXT_MODULE, "v0.3.0")
        plain = module.advisory(record(GO_ID, "Go", TEXT_MODULE, "0.3.8"), query)
        self.assertEqual((plain["fixed"], plain["upgrade_to"]), (["0.3.8"], "v0.3.8"))
        with_v = module.advisory(record(GO_ID, "Go", TEXT_MODULE, "v0.3.9"), query)
        self.assertEqual(with_v["upgrade_to"], "v0.3.9")
        stdlib = module.advisory(
            record(GO_ID, "Go", "stdlib", "1.22.5"), module.Query("Go", "stdlib", "1.22.0")
        )
        self.assertEqual(stdlib["upgrade_to"], "1.22.5")
