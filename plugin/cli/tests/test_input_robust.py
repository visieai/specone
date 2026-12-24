"""Tests for robust input and clear errors (spec: INPUT-ROBUST).

A leading BOM is ignored; broken specs become warnings in `status` and
`next`; every per-spec command refuses a shared ID; `map --fill`, `findings
add`, `testrun`, `state set` and `--root` name the real cause; `--version
--json` and `--json` alone print one JSON document; `init` and `context` say
what they did.
"""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import json_out, spec_md, spec_rel, write_state
from tests.git_support import commit_all, git
from tests.support import make_project, run_cli
from tests.test_findings import finding
from tests.test_map import spec_file, spec_text
from tests.test_map_fill_branch import FillBranchCase, files_bytes
from tests.test_workflow import AC1, AC2, SPEC, GuardHelpers, path_to

BOM = b"\xef\xbb\xbf"
CONFIG = '[[apps]]\nname = "app"\npath = "."\ntest = "python -m unittest"\n'


def crlf(text: str) -> bytes:
    """Returns the text with CRLF line ends, as bytes."""
    return text.replace("\n", "\r\n").encode("utf-8")


class Case(GuardHelpers):
    """Helpers: run the CLI with `--root` and read its text output."""

    def text(self, root: Path, *argv: str) -> tuple[int, str, str]:
        """Runs a command without `--json`."""
        return run_cli([*argv, "--root", str(root)])

    def broken_project(self) -> Path:
        """DEMO (in progress) plus one spec of each broken kind."""
        root = self.project(
            extra={
                "specs/features/lower/spec.md": spec_md("lower"),
                "specs/features/noid/spec.md": spec_md("NOID").replace("id: NOID\n", ""),
                "specs/features/big/spec.md": "x" * (1024 * 1024 + 1),
            }
        )
        (root / "specs/features/utf16/").mkdir(parents=True)
        (root / "specs/features/utf16/spec.md").write_bytes(spec_md("UTF").encode("utf-16"))
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        return root


# --- INPUT-ROBUST-AC01 ----------------------------------------------------


class BomAC01Test(Case):
    """INPUT-ROBUST-AC01: a leading BOM is ignored."""

    def bom_project(self) -> Path:
        root = self.project(config="")
        (root / ".specone/config.toml").write_bytes(BOM + crlf(CONFIG))
        (root / spec_rel(SPEC)).write_bytes(BOM + crlf(spec_md(SPEC)))
        return root

    def test_INPUT_ROBUST_AC01_commands_read_bom_files(self) -> None:
        root = self.bom_project()
        code, payload = self.cli(root, "validate", SPEC)
        codes = {i["code"] for i in payload["issues"]}
        self.assertNotIn("frontmatter_missing", codes, payload)
        self.assertNotIn("frontmatter_syntax", codes, payload)
        self.assertEqual(code, 0, payload)
        code, payload = self.cli(root, "status")
        self.assertEqual([r["id"] for r in payload["specs"]], [SPEC], payload)
        self.assertEqual(payload["specs"][0]["acs"], 2)
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual((code, payload["spec_id"]), (0, SPEC), payload)
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["app"]["name"], "app", payload)  # the config's [[apps]] applies

    def test_INPUT_ROBUST_AC01_bom_never_makes_approval_stale(self) -> None:
        from specone.approve import ac_hashes
        from specone.project import load_project
        from specone.spec import load_specs

        def hashes(data: bytes) -> dict[str, str]:
            root = self.project()
            (root / spec_rel(SPEC)).write_bytes(data)
            specs, _failures = load_specs(load_project(str(root)))
            return ac_hashes(specs[0])

        plain = spec_md(SPEC).encode("utf-8")
        self.assertEqual(hashes(BOM + plain), hashes(plain))

    def test_INPUT_ROBUST_AC01_utf16_spec_stays_not_utf8(self) -> None:
        root = self.project()
        (root / spec_rel(SPEC)).write_bytes(spec_md(SPEC).encode("utf-16"))
        _code, payload = self.cli(root, "validate")
        messages = [i["message"] for i in payload["issues"] if i["code"] == "read_error"]
        self.assertEqual(len(messages), 1, payload)
        self.assertIn("not valid UTF-8", messages[0])


