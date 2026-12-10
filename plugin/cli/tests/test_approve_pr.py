"""Tests for `specone approve <ID> --pr <n>`, the one approve command (spec: APPROVE-PR).

The pull request is read through the fake `gh` of `tests.test_spec_pr_sync`
(no network). The guard tests feed Claude Code hook payloads to
`specone guard`, as `tests.test_human_only` does.
"""

from __future__ import annotations

import json
import re
import time

from tests.flow_support import read_state, spec_rel
from tests.schema_check import check, load_schema
from tests.support import run_cli
from tests.test_finding_same_as import SameAsCase
from tests.test_findings import finding
from tests.test_human_only import (
    AGENTS_TEMPLATES,
    MAX_RATIO,
    MAX_SECONDS,
    PORTABLE,
    REPO,
    SKILLS,
    bash,
    denied,
    short_command_seconds,
    silent,
)
from tests.test_spec_pr_sync import (
    PR,
    REVIEWER,
    SPEC,
    ImportCase,
    RefusalCase,
    review,
    review_url,
)

DOCS = REPO / "docs"


class ApproveAC01Test(ImportCase):
    """APPROVE-PR-AC01: approve takes a pull request."""

    def test_APPROVE_PR_AC01_pr_records_reviewer_as_approver(self) -> None:
        # APPROVE-PR-AC01: specone.approve/1, by = the reviewer's login, note names the review.
        self.assert_imported(REVIEWER, 101)

    def test_APPROVE_PR_AC01_pr_with_by_is_usage_error(self) -> None:
        # APPROVE-PR-AC01: `--pr` with `--by` is a usage error (exit 2); gh is never called.
        state = self.root / spec_rel(SPEC, "state.json")
        before = state.read_bytes()
        argv = ["approve", SPEC, "--pr", str(PR), "--by", "me", "--root", str(self.root)]
        code, out, _err = run_cli([*argv, "--json"])
        self.assertEqual(code, 2, out)
        self.assertEqual(json.loads(out).get("schema"), "specone.error/1", out)
        self.assertEqual(state.read_bytes(), before)
        self.assertEqual(self.gh.calls(), [])

    def test_APPROVE_PR_AC01_note_kept_with_review_url(self) -> None:
        # APPROVE-PR-AC01 (review F1): an owner's --note is kept, and the note still names
        # the review URL.
        argv = ["approve", SPEC, "--pr", str(PR), "--note", "team ok", "--root", str(self.root)]
        code, out, _err = run_cli([*argv, "--json"])
        self.assertEqual(code, 0, out)
        last = read_state(self.root, SPEC)["history"][-1]
        self.assertIn("team ok", last["note"])
        self.assertIn(review_url(101), last["note"])

    def test_APPROVE_PR_AC01_pr_must_be_a_positive_number(self) -> None:
        # APPROVE-PR-AC01: a pull request number that is not a positive number is a usage error.
        for value in ("0", "-3", "x", "7;id"):
            with self.subTest(value=value):
                argv = ["approve", SPEC, "--pr", value, "--root", str(self.root), "--json"]
                code, _out, _err = run_cli(argv)
                self.assertEqual(code, 2)
        self.assertEqual(self.gh.calls(), [])


class ApproveAC02Test(RefusalCase):
    """APPROVE-PR-AC02: refusals look like approve's."""

    def test_APPROVE_PR_AC02_refusal_exits_1_with_code_in_refusals(self) -> None:
        # APPROVE-PR-AC02: exit 1, specone.approve/1 with the code in `refusals`, nothing written.
        self.set_reviews([])
        payload = self.assert_refused("no_approving_review")
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        self.assertIsNone(payload["approval"], payload)
        self.assertEqual(payload["state"], "spec_review", payload)
        self.assertIs(payload["refusals"][0]["forceable"], False, payload)

    def test_APPROVE_PR_AC02_gh_refusals_exit_1(self) -> None:
        # APPROVE-PR-AC02: a gh failure is a refusal too (exit 1), not an error exit 2.
        self.gh.route("auth status", raw="", exit_code=1)
        self.assert_refused("gh_not_logged_in")


