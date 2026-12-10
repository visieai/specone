"""Tests for a GitHub review of the spec pull request as its approval (spec: SPEC-PR-SYNC).

`specone approve <ID> --pr <n>` reads the pull request through `gh`
(APPROVE-PR amends SPEC-PR-SYNC-AC01 to AC03: one approve command, and a
refusal exits 1 with its code in `refusals`).
These tests never touch the network: `FakeGh` writes a fake `gh` into a
temporary bin folder placed first on `PATH` (a POSIX `sh` wrapper, or a
`gh.cmd` wrapper on Windows, both running one Python script). The script maps
its arguments to answers stored in a fixture file (`routes.json`) in a fixture
folder named by `SPECONE_FAKE_GH_DIR`, logs every call to `calls.jsonl`, and
exits 1 for any call it does not know.

Keys: `api <endpoint>` for `gh api` (flags such as `--paginate` and their
values are ignored; any `repos/<owner>/<repo>/` is read as
`repos/{owner}/{repo}/`), else the non-flag words (`auth status`). Failure
cases (not logged in, no review, ...) change one route with `FakeGh.route` or
drop it with `FakeGh.drop`.

The CLI runs in-process (`tests.support.run_cli`), so a missing command is an
assertion failure on its exit code, not a load error. AC IDs of the fixture
spec are built from parts (`flow_support.ac_ids`).
"""

from __future__ import annotations

import base64
import itertools
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import (
    ac_ids,
    design_md,
    read_state,
    spec_md,
    spec_rel,
    write_state,
)
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli

SPEC = "DEMO"
AC1, AC2 = ac_ids(SPEC, 2)
PR = 7
HEAD_SHA = "a" * 40
OLD_SHA = "b" * 40
AUTHOR = "pr-author"
REVIEWER = "rita-reviewer"
FIXTURE_ENV = "SPECONE_FAKE_GH_DIR"
REPO_PREFIX = "repos/{owner}/{repo}/"

FAKE_GH_SCRIPT = r"""
import json
import os
import re
import sys

folder = os.environ.get("SPECONE_FAKE_GH_DIR", "")
args = sys.argv[1:]
with open(os.path.join(folder, "calls.jsonl"), "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\n")
VALUE_FLAGS = {"-H", "--header", "-X", "--method", "-q", "--jq", "-t", "--template",
               "-f", "--raw-field", "-F", "--field", "--hostname", "-h"}
words = []
skip = False
for arg in args:
    if skip:
        skip = False
        continue
    if arg in VALUE_FLAGS:
        skip = True
        continue
    if arg.startswith("-"):
        continue
    words.append(arg)
if words and words[0] == "api" and len(words) > 1:
    endpoint = re.sub(r"^/?repos/[^/]+/[^/]+/", "repos/{owner}/{repo}/", words[1])
    key = "api " + endpoint
else:
    key = " ".join(words)
with open(os.path.join(folder, "routes.json"), encoding="utf-8") as fh:
    routes = json.load(fh)
answer = routes.get(key)
if answer is None:
    sys.stderr.write("fake gh: unknown call: " + key + "\n")
    sys.exit(1)
sys.stdout.write(answer.get("stdout", ""))
sys.stderr.write(answer.get("stderr", ""))
sys.exit(int(answer.get("exit", 0)))
"""


