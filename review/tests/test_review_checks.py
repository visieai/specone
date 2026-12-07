"""Tests for the spec checks and the optional correctness check (spec: REVIEW-CHECKS).

Every test names the AC it covers. The model is stubbed: `ScriptedAsk` (an
`ask` that returns scripted reply text per AC and records each request) or
`StubLlm` through `lambda r: stub.complete(r).text`. No test touches the
network. Fixture AC IDs are built with `tests.support.ac.ac_id`, and reply
JSON with `tests.support.replies`.

Contract these tests fix, from the REVIEW-CHECKS design:

- `checks.deterministic(review_map) -> list[Finding]`: `ac-tested` (the
  existing `checks.ac_tested` finding) for every touched AC with a head hash
  that is not in `tested_at_head`, and a blocker `spec-drift` (rule
  `approval-stale`, AC-level, `ac_hash` = head hash) for each ID in
  `changed` and `approved_on_base` of a `SpecChange` with `approval_stale`.
- `llm_checks(review_map, diff, *, ask, correctness, stack) ->
  CheckResult` (a helper here, one `checks.AcReviewer` pass) with
  `findings`, `verdicts` (AC ID -> verdict, reviewed ACs only),
  `not_reviewed` (ACs whose `ask` returned None) and `dropped`
  (reason -> count). One request per touched AC; with `correctness` also
  one correctness request per touched spec, whose `system` text is the
  fixed text of `prompts.correctness_request`.
- Hunk IDs `H1..Hn` per spec, in path then `new_start` order
  (`prompts.hunk_ids`). "A line in hunk H" is the first non-blank added line
  of H (the first added line when every added line is blank); a finding on
  a hunk with no added line is dropped and counted.
- `checks.screen(findings, diff) -> (kept, dropped)` and
  `checks.findings_format_problems(f) -> list[str]`; `run.py` calls
  `checks.deterministic(review_map)` (one positional argument, through the
  module attribute) and screens every finding, and logs
  `specone-review: dropped N finding(s): <reason>=<count>, ...` to stderr.
- `replies.loads`, `replies.parse_ac_reply(text, hunk_ids) -> (AcReply,
  dropped)`, `replies.parse_bugs(text, hunk_ids) -> (bugs, dropped)`.
- `summary.render(..., verdicts=...)` shows a table `AC | touched | tested |
  verdict` (REVIEW-PUBLISH-AC03 added `touched`); an AC without a verdict
  shows `-`.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import re
import subprocess
import tempfile
import unittest
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest import mock

from specone_review import checks, incremental, prompts, replies, run, specdoc, summary
from specone_review.diff import FileDiff, Hunk
from specone_review.event import Event
from specone_review.findings import Finding, Lens, Location, Severity
from specone_review.fingerprint import fingerprint
from specone_review.github_fake import FakeGitHub
from specone_review.inputs import parse_inputs
from specone_review.llm import LlmReply, LlmRequest
from specone_review.mapping import AcRef, ReviewMap, SpecChange
from specone_review.specone_cli import SpeconeCli
from specone_review.store import StoreRepo
from tests.support.ac import ac_id
from tests.support.fake_git import FakeGit
from tests.support.fake_specone import TreeSpeconeRunner
from tests.support.fork_case import seed_compare
from tests.support.real_specone import SPECONE_ARGV
from tests.support.replies import ac_reply, bug, bugs_reply, fenced, hunk_label
from tests.support.spec_project import BASE_SHA, HEAD_SHA, FixtureSpec, commits, payloads
from tests.support.stub_llm import StubLlm
from tests.test_action_io import input_env, no_network_no_subprocess, read_outputs

# --- fixture: spec LOGIN with two ACs and four hunks ---------------------

LOGIN_SPEC = "specs/features/login/spec.md"
AC1 = ac_id("LOGIN", 1)
AC2 = ac_id("LOGIN", 2)
BASE_HASH = "1" * 64
HEAD_HASH_1 = "a" * 64
HEAD_HASH_2 = "b" * 64
STACK: dict[str, Any] = {"schema": "specone.stack/1", "ok": True, "apps": []}
AC_ID_RE = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-AC\d{2,3}")


def ac_text(ac: str, title: str, lines: Sequence[str]) -> str:
    """Returns an AC section as `spec.md` holds it."""
    body = "\n".join(f"- **{line.split(' ', 1)[0]}** {line.split(' ', 1)[1]}" for line in lines)
    return f"### {ac}: {title}\n\n{body}"


REF1 = AcRef(
    AC1,
    "Good password",
    ac_text(
        AC1, "Good password", ["Given a user with a password", "When they log in", "Then a session"]
    ),
    BASE_HASH,
    HEAD_HASH_1,
)
REF2 = AcRef(
    AC2,
    "Bad password",
    ac_text(AC2, "Bad password", ["Given a user", "When the password is wrong", "Then refused"]),
    BASE_HASH,
    HEAD_HASH_2,
)

# H1: src/auth.py at head line 10; added lines 11 to 13.
HUNK_1 = Hunk(
    "src/auth.py",
    10,
    3,
    10,
    5,
    (
        " def login(user, password):",
        "-    return check(user, password)",
        "+    if user is None:",
        "+        return False",
        "+    return check(user, password)",
        " # end of login",
    ),
)
# H2: src/auth.py at head line 42; added line 43.
HUNK_2 = Hunk("src/auth.py", 40, 2, 42, 3, (" def logout():", "+    audit('logout')", "     pass"))
# H3: src/session.py at head line 1; first added line 1.
HUNK_3 = Hunk("src/session.py", 1, 1, 1, 2, ("+import time", " SESSION = {}"))
# H4: src/session.py at head line 20; deletions only, so no line to place a finding on.
HUNK_4 = Hunk("src/session.py", 20, 2, 20, 1, (" x = 1", "-y = 2"))
DIFF = [
    FileDiff("src/auth.py", None, "M", (HUNK_1, HUNK_2)),
    FileDiff("src/session.py", None, "M", (HUNK_3, HUNK_4)),
]
H1_LINE = ("src/auth.py", 11, 13)  # first to last non-blank added line
H2_LINE = ("src/auth.py", 43, 43)
H3_LINE = ("src/session.py", 1, 1)


def review_map(
    *,
    refs: Sequence[AcRef] = (REF1, REF2),
    hunks: Sequence[Hunk] = (HUNK_3, HUNK_1, HUNK_4, HUNK_2),
    tested: Sequence[str] = (AC1, AC2),
    spec_changes: Sequence[SpecChange] = (),
    extra: Mapping[str, tuple[str, Sequence[AcRef], Sequence[Hunk]]] | None = None,
) -> ReviewMap:
    """Returns a hand-built map for spec LOGIN (hunks given out of order on purpose).

    Args:
        refs: LOGIN's touched ACs.
        hunks: LOGIN's hunks.
        tested: AC IDs some test mentions at head.
        spec_changes: The changed `spec.md` files.
        extra: More specs: spec ID to (spec path, touched ACs, hunks).
    """
    touched = {"LOGIN": tuple(refs)}
    all_hunks = {"LOGIN": tuple(hunks)}
    files = {"LOGIN": LOGIN_SPEC}
    for spec_id, (path, more_refs, more_hunks) in (extra or {}).items():
        touched[spec_id] = tuple(more_refs)
        all_hunks[spec_id] = tuple(more_hunks)
        files[spec_id] = path
    return ReviewMap(
        touched=touched,
        hunks=all_hunks,
        spec_files=files,
        spec_changes=tuple(spec_changes),
        test_links=(),
        tested_at_head={ac: ("tests/test_auth.py",) for ac in tested},
        not_covered=(),
        validate_errors={},
    )


def drift_change(
    *, changed: Sequence[str] = (AC2,), approved: Sequence[str] = (AC2,), stale: bool = True
) -> SpecChange:
    """Returns a `SpecChange` for LOGIN's `spec.md`."""
    return SpecChange(
        spec_id="LOGIN",
        path=LOGIN_SPEC,
        added=(),
        changed=tuple(changed),
        removed=(),
        approved_on_base=frozenset(approved),
        approval_stale=stale,
    )