class ApproveAC03Test(ImportCase):
    """APPROVE-PR-AC03: one command only."""

    def test_APPROVE_PR_AC03_approval_command_is_gone(self) -> None:
        # APPROVE-PR-AC03: `specone approval` is an unknown command (usage error) and not in help.
        argv = ["approval", "import", SPEC, "--pr", str(PR), "--root", str(self.root), "--json"]
        code, _out, _err = run_cli(argv)
        self.assertEqual(code, 2)
        self.assertEqual(self.gh.calls(), [])
        _code, out, err = run_cli(["--help"])
        self.assertNotRegex(out + err, r"\bapproval\b")

    def test_APPROVE_PR_AC03_schema_and_docs_drop_it(self) -> None:
        # APPROVE-PR-AC03: no approval-1 schema; no doc, skill or AGENTS template names it.
        self.assertFalse((DOCS / "schemas" / "approval-1.schema.json").exists())
        files = [DOCS / "cli-json.md", DOCS / "troubleshooting.md", *AGENTS_TEMPLATES]
        files += sorted(SKILLS.rglob("*.md")) + sorted(PORTABLE.rglob("*.md"))
        old = re.compile(r"specone approval\b|approval import|approval-1|specone\.approval/1")
        for path in files:
            with self.subTest(path=str(path.relative_to(REPO))):
                self.assertIsNone(old.search(path.read_text(encoding="utf-8")))
        approve_row = (DOCS / "cli-json.md").read_text(encoding="utf-8")
        self.assertIn("--pr", approve_row)
        self.assertIn("pr_not_for_spec", approve_row)

    def test_APPROVE_PR_AC03_docs_name_approve_pr(self) -> None:
        # APPROVE-PR-AC03: the AGENTS templates and the spec skill name `approve ... --pr`.
        for path in (*AGENTS_TEMPLATES, SKILLS / "spec" / "review-and-approval.md"):
            with self.subTest(path=str(path.relative_to(REPO))):
                text = " ".join(path.read_text(encoding="utf-8").split())
                self.assertRegex(text, r"specone approve <(?:ID|id)> --pr <")

    def test_APPROVE_PR_AC03_guard_blocks_approve_pr(self) -> None:
        # APPROVE-PR-AC03: the HUMAN-ONLY guard blocks `approve --pr` as it blocks `approve`.
        commands = [
            "specone approve X --pr 1",
            "specone approve X --pr 1 --json",
            "/home/u/.claude/plugins/specone/0.18.0/cli/bin/specone approve X --pr 1",
            ".specone/bin/specone --root . approve X --pr 1",
            "python3 -m specone approve X --pr 1",
            "cd x && specone approve X --pr 1",
            "(specone approve X --pr 1)",
            'specone approve "X --pr 1',
        ]
        for command in commands:
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, command)
                self.assertIn("`approve`", reason)
                self.assertIn(f"! {command}", reason)


class ApproveAC04Test(SameAsCase):
    """APPROVE-PR-AC04: bad_same_as exits 1."""

    def test_APPROVE_PR_AC04_bad_same_as_exits_1(self) -> None:
        # APPROVE-PR-AC04: exit 1, specone.error/1, message starting `bad_same_as:`.
        self.ok_add("security", [finding()])
        before = self.sarif.read_bytes()
        code, payload = self.add("security", [finding(), finding(slug="x", same_as="F99")])
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload.get("schema"), "specone.error/1", payload)
        self.assertEqual(check(payload, load_schema("error-1")), [], payload)
        self.assertTrue(payload["error"].startswith("bad_same_as:"), payload)
        self.assertEqual(self.sarif.read_bytes(), before)


