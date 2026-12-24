"""The review pipeline per `mode` (review/ARCHITECTURE.md, Flow).

R1 covers inputs, event, mapping of changed files to ACs, the `ac-tested`
check, the findings store, the gate, the job summary and the outputs.
R2 adds the LLM checks (`checks.AcReviewer`, REVIEW-CHECKS) driven per AC by
`noise.run_passes` under the budget meter (COST-NOISE), the size caps and
partial runs (PARTIAL-RUNS), and reuse and incremental review
(REVIEW-INCREMENTAL). FORK-SECURITY adds the analyze artifact (`fork.py`)
and the fork gate note. FORK-PUBLISH adds `mode: publish`: the pull request,
diff and specone results are rebuilt from GitHub and git objects, the
artifact is only checked against them (`_publish_sources`), and the run
then takes the trusted path. Analyze and publish runs both take their diff
from GitHub's compare, so an honest artifact matches exactly.
"""

from __future__ import annotations

import dataclasses
import re
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from specone_review import (
    __version__,
    budget,
    checks,
    fork,
    gate,
    incremental,
    limits,
    markers,
    noise,
    publish,
    sarif,
    secrets,
    specdoc,
    summary,
)
from specone_review.diff import FileDiff, parse_diff, without_binary
from specone_review.errors import ReviewError, log_line
from specone_review.event import Event
from specone_review.findings import Finding, Severity
from specone_review.fingerprint import short
from specone_review.gitcmd import Git
from specone_review.github import GRAPHQL_CALL, GitHubClient, GitHubError
from specone_review.inputs import Inputs
from specone_review.llm import LlmClient, LlmRequest
from specone_review.mapping import ReviewMap, build_map
from specone_review.outputs import append_summary, write_outputs
from specone_review.specone_cli import SpeconeCli
from specone_review.store import (
    SETTLED,
    StatusContext,
    Store,
    StoreRepo,
    next_statuses,
    read_threads,
    rebuild_from_markers,
    split_settled,
    waive_reason,
)
from specone_review.workspace import head_file, materialize

NO_KEY_NOTE = "LLM checks skipped: no API key"
READ_ONLY_NOTE = (
    "token cannot write to this pull request; use the two-job example for fork pull requests"
)
NOT_USED_NOTE = (
    "findings store not used: the state ref is missing or unreadable; "
    "statuses were rebuilt from this pull request's markers"
)
LLM_MODES = frozenset({"both", "publish"})
"""Modes with an LLM step: never `analyze` (FORK-SECURITY-AC02, FORK-PUBLISH-AC02)."""
FAIL_CLOSED = frozenset({"llm_error", "github_rate_limit", "github_error"})
"""Partial reasons that fail the job unless `fail-on: never` (PARTIAL-RUNS, REVIEW-HARDEN-AC02)."""
NO_PRICE_NOTE = "cost limit not enforced: model {model} has no price; only max-input-tokens applies"
NOT_UPDATED_NOTE = (
    "findings store not updated: the state ref kept moving (3 retries); "
    "statuses are kept in this pull request's markers only"
)


@dataclasses.dataclass(frozen=True)
class RunReport:
    """What one run found and showed, for the evaluation suite (EVAL-SUITE-AC02, AC03).

    Reporting only: it holds values the pipeline already has and changes
    nothing in the run.

    Attributes:
        findings: The open findings after the status rules.
        posted: Fingerprints of the findings the review shows (the selection
            within `min-severity` and `max-comments`).
        settled: Fingerprints of found findings already accepted or waived.
        verdicts: AC ID to verdict, new or carried.
        cost: What the run's LLM calls cost.
        reused: Whether the run reused the last review.
        partials: Why the run is partial; empty for a complete run.
    """

    findings: tuple[Finding, ...]
    posted: tuple[str, ...]
    settled: tuple[str, ...]
    verdicts: Mapping[str, str]
    cost: budget.CostReport
    reused: bool
    partials: tuple[limits.Partial, ...]