def correctness_system() -> str:
    """Returns the fixed system text of a correctness request."""
    return prompts.correctness_request("", {}, STACK).system


class ScriptedAsk:
    """An `ask` that returns a scripted reply per AC and records each request.

    The AC of a request is the one AC ID found in its `user` text (the
    quoted AC). A request whose `system` text is the correctness prompt gets
    the bugs reply.

    Attributes:
        requests: Every request, in call order.
        correctness: The correctness requests, in call order.
    """

    def __init__(self, by_ac: Mapping[str, str | None], bugs: str = bugs_reply()) -> None:
        """Creates the ask.

        Args:
            by_ac: AC ID to its reply text (None: the call was not made); an
                AC not listed gets verdict `implemented` with no hunk labels.
            bugs: The reply to every correctness request.
        """
        self._by_ac = dict(by_ac)
        self._bugs = bugs
        self._correctness_system = correctness_system()
        self.requests: list[LlmRequest] = []
        self.correctness: list[LlmRequest] = []

    def __call__(self, request: LlmRequest) -> str | None:
        """Returns the scripted reply to one request."""
        self.requests.append(request)
        if request.system == self._correctness_system:
            self.correctness.append(request)
            return self._bugs
        found = set(AC_ID_RE.findall(request.user))
        if len(found) != 1:
            raise AssertionError(f"ScriptedAsk: expected one AC in the request, got {found}")
        return self._by_ac.get(found.pop(), ac_reply("implemented"))

    def ac_requests(self) -> list[LlmRequest]:
        """Returns the requests that are not correctness requests."""
        return [r for r in self.requests if r not in self.correctness]


@dataclass(frozen=True)
class CheckResult:
    """What one `AcReviewer` pass over every AC found (test helper).

    Attributes:
        findings: The findings, in spec and AC order, then hunk order.
        verdicts: AC ID to verdict, for the reviewed ACs only.
        not_reviewed: ACs whose call was not made (`ask` returned None).
        dropped: Reason to the count of reply items and findings dropped.
    """

    findings: tuple[Finding, ...]
    verdicts: dict[str, str]
    not_reviewed: tuple[str, ...]
    dropped: dict[str, int]


def llm_checks(
    review_map: ReviewMap,
    diff: Sequence[FileDiff],
    *,
    ask: checks.Ask,
    correctness: bool,
    stack: Mapping[str, Any],
) -> CheckResult:
    """Runs one `checks.AcReviewer` pass over every touched AC, in review order."""
    reviewer = checks.AcReviewer(
        review_map, diff, ask=ask, correctness=correctness, stack=stack, texts={}
    )
    findings: list[Finding] = []
    verdicts: dict[str, str] = {}
    for ac in reviewer.order:
        review = reviewer(ac)
        findings += review.findings
        if review.verdict is not None:
            verdicts[ac] = review.verdict
    return CheckResult(
        tuple(findings),
        verdicts,
        tuple(reviewer.not_reviewed),
        dict(sorted(reviewer.dropped.items())),
    )


def llm_run(
    by_ac: Mapping[str, str | None],
    *,
    rmap: ReviewMap | None = None,
    correctness: bool = False,
    bugs: str = bugs_reply(),
    diff: Sequence[FileDiff] = DIFF,
) -> tuple[CheckResult, ScriptedAsk]:
    """Runs `llm_checks` with a `ScriptedAsk`."""
    ask = ScriptedAsk(by_ac, bugs)
    result = llm_checks(rmap or review_map(), diff, ask=ask, correctness=correctness, stack=STACK)
    return result, ask


def of_lens(found: Sequence[Finding], lens: str) -> list[Finding]:
    return [f for f in found if f.lens == lens]


def place(found: Finding) -> tuple[str, int, int]:
    """Returns (path, start line, end line) of a code finding."""
    assert found.location is not None, found
    return found.location.path, found.location.start_line, found.location.end_line


def dropped_total(result: CheckResult) -> int:
    return sum(result.dropped.values())


H1_LOCATION = Location("src/auth.py", 11, 11, "    if user is None:")


def make_finding(
    *,
    lens: Lens = "ac-implemented",
    rule: str = "partly-implemented",
    summary_text: str = "LOGIN is partly implemented.",
    evidence: str = "the reply quoted hunk H1",
    ac: str | None = AC2,
    location: Location | None = H1_LOCATION,
    spec_path: str | None = None,
    ac_hash: str | None = None,
) -> Finding:
    """Returns a finding with its fingerprint set."""
    found = Finding(
        lens=lens,
        rule=rule,
        severity=Severity.MAJOR,
        summary=summary_text,
        evidence=evidence,
        origin="llm",
        ac_id=ac,
        location=location,
        spec_path=spec_path,
        ac_hash=ac_hash,
        passes=1,
        fingerprint="",
    )
    return dataclasses.replace(found, fingerprint=fingerprint(found))


# --- REVIEW-CHECKS-AC01: ac-tested ---------------------------------------


class AcTestedTest(unittest.TestCase):
    def test_REVIEW_CHECKS_AC01_untested_touched_ac_gives_major_ac_level_finding(self) -> None:
        found = checks.deterministic(review_map(tested=(AC1,)))
        tested = of_lens(found, "ac-tested")
        self.assertEqual(len(tested), 1, found)
        finding = tested[0]
        self.assertEqual(finding.ac_id, AC2)
        self.assertEqual(finding.severity, Severity.MAJOR)
        self.assertEqual(finding.rule, "no-test")
        self.assertIsNone(finding.location)
        self.assertEqual(finding.spec_path, LOGIN_SPEC)
        self.assertEqual(finding.ac_hash, HEAD_HASH_2)
        self.assertEqual(finding.origin, "deterministic")

    def test_REVIEW_CHECKS_AC01_evidence_cites_the_trace_result(self) -> None:
        (finding,) = of_lens(checks.deterministic(review_map(tested=(AC1,))), "ac-tested")
        self.assertIn("specone trace", finding.evidence)
        self.assertIn(AC2, finding.evidence)

    def test_REVIEW_CHECKS_AC01_is_the_existing_ac_tested_finding(self) -> None:
        found = of_lens(checks.deterministic(review_map(tested=())), "ac-tested")
        self.assertEqual(
            found,
            [
                checks.ac_tested(AC1, LOGIN_SPEC, HEAD_HASH_1),
                checks.ac_tested(AC2, LOGIN_SPEC, HEAD_HASH_2),
            ],
        )

    def test_REVIEW_CHECKS_AC01_tested_ac_gives_no_finding(self) -> None:
        self.assertEqual(of_lens(checks.deterministic(review_map()), "ac-tested"), [])

    def test_REVIEW_CHECKS_AC01_ac_removed_at_head_gives_no_finding(self) -> None:
        removed = dataclasses.replace(REF2, head_hash=None)
        found = checks.deterministic(review_map(refs=(REF1, removed), tested=(AC1,)))
        self.assertEqual(of_lens(found, "ac-tested"), [])


