"""Tests for mapping a pull request to specs and ACs (spec: REVIEW-MAP).

Every test names the AC it covers. Outside effects go through fakes only:
`FakeGit` for git (trees are written with `workspace.materialize`, the diff
is parsed with `diff.parse_diff`), `TreeSpeconeRunner` for the specone CLI,
`FakeGitHub` for GitHub and `StubLlm` for the LLM (`tests/support`).
`no_network_no_subprocess` fails any HTTPS call or started program. The
`RealSpeconeContractTest` class runs the real specone CLI of this repo on temp
projects (`tests/support/real_specone.py`).

Contract these tests fix beyond `review/ARCHITECTURE.md` and the design:

- `mapping.build_map(base, head, diff, specone, specs_path) -> ReviewMap`
  takes no LLM client. `base` and `head` are materialized trees; specone is
  run on them with `--root`. Without `specone map`, specs are found as
  `<head>/<specs_path>/**/spec.md` and matched by front matter `code:` and
  `tests:` globs.
- `ReviewMap.touched[spec_id]` holds an `AcRef` for every AC of a spec
  whose code or tests changed, and for every added, changed or removed AC
  of a changed spec; `AcRef.base_hash` / `head_hash` are
  `specdoc.ac_hashes` of the base / head text (None where the AC is
  missing). `ReviewMap.hunks[spec_id]` holds the hunks of the spec's
  changed code and test files. Specs nothing touches have no key.
- `TestLinkChange` rows are sorted by AC ID with sorted file tuples;
  `tested_at_head` maps each AC with a test at head to its sorted files.
- `SpecChange.approved_on_base` is the set of the spec's added, changed or
  removed AC IDs found in `approval.ac_hashes` of `specone state get <id>` on
  the base tree (empty when there is no approval or specone does not know the
  spec there); `approval_stale` is True when head `specone validate` has an
  `approval_stale` issue for the spec.
- `ReviewMap.validate_errors` maps a spec ID to the messages of head
  `specone validate` issues with severity `error` for it; warnings are left out.
- `mapping.SKIP_GLOBS` is the tuple of static AC04 globs, in AC order;
  each feature's own spec folder is skipped dynamically from `specs_path`;
  `globs.match(pattern, path) -> bool` follows specone's glob rules (`*` and
  `?` stay within one name; `**` as a segment is zero or more folders).
- `SpeconeCli.validate(root, ids=())` returns the payload on exit 0 and 1;
  `SpeconeCli.state(root, spec_id)` runs `state get <id>` and returns None
  when specone answers with an error payload.
- `summary.render(..., not_covered=(), validate_errors=None)`: the
  not-covered files are one markdown list (one `- ` line per file with the path in backticks,
  consecutive); each spec with format problems is named before its
  messages.
- `run.run` uses `build_map`, so the job summary carries both lists.
"""

from __future__ import annotations

import contextlib
import dataclasses
import inspect
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from specone_review import checks, diff, globs, mapping, prompts, run, specdoc, summary
from specone_review.diff import FileDiff, parse_diff
from specone_review.errors import ReviewError
from specone_review.event import Event
from specone_review.github_fake import FakeGitHub
from specone_review.inputs import parse_inputs
from specone_review.llm import LlmReply
from specone_review.specone_cli import SpeconeCli, SpeconeStateError
from specone_review.workspace import materialize
from tests.support.ac import ac_id, under
from tests.support.cli_hash import cli_ac_hashes
from tests.support.fake_git import FakeGit
from tests.support.fake_specone import Handler, TreeSpeconeRunner
from tests.support.real_specone import SPECONE_ARGV
from tests.support.stub_llm import StubLlm
from tests.test_action_io import (
    BASE_SHA,
    HEAD_SHA,
    SPEC_MD,
    input_env,
    no_network_no_subprocess,
    read_outputs,
)

SPECS = "specs/features"
LOGIN_SPEC = "specs/features/login/spec.md"
SIGNUP_SPEC = "specs/features/signup/spec.md"
BROKEN_SPEC = "specs/features/broken/spec.md"
GREET_SPEC = "specs/features/greet/spec.md"
AC04_SKIP_GLOBS = (
    "**/*.lock",
    "**/package-lock.json",
    "**/pnpm-lock.yaml",
    "**/go.sum",
    "vendor/**",
    "third_party/**",
    "**/node_modules/**",
    "dist/**",
    "build/**",
    "**/*.min.js",
    "**/*.min.css",
    "**/*_pb2.py",
    "**/*.pb.go",
    ".specone/**",
)
SKIPPED_FILES = (
    "yarn.lock",
    "web/Cargo.lock",
    "package-lock.json",
    "web/package-lock.json",
    "pnpm-lock.yaml",
    "go.sum",
    "tools/go.sum",
    "vendor/lib/a.go",
    "third_party/zlib/z.c",
    "node_modules/pkg/index.js",
    "web/node_modules/pkg/index.js",
    "dist/app.js",
    "build/out/report.txt",
    "static/app.min.js",
    "static/site.min.css",
    "proto/msg_pb2.py",
    "api/msg.pb.go",
    ".specone/state/LOGIN.json",
    ".specone/metrics/LOGIN.json",
)
FORMAT_ERROR = "section `## Constraints and non-goals` is missing"

AcSpec = tuple[str, str, Sequence[str]]  # (number, title, Given/When/Then lines)

LOGIN_ACS: list[AcSpec] = [
    ("01", "Good password", ["Given a user with a password", "When they log in", "Then a session"]),
    ("02", "Bad password", ["Given a user", "When the password is wrong", "Then refused"]),
]
SIGNUP_ACS: list[AcSpec] = [
    ("01", "New account", ["Given no account", "When they sign up", "Then an account exists"]),
]


# --- helpers -------------------------------------------------------------


def spec_md(
    spec_id: str, *, code: Sequence[str], tests: Sequence[str], acs: Sequence[AcSpec]
) -> str:
    """Returns a valid specone `spec.md` with the given front matter paths and ACs."""
    blocks = []
    for number, title, lines in acs:
        steps = "\n".join(
            f"- **{line.split(' ', 1)[0]}** {line.split(' ', 1)[1]}" for line in lines
        )
        blocks.append(f"### {spec_id}-AC{number}: {title}\n\n{steps}\n")
    return (
        "---\n"
        f"id: {spec_id}\n"
        f"title: {spec_id.title()}\n"
        "status: draft\n"
        "owner: someone\n"
        f"code: [{', '.join(code)}]\n"
        f"tests: [{', '.join(tests)}]\n"
        "depends_on: []\n"
        "last_reviewed: 2026-12-01\n"
        "---\n\n"
        f"# {spec_id.title()}\n\n"
        "## Purpose\n\nA feature.\n\n"
        "## Users and scenarios\n\n- Someone uses it.\n\n"
        "## Requirements\n\n- The system shall work.\n\n"
        "## Acceptance criteria\n\n"
        + "\n".join(blocks)
        + "\n## Constraints and non-goals\n\n- None.\n\n"
        "## Open questions\n\nNone.\n\n"
        "## History\n\n- 2026-12-01: Created.\n"
    )


def login_md(acs: Sequence[AcSpec] = LOGIN_ACS) -> str:
    return spec_md("LOGIN", code=["src/auth.py"], tests=["tests/test_auth.py"], acs=acs)


def signup_md() -> str:
    return spec_md("SIGNUP", code=["src/signup/**"], tests=["tests/test_signup.py"], acs=SIGNUP_ACS)


def base_files() -> dict[str, bytes]:
    """The base commit: specs LOGIN and SIGNUP with their code and tests."""
    return {
        ".specone/config.toml": b'specs_dir = "specs/features"\n',
        LOGIN_SPEC: login_md().encode(),
        SIGNUP_SPEC: signup_md().encode(),
        "src/auth.py": b"def login(user, password):\n    return check(user, password)\n",
        "src/signup/deep/form.py": b"FIELDS = ['name']\n",
        "tests/test_auth.py": f"def test_{under('LOGIN', 1)}():\n    pass\n".encode(),
        "tests/test_signup.py": f"def test_{under('SIGNUP', 1)}():\n    pass\n".encode(),
        "README.md": b"# demo\n",
    }


