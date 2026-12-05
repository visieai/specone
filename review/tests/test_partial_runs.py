"""Tests for LLM errors, GitHub rate limits and very large pull requests (spec: PARTIAL-RUNS).

Every test names the AC it covers. Outside effects go through fakes only:
`StubLlm` for the LLM, `FakeGitHub` for GitHub, `FakeGit` for git and
`FakeSpeconeRunner` for the specone CLI; `HttpGitHub` and `llm.post_json` run
against a replaced `urllib.request.urlopen`. Every wait goes through an
injected `sleep` that records the seconds, so no test sleeps.

Contract these tests fix beyond `review/ARCHITECTURE.md` and the design:

- `llm.LlmError(status, retry_after)` with attributes `status`
  (`int | None`) and `retry_after` (`float | None`); `llm.LLM_TIMEOUT_S`;
  `llm.post_json(url, headers, body)` returns the parsed JSON reply.
- `llm.RetryingClient(inner, sleep=...)` has `complete` and
  `count_input_tokens`; after the 3rd retry the last `LlmError` is raised.
- `limits.Partial(reason, acs=(), files=(), writes=())`.
- `noise.run_passes(ac_ids, ask, passes)` stops at the first `LlmError`
  with stop `llm_error` and names the failed AC and every later one.
- `limits.cap(review_map, diff, first, *, max_files, max_diff_lines,
  max_bytes=None) -> Capped`; `Capped.acs` are the kept AC IDs in the fixed
  order, `Capped.hunks` the kept hunks by spec ID, `Capped.partial` a
  `size_cap` `Partial` or None within both caps.
- `limits.ARTIFACT_HUNK_BYTES`.
- `GitHubError(status, message, *, rate_limited, call="")` and its `call`
  attribute; `HttpGitHub(token, repo, api_url, sleep=...)`;
  `FakeGitHub.fail(method, status, rate_limited=..., times=...)` makes the
  next `times` calls of `method` raise that `GitHubError`.
- `store.StatusContext(..., partial=True)`.
- `gate.exit_code(counted, fail_on, *, fail_closed=False)`.
- `summary.render(..., partials=[...])`.
- `run.run(..., llm=..., reviewer=...)`: `reviewer(client)` gets the
  metered `llm` and returns the `ask` that reviews one AC; `run` feeds it
  the touched ACs that fit the caps, in the fixed order, through
  `noise.run_passes`. The harness's `review_one` (findings of one AC) is
  wrapped into such a reviewer; without it the run has no LLM step.
"""

from __future__ import annotations

import contextlib
import dataclasses
import email.message
import http.client
import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from specone_review import diff as diff_module
from specone_review import gate, github, limits, llm, noise, run, summary
from specone_review.diff import FileDiff, Hunk, parse_diff
from specone_review.event import Event
from specone_review.findings import Finding, Severity
from specone_review.github import GitHubError, HttpGitHub
from specone_review.github_fake import FakeGitHub
from specone_review.inputs import env_name, parse_inputs
from specone_review.llm import (
    LLM_TIMEOUT_S,
    LlmClient,
    LlmError,
    LlmReply,
    LlmRequest,
    RetryingClient,
    post_json,
)
from specone_review.mapping import AcRef, ReviewMap
from specone_review.specone_cli import SpeconeCli
from specone_review.store import PrState, StatusContext, Store, StoreRepo, next_statuses
from tests.support.ac import ac_id
from tests.support.fake_git import FakeGit
from tests.support.fake_specone import FakeSpeconeRunner
from tests.support.fork_case import seed_compare
from tests.support.spec_project import BASE_SHA, HEAD_SHA, FixtureSpec, commits, payloads
from tests.support.stub_llm import StubLlm
from tests.test_action_io import input_env, no_network_no_subprocess, read_outputs
from tests.test_clients import API, REPO, FakeResponse, ScriptedApi, http_error

REF = "refs/specone-review/state"
OLD_SHA = "1" * 40
OLD_KEY = "k" * 64
REQUEST = LlmRequest(system="sys", prefix="spec", user="hunks", max_tokens=100)
REPLY = LlmReply(text="{}", input_tokens=10, output_tokens=5, cached_input_tokens=0)
TEN_MB = 10 * 1024 * 1024


# --- helpers -------------------------------------------------------------


def llm_finding(ac: str, *, severity: Severity = Severity.MINOR) -> Finding:
    """Returns an AC-level LLM finding that passed reproduction."""
    return Finding(
        lens="ac-implemented",
        rule="not-implemented",
        severity=severity,
        summary=f"LLM says {ac} is not implemented.",
        evidence="the reply quoted the hunk",
        origin="llm",
        ac_id=ac,
        location=None,
        spec_path="specs/features/x/spec.md",
        ac_hash="0" * 64,
        passes=2,
        fingerprint=ac.encode().hex().ljust(64, "0")[:64],
    )


class Sleeps:
    """An injected `sleep` that records the seconds instead of waiting."""

    def __init__(self) -> None:
        self.seconds: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.seconds.append(seconds)


class FlakyCounter:
    """An LLM client whose `count_input_tokens` raises scripted errors first."""

    def __init__(self, errors: Sequence[LlmError], tokens: int = 42) -> None:
        self.errors = list(errors)
        self.tokens = tokens
        self.calls = 0

    def count_input_tokens(self, request: LlmRequest) -> int:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return self.tokens

    def complete(self, request: LlmRequest) -> LlmReply:
        raise AssertionError("FlakyCounter: complete must not be called")


def hunk(path: str, changed: int, *, text: str = "x") -> Hunk:
    """Returns a hunk with one context line and `changed` added lines."""
    lines = (" context", *(f"+{text}{i}" for i in range(changed)))
    return Hunk(path, 1, 1, 1, changed + 1, lines)


def file_diff(path: str, *hunks: Hunk) -> FileDiff:
    return FileDiff(path, None, "M", hunks)


def ac_ref(ac: str) -> AcRef:
    return AcRef(ac, "title", "text", "h" * 64, "h" * 64)


def review_map(specs: Mapping[str, tuple[int, Sequence[Hunk]]]) -> ReviewMap:
    """Returns a map: spec ID to (number of ACs, its hunks)."""
    return ReviewMap(
        touched={
            s: tuple(ac_ref(ac_id(s, n)) for n in range(1, k + 1)) for s, (k, _) in specs.items()
        },
        hunks={s: tuple(h) for s, (_, h) in specs.items()},
        spec_files={s: f"specs/features/{s.lower()}/spec.md" for s in specs},
        spec_changes=(),
        test_links=(),
        tested_at_head={},
        not_covered=(),
        validate_errors={},
    )


def diff_of(rmap: ReviewMap, *extra: FileDiff) -> list[FileDiff]:
    """Returns one `FileDiff` per distinct file in the map's hunks, plus `extra`."""
    by_path: dict[str, list[Hunk]] = {}
    for hunks in rmap.hunks.values():
        for h in hunks:
            if h not in by_path.setdefault(h.path, []):
                by_path[h.path].append(h)
    return [file_diff(path, *hunks) for path, hunks in sorted(by_path.items())] + list(extra)


def one_file_specs(*names: str, lines: int = 1) -> ReviewMap:
    """Returns a map where each named spec has one AC and one file `src/<name>.py`."""
    return review_map({n: (1, [hunk(f"src/{n.lower()}.py", lines)]) for n in names})


def counted(*names: str) -> list[str]:
    """Returns the first AC ID of each named spec."""
    return [ac_id(n, 1) for n in names]


# --- run harness ---------------------------------------------------------


