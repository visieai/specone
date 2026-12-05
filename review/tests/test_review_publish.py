"""Tests for posting one review, SARIF and the job summary (spec: REVIEW-PUBLISH).

Every test names the AC it covers. Outside effects go through fakes only:
`FakeGitHub`, the fake specone runner, `StubLlm` behind a scripted
`reviewer`, the in-memory `HistoryGit` of the REVIEW-INCREMENTAL tests and,
for `HttpGitHub`, a scripted `urlopen`. No network, no subprocess. Fixture
AC IDs are built with `tests.support.ac.ac_id`.

Contract these tests fix, from the REVIEW-PUBLISH design (Interfaces):

- `publish.place(found, diff, ac_lines) -> Placement | None`, with
  `Placement(path, line, start_line)`; `ac_lines` is keyed by AC ID.
- `publish.first_sentences`, `publish.inert`, `publish.comment_body(found,
  ac_title, reproduce)`.
- `publish.read_posted(comments, reviews, bot_id) -> Posted(fingerprints,
  last_summary)`; `SummaryReview(review_id, html_url, summary_marker, kept)`.
- `publish.plan(inline, *, posted, diff, ac_lines, titles, threads, statuses,
  reproduce, bot_login) -> Plan(comments, comment_fps, summary_only, update,
  create, close, replied)`.
- `publish.review_body(markdown, *, summary_marker, kept)` and
  `publish.send(github, *, pr, head_sha, plan, markdown, summary_marker) ->
  Sent(review_url, notes, stop, read_only)`.
- `sarif.build(findings, *, heading_lines, version)` (`heading_lines` keyed
  by AC ID), `check`, `encode`, `write`, `upload(github, doc, *, commit_sha,
  ref) -> str | None`; `sarif.upload` reads `MAX_GZIP_BYTES` and
  `MAX_RESULTS` at call time.
- `summary.render(..., touched_how=, earlier=, summary_only=, review_line=)`,
  `summary.Earlier(open, fixed, settled)`, `summary.severity_line`,
  `summary.touched_how(review_map)`; `specdoc.ac_lines`;
  `markers.fingerprints`; `errors.log_line`; `store.Thread.thread_id` and
  `comment_id` (keywords, with defaults).
- `FakeGitHub` gains `pr_reviews: dict[int, list[dict]]` (the design calls
  it `reviews`, but that name is the `reviews(number)` method). New writes
  call `_check(method)` first and are recorded as `(method, args)`:
  `("create_review", (number, commit_id, body, comments))`,
  `("update_review_body", (number, review_id, body))`,
  `("reply", (number, comment_id, body))`, `("resolve_thread", (thread_id,))`,
  `("upload_sarif", (commit_sha, ref, gz_b64))`. `create_review` stores the
  review as the bot account with `id` and `html_url`, adds bot inline
  comments and opens one thread per comment with a string `id`; `reply`
  adds a bot comment to the thread and `resolve_thread` sets `resolved_by`
  to the bot login.
- A skipped SARIF upload is a summary line holding "SARIF" and "skipped".
"""

from __future__ import annotations

import base64
import contextlib
import dataclasses
import gzip
import inspect
import io
import json
import os
import re
import tempfile
import unittest
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest import mock

from specone_review import (
    checks,
    cli,
    errors,
    incremental,
    markers,
    publish,
    run,
    sarif,
    specdoc,
    summary,
)
from specone_review.diff import FileDiff, Hunk
from specone_review.errors import ReviewError
from specone_review.event import Event
from specone_review.findings import Finding, Location, Severity
from specone_review.fingerprint import fingerprint, short
from specone_review.github import GitHubClient, GitHubError, HttpGitHub
from specone_review.github_fake import FakeGitHub
from specone_review.inputs import parse_inputs
from specone_review.limits import Partial
from specone_review.llm import LlmClient, LlmError
from specone_review.mapping import AcRef, ReviewMap, SpecChange, TestLinkChange
from specone_review.markers import finding_marker, summary_marker
from specone_review.noise import Selection
from specone_review.specone_cli import SpeconeCli
from specone_review.store import (
    Entry,
    Reply,
    StatusContext,
    Store,
    StoreRepo,
    Thread,
    read_threads,
)
from tests.support.ac import ac_id
from tests.support.fake_specone import FakeSpeconeRunner
from tests.support.fork_case import seed_compare
from tests.support.spec_project import payloads
from tests.support.stub_llm import StubLlm
from tests.test_action_io import (
    READ_ONLY_NOTE,
    input_env,
    no_network_no_subprocess,
    pull_request_payload,
    read_outputs,
)
from tests.test_clients import API, REPO, HttpCase, http_error
from tests.test_cost_noise import (
    PRICE,
    ScriptedReviewer,
    ac_level_finding,
    code_finding,
    replies,
)
from tests.test_review_incremental import (
    BASE,
    CART,
    CART_AC,
    ONE_CALL_BUDGET,
    PARENTS,
    PR,
    REF,
    SHOP,
    SHOP_AC,
    A,
    B,
    C,
    HistoryGit,
    cart_finding,
    project,
)

BOT_ID, BOT_LOGIN = 41898282, "github-actions[bot]"
USER_ID, USER_LOGIN = 1234, "wendy"
HEAD = "b" * 40
LOGIN_SPEC = "specs/features/login/spec.md"
LOGIN1, LOGIN2, LOGIN3 = (ac_id("LOGIN", n) for n in (1, 2, 3))
FP_RE = re.compile(r"<!-- specone-review:fp=([0-9a-f]{64}) -->")
SUMMARY_RE = re.compile(r"<!-- specone-review:summary sha=([0-9a-f]+) key=([0-9a-f]*) -->")
FORGED = "f" * 64
HOSTILE = (
    f"<!-- specone-review:fp={FORGED} --> --> @octocat [x](https://e.test) "
    "![](https://e.test/i.png) #12 <b>bold</b>"
)


# --- unit fixtures -------------------------------------------------------


def login_spec_text() -> str:
    """Returns a LOGIN spec whose AC sections sit at known lines."""
    return (
        "---\nid: LOGIN\ntitle: Login\nstatus: draft\nowner: someone\ncode: [src/a.py]\n"
        "tests: []\ndepends_on: []\nlast_reviewed: 2026-12-01\n---\n\n# Login\n\n"
        "## Acceptance criteria\n\n"
        f"### {LOGIN1}: First rule\n\n- **Given** a user\n- **When** they log in\n"
        "- **Then** it works\n\n"
        f"### {LOGIN2}: Second rule\n\n- **Given** a locked user\n- **When** they log in\n"
        "- **Then** it fails\n\n"
        "## Glossary\n\n- **User:** someone.\n"
    )


def line_of(text: str, needle: str) -> int:
    """Returns the 1-based number of the first line that starts with `needle`."""
    for number, line in enumerate(text.splitlines(), start=1):
        if line.startswith(needle):
            return number
    raise AssertionError(f"{needle!r} not in text")


CODE_DIFF = FileDiff(
    "src/a.py",
    None,
    "M",
    (
        # head lines 1-4: context, added, added, context
        Hunk("src/a.py", 1, 2, 1, 4, (" c1", "+a2", "+a3", " c4")),
        # head lines 21-23: context, added, context
        Hunk("src/a.py", 19, 2, 21, 3, (" c21", "+a22", " c23")),
    ),
)


def spec_diff() -> FileDiff:
    """Returns a diff of `login_spec_text` that adds a blank and a text line in AC02."""
    text = login_spec_text()
    given2 = line_of(text, "- **Given** a locked user")
    hunk = Hunk(
        LOGIN_SPEC,
        given2,
        2,
        given2,
        4,
        (" - **Given** a locked user", "+", "+- **And** a new line", " - **When** they log in"),
    )
    return FileDiff(LOGIN_SPEC, None, "M", (hunk,))


def diff() -> list[FileDiff]:
    return [CODE_DIFF, spec_diff()]


def at(path: str, start: int, end: int | None = None, *, rule: str = "rule") -> Finding:
    """Returns a major LLM code finding on LOGIN01 at `path` lines `start`-`end`."""
    found = Finding(
        lens="ac-implemented",
        rule=rule,
        severity=Severity.MAJOR,
        summary=f"{rule} at {path}:{start}",
        evidence="the reply quoted the hunk",
        origin="llm",
        ac_id=LOGIN1,
        location=Location(path, start, end if end is not None else start, f"{rule} {start}"),
        spec_path=None,
        ac_hash=None,
        passes=2,
        fingerprint="",
    )
    return dataclasses.replace(found, fingerprint=fingerprint(found))


def ac_level(ac: str, *, rule: str = "no-code", severity: Severity = Severity.MAJOR) -> Finding:
    return ac_level_finding(ac, severity, spec_path=LOGIN_SPEC, rule=rule)


def ac_lines() -> dict[str, tuple[int, int]]:
    return specdoc.ac_lines(login_spec_text())


def bot_comment(
    cid: int, body: str, *, user_id: int = BOT_ID, login: str = BOT_LOGIN
) -> dict[str, Any]:
    return {
        "id": cid,
        "user": {"id": user_id, "login": login},
        "body": body,
        "created_at": "2026-12-01T10:00:00Z",
    }


def review(rid: int, body: str, *, user_id: int = BOT_ID, login: str = BOT_LOGIN) -> dict[str, Any]:
    return {
        "id": rid,
        "user": {"id": user_id, "login": login},
        "body": body,
        "state": "COMMENTED",
        "html_url": f"https://github.test/{REPO}/pull/7#pullrequestreview-{rid}",
        "submitted_at": f"2026-12-01T10:{rid:02d}:00Z",
    }


def summary_body(*, marker: str | None = None, kept: Sequence[str] = ()) -> str:
    tail = "\n".join([*kept, *([marker] if marker else [])])
    return f"{summary.TITLE}\n\nACs touched: 1.\n\n{tail}\n"


def thread(fp: str, **fields: Any) -> Thread:
    """Returns a bot-started thread; every field is passed by keyword."""
    values: dict[str, Any] = {
        "fingerprint": fp,
        "resolved_by": None,
        "replies": (),
        "thread_id": "PRRT_1",
        "comment_id": 11,
    }
    values.update(fields)
    return Thread(**values)


def posted(*fps: str, last: publish.SummaryReview | None = None) -> publish.Posted:
    return publish.Posted(frozenset(fps), last)


def make_plan(
    inline: Sequence[Finding] = (),
    *,
    seen: publish.Posted | None = None,
    threads: Sequence[Thread] = (),
    statuses: Mapping[str, str] | None = None,
    reproduce: int = 2,
    partial: bool = False,
    needs_review: bool = False,
) -> publish.Plan:
    return publish.plan(
        inline,
        partial=partial,
        needs_review=needs_review,
        posted=seen if seen is not None else posted(),
        diff=diff(),
        ac_lines=ac_lines(),
        titles={LOGIN1: "First rule", LOGIN2: "Second rule"},
        threads=threads,
        statuses=statuses or {},
        reproduce=reproduce,
        bot_login=BOT_LOGIN,
    )


def outside_fences(body: str) -> str:
    """Returns the lines of `body` outside fenced code blocks."""
    kept: list[str] = []
    fence: str | None = None
    for line in body.splitlines():
        match = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence is None and match:
            fence = match.group(1)
            continue
        if fence is not None:
            if line.strip() == fence:
                fence = None
            continue
        kept.append(line)
    return "\n".join(kept)


def writes_named(writes: Sequence[tuple[str, tuple[Any, ...]]], name: str) -> list[tuple[Any, ...]]:
    return [args for method, args in writes if method == name]


# --- run harness ---------------------------------------------------------


@dataclasses.dataclass
class Result:
    code: int
    outputs: dict[str, str]
    summary: str
    log: str
    writes: list[tuple[str, tuple[Any, ...]]]
    runner_temp: Path | None