def spec_rows(head: Path, spec_ids: Sequence[str]) -> list[dict[str, Any]]:
    """Returns `specone.map/1` spec rows read from the spec files of a tree."""
    rows = []
    for spec_id in sorted(spec_ids):
        rel = f"{SPECS}/{spec_id.lower()}/spec.md"
        text = (head / rel).read_text(encoding="utf-8")
        matches = [specdoc.AC_HEADING_RE.match(line) for line in text.splitlines()]
        acs = [{"id": m[1], "title": m[2].strip()} for m in matches if m]
        rows.append({"id": spec_id, "file": rel, "acs": acs})
    return rows


def map_handler(head: Path, owners: Mapping[str, Sequence[str]]) -> Handler:
    """Returns a `specone map` handler: `owners` maps a file to its spec IDs."""

    def handle(files: Sequence[str]) -> dict[str, Any]:
        mapped = [{"file": f, "specs": sorted(owners[f])} for f in files if f in owners]
        hit = {spec_id for entry in mapped for spec_id in entry["specs"]}
        return {
            "schema": "specone.map/1",
            "ok": True,
            "files": mapped,
            "specs": spec_rows(head, sorted(hit)),
            "unmapped": [f for f in files if f not in owners],
        }

    return handle


def trace_payload(links: Mapping[str, Mapping[str, Sequence[str]]]) -> dict[str, Any]:
    """Returns `specone.trace/1`: `links` maps spec ID to AC ID to its test files."""
    specs = []
    for spec_id, acs in sorted(links.items()):
        rows = [
            {"id": ac_id, "title": ac_id, "tests": [{"file": f, "line": 1} for f in files]}
            for ac_id, files in sorted(acs.items())
        ]
        tested = sum(1 for row in rows if row["tests"])
        specs.append(
            {
                "id": spec_id,
                "file": f"{SPECS}/{spec_id.lower()}/spec.md",
                "tested": tested,
                "total": len(rows),
                "acs": rows,
            }
        )
    return {
        "schema": "specone.trace/1",
        "ok": True,
        "specs": specs,
        "skipped": [],
        "counts": {
            "tested": sum(s["tested"] for s in specs),
            "total": sum(s["total"] for s in specs),
        },
    }


def issue(severity: str, code: str, spec_id: str, message: str) -> dict[str, Any]:
    return {
        "severity": severity,
        "code": code,
        "spec_id": spec_id,
        "file": f"{SPECS}/{spec_id.lower()}/spec.md",
        "line": 1,
        "message": message,
        "hint": "",
    }


def validate_payload(issues: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "schema": "specone.validate/1",
        "ok": errors == 0,
        "issues": list(issues),
        "counts": {"errors": errors, "warnings": len(issues) - errors, "specs": 2},
    }


BROKEN_STATE: Mapping[str, str] = {"broken": "state file"}
"""An `approvals` value whose state file specone cannot read (not an unknown spec)."""
STATE_FILE_ERROR = "state file .specone/state/LOGIN.json: schema_version None is not supported"


def state_handler(
    approvals: Mapping[str, Mapping[str, str] | None], versions: Mapping[str, int] | None = None
) -> Handler:
    """Returns a `specone state get` handler; unknown IDs answer with an error.

    `versions` gives an approval's `hash_version`; without one the key is absent.
    """

    def handle(args: Sequence[str]) -> dict[str, Any] | None:
        spec_id = args[-1]
        if spec_id not in approvals:
            return None
        hashes = approvals[spec_id]
        if hashes is BROKEN_STATE:
            return {"schema": "specone.error/1", "ok": False, "error": STATE_FILE_ERROR}
        approval: dict[str, Any] | None = (
            None
            if hashes is None
            else {"by": "owner", "at": "2026-11-01T00:00:00Z", "hash": "h", "ac_hashes": hashes}
        )
        if approval is not None and versions and spec_id in versions:
            approval["hash_version"] = versions[spec_id]
        return {
            "schema": "specone.state/1",
            "ok": True,
            "id": spec_id,
            "state": "draft" if approval is None else "approved",
            "lane": "full",
            "approval": approval,
            "blocked_from": None,
            "question": None,
            "runs": [],
            "history": [],
        }

    return handle


DEFAULT_LINKS: dict[str, dict[str, list[str]]] = {
    "LOGIN": {ac_id("LOGIN", 1): ["tests/test_auth.py"], ac_id("LOGIN", 2): []},
    "SIGNUP": {ac_id("SIGNUP", 1): ["tests/test_signup.py"]},
}
DEFAULT_OWNERS: dict[str, list[str]] = {
    "src/auth.py": ["LOGIN"],
    "tests/test_auth.py": ["LOGIN"],
    "src/signup/deep/form.py": ["SIGNUP"],
    "tests/test_signup.py": ["SIGNUP"],
    LOGIN_SPEC: [],
}