class InFlightGitHub(FakeGitHub):
    """A `FakeGitHub` that counts writes in flight and remembers the highest count."""

    def __init__(self) -> None:
        super().__init__()
        self.in_flight = 0
        self.most_in_flight = 0

    @contextlib.contextmanager
    def _writing(self) -> Iterator[None]:
        self.in_flight += 1
        self.most_in_flight = max(self.most_in_flight, self.in_flight)
        try:
            yield
        finally:
            self.in_flight -= 1

    def create_commit(self, parent: str | None, path: str, content: bytes, message: str) -> str:
        with self._writing():
            return super().create_commit(parent, path, content, message)

    def set_ref(self, ref: str, sha: str, create: bool) -> bool:
        with self._writing():
            return super().set_ref(ref, sha, create)


class RateLimitedWriteGitHub(FakeGitHub):
    """A `FakeGitHub` whose `create_commit` stays rate limited after the client's retries."""

    CALL = "POST /git/commits"

    def create_commit(self, parent: str | None, path: str, content: bytes, message: str) -> str:
        self.writes.append(("create_commit", (parent, path, content, message)))
        raise GitHubError(429, "secondary rate limit", rate_limited=True, call=self.CALL)


class RateLimitedReadGitHub(FakeGitHub):
    """A `FakeGitHub` whose review threads read stays rate limited."""

    CALL = "POST /graphql"

    def review_threads(self, number: int) -> list[dict[str, Any]]:
        raise GitHubError(403, "secondary rate limit", rate_limited=True, call=self.CALL)


@dataclass
class RunResult:
    code: int
    outputs: dict[str, str]
    summary: str
    github: FakeGitHub
    llm: StubLlm


ReviewOne = Callable[[str], Sequence[Finding]]


class PartialRunCase(unittest.TestCase):
    """Runs `run.run` on a fixture project with every outside effect faked."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def seeded(self, gh: FakeGitHub | None = None) -> FakeGitHub:
        """Returns a GitHub whose store holds an earlier review of pull request 7."""
        gh = gh if gh is not None else FakeGitHub()
        store = Store({}, {7: PrState(OLD_SHA, OLD_KEY)})
        # The base methods, so a fake that fails writes can still be seeded.
        commit = FakeGitHub.create_commit(gh, None, "store.json", store.to_json().encode(), "s")
        FakeGitHub.set_ref(gh, REF, commit, create=True)
        gh.writes.clear()
        return gh

    def pr_state(self, gh: FakeGitHub) -> PrState | None:
        store, _ = StoreRepo(gh, REF).load()
        return store.prs.get(7)

    def run_action(
        self,
        specs: Sequence[FixtureSpec],
        env_inputs: Mapping[str, str],
        *,
        github: FakeGitHub | None = None,
        llm: StubLlm | None = None,
        review_one: ReviewOne | None = None,
        reviewer: Callable[[LlmClient], noise.Ask] | None = None,
        client: LlmClient | None = None,
    ) -> RunResult:
        """Runs the action; `review_one` or `reviewer` turns the LLM step on.

        `client` is the LLM client `run` gets (default: the stub).
        """
        output_file = self.tmp / "github_output"
        summary_file = self.tmp / "step_summary"
        output_file.write_text("")
        summary_file.write_text("")
        # `review_one` stands for one pass: the run asks once per AC unless a test says otherwise.
        once = {env_name("reproduce"): "1"} if review_one is not None else {}
        env = {
            **once,
            **env_inputs,
            "GITHUB_OUTPUT": str(output_file),
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "RUNNER_TEMP": str(self.tmp),  # analyze runs write their artifact here (FORK-SECURITY)
        }
        gh = github if github is not None else FakeGitHub()
        git = FakeGit(commits(specs), merge_base=BASE_SHA)
        if env.get(env_name("mode")) == "analyze":
            # Analyze runs read their diff from GitHub compare (FORK-PUBLISH-AC02).
            seed_compare(gh, git, BASE_SHA, HEAD_SHA)
        stub = llm if llm is not None else StubLlm()
        if review_one is not None:
            one = review_one

            def reviewer(_client: LlmClient) -> noise.Ask:
                return lambda ac: noise.Review(tuple(one(ac)))

        llm_on = reviewer is not None
        workdir = self.tmp / "work"
        workdir.mkdir(exist_ok=True)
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
                parse_inputs(env, "specs/features"),
                event,
                env,
                git=git,
                specone=SpeconeCli(["specone"], runner=FakeSpeconeRunner(payloads(specs))),
                github=gh,
                llm=(client if client is not None else stub) if llm_on else None,
                workdir=workdir,
                reviewer=reviewer,
            )
        return RunResult(
            code=code,
            outputs=read_outputs(output_file),
            summary=summary_file.read_text(encoding="utf-8"),
            github=gh,
            llm=stub,
        )

    def assert_partial_heads(self, text: str) -> None:
        """Checks the summary says the run is partial before its counts."""
        lower = text.lower()
        self.assertIn("partial", lower)
        self.assertLess(lower.index("partial"), text.index("ACs touched"))


class Recorder:
    """A `review_one` that records the ACs it is asked for and finds nothing."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, ac: str) -> list[Finding]:
        self.calls.append(ac)
        return []


# --- PARTIAL-RUNS-AC01: LLM errors and timeouts --------------------------


class PostJsonTest(unittest.TestCase):
    def setUp(self) -> None:
        self.api = ScriptedApi([{"ok": 1}])
        self.timeouts: list[Any] = []

        def urlopen(request: urllib.request.Request, *args: Any, **kwargs: Any) -> FakeResponse:
            self.timeouts.append(kwargs.get("timeout", args[0] if args else None))
            return self.api(request, 0.0)

        self.enterContext(mock.patch("urllib.request.urlopen", urlopen))

    def test_PARTIAL_RUNS_AC01_timeout_is_120_seconds(self) -> None:
        self.assertEqual(LLM_TIMEOUT_S, 120.0)
        reply = post_json(f"{API}/v1/messages", {"x-api-key": "sk"}, {"model": "m"})
        self.assertEqual(reply, {"ok": 1})
        self.assertEqual(self.timeouts, [120.0])
        self.assertEqual(self.api.requests, [("POST", "/v1/messages", {"model": "m"})])
        self.assertEqual(self.api.headers[0].get("X-api-key"), "sk")


class PostJsonErrorTest(unittest.TestCase):
    def post(self, error: BaseException) -> LlmError:
        self.enterContext(mock.patch("urllib.request.urlopen", ScriptedApi([error])))
        with self.assertRaises(LlmError) as caught:
            post_json(f"{API}/v1/messages", {}, {})
        return caught.exception

    def test_PARTIAL_RUNS_AC01_http_error_keeps_status_and_retry_after(self) -> None:
        err = self.post(http_error(529, retry_after="7"))
        self.assertEqual(err.status, 529)
        self.assertEqual(err.retry_after, 7.0)

    def test_PARTIAL_RUNS_AC01_missing_or_unparsable_retry_after_is_none(self) -> None:
        for error in (http_error(503), http_error(429, retry_after="Wed, 21 Oct 2026")):
            with self.subTest(status=error.code):
                err = self.post(error)
                self.assertEqual(err.status, error.code)
                self.assertIsNone(err.retry_after)

    def test_PARTIAL_RUNS_AC01_no_reply_is_error_without_status(self) -> None:
        for error in (TimeoutError("timed out"), urllib.error.URLError("no route")):
            with self.subTest(error=type(error).__name__):
                err = self.post(error)
                self.assertIsNone(err.status)
                self.assertIsNone(err.retry_after)

    def test_PARTIAL_RUNS_AC01_cut_off_reply_is_retryable_error(self) -> None:
        # Not OSErrors: they used to escape as raw exceptions and skip the retry.
        for error in (http.client.IncompleteRead(b"{"), http.client.BadStatusLine("x")):
            with self.subTest(error=type(error).__name__):
                err = self.post(error)
                self.assertIsNone(err.status)