def run(
    inputs: Inputs,
    event: Event,
    env: Mapping[str, str],
    *,
    git: Git,
    specone: SpeconeCli,
    github: GitHubClient,
    llm: LlmClient | None,
    workdir: Path,
    reviewer: Callable[[LlmClient], noise.Ask] | None = None,
    prices: Mapping[str, budget.Price] = budget.PRICES,
    report: Callable[[RunReport], None] | None = None,
) -> int:
    """Reviews one pull request and returns the exit code.

    Outputs and the job summary are written before the gate decides, so
    they are there when the job fails (ACTION-IO-AC04, AC05).

    Args:
        inputs: The checked action inputs.
        event: The triggering event.
        env: The environment (`GITHUB_OUTPUT`, `GITHUB_STEP_SUMMARY`).
        git: The repository.
        specone: The specone CLI.
        github: The GitHub API.
        llm: The LLM client (`RetryingClient` in production); None means no
            LLM step. The reviewer gets it wrapped in a `budget.Meter`.
        workdir: An empty directory for the base and head trees.
        reviewer: Given the metered LLM client, returns the `ask` that
            reviews one AC in one pass; `noise.run_passes` calls it
            `reproduce` times per AC (COST-NOISE-AC03, AC04). None means the
            REVIEW-CHECKS lenses (`checks.AcReviewer`).
        prices: Price table keyed by the `llm-model` input (COST-NOISE-AC04, AC06).
        report: Called once at the end of a reviewed or reused run with its
            `RunReport`; None (the action's choice) changes nothing.

    Returns:
        0 when the gate passes; 1 when a counted finding is at or above
        `fail-on`, or the run is partial for an LLM error or a GitHub rate
        limit and `fail-on` is not "never" (PARTIAL-RUNS).

    Raises:
        ReviewError: The event has no pull request, a `mode: publish` event
            is not a pull request's `workflow_run`, GitHub's compare cannot
            be used, or a tool gave unexpected output.
        fork.ArtifactRejected: In `mode: publish`, the analyze artifact failed
            a check; the job summary and empty outputs are written first,
            and nothing is posted or saved (FORK-PUBLISH-AC03).
        GitHubError: A GitHub call failed for a reason other than a
            read-only token.
    """
    analyze = inputs.mode == "analyze"
    # Resolved before any fetch: the artifact never goes into the workspace,
    # which holds the fork's files (FORK-SECURITY-AC02).
    artifact_dir = fork.artifact_dir(env) if analyze else None
    limits_used = {
        "max_files": inputs.max_files,
        "max_diff_lines": inputs.max_diff_lines,
        "max_bytes": limits.ARTIFACT_HUNK_BYTES,
    }
    try:
        if inputs.mode == "publish":
            sources = _publish_sources(
                inputs, event, git=git, specone=specone, github=github, workdir=workdir
            )
        else:
            sources = _sources(
                inputs, event, git=git, specone=specone, github=github, workdir=workdir
            )
    except fork.ArtifactRejected as err:
        _write_rejected(env, err)
        raise
    except GitHubError as err:
        if not (err.rate_limited or err.is_server_error):
            raise
        return _stopped_before_review(inputs, env, err)
    event, base, head = sources.event, sources.merge_base, sources.head
    review_map, diff = sources.review_map, sources.diff
    if review_map is None or event.pr_number is None:
        no_specs = summary.no_specs(inputs.specs_path)
        append_summary(env, f"{no_specs}\n> {summary.FORK_GATE_NOTE}\n" if analyze else no_specs)
        write_outputs(env, _outputs(touched=[], untested=[], found=[], counted=[], cost=_NO_COST))
        if artifact_dir is not None:
            # Written on every analyze run, so the upload step can require it.
            fork.write_artifact(artifact_dir, fork.bare_artifact(event, base, limits_used))
        if report is not None:
            report(RunReport((), (), (), {}, _NO_COST, False, ()))
        return 0

    notes = [NO_KEY_NOTE] if inputs.mode in LLM_MODES and not inputs.api_key else []
    notes += summary.nul_hunk_notes(diff)
    if analyze:
        notes.append(summary.FORK_GATE_NOTE)
    # Fork content never reaches the LLM in a job that holds the key (FORK-SECURITY-AC08).
    fork_in_both = inputs.mode == "both" and event.is_fork
    if fork_in_both:
        notes.append(summary.FORK_BOTH_NOTE)
    # ACs removed at head are not checked: there is nothing left to test.
    touched = sorted(
        (ref.ac_id, review_map.spec_files[spec_id], ref.head_hash)
        for spec_id, refs in review_map.touched.items()
        for ref in refs
        if ref.head_hash is not None
    )
    tested = review_map.tested_at_head
    # The checks that need no LLM run before any LLM call (REVIEW-CHECKS-AC01, AC04).
    # `checks.AcReviewer` screens its own findings; these are screened here (AC06).
    found = list(sources.found)
    _log_dropped(sources.dropped)

    # Deterministic checks ran on every touched AC; only the LLM step is capped.
    capped = limits.cap(
        review_map,
        diff,
        [f.ac_id for f in found if f.ac_id],
        max_files=inputs.max_files,
        max_diff_lines=inputs.max_diff_lines,
        # The analyze artifact holds only hunks that fit its byte budget (PARTIAL-RUNS-AC03).
        max_bytes=limits.ARTIFACT_HUNK_BYTES if analyze else None,
    )
    partials = [capped.partial] if capped.partial else []
    ctx = StatusContext(
        pr_number=event.pr_number,
        sha=event.head_sha,
        date=datetime.now(UTC).date().isoformat(),
        head=head,
        checked=checks.checked(review_map),
        threads=(),
        permissions={},
        bot_login="",
    )
    loaded = _load(inputs, event, github, ctx)
    notes += loaded.notes
    partials += [loaded.partial] if loaded.partial else []
    llm_ran = (
        inputs.mode in LLM_MODES and bool(inputs.api_key) and llm is not None and not fork_in_both
    )
    # Only a run with an LLM step has a result to reuse or narrow (REVIEW-INCREMENTAL).
    key = incremental.reuse_key(incremental.key_parts(inputs, review_map, diff, head))
    settings = incremental.settings_key(inputs)
    decision = (
        incremental.decide(
            loaded.store.prs.get(event.pr_number),
            key,
            base,
            event.head_sha,
            git,
            review_map,
            settings=settings,
        )
        if llm_ran
        else incremental.Decision("full", frozenset(ac_id for ac_id, _, _ in touched))
    )
    reused = decision.plan == "reuse"
    if reused:
        previous = loaded.store.prs[event.pr_number].last_reviewed_sha
        notes.append(summary.reused_note(previous))
    llm_acs = [ac_id for ac_id in capped.acs if ac_id in decision.recheck]
    # A carried finding must still sit on a changed line of this diff: a file
    # reverted since the last review leaves none (REVIEW-INCREMENTAL-AC02).
    carried, _ = checks.screen(decision.carried, diff)
    llm_found: list[Finding] = list(carried)
    verdicts = dict(decision.verdicts)
    unconfirmed: tuple[Finding, ...] = ()
    cost = _NO_COST
    if not reused and llm_ran and llm is not None:
        price = prices.get(inputs.llm_model or "")
        if price is None:
            notes.append(NO_PRICE_NOTE.format(model=summary.code(inputs.llm_model or "")))
        meter = budget.Meter(llm, price, inputs.budget_usd, inputs.max_input_tokens)
        ask = (
            reviewer(meter)
            if reviewer is not None
            else _checks_reviewer(inputs, review_map, diff, head, specone, meter, llm_acs)
        )
        passes = noise.run_passes(llm_acs, ask, inputs.reproduce)
        if isinstance(ask, checks.AcReviewer):
            _log_dropped(ask.dropped)
        llm_found += passes.confirmed
        verdicts.update(passes.verdicts)
        unconfirmed = tuple(_unique(passes.unconfirmed))
        if passes.stop is not None:
            partials.append(limits.Partial(passes.stop, acs=tuple(sorted(passes.not_reviewed))))
        cost = meter.report()
    llm_found = _unique(llm_found)
    found = _unique([*found, *llm_found])

    # Only a complete run advances the pull request's state (REVIEW-INCREMENTAL-AC06).
    # A run without an LLM step records its head SHA but no merge base or key,
    # so the next run with the LLM reviews everything and never reuses it.
    done = (
        incremental.Done(
            event.head_sha,
            base if llm_ran else "",
            key if llm_ran else "",
            tuple(llm_found),
            verdicts,
            settings if llm_ran else "",
        )
        if not partials
        else None
    )
    updated = _next_store(found, loaded, dataclasses.replace(ctx, partial=bool(partials)), done)
    touched_ids = sorted({ac_id for ac_id, _, _ in touched})
    shown = _Shown(
        touched=touched_ids,
        untested=[ac_id for ac_id in touched_ids if ac_id not in tested],
        review_map=review_map,
        unconfirmed=unconfirmed,
        cost=cost,
        verdicts=verdicts,
    )
    # A finding with no line in the diff takes no comment slot (COST-NOISE-AC02).
    lines, _titles = _ac_lines(head, review_map, found)

    def placeable(item: Finding) -> bool:
        return publish.place(item, diff, lines) is not None

    view = _View.of(updated, found, inputs, placeable)
    # Only a trusted run whose reads were not rate limited writes (ACTION-IO-AC07,
    # PARTIAL-RUNS-AC02); the review comes first, the store last (Flow step 8).
    published = _Published()
    stopped = False
    if _trusted(inputs, event) and loaded.partial is None and not loaded.read_only:
        published = _publish(
            inputs,
            event,
            env,
            github,
            loaded=loaded,
            view=view,
            statuses=updated.statuses(),
            diff=diff,
            head=head,
            review_map=review_map,
            body=lambda summary_only, earlier: shown.render(
                view, notes, partials, summary_only=summary_only, earlier=earlier
            ),
            marker=markers.summary_marker(event.head_sha, done.key) if done else None,
            partial=bool(partials),
            reused=reused,
        )
        notes += published.notes
        if published.stop is not None:
            partials.append(published.stop)
            stopped = True
        elif not published.read_only:
            save_notes, save_partial = _save(inputs, github, updated, loaded, event.pr_number)
            notes += save_notes
            if save_partial is not None:
                partials.append(save_partial)
                stopped = True
    if stopped:
        # The GitHub phase ended early: every finding is listed as open (PARTIAL-RUNS-AC02).
        view = _View.of(Store({}, {}), found, inputs, placeable)
    if analyze:
        review_line: str | None = ANALYZE_REVIEW_LINE
    elif published.review_url:
        review_line = f"Review: {published.review_url}"
    elif published.attempted and not stopped and not published.read_only:
        # A run with open findings always has a review (REVIEW-PUBLISH-AC04).
        review_line = NOTHING_POSTED_LINE
    else:
        review_line = None
    append_summary(
        env,
        shown.render(
            view,
            notes,
            partials,
            earlier=published.earlier,
            summary_only=published.summary_only,
            review_line=review_line,
        ),
    )
    write_outputs(
        env,
        _outputs(
            touched=shown.touched,
            untested=shown.untested,
            found=view.open_found,
            counted=view.counted,
            cost=cost,
            reused=reused,
            sarif_file=published.sarif_file,
            review_url=published.review_url,
        ),
    )
    if artifact_dir is not None:
        # Before the gate can fail the job (FORK-SECURITY-AC03).
        payloads = _head_specone(specone, head, diff)
        fork.write_artifact(
            artifact_dir,
            fork.build_artifact(event, base, diff, review_map, capped, head, payloads, limits_used),
        )
    if report is not None:
        report(
            RunReport(
                findings=tuple(view.open_found),
                posted=tuple(f.fingerprint for f in view.selection.inline),
                settled=tuple(f.fingerprint for f in view.settled),
                verdicts=dict(verdicts),
                cost=cost,
                reused=reused,
                partials=tuple(partials),
            )
        )
    fail_closed = any(p.reason in FAIL_CLOSED for p in partials)
    _log_gate(gate.failing(view.counted, inputs.fail_on), inputs.fail_on, fail_closed=fail_closed)
    return gate.exit_code(view.counted, inputs.fail_on, fail_closed=fail_closed)