class BomFillAC01Test(FillBranchCase):
    """INPUT-ROBUST-AC01: `map --fill` edits only its own line of a BOM spec."""

    def test_INPUT_ROBUST_AC01_fill_changes_only_its_edit(self) -> None:
        text = spec_text("DEMO", [(1, "One")], code=["src/a.py"])
        root = self.project({spec_file("DEMO"): BOM + text.encode("utf-8"), "src/a.py": "a\n"})
        git(root, "init", "-q", "-b", "main")
        commit_all(root, "main")
        self.spec_branch(root, "feat/demo")
        git(root, "checkout", "-q", "feat/demo")
        self.assertEqual(self.filled(root)["code"], ["src/b.py"])
        new = (root / spec_file("DEMO")).read_text(encoding="utf-8").removeprefix("\ufeff")
        expected = text.replace("code: [src/a.py]", "code: [src/a.py, src/b.py]").replace(
            "tests: []", "tests: [tests/test_b.py]"
        )
        self.assertEqual(new, expected)


# --- INPUT-ROBUST-AC02 ----------------------------------------------------

CAUSES = {
    "specs/features/lower/spec.md": "invalid spec id 'lower'",
    "specs/features/noid/spec.md": "no id",
    "specs/features/big/spec.md": "larger than 1 MB",
    "specs/features/utf16/spec.md": "not valid UTF-8",
}


class BrokenSpecsAC02Test(Case):
    """INPUT-ROBUST-AC02: one broken spec does not stop status and next."""

    def assert_warnings(self, warnings: list[dict[str, Any]]) -> None:
        got = {w["file"]: w for w in warnings if w["code"] == "spec_unreadable"}
        self.assertEqual(sorted(got), sorted(CAUSES), warnings)
        for file, cause in CAUSES.items():
            self.assertIn(cause, got[file]["message"])
            self.assertIn("run specone validate", got[file]["message"])

    def test_INPUT_ROBUST_AC02_status_and_next_json_warn(self) -> None:
        root = self.broken_project()
        code, payload = self.cli(root, "status")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "status-1")
        self.assertEqual([r["id"] for r in payload["specs"]], [SPEC])
        self.assert_warnings(payload["warnings"])
        code, payload = self.cli(root, "next")
        self.assertEqual((code, payload["spec_id"]), (0, SPEC), payload)
        self.assert_schema(payload, "next-1")
        self.assert_warnings(payload["warnings"])

    def test_INPUT_ROBUST_AC02_unreadable_file_warns(self) -> None:
        root = self.project()
        from specone.project import load_project
        from specone.spec import load_specs
        from specone.state import spec_warnings

        project = load_project(str(root))
        with mock.patch("specone.spec.read_bounded", side_effect=PermissionError(13, "denied")):
            specs, failures = load_specs(project)
        _good, warnings = spec_warnings(project, specs, failures)
        self.assertTrue(warnings, warnings)
        self.assertTrue(all("cannot read the file" in w["message"] for w in warnings), warnings)

    def test_INPUT_ROBUST_AC02_text_prints_one_line_per_broken_spec(self) -> None:
        root = self.broken_project()
        for argv in (("status",), ("next",)):
            with self.subTest(argv=argv):
                code, out, _err = self.text(root, *argv)
                self.assertEqual(code, 0, out)
                for file, cause in CAUSES.items():
                    self.assertIn(f"warning: {file}: {cause}", out)
                lines = [line for line in out.splitlines() if line.startswith("warning: ")]
                self.assertEqual(len(lines), 4, out)
                self.assertTrue(all(line.endswith("; run specone validate") for line in lines))

    def test_INPUT_ROBUST_AC02_duplicate_id_both_rows_and_warning(self) -> None:
        root = self.project(extra={"specs/features/copy/spec.md": spec_md(SPEC)})
        code, payload = self.cli(root, "status")
        self.assertEqual(code, 0, payload)
        self.assertEqual([r["id"] for r in payload["specs"]], [SPEC, SPEC])
        dup = [w for w in payload["warnings"] if w["code"] == "spec_id_duplicate"]
        self.assertEqual(len(dup), 1, payload)
        self.assertIn("specs/features/demo", dup[0]["message"])
        self.assertIn("specs/features/copy", dup[0]["message"])

    def test_INPUT_ROBUST_AC02_no_broken_spec_no_warning(self) -> None:
        root = self.project()
        _code, payload = self.cli(root, "status")
        self.assertNotIn("warnings", payload)  # output unchanged (FAST-STATUS-AC02 goldens)
        _code, out, _err = self.text(root, "status")
        self.assertNotIn("warning:", out)
        _code, payload = self.cli(root, "next")
        self.assertEqual(payload.get("warnings", []), [])

    def test_INPUT_ROBUST_AC02_warning_line_escapes_control_characters(self) -> None:
        from specone.state import warning_lines

        lines = warning_lines(
            [
                {"file": "specs/features/a\x1b[2Jb/spec.md", "message": "no id\r"},
                {"folders": ["x"], "message": "spec ID A is in specs/features/c\x07d"},
            ]
        )
        self.assertEqual(
            lines,
            [
                "warning: specs/features/a\\x1b[2Jb/spec.md: no id\\x0d",
                "warning: spec ID A is in specs/features/c\\x07d",
            ],
        )

    def test_INPUT_ROBUST_AC02_per_spec_bad_id_names_file(self) -> None:
        root = self.project(extra={"specs/features/lower/spec.md": spec_md("lower")})
        code, payload = self.cli(root, "next", "lower")
        self.assertEqual(code, 1, payload)
        self.assertIn("specs/features/lower/spec.md", payload["error"])