class RetryingClientTest(unittest.TestCase):
    def client(self, replies: Sequence[Any]) -> tuple[RetryingClient, StubLlm, Sleeps]:
        stub = StubLlm(replies)
        sleeps = Sleeps()
        return RetryingClient(stub, sleep=sleeps), stub, sleeps

    def test_PARTIAL_RUNS_AC01_5xx_429_and_timeout_retried_after_2_4_8(self) -> None:
        for status in (500, 502, 503, 529, 429, None):
            with self.subTest(status=status):
                errors = [LlmError(status, None) for _ in range(3)]
                client, stub, sleeps = self.client([*errors, REPLY])
                self.assertEqual(client.complete(REQUEST), REPLY)
                self.assertEqual(len(stub.requests), 4)
                self.assertEqual(sleeps.seconds, [2, 4, 8])

    def test_PARTIAL_RUNS_AC01_success_on_retry_stops_waiting(self) -> None:
        client, stub, sleeps = self.client([LlmError(503, None), REPLY])
        self.assertEqual(client.complete(REQUEST), REPLY)
        self.assertEqual(len(stub.requests), 2)
        self.assertEqual(sleeps.seconds, [2])

    def test_PARTIAL_RUNS_AC01_retry_after_wait_is_capped_at_300_seconds(self) -> None:
        errors = [LlmError(429, 3600.0), LlmError(503, 300.0), LlmError(429, 86400.0)]
        client, _stub, sleeps = self.client([*errors, REPLY])
        self.assertEqual(client.complete(REQUEST), REPLY)
        self.assertEqual(sleeps.seconds, [300.0, 300.0, 300.0])
        self.assertEqual(llm.MAX_RETRY_AFTER_S, 300.0)

    def test_PARTIAL_RUNS_AC01_longer_retry_after_wins(self) -> None:
        errors = [LlmError(429, 10.0), LlmError(429, 1.0), LlmError(503, 30.0)]
        client, _stub, sleeps = self.client([*errors, REPLY])
        self.assertEqual(client.complete(REQUEST), REPLY)
        self.assertEqual(sleeps.seconds, [10.0, 4, 30.0])

    def test_PARTIAL_RUNS_AC01_fourth_failure_raises_after_three_retries(self) -> None:
        client, stub, sleeps = self.client([LlmError(503, None) for _ in range(5)])
        with self.assertRaises(LlmError) as caught:
            client.complete(REQUEST)
        self.assertEqual(caught.exception.status, 503)
        self.assertEqual(len(stub.requests), 4)
        self.assertEqual(sleeps.seconds, [2, 4, 8])

    def test_PARTIAL_RUNS_AC01_other_client_errors_not_retried(self) -> None:
        for status in (400, 401, 404):
            with self.subTest(status=status):
                client, stub, sleeps = self.client([LlmError(status, None), REPLY])
                with self.assertRaises(LlmError):
                    client.complete(REQUEST)
                self.assertEqual(len(stub.requests), 1)
                self.assertEqual(sleeps.seconds, [])

    def test_PARTIAL_RUNS_AC01_token_count_retried_the_same_way(self) -> None:
        sleeps = Sleeps()
        inner = FlakyCounter([LlmError(None, None), LlmError(500, 5.0)])
        client = RetryingClient(inner, sleep=sleeps)
        self.assertEqual(client.count_input_tokens(REQUEST), 42)
        self.assertEqual(inner.calls, 3)
        self.assertEqual(sleeps.seconds, [2, 5.0])

    def test_PARTIAL_RUNS_AC01_token_count_fourth_failure_raises(self) -> None:
        sleeps = Sleeps()
        inner = FlakyCounter([LlmError(429, None) for _ in range(4)])
        with self.assertRaises(LlmError):
            RetryingClient(inner, sleep=sleeps).count_input_tokens(REQUEST)
        self.assertEqual(inner.calls, 4)
        self.assertEqual(sleeps.seconds, [2, 4, 8])


class RunPassesLlmErrorTest(unittest.TestCase):
    acs: ClassVar[list[str]] = [ac_id("SHOP", 1), ac_id("SHOP", 2), ac_id("SHOP", 3)]

    def ask(self, review_one: ReviewOne) -> noise.Ask:
        return lambda ac: noise.Review(tuple(review_one(ac)))

    def test_PARTIAL_RUNS_AC01_all_reviewed_is_not_partial(self) -> None:
        passes = noise.run_passes(self.acs, self.ask(lambda ac: [llm_finding(ac)]), 1)
        self.assertEqual([f.ac_id for f in passes.confirmed], self.acs)
        self.assertIsNone(passes.stop)

    def test_PARTIAL_RUNS_AC01_failure_stops_and_names_acs_not_reviewed(self) -> None:
        calls: list[str] = []

        def review_one(ac: str) -> list[Finding]:
            calls.append(ac)
            if ac == self.acs[1]:
                raise LlmError(503, None)
            return [llm_finding(ac)]

        passes = noise.run_passes(self.acs, self.ask(review_one), 1)
        self.assertEqual(calls, self.acs[:2])
        self.assertEqual([f.ac_id for f in passes.confirmed], self.acs[:1])
        self.assertEqual(passes.stop, "llm_error")
        self.assertEqual(passes.not_reviewed, tuple(self.acs[1:]))

    def test_PARTIAL_RUNS_AC01_failure_on_first_ac_keeps_nothing(self) -> None:
        def review_one(ac: str) -> list[Finding]:
            raise LlmError(None, None)

        passes = noise.run_passes(self.acs, self.ask(review_one), 2)
        self.assertEqual(passes.confirmed, ())
        self.assertEqual(passes.stop, "llm_error")
        self.assertEqual(passes.not_reviewed, tuple(self.acs))

    def test_PARTIAL_RUNS_AC01_no_llm_call_after_retries_run_out(self) -> None:
        stub = StubLlm([REPLY, *(LlmError(503, None) for _ in range(4)), REPLY, REPLY])
        sleeps = Sleeps()
        client = RetryingClient(stub, sleep=sleeps)

        def review_one(ac: str) -> list[Finding]:
            client.complete(REQUEST)
            return [llm_finding(ac)]

        passes = noise.run_passes(self.acs, self.ask(review_one), 1)
        self.assertEqual(len(stub.requests), 1 + 4)
        self.assertEqual(sleeps.seconds, [2, 4, 8])
        self.assertEqual([f.ac_id for f in passes.confirmed], self.acs[:1])
        self.assertEqual(passes.not_reviewed, tuple(self.acs[1:]))


class FailClosedGateTest(unittest.TestCase):
    def test_PARTIAL_RUNS_AC01_fail_closed_fails_unless_fail_on_never(self) -> None:
        self.assertEqual(gate.exit_code([], Severity.BLOCKER, fail_closed=True), 1)
        self.assertEqual(gate.exit_code([], Severity.NIT, fail_closed=True), 1)
        self.assertEqual(gate.exit_code([], None, fail_closed=True), 0)

    def test_PARTIAL_RUNS_AC01_without_fail_closed_gate_is_unchanged(self) -> None:
        minor = [llm_finding(ac_id("SHOP", 1))]
        self.assertEqual(gate.exit_code(minor, Severity.BLOCKER, fail_closed=False), 0)
        self.assertEqual(gate.exit_code(minor, Severity.MINOR), 1)