_SHA_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
"""A full commit SHA (SHA-1 or SHA-256); anything else never reaches a `git` argv."""
REJECTED_NOTE = (
    "**Artifact rejected:** the {check} check failed on field {field}, so nothing was posted "
    "and the findings store was not changed (FORK-PUBLISH). The job log names the reason."
)


@dataclasses.dataclass(frozen=True)
class _Sources:
    """The data a run reviews, before the store, the LLM and the gate (Flow steps 1 to 5).

    Attributes:
        event: The pull request event; in `mode: publish` rebuilt from the
            pull request found through the API.
        merge_base: The merge base the diff starts from.
        head: The head tree, written as plain files.
        diff: Every changed file, in diff order.
        review_map: The map; None when the head tree has no specs.
        found: The screened findings of the checks that need no LLM.
        dropped: What `checks.screen` dropped, per reason.
    """

    event: Event
    merge_base: str
    head: Path
    diff: list[FileDiff]
    review_map: ReviewMap | None
    found: tuple[Finding, ...] = ()
    dropped: Mapping[str, int] = dataclasses.field(default_factory=dict)


def _trusted(inputs: Inputs, event: Event) -> bool:
    """Whether the run may write the store and run the LLM step.

    `mode: publish` is trusted: it runs from the base branch and has
    rebuilt everything it uses (FORK-PUBLISH). `mode: both` is trusted for
    a pull request from this repository only.
    """
    return inputs.mode == "publish" or (inputs.mode == "both" and not event.is_fork)


def _sources(
    inputs: Inputs,
    event: Event,
    *,
    git: Git,
    specone: SpeconeCli,
    github: GitHubClient,
    workdir: Path,
) -> _Sources:
    """Gets the diff and builds the map in `mode: both` and `mode: analyze`.

    `mode: analyze` takes the diff and merge base from GitHub's compare (a
    read the `contents: read` token may make), as the publish job does, so
    an honest artifact matches the publish job's rebuild exactly
    (FORK-PUBLISH-AC02). `mode: both` keeps the local `git diff`.

    Raises:
        ReviewError: The event has no pull request.
        GitHubError: A compare read failed.
    """
    if event.base_sha is None or event.pr_number is None:
        raise ReviewError(f"event {event.name!r} has no pull request to review")
    if inputs.mode == "analyze":
        merge_base, text = _compare(github, event.base_sha, event.head_sha)
        git.fetch(*dict.fromkeys((event.base_sha, merge_base, event.head_sha)))
        return _build(
            inputs, event, merge_base, lambda: text, git=git, specone=specone, workdir=workdir
        )
    git.fetch(event.base_sha, event.head_sha)
    merge_base = git.merge_base(event.base_sha, event.head_sha)
    head_sha = event.head_sha
    return _build(
        inputs,
        event,
        merge_base,
        lambda: git.diff(merge_base, head_sha),
        git=git,
        specone=specone,
        workdir=workdir,
    )