class MapCase(unittest.TestCase):
    """Builds base and head trees from file maps and runs `build_map` on them."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.runs = 0

    def trees(
        self, base: Mapping[str, bytes], head: Mapping[str, bytes]
    ) -> tuple[Path, Path, list[FileDiff]]:
        """Writes base and head to a fresh `run<n>/base` and `run<n>/head`."""
        self.runs += 1
        parent = self.tmp / f"run{self.runs}"
        git = FakeGit({BASE_SHA: base, HEAD_SHA: head}, merge_base=BASE_SHA)
        base_dir = materialize(git, BASE_SHA, parent / "base")
        head_dir = materialize(git, HEAD_SHA, parent / "head")
        return base_dir, head_dir, parse_diff(git.diff(BASE_SHA, HEAD_SHA))

    def specone_trees(
        self,
        head: Path,
        *,
        with_map: bool = True,
        owners: Mapping[str, Sequence[str]] = DEFAULT_OWNERS,
        base_links: Mapping[str, Mapping[str, Sequence[str]]] = DEFAULT_LINKS,
        head_links: Mapping[str, Mapping[str, Sequence[str]]] = DEFAULT_LINKS,
        approvals: Mapping[str, Mapping[str, str] | None] | None = None,
        head_issues: Sequence[Mapping[str, Any]] = (),
        hash_versions: Mapping[str, int] | None = None,
    ) -> dict[str, dict[str, Any]]:
        states = approvals if approvals is not None else {"LOGIN": None, "SIGNUP": None}
        common = {"stack": {"schema": "specone.stack/1", "ok": True, "stacks": []}}
        head_tree: dict[str, Any] = {
            **common,
            "validate": validate_payload(head_issues),
            "trace": trace_payload(head_links),
            "state": state_handler(states, hash_versions),
        }
        base_tree: dict[str, Any] = {
            **common,
            "validate": validate_payload(),
            "trace": trace_payload(base_links),
            "state": state_handler(states, hash_versions),
        }
        if with_map:
            head_tree["map"] = map_handler(head, owners)
            base_tree["map"] = map_handler(head.parent / "base", owners)
        return {"base": base_tree, "head": head_tree}

    def build(
        self,
        base: Mapping[str, bytes],
        head: Mapping[str, bytes],
        *,
        reverse_diff: bool = False,
        head_approvals: bool = True,
        **fakes: Any,
    ) -> tuple[mapping.ReviewMap, TreeSpeconeRunner, Path, Path]:
        base_dir, head_dir, diff = self.trees(base, head)
        if reverse_diff:
            diff = list(reversed(diff))
        runner = TreeSpeconeRunner(self.specone_trees(head_dir, **fakes))
        with no_network_no_subprocess():
            result = mapping.build_map(
                base_dir,
                head_dir,
                diff,
                SpeconeCli(["specone"], runner),
                SPECS,
                head_approvals=head_approvals,
            )
        return result, runner, base_dir, head_dir

    def head_with(self, changes: Mapping[str, bytes | None] | None = None) -> dict[str, bytes]:
        """The base files with some changed or added (bytes) or deleted (None)."""
        files = base_files()
        for path, content in (changes or {}).items():
            if content is None:
                files.pop(path)
            else:
                files[path] = content
        return files


def ac_ids(refs: Sequence[mapping.AcRef]) -> list[str]:
    return [ref.ac_id for ref in refs]


# --- REVIEW-MAP-AC01: changed code to specs and ACs ---------------------


class ChangedCodeTest(MapCase):
    def changed_auth(self) -> dict[str, bytes]:
        return self.head_with(
            {"src/auth.py": b"def login(user, password):\n    return check(user, password)\n#\n"}
        )

    def test_REVIEW_MAP_AC01_spec_and_all_its_acs_touched(self) -> None:
        result, _runner, _b, _h = self.build(base_files(), self.changed_auth())
        self.assertEqual(sorted(result.touched), ["LOGIN"])
        self.assertEqual(ac_ids(result.touched["LOGIN"]), [ac_id("LOGIN", 1), ac_id("LOGIN", 2)])
        titles = [ref.title for ref in result.touched["LOGIN"]]
        self.assertEqual(titles, ["Good password", "Bad password"])

    def test_REVIEW_MAP_AC01_changed_hunks_attached_to_spec(self) -> None:
        result, _runner, _b, _h = self.build(base_files(), self.changed_auth())
        hunks = result.hunks["LOGIN"]
        self.assertTrue(hunks)
        self.assertEqual({h.path for h in hunks}, {"src/auth.py"})
        added = [line for h in hunks for line in h.lines if line.startswith("+")]
        self.assertIn("+#", added)
        self.assertNotIn("SIGNUP", result.hunks)

    def test_REVIEW_MAP_AC01_untouched_spec_not_listed(self) -> None:
        result, _runner, _b, _h = self.build(base_files(), self.changed_auth())
        self.assertNotIn("SIGNUP", result.touched)

    def test_REVIEW_MAP_AC01_changed_test_file_touches_its_spec(self) -> None:
        head = self.head_with(
            {"tests/test_signup.py": f"def test_{under('SIGNUP', 1)}():\n    assert 1\n".encode()}
        )
        result, _runner, _b, _h = self.build(base_files(), head)
        self.assertEqual(sorted(result.touched), ["SIGNUP"])
        self.assertEqual({h.path for h in result.hunks["SIGNUP"]}, {"tests/test_signup.py"})

    def test_REVIEW_MAP_AC01_ac_hashes_from_spec_text(self) -> None:
        result, _runner, _b, head = self.build(base_files(), self.changed_auth())
        hashes = specdoc.ac_hashes((head / LOGIN_SPEC).read_text(encoding="utf-8"))
        for ref in result.touched["LOGIN"]:
            self.assertEqual(ref.head_hash, hashes[ref.ac_id])
            self.assertEqual(ref.base_hash, hashes[ref.ac_id])

    def test_REVIEW_MAP_AC01_specone_map_runs_on_head_with_changed_files(self) -> None:
        _result, runner, _b, _h = self.build(base_files(), self.changed_auth())
        map_calls = [(tree, args) for tree, command, args in runner.calls if command == "map"]
        self.assertEqual(len(map_calls), 1, runner.calls)
        self.assertEqual(map_calls[0][0], "head")
        self.assertIn("src/auth.py", map_calls[0][1])

    def test_REVIEW_MAP_AC01_specone_map_result_is_used_when_available(self) -> None:
        # specone map decides: a file it maps to LOGIN counts even though
        # LOGIN's front matter does not name it.
        head = self.head_with({"docs/login.py": b"NOTE = 1\n"})
        owners = {**DEFAULT_OWNERS, "docs/login.py": ["LOGIN"]}
        result, _runner, _b, _h = self.build(base_files(), head, owners=owners)
        self.assertEqual(sorted(result.touched), ["LOGIN"])
        self.assertNotIn("docs/login.py", result.not_covered)

    def test_REVIEW_MAP_AC01_front_matter_fallback_without_specone_map(self) -> None:
        result, runner, _b, _h = self.build(base_files(), self.changed_auth(), with_map=False)
        self.assertEqual(sorted(result.touched), ["LOGIN"])
        self.assertEqual(ac_ids(result.touched["LOGIN"]), [ac_id("LOGIN", 1), ac_id("LOGIN", 2)])
        self.assertEqual({h.path for h in result.hunks["LOGIN"]}, {"src/auth.py"})
        self.assertIn("map", runner.commands_on("head"))

    def test_REVIEW_MAP_AC01_front_matter_gives_same_result_as_map(self) -> None:
        head = self.head_with(
            {
                "src/auth.py": b"def login(u, p):\n    return False\n",
                "src/signup/deep/form.py": b"FIELDS = ['name', 'email']\n",
                "docs/notes.md": b"notes\n",
            }
        )
        with_map, _r1, _b1, _h1 = self.build(base_files(), head)
        without, _r2, _b2, _h2 = self.build(base_files(), head, with_map=False)
        self.assertEqual(without.to_json(), with_map.to_json())
        self.assertEqual(sorted(without.touched), ["LOGIN", "SIGNUP"])

    def test_REVIEW_MAP_AC01_front_matter_double_star_glob(self) -> None:
        head = self.head_with({"src/signup/deep/form.py": b"FIELDS = []\n"})
        result, _runner, _b, _h = self.build(base_files(), head, with_map=False)
        self.assertEqual(sorted(result.touched), ["SIGNUP"])
        self.assertEqual(ac_ids(result.touched["SIGNUP"]), [ac_id("SIGNUP", 1)])


# Captured from `git -c core.quotePath=false diff --src-prefix=a/ --dst-prefix=b/ -M`
# (and the same with quotePath on, as a user config may set): a path with
# " b/" and a space, a non-ASCII name, a quote, a rename and a deletion.
REAL_GIT_DIFF = (
    "diff --git a/a b/c.py b/a b/c.py\n"
    "new file mode 100644\n"
    "index 0000000..975fbec\n"
    "--- /dev/null\n"
    "+++ b/a b/c.py\t\n"
    "@@ -0,0 +1 @@\n"
    "+y\n"
    'diff --git "a/caf\\303\\251.py" "b/caf\\303\\251.py"\n'
    "new file mode 100644\n"
    "index 0000000..587be6b\n"
    "--- /dev/null\n"
    '+++ "b/caf\\303\\251.py"\n'
    "@@ -0,0 +1 @@\n"
    "+x\n"
    "diff --git a/old name.py b/new name.py\n"
    "similarity index 100%\n"
    "rename from old name.py\n"
    "rename to new name.py\n"
    'diff --git "a/q\\"t.py" "b/q\\"t.py"\n'
    "deleted file mode 100644\n"
    "index b680253..0000000\n"
    '--- "a/q\\"t.py"\n'
    "+++ /dev/null\n"
    "@@ -1 +0,0 @@\n"
    "-z\n"
    "diff --git a/tool b/tool\n"
    "old mode 100644\n"
    "new mode 100755\n"
    'diff --git "a/tab\\there" "b/tab\\there"\n'
    "old mode 100644\n"
    "new mode 100755\n"
)


class DiffPathsTest(unittest.TestCase):
    def test_REVIEW_MAP_AC01_no_changed_file_dropped_whatever_its_name(self) -> None:
        got = [(f.path, f.old_path, f.status, len(f.hunks)) for f in parse_diff(REAL_GIT_DIFF)]
        self.assertEqual(
            got,
            [
                ("a b/c.py", None, "A", 1),
                ("café.py", None, "A", 1),
                ("new name.py", "old name.py", "R", 0),
                ('q"t.py', None, "D", 1),
                ("tool", None, "M", 0),
                ("tab\there", None, "M", 0),
            ],
        )

    def test_REVIEW_MAP_AC01_unquoted_utf8_name_kept(self) -> None:
        text = "diff --git a/café.py b/café.py\n--- a/café.py\n+++ b/café.py\n@@ -1 +1 @@\n-a\n+b\n"
        (only,) = parse_diff(text)
        self.assertEqual((only.path, only.status, only.hunks[0].path), ("café.py", "M", "café.py"))

    def test_REVIEW_MAP_AC04_odd_names_reach_not_covered(self) -> None:
        base = {"keep.py": b"k\n"}
        head = {"keep.py": b"k\n", "a b/c.py": b"y\n", "café.py": b"x\n"}
        git = FakeGit({BASE_SHA: base, HEAD_SHA: head}, merge_base=BASE_SHA)
        paths = sorted(f.path for f in parse_diff(git.diff(BASE_SHA, HEAD_SHA)))
        self.assertEqual(paths, ["a b/c.py", "café.py"])

    def test_REVIEW_MAP_AC01_unquote_c_escapes(self) -> None:
        self.assertEqual(diff.unquote('"a\\\\b\\"c\\t\\n"'), 'a\\b"c\t\n')
        self.assertEqual(diff.unquote("plain"), "plain")


# --- REVIEW-MAP-AC02: test links on base and head ------------------------


class TestLinksTest(MapCase):
    def scenario(self) -> tuple[mapping.ReviewMap, TreeSpeconeRunner]:
        base = base_files()
        base["tests/test_old.py"] = f"def test_{under('LOGIN', 2)}():\n    pass\n".encode()
        head = dict(base)
        del head["tests/test_old.py"]  # deleted: AC 02 of LOGIN loses its only test
        head["tests/test_new.py"] = (
            f"def test_{under('LOGIN', 1)}_again():\n    pass\n".encode()
        )  # added
        head["tests/test_signup.py"] = b"def test_nothing():\n    pass\n"  # changed
        base_links = {
            "LOGIN": {
                ac_id("LOGIN", 1): ["tests/test_auth.py"],
                ac_id("LOGIN", 2): ["tests/test_old.py"],
            },
            "SIGNUP": {ac_id("SIGNUP", 1): ["tests/test_signup.py"]},
        }
        head_links = {
            "LOGIN": {
                ac_id("LOGIN", 1): ["tests/test_new.py", "tests/test_auth.py"],
                ac_id("LOGIN", 2): [],
            },
            "SIGNUP": {ac_id("SIGNUP", 1): []},
        }
        owners = {**DEFAULT_OWNERS, "tests/test_old.py": ["LOGIN"], "tests/test_new.py": ["LOGIN"]}
        result, runner, _b, _h = self.build(
            base, head, base_links=base_links, head_links=head_links, owners=owners
        )
        return result, runner

    def test_REVIEW_MAP_AC02_trace_runs_on_base_and_head(self) -> None:
        _result, runner = self.scenario()
        self.assertIn("trace", runner.commands_on("base"))
        self.assertIn("trace", runner.commands_on("head"))

    def test_REVIEW_MAP_AC02_gained_and_lost_tests_listed_with_files(self) -> None:
        result, _runner = self.scenario()
        self.assertEqual(
            list(result.test_links),
            [
                mapping.TestLinkChange(ac_id("LOGIN", 1), gained=("tests/test_new.py",), lost=()),
                mapping.TestLinkChange(ac_id("LOGIN", 2), gained=(), lost=("tests/test_old.py",)),
                mapping.TestLinkChange(
                    ac_id("SIGNUP", 1), gained=(), lost=("tests/test_signup.py",)
                ),
            ],
        )

    def test_REVIEW_MAP_AC02_ac_with_unchanged_links_not_listed(self) -> None:
        head = self.head_with(
            {"tests/test_auth.py": f"def test_{under('LOGIN', 1)}():\n    assert 1\n".encode()}
        )
        result, _runner, _b, _h = self.build(base_files(), head)
        self.assertEqual(result.test_links, ())

    def test_REVIEW_MAP_AC02_tested_at_head_from_head_trace(self) -> None:
        result, _runner = self.scenario()
        self.assertEqual(
            result.tested_at_head.get(ac_id("LOGIN", 1)),
            ("tests/test_auth.py", "tests/test_new.py"),
        )
        self.assertNotIn(ac_id("LOGIN", 2), result.tested_at_head)

    def test_REVIEW_MAP_AC02_trace_argv_uses_tree_root(self) -> None:
        calls: list[list[str]] = []

        def runner(argv: Sequence[str], *, cwd: Path, timeout: float) -> Any:
            calls.append(list(argv))
            return TreeSpeconeRunner({"*": {"trace": trace_payload(DEFAULT_LINKS)}})(
                argv, cwd=cwd, timeout=timeout
            )

        root = self.tmp / "base"
        SpeconeCli(["specone"], runner).trace(root)
        self.assertEqual(calls, [["specone", "--root", str(root), "trace", "--json"]])


# --- REVIEW-MAP-AC03: changed specs --------------------------------------


AC02_NEW: AcSpec = (
    "02",
    "Bad password",
    ["Given a user", "When the password is wrong", "Then locked"],
)
AC02_WRAPPED: AcSpec = (
    "02",
    "Bad password",
    ["Given a user", "When the password is wrong", "Then refused\n  with a fixed message"],
)
AC03_OLD: AcSpec = ("03", "Logout", ["Given a session", "When they log out", "Then it ends"])
AC04_NEW: AcSpec = ("04", "Reset", ["Given a user", "When they reset", "Then an email is sent"])


class ChangedSpecTest(MapCase):
    def scenario(
        self,
        *,
        approvals: Mapping[str, Mapping[str, str] | None] | None = None,
        head_issues: Sequence[Mapping[str, Any]] = (),
    ) -> tuple[mapping.ReviewMap, TreeSpeconeRunner, str, str]:
        base_text = login_md([*LOGIN_ACS, AC03_OLD])
        head_text = login_md([LOGIN_ACS[0], AC02_NEW, AC04_NEW])
        base = base_files()
        base[LOGIN_SPEC] = base_text.encode()
        head = dict(base)
        head[LOGIN_SPEC] = head_text.encode()
        result, runner, _b, _h = self.build(
            base, head, approvals=approvals, head_issues=head_issues
        )
        return result, runner, base_text, head_text

    def change(self, result: mapping.ReviewMap) -> mapping.SpecChange:
        self.assertEqual(len(result.spec_changes), 1, result.spec_changes)
        return result.spec_changes[0]

    def test_REVIEW_MAP_AC03_added_changed_removed_listed_by_id(self) -> None:
        result, _runner, _bt, _ht = self.scenario()
        change = self.change(result)
        self.assertEqual(change.spec_id, "LOGIN")
        self.assertEqual(change.path, LOGIN_SPEC)
        self.assertEqual(change.added, (ac_id("LOGIN", 4),))
        self.assertEqual(change.changed, (ac_id("LOGIN", 2),))
        self.assertEqual(change.removed, (ac_id("LOGIN", 3),))

    def test_REVIEW_MAP_AC03_each_ac_hash_at_base_and_head(self) -> None:
        result, _runner, base_text, head_text = self.scenario()
        base_hashes, head_hashes = specdoc.ac_hashes(base_text), specdoc.ac_hashes(head_text)
        refs = {ref.ac_id: ref for ref in result.touched["LOGIN"]}
        for ref_id in (ac_id("LOGIN", 2), ac_id("LOGIN", 3), ac_id("LOGIN", 4)):
            with self.subTest(ac_id=ref_id):
                self.assertIn(ref_id, refs)
                self.assertEqual(refs[ref_id].base_hash, base_hashes.get(ref_id))
                self.assertEqual(refs[ref_id].head_hash, head_hashes.get(ref_id))
        self.assertIsNone(refs[ac_id("LOGIN", 4)].base_hash)
        self.assertIsNone(refs[ac_id("LOGIN", 3)].head_hash)
        self.assertNotEqual(refs[ac_id("LOGIN", 2)].base_hash, refs[ac_id("LOGIN", 2)].head_hash)

    def test_REVIEW_MAP_AC03_whitespace_only_edit_is_not_a_change(self) -> None:
        base = base_files()
        head = dict(base)
        head[LOGIN_SPEC] = base[LOGIN_SPEC].replace(
            b"- **Then** refused", b"-  **Then**   refused "
        )
        self.assertNotEqual(head[LOGIN_SPEC], base[LOGIN_SPEC])
        result, _runner, _b, _h = self.build(base, head)
        changes = [c for c in result.spec_changes if c.spec_id == "LOGIN"]
        for change in changes:
            self.assertEqual((change.added, change.changed, change.removed), ((), (), ()))

    def test_REVIEW_MAP_AC03_approved_on_base_from_base_state(self) -> None:
        base_text = login_md([*LOGIN_ACS, AC03_OLD])
        approved = specdoc.ac_hashes(base_text)  # AC01, AC02, AC03 approved on base
        result, runner, _bt, _ht = self.scenario(approvals={"LOGIN": approved, "SIGNUP": None})
        change = self.change(result)
        self.assertIn(ac_id("LOGIN", 2), change.approved_on_base)
        self.assertNotIn(ac_id("LOGIN", 4), change.approved_on_base)
        self.assertLessEqual(
            change.approved_on_base, {*change.added, *change.changed, *change.removed}
        )
        state_calls = [(t, a) for t, c, a in runner.calls if c == "state"]
        self.assertIn(("base", ("get", "LOGIN")), state_calls)

    def test_REVIEW_MAP_AC03_not_approved_when_base_has_no_approval(self) -> None:
        result, _runner, _bt, _ht = self.scenario(approvals={"LOGIN": None, "SIGNUP": None})
        self.assertEqual(self.change(result).approved_on_base, frozenset())

    def test_REVIEW_MAP_AC03_new_spec_unknown_on_base_is_not_approved(self) -> None:
        head = self.head_with()
        head["specs/features/audit/spec.md"] = (
            spec_md(
                "AUDIT", code=["src/audit.py"], tests=["tests/test_audit.py"], acs=SIGNUP_ACS[:1]
            )
            .replace("SIGNUP", "AUDIT")
            .encode()
        )
        result, _runner, _b, _h = self.build(
            base_files(), head, approvals={"LOGIN": None, "SIGNUP": None}
        )
        change = next(c for c in result.spec_changes if c.spec_id == "AUDIT")
        self.assertEqual(change.added, (ac_id("AUDIT", 1),))
        self.assertEqual(change.approved_on_base, frozenset())

    def renamed(
        self, head_id: str, approvals: Mapping[str, Mapping[str, str] | None]
    ) -> tuple[mapping.ReviewMap, TreeSpeconeRunner]:
        """Changes LOGIN's AC02 and its front matter `id` in the same pull request."""
        base_text = login_md()
        head_text = login_md([LOGIN_ACS[0], AC02_NEW]).replace("id: LOGIN\n", f"id: {head_id}\n")
        base = base_files()
        base[LOGIN_SPEC] = base_text.encode()
        head = dict(base)
        head[LOGIN_SPEC] = head_text.encode()
        result, runner, _b, _h = self.build(base, head, approvals=approvals)
        return result, runner

    def test_REVIEW_CHECKS_AC04_renamed_spec_keeps_base_approval_and_is_stale(self) -> None:
        # Head `validate` knows only the new ID, so it reports no approval_stale;
        # the base approvals are read under the base ID and the rename counts as drift.
        approved = specdoc.ac_hashes(login_md())
        result, runner = self.renamed("LOGINX", {"LOGIN": approved, "SIGNUP": None})
        change = self.change(result)
        self.assertEqual(change.spec_id, "LOGINX")
        self.assertIn(ac_id("LOGIN", 2), change.approved_on_base)
        self.assertTrue(change.approval_stale)
        state_calls = [(t, a) for t, c, a in runner.calls if c == "state"]
        self.assertEqual(state_calls, [("base", ("get", "LOGIN"))])
        drift = [f for f in checks.deterministic(result) if f.lens == "spec-drift"]
        self.assertEqual(
            [(f.ac_id, f.severity.label) for f in drift], [(ac_id("LOGIN", 2), "blocker")]
        )

    def reapproved(
        self, approved: Mapping[str, str], *, head_approvals: bool
    ) -> mapping.SpecChange:
        """LOGIN's approved AC02 changed; head `validate` reports no `approval_stale`."""
        base_text, head_text = login_md(), login_md([LOGIN_ACS[0], AC02_NEW])
        base = base_files()
        base[LOGIN_SPEC] = base_text.encode()
        head = dict(base)
        head[LOGIN_SPEC] = head_text.encode()
        result, _runner, _b, _h = self.build(
            base,
            head,
            approvals={"LOGIN": approved, "SIGNUP": None},
            head_approvals=head_approvals,
        )
        return self.change(result)

    def test_REVIEW_CHECKS_AC04_untrusted_head_reapproval_does_not_count(self) -> None:
        # Owner-accepted 2026-12-01: a fork's own state file cannot re-approve.
        change = self.reapproved(specdoc.ac_hashes(login_md()), head_approvals=False)
        self.assertEqual(change.changed, (ac_id("LOGIN", 2),))
        self.assertTrue(change.approval_stale)

    def test_REVIEW_CHECKS_AC04_trusted_head_reapproval_counts(self) -> None:
        change = self.reapproved(specdoc.ac_hashes(login_md()), head_approvals=True)
        self.assertFalse(change.approval_stale)

    def test_REVIEW_CHECKS_AC04_untrusted_head_counts_hashes_the_base_already_holds(
        self,
    ) -> None:
        # The base approval already holds the head's AC hash: nothing to re-approve.
        approved = specdoc.ac_hashes(login_md([LOGIN_ACS[0], AC02_NEW]))
        change = self.reapproved(approved, head_approvals=False)
        self.assertFalse(change.approval_stale)

    def wrapped(self, version: int | None) -> tuple[mapping.ReviewMap, mapping.SpecChange]:
        """A fork edits only the wrapped line of LOGIN's approved AC02 (v0.32 final audit)."""
        base_text = login_md([LOGIN_ACS[0], AC02_WRAPPED])
        head_text = base_text.replace("a fixed message", "a changed message")
        base = base_files()
        base[LOGIN_SPEC] = base_text.encode()
        head = dict(base)
        head[LOGIN_SPEC] = head_text.encode()
        hashes = cli_ac_hashes(base_text, version or 1)
        result, _runner, _b, _h = self.build(
            base,
            head,
            approvals={"LOGIN": hashes, "SIGNUP": None},
            hash_versions={"LOGIN": version} if version else None,
            head_approvals=False,
        )
        return result, self.change(result)

    def test_FORK_SECURITY_AC03_wrapped_line_edit_of_approved_ac_is_spec_drift(self) -> None:
        result, change = self.wrapped(2)
        self.assertEqual(change.changed, (ac_id("LOGIN", 2),))
        self.assertTrue(change.approval_stale)
        drift = [f for f in checks.deterministic(result) if f.lens == "spec-drift"]
        self.assertEqual(
            [(f.ac_id, f.severity.label) for f in drift], [(ac_id("LOGIN", 2), "blocker")]
        )

    def test_AC_HASH_FULL_AC03_wrapped_line_edit_keeps_a_version_1_approval(self) -> None:
        # The CLI checks an approval without `hash_version` with the version 1
        # rule, which does not cover continuation lines: no drift either.
        for version in (None, 1):
            with self.subTest(version=version):
                _result, change = self.wrapped(version)
                self.assertFalse(change.approval_stale)

    def test_AC_HASH_FULL_AC03_unknown_hash_version_counts_as_stale(self) -> None:
        _result, change = self.wrapped(3)
        self.assertTrue(change.approval_stale)

    def test_REVIEW_CHECKS_AC04_unapproved_renamed_spec_is_not_stale(self) -> None:
        result, _runner = self.renamed("LOGINX", {"LOGIN": None, "SIGNUP": None})
        self.assertFalse(self.change(result).approval_stale)

    def test_REVIEW_MAP_AC03_spec_id_not_in_specone_format_never_reaches_argv(self) -> None:
        approved = specdoc.ac_hashes(login_md())
        result, runner = self.renamed("--root=/x", {"LOGIN": approved, "SIGNUP": None})
        change = self.change(result)
        # The base ID is used; the head value is never passed to specone.
        self.assertEqual(change.spec_id, "LOGIN")
        self.assertTrue(change.approval_stale)
        argv_text = repr(runner.calls)
        self.assertNotIn("--root=/x", argv_text)

    def test_REVIEW_MAP_AC03_specone_cli_refuses_ids_not_in_specone_format(self) -> None:
        calls: list[Sequence[str]] = []

        def runner(argv: Sequence[str], *, cwd: Path, timeout: float) -> Any:
            calls.append(argv)
            raise AssertionError("specone must not run")

        cli = SpeconeCli(["specone"], runner)
        self.assertIsNone(cli.state(self.tmp, "--root=/x"))
        with self.assertRaises(ReviewError):
            cli.validate(self.tmp, ["-x"])
        self.assertEqual(calls, [])

    def test_REVIEW_MAP_AC03_approval_stale_from_head_validate(self) -> None:
        stale = issue("error", "approval_stale", "LOGIN", "LOGIN changed since approval")
        result, runner, _bt, _ht = self.scenario(head_issues=[stale])
        self.assertTrue(self.change(result).approval_stale)
        self.assertIn("validate", runner.commands_on("head"))

    def test_REVIEW_MAP_AC03_not_stale_without_issue(self) -> None:
        other = issue("warning", "untested_ac", "LOGIN", f"{ac_id('LOGIN', 4)} has no test")
        result, _runner, _bt, _ht = self.scenario(head_issues=[other])
        self.assertFalse(self.change(result).approval_stale)

    def test_REVIEW_MAP_AC03_state_returns_none_on_error_payload(self) -> None:
        runner = TreeSpeconeRunner({"*": {"state": state_handler({})}})
        self.assertIsNone(SpeconeCli(["specone"], runner).state(self.tmp, "NOPE"))
        self.assertEqual(runner.calls, [(self.tmp.name, "state", ("get", "NOPE"))])

    def test_REVIEW_MAP_AC03_state_raises_when_specone_cannot_read_the_state(self) -> None:
        # Only "unknown spec" means "no approval"; any other error is not hidden.
        runner = TreeSpeconeRunner({"*": {"state": state_handler({"LOGIN": BROKEN_STATE})}})
        with self.assertRaises(SpeconeStateError) as caught:
            SpeconeCli(["specone"], runner).state(self.tmp, "LOGIN")
        self.assertIn("schema_version", str(caught.exception))
        self.assertIsInstance(caught.exception, ReviewError)

    def test_REVIEW_MAP_AC03_unreadable_base_state_is_reported_not_hidden(self) -> None:
        result, _runner, _bt, _ht = self.scenario(approvals={"LOGIN": BROKEN_STATE, "SIGNUP": None})
        change = self.change(result)
        self.assertEqual(change.approved_on_base, frozenset())
        messages = result.validate_errors.get("LOGIN", ())
        self.assertTrue(
            any("approval state" in m and "schema_version" in m for m in messages), messages
        )
        self.assertTrue(any("spec-drift" in m for m in messages), messages)

    def test_REVIEW_MAP_AC03_state_returns_payload(self) -> None:
        runner = TreeSpeconeRunner(
            {"*": {"state": state_handler({"LOGIN": {ac_id("LOGIN", 1): "x"}})}}
        )
        payload = SpeconeCli(["specone"], runner).state(self.tmp, "LOGIN")
        assert payload is not None
        self.assertEqual(payload["approval"]["ac_hashes"], {ac_id("LOGIN", 1): "x"})

    def test_REVIEW_MAP_AC03_state_rejects_unexpected_schema(self) -> None:
        runner = TreeSpeconeRunner({"*": {"state": {"schema": "specone.trace/1", "ok": True}}})
        with self.assertRaises(ReviewError):
            SpeconeCli(["specone"], runner).state(self.tmp, "LOGIN")