class PartialStatusContextTest(unittest.TestCase):
    def ctx(self, *, partial: bool) -> StatusContext:
        return StatusContext(
            pr_number=7,
            sha=HEAD_SHA,
            date="2026-12-01",
            head=Path("/nonexistent-head"),
            checked=frozenset(),
            threads=(),
            permissions={},
            bot_login="github-actions[bot]",
            partial=partial,
        )

    def test_PARTIAL_RUNS_AC01_partial_run_keeps_earlier_pr_state(self) -> None:
        store = Store({}, {7: PrState(OLD_SHA, OLD_KEY)})
        found = [llm_finding(ac_id("SHOP", 1))]
        updated = next_statuses(store, found, self.ctx(partial=True))
        self.assertEqual(updated.prs[7], PrState(OLD_SHA, OLD_KEY))
        self.assertIn(found[0].fingerprint, updated.entries)

    def test_PARTIAL_RUNS_AC01_partial_run_records_no_pr_state(self) -> None:
        updated = next_statuses(Store({}, {}), [], self.ctx(partial=True))
        self.assertNotIn(7, updated.prs)

    def test_PARTIAL_RUNS_AC01_full_run_still_advances(self) -> None:
        store = Store({}, {7: PrState(OLD_SHA, OLD_KEY)})
        updated = next_statuses(store, [], self.ctx(partial=False))
        self.assertEqual(updated.prs[7].last_reviewed_sha, HEAD_SHA)


class SummaryPartialTest(unittest.TestCase):
    def render(self, *partials: limits.Partial) -> str:
        return summary.render(notes=[], touched=[], untested=[], findings=[], partials=partials)

    def test_PARTIAL_RUNS_AC01_summary_heads_with_acs_not_reviewed(self) -> None:
        acs = (ac_id("SHOP", 2), ac_id("SHOP", 3))
        text = self.render(limits.Partial("llm_error", acs=acs))
        self.assertIn("llm", text.lower())
        for ac in acs:
            self.assertIn(ac, text)
        lower = text.lower()
        self.assertLess(lower.index("partial"), text.index("ACs touched"))

    def test_PARTIAL_RUNS_AC01_full_run_summary_says_nothing_partial(self) -> None:
        self.assertNotIn("partial", self.render().lower())


class LlmErrorRunTest(PartialRunCase):
    shop: ClassVar[list[FixtureSpec]] = [FixtureSpec("SHOP", 3)]
    acs: ClassVar[list[str]] = [ac_id("SHOP", 1), ac_id("SHOP", 2), ac_id("SHOP", 3)]

    def run_failing(self, **env: str) -> tuple[RunResult, list[str], Sleeps]:
        # The production chain: the metered client `run` builds around RetryingClient.
        stub = StubLlm([REPLY, *(LlmError(503, None) for _ in range(4)), REPLY, REPLY])
        sleeps = Sleeps()
        calls: list[str] = []

        def reviewer(metered: LlmClient) -> noise.Ask:
            def ask(ac: str) -> noise.Review:
                calls.append(ac)
                metered.complete(REQUEST)
                return noise.Review((llm_finding(ac),))

            return ask

        result = self.run_action(
            self.shop,
            input_env(**{"reproduce": "1", **env}),
            github=self.seeded(),
            llm=stub,
            reviewer=reviewer,
            client=RetryingClient(stub, sleep=sleeps),
        )
        return result, calls, sleeps

    def test_PARTIAL_RUNS_AC01_no_llm_call_after_failure(self) -> None:
        result, calls, sleeps = self.run_failing()
        self.assertEqual(calls, self.acs[:2])
        self.assertEqual(len(result.llm.requests), 1 + 4)
        self.assertEqual(sleeps.seconds, [2, 4, 8])

    def test_PARTIAL_RUNS_AC01_summary_partial_with_findings_and_acs_not_reviewed(self) -> None:
        result, _calls, _sleeps = self.run_failing()
        self.assert_partial_heads(result.summary)
        # The finding of the AC reviewed before the failure is kept (minor, so counted only).
        self.assertIn("minor: 1", result.summary)
        for ac in self.acs[1:]:
            self.assertIn(ac, result.summary)
        self.assertEqual(result.outputs["findings-count"], "1")

    def test_PARTIAL_RUNS_AC01_review_posted_as_partial_without_inline_comments(self) -> None:
        # The one finding is minor (summary only), yet the review is still
        # posted, as partial, naming the ACs not reviewed; no summary marker.
        result, _calls, _sleeps = self.run_failing()
        reviews = result.github.pr_reviews.get(7, [])
        self.assertEqual(len(reviews), 1)
        body = reviews[0]["body"]
        self.assertEqual(result.github.inline_comments.get(7, []), [])
        self.assert_partial_heads(body)
        for ac in self.acs[1:]:
            self.assertIn(ac, body)
        self.assertNotIn("specone-review:summary", body)
        self.assertIn(f"Review: {reviews[0]['html_url']}", result.summary)
        self.assertEqual(result.outputs["review-url"], reviews[0]["html_url"])
        self.assertNotIn(run.NOTHING_POSTED_LINE, result.summary)

    def test_PARTIAL_RUNS_AC01_partial_run_updates_existing_summary_in_place(self) -> None:
        gh = self.seeded()
        gh.create_review(7, OLD_SHA, f"{summary.TITLE}\n\nearlier\n", [])
        stub = StubLlm([REPLY, *(LlmError(503, None) for _ in range(4)), REPLY, REPLY])

        def reviewer(metered: LlmClient) -> noise.Ask:
            def ask(ac: str) -> noise.Review:
                metered.complete(REQUEST)
                return noise.Review((llm_finding(ac),))

            return ask

        result = self.run_action(
            self.shop,
            input_env(reproduce="1"),
            github=gh,
            llm=stub,
            reviewer=reviewer,
            client=RetryingClient(stub, sleep=Sleeps()),
        )
        reviews = result.github.pr_reviews[7]
        self.assertEqual(len(reviews), 1)
        self.assert_partial_heads(reviews[0]["body"])

    def test_PARTIAL_RUNS_AC01_no_reuse_key_and_pr_state_kept(self) -> None:
        result, _calls, _sleeps = self.run_failing()
        self.assertEqual(self.pr_state(result.github), PrState(OLD_SHA, OLD_KEY))

    def test_PARTIAL_RUNS_AC01_job_fails_closed(self) -> None:
        # The one finding is minor and fail-on is blocker: only the outage fails it.
        result, _calls, _sleeps = self.run_failing()
        self.assertEqual(result.code, 1)

    def test_PARTIAL_RUNS_AC01_job_passes_with_fail_on_never(self) -> None:
        result, _calls, _sleeps = self.run_failing(fail_on="never")
        self.assertEqual(result.code, 0)
        self.assert_partial_heads(result.summary)

    def test_PARTIAL_RUNS_AC01_run_without_errors_is_full(self) -> None:
        recorder = Recorder()
        result = self.run_action(self.shop, input_env(), github=self.seeded(), review_one=recorder)
        self.assertEqual(recorder.calls, self.acs)
        self.assertEqual(result.code, 0)
        self.assertNotIn("partial", result.summary.lower())
        state = self.pr_state(result.github)
        self.assertIsNotNone(state)
        assert state is not None
        self.assertEqual(state.last_reviewed_sha, HEAD_SHA)


# --- PARTIAL-RUNS-AC02: GitHub rate limits -------------------------------