def _publish_sources(
    inputs: Inputs,
    event: Event,
    *,
    git: Git,
    specone: SpeconeCli,
    github: GitHubClient,
    workdir: Path,
) -> _Sources:
    """Rebuilds the review data of a fork pull request (FORK-PUBLISH, Flow steps 1 to 7).

    Every step only reads. The artifact is downloaded and checked, the pull
    request is found through the API, the diff and merge base come from
    GitHub's compare, the trees from git objects, and specone runs on them.
    The artifact is then compared with this rebuild; it is never used in
    its place (decision 0003).

    Raises:
        ReviewError: The event is not a pull request's `workflow_run`, the
            compare diff is too large, or GitHub's merge base is not on the
            base branch.
        fork.ArtifactRejected: The artifact failed a check.
        GitHubError: A read failed.
    """
    info = fork.run_info(event)
    artifact = fork.parse_artifact(fork.fetch_artifact(github, info))
    fork.check_run(artifact, info)
    pull = fork.find_pull(github, event.repo, info, artifact)
    fork.check_limits(artifact, inputs)
    base_sha = _sha(pull["base"]["sha"], "the pull request's base")
    head_sha = _sha(info.head_sha, "workflow_run.head_sha")
    merge_base, text = _compare(github, base_sha, head_sha)
    # Objects only: no checkout, no hooks, no filters (FORK-SECURITY-AC05).
    git.fetch(*dict.fromkeys((base_sha, merge_base, head_sha)))
    if not git.is_ancestor(merge_base, base_sha):
        raise ReviewError(
            f"GitHub's merge base {merge_base} is not on the base branch at {base_sha}; "
            "the base tree and its approvals must come from the base branch"
        )
    rebuilt = Event(
        name=event.name,
        repo=event.repo,
        pr_number=int(pull["number"]),
        base_sha=base_sha,
        head_sha=head_sha,
        head_repo=info.head_repo or "",
        is_fork=True,
        workflow_run=event.workflow_run,
    )
    sources = _build(
        inputs, rebuilt, merge_base, lambda: text, git=git, specone=specone, workdir=workdir
    )
    if sources.review_map is not None:
        capped = limits.cap(
            sources.review_map,
            sources.diff,
            [f.ac_id for f in sources.found if f.ac_id],
            max_files=inputs.max_files,
            max_diff_lines=inputs.max_diff_lines,
            max_bytes=limits.ARTIFACT_HUNK_BYTES,
        )
        expected, omitted = fork.artifact_diff(sources.diff, capped)
        fork.check_diff(artifact, expected, omitted)
        fork.check_trace(artifact, sources.review_map.tested_at_head)
    return sources


def _build(
    inputs: Inputs,
    event: Event,
    merge_base: str,
    diff_text: Callable[[], str],
    *,
    git: Git,
    specone: SpeconeCli,
    workdir: Path,
) -> _Sources:
    """Writes the trees, maps the diff and runs the checks that need no LLM.

    The merge base tree goes to `workdir/base` and the head tree to
    `workdir/head`, as plain files from git objects. `diff_text` is called
    only when the head has specs.
    """
    head = materialize(git, event.head_sha, workdir / "head")
    secrets.use_entries(secrets.config_entries(head), inputs.specs_path)
    if not any((head / inputs.specs_path).rglob("spec.md")):
        return _Sources(event, merge_base, head, [], None)
    base_dir = materialize(git, merge_base, workdir / "base")
    # SECRET-LIST-AC07: the base and head `[secrets] files` adding entries both
    # apply, so a pull request can never drop one; a `!` entry never applies.
    base_entries, head_entries = secrets.config_entries(base_dir), secrets.config_entries(head)
    secrets.use_entries([*base_entries, *head_entries], inputs.specs_path)
    diff = without_binary(parse_diff(diff_text()), base_dir, head)
    # A fork's own state file cannot re-approve an AC (REVIEW-CHECKS-AC04).
    review_map = build_map(
        base_dir, head, diff, specone, inputs.specs_path, head_approvals=not event.is_fork
    )
    # SECRET-LIST-AC07: a head-only entry still hides files, but is reported.
    hidden = secrets.head_only_hidden(
        base_entries, head_entries, ((d.path, d.old_path) for d in diff)
    )
    found, dropped = checks.screen(
        [
            *checks.deterministic(review_map),
            *(checks.secret_entry_hides(e, files, diff) for e, files in hidden.items()),
        ],
        diff,
    )
    return _Sources(event, merge_base, head, diff, review_map, tuple(found), dropped)


def _compare(github: GitHubClient, base: str, head: str) -> tuple[str, str]:
    """Returns GitHub's merge base and the diff of `base...head` (FORK-PUBLISH-AC02).

    Raises:
        ReviewError: The merge base is missing, or GitHub refused the diff
            as too large (406 or 422): the artifact is not at fault.
        GitHubError: Another failure.
    """
    data = github.compare(base, head)
    merge_base = _sha((data.get("merge_base_commit") or {}).get("sha"), "the compare merge base")
    try:
        text = github.compare_diff(base, head)
    except GitHubError as err:
        if err.status in (406, 422):
            raise ReviewError(
                f"compare diff too large: GitHub refused the diff of {base[:7]}...{head[:7]} "
                f"({err.status})"
            ) from None
        raise
    return merge_base, text


def _sha(value: object, what: str) -> str:
    """Returns `value` when it is a full commit SHA, so it is safe in a `git` argv."""
    if not isinstance(value, str) or not _SHA_RE.fullmatch(value):
        raise ReviewError(f"{what} is not a commit SHA: {fork.quote(value)}")
    return value