class FakeGh:
    """A fake `gh` on PATH that answers from fixture JSON (no network).

    Attributes:
        bin_dir: The folder put first on PATH.
        fixtures: The folder with `routes.json` and `calls.jsonl`.
    """

    def __init__(self, tmp: Path) -> None:
        """Writes the fake program and an empty route table.

        Args:
            tmp: A temporary folder owned by the test.
        """
        self.bin_dir = tmp / "fakebin"
        self.fixtures = tmp / "fake-gh-fixtures"
        self.bin_dir.mkdir()
        self.fixtures.mkdir()
        script = self.bin_dir / "fake_gh.py"
        script.write_text(FAKE_GH_SCRIPT, encoding="utf-8", newline="\n")
        if os.name == "nt":
            wrapper = self.bin_dir / "gh.cmd"
            wrapper.write_text(f'@"{sys.executable}" -I "{script}" %*\r\n', encoding="utf-8")
        else:
            wrapper = self.bin_dir / "gh"
            wrapper.write_text(
                f'#!/bin/sh\nexec "{sys.executable}" -I "{script}" "$@"\n',
                encoding="utf-8",
                newline="\n",
            )
            wrapper.chmod(0o755)
        self.routes: dict[str, dict[str, Any]] = {}
        self.save()

    def save(self) -> None:
        """Writes the route table to `routes.json`."""
        (self.fixtures / "routes.json").write_text(
            json.dumps(self.routes, indent=2), encoding="utf-8", newline="\n"
        )

    def route(
        self, key: str, body: Any = None, *, exit_code: int = 0, raw: str | None = None
    ) -> None:
        """Sets the answer to one call.

        Args:
            key: `auth status` or `api <endpoint>` (endpoint with `{owner}/{repo}`).
            body: A JSON value printed on stdout (ignored when `raw` is given).
            exit_code: The exit code of the fake call.
            raw: Exact stdout text, for bad-output cases.
        """
        stdout = raw if raw is not None else ("" if body is None else json.dumps(body))
        self.routes[key] = {"exit": exit_code, "stdout": stdout}
        self.save()

    def drop(self, key: str) -> None:
        """Removes one route, so that call exits 1 as unknown.

        Args:
            key: The route key.
        """
        self.routes.pop(key, None)
        self.save()

    def calls(self) -> list[list[str]]:
        """Returns the argument lists of every call made so far."""
        log = self.fixtures / "calls.jsonl"
        if not log.exists():
            return []
        text = log.read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    def env(self) -> dict[str, str]:
        """Returns the environment changes that put the fake first on PATH."""
        return {
            "PATH": os.pathsep.join([str(self.bin_dir), os.environ.get("PATH", "")]),
            FIXTURE_ENV: str(self.fixtures),
        }


def review(
    review_id: int,
    login: str,
    *,
    state: str = "APPROVED",
    commit: str = HEAD_SHA,
    at: str = "2026-12-09T10:00:00Z",
) -> dict[str, Any]:
    """Builds one pull request review as GitHub's REST API returns it.

    Args:
        review_id: The review ID (also in its URL).
        login: The reviewer's login.
        state: `APPROVED`, `CHANGES_REQUESTED`, `COMMENTED`, ...
        commit: The commit the review was made on.
        at: `submitted_at`.

    Returns:
        The review object.
    """
    return {
        "id": review_id,
        "user": {"login": login, "type": "User"},
        "state": state,
        "commit_id": commit,
        "submitted_at": at,
        "html_url": review_url(review_id),
        "body": "",
    }


def review_url(review_id: int) -> str:
    """Returns the html_url of a review on the fixture pull request.

    Args:
        review_id: The review ID.

    Returns:
        `https://github.com/acme/widgets/pull/<PR>#pullrequestreview-<id>`.
    """
    return f"https://github.com/acme/widgets/pull/{PR}#pullrequestreview-{review_id}"


def permission(login: str, role: str) -> dict[str, Any]:
    """Builds a collaborator permission answer.

    Args:
        login: The user.
        role: `admin`, `maintain`, `write`, `triage` or `read`.

    Returns:
        The permission object (`permission` is the legacy level).
    """
    legacy = {"maintain": "write", "triage": "read"}.get(role, role)
    return {"permission": legacy, "role_name": role, "user": {"login": login}}


def history_to_spec_review() -> list[dict[str, Any]]:
    """Builds a full-lane history that ends in `spec_review`."""
    entries: list[dict[str, Any]] = []
    for frm, to in itertools.pairwise([None, "draft", "spec_review"]):
        entries.append(
            {
                "from": frm,
                "to": to,
                "at": "2026-12-01T09:00:00Z",
                "by": "specone",
                "note": "",
                "rework": False,
                "forced": False,
            }
        )
    return entries