class HttpRateLimitTest(unittest.TestCase):
    def setUp(self) -> None:
        self.sleeps = Sleeps()

    def api(self, *script: Any) -> ScriptedApi:
        fake = ScriptedApi(script)
        self.enterContext(mock.patch("urllib.request.urlopen", fake))
        return fake

    def client(self) -> HttpGitHub:
        return HttpGitHub("tok", REPO, API, sleep=self.sleeps)

    def test_PARTIAL_RUNS_AC02_429_retried_after_retry_after(self) -> None:
        api = self.api(
            *(http_error(429, retry_after="5") for _ in range(3)), {"object": {"sha": "c" * 40}}
        )
        self.assertEqual(self.client().get_ref("refs/x"), "c" * 40)
        self.assertEqual(len(api.requests), 4)
        self.assertEqual(self.sleeps.seconds, [5, 5, 5])

    def test_PARTIAL_RUNS_AC02_403_secondary_limit_retried(self) -> None:
        api = self.api(http_error(403, retry_after="2"), {"object": {"sha": "c" * 40}})
        self.assertEqual(self.client().get_ref("refs/x"), "c" * 40)
        self.assertEqual(len(api.requests), 2)
        self.assertEqual(self.sleeps.seconds, [2])

    def test_PARTIAL_RUNS_AC02_retry_after_wait_is_capped_at_300_seconds(self) -> None:
        self.api(http_error(429, retry_after="86400"), {"object": {"sha": "c" * 40}})
        self.client().get_ref("refs/x")
        self.assertEqual(self.sleeps.seconds, [300])
        self.assertEqual(github.MAX_RETRY_AFTER_S, 300.0)

    def test_PARTIAL_RUNS_AC02_waits_60_seconds_without_retry_after(self) -> None:
        self.api(http_error(403, x_ratelimit_remaining="0"), {"object": {"sha": "c" * 40}})
        self.client().get_ref("refs/x")
        self.assertEqual(self.sleeps.seconds, [60])

    def test_PARTIAL_RUNS_AC02_fourth_failure_raises_and_names_the_call(self) -> None:
        api = self.api(
            {"sha": "blob"},
            {"sha": "tree"},
            *(http_error(429, retry_after="1") for _ in range(4)),
        )
        with self.assertRaises(GitHubError) as caught:
            self.client().create_commit(None, "store.json", b"{}", "msg")
        self.assertTrue(caught.exception.rate_limited)
        self.assertEqual(caught.exception.call, "POST /git/commits")
        self.assertEqual(len(api.requests), 2 + 4)
        self.assertEqual(self.sleeps.seconds, [1, 1, 1])

    def test_PARTIAL_RUNS_AC02_other_errors_not_retried(self) -> None:
        for error in (http_error(403), http_error(500)):
            with self.subTest(status=error.code):
                self.sleeps.seconds.clear()
                api = self.api(error)
                with self.assertRaises(GitHubError):
                    self.client().permission("wendy")
                self.assertEqual(len(api.requests), 1)
                self.assertEqual(self.sleeps.seconds, [])


class FakeGitHubFailTest(unittest.TestCase):
    def test_PARTIAL_RUNS_AC02_fail_scripts_rate_limit_then_recovers(self) -> None:
        gh = FakeGitHub()
        gh.fail("create_commit", 429, rate_limited=True, times=1)
        with self.assertRaises(GitHubError) as caught:
            gh.create_commit(None, "store.json", b"{}", "msg")
        self.assertEqual(caught.exception.status, 429)
        self.assertTrue(caught.exception.rate_limited)
        self.assertTrue(gh.create_commit(None, "store.json", b"{}", "msg"))


class RateLimitRunTest(PartialRunCase):
    # The second SHOP AC has no test, so the run finds one major finding and writes the store.
    shop: ClassVar[list[FixtureSpec]] = [FixtureSpec("SHOP", 2, untested=frozenset({2}))]

    def test_PARTIAL_RUNS_AC02_no_github_write_after_rate_limited_write(self) -> None:
        gh = self.seeded()
        gh.fail("create_commit", 429, rate_limited=True, times=1)
        result = self.run_action(self.shop, input_env(), github=gh)
        self.assertNotIn("set_ref", [name for name, _args in result.github.writes])
        self.assertEqual(result.code, 1)

    def test_PARTIAL_RUNS_AC02_summary_lists_findings_and_names_failed_write(self) -> None:
        result = self.run_action(
            self.shop, input_env(), github=self.seeded(RateLimitedWriteGitHub())
        )
        self.assert_partial_heads(result.summary)
        self.assertIn("rate limit", result.summary.lower())
        self.assertIn(RateLimitedWriteGitHub.CALL, result.summary)
        self.assertIn(ac_id("SHOP", 2), result.summary)
        self.assertIn("no test mentions", result.summary)
        self.assertEqual(result.outputs["findings-count"], "1")

    def test_PARTIAL_RUNS_AC02_no_reuse_key_and_pr_state_kept(self) -> None:
        gh = self.seeded()
        gh.fail("set_ref", 403, rate_limited=True, times=1)
        result = self.run_action(self.shop, input_env(), github=gh)
        self.assertEqual(self.pr_state(result.github), PrState(OLD_SHA, OLD_KEY))
        self.assertEqual(result.code, 1)

    def test_PARTIAL_RUNS_AC02_job_fails_closed(self) -> None:
        # The finding is major and fail-on is blocker: only the rate limit fails it.
        result = self.run_action(
            self.shop, input_env(), github=self.seeded(RateLimitedWriteGitHub())
        )
        self.assertEqual(result.code, 1)

    def test_PARTIAL_RUNS_AC02_job_passes_with_fail_on_never(self) -> None:
        gh = self.seeded(RateLimitedWriteGitHub())
        result = self.run_action(self.shop, input_env(fail_on="never"), github=gh)
        self.assertEqual(result.code, 0)
        self.assert_partial_heads(result.summary)

    def test_PARTIAL_RUNS_AC02_rate_limited_read_stops_github_phase(self) -> None:
        gh = self.seeded(RateLimitedReadGitHub())
        result = self.run_action(self.shop, input_env(), github=gh)
        self.assertEqual(result.github.writes, [])
        self.assertEqual(result.code, 1)
        self.assert_partial_heads(result.summary)
        self.assertIn(RateLimitedReadGitHub.CALL, result.summary)
        self.assertIn(ac_id("SHOP", 2), result.summary)

    def test_PARTIAL_RUNS_AC02_writes_sent_one_at_a_time(self) -> None:
        gh = self.seeded(InFlightGitHub())
        assert isinstance(gh, InFlightGitHub)
        with mock.patch.object(threading.Thread, "start", side_effect=AssertionError("no threads")):
            result = self.run_action(self.shop, input_env(), github=gh)
        self.assertEqual(result.code, 0)
        self.assertTrue(gh.writes)  # the run did write the store
        self.assertEqual(gh.most_in_flight, 1)


# --- PARTIAL-RUNS-AC03: very large pull requests -------------------------