def _write_rejected(env: Mapping[str, str], err: fork.ArtifactRejected) -> None:
    """Writes the job summary and empty outputs of a rejected artifact (FORK-PUBLISH-AC03).

    The summary names the check and the field, both constants of this
    tool; the detail, which can quote the artifact, stays in the log.
    """
    note = REJECTED_NOTE.format(check=summary.code(err.check), field=summary.code(err.field))
    append_summary(env, f"{summary.TITLE}\n\n> {note}\n")
    write_outputs(env, _outputs(touched=[], untested=[], found=[], counted=[], cost=_NO_COST))


def _stopped_before_review(inputs: Inputs, env: Mapping[str, str], err: GitHubError) -> int:
    """Ends a run whose reads kept failing before the review (PARTIAL-RUNS-AC02).

    A read still rate limited, or still meeting a server error or no reply
    (REVIEW-HARDEN-AC02), writes the summary with its partial and empty
    outputs; nothing is posted. The exit code follows the fail-closed rule.
    """
    partial = _stop(err)
    append_summary(
        env, summary.render(notes=[], touched=[], untested=[], findings=[], partials=[partial])
    )
    write_outputs(env, _outputs(touched=[], untested=[], found=[], counted=[], cost=_NO_COST))
    _log_gate([], inputs.fail_on, fail_closed=True)
    return gate.exit_code([], inputs.fail_on, fail_closed=True)


def _head_specone(specone: SpeconeCli, head: Path, diff: Sequence[FileDiff]) -> dict[str, object]:
    """Returns specone's head `validate`, `trace` and `map` payloads for the analyze artifact.

    specone runs on the head tree again: cheap and deterministic, and
    `build_map` stays unchanged. `map` is None when specone has no `map`
    command (FORK-SECURITY-AC02).
    """
    paths = sorted({p for d in diff for p in (d.path, d.old_path) if p is not None})
    return {
        "validate": specone.validate(head),
        "trace": specone.trace(head),
        "map": specone.map(head, paths) if paths else None,
    }


def _checks_reviewer(
    inputs: Inputs,
    review_map: ReviewMap,
    diff: Sequence[FileDiff],
    head: Path,
    specone: SpeconeCli,
    client: LlmClient,
    order: Sequence[str],
) -> checks.AcReviewer:
    """Returns the REVIEW-CHECKS reviewer whose calls go through the metered `client`.

    A spec whose run makes one LLM call sends its prompt without a cache
    marker: a cache write costs more than it can save (REVIEW-HARDEN-AC04).
    """
    single: set[str] = set()

    def ask(request: LlmRequest) -> str:
        if request.prefix in single:
            request = dataclasses.replace(request, cache=False)
        return client.complete(request).text

    reviewer = checks.AcReviewer(
        review_map,
        diff,
        ask=ask,
        correctness=inputs.correctness,
        stack=specone.stack(head),
        texts=_texts(head, review_map),
        order=order,
    )
    # The reviewer's own call count, so the rule lives in one place (REVIEW-HARDEN F1).
    single.update(
        reviewer.prefix(spec_id)
        for spec_id, count in reviewer.calls().items()
        if count * inputs.reproduce == 1
    )
    return reviewer


def _texts(head: Path, review_map: ReviewMap) -> dict[str, str]:
    """Returns the head text of each touched `spec.md` and each test linked to a touched AC.

    Only regular files inside the head tree are read, so a path from the
    pull request can never pull another file of the runner into a prompt.
    """
    paths = set(review_map.spec_files.values())
    touched = {ref.ac_id for refs in review_map.touched.values() for ref in refs}
    paths |= {p for ac in touched for p in review_map.tested_at_head.get(ac, ())}
    texts: dict[str, str] = {}
    for rel in sorted(paths):
        path = head_file(head, rel)
        if path is not None:
            texts[rel] = path.read_text(encoding="utf-8", errors="replace")
    return texts


_NO_COST = budget.CostReport(
    usd=Decimal(0),
    input_tokens=0,
    cached_input_tokens=0,
    cache_write_input_tokens=0,
    output_tokens=0,
    calls=0,
)
"""The cost of a run that made no LLM call."""


@dataclasses.dataclass(frozen=True)
class _Loaded:
    """The findings store as this run read it.

    Attributes:
        store: The store (empty after a rate limit or a refused read).
        parent: The state ref's commit; None when missing.
        writable: Whether the store may be written.
        ctx: The status context with threads, permissions and the account.
        notes: Notes to add to the summary.
        partial: A `github_rate_limit` `Partial` when reading was rate limited.
        usable: False when the store could not be read at all, so nothing is
            updated or saved.
        bot_id: The user ID of the account the action posts as; 0 when unread.
        read_only: A read was refused for a missing permission, so the run
            writes nothing to GitHub (ACTION-IO-AC07, REVIEW-HARDEN-AC03).
    """

    store: Store
    parent: str | None
    writable: bool
    ctx: StatusContext
    notes: list[str]
    partial: limits.Partial | None = None
    usable: bool = True
    bot_id: int = 0
    read_only: bool = False


def _load(inputs: Inputs, event: Event, github: GitHubClient, ctx: StatusContext) -> _Loaded:
    """Reads the findings store before the LLM step (Flow step 6).

    Every run reads the store, so a waived or accepted finding is settled in
    an analyze or fork run too (FINDINGS-STORE-AC05). A missing or
    unreadable state ref falls back to the trusted markers
    (FINDINGS-STORE-AC06). A read still rate limited after its retries
    leaves an empty store and a `github_rate_limit` `Partial`
    (PARTIAL-RUNS-AC02), and so does one that still meets a server error
    or no reply (`github_error`, REVIEW-HARDEN-AC02). A read refused with a
    403 in an untrusted run, or a GraphQL read refused in any run
    (REVIEW-HARDEN-AC03), leaves an empty store and makes the run read-only
    (ACTION-IO-AC07).

    Raises:
        GitHubError: A GitHub call failed for another reason.
    """
    trusted = _trusted(inputs, event)
    notes = [READ_ONLY_NOTE] if event.is_fork and not trusted else []
    try:
        account = github.bot_account()
        store, parent, writable, ctx, read_notes = _read_store(inputs, github, ctx, account=account)
    except GitHubError as err:
        if err.rate_limited or err.is_server_error:
            return _Loaded(Store({}, {}), None, False, ctx, notes, _stop(err), False)
        graphql = err.call == GRAPHQL_CALL
        if not err.is_forbidden or (trusted and not graphql):
            raise
        if graphql and READ_ONLY_NOTE not in notes:
            notes = [*notes, READ_ONLY_NOTE]
        return _Loaded(Store({}, {}), None, False, ctx, notes, None, False, read_only=True)
    return _Loaded(store, parent, writable, ctx, notes + read_notes, bot_id=account[0])