# --- INPUT-ROBUST-AC03 ----------------------------------------------------

DUPLICATE_COMMANDS: tuple[tuple[str, ...], ...] = (
    ("state", "get", SPEC),
    ("next", SPEC),
    ("context", SPEC),
    ("findings", "list", SPEC),
    ("findings", "scope", SPEC),
    ("handoff", SPEC, "--note", "n"),
    ("branch", SPEC),
    ("branch", SPEC, "--dry-run"),
    ("knowledge", "record", SPEC, "--nothing-new", "--reason", "r"),
    ("map", "--fill", "copy"),
)


class DuplicateIdAC03Test(Case):
    """INPUT-ROBUST-AC03: every per-spec command refuses a shared ID."""

    def test_INPUT_ROBUST_AC03_per_spec_commands_refuse(self) -> None:
        root = self.project(extra={"specs/features/copy/spec.md": spec_md(SPEC)})
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        git(root, "init", "-q", "-b", "main")
        commit_all(root, "main")
        before = files_bytes(root)
        for argv in DUPLICATE_COMMANDS:
            with self.subTest(argv=argv):
                code, payload = self.cli(root, *argv)
                self.assertEqual(code, 1, payload)
                self.assertIn(f"spec ID {SPEC} is in more than one spec: ", payload["error"])
                self.assertIn("specs/features/copy", payload["error"])
                self.assertIn("give each a unique id", payload["error"])
                self.assertEqual(files_bytes(root), before)

    def test_INPUT_ROBUST_AC03_list_commands_do_not_refuse(self) -> None:
        root = self.project(extra={"specs/features/copy/spec.md": spec_md(SPEC)})
        for argv in (("trace",), ("status",), ("next",)):
            with self.subTest(argv=argv):
                code, payload = self.cli(root, *argv)
                self.assertEqual(code, 0, payload)
        _code, payload = self.cli(root, "validate")
        self.assertIn("folder_name", {i["code"] for i in payload["issues"]}, payload)


