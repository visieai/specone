"""The systems under evaluation and what one review gives (EVAL-SUITE-AC02, AC07).

`SpeconeReview` runs the real pipeline: `run.run` with the production
reviewer and the action's default inputs, on a recorded pull request,
against a `FakeGitHub` the caller gives (the local stand-in of AC07). The
environment it passes holds only the three file paths a run writes to; no
GitHub token reaches it. What was shown comes from the run's `RunReport`;
what was newly posted comes from the finding markers in the stand-in's
writes during the run.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, Protocol

from specone_review import run, specdoc
from specone_review.budget import Price
from specone_review.errors import log_line
from specone_review.evalsuite.recorded import Repo, export
from specone_review.event import load_event
from specone_review.findings import Finding, Lens
from specone_review.gitcmd import Git
from specone_review.github_fake import FakeGitHub
from specone_review.inputs import config_specs_dir, env_name, parse_inputs
from specone_review.llm import LlmClient, LlmReply, LlmRequest
from specone_review.specone_cli import SpeconeCli

API_KEY_ENV: Final = env_name("api-key")
"""The variable the LLM key is read from (`SPECONE_REVIEW_API_KEY`)."""
NO_KEY_NOTE: Final = (
    f"note: {API_KEY_ENV} is empty, so specone-review runs without its LLM step "
    "(ACTION-IO-AC07): 0 LLM calls, and its LLM lenses score 0"
)
REPOSITORY: Final = "eval/corpus"
"""The repository name in the events the suite writes."""
FP_RE: Final = re.compile(r"<!-- specone-review:fp=([0-9a-f]{64}) -->")
NOT_POSTS: Final = frozenset({"create_commit", "set_ref", "upload_sarif"})
"""Writes that never show a finding to a person (the store and SARIF)."""


@dataclass(frozen=True)
class Comment:
    """One posted comment, as scored.

    Attributes:
        ac_id: The AC it names, if any.
        lens: The lens; None when the system reports none (PR-Agent).
        path: The file it points at (the `spec.md` for an AC-level finding).
        start_line: First line (an AC-level finding: the AC's heading line).
        end_line: Last line.
        fingerprint: Its fingerprint, for agreement and stability.
        inline: Whether it is an inline comment (else it is listed in the summary).
    """

    ac_id: str | None
    lens: Lens | None
    path: str
    start_line: int
    end_line: int
    fingerprint: str
    inline: bool


@dataclass(frozen=True)
class Outcome:
    """What one review of one pull request gave.

    Attributes:
        comments: Every finding the review shows.
        new_comments: Fingerprints newly posted by this review.
        settled: Fingerprints found and already accepted or waived.
        verdicts: AC ID to verdict.
        llm_calls: LLM calls made.
        cost_usd: What they cost; None when unknown.
        tokens: Input and output tokens the model reported.
        seconds: Wall time of the review.
        exit_code: The run's exit code.
    """

    comments: tuple[Comment, ...]
    new_comments: tuple[str, ...]
    settled: tuple[str, ...]
    verdicts: Mapping[str, str]
    llm_calls: int
    cost_usd: Decimal | None
    tokens: int
    seconds: float
    exit_code: int


class Reviewer(Protocol):
    """A system the suite evaluates."""

    def review(self, repo: Repo, sha: str, github: FakeGitHub) -> Outcome:
        """Reviews the pull request of `repo` at `sha` and returns what it gave."""
        ...


class CountingLlm:
    """An `LlmClient` that counts `complete` calls and passes everything on.

    Attributes:
        calls: Number of `complete` calls so far.
    """

    def __init__(self, inner: LlmClient) -> None:
        """Wraps `inner`."""
        self.inner = inner
        self.calls = 0

    def count_input_tokens(self, request: LlmRequest) -> int:
        """Passes the count on."""
        return self.inner.count_input_tokens(request)

    def complete(self, request: LlmRequest) -> LlmReply:
        """Counts the call and passes it on."""
        self.calls += 1
        return self.inner.complete(request)


def _strings(value: Any) -> Iterator[str]:
    """Yields every string inside a write's arguments."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _strings(item)


def posted_markers(writes: list[tuple[str, tuple[Any, ...]]]) -> tuple[str, ...]:
    """Returns the finding fingerprints in comment writes, in order, once each."""
    found: dict[str, None] = {}
    for method, args in writes:
        if method in NOT_POSTS:
            continue
        for text in _strings(args):
            found.update(dict.fromkeys(FP_RE.findall(text)))
    return tuple(found)


def inline_markers(github: FakeGitHub, pr_number: int) -> frozenset[str]:
    """Returns the fingerprints of the stand-in's inline comments on a pull request."""
    return frozenset(
        fp
        for comment in github.inline_comments.get(pr_number, [])
        for fp in FP_RE.findall(str(comment.get("body", "")))
    )


def comment_for(found: Finding, head: Mapping[str, bytes], inline: bool) -> Comment:
    """Returns the scored form of a finding.

    An AC-level finding sits at its AC's heading line in the head `spec.md`
    (where SARIF places it); line 1 when the heading is gone.
    """
    if found.location is not None:
        path = found.location.path
        start, end = found.location.start_line, found.location.end_line
    else:
        path = found.spec_path or ""
        text = head.get(path, b"").decode("utf-8", errors="replace")
        start = end = (specdoc.ac_line(text, found.ac_id) if found.ac_id else None) or 1
    return Comment(found.ac_id, found.lens, path, start, end, found.fingerprint, inline)


def write_event(path: Path, repo: Repo, sha: str) -> None:
    """Writes a same-repository `pull_request` event payload for `repo` at `sha`."""
    side = {"repo": {"full_name": REPOSITORY}}
    payload = {
        "pull_request": {
            "number": repo.case.pr_number,
            "base": {"sha": repo.base_sha, **side},
            "head": {"sha": sha, **side},
        }
    }
    path.write_text(json.dumps(payload), encoding="utf-8", newline="\n")


class SpeconeReview:
    """specone-review itself: `run.run` with the production reviewer and default inputs."""

    def __init__(
        self,
        llm: LlmClient,
        *,
        specone: SpeconeCli,
        provider: str,
        model: str,
        base_url: str | None,
        workdir: Path,
        prices: Mapping[str, Price],
        clock: Callable[[], float] = time.monotonic,
        api_key: str | None = None,
    ) -> None:
        """Creates the system.

        Args:
            llm: The provider client (`RetryingClient` in a paid run).
            specone: The specone CLI.
            provider: The `llm-provider` input.
            model: The `llm-model` input.
            base_url: The `llm-base-url` input; None for the provider's default.
            workdir: A folder the suite owns; each review gets a new folder in it.
            prices: The price table.
            clock: Seconds, for the review's wall time.
            api_key: The `api-key` input; None reads `SPECONE_REVIEW_API_KEY`.
                Any non-empty value turns the LLM step on; `llm` holds the
                real key, so an offline run with a local stand-in LLM can
                pass a placeholder. Empty: no LLM call (ACTION-IO-AC07), and
                each review prints `NO_KEY_NOTE`.
        """
        self.llm = llm
        self.specone = specone
        self.provider = provider
        self.model = model
        self.base_url = base_url
        self.workdir = workdir
        self.prices = prices
        self.clock = clock
        self._api_key = api_key

    @property
    def api_key(self) -> str:
        """The `api-key` input: the one given, else `SPECONE_REVIEW_API_KEY` now."""
        return self._api_key if self._api_key is not None else os.environ.get(API_KEY_ENV, "")

    def _inputs_env(self) -> dict[str, str]:
        """Returns the action inputs: defaults plus provider, model, base URL and key."""
        env = {
            env_name("llm-provider"): self.provider,
            env_name("llm-model"): self.model,
            API_KEY_ENV: self.api_key,
        }
        if self.base_url:
            env[env_name("llm-base-url")] = self.base_url
        return env

    def review(self, repo: Repo, sha: str, github: FakeGitHub) -> Outcome:
        """Runs the pipeline once on `repo` at `sha` against `github`."""
        if not self.api_key:
            print(log_line(NO_KEY_NOTE), file=sys.stderr)
        start = self.clock()
        self.workdir.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="review-", dir=self.workdir))
        head = export(repo, sha, folder / "head")
        for name in ("output", "summary"):
            (folder / name).write_text("", encoding="utf-8", newline="\n")
        (folder / "work").mkdir()
        (folder / "runner").mkdir()
        event_path = folder / "event.json"
        write_event(event_path, repo, sha)
        event = load_event(
            {
                "GITHUB_EVENT_NAME": "pull_request",
                "GITHUB_EVENT_PATH": str(event_path),
                "GITHUB_REPOSITORY": REPOSITORY,
            }
        )
        inputs = parse_inputs(self._inputs_env(), config_specs_dir(folder / "head"))
        env = {
            "GITHUB_OUTPUT": str(folder / "output"),
            "GITHUB_STEP_SUMMARY": str(folder / "summary"),
            "RUNNER_TEMP": str(folder / "runner"),
        }
        counting = CountingLlm(self.llm)
        reports: list[run.RunReport] = []
        before = len(github.writes)
        code = run.run(
            inputs,
            event,
            env,
            git=Git(repo.workspace),
            specone=self.specone,
            github=github,
            llm=counting,
            workdir=folder / "work",
            prices=self.prices,
            report=reports.append,
        )
        new = posted_markers(github.writes[before:])
        if not reports:
            return Outcome((), new, (), {}, counting.calls, None, 0, self.clock() - start, code)
        report = reports[-1]
        by_fp = {f.fingerprint: f for f in report.findings}
        inline = inline_markers(github, repo.case.pr_number)
        cost = report.cost
        return Outcome(
            comments=tuple(
                comment_for(by_fp[fp], head, fp in inline) for fp in report.posted if fp in by_fp
            ),
            new_comments=new,
            settled=report.settled,
            verdicts=dict(report.verdicts),
            llm_calls=counting.calls,
            cost_usd=cost.usd,
            tokens=cost.input_tokens
            + cost.cached_input_tokens
            + cost.cache_write_input_tokens
            + cost.output_tokens,
            seconds=self.clock() - start,
            exit_code=code,
        )
