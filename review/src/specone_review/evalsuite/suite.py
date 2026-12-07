"""The whole suite: K quality runs, stability, baselines, spend cap and results (EVAL-SUITE).

Quality runs use reuse off: every review gets a new `FakeGitHub`, so no
store or marker carries over. specone-review's K runs come first, then its
stability sequences (reuse on, AC03), then each baseline's K runs.
Agreement (AC04) compares quality runs 1 and 2. Before each review, the
spend cap is checked: when what was spent plus the dearest review so far
would pass it, the suite stops and marks the results incomplete (AC07).

`results.json` (canonical JSON) and `posts.json` (every write each review
made to its stand-in) go to `out`.
"""

from __future__ import annotations

import base64
import json
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from specone_review.errors import log_line
from specone_review.evalsuite import corpus, metrics, stability
from specone_review.evalsuite.corpus import Case
from specone_review.evalsuite.recorded import Repo, build
from specone_review.evalsuite.systems import Outcome, Reviewer
from specone_review.github_fake import FakeGitHub

PRIMARY: Final = "specone-review"
STOPPED: Final = "the spend cap was reached before every review ran; the results are incomplete"


class _CapReached(Exception):  # noqa: N818 - internal signal, not an error
    """The next review could pass the spend cap."""


@dataclass
class _Spend:
    """What the suite spent and the dearest single review so far."""

    cap: Decimal | None
    spent: Decimal = Decimal(0)
    largest: Decimal = Decimal(0)

    def check(self) -> None:
        """Raises `_CapReached` when one more review could pass the cap."""
        if self.cap is not None and self.spent + self.largest > self.cap:
            raise _CapReached

    def add(self, outcome: Outcome) -> None:
        """Counts a review's cost (unknown counts as 0)."""
        cost = outcome.cost_usd or Decimal(0)
        self.spent += cost
        self.largest = max(self.largest, cost)


class _Capped:
    """A reviewer that checks the spend cap before each review and counts after it."""

    def __init__(self, inner: Reviewer, spend: _Spend) -> None:
        self.inner = inner
        self.spend = spend
        self.makes_verdicts: bool = getattr(inner, "makes_verdicts", True)

    def review(self, repo: Repo, sha: str, github: FakeGitHub) -> Outcome:
        self.spend.check()
        outcome = self.inner.review(repo, sha, github)
        self.spend.add(outcome)
        return outcome


def _usd(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _jsonable(value: Any) -> Any:
    """Returns a write's arguments as JSON values (bytes as UTF-8 text, else base64)."""
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return {"base64": base64.b64encode(value).decode("ascii")}
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(item) for item in value]
    if value is None or isinstance(value, bool | int | float | str):
        return value
    return str(value)


def outcome_json(outcome: Outcome) -> dict[str, Any]:
    """Returns an outcome as JSON values."""
    return {
        "comments": [
            {
                "ac_id": c.ac_id,
                "lens": c.lens,
                "path": c.path,
                "start_line": c.start_line,
                "end_line": c.end_line,
                "fingerprint": c.fingerprint,
                "inline": c.inline,
            }
            for c in outcome.comments
        ],
        "new_comments": list(outcome.new_comments),
        "settled": list(outcome.settled),
        "verdicts": dict(sorted(outcome.verdicts.items())),
        "llm_calls": outcome.llm_calls,
        "cost_usd": _usd(outcome.cost_usd),
        "tokens": outcome.tokens,
        "seconds": outcome.seconds,
        "exit_code": outcome.exit_code,
    }


def summary_json(summary: metrics.Summary) -> dict[str, Any]:
    """Returns a summary as JSON values."""
    return {
        "precision": summary.precision,
        "recall": dict(summary.recall),
        "verdict_accuracy": summary.verdict_accuracy,
        "comments_per_pr": summary.comments_per_pr,
        "cost_per_pr_usd": _usd(summary.cost_per_pr_usd),
        "seconds_per_pr": summary.seconds_per_pr,
        "comments": dict(summary.comments),
    }


def _score_json(score: metrics.RunScore) -> dict[str, Any]:
    return {
        "precision": score.precision,
        "recall": dict(score.recall),
        "verdict_accuracy": score.verdict_accuracy,
    }


@dataclass
class _System:
    """One system's runs while the suite goes.

    Attributes:
        failures: One line per review that raised; its case has no outcome.
    """

    name: str
    reviewer: Reviewer
    runs: list[dict[str, Outcome]]
    posts: list[dict[str, Any]]
    failures: list[str] = field(default_factory=list)


def _failed(system: _System, what: str, err: Exception) -> None:
    """Records and logs a review that raised; the suite goes on without its outcome."""
    line = f"{system.name} {what} failed: {type(err).__name__}: {err}"
    system.failures.append(line)
    print(log_line(line))


def _quality_runs(
    system: _System, cases: Sequence[Case], repos: Mapping[str, Repo], k: int
) -> None:
    """Runs K fresh reviews of every case; appends as it goes, so a stop keeps what ran.

    A review that raises (an LLM outage, a timeout of a baseline) leaves its
    case without an outcome and is recorded in `failures`, so one bad review
    never loses a paid suite. Only the spend cap stops the runs; a case the
    cap stopped before it ran gets no posts entry.
    """
    for number in range(1, k + 1):
        outcomes: dict[str, Outcome] = {}
        posts: dict[str, Any] = {}
        system.runs.append(outcomes)
        system.posts.append(posts)
        for case in cases:
            github = FakeGitHub()
            try:
                outcome = system.reviewer.review(repos[case.id], repos[case.id].head_sha, github)
            except _CapReached:
                if github.writes:
                    posts[case.id] = _jsonable(github.writes)
                raise
            except Exception as err:  # one failed review must not end the paid suite
                posts[case.id] = _jsonable(github.writes)
                _failed(system, f"run {number}/{k} case {case.id}", err)
                continue
            posts[case.id] = _jsonable(github.writes)
            outcomes[case.id] = outcome
            print(
                log_line(
                    f"{system.name} run {number}/{k} case {case.id}: "
                    f"{len(outcome.comments)} comments, {outcome.llm_calls} LLM calls, "
                    f"exit {outcome.exit_code}"
                )
            )