def _next_store(
    found: Sequence[Finding], loaded: _Loaded, ctx: StatusContext, done: incremental.Done | None
) -> Store:
    """Returns the store after this run's findings and threads (FINDINGS-STORE-AC04, AC05).

    The pull request's state moves only with `done` (REVIEW-INCREMENTAL-AC06).
    A store that could not be read at all is returned as it is.
    """
    if not loaded.usable:
        return loaded.store
    ctx = dataclasses.replace(
        ctx,
        threads=loaded.ctx.threads,
        permissions=loaded.ctx.permissions,
        bot_login=loaded.ctx.bot_login,
    )
    statuses = next_statuses(loaded.store, found, ctx)
    return incremental.advance(Store(statuses.entries, dict(loaded.store.prs)), ctx.pr_number, done)


def _save(
    inputs: Inputs, github: GitHubClient, updated: Store, loaded: _Loaded, updated_pr: int
) -> tuple[list[str], limits.Partial | None]:
    """Saves the store of a trusted run, after publishing (Flow step 8).

    The saved store keeps the state of `updated_pr` and of at most 99 other
    pull requests (`store.prune`, REVIEW-HARDEN-AC06).

    A write refused with a 403 that is not a rate limit gives the read-only
    note (ACTION-IO-AC07). A save still rate limited after its retries is a
    `github_rate_limit` `Partial` (PARTIAL-RUNS-AC02). Any other failure,
    a ref that kept moving included, leaves the store as it was with a note:
    the review is already posted, so the run still ends with its summary and
    outputs (FINDINGS-STORE-AC07, ACTION-IO-AC04).

    Returns:
        The notes to add, and the `Partial` of a rate limit or None.
    """
    if not loaded.usable or not loaded.writable or updated == loaded.store:
        return [], None
    base = loaded.store if loaded.parent is not None else Store({}, {})
    try:
        saved = StoreRepo(github, inputs.state_ref).save(
            updated, loaded.parent, base=base, pr=updated_pr
        )
    except GitHubError as err:
        if err.rate_limited:
            return [], _stop(err)
        if err.is_forbidden:
            return [READ_ONLY_NOTE], None
        print(f"specone-review: findings store not saved: {log_line(str(err))}", file=sys.stderr)
        return [NOT_UPDATED_NOTE], None
    return ([] if saved else [NOT_UPDATED_NOTE]), None


def _unique(found: Sequence[Finding]) -> list[Finding]:
    """Returns the findings with one per fingerprint, the first kept, in order.

    Two hunks or two specs can give the same finding; it is counted, shown
    and posted once (COST-NOISE-AC01, AC02).
    """
    return list({f.fingerprint: f for f in reversed(found)}.values())[::-1]


@dataclasses.dataclass(frozen=True)
class _View:
    """The findings as a run shows and gates them, under one store.

    Attributes:
        open_found: Found findings not accepted or waived.
        settled: Found findings accepted or waived.
        counted: The findings the gate counts (`gate.counted`).
        selection: How the open findings split for posting (`noise.select`).
    """

    open_found: list[Finding]
    settled: list[Finding]
    counted: list[Finding]
    selection: noise.Selection

    @classmethod
    def of(
        cls,
        store: Store,
        found: Sequence[Finding],
        inputs: Inputs,
        placeable: Callable[[Finding], bool] | None = None,
    ) -> _View:
        """Returns the view of `found` under `store`; `placeable` as in `noise.select`."""
        open_found, settled = split_settled(store, found)
        counted = gate.counted(found, statuses=store.statuses(), reproduce=inputs.reproduce)
        selection = noise.select(
            open_found, inputs.min_severity, inputs.max_comments, placeable=placeable
        )
        return cls(open_found, settled, counted, selection)


@dataclasses.dataclass(frozen=True)
class _Shown:
    """What the review body and the job summary show besides the findings."""

    touched: list[str]
    untested: list[str]
    review_map: ReviewMap
    unconfirmed: Sequence[Finding]
    cost: budget.CostReport
    verdicts: Mapping[str, str]

    def render(
        self,
        view: _View,
        notes: Sequence[str],
        partials: Sequence[limits.Partial],
        *,
        earlier: summary.Earlier | None = None,
        summary_only: frozenset[str] = frozenset(),
        review_line: str | None = None,
    ) -> str:
        """Returns the summary markdown (REVIEW-PUBLISH-AC03, AC07)."""
        return summary.render(
            notes=notes,
            touched=self.touched,
            untested=self.untested,
            findings=view.open_found,
            settled=len(view.settled),
            not_covered=self.review_map.not_covered,
            validate_errors=self.review_map.validate_errors,
            partials=partials,
            selection=view.selection,
            unconfirmed=self.unconfirmed,
            cost=self.cost,
            verdicts=self.verdicts,
            touched_how=summary.touched_how(self.review_map),
            earlier=earlier,
            summary_only=summary_only,
            review_line=review_line,
        )


@dataclasses.dataclass(frozen=True)
class _Published:
    """What the publishing step did (REVIEW-PUBLISH).

    Attributes:
        attempted: Publishing ran (a trusted run).
        review_url: The created or updated review's link; empty when none.
        notes: Notes for the job summary.
        stop: A `github_rate_limit` `Partial`; no later write was sent.
        read_only: A write was refused with a 403 (ACTION-IO-AC07).
        summary_only: Fingerprints of selected findings with no line in the diff.
        earlier: Earlier findings by status; None when not read.
        sarif_file: The SARIF file path; empty when none was written.
    """

    attempted: bool = False
    review_url: str = ""
    notes: tuple[str, ...] = ()
    stop: limits.Partial | None = None
    read_only: bool = False
    summary_only: frozenset[str] = frozenset()
    earlier: summary.Earlier | None = None
    sarif_file: str = ""