class ImportCase(unittest.TestCase):
    """Base class: a project with `DEMO` in `spec_review` and a fake `gh` that approves it."""

    def setUp(self) -> None:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = make_project(
            tmp / "project",
            {
                spec_rel(SPEC): spec_md(SPEC),
                spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2]),
            },
        )
        write_state(self.root, SPEC, state="spec_review", history=history_to_spec_review())
        self.gh = FakeGh(tmp)
        self.enterContext(mock.patch.dict(os.environ, self.gh.env()))
        self.happy_path()

    def happy_path(self) -> None:
        """Routes every `gh` call for one approving review by a writer on the head."""
        self.gh.route("auth status", raw="")
        self.gh.route(
            f"api {REPO_PREFIX}pulls/{PR}",
            {"number": PR, "state": "open", "head": {"sha": HEAD_SHA}, "user": {"login": AUTHOR}},
        )
        self.set_files([spec_rel(SPEC)])
        self.set_reviews([review(101, REVIEWER)])
        self.set_permission(REVIEWER, "write")
        self.set_permission(AUTHOR, "admin")
        self.set_head_spec(spec_md(SPEC))

    def set_files(self, *pages: list[str]) -> None:
        """Routes the pull request's changed files (APPROVE-PR-AC05), one list per page.

        Args:
            *pages: The file names of each page, as `gh api --paginate` prints them.
        """
        key = f"api {REPO_PREFIX}pulls/{PR}/files"
        bodies = [[{"filename": name, "status": "modified"} for name in page] for page in pages]
        self.gh.route(key, raw="".join(json.dumps(body) for body in bodies))

    def set_reviews(self, reviews: list[dict[str, Any]]) -> None:
        """Routes the reviews list.

        Args:
            reviews: The reviews, oldest first (GitHub's order).
        """
        self.gh.route(f"api {REPO_PREFIX}pulls/{PR}/reviews", reviews)

    def set_permission(self, login: str, role: str) -> None:
        """Routes one collaborator permission.

        Args:
            login: The user.
            role: The role name.
        """
        self.gh.route(f"api {REPO_PREFIX}collaborators/{login}/permission", permission(login, role))

    def set_head_spec(self, text: str, sha: str = HEAD_SHA) -> None:
        """Routes the head commit's `spec.md` content (base64 with line breaks, as GitHub).

        Args:
            text: The spec text at the head.
            sha: The commit it is read at.
        """
        rel = spec_rel(SPEC)
        self.gh.route(
            f"api {REPO_PREFIX}contents/{rel}?ref={sha}",
            {
                "type": "file",
                "encoding": "base64",
                "path": rel,
                "content": base64.encodebytes(text.encode("utf-8")).decode("ascii"),
            },
        )

    def run_import(self) -> tuple[int, dict[str, Any]]:
        """Runs `specone approve DEMO --pr <PR> --root <root> --json` (APPROVE-PR-AC01).

        Returns:
            The exit code and the JSON payload (asserted to be a JSON object).
        """
        code, out, _err = run_cli(
            ["approve", SPEC, "--pr", str(PR), "--root", str(self.root), "--json"]
        )
        try:
            payload = json.loads(out)
        except json.JSONDecodeError:
            self.fail(f"`specone approve --pr` gave no JSON result (exit {code})")
        self.assertIsInstance(payload, dict)
        return code, payload

    def assert_imported(self, login: str, review_id: int) -> dict[str, Any]:
        """Runs the import and checks the approval it records.

        Args:
            login: The expected approver.
            review_id: The review whose URL the history note must name.

        Returns:
            The state file after the run.
        """
        code, payload = self.run_import()
        self.assertEqual(code, 0, f"`specone approve --pr` exited {code}: {payload}")
        # APPROVE-PR-AC01: the output is specone.approve/1.
        self.assertEqual(payload.get("schema"), "specone.approve/1", payload)
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        self.assertTrue(payload["approved"], payload)
        self.assertEqual(payload["state"], "approved", payload)
        data = read_state(self.root, SPEC)
        self.assertEqual(data["state"], "approved")
        self.assertEqual(data["approval"]["by"], login)
        self.assertEqual(payload["approval"], data["approval"])
        last = data["history"][-1]
        self.assertEqual((last["from"], last["to"], last["by"]), ("spec_review", "approved", login))
        self.assertIn(review_url(review_id), last["note"])
        return data