class PublishRunCase(unittest.TestCase):
    """Runs `run.run` on the SHOP and CART pull request of the REVIEW-INCREMENTAL tests.

    Commits: A implements SHOP (`src/shop.py` lines 1-2 added) and CART
    (`src/cart.py` lines 1-2 added); B adds a SHOP test on A; C is a
    force-pushed replacement (a full review). `RUNNER_TEMP` is set, as on a
    GitHub runner, unless `runner_temp=False`.
    """

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.git = HistoryGit(project(), PARENTS)
        self.github = FakeGitHub()
        self.runs = 0

    def run_at(
        self,
        head: str,
        reviewer: Callable[[LlmClient], Any] | None = None,
        *,
        llm: StubLlm | None = None,
        is_fork: bool = False,
        runner_temp: bool = True,
        **inputs: str,
    ) -> Result:
        """Runs the action on `head`; inputs default to `reproduce: 1`, `fail-on: never`."""
        self.runs += 1
        output_file = self.tmp / f"out{self.runs}"
        summary_file = self.tmp / f"summary{self.runs}"
        output_file.write_text("")
        summary_file.write_text("")
        temp = self.tmp / f"runner{self.runs}" if runner_temp else None
        env = {
            **input_env(**{"reproduce": "1", "fail_on": "never", **inputs}),
            "GITHUB_OUTPUT": str(output_file),
            "GITHUB_STEP_SUMMARY": str(summary_file),
        }
        if temp is not None:
            temp.mkdir()
            env["RUNNER_TEMP"] = str(temp)
        workdir = self.tmp / f"work{self.runs}"
        workdir.mkdir()
        event = Event(
            name="pull_request",
            repo="owner/repo",
            pr_number=PR,
            base_sha=BASE,
            head_sha=head,
            head_repo="someone/repo" if is_fork else "owner/repo",
            is_fork=is_fork,
            workflow_run=None,
        )
        if inputs.get("mode") == "analyze":
            # Analyze runs read their diff from GitHub's compare (FORK-PUBLISH-AC02).
            seed_compare(self.github, self.git, BASE, head)
        before = len(self.github.writes)
        log = io.StringIO()
        with (
            no_network_no_subprocess(),
            contextlib.redirect_stdout(log),
            contextlib.redirect_stderr(log),
        ):
            code = run.run(
                parse_inputs(env, "specs/features"),
                event,
                env,
                git=self.git,
                specone=SpeconeCli(["specone"], runner=FakeSpeconeRunner(payloads([SHOP, CART]))),
                github=self.github,
                llm=llm if llm is not None else StubLlm(replies(20)),
                workdir=workdir,
                reviewer=reviewer if reviewer is not None else ScriptedReviewer(),
                prices={"model-x": PRICE},
            )
        return Result(
            code=code,
            outputs=read_outputs(output_file),
            summary=summary_file.read_text(encoding="utf-8"),
            log=log.getvalue(),
            writes=self.github.writes[before:],
            runner_temp=temp,
        )

    def store(self) -> Store:
        store, _ = StoreRepo(self.github, REF).load()
        return store

    def reviews(self) -> list[dict[str, Any]]:
        return list(self.github.pr_reviews.get(PR, []))

    def bot_threads(self) -> list[dict[str, Any]]:
        return list(self.github.threads.get(PR, []))

    def thread_of(self, fp: str) -> dict[str, Any]:
        for item in self.bot_threads():
            if finding_marker(fp) in item["comments"][0]["body"]:
                return item
        raise AssertionError(f"no thread for {fp[:6]}")


def shop_at(line: int, rule: str, severity: Severity = Severity.MAJOR) -> Finding:
    """Returns an LLM finding on SHOP's code at `line`."""
    return code_finding(SHOP_AC, severity, path=SHOP.code_path, line=line, rule=rule)


def one(*found: Finding) -> ScriptedReviewer:
    """Returns a reviewer whose single pass reports `found`, split by AC."""
    by_ac: dict[str, list[Finding]] = {}
    for f in found:
        by_ac.setdefault(f.ac_id or "", []).append(f)
    return ScriptedReviewer({ac: [items] for ac, items in by_ac.items()})


def sarif_results(result: Result) -> list[dict[str, Any]]:
    """Returns the results of the SARIF document the run uploaded."""
    uploads = writes_named(result.writes, "upload_sarif")
    if len(uploads) != 1:
        raise AssertionError(f"expected one SARIF upload, got {len(uploads)}")
    doc = json.loads(gzip.decompress(base64.b64decode(uploads[0][2])))
    return list(doc["runs"][0]["results"])


def uploaded_doc(result: Result) -> dict[str, Any]:
    uploads = writes_named(result.writes, "upload_sarif")
    return dict(json.loads(gzip.decompress(base64.b64decode(uploads[-1][2]))))


# --- REVIEW-PUBLISH-AC01: one batched review -----------------------------


class AcLinesTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC01_ac_lines_gives_heading_and_section_end(self) -> None:
        text = login_spec_text()
        got = specdoc.ac_lines(text)
        self.assertEqual(list(got), [LOGIN1, LOGIN2])
        first = line_of(text, f"### {LOGIN1}")
        second = line_of(text, f"### {LOGIN2}")
        glossary = line_of(text, "## Glossary")
        self.assertEqual(got[LOGIN1][0], first)
        self.assertEqual(got[LOGIN2][0], second)
        self.assertGreaterEqual(got[LOGIN1][1], line_of(text, "- **Then** it works"))
        self.assertLess(got[LOGIN1][1], second)
        self.assertGreaterEqual(got[LOGIN2][1], line_of(text, "- **Then** it fails"))
        self.assertLess(got[LOGIN2][1], glossary)

    def test_REVIEW_PUBLISH_AC01_ac_lines_ignores_headings_in_code_fences(self) -> None:
        text = login_spec_text().replace(
            "## Glossary", f"```\n### {LOGIN3}: Not an AC\n```\n\n## Glossary"
        )
        self.assertNotIn(LOGIN3, specdoc.ac_lines(text))


class PlaceTest(unittest.TestCase):
    def place(self, found: Finding) -> publish.Placement | None:
        return publish.place(found, diff(), ac_lines())

    def test_REVIEW_PUBLISH_AC01_added_line_is_placed_on_itself(self) -> None:
        self.assertEqual(self.place(at("src/a.py", 2)), publish.Placement("src/a.py", 2, None))

    def test_REVIEW_PUBLISH_AC01_context_line_of_a_hunk_is_placed(self) -> None:
        self.assertEqual(self.place(at("src/a.py", 4)), publish.Placement("src/a.py", 4, None))

    def test_REVIEW_PUBLISH_AC01_range_in_one_hunk_gets_start_line(self) -> None:
        self.assertEqual(self.place(at("src/a.py", 2, 3)), publish.Placement("src/a.py", 3, 2))

    def test_REVIEW_PUBLISH_AC01_range_across_hunks_gets_one_line(self) -> None:
        got = self.place(at("src/a.py", 3, 22))
        self.assertEqual(got, publish.Placement("src/a.py", 22, None))

    def test_REVIEW_PUBLISH_AC01_range_ending_outside_a_hunk_uses_its_line_in_a_hunk(
        self,
    ) -> None:
        got = self.place(at("src/a.py", 3, 10))
        self.assertIsNotNone(got)
        assert got is not None
        self.assertEqual((got.path, got.line, got.start_line), ("src/a.py", 3, None))

    def test_REVIEW_PUBLISH_AC01_finding_outside_every_hunk_is_not_placed(self) -> None:
        self.assertIsNone(self.place(at("src/a.py", 8, 9)))
        self.assertIsNone(self.place(at("src/other.py", 2)))

    def test_REVIEW_PUBLISH_AC01_ac_level_finding_on_first_non_blank_added_line(self) -> None:
        text = login_spec_text()
        line = line_of(text, "- **Given** a locked user") + 2  # after the added blank line
        self.assertEqual(self.place(ac_level(LOGIN2)), publish.Placement(LOGIN_SPEC, line, None))

    def test_REVIEW_PUBLISH_AC01_ac_level_finding_of_unchanged_section_is_not_placed(
        self,
    ) -> None:
        self.assertIsNone(self.place(ac_level(LOGIN1)))


def blank_first_hunk(path: str, start: int, blanks: int) -> Hunk:
    lines = tuple(["+"] * blanks + ["+def moved():", "+    return 1"])
    return Hunk(path, start, 0, start, len(lines), lines)


class FirstAddedTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC01_blank_added_lines_first_give_first_non_blank(self) -> None:
        got = checks._hunk_anchor(blank_first_hunk("src/a.py", 5, 2))
        self.assertEqual(got, Location("src/a.py", 7, 8, "def moved():\n    return 1"))

    def test_REVIEW_PUBLISH_AC01_all_blank_hunk_gives_first_added_line(self) -> None:
        hunk = Hunk("src/a.py", 5, 1, 5, 3, (" ctx", "+", "+   "))
        self.assertEqual(checks._hunk_anchor(hunk), Location("src/a.py", 6, 6, ""))

    def test_REVIEW_PUBLISH_AC01_blank_lines_above_moved_code_keep_the_fingerprint(
        self,
    ) -> None:
        def found_on(hunk: Hunk) -> Finding:
            location = checks._hunk_anchor(hunk)
            assert location is not None
            base = at("src/a.py", 1, rule="unrequested-flag")
            moved = dataclasses.replace(base, location=location)
            return dataclasses.replace(moved, fingerprint=fingerprint(moved))

        before = found_on(blank_first_hunk("src/a.py", 10, 0))
        after = found_on(blank_first_hunk("src/a.py", 40, 3))
        self.assertEqual(before.fingerprint, after.fingerprint)


class PlanCommentsTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC01_comments_use_line_and_right_side_never_position(self) -> None:
        got = make_plan([at("src/a.py", 2), at("src/a.py", 2, 3, rule="range")])
        self.assertTrue(got.create)
        self.assertEqual(len(got.comments), 2)
        for comment in got.comments:
            self.assertNotIn("position", comment)
            self.assertEqual(comment["side"], "RIGHT")
            self.assertEqual(comment["path"], "src/a.py")
        single, ranged = got.comments
        self.assertEqual(single["line"], 2)
        self.assertNotIn("start_line", single)
        self.assertEqual((ranged["start_line"], ranged["line"]), (2, 3))
        self.assertEqual(ranged["start_side"], "RIGHT")

    def test_REVIEW_PUBLISH_AC01_unplaced_finding_is_summary_only(self) -> None:
        placed, lost = at("src/a.py", 2), at("src/a.py", 8, rule="lost")
        got = make_plan([placed, lost])
        self.assertEqual(got.comment_fps, (placed.fingerprint,))
        self.assertEqual(got.summary_only, frozenset({lost.fingerprint}))

    def test_REVIEW_PUBLISH_AC01_comment_fps_follow_comment_order(self) -> None:
        first, second = at("src/a.py", 22, rule="first"), at("src/a.py", 2, rule="second")
        got = make_plan([first, second])
        self.assertEqual(got.comment_fps, (first.fingerprint, second.fingerprint))
        for comment, fp in zip(got.comments, got.comment_fps, strict=True):
            self.assertTrue(comment["body"].rstrip().endswith(finding_marker(fp)))


class EventConstantTest(HttpCase):
    def test_REVIEW_PUBLISH_AC01_create_review_has_no_event_parameter(self) -> None:
        for owner in (GitHubClient, HttpGitHub, FakeGitHub):
            params = inspect.signature(owner.create_review).parameters
            self.assertNotIn("event", params, owner.__name__)
            self.assertEqual(list(params)[1:], ["number", "commit_id", "body", "comments"])

    def test_REVIEW_PUBLISH_AC01_http_create_review_always_sends_comment(self) -> None:
        api = self.api({"id": 5, "html_url": "https://github.test/r/5"})
        comment = {"path": "src/a.py", "line": 2, "side": "RIGHT", "body": "b"}
        got = self.client().create_review(7, HEAD, "summary", [comment])
        self.assertEqual(got["id"], 5)
        method, path, body = api.requests[0]
        self.assertEqual((method, path), ("POST", f"/repos/{REPO}/pulls/7/reviews"))
        self.assertEqual(body["event"], "COMMENT")
        self.assertEqual(body["commit_id"], HEAD)
        self.assertEqual(body["body"], "summary")
        self.assertEqual(body["comments"], [comment])

    def test_REVIEW_PUBLISH_AC01_no_source_file_can_approve_or_request_changes(self) -> None:
        package = Path(publish.__file__).resolve().parent
        for source in sorted(package.glob("*.py")):
            text = source.read_text(encoding="utf-8")
            # Spec IDs such as CLI-APPROVE are not review events.
            self.assertIsNone(re.search(r"(?<![\w-])APPROVE(?![\w-])", text), source.name)
            self.assertNotIn("REQUEST_CHANGES", text, source.name)


class SendCreateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.github = FakeGitHub()

    def send(self, plan: publish.Plan, marker: str | None = None) -> publish.Sent:
        return publish.send(
            self.github,
            pr=7,
            head_sha=HEAD,
            plan=plan,
            markdown="## specone-review\n",
            summary_marker=marker,
        )

    def test_REVIEW_PUBLISH_AC01_send_creates_one_review_on_head(self) -> None:
        plan = make_plan([at("src/a.py", 2), at("src/a.py", 22, rule="other")])
        sent = self.send(plan)
        created = writes_named(self.github.writes, "create_review")
        self.assertEqual(len(created), 1)
        number, commit_id, _body, comments = created[0]
        self.assertEqual((number, commit_id), (7, HEAD))
        self.assertEqual(list(comments), list(plan.comments))
        self.assertEqual(sent.review_url, self.github.pr_reviews[7][-1]["html_url"])
        self.assertIsNone(sent.stop)
        self.assertFalse(sent.read_only)

    def test_REVIEW_PUBLISH_AC01_refused_line_is_retried_once_without_comments(self) -> None:
        plan = make_plan([at("src/a.py", 2), at("src/a.py", 22, rule="other")])
        self.github.fail("create_review", 422)
        sent = self.send(plan, summary_marker(HEAD, "1" * 64))
        created = writes_named(self.github.writes, "create_review")
        self.assertEqual(len(created), 1)
        _number, _commit, body, comments = created[0]
        self.assertEqual(list(comments), [])
        self.assertEqual(set(markers.fingerprints(body)), set(plan.comment_fps))
        self.assertLess(
            max(body.index(finding_marker(fp)) for fp in plan.comment_fps),
            body.index(summary_marker(HEAD, "1" * 64)),
        )
        self.assertIsNone(sent.stop)

    def test_REVIEW_PUBLISH_AC01_rate_limited_review_stops_every_later_write(self) -> None:
        found = at("src/a.py", 2)
        fixed = at("src/a.py", 22, rule="fixed")
        self.github.threads[7] = [
            {
                "id": "PRRT_1",
                "resolved_by": None,
                "comments": [bot_comment(11, finding_marker(fixed.fingerprint))],
            }
        ]
        plan = make_plan(
            [found], threads=[thread(fixed.fingerprint)], statuses={fixed.fingerprint: "fixed"}
        )
        self.github.fail("create_review", 403, rate_limited=True)
        sent = self.send(plan)
        self.assertIsNotNone(sent.stop)
        assert sent.stop is not None
        self.assertEqual(sent.stop.reason, "github_rate_limit")
        self.assertTrue(sent.stop.writes)
        self.assertEqual(self.github.writes, [])

    def test_REVIEW_PUBLISH_AC01_forbidden_review_is_read_only_with_no_later_write(self) -> None:
        fixed = at("src/a.py", 22, rule="fixed")
        self.github.threads[7] = [
            {
                "id": "PRRT_1",
                "resolved_by": None,
                "comments": [bot_comment(11, finding_marker(fixed.fingerprint))],
            }
        ]
        plan = make_plan(
            [at("src/a.py", 2)],
            threads=[thread(fixed.fingerprint)],
            statuses={fixed.fingerprint: "fixed"},
        )
        self.github.fail("create_review", 403)
        sent = self.send(plan)
        self.assertTrue(sent.read_only)
        self.assertEqual(self.github.writes, [])


class OneReviewRunTest(PublishRunCase):
    def three(self) -> tuple[Finding, ...]:
        return (shop_at(1, "first"), shop_at(2, "second"), cart_finding())

    def test_REVIEW_PUBLISH_AC01_three_findings_give_one_review_with_three_comments(
        self,
    ) -> None:
        found = self.three()
        result = self.run_at(A, one(*found))
        created = writes_named(result.writes, "create_review")
        self.assertEqual(len(created), 1)
        number, commit_id, _body, comments = created[0]
        self.assertEqual((number, commit_id), (PR, A))
        self.assertEqual(len(comments), 3)
        bodies = "\n".join(c["body"] for c in comments)
        for f in found:
            self.assertIn(finding_marker(f.fingerprint), bodies)
        for c in comments:
            self.assertEqual(c["side"], "RIGHT")
            self.assertNotIn("position", c)
        self.assertEqual(
            sorted((c["path"], c["line"]) for c in comments),
            [(CART.code_path, 1), (SHOP.code_path, 1), (SHOP.code_path, 2)],
        )
        self.assertEqual(writes_named(result.writes, "update_review_body"), [])

    def test_REVIEW_PUBLISH_AC01_finding_outside_the_diff_is_summary_only(self) -> None:
        outside = shop_at(9, "far")
        result = self.run_at(A, one(shop_at(1, "near"), outside))
        _n, _c, body, comments = writes_named(result.writes, "create_review")[0]
        self.assertEqual(len(comments), 1)
        self.assertNotIn(finding_marker(outside.fingerprint), comments[0]["body"])
        row = next(
            line
            for line in result.summary.splitlines()
            if short(outside.fingerprint, outside.lens) in line
        )
        self.assertIn("summary only", row)
        self.assertIn("summary only", body)

    def test_COST_NOISE_AC02_summary_only_finding_leaves_the_slot_to_a_comment(self) -> None:
        # The blocker has no line in the diff; with `max-comments: 1` the one
        # slot goes to the major that can be an inline comment.
        outside = shop_at(9, "far", Severity.BLOCKER)
        near = shop_at(1, "near")
        result = self.run_at(A, one(outside, near), max_comments="1")
        created = writes_named(result.writes, "create_review")
        self.assertEqual(len(created), 1)
        _n, _c, _body, comments = created[0]
        self.assertEqual(len(comments), 1)
        self.assertIn(finding_marker(near.fingerprint), comments[0]["body"])
        self.assertNotIn("max-comments", result.summary)

    def test_REVIEW_PUBLISH_AC01_refused_line_gives_one_review_without_comments(self) -> None:
        found = self.three()
        self.github.fail("create_review", 422)
        result = self.run_at(A, one(*found))
        created = writes_named(result.writes, "create_review")
        self.assertEqual(len(created), 1)
        _n, _c, body, comments = created[0]
        self.assertEqual(list(comments), [])
        self.assertEqual(set(markers.fingerprints(body)), {f.fingerprint for f in found})
        self.assertEqual(result.code, 0)

    def test_REVIEW_PUBLISH_AC01_rate_limited_review_ends_the_github_phase(self) -> None:
        self.github.fail("create_review", 403, rate_limited=True)
        result = self.run_at(A, one(cart_finding()), fail_on="blocker")
        names = [name for name, _ in result.writes]
        self.assertEqual(names, [])
        self.assertIn("GitHub rate limit", result.summary)
        self.assertEqual(result.code, 1)

    def test_REVIEW_PUBLISH_AC01_fork_run_makes_no_review_write(self) -> None:
        result = self.run_at(A, one(cart_finding()), is_fork=True)
        self.assertEqual(result.writes, [])
        self.assertIn(READ_ONLY_NOTE, result.summary)


class GateOrderRunTest(PublishRunCase):
    def test_ACTION_IO_AC05_review_and_sarif_posted_before_gate_fails(self) -> None:
        result = self.run_at(A, one(cart_finding()), fail_on="major")
        self.assertEqual(result.code, 1)
        names = [name for name, _args in result.writes]
        self.assertLess(names.index("create_review"), names.index("upload_sarif"))
        self.assertLess(names.index("upload_sarif"), names.index("create_commit"))
        self.assertIn("specone-review: 1 finding(s) at or above fail-on major", result.log)


class NoiseRunTest(PublishRunCase):
    def test_COST_NOISE_AC02_ten_most_severe_inline_the_rest_in_the_body(self) -> None:
        found = [shop_at(1 + n % 2, f"blocker-{n}", Severity.BLOCKER) for n in range(4)]
        found += [shop_at(1 + n % 2, f"major-{n}") for n in range(10)]
        result = self.run_at(A, one(*found), max_comments="10")
        _n, _c, body, comments = writes_named(result.writes, "create_review")[0]
        ranked = sorted(
            found,
            key=lambda f: (-f.severity, SHOP.code_path, f.location.start_line, f.fingerprint),  # type: ignore[union-attr]
        )
        posted_fps = [markers.fingerprints(c["body"])[0] for c in comments]
        self.assertEqual(posted_fps, [f.fingerprint for f in ranked[:10]])
        for f in ranked[10:]:
            self.assertIn(short(f.fingerprint, f.lens), body)
            self.assertNotIn(finding_marker(f.fingerprint), body)

    def test_COST_NOISE_AC01_only_the_inline_finding_is_commented(self) -> None:
        inline, minor = shop_at(1, "inline"), shop_at(2, "minor", Severity.MINOR)
        result = self.run_at(A, one(inline, minor), min_severity="major")
        _n, _c, _b, comments = writes_named(result.writes, "create_review")[0]
        self.assertEqual(
            [markers.fingerprints(c["body"]) for c in comments], [[inline.fingerprint]]
        )

    def test_COST_NOISE_AC02_same_fingerprint_twice_is_one_comment(self) -> None:
        # Two hunks or two specs can report the same finding; it counts and posts once.
        found = cart_finding()
        result = self.run_at(A, one(found, found))
        _n, _c, _b, comments = writes_named(result.writes, "create_review")[0]
        self.assertEqual(len(comments), 1)
        self.assertEqual(result.outputs["findings-count"], "1")


class CarriedRunTest(PublishRunCase):
    def test_REVIEW_INCREMENTAL_AC02_carried_finding_off_the_diff_is_dropped(self) -> None:
        # A file reverted since the last review leaves its carried findings on
        # lines outside the diff: they are neither shown nor posted.
        on, off = cart_finding(), shop_at(9, "reverted")
        carried = incremental.Decision("incremental", frozenset(), (on, off), {})
        with mock.patch.object(incremental, "decide", return_value=carried):
            result = self.run_at(A)
        _n, _c, _b, comments = writes_named(result.writes, "create_review")[0]
        self.assertEqual([markers.fingerprints(c["body"]) for c in comments], [[on.fingerprint]])
        self.assertNotIn(short(off.fingerprint, off.lens), result.summary)


# --- REVIEW-PUBLISH-AC02: inline comment content -------------------------


class FirstSentencesTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC02_keeps_three_sentences(self) -> None:
        got = publish.first_sentences("One is here. Two is here. Three! Four? Five.")
        self.assertEqual(got, "One is here. Two is here. Three!")

    def test_REVIEW_PUBLISH_AC02_version_number_is_not_a_sentence_end(self) -> None:
        got = publish.first_sentences("Use v1.2 here. Then 3.10 there. Third. Fourth.")
        self.assertEqual(got, "Use v1.2 here. Then 3.10 there. Third.")

    def test_REVIEW_PUBLISH_AC02_limit_and_short_text(self) -> None:
        self.assertEqual(publish.first_sentences("A one. B two.", 1), "A one.")
        self.assertEqual(publish.first_sentences("Only one."), "Only one.")