ANALYZE_REVIEW_LINE = "No review posted: the publish job posts it."
NOTHING_POSTED_LINE = "No review posted: no new findings to post."
SARIF_FILE = "specone-review.sarif"
NO_RUNNER_TEMP_NOTE = "SARIF file not written: RUNNER_TEMP is not set (the upload still ran)"


def _publish(
    inputs: Inputs,
    event: Event,
    env: Mapping[str, str],
    github: GitHubClient,
    *,
    loaded: _Loaded,
    view: _View,
    statuses: Mapping[str, str],
    diff: Sequence[FileDiff],
    head: Path,
    review_map: ReviewMap,
    body: Callable[[frozenset[str], summary.Earlier | None], str],
    marker: str | None,
    partial: bool = False,
    reused: bool = False,
) -> _Published:
    """Posts the review, closes fixed threads and uploads SARIF (Flow step 8, REVIEW-PUBLISH).

    Reads what the action already posted, plans, sends, then builds, writes
    and uploads the SARIF file. Every write goes one at a time; a rate limit
    ends the GitHub phase and a 403 makes the run read-only, except on the
    SARIF upload, which is then only skipped with a note.

    Args:
        inputs: The checked action inputs.
        event: The pull request event.
        env: The environment (`RUNNER_TEMP`).
        github: The GitHub API.
        loaded: The store as read, with threads and the action's account.
        view: The findings under the store after this run.
        statuses: Store status by fingerprint after this run.
        diff: Every changed file.
        head: The head tree.
        review_map: The pull request's map (AC titles and touched specs).
        body: Renders the review markdown from the summary-only fingerprints
            and the earlier counts.
        marker: The summary marker of a complete run; None otherwise.
        partial: The run is partial, so its review is posted even without
            a new comment (PARTIAL-RUNS-AC01, AC03).
        reused: The run reused the last review: when its body (which holds
            the SARIF digest) equals the last summary's, neither the update
            nor the SARIF upload is sent (REVIEW-PUBLISH-AC04, AC06).

    Raises:
        GitHubError: A call failed for another reason.
    """
    pr = event.pr_number or 0  # never 0: `run` returns before this without a pull request
    try:
        posted = publish.read_posted(
            [*github.issue_comments(pr), *github.review_comments(pr)],
            github.reviews(pr),
            loaded.bot_id,
        )
    except GitHubError as err:
        stop = publish.github_stop(err)
        if stop is not None:
            return _Published(attempted=True, stop=stop)
        if not err.is_forbidden:
            raise
        return _Published(attempted=True, notes=(READ_ONLY_NOTE,), read_only=True)
    # Earlier findings: those earlier runs posted, and those the store says an
    # earlier run of this pull request found (a summary-only finding has no marker).
    mine = {fp for fp, e in loaded.store.entries.items() if e.pr == str(pr)}
    earlier = _earlier(
        posted.fingerprints | mine,
        statuses,
        found={f.fingerprint for f in [*view.open_found, *view.settled]},
    )
    lines, titles = _ac_lines(head, review_map, [*view.counted, *view.open_found])
    planned = publish.plan(
        view.selection.inline,
        posted=posted,
        diff=diff,
        ac_lines=lines,
        titles=titles,
        threads=loaded.ctx.threads,
        statuses=statuses,
        reproduce=inputs.reproduce,
        bot_login=loaded.ctx.bot_login,
        partial=partial,
        # No summary yet: a run with open findings or a failing gate still
        # gets one review, without inline comments (REVIEW-PUBLISH-AC04).
        needs_review=bool(view.open_found) or bool(gate.failing(view.counted, inputs.fail_on)),
    )
    doc = (
        sarif.build(
            view.counted,
            heading_lines={ac: first for ac, (first, _last) in lines.items()},
            version=__version__,
        )
        if inputs.sarif
        else None
    )
    sent = publish.send(
        github,
        pr=pr,
        head_sha=event.head_sha,
        plan=planned,
        markdown=body(planned.summary_only, earlier),
        summary_marker=marker,
        sarif_marker=(
            markers.sarif_marker(sarif.digest(doc, event.head_sha)) if doc is not None else None
        ),
        reused=reused,
        bot_id=loaded.bot_id,
    )
    notes = list(sent.notes) + ([READ_ONLY_NOTE] if sent.read_only else [])
    stop = sent.stop
    sarif_file = ""
    if doc is not None:
        temp = env.get("RUNNER_TEMP")
        if temp:
            path = Path(temp) / SARIF_FILE
            sarif.write(doc, path)
            sarif_file = str(path)
        else:
            notes.append(NO_RUNNER_TEMP_NOTE)
        if stop is None and not sent.read_only and not sent.unchanged:

            def upload() -> str | None:
                return sarif.upload(
                    github, doc, commit_sha=event.head_sha, ref=f"refs/pull/{pr}/head"
                )

            def reread() -> str | None:
                # Code scanning keeps one analysis per commit and ref, so a
                # resend replaces rather than doubles it; the re-read only
                # checks the pull request is still there (REVIEW-HARDEN-AC02).
                github.reviews(pr)
                return None

            try:
                reason = publish.resend(upload, reread, time.sleep)
            except GitHubError as err:
                stop = publish.github_stop(err)
                if stop is None:
                    raise
                reason = None
            if reason:
                notes.append(f"SARIF upload skipped: {summary.code(reason)}")
    return _Published(
        attempted=True,
        review_url=sent.review_url,
        notes=tuple(notes),
        stop=stop,
        read_only=sent.read_only,
        summary_only=planned.summary_only,
        earlier=earlier,
        sarif_file=sarif_file,
    )