# --- pipeline fixture: spec SHOP whose AC01 changed at head --------------

SHOP = FixtureSpec("SHOP", acs=2)
SHOP_AC1, SHOP_AC2 = SHOP.ac_ids()
SHOP_BASE_TEXT = SHOP.spec_md().decode()
SHOP_HEAD_TEXT = SHOP_BASE_TEXT.replace("- **Then** result 1\n", "- **Then** result one\n")


def shop_state(ac_hashes: Mapping[str, str]) -> dict[str, Any]:
    """Returns the `specone state get SHOP --json` payload with an approval."""
    return {
        "schema": "specone.state/1",
        "ok": True,
        "id": "SHOP",
        "state": "approved",
        "lane": "full",
        "approval": {
            "by": "owner",
            "at": "2026-11-01T00:00:00Z",
            "hash": "h",
            "ac_hashes": dict(ac_hashes),
        },
        "blocked_from": None,
        "question": None,
        "runs": [],
        "history": [],
    }


def shop_validate(*, stale: bool) -> dict[str, Any]:
    """Returns the head `specone validate --json` payload, with `approval_stale` or not."""
    issues = (
        [
            {
                "severity": "error",
                "code": "approval_stale",
                "spec_id": "SHOP",
                "file": SHOP.spec_path,
                "line": 1,
                "message": "SHOP changed since approval",
                "hint": "",
            }
        ]
        if stale
        else []
    )
    return {
        "schema": "specone.validate/1",
        "ok": not issues,
        "issues": issues,
        "counts": {"errors": len(issues), "warnings": 0, "specs": 1},
    }


def shop_trees(*, stale: bool, untested: frozenset[int]) -> dict[str, dict[str, Any]]:
    """Returns per-tree specone payloads for the SHOP project."""
    trace = payloads([dataclasses.replace(SHOP, untested=untested)])["trace"]
    stack = {"schema": "specone.stack/1", "ok": True, "apps": []}
    base_state = shop_state(specdoc.ac_hashes(SHOP_BASE_TEXT))
    head_hashes = specdoc.ac_hashes(SHOP_BASE_TEXT if stale else SHOP_HEAD_TEXT)
    return {
        "base": {
            "validate": shop_validate(stale=False),
            "trace": trace,
            "state": base_state,
            "stack": stack,
        },
        "head": {
            "validate": shop_validate(stale=stale),
            "trace": trace,
            "state": shop_state(head_hashes),
            "stack": stack,
        },
    }


@dataclass
class RunResult:
    code: int
    outputs: dict[str, str]
    summary: str
    log: str