# --- REVIEW-MAP-AC04: files no spec covers -------------------------------


class NotCoveredTest(MapCase):
    def test_REVIEW_MAP_AC04_skip_globs_are_the_ac_list(self) -> None:
        self.assertEqual(tuple(mapping.SKIP_GLOBS), AC04_SKIP_GLOBS)

    def test_REVIEW_MAP_AC04_unmatched_files_listed_sorted_once(self) -> None:
        head = self.head_with(
            {
                "README.md": b"# demo changed\n",
                "docs/notes.md": b"notes\n",
                "src/auth.py": b"x = 1\n",
            }
        )
        result, _runner, _b, _h = self.build(base_files(), head)
        self.assertEqual(result.not_covered, ("README.md", "docs/notes.md"))

    def test_REVIEW_MAP_AC04_unmatched_files_without_specone_map(self) -> None:
        head = self.head_with({"docs/notes.md": b"notes\n", "src/auth.py": b"x = 1\n"})
        result, _runner, _b, _h = self.build(base_files(), head, with_map=False)
        self.assertEqual(result.not_covered, ("docs/notes.md",))

    def test_REVIEW_MAP_AC04_every_skip_glob_skipped_and_not_listed(self) -> None:
        head = self.head_with({"docs/notes.md": b"notes\n"})
        for path in SKIPPED_FILES:
            head[path] = b"generated\n"
        for with_map in (True, False):
            with self.subTest(with_map=with_map):
                result, _runner, _b, _h = self.build(base_files(), head, with_map=with_map)
                self.assertEqual(result.not_covered, ("docs/notes.md",))

    def test_REVIEW_MAP_AC04_specone_and_feature_spec_files_skipped(self) -> None:
        head = self.head_with(
            {
                ".specone/state/LOGIN.json": b"{}\n",
                ".specone/metrics/LOGIN.json": b"{}\n",
                "specs/features/login/design.md": b"# Design\n",
                "specs/features/login/pr.md": b"# PR\n",
                "specs/features/login/changes/001.md": b"# Change\n",
                "specs/features/login/review.sarif": b"{}\n",
                "docs/notes.md": b"notes\n",
            }
        )
        for with_map in (True, False):
            with self.subTest(with_map=with_map):
                result, _runner, _b, _h = self.build(base_files(), head, with_map=with_map)
                self.assertEqual(result.not_covered, ("docs/notes.md",))

    def test_REVIEW_MAP_AC04_deleted_feature_spec_folder_files_skipped(self) -> None:
        base = base_files()
        design = "specs/features/login/design.md"
        base[design] = b"# Design\n"
        head = dict(base)
        del head[LOGIN_SPEC]
        del head[design]
        for with_map in (True, False):
            with self.subTest(with_map=with_map):
                result, _runner, _b, _h = self.build(base, head, with_map=with_map)
                self.assertEqual(result.not_covered, ())

    def test_REVIEW_MAP_AC04_glob_match_rules(self) -> None:
        cases = [
            ("**/*.lock", "yarn.lock", True),
            ("**/*.lock", "a/b/c.lock", True),
            ("**/package-lock.json", "package-lock.json", True),
            ("vendor/**", "vendor/a/b.go", True),
            ("vendor/**", "src/vendor/a.go", False),
            ("**/node_modules/**", "web/node_modules/p/i.js", True),
            ("**/*.min.js", "static/app.min.js", True),
            ("**/*.min.js", "static/app.js", False),
            ("**/*_pb2.py", "proto/msg_pb2.py", True),
            ("src/*.py", "src/a.py", True),
            ("src/*.py", "src/a/b.py", False),
            ("src/?.py", "src/a.py", True),
            ("src/?.py", "src/ab.py", False),
            ("**/x.py", "x.py", True),
            ("src/signup/**", "src/signup/deep/form.py", True),
            ("dist/**", "distribution/a.js", False),
        ]
        for pattern, path, expected in cases:
            with self.subTest(pattern=pattern, path=path):
                self.assertIs(globs.match(pattern, path), expected)

    def test_REVIEW_MAP_AC04_summary_lists_not_covered_once_as_one_list(self) -> None:
        files = ("README.md", "docs/notes.md", "scripts/run.sh")
        text = summary.render(notes=[], touched=[], untested=[], findings=[], not_covered=files)
        lines = text.splitlines()
        rows = [index for index, line in enumerate(lines) if any(f"`{f}`" in line for f in files)]
        self.assertEqual(len(rows), len(files), text)
        self.assertEqual(rows, list(range(rows[0], rows[0] + len(files))), text)
        for path in files:
            self.assertEqual(text.count(path), 1, text)
            self.assertIn(f"- `{path}`", text)

    def test_REVIEW_MAP_AC04_file_named_like_an_option_is_matched(self) -> None:
        # SpeconeCli passes `-auth.py` as `./-auth.py`; specone echoes that name.
        head = self.head_with({"-auth.py": b"x = 1\n"})
        owners = {**DEFAULT_OWNERS, "./-auth.py": ["LOGIN"]}
        result, _runner, _b, _h = self.build(base_files(), head, owners=owners)
        self.assertNotIn("-auth.py", result.not_covered)
        self.assertEqual(sorted(result.touched), ["LOGIN"])

    def test_REVIEW_MAP_AC04_summary_paths_from_pr_cannot_break_out(self) -> None:
        files = ("a`b<img src=x onerror=alert(1)>.py", "`lead.py", "@team <!-- x -->.md")
        text = summary.render(notes=[], touched=[], untested=[], findings=[], not_covered=files)
        self.assertIn("- ``a`b<img src=x onerror=alert(1)>.py``", text)
        self.assertIn("- `` `lead.py ``", text)
        # A marker-like name is broken by zero-width spaces, so it can never
        # be read back as a marker (FINDINGS-STORE-AC06).
        self.assertIn("- `@team <\u200b!-- x --\u200b>.md`", text)
        self.assertNotIn("<!--", text)

    def test_REVIEW_MAP_AC05_summary_messages_and_ids_are_inert(self) -> None:
        text = summary.render(
            notes=[],
            touched=[],
            untested=[],
            findings=[],
            validate_errors={"X<b>|": ("bad ``<img src=x>`` `here`",)},
        )
        self.assertIn("- **X&lt;b&gt;\\|**", text)
        self.assertIn("  - ``` bad ``<img src=x>`` `here` ```", text)

    def test_REVIEW_MAP_AC04_summary_without_not_covered_files_has_no_list(self) -> None:
        text = summary.render(notes=[], touched=[], untested=[], findings=[], not_covered=())
        self.assertNotIn("- `", text)