def _earlier(
    earlier: Iterable[str], statuses: Mapping[str, str], *, found: Iterable[str] = ()
) -> summary.Earlier:
    """Counts the findings of earlier runs by their status after this run (AC03).

    Args:
        earlier: Fingerprints earlier runs posted or recorded for this pull request.
        statuses: Store status by fingerprint after this run.
        found: Fingerprints this run reported; an open earlier one not among
            them is counted as unseen.
    """
    seen = set(found)
    states = {fp: statuses[fp] for fp in set(earlier) if fp in statuses}
    still_open = [fp for fp, state in states.items() if state == "open"]
    return summary.Earlier(
        open=len(still_open),
        fixed=sum(state == "fixed" for state in states.values()),
        settled=sum(state in SETTLED for state in states.values()),
        unseen=sum(fp not in seen for fp in still_open),
    )


def _ac_lines(
    head: Path, review_map: ReviewMap, found: Sequence[Finding]
) -> tuple[dict[str, tuple[int, int]], dict[str, str]]:
    """Returns each AC's section lines and title from the head `spec.md` files.

    The files are the touched specs and the specs of AC-level findings; only
    regular files inside the head tree are read.
    """
    paths = set(review_map.spec_files.values())
    paths |= {f.spec_path for f in found if f.spec_path}
    lines: dict[str, tuple[int, int]] = {}
    titles = {ref.ac_id: ref.title for refs in review_map.touched.values() for ref in refs}
    for rel in sorted(p for p in paths if p):
        path = head_file(head, rel)
        if path is not None:
            text = path.read_text(encoding="utf-8", errors="replace")
            lines.update(specdoc.ac_lines(text))
            for ac in specdoc.parse_acs(text):
                titles.setdefault(ac.ac_id, ac.title)
    return lines, titles


def _stop(err: GitHubError) -> limits.Partial:
    """Returns the `Partial` of a call still rate limited or failing (`publish.github_stop`)."""
    stop = publish.github_stop(err)
    return stop if stop is not None else limits.Partial("github_error", writes=(str(err),))


def _read_store(
    inputs: Inputs,
    github: GitHubClient,
    ctx: StatusContext,
    *,
    account: tuple[int, str] | None = None,
) -> tuple[Store, str | None, bool, StatusContext, list[str]]:
    """Reads the store, or rebuilds it from trusted markers when the ref is unusable.

    The markers come from the action's own conversation comments, inline
    comments and review bodies, so the summary marker of a review is read
    too (FINDINGS-STORE-AC06, REVIEW-PUBLISH-AC03). A rebuild is used when
    it holds a finding or a pull request state, or when the ref is unreadable.

    Args:
        inputs: The checked action inputs.
        github: The GitHub API.
        ctx: The status context without threads, permissions and account.
        account: The action's account when already read; None reads it.

    Returns:
        The store, the state ref's commit (None when missing), whether the
        store may be written, the context with threads, permissions and the
        action's account, and the notes to add.
    """
    bot_id, bot_login = account if account is not None else github.bot_account()
    threads = read_threads(github.review_threads(ctx.pr_number), bot_id)
    deciders = {t.resolved_by for t in threads if t.resolved_by} | {
        r.author for t in threads for r in t.replies if waive_reason(r.body) is not None
    }
    permissions = {login: github.permission(login) for login in sorted(deciders - {bot_login})}
    ctx = dataclasses.replace(
        ctx, threads=tuple(threads), permissions=permissions, bot_login=bot_login
    )
    notes: list[str] = []
    try:
        store, parent = StoreRepo(github, inputs.state_ref).load()
        writable = True
    except GitHubError as err:
        if err.rate_limited or err.is_server_error:
            raise
        store, parent, writable = Store({}, {}), None, False
    except ReviewError:
        store, parent, writable = Store({}, {}), None, False
    if parent is None:
        comments = [
            *github.issue_comments(ctx.pr_number),
            *github.review_comments(ctx.pr_number),
            *github.reviews(ctx.pr_number),
        ]
        rebuilt = rebuild_from_markers(markers.read_markers(comments, bot_id), ctx)
        if rebuilt.entries or rebuilt.prs or not writable:
            store = rebuilt
            notes.append(NOT_USED_NOTE)
    return store, parent, writable, ctx, notes


def _outputs(
    *,
    touched: Sequence[str],
    untested: Sequence[str],
    found: Sequence[Finding],
    counted: Sequence[Finding],
    cost: budget.CostReport,
    reused: bool = False,
    sarif_file: str = "",
    review_url: str = "",
) -> dict[str, str]:
    """Returns every step output (ACTION-IO-AC04); lists are one ID per line."""
    return {
        "findings-count": str(len(found)),
        "blockers-count": str(sum(f.severity == Severity.BLOCKER for f in counted)),
        "acs-touched": "\n".join(touched),
        "acs-untested": "\n".join(untested),
        "cost-usd": budget.format_usd(cost),
        "reused": "true" if reused else "false",
        "sarif-file": sarif_file,
        "review-url": review_url,
    }


def _log_dropped(dropped: Mapping[str, int]) -> None:
    """Logs the findings `checks.screen` dropped, per reason (REVIEW-CHECKS-AC06)."""
    if dropped:
        reasons = ", ".join(f"{reason}={count}" for reason, count in sorted(dropped.items()))
        line = f"dropped {sum(dropped.values())} finding(s): {reasons}"
        print(f"specone-review: {log_line(line)}", file=sys.stderr)


def _log_gate(
    failing: Sequence[Finding], fail_on: Severity | None, *, fail_closed: bool = False
) -> None:
    """Names each finding that fails the gate in the job log (ACTION-IO-AC05).

    A partial run that fails closed says so (PARTIAL-RUNS-AC01, AC02). AC
    IDs and summaries can come from the pull request or the model, so each
    line goes through `errors.log_line` and starts with `specone-review: `
    (FORK-SECURITY-AC06).
    """
    for f in failing:
        line = (
            f"{f.severity.label} {f.lens} {f.ac_id or ''}: {f.summary} "
            f"[{short(f.fingerprint, f.lens)}]"
        )
        print(f"specone-review: {log_line(line)}", file=sys.stderr)
    if failing and fail_on is not None:
        print(
            f"specone-review: {len(failing)} finding(s) at or above fail-on {fail_on.label}",
            file=sys.stderr,
        )
    if fail_closed and fail_on is not None:
        print(
            "specone-review: the review is partial (LLM error or GitHub rate limit); "
            "set fail-on: never to pass partial runs",
            file=sys.stderr,
        )