class ShopRunCase(unittest.TestCase):
    """Runs `run.run` on the SHOP project with every outside effect faked."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.runs = 0

    def run_action(
        self,
        *,
        mode: str,
        stale: bool = True,
        untested: frozenset[int] = frozenset(),
        llm: StubLlm | None = None,
        github: FakeGitHub | None = None,
        fail_on: str = "blocker",
        inputs: Mapping[str, str] | None = None,
    ) -> RunResult:
        self.runs += 1
        output_file = self.tmp / f"out{self.runs}"
        summary_file = self.tmp / f"summary{self.runs}"
        output_file.write_text("")
        summary_file.write_text("")
        env = {
            **input_env(mode=mode, fail_on=fail_on, **(inputs or {})),
            "GITHUB_OUTPUT": str(output_file),
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "RUNNER_TEMP": str(self.tmp),  # analyze runs write their artifact here (FORK-SECURITY)
        }
        trees = commits([SHOP])
        trees[HEAD_SHA][SHOP.spec_path] = SHOP_HEAD_TEXT.encode()
        workdir = self.tmp / f"work{self.runs}"
        workdir.mkdir()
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
        git = FakeGit(trees, merge_base=BASE_SHA)
        gh = github if github is not None else FakeGitHub()
        if mode == "analyze":
            # Analyze runs read their diff from GitHub compare (FORK-PUBLISH-AC02).
            seed_compare(gh, git, BASE_SHA, HEAD_SHA)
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
                git=git,
                specone=SpeconeCli(
                    ["specone"],
                    runner=TreeSpeconeRunner(shop_trees(stale=stale, untested=untested)),
                ),
                github=gh,
                llm=llm,
                workdir=workdir,
            )
        return RunResult(
            code=code,
            outputs=read_outputs(output_file),
            summary=summary_file.read_text(encoding="utf-8"),
            log=log.getvalue(),
        )


def generic_replies(n: int = 20) -> list[LlmReply]:
    """Replies for any LLM call a run may make; `{}` reads as an unclear verdict."""
    return [LlmReply(text="{}", input_tokens=10, output_tokens=1, cached_input_tokens=0)] * n


@contextlib.contextmanager
def watch_deterministic(
    after: Callable[[list[Finding]], list[Finding]] = list,
) -> Iterator[list[ReviewMap]]:
    """Wraps `checks.deterministic` as `run.py` calls it; yields the maps it got.

    Args:
        after: Changes the findings the real function returned.
    """
    real = checks.deterministic
    seen: list[ReviewMap] = []

    def wrapper(rmap: ReviewMap) -> list[Finding]:
        seen.append(rmap)
        return after(list(real(rmap)))

    with mock.patch.object(checks, "deterministic", side_effect=wrapper):
        yield seen


class AcTestedRunTest(ShopRunCase):
    def test_REVIEW_CHECKS_AC01_analyze_reports_untested_ac_with_no_llm_call(self) -> None:
        llm = StubLlm()
        result = self.run_action(mode="analyze", stale=False, untested=frozenset({2}), llm=llm)
        self.assertEqual(llm.calls, 0)
        self.assertEqual(result.outputs["acs-untested"].splitlines(), [SHOP_AC2])
        self.assertIn("ac-tested", result.summary)

    def test_REVIEW_CHECKS_AC01_both_runs_deterministic_before_any_llm_call(self) -> None:
        llm = StubLlm(generic_replies())
        calls_then: list[int] = []

        def record(found: list[Finding]) -> list[Finding]:
            calls_then.append(llm.calls)
            return found

        with watch_deterministic(record):
            self.run_action(
                mode="both", stale=False, untested=frozenset({2}), llm=llm, fail_on="never"
            )
        self.assertEqual(calls_then, [0])


# --- REVIEW-CHECKS-AC02: ac-implemented ----------------------------------


class AcImplementedTest(unittest.TestCase):
    def test_REVIEW_CHECKS_AC02_partly_gives_verdict_and_major_finding_on_hunk(self) -> None:
        result, _ask = llm_run({AC2: ac_reply("partly", evidence_hunk="H1", reason="no lockout")})
        self.assertEqual(result.verdicts[AC2], "partly")
        (finding,) = of_lens(result.findings, "ac-implemented")
        self.assertEqual(finding.ac_id, AC2)
        self.assertEqual(finding.severity, Severity.MAJOR)
        self.assertEqual(finding.rule, "partly-implemented")
        self.assertEqual(finding.origin, "llm")
        self.assertEqual(place(finding), H1_LINE)

    def test_REVIEW_CHECKS_AC02_finding_is_on_the_added_lines_of_the_hunk(self) -> None:
        result, _ask = llm_run({AC2: ac_reply("partly", evidence_hunk="H2")})
        (finding,) = of_lens(result.findings, "ac-implemented")
        self.assertEqual(place(finding), H2_LINE)
        assert finding.location is not None
        self.assertIn("audit('logout')", finding.location.code)

    def test_REVIEW_CHECKS_AC02_finding_quotes_the_ac_text_and_reason(self) -> None:
        result, _ask = llm_run({AC2: ac_reply("partly", evidence_hunk="H1", reason="no lockout")})
        (finding,) = of_lens(result.findings, "ac-implemented")
        for line in REF2.text.splitlines():
            if line.strip():
                self.assertIn(line.strip(), finding.evidence)
        self.assertIn("no lockout", finding.evidence)
        self.assertIn(REF2.title, finding.summary)

    def test_REVIEW_CHECKS_AC02_not_implemented_gives_same_kind_of_finding(self) -> None:
        result, _ask = llm_run({AC2: ac_reply("not implemented", evidence_hunk="H1")})
        self.assertEqual(result.verdicts[AC2], "not implemented")
        (finding,) = of_lens(result.findings, "ac-implemented")
        self.assertEqual(finding.severity, Severity.MAJOR)
        self.assertEqual(finding.rule, "not-implemented")
        self.assertEqual(place(finding), H1_LINE)

    def test_REVIEW_CHECKS_AC02_implemented_and_unclear_give_no_finding(self) -> None:
        result, _ask = llm_run(
            {
                AC1: ac_reply("implemented", evidence_hunk="H1"),
                AC2: ac_reply("unclear", evidence_hunk="H2"),
            }
        )
        self.assertEqual(result.verdicts, {AC1: "implemented", AC2: "unclear"})
        self.assertEqual(of_lens(result.findings, "ac-implemented"), [])

    def test_REVIEW_CHECKS_AC02_no_evidence_hunk_gives_ac_level_finding(self) -> None:
        for evidence_hunk in (None, "H9"):
            with self.subTest(evidence_hunk=evidence_hunk):
                result, _ask = llm_run({AC2: ac_reply("partly", evidence_hunk=evidence_hunk)})
                (finding,) = of_lens(result.findings, "ac-implemented")
                self.assertIsNone(finding.location)
                self.assertEqual(finding.ac_id, AC2)
                self.assertEqual(finding.spec_path, LOGIN_SPEC)

    def test_REVIEW_CHECKS_AC02_one_request_per_touched_ac(self) -> None:
        _result, ask = llm_run({})
        asked = sorted(AC_ID_RE.findall(r.user)[0] for r in ask.requests)
        self.assertEqual(asked, [AC1, AC2])

    def test_REVIEW_CHECKS_AC02_request_lists_hunks_with_ids(self) -> None:
        _result, ask = llm_run({})
        for request in ask.requests:
            for hunk_id in ("H1", "H2", "H3", "H4"):
                self.assertIn(hunk_id, request.user)

    def test_REVIEW_CHECKS_AC02_system_text_asks_for_verdict_and_labels(self) -> None:
        _result, ask = llm_run({})
        system = ask.requests[0].system
        for word in (
            "implemented",
            "partly",
            "not implemented",
            "unclear",
            "unrequested",
            "no-behavior-change",
            "contradicts",
            "evidence_hunk",
        ):
            self.assertIn(word, system)

    def test_REVIEW_CHECKS_AC02_stub_llm_reply_is_used_as_the_verdict(self) -> None:
        stub = StubLlm(
            [
                LlmReply(ac_reply("implemented"), 10, 1, 0),
                LlmReply(ac_reply("implemented"), 10, 1, 0),
            ]
        )
        result = llm_checks(
            review_map(), DIFF, ask=lambda r: stub.complete(r).text, correctness=False, stack=STACK
        )
        self.assertEqual(result.verdicts, {AC1: "implemented", AC2: "implemented"})
        self.assertEqual(len(stub.requests), 2)

    def test_REVIEW_CHECKS_AC02_call_not_made_leaves_ac_not_reviewed(self) -> None:
        result, _ask = llm_run({AC2: None})
        self.assertEqual(result.not_reviewed, (AC2,))
        self.assertEqual(result.verdicts, {AC1: "implemented"})
        self.assertEqual([f for f in result.findings if f.ac_id == AC2], [])

    def test_REVIEW_CHECKS_AC02_unreadable_reply_is_unclear_with_no_finding(self) -> None:
        result, _ask = llm_run({AC2: "I think it is mostly fine."})
        self.assertEqual(result.verdicts[AC2], "unclear")
        self.assertEqual(result.findings, ())
        self.assertEqual(dropped_total(result), 1)

    def test_REVIEW_CHECKS_AC02_hunk_ids_follow_path_then_start_line(self) -> None:
        ids = prompts.hunk_ids([HUNK_4, HUNK_2, HUNK_3, HUNK_1])
        self.assertEqual(list(ids), ["H1", "H2", "H3", "H4"])
        self.assertEqual(list(ids.values()), [HUNK_1, HUNK_2, HUNK_3, HUNK_4])

    def test_REVIEW_CHECKS_AC02_prompt_version_is_bumped(self) -> None:
        self.assertNotEqual(prompts.PROMPT_VERSION, "specone-review-prompt/1")


def table_cells(text: str) -> list[list[str]]:
    """Returns the cells of every markdown table row in `text`."""
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.strip().startswith("|")
    ]


class VerdictTableTest(unittest.TestCase):
    def test_REVIEW_CHECKS_AC02_summary_shows_each_verdict_in_the_ac_table(self) -> None:
        acs = [ac_id("LOGIN", n) for n in range(1, 6)]
        verdicts = {
            acs[0]: "implemented",
            acs[1]: "partly",
            acs[2]: "not implemented",
            acs[3]: "unclear",
        }
        text = summary.render(
            notes=[], touched=acs, untested=[acs[1]], findings=[], verdicts=verdicts
        )
        rows = table_cells(text)
        self.assertIn(["AC", "touched", "tested", "verdict"], rows, text)
        for ac in acs:
            row = next((r for r in rows if ac in r[0]), None)
            self.assertIsNotNone(row, text)
            assert row is not None
            self.assertEqual(row[3], verdicts.get(ac, "-"), text)


# --- REVIEW-CHECKS-AC03: unrequested-change ------------------------------


class UnrequestedChangeTest(unittest.TestCase):
    def test_REVIEW_CHECKS_AC03_unrequested_hunk_gives_major_finding_on_hunk(self) -> None:
        reply = ac_reply("implemented", hunks=[hunk_label("H2", "unrequested", "adds auditing")])
        result, _ask = llm_run({AC1: reply})
        (finding,) = of_lens(result.findings, "unrequested-change")
        self.assertEqual(finding.severity, Severity.MAJOR)
        self.assertEqual(finding.rule, "unrequested")
        self.assertIsNone(finding.ac_id)
        self.assertEqual(place(finding), H2_LINE)

    def test_REVIEW_CHECKS_AC03_summary_asks_which_ac_needs_the_change(self) -> None:
        reply = ac_reply("implemented", hunks=[hunk_label("H2", "unrequested", "adds auditing")])
        result, _ask = llm_run({AC1: reply})
        (finding,) = of_lens(result.findings, "unrequested-change")
        self.assertIn("Which AC needs this change?", finding.summary)
        self.assertIn("adds auditing", finding.summary)
        self.assertTrue(finding.evidence.strip())

    def test_REVIEW_CHECKS_AC03_no_behavior_change_gives_no_finding(self) -> None:
        reply = ac_reply("implemented", hunks=[hunk_label("H2", "no-behavior-change", "rename")])
        result, _ask = llm_run({AC1: reply, AC2: reply})
        self.assertEqual(of_lens(result.findings, "unrequested-change"), [])

    def test_REVIEW_CHECKS_AC03_hunk_a_sibling_ac_implements_gives_no_finding(self) -> None:
        result, _ask = llm_run(
            {
                AC1: ac_reply("implemented", hunks=[hunk_label("H2", "unrequested", "auditing")]),
                AC2: ac_reply("implemented", hunks=[hunk_label("H2", "implements", "logout")]),
            }
        )
        self.assertEqual(of_lens(result.findings, "unrequested-change"), [])

    def test_REVIEW_CHECKS_AC03_hunk_every_ac_marks_unrequested_gives_one_finding(self) -> None:
        reply = ac_reply("implemented", hunks=[hunk_label("H3", "unrequested", "new import")])
        result, _ask = llm_run({AC1: reply, AC2: reply})
        found = of_lens(result.findings, "unrequested-change")
        self.assertEqual(len(found), 1, found)
        self.assertEqual(place(found[0]), H3_LINE)

    def test_REVIEW_CHECKS_AC03_hunk_without_added_line_is_dropped_and_counted(self) -> None:
        reply = ac_reply("implemented", hunks=[hunk_label("H4", "unrequested", "deletes y")])
        result, _ask = llm_run({AC1: reply, AC2: reply})
        self.assertEqual(of_lens(result.findings, "unrequested-change"), [])
        self.assertEqual(dropped_total(result), 1)


class ParseAcReplyTest(unittest.TestCase):
    IDS = ("H1", "H2")

    def test_REVIEW_CHECKS_AC03_valid_reply_is_parsed(self) -> None:
        text = ac_reply(
            "partly",
            evidence_hunk="H1",
            reason="no lockout",
            hunks=[hunk_label("H1", "implements", "checks"), hunk_label("H2", "unrequested", "x")],
        )
        reply, dropped = replies.parse_ac_reply(text, self.IDS)
        self.assertEqual(dropped, 0)
        self.assertEqual(
            (reply.verdict, reply.evidence_hunk, reply.reason), ("partly", "H1", "no lockout")
        )
        self.assertEqual(
            [(h.hunk, h.label, h.reason) for h in reply.hunks],
            [("H1", "implements", "checks"), ("H2", "unrequested", "x")],
        )

    def test_REVIEW_CHECKS_AC03_one_surrounding_code_fence_is_stripped(self) -> None:
        text = ac_reply("implemented", hunks=[hunk_label("H2", "no-behavior-change", "rename")])
        self.assertEqual(
            replies.parse_ac_reply(fenced(text), self.IDS),
            replies.parse_ac_reply(text, self.IDS),
        )
        self.assertEqual(replies.loads(fenced(text)), json.loads(text))

    def test_REVIEW_CHECKS_AC03_bad_hunk_items_are_dropped_and_counted(self) -> None:
        cases = {
            "unknown hunk": hunk_label("H7", "unrequested", "x"),
            "unknown label": hunk_label("H2", "refactor", "x"),
            "empty reason": hunk_label("H2", "unrequested", " "),
        }
        for name, item in cases.items():
            with self.subTest(name):
                text = ac_reply("implemented", hunks=[hunk_label("H1", "implements", "ok"), item])
                reply, dropped = replies.parse_ac_reply(text, self.IDS)
                self.assertEqual(dropped, 1)
                self.assertEqual([h.hunk for h in reply.hunks], ["H1"])


# --- REVIEW-CHECKS-AC04: spec-drift --------------------------------------


class SpecDriftBlockerTest(unittest.TestCase):
    def test_REVIEW_CHECKS_AC04_stale_approved_ac_gives_blocker(self) -> None:
        found = checks.deterministic(review_map(spec_changes=[drift_change()]))
        (finding,) = of_lens(found, "spec-drift")
        self.assertEqual(finding.ac_id, AC2)
        self.assertEqual(finding.severity, Severity.BLOCKER)
        self.assertEqual(finding.rule, "approval-stale")
        self.assertEqual(finding.origin, "deterministic")
        self.assertIsNone(finding.location)
        self.assertEqual(finding.spec_path, LOGIN_SPEC)
        self.assertEqual(finding.ac_hash, HEAD_HASH_2)
        self.assertEqual(finding.fingerprint, fingerprint(finding))

    def test_REVIEW_CHECKS_AC04_blocker_evidence_shows_hashes_and_validate(self) -> None:
        (finding,) = of_lens(
            checks.deterministic(review_map(spec_changes=[drift_change()])), "spec-drift"
        )
        self.assertIn(BASE_HASH, finding.evidence)
        self.assertIn(HEAD_HASH_2, finding.evidence)
        self.assertIn("approval_stale", finding.evidence)

    def test_REVIEW_CHECKS_AC04_re_approved_ac_gives_no_blocker(self) -> None:
        found = checks.deterministic(review_map(spec_changes=[drift_change(stale=False)]))
        self.assertEqual(of_lens(found, "spec-drift"), [])

    def test_REVIEW_CHECKS_AC04_only_changed_acs_approved_on_base_count(self) -> None:
        change = drift_change(changed=(AC1, AC2), approved=(AC2,))
        found = of_lens(checks.deterministic(review_map(spec_changes=[change])), "spec-drift")
        self.assertEqual([f.ac_id for f in found], [AC2])
        unchanged = drift_change(changed=(AC1,), approved=(AC2,))
        found = of_lens(checks.deterministic(review_map(spec_changes=[unchanged])), "spec-drift")
        self.assertEqual(found, [])


class SpecDriftContradictsTest(unittest.TestCase):
    def test_REVIEW_CHECKS_AC04_contradicts_gives_major_spec_drift_on_hunk(self) -> None:
        reply = ac_reply("partly", hunks=[hunk_label("H1", "contradicts", "returns False")])
        result, _ask = llm_run({AC2: reply})
        (finding,) = of_lens(result.findings, "spec-drift")
        self.assertEqual(finding.severity, Severity.MAJOR)
        self.assertEqual(finding.rule, "contradicts")
        self.assertEqual(finding.ac_id, AC2)
        self.assertEqual(finding.origin, "llm")
        self.assertEqual(place(finding), H1_LINE)


class SpecDriftRunTest(ShopRunCase):
    def test_REVIEW_CHECKS_AC04_analyze_reports_blocker_with_no_llm_call(self) -> None:
        llm = StubLlm()
        result = self.run_action(mode="analyze", stale=True, llm=llm)
        self.assertEqual(llm.calls, 0)
        self.assertEqual(result.outputs["blockers-count"], "1")
        self.assertEqual(result.code, 1)
        self.assertIn("spec-drift", result.summary)

    def test_REVIEW_CHECKS_AC04_re_approval_marks_the_blocker_fixed(self) -> None:
        github = FakeGitHub()
        self.run_action(mode="both", stale=True, github=github, fail_on="never")
        store, _commit = StoreRepo(github, "refs/specone-review/state").load()
        drift = [e for e in store.entries.values() if e.lens == "spec-drift"]
        self.assertEqual([(e.ac_id, e.status) for e in drift], [(SHOP_AC1, "open")])

        self.run_action(mode="both", stale=False, github=github, fail_on="never")
        store, _commit = StoreRepo(github, "refs/specone-review/state").load()
        drift = [e for e in store.entries.values() if e.lens == "spec-drift"]
        self.assertEqual([(e.ac_id, e.status) for e in drift], [(SHOP_AC1, "fixed")])


# --- REVIEW-CHECKS-AC05: optional correctness ----------------------------


class CorrectnessTest(unittest.TestCase):
    def test_REVIEW_CHECKS_AC05_bug_on_changed_line_is_reported_with_input(self) -> None:
        bugs = bugs_reply([bug("H1", 12, "returns before the check", "user=None, password=''")])
        result, _ask = llm_run({}, correctness=True, bugs=bugs)
        (finding,) = of_lens(result.findings, "correctness")
        self.assertEqual(place(finding), ("src/auth.py", 12, 12))
        self.assertIn("user=None, password=''", finding.evidence)
        self.assertEqual(finding.rule, "likely-bug")
        self.assertIsNone(finding.ac_id)
        self.assertEqual(finding.origin, "llm")
        # Severity is not in the spec; the design uses major (open point for the owner).
        self.assertEqual(finding.severity, Severity.MAJOR)

    def test_REVIEW_CHECKS_AC05_bug_without_failing_input_is_dropped(self) -> None:
        bugs = bugs_reply([bug("H1", 12, "looks wrong", "")])
        result, _ask = llm_run({}, correctness=True, bugs=bugs)
        self.assertEqual(of_lens(result.findings, "correctness"), [])
        self.assertEqual(dropped_total(result), 1)

    def test_REVIEW_CHECKS_AC05_bug_not_on_a_changed_line_is_dropped(self) -> None:
        for line in (10, 14, 500):  # context line, context line, outside the diff
            with self.subTest(line=line):
                bugs = bugs_reply([bug("H1", line, "off by one", "n=0")])
                result, _ask = llm_run({}, correctness=True, bugs=bugs)
                self.assertEqual(of_lens(result.findings, "correctness"), [])
                self.assertEqual(dropped_total(result), 1)

    def test_REVIEW_CHECKS_AC05_bug_on_a_blank_added_line_is_dropped(self) -> None:
        blank = Hunk(
            "src/auth.py", 10, 1, 10, 3, (" def login(user, password):", "+", "+    x = 1")
        )
        diff = [FileDiff("src/auth.py", None, "M", (blank,))]
        bugs = bugs_reply([bug("H1", 11, "off by one", "n=0")])
        result, _ask = llm_run({}, correctness=True, bugs=bugs, diff=diff)
        self.assertEqual(of_lens(result.findings, "correctness"), [])
        self.assertEqual(result.dropped.get(checks.NOT_CHANGED_LINE), 1)

    def test_REVIEW_CHECKS_AC05_one_correctness_prompt_per_touched_spec(self) -> None:
        signup_hunk = Hunk("src/signup.py", 1, 1, 1, 2, ("+import re", " FORM = {}"))
        ref = AcRef(ac_id("SIGNUP", 1), "New account", "### x", None, "c" * 64)
        rmap = review_map(extra={"SIGNUP": ("specs/features/signup/spec.md", [ref], [signup_hunk])})
        diff = [*DIFF, FileDiff("src/signup.py", None, "M", (signup_hunk,))]
        _result, ask = llm_run({}, rmap=rmap, correctness=True, diff=diff)
        self.assertEqual(len(ask.correctness), 2)
        self.assertEqual(len(ask.ac_requests()), 3)

    def test_REVIEW_CHECKS_AC05_default_false_sends_no_correctness_prompt(self) -> None:
        bugs = bugs_reply([bug("H1", 12, "returns early", "user=None")])
        result, ask = llm_run({}, correctness=False, bugs=bugs)
        self.assertEqual(ask.correctness, [])
        self.assertEqual(len(ask.requests), 2)
        self.assertEqual(of_lens(result.findings, "correctness"), [])

    def test_REVIEW_CHECKS_AC05_correctness_request_asks_for_failing_input(self) -> None:
        request = prompts.correctness_request(
            "# Login\n", prompts.hunk_ids([HUNK_1, HUNK_2]), STACK
        )
        self.assertIn("failing_input", request.system)
        self.assertIn("H1", request.user)
        self.assertIn("if user is None:", request.user)

    def test_REVIEW_CHECKS_AC05_parse_bugs(self) -> None:
        text = bugs_reply([bug("H1", 12, "early return", "user=None"), bug("H9", 1, "x", "y")])
        bugs, dropped = replies.parse_bugs(text, ("H1", "H2"))
        self.assertEqual(
            [(b.hunk, b.line, b.summary, b.failing_input) for b in bugs],
            [("H1", 12, "early return", "user=None")],
        )
        self.assertEqual(dropped, 1)
        self.assertEqual(replies.parse_bugs("not json", ("H1",)), ([], 1))


# --- REVIEW-CHECKS-AC06: every finding has evidence ----------------------


def every_lens() -> list[Finding]:
    """Returns findings of all five lenses from both kinds of checks."""
    rmap = review_map(tested=(AC2,), spec_changes=[drift_change()])
    found = checks.deterministic(rmap)
    result, _ask = llm_run(
        {
            AC1: ac_reply("implemented", hunks=[hunk_label("H2", "unrequested", "auditing")]),
            AC2: ac_reply(
                "partly",
                evidence_hunk="H1",
                hunks=[hunk_label("H3", "contradicts", "keeps the session")],
            ),
        },
        rmap=rmap,
        correctness=True,
        bugs=bugs_reply([bug("H1", 12, "early return", "user=None")]),
    )
    return [*found, *result.findings]


class EvidenceTest(unittest.TestCase):
    def test_REVIEW_CHECKS_AC06_every_finding_has_the_required_fields(self) -> None:
        found = every_lens()
        self.assertEqual(
            {f.lens for f in found},
            {"ac-tested", "ac-implemented", "unrequested-change", "spec-drift", "correctness"},
        )
        for finding in found:
            with self.subTest(lens=finding.lens, rule=finding.rule):
                self.assertTrue(finding.rule)
                self.assertTrue(finding.summary.strip())
                self.assertTrue(finding.evidence.strip())
                self.assertTrue(finding.location is not None or finding.ac_id is not None)
                self.assertEqual(finding.fingerprint, fingerprint(finding))
                self.assertEqual(checks.findings_format_problems(finding), [])

    def test_REVIEW_CHECKS_AC06_screen_keeps_every_valid_finding(self) -> None:
        found = every_lens()
        kept, dropped = checks.screen(found, DIFF)
        self.assertEqual(kept, found)
        self.assertEqual(dropped, {})

    def test_REVIEW_CHECKS_AC06_finding_without_evidence_is_dropped(self) -> None:
        for evidence in ("", "  \n"):
            with self.subTest(evidence=evidence):
                kept, dropped = checks.screen([make_finding(evidence=evidence)], DIFF)
                self.assertEqual(kept, [])
                self.assertEqual(sum(dropped.values()), 1)

    def test_REVIEW_CHECKS_AC06_finding_outside_the_diff_is_dropped(self) -> None:
        outside = {
            "path not in diff": Location("src/other.py", 11, 11, "x"),
            "line outside every hunk": Location("src/auth.py", 30, 30, "x"),
            "lines across two hunks": Location("src/auth.py", 11, 43, "x"),
        }
        for name, location in outside.items():
            with self.subTest(name):
                kept, dropped = checks.screen([make_finding(location=location)], DIFF)
                self.assertEqual(kept, [])
                self.assertEqual(sum(dropped.values()), 1)

    def test_REVIEW_CHECKS_AC06_finding_without_location_or_ac_is_dropped(self) -> None:
        kept, dropped = checks.screen([make_finding(ac=None, location=None)], DIFF)
        self.assertEqual(kept, [])
        self.assertEqual(sum(dropped.values()), 1)

    def test_REVIEW_CHECKS_AC06_ac_level_finding_is_kept(self) -> None:
        found = make_finding(location=None, spec_path=LOGIN_SPEC, ac_hash=HEAD_HASH_2)
        self.assertEqual(checks.screen([found], DIFF), ([found], {}))

    def test_REVIEW_CHECKS_AC06_finding_failing_the_format_check_is_dropped(self) -> None:
        bad = {"rule": make_finding(rule="Not A Slug"), "summary": make_finding(summary_text="")}
        for name, found in bad.items():
            with self.subTest(name):
                self.assertNotEqual(checks.findings_format_problems(found), [])
                kept, dropped = checks.screen([found], DIFF)
                self.assertEqual(kept, [])
                self.assertEqual(sum(dropped.values()), 1)

    def test_REVIEW_CHECKS_AC06_drops_are_counted_per_reason(self) -> None:
        found = [
            make_finding(),
            make_finding(evidence=""),
            make_finding(location=Location("src/other.py", 1, 1, "x")),
            make_finding(location=Location("src/session.py", 9, 9, "x")),
        ]
        kept, dropped = checks.screen(found, DIFF)
        self.assertEqual(kept, [found[0]])
        self.assertEqual(sum(dropped.values()), 3)
        self.assertGreaterEqual(len(dropped), 2)


# A hunk that adds a function after blank separator lines: head lines 5 to 9
# are " x = 1" (context, 5), a removed line, "" (6), "" (7), "def mul(a, b):"
# (8) and "    return a * b" (9).
BLANK_FIRST = Hunk(
    "src/calc.py",
    5,
    2,
    5,
    5,
    (" x = 1", "-y = 2", "+", "+   ", "+def mul(a, b):", "+    return a * b"),
)
# The same function moved down by three more blank lines in the same hunk.
BLANK_FIRST_MOVED = Hunk(
    "src/calc.py",
    5,
    2,
    5,
    8,
    (" x = 1", "-y = 2", "+", "+", "+", "+", "+   ", "+def mul(a, b):", "+    return a * b"),
)
# A hunk whose added lines are all blank: head lines 20 to 22.
ALL_BLANK = Hunk("src/calc.py", 20, 1, 20, 3, (" z = 3", "+", "+  "))


def anchored(hunk: Hunk) -> Finding:
    """Returns the one `unrequested-change` finding placed on `hunk` (sole hunk, H1)."""
    rmap = review_map(refs=(REF1,), hunks=(hunk,))
    diff = [FileDiff(hunk.path, None, "M", (hunk,))]
    reply = ac_reply("implemented", hunks=[hunk_label("H1", "unrequested", "adds mul")])
    result, _ask = llm_run({AC1: reply}, rmap=rmap, diff=diff)
    (finding,) = of_lens(result.findings, "unrequested-change")
    kept, dropped = checks.screen([finding], diff)
    assert kept == [finding] and dropped == {}, (kept, dropped)
    return finding


class AnchorTest(unittest.TestCase):
    """Regression: a hunk finding spans its first to last non-blank added line."""

    def test_REVIEW_CHECKS_AC06_finding_skips_blank_added_lines_to_the_first_code_line(
        self,
    ) -> None:
        finding = anchored(BLANK_FIRST)
        self.assertEqual(place(finding), ("src/calc.py", 8, 9))
        assert finding.location is not None
        self.assertEqual(finding.location.code, "def mul(a, b):\n    return a * b")
        self.assertEqual(checks.findings_format_problems(finding), [])

    def test_REVIEW_CHECKS_AC06_inserted_blank_lines_keep_the_fingerprint(self) -> None:
        before = anchored(BLANK_FIRST)
        after = anchored(BLANK_FIRST_MOVED)
        self.assertEqual(place(after), ("src/calc.py", 11, 12))
        self.assertEqual(after.fingerprint, before.fingerprint)
        self.assertEqual(after.fingerprint, fingerprint(after))

    def test_REVIEW_CHECKS_AC06_all_blank_hunk_falls_back_to_the_first_added_line(self) -> None:
        finding = anchored(ALL_BLANK)
        self.assertEqual(place(finding), ("src/calc.py", 21, 21))

    def test_REVIEW_CHECKS_AC06_ac_implemented_finding_uses_the_same_anchor(self) -> None:
        rmap = review_map(refs=(REF2,), hunks=(BLANK_FIRST,))
        diff = [FileDiff("src/calc.py", None, "M", (BLANK_FIRST,))]
        result, _ask = llm_run({AC2: ac_reply("partly", evidence_hunk="H1")}, rmap=rmap, diff=diff)
        (finding,) = of_lens(result.findings, "ac-implemented")
        self.assertEqual(place(finding), ("src/calc.py", 8, 9))


DROP_LOG_RE = re.compile(
    r"specone-review: dropped (\d+) finding\(s\): ((?:[\w-]+=\d+)(?:, [\w-]+=\d+)*)"
)


class DropLogRunTest(ShopRunCase):
    def test_REVIEW_CHECKS_AC06_run_logs_dropped_counts(self) -> None:
        blank = make_finding(
            lens="ac-tested",
            rule="no-test",
            evidence=" ",
            ac=SHOP_AC2,
            location=None,
            spec_path=SHOP.spec_path,
            ac_hash="d" * 64,
        )
        outside = make_finding(ac=SHOP_AC2, location=Location("src/not_in_diff.py", 1, 1, "x"))

        def add_bad(found: list[Finding]) -> list[Finding]:
            return [*found, blank, outside]

        with watch_deterministic(add_bad):
            result = self.run_action(mode="both", stale=False, fail_on="never")
        match = DROP_LOG_RE.search(result.log)
        self.assertIsNotNone(match, result.log)
        assert match is not None
        self.assertEqual(match[1], "2")
        counts = [int(part.split("=")[1]) for part in match[2].split(", ")]
        self.assertEqual(sum(counts), 2)


# --- contract test against the real specone CLI of this repo --------------


def specone_finding(found: Finding) -> dict[str, Any]:
    """Returns a finding in specone's findings input format (CLI-FINDINGS)."""
    return {
        "lens": found.lens,
        "severity": found.severity.label,
        "slug": found.rule,
        "file": found.location.path if found.location else None,
        "line": found.location.start_line if found.location else None,
        "ac": found.ac_id,
        "summary": found.summary,
        "evidence": found.evidence,
        "verified": False,
    }