class ApproveAC05Test(RefusalCase):
    """APPROVE-PR-AC05: the pull request must change the spec's folder."""

    def test_APPROVE_PR_AC05_pr_without_spec_folder_refused(self) -> None:
        # APPROVE-PR-AC05: same spec.md at the head, but the PR changes no file in the folder.
        folder = spec_rel(SPEC).rsplit("/", 1)[0]
        for files in (
            ["src/app.py", "README.md"],
            [f"{folder}-2/spec.md"],  # a sibling folder whose name starts the same
            [folder],  # the folder name alone is not a file in it
            [],
        ):
            with self.subTest(files=files):
                self.reset_state()
                self.set_files(files)
                self.assert_refused("pr_not_for_spec")

    def test_APPROVE_PR_AC05_any_file_in_folder_counts(self) -> None:
        # APPROVE-PR-AC05: a file in the spec's folder on a later page counts.
        self.set_files(["src/app.py"], [spec_rel(SPEC, "design.md")])
        self.assert_imported(REVIEWER, 101)
        calls = [" ".join(call) for call in self.gh.calls()]
        files_calls = [call for call in calls if call.endswith(f"pulls/{PR}/files")]
        self.assertTrue(files_calls, calls)
        self.assertTrue(all("--paginate" in call for call in files_calls), files_calls)

    def test_APPROVE_PR_AC05_renamed_from_folder_counts(self) -> None:
        # APPROVE-PR-AC05: a file renamed out of the spec's folder changed the folder.
        body = [{"filename": "old/x.md", "previous_filename": spec_rel(SPEC, "x.md")}]
        self.gh.route(f"api repos/{{owner}}/{{repo}}/pulls/{PR}/files", body)
        self.assert_imported(REVIEWER, 101)

    def test_APPROVE_PR_AC05_bad_files_output_refused(self) -> None:
        # APPROVE-PR-AC05: the files list is untrusted data; a broken answer records nothing.
        key = f"api repos/{{owner}}/{{repo}}/pulls/{PR}/files"
        for raw in ("not json", json.dumps({"files": []}), json.dumps([{"filename": 3}])):
            with self.subTest(raw=raw):
                self.reset_state()
                self.gh.route(key, raw=raw)
                self.assert_refused("gh_bad_output", "pr_not_for_spec")
        self.reset_state()
        self.gh.route(key, exit_code=1)
        self.assert_refused("gh_bad_output")

    def test_APPROVE_PR_AC05_spec_folder_checked_before_reviews(self) -> None:
        # APPROVE-PR-AC05: an unrelated PR is refused even with a valid approving review.
        self.set_files(["src/app.py"])
        self.set_reviews([review(101, REVIEWER)])
        self.assert_refused("pr_not_for_spec")


GH_APPROVES = [
    "gh pr review 7 --approve",
    "gh pr review --approve",
    "gh pr review 7 --approve -b 'looks good'",
    "gh pr review 7 -a",
    "gh pr review -a 7",
    "gh pr review 7 -ab 'ok'",
    "gh pr review 7 --approve=true",
    "gh pr review -R acme/widgets 7 --approve",
    "/usr/local/bin/gh pr review 7 --approve",
    "GH_TOKEN=x gh pr review 7 -a",
    "cd x && gh pr review 7 --approve",
    "true; gh pr review 7 -a",
    "(gh pr review 7 --approve)",
    "echo $(gh pr review 7 --approve)",
    "gh pr review 7 --approve -b 'broken",
    "gh alias set ok 'pr review --approve'",
    "gh api repos/acme/widgets/pulls/7/reviews -f event=APPROVE",
    "gh api -X POST repos/acme/widgets/pulls/7/reviews -F event=APPROVE -f body=ok",
    "gh api repos/{owner}/{repo}/pulls/7/reviews --field 'event=APPROVE'",
    'gh api repos/{owner}/{repo}/pulls/7/reviews --raw-field "event"="APPROVE"',
    "gh api repos/acme/widgets/pulls/7/reviews/9/events -f event=APPROVE",
    "gh api repos/acme/widgets/pulls/7/reviews -f event=approve",
    "gh api --method POST repos/acme/widgets/pulls/7/reviews --input - <<'EOF'\n"
    '{"event": "APPROVE", "body": "ok"}\nEOF',
    'echo \'{"event":"APPROVE"}\' | gh api repos/acme/widgets/pulls/7/reviews --input -',
    "gh api graphql -f query='mutation { addPullRequestReview(input: "
    '{pullRequestId: "X", event: APPROVE}) { clientMutationId } }\'',
    # Review F7: the event from a GraphQL variable, a file or a JSON escape.
    "gh api graphql -f query='mutation($e: PullRequestReviewEvent!) { addPullRequestReview("
    'input: {pullRequestId: "X", event: $e}) { clientMutationId } }\' -F e=APPROVE',
    "gh api repos/acme/widgets/pulls/7/reviews -F event=@event.txt",
    "gh api -X POST repos/acme/widgets/pulls/7/reviews --input body.json",
    "gh api repos/acme/widgets/pulls/7/reviews --input - <<'EOF'\n"
    '{"\\u0065vent": "APPROVE"}\nEOF',
    # Review F8: gh under another spelling or found by a substitution.
    "gh.exe pr review 7 --approve",
    "GH pr review 7 -a",
    "$(command -v gh) pr review 7 --approve",
    "`which gh` pr review 7 -a",
    "gh api graphql -f query='mutation { submitPullRequestReview(input: "
    '{pullRequestReviewId: "X", event:APPROVE}) { clientMutationId } }\'',
]