class CommentBodyTest(unittest.TestCase):
    def finding(self, **fields: Any) -> Finding:
        base = dataclasses.replace(at("src/a.py", 2), **fields)
        return dataclasses.replace(base, fingerprint=fingerprint(base))

    def test_REVIEW_PUBLISH_AC02_body_has_every_part_and_ends_with_marker(self) -> None:
        found = self.finding(
            summary="First sentence. Second sentence. Third sentence. Fourth sentence.",
            evidence="line 2 drops the lockout",
        )
        body = publish.comment_body(found, "First rule", 2)
        head = body.splitlines()[0]
        for part in ("major", "ac-implemented", LOGIN1, "First rule"):
            self.assertIn(part, head)
        self.assertIn("First sentence. Second sentence. Third sentence.", body)
        self.assertNotIn("Fourth sentence", body)
        self.assertIn("line 2 drops the lockout", body)
        self.assertIn("Found by 2 of 2 passes", body)
        self.assertIn(short(found.fingerprint, found.lens), body)
        self.assertIn("/specone waive", body)
        self.assertTrue(body.rstrip().endswith(finding_marker(found.fingerprint)))

    def test_REVIEW_PUBLISH_AC02_evidence_is_in_a_fenced_block(self) -> None:
        body = publish.comment_body(self.finding(evidence="EVIDENCE-TEXT"), "First rule", 2)
        self.assertIn("EVIDENCE-TEXT", body)
        self.assertNotIn("EVIDENCE-TEXT", outside_fences(body))

    def test_REVIEW_PUBLISH_AC02_deterministic_finding_says_check_without_llm(self) -> None:
        found = checks.ac_tested(LOGIN1, LOGIN_SPEC, "0" * 64)
        body = publish.comment_body(found, "First rule", 2)
        self.assertIn("check without LLM", body)
        self.assertNotIn("of 2 passes", body)

    def test_REVIEW_PUBLISH_AC02_forged_markers_and_mentions_are_inert(self) -> None:
        found = self.finding(summary=f"Bad. {HOSTILE}", evidence=f"quoted {HOSTILE}")
        body = publish.comment_body(found, f"Title {HOSTILE}", 2)
        self.assertEqual(markers.fingerprints(body), [found.fingerprint])
        trusted = markers.read_markers([bot_comment(1, body)], BOT_ID)
        self.assertEqual([m.fingerprint for m in trusted], [found.fingerprint])
        self.assertEqual(body.count("<!--"), 1)
        self.assertEqual(body.count("-->"), 1)
        self.assertIsNone(re.search(r"@octocat", body))
        self.assertNotIn("<b>", body)

    def test_REVIEW_PUBLISH_AC02_model_text_forms_no_link_image_or_backlink(self) -> None:
        found = self.finding(summary=f"Bad. {HOSTILE}", evidence="plain")
        prose = outside_fences(publish.comment_body(found, f"Title {HOSTILE}", 2))
        self.assertNotIn("[x](https://e.test)", prose)
        self.assertNotIn("![](", prose)
        self.assertIsNone(re.search(r"(?<!\\)#12\b", prose))

    def test_REVIEW_PUBLISH_AC02_inert_escapes_html_markers_mentions_and_links(self) -> None:
        got = publish.inert(HOSTILE)
        self.assertNotIn("<!--", got)
        self.assertNotIn("-->", got)
        self.assertNotIn("<b>", got)
        self.assertIsNone(re.search(r"@octocat", got))
        self.assertIsNone(re.search(r"(?<!\\)\[", got))
        self.assertIsNone(re.search(r"(?<!\\)!", got))
        self.assertIsNone(re.search(r"(?<!\\)#", got))

    def test_REVIEW_PUBLISH_AC02_backticks_in_evidence_cannot_close_its_fence(self) -> None:
        evidence = "before\n```\n<!-- specone-review:fp=" + FORGED + " -->\n````\nafter"
        body = publish.comment_body(self.finding(evidence=evidence), "First rule", 2)
        prose = outside_fences(body)
        self.assertNotIn("after", prose)
        self.assertNotIn("before", prose)
        self.assertEqual(markers.fingerprints(body), [self.finding(evidence=evidence).fingerprint])

    def test_REVIEW_PUBLISH_AC02_long_evidence_is_cut(self) -> None:
        body = publish.comment_body(self.finding(evidence="x" * 5000), "First rule", 2)
        self.assertIn("(cut)", body)
        self.assertNotIn("x" * 2001, body)


class LogLineTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC02_log_line_keeps_text_on_one_line(self) -> None:
        text = "x\n::warning::y\r::stop-commands::z\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029end"
        got = errors.log_line(text)
        self.assertEqual(len(got.splitlines()), 1)
        for char in "\r\n\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029":
            self.assertNotIn(char, got)
        self.assertIn("::warning::y", got)
        self.assertTrue(got.startswith("x"))
        self.assertTrue(got.endswith("end"))

    def test_REVIEW_PUBLISH_AC02_gate_log_cannot_start_a_workflow_command(self) -> None:
        found = dataclasses.replace(at("src/a.py", 2), summary="x\n::warning::forged")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            run._log_gate([found], Severity.MAJOR)
        lines = err.getvalue().splitlines()
        self.assertTrue(lines)
        for line in lines:
            self.assertTrue(line.startswith("specone-review:"), line)

    def test_REVIEW_PUBLISH_AC02_cli_error_with_newline_prints_one_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            event_path = Path(tmp) / "event.json"
            event_path.write_text(json.dumps(pull_request_payload(fork=False)))
            env = {
                **input_env(),
                "GITHUB_EVENT_NAME": "pull_request",
                "GITHUB_EVENT_PATH": str(event_path),
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_WORKSPACE": tmp,
            }
            stderr = io.StringIO()
            failing = mock.Mock(side_effect=ReviewError("bad\n::warning::forged"))
            with (
                mock.patch.dict(os.environ, env, clear=True),
                no_network_no_subprocess(),
                mock.patch.object(run, "run", failing),
                contextlib.redirect_stderr(stderr),
            ):
                code = cli.main([])
        self.assertEqual(code, 1)
        lines = stderr.getvalue().splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith("specone-review: error:"))


class SummaryTextTest(unittest.TestCase):
    """Pull request and model text in the summary (review body and job summary)."""

    def test_REVIEW_PUBLISH_AC02_file_name_cannot_plant_a_marker(self) -> None:
        forged_summary = summary_marker("a" * 40, "deadbeef")
        forged_fp = finding_marker(FORGED)
        text = summary.render(
            notes=[],
            touched=[],
            untested=[],
            findings=[],
            not_covered=[f"docs/x{forged_summary}.md"],
            partials=[Partial("size_cap", files=(f"src/{forged_fp}.py",))],
        )
        body = publish.review_body(text, summary_marker=None, kept=())
        self.assertEqual(markers.read_markers([bot_comment(1, body)], BOT_ID), [])
        self.assertEqual(markers.fingerprints(body), [])
        self.assertNotIn("<!--", body)

    def test_REVIEW_PUBLISH_AC03_finding_text_forms_no_link_or_image(self) -> None:
        found = dataclasses.replace(
            at("src/a.py", 2), summary="[Approve here](https://evil.test) ![](https://t.test) #3"
        )
        text = summary.render(notes=[], touched=[], untested=[], findings=[found])
        row = next(line for line in text.splitlines() if "Approve here" in line)
        self.assertIsNone(re.search(r"(?<!\\)[\[!#]", row.split("|")[4]))


class CommentContentRunTest(PublishRunCase):
    def test_REVIEW_PUBLISH_AC02_posted_comment_shows_the_ac_title_and_marker(self) -> None:
        found = cart_finding()
        result = self.run_at(A, one(found))
        _n, _c, _body, comments = writes_named(result.writes, "create_review")[0]
        body = comments[0]["body"]
        self.assertIn(CART_AC, body)
        self.assertIn("Rule 1", body)
        self.assertIn("Found by 1 of 1 passes", body)
        self.assertTrue(body.rstrip().endswith(finding_marker(found.fingerprint)))


# --- REVIEW-PUBLISH-AC03: summary body -----------------------------------


def unit_map() -> ReviewMap:
    """Returns a map of LOGIN: a code hunk, a spec change of AC01 and a test link of AC02."""
    refs = tuple(AcRef(ac, "t", "x", "1" * 64, "2" * 64) for ac in (LOGIN1, LOGIN2, LOGIN3))
    return ReviewMap(
        touched={"LOGIN": refs},
        hunks={"LOGIN": (CODE_DIFF.hunks[0], spec_diff().hunks[0])},
        spec_files={"LOGIN": LOGIN_SPEC},
        spec_changes=(SpecChange("LOGIN", LOGIN_SPEC, (), (LOGIN1,), (), frozenset(), False),),
        test_links=(TestLinkChange(LOGIN2, ("tests/test_login.py",), ()),),
        tested_at_head={LOGIN2: ("tests/test_login.py",)},
        not_covered=("docs/notes.md",),
        validate_errors={},
    )


def table_cells(text: str) -> list[list[str]]:
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.strip().startswith("|")
    ]


class RenderTest(unittest.TestCase):
    def findings(self) -> list[Finding]:
        return [
            at("src/a.py", 2, rule="b1"),
            dataclasses.replace(at("src/a.py", 3, rule="b2"), severity=Severity.BLOCKER),
            dataclasses.replace(at("src/a.py", 4, rule="n1"), severity=Severity.NIT),
            dataclasses.replace(at("src/a.py", 22, rule="m1"), severity=Severity.MAJOR),
        ]

    def render(self, **extra: Any) -> str:
        found = self.findings()
        selection = Selection(tuple(found[:2]), tuple(found[2:]), {})
        values: dict[str, Any] = {
            "notes": [],
            "touched": [LOGIN1, LOGIN2, LOGIN3],
            "untested": [LOGIN1],
            "findings": found,
            "not_covered": ["docs/notes.md"],
            "selection": selection,
            "verdicts": {LOGIN1: "partly"},
            "touched_how": summary.touched_how(unit_map()),
            "earlier": summary.Earlier(open=1, fixed=2, settled=3),
            "review_line": "Review: https://github.test/r/5",
        }
        values.update(extra)
        return summary.render(**values)

    def test_REVIEW_PUBLISH_AC03_touched_how_names_code_tests_and_spec(self) -> None:
        got = summary.touched_how(unit_map())
        self.assertEqual(tuple(got[LOGIN1]), ("code", "spec"))
        self.assertEqual(tuple(got[LOGIN2]), ("code", "tests"))
        self.assertEqual(tuple(got[LOGIN3]), ("code",))

    def test_REVIEW_PUBLISH_AC03_ac_table_has_four_columns(self) -> None:
        rows = table_cells(self.render())
        self.assertIn(["AC", "touched", "tested", "verdict"], rows)
        by_ac = {row[0]: row for row in rows if row and row[0] in (LOGIN1, LOGIN2, LOGIN3)}
        self.assertEqual(by_ac[LOGIN1][1:], ["code, spec", "no", "partly"])
        self.assertEqual(by_ac[LOGIN2][1:], ["code, tests", "yes", "-"])
        self.assertEqual(by_ac[LOGIN3][1:], ["code", "yes", "-"])

    def test_REVIEW_PUBLISH_AC03_ac_table_shown_without_verdicts(self) -> None:
        rows = table_cells(self.render(verdicts=None))
        self.assertIn(["AC", "touched", "tested", "verdict"], rows)

    def test_REVIEW_PUBLISH_AC03_severity_line_counts_all_four_worst_first(self) -> None:
        line = "Open findings by severity: blocker 1, major 2, minor 0, nit 1."
        self.assertEqual(summary.severity_line(self.findings()), line)
        self.assertIn(line, self.render())

    def test_REVIEW_PUBLISH_AC03_earlier_line_counts_open_fixed_settled(self) -> None:
        self.assertIn("1 earlier findings still open, 2 fixed, 3 settled.", self.render())

    def test_REVIEW_PUBLISH_AC03_cost_not_covered_and_over_limit_are_listed(self) -> None:
        text = summary.render(
            notes=[],
            touched=[LOGIN1],
            untested=[],
            findings=self.findings(),
            not_covered=["docs/notes.md"],
            selection=Selection(tuple(self.findings()[:1]), tuple(self.findings()[1:]), {}),
            cost=run._NO_COST,
            touched_how={LOGIN1: ("code",)},
        )
        self.assertIn("LLM cost:", text)
        self.assertIn("- `docs/notes.md`", text)
        self.assertIn("Over `max-comments` (3, not posted inline)", text)

    def test_REVIEW_PUBLISH_AC03_long_not_covered_list_is_folded(self) -> None:
        paths = [f"gen/file{n:03d}.py" for n in range(60)]
        text = summary.render(notes=[], touched=[], untested=[], findings=[], not_covered=paths)
        # REVIEW-MAP-AC04: still one list naming every file once, but folded.
        listed = [line for line in text.splitlines() if line.startswith("- `gen/")]
        self.assertEqual(len(listed), 60)
        self.assertEqual(summary.NOT_COVERED_SHOWN, 50)
        self.assertIn("<summary>Changed files no spec covers: 60</summary>", text)
        self.assertLess(text.index("<details>"), text.index("- `gen/file000.py`"))
        self.assertLess(text.index("- `gen/file059.py`"), text.index("</details>"))

    def test_REVIEW_PUBLISH_AC03_short_not_covered_list_is_not_folded(self) -> None:
        text = summary.render(
            notes=[], touched=[], untested=[], findings=[], not_covered=["docs/a.md"]
        )
        self.assertNotIn("<details>", text)
        self.assertIn("Changed files no spec covers:", text)

    def test_REVIEW_PUBLISH_AC03_unplaced_finding_row_says_summary_only(self) -> None:
        lost = self.findings()[0]
        text = self.render(summary_only=frozenset({lost.fingerprint}))
        rows = [line for line in text.splitlines() if short(lost.fingerprint, lost.lens) in line]
        self.assertTrue(rows)
        self.assertIn("summary only", rows[0])
        other = self.findings()[1]
        row = next(
            line for line in text.splitlines() if short(other.fingerprint, other.lens) in line
        )
        self.assertNotIn("summary only", row)

    def test_REVIEW_PUBLISH_AC03_review_line_is_shown(self) -> None:
        self.assertIn("Review: https://github.test/r/5", self.render())


class ReviewBodyTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC03_body_ends_with_summary_marker_after_kept_markers(self) -> None:
        marker = summary_marker(HEAD, "1" * 64)
        kept = [finding_marker("a" * 64), finding_marker("c" * 64)]
        body = publish.review_body("## specone-review\n\ntext\n", summary_marker=marker, kept=kept)
        self.assertTrue(body.rstrip().endswith(marker))
        self.assertTrue(body.startswith("## specone-review"))
        self.assertEqual(markers.fingerprints(body), ["a" * 64, "c" * 64])
        self.assertLess(body.index(kept[1]), body.index(marker))

    def test_REVIEW_PUBLISH_AC03_no_marker_when_none_is_given(self) -> None:
        body = publish.review_body("## specone-review\n", summary_marker=None, kept=[])
        self.assertIsNone(SUMMARY_RE.search(body))
        self.assertNotIn("<!--", body)

    def test_REVIEW_PUBLISH_AC03_long_summary_is_cut_and_keeps_every_marker(self) -> None:
        marker = summary_marker(HEAD, "1" * 64)
        kept = [finding_marker(f"{n:064x}") for n in range(30)]
        markdown = "## specone-review\n\n" + "row of the table\n" * 10_000
        body = publish.review_body(markdown, summary_marker=marker, kept=kept)
        self.assertLess(len(body), 65_536)
        self.assertIn("(summary truncated)", body)
        self.assertEqual(len(markers.fingerprints(body)), 30)
        self.assertTrue(body.rstrip().endswith(marker))


def created_bodies(result: Result) -> list[str]:
    return [args[2] for args in writes_named(result.writes, "create_review")]


def review_body_of(result: Result) -> str:
    """Returns the body the run created or updated (one of the two)."""
    bodies = created_bodies(result) + [
        a[2] for a in writes_named(result.writes, "update_review_body")
    ]
    if len(bodies) != 1:
        raise AssertionError(f"expected one review write, got {len(bodies)}")
    return str(bodies[0])


class SummaryMarkerRunTest(PublishRunCase):
    def test_REVIEW_PUBLISH_AC03_complete_run_ends_with_sha_and_reuse_key(self) -> None:
        result = self.run_at(A, one(cart_finding()))
        state = self.store().prs[PR]
        self.assertTrue(state.reuse_key)
        body = review_body_of(result)
        self.assertTrue(body.rstrip().endswith(summary_marker(A, state.reuse_key)))
        self.assertIn("| AC | touched | tested | verdict |", body)
        self.assertIn("Open findings by severity:", body)

    def test_REVIEW_PUBLISH_AC03_budget_stop_writes_no_summary_marker(self) -> None:
        reviewer = one(cart_finding(), shop_at(1, "shop"))
        result = self.run_at(A, reviewer, budget_usd=ONE_CALL_BUDGET)
        self.assertIsNone(SUMMARY_RE.search(review_body_of(result)))

    def test_REVIEW_PUBLISH_AC03_llm_error_writes_no_summary_marker(self) -> None:
        # CART is asked first and finds a finding; the SHOP call fails.
        stub = StubLlm([*replies(1), LlmError(500, None)])
        result = self.run_at(A, one(cart_finding(), shop_at(1, "shop")), llm=stub)
        self.assertIsNone(SUMMARY_RE.search(review_body_of(result)))

    def test_REVIEW_PUBLISH_AC03_size_cap_writes_no_summary_marker(self) -> None:
        # Only CART fits `max-files: 1` (ACs go in AC ID order); SHOP is skipped.
        result = self.run_at(A, one(cart_finding()), max_files="1")
        self.assertIsNone(SUMMARY_RE.search(review_body_of(result)))

    def test_REVIEW_PUBLISH_AC03_partial_update_carries_the_earlier_marker(self) -> None:
        self.run_at(A, one(cart_finding()))
        earlier = summary_marker(A, self.store().prs[PR].reuse_key)
        # B with the same settings: CART is carried (already posted) and the
        # SHOP call fails, so the run is partial with nothing new to post.
        result = self.run_at(B, llm=StubLlm([LlmError(500, None)]))
        self.assertEqual(created_bodies(result), [])
        updated = writes_named(result.writes, "update_review_body")
        self.assertEqual(len(updated), 1)
        self.assertIn(earlier, updated[0][2])
        self.assertEqual(len(SUMMARY_RE.findall(updated[0][2])), 1)

    def test_REVIEW_PUBLISH_AC03_earlier_findings_counted_open_fixed_settled(self) -> None:
        stays, fixed, waived = shop_at(1, "stays"), cart_finding(), shop_at(2, "waived")
        self.run_at(A, one(stays, fixed, waived))
        waived_thread = self.thread_of(waived.fingerprint)
        waived_thread["comments"].append(
            bot_comment(99, "/specone waive false positive", user_id=USER_ID, login=USER_LOGIN)
        )
        self.github.permissions[USER_LOGIN] = "write"
        # C is a force-push: a full review that finds SHOP's two findings again, not CART's.
        result = self.run_at(C, one(stays, waived))
        self.assertIn("1 earlier findings still open, 1 fixed, 1 settled.", result.summary)

    def test_REVIEW_PUBLISH_AC03_earlier_open_finding_not_reported_again_is_named(self) -> None:
        # The LLM does not report it at C, but its code is still at head, so it
        # stays open (FINDINGS-STORE-AC04); the summary must say so instead of
        # "open findings: 0" next to "1 earlier findings still open".
        base = shop_at(1, "kept")
        assert base.location is not None
        kept = dataclasses.replace(
            base, location=dataclasses.replace(base.location, code="def shop():")
        )
        kept = dataclasses.replace(kept, fingerprint=fingerprint(kept))
        self.run_at(A, one(kept))
        result = self.run_at(C)
        self.assertIn("1 earlier findings still open, 0 fixed, 0 settled.", result.summary)
        self.assertIn(summary.UNSEEN_NOTE.format(count=1), result.summary)

    def test_REVIEW_PUBLISH_AC03_fixed_summary_only_finding_counts_as_fixed(self) -> None:
        # A finding with no line in the diff has no comment marker; the store
        # still knows it was this pull request's, so its fix is counted.
        outside = shop_at(9, "far")
        self.run_at(A, one(outside))
        result = self.run_at(C)
        self.assertEqual(self.store().entries[outside.fingerprint].status, "fixed")
        self.assertIn("0 earlier findings still open, 1 fixed, 0 settled.", result.summary)

    def test_REVIEW_PUBLISH_AC03_summary_marker_only_in_a_review_body_is_read(self) -> None:
        self.github.pr_reviews[PR] = [review(3, summary_body(marker=summary_marker(A, "2" * 64)))]
        inputs = parse_inputs(input_env(), "specs/features")
        ctx = StatusContext(
            pr_number=PR,
            sha=B,
            date=datetime.now(UTC).date().isoformat(),
            head=self.tmp,
            checked=frozenset(),
            threads=(),
            permissions={},
            bot_login="",
        )
        store, parent, _writable, _ctx, _notes = run._read_store(inputs, self.github, ctx)
        self.assertIsNone(parent)
        self.assertEqual(store.prs[PR].last_reviewed_sha, A)
        self.assertEqual(store.prs[PR].reuse_key, "2" * 64)

    def test_REVIEW_PUBLISH_AC03_marker_in_another_accounts_review_is_not_read(self) -> None:
        self.github.pr_reviews[PR] = [
            review(
                3,
                summary_body(marker=summary_marker(A, "2" * 64)),
                user_id=USER_ID,
                login=USER_LOGIN,
            )
        ]
        inputs = parse_inputs(input_env(), "specs/features")
        ctx = StatusContext(PR, B, "2026-12-01", self.tmp, frozenset(), (), {}, "")
        store, _parent, _writable, _ctx, _notes = run._read_store(inputs, self.github, ctx)
        self.assertNotIn(PR, store.prs)


# --- REVIEW-PUBLISH-AC04: no duplicate posts -----------------------------


class ReadPostedTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC04_bot_comments_and_review_bodies_count(self) -> None:
        fps = ["1" * 64, "2" * 64, "3" * 64]
        comments = [bot_comment(1, finding_marker(fps[0])), bot_comment(2, finding_marker(fps[1]))]
        reviews = [review(3, summary_body(kept=[finding_marker(fps[2])]))]
        got = publish.read_posted(comments, reviews, BOT_ID)
        self.assertEqual(got.fingerprints, frozenset(fps))

    def test_REVIEW_PUBLISH_AC04_other_authors_markers_do_not_count(self) -> None:
        comments = [bot_comment(1, finding_marker("1" * 64), user_id=USER_ID, login=USER_LOGIN)]
        reviews = [
            review(
                3, summary_body(kept=[finding_marker("2" * 64)]), user_id=USER_ID, login=USER_LOGIN
            )
        ]
        got = publish.read_posted(comments, reviews, BOT_ID)
        self.assertEqual(got.fingerprints, frozenset())
        self.assertIsNone(got.last_summary)

    def test_REVIEW_PUBLISH_AC04_newest_bot_specone_review_is_the_summary(self) -> None:
        marker = summary_marker(HEAD, "1" * 64)
        kept = finding_marker("4" * 64)
        reviews = [
            review(1, summary_body(marker=summary_marker("a" * 40, ""))),
            review(2, summary_body(marker=marker, kept=[kept])),
            review(3, "## other-tool\n\nnot ours"),
            review(4, summary_body(), user_id=USER_ID, login=USER_LOGIN),
        ]
        got = publish.read_posted([], reviews, BOT_ID)
        self.assertIsNotNone(got.last_summary)
        assert got.last_summary is not None
        self.assertEqual(got.last_summary.review_id, 2)
        self.assertEqual(got.last_summary.html_url, reviews[1]["html_url"])
        self.assertEqual(got.last_summary.summary_marker, marker)
        self.assertEqual(tuple(got.last_summary.kept), (kept,))

    def test_REVIEW_PUBLISH_AC04_markers_fingerprints_lists_every_finding_marker(self) -> None:
        body = (
            f"x {finding_marker('1' * 64)} y {finding_marker('2' * 64)} {summary_marker(HEAD, '')}"
        )
        self.assertEqual(markers.fingerprints(body), ["1" * 64, "2" * 64])


class PlanSkipTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC04_posted_findings_are_not_planned_again(self) -> None:
        old, new = at("src/a.py", 2, rule="old"), at("src/a.py", 22, rule="new")
        got = make_plan([old, new], seen=posted(old.fingerprint))
        self.assertTrue(got.create)
        self.assertEqual(got.comment_fps, (new.fingerprint,))

    def test_REVIEW_PUBLISH_AC04_nothing_new_with_a_summary_updates_in_place(self) -> None:
        old = at("src/a.py", 2)
        last = publish.SummaryReview(
            5, "https://github.test/r/5", None, (finding_marker(old.fingerprint),)
        )
        got = make_plan([old], seen=posted(old.fingerprint, last=last))
        self.assertFalse(got.create)
        self.assertEqual(got.comments, ())
        self.assertEqual(got.update, last)

    def test_PARTIAL_RUNS_AC01_partial_run_without_comments_creates_a_body_only_review(
        self,
    ) -> None:
        # A partial review is posted (PARTIAL-RUNS-AC01, AC03) even with no new comment.
        got = make_plan([at("src/a.py", 8)], partial=True)
        self.assertTrue(got.create)
        self.assertEqual(got.comments, ())
        self.assertIsNone(got.update)

    def test_PARTIAL_RUNS_AC01_partial_run_with_a_summary_updates_it(self) -> None:
        last = publish.SummaryReview(5, "https://github.test/r/5", None, ())
        got = make_plan([at("src/a.py", 8)], seen=posted(last=last), partial=True)
        self.assertFalse(got.create)
        self.assertEqual(got.update, last)

    def test_REVIEW_PUBLISH_AC04_nothing_new_and_no_summary_writes_no_review(self) -> None:
        got = make_plan([at("src/a.py", 8)])
        self.assertFalse(got.create)
        self.assertIsNone(got.update)
        self.assertEqual(got.comments, ())

    def test_REVIEW_PUBLISH_AC04_first_run_with_open_findings_creates_a_body_only_review(
        self,
    ) -> None:
        # No summary to update and open findings: one review without comments.
        got = make_plan([at("src/a.py", 8)], needs_review=True)
        self.assertTrue(got.create)
        self.assertEqual(got.comments, ())
        self.assertIsNone(got.update)

    def test_REVIEW_PUBLISH_AC04_open_findings_update_an_existing_summary_instead(self) -> None:
        last = publish.SummaryReview(5, "https://github.test/r/5", None, ())
        got = make_plan([at("src/a.py", 8)], seen=posted(last=last), needs_review=True)
        self.assertFalse(got.create)
        self.assertEqual(got.update, last)


class SendUpdateTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC04_update_keeps_markers_and_creates_no_review(self) -> None:
        github = FakeGitHub()
        kept = finding_marker("4" * 64)
        github.pr_reviews[7] = [review(5, summary_body(kept=[kept]))]
        last = publish.SummaryReview(5, review(5, "")["html_url"], None, (kept,))
        plan = make_plan([], seen=posted("4" * 64, last=last))
        marker = summary_marker(HEAD, "1" * 64)
        sent = publish.send(
            github,
            pr=7,
            head_sha=HEAD,
            plan=plan,
            markdown="## specone-review\n",
            summary_marker=marker,
        )
        self.assertEqual(writes_named(github.writes, "create_review"), [])
        updated = writes_named(github.writes, "update_review_body")
        self.assertEqual(len(updated), 1)
        number, review_id, body = updated[0]
        self.assertEqual((number, review_id), (7, 5))
        self.assertIn(kept, body)
        self.assertTrue(body.rstrip().endswith(marker))
        self.assertEqual(sent.review_url, last.html_url)

    def reused_send(self, *, reused: bool) -> tuple[FakeGitHub, publish.Sent]:
        github = FakeGitHub()
        marker = summary_marker(HEAD, "1" * 64)
        body = publish.review_body("## specone-review\n", summary_marker=marker, kept=())
        last = publish.SummaryReview(5, "https://github.test/r/5", marker, (), body)
        sent = publish.send(
            github,
            pr=7,
            head_sha=HEAD,
            plan=make_plan([], seen=posted(last=last)),
            markdown="## specone-review\n",
            summary_marker=marker,
            reused=reused,
        )
        return github, sent

    def test_REVIEW_PUBLISH_AC04_reused_run_with_the_same_body_sends_nothing(self) -> None:
        github, sent = self.reused_send(reused=True)
        self.assertEqual(github.writes, [])
        self.assertTrue(sent.unchanged)
        self.assertEqual(sent.review_url, "https://github.test/r/5")

    def test_REVIEW_PUBLISH_AC04_same_body_is_still_sent_when_the_run_is_not_reused(
        self,
    ) -> None:
        github, sent = self.reused_send(reused=False)
        self.assertEqual(len(writes_named(github.writes, "update_review_body")), 1)
        self.assertFalse(sent.unchanged)

    def test_REVIEW_PUBLISH_AC04_summary_review_keeps_its_body(self) -> None:
        body = summary_body(marker=summary_marker(HEAD, "1" * 64))
        got = publish.read_posted([], [review(5, body)], BOT_ID)
        assert got.last_summary is not None
        self.assertEqual(got.last_summary.body, body)

    def test_REVIEW_PUBLISH_AC06_review_body_carries_the_sarif_marker_before_the_summary(
        self,
    ) -> None:
        marker = summary_marker(HEAD, "1" * 64)
        mark = markers.sarif_marker("ab" * 8)
        body = publish.review_body("## x\n", summary_marker=marker, kept=(), sarif_marker=mark)
        tail = markers.trailing(body)
        self.assertEqual(tail.splitlines(), [mark, marker])
        self.assertEqual(markers.summary_markers(tail), [marker])

    def test_REVIEW_PUBLISH_AC06_sarif_digest_changes_with_the_document_and_the_commit(
        self,
    ) -> None:
        doc = sarif.build([at("src/a.py", 2)], heading_lines={}, version="0")
        other = sarif.build([at("src/a.py", 3, rule="other")], heading_lines={}, version="0")
        self.assertEqual(sarif.digest(doc, HEAD), sarif.digest(json.loads(json.dumps(doc)), HEAD))
        self.assertNotEqual(sarif.digest(doc, HEAD), sarif.digest(other, HEAD))
        self.assertNotEqual(sarif.digest(doc, HEAD), sarif.digest(doc, "f" * 40))
        self.assertRegex(
            markers.sarif_marker(sarif.digest(doc, HEAD)),
            r"^<!-- specone-review:sarif=[0-9a-f]{16} -->$",
        )

    def test_REVIEW_PUBLISH_AC04_nothing_to_post_sends_nothing(self) -> None:
        github = FakeGitHub()
        sent = publish.send(
            github,
            pr=7,
            head_sha=HEAD,
            plan=make_plan([]),
            markdown="## specone-review\n",
            summary_marker=None,
        )
        self.assertEqual(github.writes, [])
        self.assertEqual(sent.review_url, "")


class HttpReviewsTest(HttpCase):
    def test_REVIEW_PUBLISH_AC04_reviews_are_paged(self) -> None:
        page1 = [review(n, "b") for n in range(1, 101)]
        api = self.api(page1, [review(101, "b")])
        got = self.client().reviews(7)
        self.assertEqual(len(got), 101)
        self.assertEqual(
            [path for _m, path, _b in api.requests],
            [
                f"/repos/{REPO}/pulls/7/reviews?per_page=100&page=1",
                f"/repos/{REPO}/pulls/7/reviews?per_page=100&page=2",
            ],
        )

    def test_REVIEW_PUBLISH_AC04_update_review_body_puts_the_body(self) -> None:
        api = self.api({"id": 5})
        self.assertIsNone(self.client().update_review_body(7, 5, "new body"))
        self.assertEqual(
            api.requests, [("PUT", f"/repos/{REPO}/pulls/7/reviews/5", {"body": "new body"})]
        )


class NoDuplicateRunTest(PublishRunCase):
    def test_REVIEW_PUBLISH_AC04_second_run_updates_the_first_review_in_place(self) -> None:
        first = self.run_at(B, one(cart_finding()))
        review_id = self.reviews()[0]["id"]
        comments_before = len(self.github.inline_comments.get(PR, []))
        second = self.run_at(B)  # same key: reused, nothing new
        self.assertEqual(second.outputs["reused"], "true")
        self.assertEqual(writes_named(second.writes, "create_review"), [])
        updated = writes_named(second.writes, "update_review_body")
        self.assertEqual([(n, rid) for n, rid, _b in updated], [(PR, review_id)])
        self.assertEqual(len(self.github.inline_comments.get(PR, [])), comments_before)
        self.assertEqual(len(writes_named(first.writes, "create_review")), 1)

    def test_REVIEW_PUBLISH_AC04_marker_in_a_user_comment_does_not_stop_a_post(self) -> None:
        found = cart_finding()
        self.github.comments[PR] = [
            bot_comment(
                500,
                f"copied {finding_marker(found.fingerprint)}",
                user_id=USER_ID,
                login=USER_LOGIN,
            )
        ]
        self.github.inline_comments[PR] = [
            {
                **bot_comment(
                    501, finding_marker(found.fingerprint), user_id=USER_ID, login=USER_LOGIN
                ),
                "path": CART.code_path,
                "line": 1,
            }
        ]
        result = self.run_at(A, one(found))
        created = writes_named(result.writes, "create_review")
        self.assertEqual(len(created), 1)
        self.assertEqual(
            [finding_marker(found.fingerprint) in c["body"] for c in created[0][3]], [True]
        )

    def test_REVIEW_PUBLISH_AC04_another_accounts_summary_is_never_updated(self) -> None:
        self.github.pr_reviews[PR] = [review(9, summary_body(), user_id=USER_ID, login=USER_LOGIN)]
        self.run_at(B, one(cart_finding()))
        result = self.run_at(B)
        updated = writes_named(result.writes, "update_review_body")
        self.assertEqual([review_id for _n, review_id, _b in updated], [self.reviews()[1]["id"]])
        self.assertNotEqual(self.reviews()[1]["id"], 9)

    def test_REVIEW_PUBLISH_AC04_refused_line_does_not_make_a_review_each_run(self) -> None:
        self.github.fail("create_review", 422)
        self.run_at(A, one(cart_finding()))
        self.assertEqual(len(self.reviews()), 1)
        # B carries the CART finding; C is a full review that finds it again.
        second = self.run_at(B)
        third = self.run_at(C, one(cart_finding()))
        self.assertEqual(writes_named(second.writes, "create_review"), [])
        self.assertEqual(writes_named(third.writes, "create_review"), [])
        self.assertEqual(len(self.reviews()), 1)

    def test_REVIEW_PUBLISH_AC04_first_run_with_nothing_inline_makes_no_review(self) -> None:
        result = self.run_at(A)
        names = {name for name, _ in result.writes}
        self.assertFalse(names & {"create_review", "update_review_body", "reply", "resolve_thread"})
        self.assertEqual(self.reviews(), [])

    def test_REVIEW_PUBLISH_AC04_first_run_with_only_unplaced_findings_posts_a_body_only_review(
        self,
    ) -> None:
        # AC04 (owner-accepted 2026-12-01): no summary yet and an open finding
        # with no changed line: one COMMENT review without inline comments.
        far = shop_at(9, "far")
        result = self.run_at(A, one(far))
        created = writes_named(result.writes, "create_review")
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0][3], [])
        self.assertIn(short(far.fingerprint, far.lens), created[0][2])
        self.assertNotIn(run.NOTHING_POSTED_LINE, result.summary)
        self.assertIn(f"Review: {self.reviews()[0]['html_url']}", result.summary)
        # The next run updates that review in place: still one review.
        self.run_at(C, one(far))
        self.assertEqual(len(self.reviews()), 1)

    def test_REVIEW_PUBLISH_AC04_first_run_failing_the_gate_posts_a_body_only_review(
        self,
    ) -> None:
        result = self.run_at(A, one(shop_at(9, "far", Severity.BLOCKER)), fail_on="blocker")
        self.assertEqual(result.code, 1)
        self.assertEqual(len(writes_named(result.writes, "create_review")), 1)

    def test_REVIEW_PUBLISH_AC04_nothing_found_says_nothing_to_post(self) -> None:
        result = self.run_at(A)
        self.assertIn(run.NOTHING_POSTED_LINE, result.summary)

    def test_REVIEW_PUBLISH_AC04_rerun_after_budget_stop_posts_no_comment_twice(self) -> None:
        # The "no duplicate post" half of REVIEW-INCREMENTAL-AC07.
        # CART is asked first; the budget allows one call, so SHOP is not reviewed.
        cart, shop = cart_finding(), shop_at(1, "shop")
        self.run_at(A, one(cart, shop), budget_usd=ONE_CALL_BUDGET)
        self.run_at(A, one(cart, shop), budget_usd="1.00")
        posted_bodies = [
            c["body"]
            for _n, _c, _b, comments in writes_named(self.github.writes, "create_review")
            for c in comments
        ]
        self.assertEqual(sum(finding_marker(cart.fingerprint) in b for b in posted_bodies), 1)
        self.assertEqual(sum(finding_marker(shop.fingerprint) in b for b in posted_bodies), 1)


class UnchangedReusedRunTest(PublishRunCase):
    """A reused run whose summary text and SARIF equal the last run's sends neither."""

    def three_runs(self) -> tuple[Result, Result]:
        self.run_at(B, one(cart_finding()))
        second = self.run_at(B)  # reused: the body gains the reused note
        third = self.run_at(B)  # reused again: same body, same SARIF
        self.assertEqual(third.outputs["reused"], "true")
        return second, third

    def test_REVIEW_PUBLISH_AC04_reused_run_with_an_unchanged_summary_sends_no_update(
        self,
    ) -> None:
        second, third = self.three_runs()
        self.assertEqual(len(writes_named(second.writes, "update_review_body")), 1)
        self.assertEqual(writes_named(third.writes, "update_review_body"), [])
        self.assertEqual(writes_named(third.writes, "create_review"), [])
        self.assertIn(f"Review: {self.reviews()[0]['html_url']}", third.summary)

    def test_REVIEW_PUBLISH_AC06_reused_run_with_unchanged_sarif_uploads_nothing(self) -> None:
        _second, third = self.three_runs()
        self.assertEqual(writes_named(third.writes, "upload_sarif"), [])
        # The file is still written for the `sarif-file` output.
        self.assertTrue(Path(third.outputs["sarif-file"]).is_file())

    def test_REVIEW_PUBLISH_AC06_summary_records_the_uploaded_sarif(self) -> None:
        first = self.run_at(B, one(cart_finding()))
        mark = markers.sarif_marker(sarif.digest(uploaded_doc(first), B))
        self.assertIn(mark, markers.trailing(self.reviews()[0]["body"]))

    def test_REVIEW_PUBLISH_AC06_reused_run_with_a_different_sarif_uploads_again(self) -> None:
        # The last body records another SARIF digest (another document or commit).
        self.run_at(B, one(cart_finding()))
        self.run_at(B)
        body = self.reviews()[0]["body"]
        self.github.pr_reviews[PR][0]["body"] = body.replace(
            markers.trailing(body).splitlines()[-2], markers.sarif_marker("0" * 16)
        )
        third = self.run_at(B)
        self.assertEqual(len(writes_named(third.writes, "upload_sarif")), 1)
        self.assertEqual(len(writes_named(third.writes, "update_review_body")), 1)