class CapTest(unittest.TestCase):
    def test_PARTIAL_RUNS_AC03_default_caps_are_300_files_and_5000_lines(self) -> None:
        parsed = parse_inputs(input_env(), "specs/features")
        self.assertEqual((parsed.max_files, parsed.max_diff_lines), (300, 5000))

    def test_PARTIAL_RUNS_AC03_within_both_caps_nothing_skipped(self) -> None:
        rmap = one_file_specs("ALPHA", "BETA", lines=5)
        capped = limits.cap(rmap, diff_of(rmap), [], max_files=2, max_diff_lines=10)
        self.assertIsNone(capped.partial)
        self.assertEqual(list(capped.acs), counted("ALPHA", "BETA"))
        self.assertEqual(capped.hunks, rmap.hunks)

    def test_PARTIAL_RUNS_AC03_over_max_files_keeps_acs_that_fit(self) -> None:
        rmap = one_file_specs("ALPHA", "BETA", "GAMMA")
        capped = limits.cap(rmap, diff_of(rmap), [], max_files=2, max_diff_lines=5000)
        self.assertEqual(list(capped.acs), counted("ALPHA", "BETA"))
        self.assertEqual(set(capped.hunks), {"ALPHA", "BETA"})
        self.assertEqual(
            capped.partial,
            limits.Partial("size_cap", acs=(ac_id("GAMMA", 1),), files=("src/gamma.py",)),
        )

    def test_PARTIAL_RUNS_AC03_over_max_diff_lines_keeps_acs_that_fit(self) -> None:
        rmap = one_file_specs("ALPHA", "BETA", "GAMMA", lines=10)
        capped = limits.cap(rmap, diff_of(rmap), [], max_files=300, max_diff_lines=25)
        self.assertEqual(list(capped.acs), counted("ALPHA", "BETA"))
        self.assertEqual(
            capped.partial,
            limits.Partial("size_cap", acs=(ac_id("GAMMA", 1),), files=("src/gamma.py",)),
        )

    def test_PARTIAL_RUNS_AC03_ac_removed_at_head_is_never_listed_as_skipped(self) -> None:
        rmap = one_file_specs("ALPHA", "BETA", "GAMMA")
        gone = dataclasses.replace(rmap.touched["GAMMA"][0], head_hash=None)
        rmap = dataclasses.replace(rmap, touched={**rmap.touched, "GAMMA": (gone,)})
        capped = limits.cap(rmap, diff_of(rmap), [], max_files=1, max_diff_lines=5000)
        self.assertEqual(list(capped.acs), counted("ALPHA"))
        assert capped.partial is not None
        self.assertEqual(capped.partial.acs, (ac_id("BETA", 1),))

    def test_PARTIAL_RUNS_AC03_context_lines_not_counted(self) -> None:
        # Each hunk has 10 changed lines and 1 context line: 20 changed in all.
        rmap = one_file_specs("ALPHA", "BETA", lines=10)
        capped = limits.cap(rmap, diff_of(rmap), [], max_files=300, max_diff_lines=20)
        self.assertIsNone(capped.partial)

    def test_PARTIAL_RUNS_AC03_deterministic_finding_acs_first_then_by_id(self) -> None:
        rmap = one_file_specs("ALPHA", "BETA", "GAMMA", "DELTA")
        first = [ac_id("GAMMA", 1), ac_id("BETA", 1)]
        capped = limits.cap(rmap, diff_of(rmap), first, max_files=3, max_diff_lines=5000)
        self.assertEqual(list(capped.acs), counted("BETA", "GAMMA", "ALPHA"))
        self.assertEqual(
            capped.partial,
            limits.Partial("size_cap", acs=(ac_id("DELTA", 1),), files=("src/delta.py",)),
        )

    def test_PARTIAL_RUNS_AC03_stops_at_first_ac_that_does_not_fit(self) -> None:
        rmap = review_map(
            {
                "ALPHA": (1, [hunk("src/alpha.py", 1)]),
                "BETA": (1, [hunk("src/beta.py", 100)]),
                "GAMMA": (1, [hunk("src/gamma.py", 1)]),
            }
        )
        capped = limits.cap(rmap, diff_of(rmap), [], max_files=300, max_diff_lines=50)
        self.assertEqual(list(capped.acs), counted("ALPHA"))
        self.assertEqual(
            capped.partial,
            limits.Partial(
                "size_cap",
                acs=(ac_id("BETA", 1), ac_id("GAMMA", 1)),
                files=("src/beta.py", "src/gamma.py"),
            ),
        )

    def test_PARTIAL_RUNS_AC03_more_acs_of_a_kept_spec_add_nothing(self) -> None:
        rmap = review_map(
            {"ALPHA": (2, [hunk("src/alpha.py", 1)]), "BETA": (1, [hunk("src/beta.py", 1)])}
        )
        capped = limits.cap(rmap, diff_of(rmap), [], max_files=1, max_diff_lines=5000)
        self.assertEqual(list(capped.acs), [ac_id("ALPHA", 1), ac_id("ALPHA", 2)])
        self.assertEqual(
            capped.partial,
            limits.Partial("size_cap", acs=(ac_id("BETA", 1),), files=("src/beta.py",)),
        )

    def test_PARTIAL_RUNS_AC03_file_shared_by_specs_counts_once(self) -> None:
        shared = hunk("src/shared.py", 1)
        rmap = review_map(
            {
                "ALPHA": (1, [shared]),
                "BETA": (1, [shared]),
                "GAMMA": (1, [hunk("src/gamma.py", 1)]),
                "DELTA": (1, [hunk("src/delta.py", 1)]),
            }
        )
        capped = limits.cap(rmap, diff_of(rmap), [], max_files=2, max_diff_lines=5000)
        # "The rest by AC ID": DELTA sorts before GAMMA.
        self.assertEqual(list(capped.acs), counted("ALPHA", "BETA", "DELTA"))
        self.assertEqual(
            capped.partial,
            limits.Partial("size_cap", acs=(ac_id("GAMMA", 1),), files=("src/gamma.py",)),
        )

    def test_PARTIAL_RUNS_AC03_skip_glob_files_not_counted(self) -> None:
        rmap = one_file_specs("ALPHA", "BETA", lines=5)
        generated = [
            file_diff("web/package-lock.json", hunk("web/package-lock.json", 4000)),
            file_diff("vendor/lib/x.go", hunk("vendor/lib/x.go", 3000)),
            file_diff("app/poetry.lock", hunk("app/poetry.lock", 2000)),
            file_diff("proto/api_pb2.py", hunk("proto/api_pb2.py", 2000)),
        ]
        capped = limits.cap(rmap, diff_of(rmap, *generated), [], max_files=2, max_diff_lines=10)
        self.assertIsNone(capped.partial)
        self.assertEqual(list(capped.acs), counted("ALPHA", "BETA"))

    def test_PARTIAL_RUNS_AC03_skipped_acs_and_files_sorted(self) -> None:
        rmap = one_file_specs("ALPHA", "BETA", "GAMMA", "DELTA")
        first = [ac_id("GAMMA", 1)]
        capped = limits.cap(rmap, diff_of(rmap), first, max_files=1, max_diff_lines=5000)
        self.assertEqual(list(capped.acs), counted("GAMMA"))
        assert capped.partial is not None
        self.assertEqual(capped.partial.acs, tuple(counted("ALPHA", "BETA", "DELTA")))
        self.assertEqual(capped.partial.files, ("src/alpha.py", "src/beta.py", "src/delta.py"))

    def test_PARTIAL_RUNS_AC03_max_bytes_bounds_hunk_text(self) -> None:
        big = "y" * 1000
        rmap = review_map(
            {n: (1, [hunk(f"src/{n.lower()}.py", 1, text=big)]) for n in ("ALPHA", "BETA", "GAMMA")}
        )
        capped = limits.cap(
            rmap, diff_of(rmap), [], max_files=2, max_diff_lines=5000, max_bytes=1500
        )
        self.assertEqual(list(capped.acs), counted("ALPHA"))
        assert capped.partial is not None
        self.assertEqual(capped.partial.acs, tuple(counted("BETA", "GAMMA")))