GH_ALLOWED = [
    "gh pr review 7 --comment -b 'please approve this'",
    "gh pr review 7 -c -b 'approve later'",
    "gh pr review 7 --request-changes -b 'no'",
    "gh pr review 7 -r -b 'a'",
    "gh pr review 7 -b a -c",
    "gh pr view 7 --json reviews",
    "gh pr list --search 'review:approved'",
    "gh api --paginate repos/acme/widgets/pulls/7/reviews",
    "gh api repos/acme/widgets/pulls/7/reviews --jq '.[] | select(.state==\"APPROVED\")'",
    "gh api repos/acme/widgets/pulls/7/reviews -f event=COMMENT -f body='approve?'",
    "gh api repos/acme/widgets/pulls/7/reviews -f event=REQUEST_CHANGES -f body=x",
    "gh pr merge 7 --squash",
    "git log --grep approve",
]


class GhApproveAC06Test(ImportCase):
    """APPROVE-PR-AC06: agents cannot approve a pull request on GitHub."""

    def test_APPROVE_PR_AC06_gh_approvals_refused(self) -> None:
        # APPROVE-PR-AC06: `gh pr review --approve`/`-a` and `gh api` with event APPROVE.
        for command in GH_APPROVES:
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, command)
                self.assertIn("owner", reason)
                self.assertIn("human-only", reason)

    def test_APPROVE_PR_AC06_comment_and_request_changes_allowed(self) -> None:
        # APPROVE-PR-AC06: other `gh pr review` uses and reads are not blocked.
        for command in GH_ALLOWED:
            with self.subTest(command=command):
                self.assertTrue(silent(bash(command)), command)

    def test_APPROVE_PR_AC06_many_gh_words_checked_fast(self) -> None:
        # APPROVE-PR-AC06 (review F6, CWE-407): many `gh` words are decided well inside
        # the hook timeout, and an approval after them is still refused.
        short = short_command_seconds()
        command = "echo " + "gh " * 20000 + "; gh pr review 7 --approve"
        self.assertLess(len(command), 64_000)
        started = time.perf_counter()
        refused = denied(bash(command))[0]
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, MAX_SECONDS)
        self.assertLessEqual(elapsed, MAX_RATIO * short, f"short command: {short:.3f} s")
        self.assertTrue(refused)

    def test_APPROVE_PR_AC06_long_comment_review_allowed(self) -> None:
        # APPROVE-PR-AC06 (review F3): a comment review too long to parse is not refused.
        command = "gh pr review 7 --comment -b '" + "x" * 65_000 + "'"
        self.assertTrue(silent(bash(command)))

    def test_APPROVE_PR_AC06_guard_function_names_it(self) -> None:
        # APPROVE-PR-AC06: guard.human_only names the gh approval.
        from specone import guard

        for command in ("gh pr review 7 --approve", "gh api x/reviews -f event=APPROVE"):
            with self.subTest(command=command):
                found = guard.human_only(command)
                self.assertIsNotNone(found)
                self.assertIn("gh", str(found))