# --- INPUT-ROBUST-AC04 ----------------------------------------------------


class FillBadFrontMatterAC04Test(FillBranchCase):
    """INPUT-ROBUST-AC04: map --fill refuses front matter it cannot parse."""

    def test_INPUT_ROBUST_AC04_fill_refuses_unparsed_front_matter(self) -> None:
        root, _first = self.repo()
        path = root / spec_file("DEMO")
        path.write_text(path.read_text().replace("code: [src/a.py]", "code: [src/a.py"))
        commit_all(root, "broken")
        self.spec_branch(root, "feat/demo")
        git(root, "checkout", "-q", "feat/demo")
        message = self.refused(root)
        self.assertTrue(message.startswith(f"{spec_file('DEMO')}: front matter does not parse ("))
        self.assertTrue(message.endswith("); fix it, then run specone map --fill DEMO"), message)


# --- INPUT-ROBUST-AC05 ----------------------------------------------------


class DuplicateFindingsAC05Test(Case):
    """INPUT-ROBUST-AC05: two findings with the same key in one input are refused."""

    def test_INPUT_ROBUST_AC05_same_key_refused_nothing_written(self) -> None:
        root = self.project(extra={"src/a.py": "a = 1\n"})
        write_state(root, SPEC, state="reviewing", history=path_to("reviewing"))
        item = finding(slug="dup", file="src/a.py", line=1)
        before = files_bytes(root)
        with mock.patch("sys.stdin", io.StringIO(json.dumps([item, item]))):
            code, payload = self.cli(
                root, "findings", "add", SPEC, "--lens", "security", "--input", "-"
            )
        self.assertEqual(code, 1, payload)
        self.assertEqual(len(payload["errors"]), 1, payload)
        self.assertIn(
            "items 1 and 2 have the same slug `dup` and file `src/a.py`; give each a unique "
            "slug or report it once",
            payload["errors"][0]["message"],
        )
        self.assertEqual(files_bytes(root), before)

    def test_INPUT_ROBUST_AC05_items_differing_in_one_key_field_added(self) -> None:
        from specone.findings import duplicate_keys

        base = finding(slug="dup", file="src/a.py", ac=AC1)
        items = [base, {**base, "ac": AC2}, {**base, "file": "src/b.py"}, {**base, "slug": "o"}]
        self.assertEqual(duplicate_keys(items, [None] * 4), [])


# --- INPUT-ROBUST-AC06 ----------------------------------------------------


class UsageMessagesAC06Test(Case):
    """INPUT-ROBUST-AC06: usage messages name the real cause."""

    def test_INPUT_ROBUST_AC06_blank_cmd_refused(self) -> None:
        root = self.project(config=CONFIG)
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        for value in ("", "   "):
            with self.subTest(value=value):
                code, payload = self.cli(root, "testrun", SPEC, "--phase", "red", "--cmd", value)
                self.assertEqual(code, 2, payload)
                self.assertEqual(
                    payload["error"],
                    "--cmd is empty: give a test command, or leave out --cmd to use the "
                    "spec's or app's test command",
                )

    def test_INPUT_ROBUST_AC06_blocked_twice_names_cause(self) -> None:
        root = self.project()
        write_state(
            root,
            SPEC,
            state="blocked",
            blocked_from="implementing",
            question="q?",
            history=path_to("implementing"),
        )
        with mock.patch("sys.stdin", io.StringIO("again?\n")):
            code, payload = self.move(root, SPEC, "blocked", "--question", "-")
        self.assertEqual(code, 2, payload)
        self.assertEqual(
            payload["error"],
            f"{SPEC} is already blocked; answer its question with "
            f"`specone state set {SPEC} <state> --note -`",
        )

    def test_INPUT_ROBUST_AC06_root_message_names_only_the_folder(self) -> None:
        empty = make_project(self.tmp(), {}).resolve()
        (empty / ".specone/config.toml").unlink()
        code, payload = json_out(["next", "--root", str(empty)])
        self.assertEqual(code, 0, payload)
        self.assertIn(str(empty), payload["reason"])
        self.assertNotIn("any parent folder", payload["reason"])
        code, payload = json_out(["status", "--root", str(empty)])
        self.assertNotIn("any parent folder", payload["error"])
        with contextlib.chdir(empty):
            _code, payload = json_out(["next"])
        self.assertIn("or any parent folder", payload["reason"])