class ArtifactBudgetTest(unittest.TestCase):
    def test_PARTIAL_RUNS_AC03_artifact_hunk_budget_leaves_room_under_10_mb(self) -> None:
        self.assertGreater(limits.ARTIFACT_HUNK_BYTES, 0)
        self.assertLessEqual(limits.ARTIFACT_HUNK_BYTES, 8 * 1024 * 1024)

    def test_PARTIAL_RUNS_AC03_capped_artifact_data_stays_under_10_mb(self) -> None:
        huge = "z" * (4 * 1024 * 1024 + 1)
        rmap = review_map(
            {
                n: (1, [hunk(f"src/{n.lower()}.py", 1, text=huge)])
                for n in ("ALPHA", "BETA", "GAMMA")
            }
        )
        self.assertGreater(len(json.dumps(rmap.to_json())), TEN_MB)
        capped = limits.cap(
            rmap,
            diff_of(rmap),
            [],
            max_files=2,
            max_diff_lines=5000,
            max_bytes=limits.ARTIFACT_HUNK_BYTES,
        )
        trimmed = dataclasses.replace(rmap, hunks=dict(capped.hunks))
        self.assertLess(len(json.dumps(trimmed.to_json()).encode()), TEN_MB)
        assert capped.partial is not None
        self.assertEqual(capped.partial.acs, tuple(counted("BETA", "GAMMA")))
        self.assertEqual(capped.partial.files, ("src/beta.py", "src/gamma.py"))


class SummarySizeCapTest(unittest.TestCase):
    def test_PARTIAL_RUNS_AC03_summary_names_skipped_acs_and_files(self) -> None:
        partial = limits.Partial("size_cap", acs=(ac_id("BETA", 1),), files=("src/beta.py",))
        text = summary.render(notes=[], touched=[], untested=[], findings=[], partials=[partial])
        self.assertIn(ac_id("BETA", 1), text)
        self.assertIn("src/beta.py", text)
        self.assertTrue(any(word in text for word in ("max-files", "max-diff-lines", "size")))
        lower = text.lower()
        self.assertLess(lower.index("partial"), text.index("ACs touched"))


class SizeCapRunTest(PartialRunCase):
    alpha_ids: ClassVar[list[str]] = [ac_id("ALPHA", 1), ac_id("ALPHA", 2)]
    beta_ids: ClassVar[list[str]] = [ac_id("BETA", 1), ac_id("BETA", 2)]

    def project(self, *, alpha_untested: int = 0, beta_untested: int = 0) -> list[FixtureSpec]:
        return [
            FixtureSpec("ALPHA", 2, frozenset({alpha_untested} - {0})),
            FixtureSpec("BETA", 2, frozenset({beta_untested} - {0})),
        ]

    def test_PARTIAL_RUNS_AC03_over_max_files_reviews_fixed_order_within_cap(self) -> None:
        # The first BETA AC has a deterministic finding, so it goes first and takes the one file.
        recorder = Recorder()
        result = self.run_action(
            self.project(beta_untested=1),
            input_env(max_files="1"),
            github=self.seeded(),
            review_one=recorder,
        )
        self.assertEqual(recorder.calls, [ac_id("BETA", 1)])
        self.assert_partial_heads(result.summary)
        for skipped in (*self.alpha_ids, ac_id("BETA", 2)):
            self.assertIn(skipped, result.summary)
        self.assertIn("src/alpha.py", result.summary)

    def test_PARTIAL_RUNS_AC03_over_max_diff_lines_reviews_within_cap(self) -> None:
        # Each code file has 2 changed lines; 3 allows ALPHA only.
        recorder = Recorder()
        result = self.run_action(
            self.project(), input_env(max_diff_lines="3"), github=self.seeded(), review_one=recorder
        )
        self.assertEqual(recorder.calls, self.alpha_ids)
        self.assert_partial_heads(result.summary)
        for skipped in self.beta_ids:
            self.assertIn(skipped, result.summary)
        self.assertIn("src/beta.py", result.summary)

    def test_PARTIAL_RUNS_AC03_analyze_artifact_holds_only_the_capped_data(self) -> None:
        # Design task 1.9, written with FORK-SECURITY: BETA's first AC has a
        # deterministic finding, so BETA takes the one file the cap allows.
        specs = self.project(beta_untested=1)
        result = self.run_action(specs, input_env(mode="analyze", max_files="1"))
        path = self.tmp / "specone-review-artifact" / "artifact.json"
        data = path.read_bytes()
        self.assertLess(len(data), 10 * 1024 * 1024)
        art = json.loads(data)
        diff = parse_diff(FakeGit(commits(specs), merge_base=BASE_SHA).diff(BASE_SHA, HEAD_SHA))
        self.assertEqual(
            [diff_module.file_from_json(item) for item in art["diff"]],
            [d for d in diff if d.path == "src/beta.py"],
        )
        self.assertEqual(
            art["omitted"],
            {
                "acs": sorted([*self.alpha_ids, ac_id("BETA", 2)]),
                "files": ["src/alpha.py"],
                "texts": [],
            },
        )
        self.assertEqual(art["limits"]["max_files"], 1)
        self.assertEqual(art["limits"]["max_bytes"], limits.ARTIFACT_HUNK_BYTES)
        self.assertEqual(set(art["files"]), {"specs/features/beta/spec.md"})
        self.assertEqual(result.code, 0)

    def test_PARTIAL_RUNS_AC03_review_posted_as_partial_naming_skipped_acs_and_files(
        self,
    ) -> None:
        # No finding at all, yet the size-capped review is posted as partial.
        result = self.run_action(
            self.project(), input_env(max_files="1"), github=self.seeded(), review_one=Recorder()
        )
        reviews = result.github.pr_reviews.get(7, [])
        self.assertEqual(len(reviews), 1)
        body = reviews[0]["body"]
        self.assert_partial_heads(body)
        for skipped in self.beta_ids:
            self.assertIn(skipped, body)
        self.assertIn("src/beta.py", body)
        self.assertNotIn("specone-review:summary", body)

    def test_PARTIAL_RUNS_AC03_size_alone_does_not_fail_job(self) -> None:
        result = self.run_action(
            self.project(), input_env(max_files="1"), github=self.seeded(), review_one=Recorder()
        )
        self.assertEqual(result.code, 0)
        self.assert_partial_heads(result.summary)

    def test_PARTIAL_RUNS_AC03_gate_still_decides_on_findings(self) -> None:
        result = self.run_action(
            self.project(beta_untested=1),
            input_env(max_files="1", fail_on="major"),
            github=self.seeded(),
            review_one=Recorder(),
        )
        self.assertEqual(result.code, 1)

    def test_PARTIAL_RUNS_AC03_deterministic_checks_run_on_skipped_acs(self) -> None:
        # The second ALPHA AC and the first BETA AC have no test; the ALPHA one
        # comes first by ID and takes the one file.
        recorder = Recorder()
        result = self.run_action(
            self.project(alpha_untested=2, beta_untested=1),
            input_env(max_files="1"),
            github=self.seeded(),
            review_one=recorder,
        )
        self.assertEqual(recorder.calls, [ac_id("ALPHA", 2)])
        self.assertEqual(result.outputs["findings-count"], "2")
        self.assertEqual(
            result.outputs["acs-untested"].splitlines(), [ac_id("ALPHA", 2), ac_id("BETA", 1)]
        )

    def test_PARTIAL_RUNS_AC03_no_reuse_key_and_pr_state_kept(self) -> None:
        result = self.run_action(
            self.project(beta_untested=1),
            input_env(max_files="1"),
            github=self.seeded(),
            review_one=Recorder(),
        )
        self.assertEqual(self.pr_state(result.github), PrState(OLD_SHA, OLD_KEY))

    def test_PARTIAL_RUNS_AC03_under_caps_reviews_everything(self) -> None:
        recorder = Recorder()
        result = self.run_action(
            self.project(beta_untested=1), input_env(), github=self.seeded(), review_one=recorder
        )
        self.assertEqual(recorder.calls, [ac_id("BETA", 1), *self.alpha_ids, ac_id("BETA", 2)])
        self.assertNotIn("partial", result.summary.lower())
        state = self.pr_state(result.github)
        assert state is not None
        self.assertEqual(state.last_reviewed_sha, HEAD_SHA)