# --- REVIEW-MAP-AC05: spec format problems -------------------------------


class FormatProblemsTest(MapCase):
    def test_REVIEW_MAP_AC05_errors_listed_under_spec_others_still_mapped(self) -> None:
        head = self.head_with({"src/auth.py": b"x = 1\n", "src/signup/deep/form.py": b"y = 2\n"})
        issues = [
            issue("error", "section_missing", "SIGNUP", FORMAT_ERROR),
            issue(
                "warning",
                "untested_ac",
                "LOGIN",
                f"{ac_id('LOGIN', 2)} has no test that mentions it",
            ),
        ]
        result, _runner, _b, _h = self.build(base_files(), head, head_issues=issues)
        self.assertEqual(result.validate_errors, {"SIGNUP": (FORMAT_ERROR,)})
        self.assertEqual(sorted(result.touched), ["LOGIN", "SIGNUP"])
        self.assertEqual(ac_ids(result.touched["LOGIN"]), [ac_id("LOGIN", 1), ac_id("LOGIN", 2)])

    def test_REVIEW_MAP_AC05_test_syntax_error_warning_is_accepted_and_not_an_error(self) -> None:
        # specone trace spec, AC 5 (2026-12-01): `--require-tests` may report the
        # warning `test_syntax_error`; it is a warning, never a spec error.
        head = self.head_with({"src/auth.py": b"x = 1\n"})
        issues = [
            issue(
                "warning",
                "test_syntax_error",
                "LOGIN",
                "tests/test_login.py:3: test file has a syntax error",
            )
        ]
        result, _runner, _b, _h = self.build(base_files(), head, head_issues=issues)
        self.assertEqual(result.validate_errors, {})
        self.assertEqual(sorted(result.touched), ["LOGIN"])

    def test_REVIEW_MAP_AC05_no_errors_gives_empty_map(self) -> None:
        result, _runner, _b, _h = self.build(base_files(), self.head_with({"src/auth.py": b"x\n"}))
        self.assertEqual(result.validate_errors, {})

    def test_REVIEW_MAP_AC05_validate_returns_payload_on_exit_1(self) -> None:
        payload = validate_payload([issue("error", "section_missing", "SIGNUP", FORMAT_ERROR)])
        runner = TreeSpeconeRunner({"*": {"validate": payload}})
        result = SpeconeCli(["specone"], runner).validate(self.tmp)
        self.assertEqual(result["issues"][0]["message"], FORMAT_ERROR)

    def test_REVIEW_MAP_AC05_validate_passes_spec_ids(self) -> None:
        runner = TreeSpeconeRunner({"*": {"validate": validate_payload()}})
        SpeconeCli(["specone"], runner).validate(self.tmp, ["LOGIN", "SIGNUP"])
        self.assertEqual(runner.calls, [(self.tmp.name, "validate", ("LOGIN", "SIGNUP"))])

    def test_REVIEW_MAP_AC05_summary_lists_errors_under_each_spec(self) -> None:
        text = summary.render(
            notes=[],
            touched=[],
            untested=[],
            findings=[],
            validate_errors={"SIGNUP": (FORMAT_ERROR,), "AUDIT": ("front matter has no id",)},
        )
        self.assertLess(text.index("AUDIT"), text.index("front matter has no id"), text)
        self.assertLess(text.index("SIGNUP"), text.index(FORMAT_ERROR), text)
        first, second = sorted(
            [("AUDIT", "front matter has no id"), ("SIGNUP", FORMAT_ERROR)],
            key=lambda pair: text.index(pair[0]),
        )
        self.assertLess(text.index(first[1]), text.index(second[0]), text)