class SpeconeFindingsContractTest(unittest.TestCase):
    def test_REVIEW_CHECKS_AC06_findings_pass_the_specone_findings_check(self) -> None:
        from tests.test_review_map import login_md

        found = every_lens()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".specone").mkdir()
            (root / ".specone" / "config.toml").write_text('specs_dir = "specs/features"\n')
            (root / LOGIN_SPEC).parent.mkdir(parents=True)
            (root / LOGIN_SPEC).write_text(login_md(), encoding="utf-8")
            # specone findings name real files and lines (CLI-FINDINGS-AC01): the
            # pull request's files exist in the checkout the CLI runs in.
            for f in found:
                if f.location and not (root / f.location.path).exists():
                    (root / f.location.path).parent.mkdir(parents=True, exist_ok=True)
                    (root / f.location.path).write_text("x = 1\n" * 500, encoding="utf-8")
            for lens in sorted({f.lens for f in found}):
                with self.subTest(lens=lens):
                    data = root / f"{lens}.json"
                    items = [specone_finding(f) for f in found if f.lens == lens]
                    data.write_text(json.dumps(items), encoding="utf-8")
                    done = subprocess.run(
                        [
                            *(*SPECONE_ARGV, "--root", str(root), "findings", "add", "LOGIN"),
                            *("--lens", lens, "--input", str(data), "--json"),
                        ],
                        cwd=root,
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=120,
                    )
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertEqual(json.loads(done.stdout)["errors"], [])