def _system_json(system: _System, cases: Sequence[Case]) -> dict[str, Any]:
    verdicts = getattr(system.reviewer, "makes_verdicts", True)
    scores = [metrics.score(cases, run, makes_verdicts=verdicts) for run in system.runs]
    located = [
        metrics.score(cases, run, location_only=True, makes_verdicts=verdicts)
        for run in system.runs
    ]
    agreement = metrics.agreement(system.runs[0], system.runs[1]) if len(system.runs) >= 2 else None
    return {
        "runs": [
            {
                "score": _score_json(score),
                "location": _score_json(where),
                "outcomes": {case_id: outcome_json(o) for case_id, o in sorted(run.items())},
            }
            for score, where, run in zip(scores, located, system.runs, strict=True)
        ],
        "summary": summary_json(metrics.summarize(scores)),
        "location": summary_json(metrics.summarize(located)),
        "agreement": agreement,
    }


def run(
    cases: Sequence[Case],
    primary: Reviewer,
    *,
    baselines: Mapping[str, Reviewer],
    workdir: Path,
    out: Path,
    corpus_root: Path,
    date: str,
    provider: str,
    model: str,
    versions: Mapping[str, str],
    k: int = 3,
    max_total_usd: Decimal | None = None,
) -> dict[str, Any]:
    """Runs the whole suite and writes `results.json` and `posts.json` to `out`.

    Args:
        cases: The corpus cases.
        primary: specone-review (`systems.SpeconeReview`).
        baselines: Name to baseline system; never part of the gate.
        workdir: A folder the suite owns, for repositories and run folders.
        out: Where the results go (created when missing).
        corpus_root: The corpus folder, for its digest.
        date: The run date (YYYY-MM-DD).
        provider: The LLM provider.
        model: The LLM model.
        versions: Tool name to version.
        k: Quality runs per system.
        max_total_usd: The spend cap over the whole suite; None for none.

    Returns:
        The results (JSON values).
    """
    spend = _Spend(max_total_usd)
    workdir.mkdir(parents=True, exist_ok=True)
    for case in cases:
        print(log_line(f"case {case.id} ({case.kind}): {case.title}"))
    repos = {
        case.id: build(case, Path(tempfile.mkdtemp(prefix="repo-", dir=workdir))) for case in cases
    }
    systems = [
        _System(PRIMARY, _Capped(primary, spend), [], []),
        *(_System(name, _Capped(r, spend), [], []) for name, r in baselines.items()),
    ]
    stable: list[stability.StabilityResult] = []
    complete = True
    try:
        _quality_runs(systems[0], cases, repos, k)
        for case in cases:
            folder = Path(tempfile.mkdtemp(prefix="stability-", dir=workdir))
            try:
                stable.append(stability.sequence(case, systems[0].reviewer, folder))
            except _CapReached:
                raise
            except Exception as err:  # one failed sequence must not end the paid suite
                _failed(systems[0], f"stability case {case.id}", err)
                continue
            print(log_line(f"{PRIMARY} stability case {case.id}: re-raised {stable[-1].re_raised}"))
        for system in systems[1:]:
            _quality_runs(system, cases, repos, k)
    except _CapReached:
        complete = False
        print(log_line(STOPPED))
    results_systems = {system.name: _system_json(system, cases) for system in systems}
    mine = results_systems[PRIMARY]
    results_systems[PRIMARY]["stability"] = {
        "re_raised": sum(result.re_raised for result in stable),
        "cases": [dict(stability.as_dict(result)) for result in stable],
    }
    reasons = metrics.gate(
        metrics.summarize([metrics.score(cases, r) for r in systems[0].runs]),
        cases,
        agreement=mine["agreement"] if mine["agreement"] is not None else 1.0,
        stability=stable,
    )
    if mine["agreement"] is None:
        reasons.append("agreement could not be measured: it needs at least 2 quality runs")
    if not complete:
        reasons.append(STOPPED)
    failures = [line for system in systems for line in system.failures]
    if failures:
        complete = False
        reasons.append(f"{len(failures)} review(s) failed; the results are incomplete")
        reasons += failures
    for reason in reasons:
        print(log_line(f"gate: {reason}"))
    results: dict[str, Any] = {
        "date": date,
        "provider": provider,
        "model": model,
        "versions": dict(sorted(versions.items())),
        "corpus": {"size": len(cases), "sha256": corpus.digest(corpus_root)},
        "k": k,
        "complete": complete,
        "max_total_usd": _usd(max_total_usd),
        "spent_usd": str(spend.spent),
        "gate": {"passed": not reasons, "reasons": reasons},
        "systems": results_systems,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(
        json.dumps(results, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    posts = {system.name: system.posts for system in systems}
    (out / "posts.json").write_text(
        json.dumps(posts, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return results


def exit_code(results: Mapping[str, Any]) -> int:
    """0 when the run is complete and the gate passed; else 1."""
    gate = results.get("gate")
    passed = isinstance(gate, Mapping) and gate.get("passed") is True
    return 0 if results.get("complete") is True and passed else 1