# --- INPUT-ROBUST-AC07 ----------------------------------------------------


class VersionJsonAC07Test(Case):
    """INPUT-ROBUST-AC07: `--json` alone and `--version --json` print one document."""

    def test_INPUT_ROBUST_AC07_version_document(self) -> None:
        from specone import __version__
        from specone.cli import _build

        help_text = _build()[0].format_help()
        for argv in (["--version", "--json"], ["--json"]):
            with self.subTest(argv=argv):
                code, out, _err = run_cli(argv)
                self.assertEqual(code, 0, out)
                payload = json.loads(out)
                self.assert_schema(payload, "version-1")
                self.assertEqual(payload["version"], __version__)
                names = payload["commands"]
                spots = [help_text.index(f"\n  {name} ") for name in names]
                self.assertEqual(spots, sorted(spots))
        self.assertIn(
            "specone.version/1", (Path(__file__).parents[3] / "docs/cli-json.md").read_text()
        )

    def test_INPUT_ROBUST_AC07_plain_forms_unchanged(self) -> None:
        from specone import __version__

        code, out, _err = run_cli(["--version"])
        self.assertEqual((code, out.strip()), (0, f"specone {__version__}"))
        code, out, _err = run_cli([])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("usage: specone"), out)


# --- INPUT-ROBUST-AC08 ----------------------------------------------------


class InitContextAC08Test(Case):
    """INPUT-ROBUST-AC08: init and context say what they did."""

    WEB = '[[apps]]\nname = "web-app"\npath = "web"\n'

    def init_project(self) -> Path:
        root = make_project(
            self.tmp(), {".specone/config.toml": self.WEB, "web/x.txt": "", "api/x.txt": ""}
        )
        return root

    def test_INPUT_ROBUST_AC08_taken_app_name_warns(self) -> None:
        root = self.init_project()
        code, payload = self.cli(root, "init", "--app", "web-app=api", "--dry-run")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "init-1")
        taken = [w for w in payload["warnings"] if w["code"] == "app_name_taken"]
        self.assertEqual(len(taken), 1, payload)
        self.assertEqual(
            taken[0]["message"],
            "app web-app is already in [[apps]] with path web; --app web-app=api was not "
            "added; pick another name or change the path in .specone/config.toml",
        )
        self.assertEqual([a["path"] for a in payload["apps"]], ["web"])

    def test_INPUT_ROBUST_AC08_same_name_same_path_no_warning(self) -> None:
        root = self.init_project()
        _code, payload = self.cli(root, "init", "--app", "web-app=web", "--dry-run")
        self.assertNotIn("app_name_taken", {w["code"] for w in payload["warnings"]})

    def test_INPUT_ROBUST_AC08_migrated_lines_in_text(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="po_review", history=[])
        code, out, _err = self.text(root, "init", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn(f"migrated {spec_rel(SPEC, 'state.json')}", out.splitlines())

    def test_INPUT_ROBUST_AC08_unknown_app_message(self) -> None:
        root = self.project(
            spec=spec_md(SPEC, app="ghost"),
            config=CONFIG,
            extra={".specone/knowledge/apps/ghost/notes.md": "# Ghost\n"},
        )
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertIn(
            ".specone/knowledge/apps/ghost/notes.md", [f["path"] for f in payload["files"]]
        )
        [warning] = [w for w in payload["warnings"] if w["code"] == "app_unknown"]
        self.assertEqual(
            warning["message"],
            "app ghost is not in [[apps]] of .specone/config.toml (known apps: app), so its "
            "commands are not loaded; fix `app:` in the spec or add the app",
        )