# --- R2 review fixes -----------------------------------------------------


class ConnectionReset:
    """A reply whose `read()` fails the way a reset connection does."""

    def __init__(self, error: BaseException) -> None:
        self.error = error

    def __enter__(self) -> ConnectionReset:  # noqa: D105
        return self

    def __exit__(self, *exc: object) -> None:  # noqa: D105
        return None

    def read(self) -> bytes:
        raise self.error


class RawResponse(ConnectionReset):
    """A reply with a raw body (not JSON)."""

    def __init__(self, body: bytes) -> None:
        super().__init__(AssertionError("unused"))
        self.body = body

    def read(self) -> bytes:
        return self.body


class PostJsonBrokenReplyTest(unittest.TestCase):
    def post(self, response: Any) -> LlmError:
        self.enterContext(mock.patch("urllib.request.urlopen", lambda *a, **k: response))
        with self.assertRaises(LlmError) as caught:
            post_json(f"{API}/v1/messages", {}, {})
        return caught.exception

    def test_PARTIAL_RUNS_AC01_non_json_200_reply_is_llm_error(self) -> None:
        err = self.post(RawResponse(b"<html>proxy error</html>"))
        self.assertIsNone(err.status)
        self.assertTrue(err.retryable)

    def test_PARTIAL_RUNS_AC01_connection_reset_during_read_is_llm_error(self) -> None:
        for error in (ConnectionResetError("reset"), http.client.RemoteDisconnected("closed")):
            with self.subTest(error=type(error).__name__):
                err = self.post(ConnectionReset(error))
                self.assertIsNone(err.status)


class OddRetryAfterTest(unittest.TestCase):
    ODD: ClassVar[tuple[str, ...]] = ("inf", "nan", "-5", "1e999")

    def test_PARTIAL_RUNS_AC01_odd_retry_after_counts_as_absent(self) -> None:
        for value in self.ODD:
            with self.subTest(value=value):
                self.enterContext(
                    mock.patch(
                        "urllib.request.urlopen", ScriptedApi([http_error(429, retry_after=value)])
                    )
                )
                with self.assertRaises(LlmError) as caught:
                    post_json(f"{API}/v1/messages", {}, {})
                self.assertIsNone(caught.exception.retry_after)

    def test_PARTIAL_RUNS_AC02_odd_retry_after_waits_60_seconds(self) -> None:
        for value in self.ODD:
            with self.subTest(value=value):
                sleeps = Sleeps()
                self.enterContext(
                    mock.patch(
                        "urllib.request.urlopen",
                        ScriptedApi([http_error(429, retry_after=value), {"object": {"sha": "c"}}]),
                    )
                )
                HttpGitHub("tok", REPO, API, sleep=sleeps).get_ref("refs/x")
                self.assertEqual(sleeps.seconds, [60])


def secondary_limit_error() -> urllib.error.HTTPError:
    """A 403 secondary rate limit with neither `retry-after` nor `x-ratelimit-remaining`."""
    body = b'{"message": "You have exceeded a secondary rate limit. Please wait."}'
    return urllib.error.HTTPError(
        f"{API}/x", 403, "Forbidden", email.message.Message(), io.BytesIO(body)
    )


class SecondaryLimitTest(unittest.TestCase):
    def test_PARTIAL_RUNS_AC02_headerless_secondary_limit_retried_after_60s(self) -> None:
        sleeps = Sleeps()
        api = ScriptedApi([secondary_limit_error(), {"object": {"sha": "c" * 40}}])
        self.enterContext(mock.patch("urllib.request.urlopen", api))
        self.assertEqual(HttpGitHub("tok", REPO, API, sleep=sleeps).get_ref("refs/x"), "c" * 40)
        self.assertEqual(sleeps.seconds, [60])

    def test_PARTIAL_RUNS_AC02_headerless_secondary_limit_is_not_read_only(self) -> None:
        api = ScriptedApi([secondary_limit_error() for _ in range(4)])
        self.enterContext(mock.patch("urllib.request.urlopen", api))
        with self.assertRaises(GitHubError) as caught:
            HttpGitHub("tok", REPO, API, sleep=Sleeps()).get_ref("refs/x")
        self.assertTrue(caught.exception.rate_limited)
        self.assertFalse(caught.exception.is_forbidden)


class GraphQlRateLimitTest(unittest.TestCase):
    LIMITED: ClassVar[dict[str, Any]] = {
        "errors": [{"type": "RATE_LIMITED", "message": "API rate limit exceeded"}]
    }

    def test_PARTIAL_RUNS_AC02_graphql_rate_limit_retried(self) -> None:
        sleeps = Sleeps()
        viewer = {"data": {"viewer": {"databaseId": 5, "login": "app[bot]"}}}
        self.enterContext(mock.patch("urllib.request.urlopen", ScriptedApi([self.LIMITED, viewer])))
        self.assertEqual(HttpGitHub("tok", REPO, API, sleep=sleeps).bot_account(), (5, "app[bot]"))
        self.assertEqual(sleeps.seconds, [60])

    def test_PARTIAL_RUNS_AC02_graphql_rate_limit_is_not_the_job_token_account(self) -> None:
        # Falling back to github-actions[bot] would ignore an App's own markers.
        self.enterContext(mock.patch("urllib.request.urlopen", ScriptedApi([self.LIMITED] * 4)))
        with self.assertRaises(GitHubError) as caught:
            HttpGitHub("tok", REPO, API, sleep=Sleeps()).bot_account()
        self.assertTrue(caught.exception.rate_limited)
        self.assertEqual(caught.exception.call, "POST /graphql")

    def test_PARTIAL_RUNS_AC02_graphql_rate_limit_in_threads_is_rate_limited(self) -> None:
        self.enterContext(mock.patch("urllib.request.urlopen", ScriptedApi([self.LIMITED] * 4)))
        with self.assertRaises(GitHubError) as caught:
            HttpGitHub("tok", REPO, API, sleep=Sleeps()).review_threads(7)
        self.assertTrue(caught.exception.rate_limited)


class UnmappedFilesCapTest(unittest.TestCase):
    def test_PARTIAL_RUNS_AC03_over_caps_only_through_unmapped_files_is_not_partial(self) -> None:
        rmap = one_file_specs("ALPHA", "BETA")
        docs = [file_diff(f"docs/n{i}.txt", hunk(f"docs/n{i}.txt", 1)) for i in range(5)]
        capped = limits.cap(rmap, diff_of(rmap, *docs), [], max_files=3, max_diff_lines=5000)
        self.assertEqual(list(capped.acs), counted("ALPHA", "BETA"))
        self.assertIsNone(capped.partial)

    def test_PARTIAL_RUNS_AC03_unmapped_files_still_cap_mapped_ones(self) -> None:
        rmap = one_file_specs("ALPHA", "BETA", "GAMMA")
        docs = [file_diff(f"docs/n{i}.txt", hunk(f"docs/n{i}.txt", 1)) for i in range(5)]
        capped = limits.cap(rmap, diff_of(rmap, *docs), [], max_files=2, max_diff_lines=5000)
        self.assertEqual(
            capped.partial,
            limits.Partial("size_cap", acs=(ac_id("GAMMA", 1),), files=("src/gamma.py",)),
        )


if __name__ == "__main__":
    unittest.main()