# --- REVIEW-MAP-AC06: exact and free -------------------------------------


class ExactTest(MapCase):
    def head(self) -> dict[str, bytes]:
        head = self.head_with(
            {
                "src/auth.py": b"x = 1\n",
                "src/signup/deep/form.py": b"y = 2\n",
                "tests/test_auth.py": None,
                "docs/b.md": b"b\n",
                "docs/a.md": b"a\n",
            }
        )
        head[LOGIN_SPEC] = login_md([LOGIN_ACS[0], AC02_NEW, AC04_NEW]).encode()
        return head

    def test_REVIEW_MAP_AC06_two_runs_give_identical_results(self) -> None:
        first, _r1, _b1, _h1 = self.build(base_files(), self.head())
        second, _r2, _b2, _h2 = self.build(base_files(), self.head())
        self.assertEqual(first, second)
        self.assertEqual(
            json.dumps(first.to_json(), ensure_ascii=False),
            json.dumps(second.to_json(), ensure_ascii=False),
        )

    def test_REVIEW_MAP_AC06_result_does_not_depend_on_diff_order(self) -> None:
        first, _r1, _b1, _h1 = self.build(base_files(), self.head())
        second, _r2, _b2, _h2 = self.build(base_files(), self.head(), reverse_diff=True)
        self.assertEqual(json.dumps(first.to_json()), json.dumps(second.to_json()))

    def test_REVIEW_MAP_AC06_to_json_is_plain_json_with_sorted_lists(self) -> None:
        result, _runner, _b, _h = self.build(base_files(), self.head())
        data = result.to_json()
        self.assertEqual(json.loads(json.dumps(data)), data)
        self.assertEqual(list(result.not_covered), sorted(result.not_covered))
        self.assertEqual(list(result.touched), sorted(result.touched))
        self.assertEqual(
            [c.ac_id for c in result.test_links], sorted(c.ac_id for c in result.test_links)
        )

    def test_REVIEW_MAP_AC06_build_map_takes_no_llm_client(self) -> None:
        params = inspect.signature(mapping.build_map).parameters
        self.assertEqual(
            list(params), ["base", "head", "diff", "specone", "specs_path", "head_approvals"]
        )
        for param in params.values():
            self.assertNotIn("llm", str(param.annotation).lower())

    def test_REVIEW_MAP_AC06_mapping_never_reaches_network_or_programs(self) -> None:
        # build() runs build_map inside no_network_no_subprocess; any call fails it.
        result, _runner, _b, _h = self.build(base_files(), self.head())
        self.assertTrue(result.touched)