class ImportAC01Test(ImportCase):
    """SPEC-PR-SYNC-AC01: an approving review becomes the approval (design task 1.1)."""

    def test_SPEC_PR_SYNC_AC01_fake_gh_answers_from_fixtures(self) -> None:
        # SPEC-PR-SYNC-AC01: the fake gh itself (not the code under test) maps calls to fixtures.
        import subprocess

        from specone.secrets import find_program

        program = find_program("gh")
        self.assertIsNotNone(program)
        assert program is not None
        self.assertTrue(Path(program).resolve().is_relative_to(self.gh.bin_dir.resolve()))
        known = subprocess.run(
            [program, "api", "--paginate", f"repos/acme/widgets/pulls/{PR}/reviews"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(known.returncode, 0, known.stderr)
        self.assertEqual(json.loads(known.stdout)[0]["user"]["login"], REVIEWER)
        unknown = subprocess.run(
            [program, "api", "repos/acme/widgets/issues"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertNotEqual(unknown.returncode, 0)
        self.assertEqual(len(self.gh.calls()), 2)

    def test_SPEC_PR_SYNC_AC01_approving_review_by_writer_records_approval(self) -> None:
        # SPEC-PR-SYNC-AC01: head spec.md equals the local one; an APPROVED review of the
        # head commit by a writer who is not the author -> approved, by = login, note = URL.
        from specone.approve import ac_hashes, spec_hash
        from specone.spec import parse_spec

        data = self.assert_imported(REVIEWER, 101)
        path = self.root / spec_rel(SPEC)
        spec = parse_spec(path.read_text(encoding="utf-8"), path, self.root)
        self.assertEqual(data["approval"]["hash"], spec_hash(spec))
        self.assertEqual(data["approval"]["ac_hashes"], ac_hashes(spec))
        called = [" ".join(call) for call in self.gh.calls()]
        self.assertTrue(any("/reviews" in call for call in called), called)
        self.assertTrue(any("/collaborators/" in call for call in called), called)
        self.assertTrue(any("/contents/" in call for call in called), called)

    def test_SPEC_PR_SYNC_AC01_same_ac_hash_with_other_text_is_accepted(self) -> None:
        # SPEC-PR-SYNC-AC01: "same ACs (same AC hash)": text outside the ACs may differ.
        head = spec_md(SPEC).replace(
            "## Acceptance criteria", "Extra purpose line.\n\n## Acceptance criteria", 1
        )
        self.assertNotEqual(head, spec_md(SPEC))
        self.set_head_spec(head)
        self.assert_imported(REVIEWER, 101)

    def test_SPEC_PR_SYNC_AC01_latest_approving_review_is_taken(self) -> None:
        # SPEC-PR-SYNC-AC01: two writers approved the head commit; the latest review wins.
        self.set_reviews(
            [
                review(101, REVIEWER, at="2026-12-09T10:00:00Z"),
                review(102, "carol", at="2026-12-09T11:00:00Z"),
            ]
        )
        self.set_permission("carol", "write")
        self.assert_imported("carol", 102)

    def test_SPEC_PR_SYNC_AC01_author_and_reader_and_old_commit_skipped(self) -> None:
        # SPEC-PR-SYNC-AC01: newer approvals by the author, by a read-only user and of an
        # older commit are passed over for the writer's approval of the head commit.
        self.set_reviews(
            [
                review(101, REVIEWER, at="2026-12-09T10:00:00Z"),
                review(102, AUTHOR, at="2026-12-09T11:00:00Z"),
                review(103, "reader", at="2026-12-09T12:00:00Z"),
                review(104, "maria", commit=OLD_SHA, at="2026-12-09T13:00:00Z"),
            ]
        )
        self.set_permission("reader", "read")
        self.set_permission("maria", "admin")
        self.assert_imported(REVIEWER, 101)

    def test_SPEC_PR_SYNC_AC01_non_collaborator_skipped_for_writer(self) -> None:
        # SPEC-PR-SYNC-AC01: a newer approval by a user whose permission lookup fails (not a
        # collaborator: GitHub answers 404) is passed over for the writer's approval.
        self.set_reviews(
            [
                review(101, REVIEWER, at="2026-12-09T10:00:00Z"),
                review(102, "stranger", at="2026-12-09T11:00:00Z"),
            ]
        )
        self.gh.route(f"api {REPO_PREFIX}collaborators/stranger/permission", exit_code=1)
        self.assert_imported(REVIEWER, 101)

    def test_SPEC_PR_SYNC_AC01_maintain_and_admin_roles_count(self) -> None:
        # SPEC-PR-SYNC-AC01: write, maintain or admin access is enough.
        for role in ("maintain", "admin"):
            with self.subTest(role=role):
                write_state(self.root, SPEC, state="spec_review", history=history_to_spec_review())
                self.set_permission(REVIEWER, role)
                self.assert_imported(REVIEWER, 101)


REASON_CODES = (
    "gh_missing",
    "gh_not_logged_in",
    "gh_bad_output",
    "no_approving_review",
    "reviewer_not_allowed",
    "head_differs",
    "pr_not_for_spec",
    "state_changed",
    "not_in_spec_review",
    "validation_errors",
    "open_questions",
)
SKIPPED_REVIEW_CODES = ("gh_bad_output", "no_approving_review", "reviewer_not_allowed")


def path_without_gh() -> str:
    """Returns the process PATH without any folder that holds a `gh` program."""
    from specone.secrets import find_program

    kept = [
        folder
        for folder in os.environ.get("PATH", "").split(os.pathsep)
        if folder and find_program("gh", path=folder) is None
    ]
    return os.pathsep.join(kept)


class RefusalCase(ImportCase):
    """Base class for AC02: every refusal exits 1 with its code in `refusals` (APPROVE-PR-AC02)."""

    def assert_refused(self, *codes: str) -> dict[str, Any]:
        """Runs `approve --pr` and checks it is refused with one of the reason codes.

        APPROVE-PR-AC02: exit 1 and `specone.approve/1` with the code in
        `refusals`, as `specone approve` refuses.

        Args:
            *codes: The reason codes that are acceptable.

        Returns:
            The approve payload.
        """
        state = self.root / spec_rel(SPEC, "state.json")
        before = state.read_bytes()
        code, payload = self.run_import()
        self.assertEqual(state.read_bytes(), before, "state.json changed on a refusal")
        self.assertEqual(payload.get("schema"), "specone.approve/1", payload)
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        self.assertIs(payload.get("approved"), False, payload)
        refusals = payload.get("refusals") or []
        self.assertTrue(refusals, payload)
        reason = refusals[0]["code"]
        self.assertIn(reason, codes, f"refusal code not one of {codes}: {refusals}")
        self.assertIn(reason, REASON_CODES, refusals)
        self.assertEqual(code, 1, f"`specone approve --pr` exited {code}: {payload}")
        return payload

    def reset_state(self) -> None:
        """Puts DEMO back in `spec_review` with no approval (for subtests)."""
        write_state(self.root, SPEC, state="spec_review", history=history_to_spec_review())


class ImportAC02GhTest(RefusalCase):
    """SPEC-PR-SYNC-AC02: `gh` missing or not logged in is refused (design task 1.2)."""

    def test_SPEC_PR_SYNC_AC02_gh_missing_from_path(self) -> None:
        # SPEC-PR-SYNC-AC02: no `gh` on PATH -> exit 1, gh_missing, nothing recorded.
        self.enterContext(mock.patch.dict(os.environ, {"PATH": path_without_gh()}))
        self.assert_refused("gh_missing")
        self.assertEqual(self.gh.calls(), [])

    def test_SPEC_PR_SYNC_AC02_gh_not_logged_in(self) -> None:
        # SPEC-PR-SYNC-AC02: `gh auth status` fails -> gh_not_logged_in.
        self.gh.route("auth status", raw="", exit_code=1)
        self.assert_refused("gh_not_logged_in")


class ImportAC02ReviewTest(RefusalCase):
    """SPEC-PR-SYNC-AC02: no usable approving review of the head commit (design task 1.2)."""

    def test_SPEC_PR_SYNC_AC02_no_reviews_at_all(self) -> None:
        # SPEC-PR-SYNC-AC02: the pull request has no reviews -> no_approving_review.
        self.set_reviews([])
        self.assert_refused("no_approving_review")

    def test_SPEC_PR_SYNC_AC02_approval_only_on_older_commit(self) -> None:
        # SPEC-PR-SYNC-AC02: a writer approved an older commit, not the head -> no_approving_review.
        self.set_reviews([review(101, REVIEWER, commit=OLD_SHA)])
        self.assert_refused("no_approving_review")

    def test_SPEC_PR_SYNC_AC02_only_comments_on_head(self) -> None:
        # SPEC-PR-SYNC-AC02: COMMENTED and CHANGES_REQUESTED reviews are not approvals.
        self.set_reviews(
            [
                review(101, REVIEWER, state="COMMENTED"),
                review(102, "carol", state="CHANGES_REQUESTED", at="2026-12-09T11:00:00Z"),
            ]
        )
        self.set_permission("carol", "write")
        self.assert_refused("no_approving_review")

    def test_SPEC_PR_SYNC_AC02_later_changes_requested_cancels_approval(self) -> None:
        # SPEC-PR-SYNC-AC02: per user the latest non-COMMENTED review counts; the writer's
        # later CHANGES_REQUESTED replaces their approval -> no approval left.
        for later in (
            [review(102, REVIEWER, state="CHANGES_REQUESTED", at="2026-12-09T11:00:00Z")],
            [
                review(102, REVIEWER, state="CHANGES_REQUESTED", at="2026-12-09T11:00:00Z"),
                review(103, REVIEWER, state="COMMENTED", at="2026-12-09T12:00:00Z"),
            ],
        ):
            with self.subTest(later=[r["state"] for r in later]):
                self.reset_state()
                self.set_reviews([review(101, REVIEWER, at="2026-12-09T10:00:00Z"), *later])
                self.assert_refused("no_approving_review")

    def test_SPEC_PR_SYNC_AC02_later_malformed_review_still_cancels_approval(self) -> None:
        # SPEC-PR-SYNC-AC02: the writer's later review counts as their latest even when it is
        # malformed (bad URL), so their older approval does not come back (task 3.1 review F2).
        later = review(102, REVIEWER, state="CHANGES_REQUESTED", at="2026-12-09T11:00:00Z")
        later["html_url"] = "https://github.com/acme/widgets/pull/7"
        self.set_reviews([review(101, REVIEWER), later])
        self.assert_refused("no_approving_review")

    def test_SPEC_PR_SYNC_AC02_move_refused_after_checks_exits_1(self) -> None:
        # SPEC-PR-SYNC-AC02, APPROVE-PR-AC02: when the move to approved is refused after the
        # pre-checks, the command exits 1 with the refusal code in `refusals`.
        from specone.state import Refusal, load_state

        refusal = Refusal(code="state_changed", message="moved meanwhile", forceable=False)

        def refuse(project: Any, *_args: Any, **_kwargs: Any) -> Any:
            state = load_state(project, SPEC)
            return mock.Mock(moved=False, refusals=[refusal], state=state)

        state_file = self.root / spec_rel(SPEC, "state.json")
        before = state_file.read_bytes()
        with mock.patch("specone.approve.apply_move", side_effect=refuse):
            self.assert_refused("state_changed")
        self.assertEqual(state_file.read_bytes(), before)

    def test_SPEC_PR_SYNC_AC02_only_author_approved(self) -> None:
        # SPEC-PR-SYNC-AC02: the pull request's author (an admin) cannot approve their own
        # spec -> reviewer_not_allowed.
        self.set_reviews([review(102, AUTHOR)])
        self.assert_refused("reviewer_not_allowed")

    def test_SPEC_PR_SYNC_AC02_reviewer_without_write_access(self) -> None:
        # SPEC-PR-SYNC-AC02: read, triage or no access is not enough -> reviewer_not_allowed.
        for role in ("read", "triage", "none"):
            with self.subTest(role=role):
                self.reset_state()
                self.set_permission(REVIEWER, role)
                self.assert_refused("reviewer_not_allowed")

    def test_SPEC_PR_SYNC_AC02_non_collaborator_only(self) -> None:
        # SPEC-PR-SYNC-AC02: the only approval is by a user who is not a collaborator (the
        # permission lookup fails) -> a user without write access: reviewer_not_allowed.
        self.gh.route(f"api {REPO_PREFIX}collaborators/{REVIEWER}/permission", exit_code=1)
        self.assert_refused("reviewer_not_allowed")

    def test_SPEC_PR_SYNC_AC02_author_and_reader_only(self) -> None:
        # SPEC-PR-SYNC-AC02: approvals by the author and a read-only user -> reviewer_not_allowed.
        self.set_reviews([review(101, "reader"), review(102, AUTHOR, at="2026-12-09T11:00:00Z")])
        self.set_permission("reader", "read")
        self.assert_refused("reviewer_not_allowed")


class ImportAC02SpecTest(RefusalCase):
    """SPEC-PR-SYNC-AC02: a different AC hash at the head or a spec not in spec_review."""

    def test_SPEC_PR_SYNC_AC02_head_spec_has_other_ac_text(self) -> None:
        # SPEC-PR-SYNC-AC02: the head commit's spec.md changed an AC -> head_differs.
        changed = spec_md(SPEC).replace(f"### {AC1}: Behaviour 1", f"### {AC1}: Changed", 1)
        self.assertNotEqual(changed, spec_md(SPEC))
        for head in (changed, spec_md(SPEC, acs=1), spec_md(SPEC, acs=3)):
            with self.subTest(acs=head.count("### "), changed=head == changed):
                self.reset_state()
                self.set_head_spec(head)
                self.assert_refused("head_differs")

    def test_SPEC_PR_SYNC_AC02_spec_not_in_spec_review(self) -> None:
        # SPEC-PR-SYNC-AC02: draft or already approved -> not_in_spec_review.
        for state in ("draft", "approved"):
            with self.subTest(state=state):
                write_state(self.root, SPEC, state=state, history=history_to_spec_review())
                self.assert_refused("not_in_spec_review")


class ImportAC02BadOutputTest(RefusalCase):
    """SPEC-PR-SYNC-AC02: malformed or hostile `gh` output records nothing (design task 1.2)."""

    def pull(self, **changes: Any) -> None:
        """Routes the pull request answer with some fields changed.

        Args:
            **changes: `sha` and/or `author`.
        """
        self.gh.route(
            f"api {REPO_PREFIX}pulls/{PR}",
            {
                "number": PR,
                "state": "open",
                "head": {"sha": changes.get("sha", HEAD_SHA)},
                "user": {"login": changes.get("author", AUTHOR)},
            },
        )

    def test_SPEC_PR_SYNC_AC02_pull_request_not_json(self) -> None:
        # SPEC-PR-SYNC-AC02: gh prints something that is not JSON -> gh_bad_output.
        for raw in ("<html>not json</html>", "", "[1, 2"):
            with self.subTest(raw=raw):
                self.gh.route(f"api {REPO_PREFIX}pulls/{PR}", raw=raw)
                self.assert_refused("gh_bad_output")

    def test_SPEC_PR_SYNC_AC02_pull_request_call_fails(self) -> None:
        # SPEC-PR-SYNC-AC02: gh exits non-zero for the pull request -> gh_bad_output.
        self.gh.route(f"api {REPO_PREFIX}pulls/{PR}", {"message": "Not Found"}, exit_code=1)
        self.assert_refused("gh_bad_output")

    def test_SPEC_PR_SYNC_AC02_reviews_not_json_or_not_a_list(self) -> None:
        # SPEC-PR-SYNC-AC02: the reviews answer is broken -> gh_bad_output.
        key = f"api {REPO_PREFIX}pulls/{PR}/reviews"
        for raw in ("not json", json.dumps({"reviews": []})):
            with self.subTest(raw=raw):
                self.gh.route(key, raw=raw)
                self.assert_refused("gh_bad_output")

    def test_SPEC_PR_SYNC_AC02_head_sha_not_40_hex(self) -> None:
        # SPEC-PR-SYNC-AC02: the head sha must match ^[0-9a-f]{40}$ -> gh_bad_output.
        for sha in ("abc123", "g" * 40, "A" * 40, HEAD_SHA + "0", f"{'a' * 39};", HEAD_SHA + "\n"):
            with self.subTest(sha=sha):
                self.pull(sha=sha)
                self.set_reviews([review(101, REVIEWER, commit=sha)])
                self.set_head_spec(spec_md(SPEC), sha=sha)
                self.assert_refused("gh_bad_output")

    def test_SPEC_PR_SYNC_AC02_author_login_invalid(self) -> None:
        # SPEC-PR-SYNC-AC02: the author login must match ^[A-Za-z0-9-]{1,39}$ -> gh_bad_output.
        for login in ("bad login", "a" * 40, "", "evil;rm", AUTHOR + "\n"):
            with self.subTest(login=login):
                self.pull(author=login)
                self.assert_refused("gh_bad_output")

    def test_SPEC_PR_SYNC_AC02_review_login_invalid(self) -> None:
        # SPEC-PR-SYNC-AC02: a review whose login has invalid characters is never used
        # (gh_bad_output, or skipped so no approval is left).
        for login in ("bad login", "rita/../admin", "a" * 40):
            with self.subTest(login=login):
                self.reset_state()
                self.set_reviews([review(101, login)])
                self.set_permission(login, "write")
                self.assert_refused(*SKIPPED_REVIEW_CODES)

    def test_SPEC_PR_SYNC_AC02_review_url_wrong_shape(self) -> None:
        # SPEC-PR-SYNC-AC02: html_url must be
        # https://<host>/<o>/<r>/pull/<n>#pullrequestreview-<digits>; else never used.
        bad_urls = (
            f"http://github.com/acme/widgets/pull/{PR}#pullrequestreview-101",
            f"https://github.com/acme/widgets/pull/{PR}",
            f"https://github.com/acme/widgets/issues/{PR}#pullrequestreview-101",
            f"https://github.com/acme/widgets/pull/{PR}#pullrequestreview-abc",
            f"https://github.com/acme/widgets/pull/{PR}#pullrequestreview-101 $(touch x)",
            "javascript:alert(1)",
        )
        for url in bad_urls:
            with self.subTest(url=url):
                self.reset_state()
                bad = review(101, REVIEWER)
                bad["html_url"] = url
                self.set_reviews([bad])
                self.assert_refused(*SKIPPED_REVIEW_CODES)

    def test_SPEC_PR_SYNC_AC02_hostile_logins_never_run(self) -> None:
        # SPEC-PR-SYNC-AC02: gh output is data: a login holding shell syntax is never run
        # (no file appears), never passed on to gh, and nothing is recorded.
        markers = ["pwned-review", "pwned-semi", "pwned-author"]
        hostile = [f"$(touch {markers[0]})", f"x;touch {markers[1]}"]
        self.set_reviews([review(101 + n, login) for n, login in enumerate(hostile)])
        for login in hostile:
            self.set_permission(login, "write")
        self.assert_refused(*SKIPPED_REVIEW_CODES)
        self.pull(author=f"`touch {markers[2]}`")
        self.assert_refused("gh_bad_output")
        for folder in {self.root, Path.cwd(), self.gh.fixtures, self.gh.bin_dir}:
            for marker in markers:
                self.assertFalse((folder / marker).exists(), f"{marker} was created in {folder}")
        called = [" ".join(call) for call in self.gh.calls()]
        self.assertFalse([call for call in called if "touch" in call], called)


if __name__ == "__main__":
    unittest.main()