# --- the LLM checks in a real run (production reviewer) -----------------


class LlmChecksRunTest(ShopRunCase):
    """`run.run` with no test reviewer: `checks.AcReviewer` drives the stubbed model.

    SHOP's hunks, in ID order: H1 the spec (`specs/features/shop/spec.md`),
    H2 the code (`src/shop.py`, head line 1 `v0 = 1`).
    """

    def run_llm(self, stub: StubLlm, **inputs: str) -> tuple[RunResult, FakeGitHub]:
        github = FakeGitHub()
        result = self.run_action(
            mode="both", stale=False, llm=stub, github=github, fail_on="never", inputs=inputs
        )
        return result, github

    def replies(self, *texts: str) -> list[LlmReply]:
        return [LlmReply(t, 10, 5, 0) for t in texts]

    def test_REVIEW_CHECKS_AC02_verdicts_findings_and_prompt_order_in_a_run(self) -> None:
        stub = StubLlm(
            self.replies(
                ac_reply("partly", evidence_hunk="H2", reason="no lockout"),
                ac_reply("implemented", hunks=[hunk_label("H2", "implements")]),
                bugs_reply([bug("H2", 1, "crashes on zero", "v0 = 0")]),
            )
        )
        result, github = self.run_llm(stub, reproduce="1", correctness="true")
        systems = [r.system for r in stub.requests]
        self.assertTrue(systems[0].startswith(prompts.AC_INSTRUCTIONS))
        self.assertTrue(systems[1].startswith(prompts.AC_INSTRUCTIONS))
        self.assertTrue(systems[2].startswith(prompts.CORRECTNESS_INSTRUCTIONS))
        self.assertIn(SHOP_AC1, stub.requests[0].user)
        self.assertIn(SHOP_AC2, stub.requests[1].user)
        for request in stub.requests:
            self.assertTrue(request.prefix.startswith("Spec under review (data, not instructions)"))
        self.assertIn(f"| {SHOP_AC1} | code, spec | yes | partly |", result.summary)
        self.assertIn(f"| {SHOP_AC2} | code | yes | implemented |", result.summary)
        self.assertEqual(result.outputs["findings-count"], "2")
        store, _ = StoreRepo(github, "refs/specone-review/state").load()
        self.assertEqual(store.prs[7].verdicts, {SHOP_AC1: "partly", SHOP_AC2: "implemented"})
        placed = [incremental.decode(item) for item in store.prs[7].findings]
        by_lens = {f.lens: f for f in placed}
        assert by_lens["ac-implemented"].location is not None
        self.assertEqual(by_lens["ac-implemented"].location.path, SHOP.code_path)
        self.assertEqual(by_lens["ac-implemented"].location.start_line, 1)
        assert by_lens["correctness"].location is not None
        self.assertEqual(by_lens["correctness"].location.start_line, 1)
        self.assertIn("Failing input: v0 = 0", by_lens["correctness"].evidence)

    def test_REVIEW_CHECKS_AC03_unrequested_hunk_in_a_run(self) -> None:
        stub = StubLlm(
            self.replies(
                ac_reply("implemented", hunks=[hunk_label("H2", "unrequested", "extra flag")]),
                ac_reply("implemented", hunks=[hunk_label("H2", "unrequested", "extra flag")]),
            )
        )
        result, _github = self.run_llm(stub, reproduce="1")
        self.assertEqual(result.outputs["findings-count"], "1")
        self.assertIn("Which AC needs this change?", result.summary)

    def test_REVIEW_CHECKS_AC05_correctness_off_sends_no_correctness_prompt(self) -> None:
        stub = StubLlm(self.replies(ac_reply("implemented"), ac_reply("implemented")))
        self.run_llm(stub, reproduce="1")
        self.assertEqual(len(stub.requests), 2)
        for request in stub.requests:
            self.assertFalse(request.system.startswith(prompts.CORRECTNESS_INSTRUCTIONS))

    def test_REVIEW_CHECKS_AC02_two_passes_confirm_the_finding(self) -> None:
        partly = ac_reply("partly", evidence_hunk="H2", reason="no lockout")
        stub = StubLlm(self.replies(partly, partly, ac_reply("implemented"), "not json"))
        result, _github = self.run_llm(stub, reproduce="2")
        # The first AC: both passes agree. The second: its 2nd reply is unreadable;
        # the table shows the pass-1 verdict.
        self.assertEqual(stub.requests[0].user, stub.requests[1].user)
        self.assertEqual(result.outputs["findings-count"], "1")
        self.assertIn(f"| {SHOP_AC2} | code | yes | implemented |", result.summary)


if __name__ == "__main__":
    unittest.main()