# --- pipeline: the summary of a real run ---------------------------------


class PipelineMapTest(unittest.TestCase):
    """Runs `run.run` on the GREET fixture with a tree-aware fake specone."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def run_action(
        self,
        head_extra: Mapping[str, bytes],
        issues: Sequence[Mapping[str, Any]] = (),
        *,
        llm: StubLlm | None = None,
    ) -> tuple[int, dict[str, str], str, FakeGitHub, StubLlm]:
        """Runs the action; only with `llm` given does the run have an LLM step."""
        with_llm = llm is not None
        base: dict[str, bytes] = {
            ".specone/config.toml": b'specs_dir = "specs/features"\n',
            GREET_SPEC: SPEC_MD,
            "src/greet.py": b'def greet(n):\n    return "Hello, " + n\n',
            "tests/test_greet.py": f"def test_{under('GREET', 1)}():\n    pass\n".encode(),
        }
        head = {**base, "src/greet.py": b'def greet(n):\n    return "Hi, " + n\n', **head_extra}
        owners: dict[str, list[str]] = {"src/greet.py": ["GREET"], "src/broken.py": ["BROKEN"]}
        links = {"GREET": {ac_id("GREET", 1): ["tests/test_greet.py"]}}
        if BROKEN_SPEC in head:
            links["BROKEN"] = {ac_id("BROKEN", 1): []}
        work = self.tmp / "work"
        work.mkdir()

        trees: dict[str, dict[str, Any]] = {
            "*": {
                "validate": validate_payload(issues),
                "trace": trace_payload(links),
                "map": map_handler(work / "head", owners),
                "state": state_handler({"GREET": None, "BROKEN": None}),
                "stack": {"schema": "specone.stack/1", "ok": True, "stacks": []},
            }
        }
        output_file, summary_file = self.tmp / "out", self.tmp / "summary"
        output_file.write_text("")
        summary_file.write_text("")
        env = {
            **input_env(),
            "GITHUB_OUTPUT": str(output_file),
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "RUNNER_TEMP": str(self.tmp),  # analyze runs write their artifact here (FORK-SECURITY)
        }
        github = FakeGitHub()
        llm = llm if llm is not None else StubLlm()
        event = Event(
            name="pull_request",
            repo="owner/repo",
            pr_number=7,
            base_sha=BASE_SHA,
            head_sha=HEAD_SHA,
            head_repo="owner/repo",
            is_fork=False,
            workflow_run=None,
        )
        log = io.StringIO()
        with (
            no_network_no_subprocess(),
            contextlib.redirect_stdout(log),
            contextlib.redirect_stderr(log),
        ):
            code = run.run(
                parse_inputs(env, SPECS),
                event,
                env,
                git=FakeGit({BASE_SHA: base, HEAD_SHA: head}, merge_base=BASE_SHA),
                specone=SpeconeCli(["specone"], TreeSpeconeRunner(trees)),
                github=github,
                llm=llm if with_llm else None,
                workdir=work,
            )
        return code, read_outputs(output_file), summary_file.read_text("utf-8"), github, llm

    def test_REVIEW_MAP_AC04_job_summary_lists_not_covered_once_no_inline(self) -> None:
        extra = {"docs/notes.md": b"notes\n", "yarn.lock": b"lock\n", "vendor/x.go": b"x\n"}
        _code, _outputs, text, github, _llm = self.run_action(extra)
        self.assertEqual(text.count("docs/notes.md"), 1, text)
        self.assertIn("- `docs/notes.md`", text)
        self.assertNotIn("yarn.lock", text)
        self.assertNotIn("vendor/x.go", text)
        # The store, the SARIF upload and an in-place summary update are no
        # comment (REVIEW-PUBLISH-AC04, AC06); no inline comment is on a
        # file no spec covers.
        not_comments = {"create_commit", "set_ref", "upload_sarif", "update_review_body"}
        comment_writes = {name for name, _args in github.writes} - not_comments
        self.assertEqual(comment_writes, set())
        for path in ("docs/notes.md", "yarn.lock", "vendor/x.go"):
            for comment in github.inline_comments.get(7, []):
                self.assertNotEqual(comment.get("path"), path)

    def test_REVIEW_MAP_AC05_job_summary_lists_errors_and_reviews_other_specs(self) -> None:
        broken = spec_md("BROKEN", code=["src/broken.py"], tests=[], acs=SIGNUP_ACS).replace(
            "SIGNUP", "BROKEN"
        )
        extra = {BROKEN_SPEC: broken.encode(), "src/broken.py": b"b = 1\n"}
        issues = [issue("error", "section_missing", "BROKEN", FORMAT_ERROR)]
        _code, outputs, text, _github, _llm = self.run_action(extra, issues)
        self.assertIn(FORMAT_ERROR, text)
        self.assertLess(text.index("BROKEN"), text.index(FORMAT_ERROR), text)
        self.assertIn(ac_id("GREET", 1), outputs["acs-touched"].splitlines())

    def test_REVIEW_MAP_AC06_run_makes_no_llm_call_for_mapping(self) -> None:
        # With the LLM step on, the only calls are the AC reviews (2 passes of
        # the one touched AC): mapping made none.
        reply = LlmReply('{"verdict": "implemented", "reason": "ok", "hunks": []}', 10, 5, 0)
        stub = StubLlm([reply, reply])
        _code, outputs, _text, _github, llm = self.run_action({"docs/notes.md": b"n\n"}, llm=stub)
        self.assertEqual(len(llm.requests), 2)
        for request in llm.requests:
            self.assertTrue(request.user.startswith(prompts.AC_TASK))  # REVIEW-HARDEN-AC04 layout
            self.assertIn(ac_id("GREET", 1), request.user)
        self.assertEqual(outputs["acs-touched"], ac_id("GREET", 1))


# --- contract tests against the real specone CLI of this repo -------------


class RealSpeconeContractTest(MapCase):
    """Runs `build_map` with the real specone CLI on temp base and head projects."""

    def approve(self, root: Path, spec_id: str) -> dict[str, Any]:
        history = [
            {
                "from": None,
                "to": "draft",
                "at": "2026-11-01T00:00:00Z",
                "by": "t",
                "note": "",
                "rework": False,
                "forced": False,
            },
            {
                "from": "draft",
                "to": "spec_review",
                "at": "2026-11-01T00:00:00Z",
                "by": "t",
                "note": "",
                "rework": False,
                "forced": False,
            },
        ]
        state = {
            "schema_version": 1,
            "id": spec_id,
            "state": "spec_review",
            "lane": "full",
            "approval": None,
            "blocked_from": None,
            "question": None,
            "runs": [],
            "history": history,
        }
        path = root / SPECS / spec_id.lower() / "state.json"  # specone D0045
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
        done = subprocess.run(
            [
                *SPECONE_ARGV,
                "--root",
                str(root),
                "approve",
                spec_id,
                "--by",
                "contract-test",
                "--json",
            ],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        payload: dict[str, Any] = json.loads(done.stdout)
        return payload

    def real_map(self) -> tuple[mapping.ReviewMap, str, str]:
        base = base_files()
        base_text = login_md([*LOGIN_ACS, AC03_OLD])
        base[LOGIN_SPEC] = base_text.encode()
        head = dict(base)
        head_text = login_md([LOGIN_ACS[0], AC02_NEW, AC04_NEW])
        head[LOGIN_SPEC] = head_text.encode()
        head["src/auth.py"] = b"def login(user, password):\n    return False\n"
        head["tests/test_auth.py"] = (
            f"def test_{under('LOGIN', 1)}():\n    pass\n\n\n"
            f"def test_{under('LOGIN', 2)}():\n    pass\n"
        ).encode()
        head["docs/notes.md"] = b"notes\n"
        head["yarn.lock"] = b"lock\n"
        base_dir, head_dir, diff = self.trees(base, head)
        self.approve(base_dir, "LOGIN")
        state = base_dir / SPECS / "login" / "state.json"
        shutil.copy(state, head_dir / SPECS / "login" / "state.json")
        result = mapping.build_map(base_dir, head_dir, diff, SpeconeCli(SPECONE_ARGV), SPECS)
        return result, base_text, head_text

    def test_REVIEW_MAP_AC03_ac_hash_matches_real_specone_approve(self) -> None:
        base_dir, _head, _diff = self.trees(base_files(), base_files())
        payload = self.approve(base_dir, "LOGIN")
        text = (base_dir / LOGIN_SPEC).read_text(encoding="utf-8")
        self.assertEqual(payload["approval"]["ac_hashes"], specdoc.ac_hashes(text))

    def test_REVIEW_MAP_AC01_real_specone_map_matches_front_matter(self) -> None:
        head = self.head_with({"src/auth.py": b"x = 1\n", "src/signup/deep/form.py": b"y\n"})
        head["docs/notes.md"] = b"n\n"
        base_dir, head_dir, diff = self.trees(base_files(), head)
        real = mapping.build_map(base_dir, head_dir, diff, SpeconeCli(SPECONE_ARGV), SPECS)
        self.assertEqual(sorted(real.touched), ["LOGIN", "SIGNUP"])
        fallback, _runner, _b, _h = self.build(base_files(), head, with_map=False)
        self.assertEqual(sorted(fallback.touched), sorted(real.touched))
        for spec_id in real.touched:
            self.assertEqual(
                [dataclasses.astuple(r)[:2] for r in fallback.touched[spec_id]],
                [dataclasses.astuple(r)[:2] for r in real.touched[spec_id]],
            )
        self.assertEqual(fallback.not_covered, real.not_covered)

    def test_REVIEW_MAP_AC02_real_trace_links(self) -> None:
        result, _bt, _ht = self.real_map()
        links = {c.ac_id: c for c in result.test_links}
        self.assertEqual(links[ac_id("LOGIN", 2)].gained, ("tests/test_auth.py",))

    def test_REVIEW_MAP_AC03_real_spec_change_approval_and_stale(self) -> None:
        result, _bt, _ht = self.real_map()
        change = next(c for c in result.spec_changes if c.spec_id == "LOGIN")
        self.assertEqual(
            (change.added, change.changed, change.removed),
            ((ac_id("LOGIN", 4),), (ac_id("LOGIN", 2),), (ac_id("LOGIN", 3),)),
        )
        self.assertIn(ac_id("LOGIN", 2), change.approved_on_base)
        self.assertNotIn(ac_id("LOGIN", 4), change.approved_on_base)
        self.assertTrue(change.approval_stale)

    def test_REVIEW_MAP_AC04_real_not_covered(self) -> None:
        result, _bt, _ht = self.real_map()
        self.assertEqual(result.not_covered, ("docs/notes.md",))


if __name__ == "__main__":
    unittest.main()