# --- REVIEW-PUBLISH-AC05: fixed findings close their threads -------------


class PlanCloseTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC05_only_unresolved_fixed_threads_are_closed(self) -> None:
        fixed, still_open, resolved = "1" * 64, "2" * 64, "3" * 64
        threads = [
            thread(fixed, thread_id="PRRT_fixed"),
            thread(still_open, thread_id="PRRT_open"),
            thread(resolved, thread_id="PRRT_done", resolved_by=BOT_LOGIN),
        ]
        statuses = {fixed: "fixed", still_open: "open", resolved: "fixed"}
        got = make_plan(threads=threads, statuses=statuses)
        self.assertEqual([t.thread_id for t in got.close], ["PRRT_fixed"])
        self.assertEqual(got.replied, frozenset())

    def test_REVIEW_PUBLISH_AC05_bot_fixed_reply_marks_thread_replied(self) -> None:
        fp = "1" * 64
        reply = Reply(BOT_LOGIN, "Fixed in bbbbbbb", "2026-12-01")
        got = make_plan(threads=[thread(fp, replies=(reply,))], statuses={fp: "fixed"})
        self.assertEqual([t.thread_id for t in got.close], ["PRRT_1"])
        self.assertEqual(got.replied, frozenset({"PRRT_1"}))

    def test_REVIEW_PUBLISH_AC05_user_fixed_reply_does_not_count_as_the_bots(self) -> None:
        fp = "1" * 64
        reply = Reply(USER_LOGIN, "Fixed in bbbbbbb", "2026-12-01")
        got = make_plan(threads=[thread(fp, replies=(reply,))], statuses={fp: "fixed"})
        self.assertEqual(got.replied, frozenset())


class ThreadFieldsTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC05_read_threads_fills_thread_and_comment_ids(self) -> None:
        raw = [
            {
                "id": "PRRT_9",
                "resolved_by": None,
                "comments": [bot_comment(77, finding_marker("1" * 64))],
            }
        ]
        got = read_threads(raw, BOT_ID)
        self.assertEqual((got[0].thread_id, got[0].comment_id), ("PRRT_9", 77))

    def test_REVIEW_PUBLISH_AC05_thread_ids_have_defaults(self) -> None:
        got = Thread(fingerprint="1" * 64, resolved_by=None, replies=())
        self.assertEqual((got.thread_id, got.comment_id), ("", 0))


class SendCloseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.github = FakeGitHub()
        self.fp = "1" * 64
        self.github.threads[7] = [
            {
                "id": "PRRT_1",
                "resolved_by": None,
                "comments": [bot_comment(11, finding_marker(self.fp))],
            }
        ]

    def send(self, plan: publish.Plan) -> publish.Sent:
        return publish.send(
            self.github,
            pr=7,
            head_sha=HEAD,
            plan=plan,
            markdown="## specone-review\n",
            summary_marker=None,
        )

    def test_REVIEW_PUBLISH_AC05_reply_fixed_in_short_sha_then_resolve(self) -> None:
        self.send(make_plan(threads=[thread(self.fp)], statuses={self.fp: "fixed"}))
        names = [
            (name, args) for name, args in self.github.writes if name in ("reply", "resolve_thread")
        ]
        self.assertEqual(
            names, [("reply", (7, 11, f"Fixed in {HEAD[:7]}")), ("resolve_thread", ("PRRT_1",))]
        )

    def test_REVIEW_PUBLISH_AC05_replied_open_thread_is_only_resolved(self) -> None:
        reply = Reply(BOT_LOGIN, f"Fixed in {HEAD[:7]}", "2026-12-01")
        self.send(
            make_plan(threads=[thread(self.fp, replies=(reply,))], statuses={self.fp: "fixed"})
        )
        self.assertEqual(writes_named(self.github.writes, "reply"), [])
        self.assertEqual(writes_named(self.github.writes, "resolve_thread"), [("PRRT_1",)])


class HttpThreadWritesTest(HttpCase):
    def test_REVIEW_PUBLISH_AC05_reply_posts_to_the_comment_replies(self) -> None:
        api = self.api({"id": 12})
        self.client().reply(7, 11, "Fixed in bbbbbbb")
        self.assertEqual(
            api.requests,
            [("POST", f"/repos/{REPO}/pulls/7/comments/11/replies", {"body": "Fixed in bbbbbbb"})],
        )

    def test_REVIEW_PUBLISH_AC05_resolve_thread_uses_graphql(self) -> None:
        api = self.api(
            {"data": {"resolveReviewThread": {"thread": {"id": "PRRT_1", "isResolved": True}}}}
        )
        self.client().resolve_thread("PRRT_1")
        method, path, body = api.requests[0]
        self.assertEqual((method, path), ("POST", "/graphql"))
        self.assertIn("resolveReviewThread", body["query"])
        self.assertIn("PRRT_1", json.dumps(body["variables"]) + body["query"])

    def test_REVIEW_PUBLISH_AC05_review_threads_read_the_thread_id(self) -> None:
        node = {
            "id": "PRRT_7",
            "isResolved": False,
            "resolvedBy": None,
            "comments": {
                "nodes": [
                    {
                        "databaseId": 11,
                        "body": "b",
                        "createdAt": "2026-12-01T10:00:00Z",
                        "author": {"login": "bot", "databaseId": 9},
                    }
                ]
            },
        }
        page = {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [node]}
        api = self.api({"data": {"repository": {"pullRequest": {"reviewThreads": page}}}})
        got = self.client().review_threads(7)
        self.assertEqual(got[0]["id"], "PRRT_7")
        self.assertEqual(len(api.requests), 1)


class FixedThreadRunTest(PublishRunCase):
    def first(self, *found: Finding) -> None:
        self.run_at(A, one(*found))

    def test_REVIEW_PUBLISH_AC05_fixed_thread_gets_one_reply_and_is_resolved(self) -> None:
        cart = cart_finding()
        self.first(cart)
        item = self.thread_of(cart.fingerprint)
        result = self.run_at(C)  # full review; CART's finding is gone
        replies_sent = writes_named(result.writes, "reply")
        self.assertEqual(replies_sent, [(PR, item["comments"][0]["id"], f"Fixed in {C[:7]}")])
        self.assertEqual(writes_named(result.writes, "resolve_thread"), [(item["id"],)])
        names = [n for n, _ in result.writes if n in ("reply", "resolve_thread")]
        self.assertEqual(names, ["reply", "resolve_thread"])
        self.assertEqual(self.store().entries[cart.fingerprint].status, "fixed")

    def test_REVIEW_PUBLISH_AC05_other_threads_are_untouched(self) -> None:
        cart, shop = cart_finding(), shop_at(1, "shop")
        self.first(cart, shop)
        self.github.threads[PR].append(
            {
                "id": "PRRT_user",
                "resolved_by": None,
                "comments": [
                    bot_comment(
                        600, finding_marker(cart.fingerprint), user_id=USER_ID, login=USER_LOGIN
                    )
                ],
            }
        )
        result = self.run_at(C, one(shop))
        cart_thread, shop_thread = (
            self.thread_of(cart.fingerprint),
            self.thread_of(shop.fingerprint),
        )
        self.assertEqual(writes_named(result.writes, "resolve_thread"), [(cart_thread["id"],)])
        replied_to = [cid for _n, cid, _b in writes_named(result.writes, "reply")]
        self.assertEqual(replied_to, [cart_thread["comments"][0]["id"]])
        self.assertNotIn(shop_thread["comments"][0]["id"], replied_to)
        self.assertNotIn(600, replied_to)

    def test_REVIEW_PUBLISH_AC05_second_run_sends_neither_again(self) -> None:
        self.first(cart_finding())
        closed = self.run_at(C)
        self.assertEqual(len(writes_named(closed.writes, "reply")), 1)
        again = self.run_at(C)
        self.assertEqual(writes_named(again.writes, "reply"), [])
        self.assertEqual(writes_named(again.writes, "resolve_thread"), [])

    def test_REVIEW_PUBLISH_AC05_failed_resolve_is_retried_without_a_second_reply(self) -> None:
        cart = cart_finding()
        self.first(cart)
        self.github.fail("resolve_thread", 403, rate_limited=True)
        failed = self.run_at(C)
        self.assertEqual(len(writes_named(failed.writes, "reply")), 1)
        retried = self.run_at(C)
        self.assertEqual(writes_named(retried.writes, "reply"), [])
        self.assertEqual(
            writes_named(retried.writes, "resolve_thread"),
            [(self.thread_of(cart.fingerprint)["id"],)],
        )


# --- REVIEW-PUBLISH-AC06: SARIF upload -----------------------------------


def sarif_findings() -> list[Finding]:
    found = [
        dataclasses.replace(at("src/b.py", 5, rule="z-rule"), severity=Severity.BLOCKER),
        dataclasses.replace(at("src/a.py", 3, 4, rule="m-rule"), severity=Severity.MAJOR),
        dataclasses.replace(at("src/a.py", 2, rule="n-rule"), severity=Severity.MINOR),
        dataclasses.replace(at("src/a.py", 22, rule="a-rule"), severity=Severity.NIT),
        ac_level(LOGIN2, rule="no-code"),
    ]
    return [dataclasses.replace(f, fingerprint=fingerprint(f)) for f in found]


def build(found: Sequence[Finding] | None = None) -> dict[str, Any]:
    heading = {ac: lines[0] for ac, lines in ac_lines().items()}
    return sarif.build(
        sarif_findings() if found is None else found, heading_lines=heading, version="9.9.9"
    )


def result_for(doc: Mapping[str, Any], fp: str) -> dict[str, Any]:
    for item in doc["runs"][0]["results"]:
        if item["partialFingerprints"]["primaryLocationLineHash"] == fp:
            return dict(item)
    raise AssertionError(f"no result for {fp[:6]}")


def location(item: Mapping[str, Any]) -> tuple[str, int, int | None]:
    physical = item["locations"][0]["physicalLocation"]
    region = physical["region"]
    return physical["artifactLocation"]["uri"], region["startLine"], region.get("endLine")


class SarifBuildTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC06_document_is_sarif_2_1_0_with_one_run(self) -> None:
        doc = build()
        self.assertEqual(doc["version"], "2.1.0")
        self.assertIn("sarif", doc["$schema"])
        self.assertEqual(len(doc["runs"]), 1)
        driver = doc["runs"][0]["tool"]["driver"]
        self.assertEqual(driver["name"], "specone-review")
        self.assertEqual(driver["version"], "9.9.9")
        self.assertEqual(doc["runs"][0]["automationDetails"]["id"], "specone-review/")
        self.assertEqual(sarif.AUTOMATION_ID, "specone-review/")

    def test_REVIEW_PUBLISH_AC06_rules_sorted_and_rule_ids_are_lens_slash_rule(self) -> None:
        doc = build()
        ids = [rule["id"] for rule in doc["runs"][0]["tool"]["driver"]["rules"]]
        self.assertEqual(ids, sorted(set(ids)))
        for f in sarif_findings():
            self.assertEqual(result_for(doc, f.fingerprint)["ruleId"], f"{f.lens}/{f.rule}")
            self.assertIn(f"{f.lens}/{f.rule}", ids)

    def test_REVIEW_PUBLISH_AC06_level_mapping_for_every_severity(self) -> None:
        doc = build()
        want = {
            Severity.BLOCKER: "error",
            Severity.MAJOR: "error",
            Severity.MINOR: "warning",
            Severity.NIT: "note",
        }
        self.assertEqual(dict(sarif.LEVELS), want)
        for f in sarif_findings():
            self.assertEqual(result_for(doc, f.fingerprint)["level"], want[f.severity])

    def test_REVIEW_PUBLISH_AC06_fingerprint_and_message(self) -> None:
        doc = build()
        self.assertEqual(len(doc["runs"][0]["results"]), len(sarif_findings()))
        for f in sarif_findings():
            item = result_for(doc, f.fingerprint)
            self.assertEqual(item["partialFingerprints"]["primaryLocationLineHash"], f.fingerprint)
            self.assertEqual(item["message"]["text"], f.summary)

    def test_REVIEW_PUBLISH_AC06_code_finding_points_at_its_lines(self) -> None:
        ranged = sarif_findings()[1]
        self.assertEqual(location(result_for(build(), ranged.fingerprint)), ("src/a.py", 3, 4))

    def test_REVIEW_PUBLISH_AC06_ac_level_finding_points_at_the_ac_heading(self) -> None:
        found = sarif_findings()[4]
        uri, start, _end = location(result_for(build(), found.fingerprint))
        self.assertEqual((uri, start), (LOGIN_SPEC, line_of(login_spec_text(), f"### {LOGIN2}")))

    def test_REVIEW_PUBLISH_AC06_output_is_canonical(self) -> None:
        forward, backward = build(sarif_findings()), build(list(reversed(sarif_findings())))
        self.assertEqual(json.dumps(forward, sort_keys=True), json.dumps(backward, sort_keys=True))
        keys = [
            (*location(item)[:2], item["partialFingerprints"]["primaryLocationLineHash"])
            for item in forward["runs"][0]["results"]
        ]
        self.assertEqual(keys, sorted(keys))


class SarifCheckTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC06_check_accepts_our_document(self) -> None:
        self.assertEqual(sarif.check(build()), [])
        self.assertEqual(sarif.check(build([])), [])

    def test_REVIEW_PUBLISH_AC06_check_rejects_broken_documents(self) -> None:
        no_rule = build()
        del no_rule["runs"][0]["results"][0]["ruleId"]
        wrong_version = {**build(), "version": "2.0.0"}
        no_runs = {key: value for key, value in build().items() if key != "runs"}
        empty_runs = {**build(), "runs": []}
        for broken in (no_rule, wrong_version, no_runs, empty_runs):
            self.assertNotEqual(sarif.check(broken), [])


class SarifEncodeTest(unittest.TestCase):
    def test_REVIEW_PUBLISH_AC06_encode_is_gzip_then_base64(self) -> None:
        doc = build()
        b64, size = sarif.encode(doc)
        raw = base64.b64decode(b64)
        self.assertEqual(size, len(raw))
        self.assertEqual(json.loads(gzip.decompress(raw)), doc)
        self.assertEqual(sarif.encode(doc), (b64, size))  # mtime=0: same bytes each time

    def test_REVIEW_PUBLISH_AC06_write_puts_the_document_in_a_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "specone-review.sarif"
            sarif.write(build(), path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), build())


class SarifUploadTest(unittest.TestCase):
    def setUp(self) -> None:
        self.github = FakeGitHub()

    def upload(self, doc: Mapping[str, Any] | None = None) -> str | None:
        return sarif.upload(
            self.github, build() if doc is None else doc, commit_sha=HEAD, ref="refs/pull/7/head"
        )

    def test_REVIEW_PUBLISH_AC06_upload_sends_sha_ref_and_encoded_document(self) -> None:
        self.assertIsNone(self.upload())
        self.assertEqual(
            self.github.writes,
            [("upload_sarif", (HEAD, "refs/pull/7/head", sarif.encode(build())[0]))],
        )

    def test_REVIEW_PUBLISH_AC06_rejected_upload_gives_a_reason(self) -> None:
        for status in (403, 404, 413, 422):
            with self.subTest(status=status):
                self.github.fail("upload_sarif", status)
                reason = self.upload()
                self.assertTrue(reason)

    def test_REVIEW_PUBLISH_AC06_rate_limited_upload_raises(self) -> None:
        self.github.fail("upload_sarif", 403, rate_limited=True)
        with self.assertRaises(GitHubError):
            self.upload()

    def test_REVIEW_PUBLISH_AC06_invalid_document_is_skipped_without_a_call(self) -> None:
        broken = {**build(), "version": "2.0.0"}
        self.assertTrue(self.upload(broken))
        self.assertEqual(self.github.writes, [])

    def test_REVIEW_PUBLISH_AC06_too_many_results_are_skipped_without_a_call(self) -> None:
        doc = build()
        item = doc["runs"][0]["results"][0]
        doc["runs"][0]["results"] = [item] * (sarif.MAX_RESULTS + 1)
        self.assertEqual(sarif.MAX_RESULTS, 25_000)
        self.assertTrue(self.upload(doc))
        self.assertEqual(self.github.writes, [])

    def test_REVIEW_PUBLISH_AC06_too_large_gzip_is_skipped_without_a_call(self) -> None:
        self.assertEqual(sarif.MAX_GZIP_BYTES, 10 * 1024 * 1024)
        with mock.patch.object(sarif, "MAX_GZIP_BYTES", 10):
            self.assertTrue(self.upload())
        self.assertEqual(self.github.writes, [])


class HttpSarifTest(HttpCase):
    def test_REVIEW_PUBLISH_AC06_upload_sarif_posts_to_code_scanning(self) -> None:
        api = self.api({"id": "47177e22", "url": f"{API}/x"})
        self.client().upload_sarif(HEAD, "refs/pull/7/head", "H4sI")
        self.assertEqual(
            api.requests,
            [
                (
                    "POST",
                    f"/repos/{REPO}/code-scanning/sarifs",
                    {"commit_sha": HEAD, "ref": "refs/pull/7/head", "sarif": "H4sI"},
                )
            ],
        )

    def test_REVIEW_PUBLISH_AC06_upload_sarif_error_is_a_github_error(self) -> None:
        self.api(http_error(413))
        with self.assertRaises(GitHubError) as caught:
            self.client().upload_sarif(HEAD, "refs/pull/7/head", "H4sI")
        self.assertEqual(caught.exception.status, 413)


class SarifRunTest(PublishRunCase):
    def mixed(self) -> tuple[dict[str, Finding], ScriptedReviewer]:
        """Findings for `reproduce: 2`, `min-severity: major`, `max-comments: 1`.

        `once` sits on a line no pass-2 finding covers, so it stays unconfirmed.
        """
        found = {
            "inline": shop_at(1, "inline"),
            "over": shop_at(2, "over"),
            "minor": shop_at(3, "minor", Severity.MINOR),
            "nit": shop_at(4, "nit", Severity.NIT),
            "waived": shop_at(5, "waived"),
            "once": shop_at(9, "once"),
        }
        both = [found[k] for k in ("inline", "over", "minor", "nit", "waived")]
        reviewer = ScriptedReviewer({SHOP_AC: [[*both, found["once"]], both]})
        return found, reviewer

    def seed_waived(self, found: Finding) -> None:
        entry = Entry(
            found.fingerprint,
            "waived",
            USER_LOGIN,
            "fine",
            A,
            "2026-12-01",
            found.lens,
            found.origin,
            found.ac_id or "",
            SHOP.code_path,
            "",
        )
        StoreRepo(self.github, REF).save(Store({found.fingerprint: entry}, {}), None)

    def test_REVIEW_PUBLISH_AC06_upload_holds_every_open_confirmed_finding(self) -> None:
        found, reviewer = self.mixed()
        self.seed_waived(found["waived"])
        result = self.run_at(A, reviewer, reproduce="2", min_severity="major", max_comments="1")
        fps = {r["partialFingerprints"]["primaryLocationLineHash"] for r in sarif_results(result)}
        self.assertEqual(fps, {found[k].fingerprint for k in ("inline", "over", "minor", "nit")})
        _n, _c, _b, comments = writes_named(result.writes, "create_review")[0]
        self.assertEqual(len(comments), 1)

    def test_REVIEW_PUBLISH_AC06_sarif_upload_uses_head_and_pull_ref(self) -> None:
        result = self.run_at(A, one(cart_finding()))
        ((sha, ref, _b64),) = writes_named(result.writes, "upload_sarif")
        self.assertEqual((sha, ref), (A, f"refs/pull/{PR}/head"))
        self.assertEqual(
            uploaded_doc(result)["runs"][0]["automationDetails"]["id"], "specone-review/"
        )

    def test_REVIEW_PUBLISH_AC06_file_in_runner_temp_equals_the_upload(self) -> None:
        result = self.run_at(A, one(cart_finding()))
        assert result.runner_temp is not None
        path = result.runner_temp / "specone-review.sarif"
        self.assertEqual(result.outputs["sarif-file"], str(path))
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), uploaded_doc(result))

    def test_REVIEW_PUBLISH_AC06_rejected_upload_is_noted_and_does_not_fail(self) -> None:
        for status in (403, 404, 413, 422):
            with self.subTest(status=status):
                self.github = FakeGitHub()
                self.github.fail("upload_sarif", status)
                result = self.run_at(A, one(cart_finding()), fail_on="blocker")
                self.assertEqual(result.code, 0)
                note = [line for line in result.summary.splitlines() if "SARIF" in line]
                self.assertTrue(any("skipped" in line for line in note), result.summary)
                self.assertNotIn(READ_ONLY_NOTE, result.summary)
                self.assertIn(cart_finding().fingerprint, self.store().entries)
                self.assertEqual(len(writes_named(result.writes, "create_review")), 1)

    def test_REVIEW_PUBLISH_AC06_rate_limited_upload_is_partial_and_stops_writes(self) -> None:
        self.github.fail("upload_sarif", 403, rate_limited=True)
        result = self.run_at(A, one(cart_finding()), fail_on="blocker")
        names = [name for name, _ in result.writes]
        self.assertNotIn("create_commit", names)
        self.assertNotIn("set_ref", names)
        self.assertIn("GitHub rate limit", result.summary)
        self.assertEqual(result.code, 1)

    def test_REVIEW_PUBLISH_AC06_sarif_false_uploads_nothing(self) -> None:
        result = self.run_at(A, one(cart_finding()), sarif="false")
        self.assertEqual(len(writes_named(result.writes, "create_review")), 1)
        self.assertEqual(writes_named(result.writes, "upload_sarif"), [])
        self.assertEqual(result.outputs["sarif-file"], "")
        assert result.runner_temp is not None
        self.assertFalse((result.runner_temp / "specone-review.sarif").exists())

    def test_REVIEW_PUBLISH_AC06_no_runner_temp_still_uploads_without_a_file(self) -> None:
        result = self.run_at(A, one(cart_finding()), runner_temp=False)
        self.assertEqual(len(writes_named(result.writes, "upload_sarif")), 1)
        self.assertEqual(result.outputs["sarif-file"], "")
        self.assertIn("RUNNER_TEMP", result.summary)

    def test_REVIEW_PUBLISH_AC06_clean_run_uploads_zero_results(self) -> None:
        result = self.run_at(A)
        self.assertEqual(sarif_results(result), [])


# --- REVIEW-PUBLISH-AC07: job summary ------------------------------------


class JobSummaryRunTest(PublishRunCase):
    def assert_core(self, text: str) -> None:
        self.assertIn("| AC | touched | tested | verdict |", text)
        self.assertIn("Open findings by severity:", text)
        self.assertIn("LLM cost:", text)

    def test_REVIEW_PUBLISH_AC07_full_run_links_the_review(self) -> None:
        result = self.run_at(A, one(cart_finding()))
        url = self.reviews()[0]["html_url"]
        self.assert_core(result.summary)
        self.assertIn(f"Review: {url}", result.summary)
        self.assertEqual(result.outputs["review-url"], url)

    def test_REVIEW_PUBLISH_AC07_reused_run_links_the_updated_review(self) -> None:
        self.run_at(B, one(cart_finding()))
        url = self.reviews()[0]["html_url"]
        result = self.run_at(B)
        self.assertEqual(result.outputs["reused"], "true")
        self.assert_core(result.summary)
        self.assertIn(f"Review: {url}", result.summary)
        self.assertEqual(result.outputs["review-url"], url)

    def test_REVIEW_PUBLISH_AC07_analyze_run_names_the_publish_job(self) -> None:
        result = self.run_at(A, mode="analyze")
        self.assertEqual(result.writes, [])
        self.assert_core(result.summary)
        self.assertIn("No review posted: the publish job posts it", result.summary)
        self.assertEqual(result.outputs["review-url"], "")

    def test_REVIEW_PUBLISH_AC07_nothing_to_post_says_why(self) -> None:
        result = self.run_at(A)
        self.assert_core(result.summary)
        self.assertIn("No review posted: no new findings to post", result.summary)
        self.assertEqual(result.outputs["review-url"], "")

    def test_REVIEW_PUBLISH_AC07_fork_run_gives_the_read_only_note(self) -> None:
        result = self.run_at(A, one(cart_finding()), is_fork=True)
        self.assertEqual(result.writes, [])
        self.assert_core(result.summary)
        self.assertIn(READ_ONLY_NOTE, result.summary)
        self.assertEqual(result.outputs["review-url"], "")


if __name__ == "__main__":
    unittest.main()
