"""Job summary markdown: partial-run notes, notes, counts, the open findings and the cost."""

from __future__ import annotations

import html
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from specone_review import markers
from specone_review.budget import CostReport, format_usd
from specone_review.diff import FileDiff
from specone_review.findings import Finding, Severity
from specone_review.fingerprint import short
from specone_review.limits import Partial
from specone_review.mapping import ReviewMap
from specone_review.noise import Selection

TITLE = "## specone-review"
FORK_GATE_NOTE = (
    "Fork pull requests: only the checks that need no LLM (ac-tested, and spec-drift for an "
    "approved AC changed without re-approval) can fail this check; LLM findings are posted by "
    "the publish job and never fail a fork pull request in v1."
)
"""In the summary of every analyze run and in both example workflows (FORK-SECURITY-AC03)."""
FORK_BOTH_NOTE = (
    "Fork pull request in `mode: both`: no LLM call was made, so fork content never reaches "
    "the model in a job that holds the API key; only the checks that need no LLM gate it. "
    "Use the two-job example (examples/specone-review.yml and "
    "examples/specone-review-publish.yml) to review fork pull requests with the LLM."
)
"""In the summary of a `mode: both` run on a fork pull request (FORK-SECURITY-AC08)."""
_PARTIAL_WHY = {
    "llm_error": "an LLM call still failed after 3 retries, so no further LLM calls were made",
    "github_rate_limit": (
        "GitHub rate limit: a call still failed after 3 retries, so no more GitHub writes "
        "were sent and every finding is listed as open"
    ),
    "github_error": (
        "a GitHub call still failed after 3 retries (a server error or no response), so no "
        "more GitHub writes were sent and every finding is listed as open"
    ),
    "size_cap": "the pull request is over `max-files` or `max-diff-lines`",
    "budget": "the `budget-usd` limit was reached",
    "input_tokens": "the `max-input-tokens` limit was reached",
}


def no_specs(specs_path: str) -> str:
    """Returns the summary for a repository without specs (ACTION-IO-AC06)."""
    return (
        f"{TITLE}\n\nNo specone specs found in {code(specs_path)}; add one with `specone new`, "
        "then specone-review checks pull requests against its acceptance criteria.\n"
    )


_MARKDOWN_PUNCT_RE = re.compile(r"([\[\]()!#])")
_ZWSP = "\u200b"


def inert(text: str) -> str:
    """Returns pull request or model text that renders as plain words.

    Backslashes are doubled, HTML is escaped, markers and mentions are
    broken (`markers.escape`), and Markdown link and image syntax
    (`[ ] ( ) !`) and `#` get a backslash, so the text cannot form a live
    link, an image, an issue backlink, a marker or a mention
    (REVIEW-PUBLISH-AC02). Bare URLs still autolink on GitHub.

    Args:
        text: Untrusted text.

    Returns:
        Markdown that shows the same characters.
    """
    text = markers.escape(html.escape(text.replace("\\", "\\\\"), quote=False))
    return _MARKDOWN_PUNCT_RE.sub(r"\\\1", text)


def _cell(text: str) -> str:
    """Returns text from the pull request as inert markdown on one line.

    `inert`, then backticks and pipes cannot open a code span or a table cell.
    """
    text = inert(text)
    return text.replace("`", "\\`").replace("|", "\\|").replace("\r", " ").replace("\n", " ")


_CODE_BREAKS_RE = re.compile(r"<|(?<=--)>|@(?=[A-Za-z0-9])")


def code_safe(text: str) -> str:
    """Returns text for a code span or block that holds no marker, tag or mention.

    A zero-width space goes after each `<`, before the `>` of `-->` and
    after an `@` that starts a name. The text still reads the same inside
    code, but even a raw read of the body finds no marker in it
    (FINDINGS-STORE-AC06, REVIEW-PUBLISH-AC02).
    """
    return _CODE_BREAKS_RE.sub(
        lambda m: f"{_ZWSP}>" if m.group(0) == ">" else f"{m.group(0)}{_ZWSP}", text
    )


def code(text: str) -> str:
    """Returns text from the pull request as a code span that no backtick in it can close.

    A code span shows HTML and mentions as plain text. `<!--` and `-->` get
    a zero-width space, so even a raw read of the body finds no marker in a
    file name or message (FINDINGS-STORE-AC06, REVIEW-PUBLISH-AC02).
    """
    text = text.replace("\r", " ").replace("\n", " ")
    text = text.replace("<!--", f"<{_ZWSP}!--").replace("-->", f"--{_ZWSP}>")
    fence = "`" * (max((len(run) for run in re.findall("`+", text)), default=0) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def reused_note(sha: str) -> str:
    """Returns the note of a reused run (REVIEW-INCREMENTAL-AC04)."""
    return f"reused result of {code(sha[:7])}: nothing relevant changed, so no LLM call was made"


def nul_hunk_notes(diff: Sequence[FileDiff]) -> list[str]:
    """Returns a note per text file whose hunks with a NUL were left out (SECRET-LIST-AC07)."""
    return [
        f"Not reviewed: {d.nul_hunks} hunk{'s' if d.nul_hunks != 1 else ''} of "
        f"{code(d.path)} with a NUL byte."
        for d in diff
        if d.nul_hunks
    ]


def partial_notes(partials: Sequence[Partial]) -> list[str]:
    """Returns one markdown line per reason a run is partial (PARTIAL-RUNS).

    Each names why, the ACs not reviewed, the files skipped and the GitHub
    calls that failed. The review body reuses these lines (REVIEW-PUBLISH).
    """
    lines = []
    for partial in partials:
        parts = [f"**Partial review:** {_PARTIAL_WHY[partial.reason]}."]
        if partial.acs:
            parts.append(f"ACs not reviewed: {', '.join(code(ac) for ac in partial.acs)}.")
        if partial.files:
            parts.append(f"Files skipped: {', '.join(code(path) for path in partial.files)}.")
        if partial.writes:
            parts.append(f"Failed calls: {', '.join(code(call) for call in partial.writes)}.")
        lines.append(" ".join(parts))
    return lines


@dataclass(frozen=True)
class Earlier:
    """Findings posted by earlier runs on this pull request, by status after this run.

    Attributes:
        open: Still open.
        fixed: Fixed.
        settled: Accepted or waived.
        unseen: Of the still open ones, those this run did not report; they
            stay open until their code is gone or their check passes
            (FINDINGS-STORE-AC04).
    """

    open: int
    fixed: int
    settled: int
    unseen: int = 0


UNSEEN_NOTE = (
    "{count} of them were not reported by this run but are not fixed either "
    "(their code is still at head), so they stay open."
)


NOT_COVERED_SHOWN = 50
"""Above this many changed files no spec covers, their list is folded."""

TOUCH_KINDS = ("code", "tests", "spec")
"""How a pull request can touch an AC, in the order the AC table shows them."""


def touched_how(review_map: ReviewMap) -> dict[str, tuple[str, ...]]:
    """Returns how the pull request touches each AC: `code`, `tests` and/or `spec`.

    `code`: a hunk of the AC's spec in a file that is neither its `spec.md`
    nor a test file specone traces. `tests`: a test linked to the AC was
    gained or lost, or a hunk changed one of its tests. `spec`: the AC's
    text was added, changed or removed (REVIEW-PUBLISH-AC03).

    Args:
        review_map: The pull request's map.

    Returns:
        AC ID to the kinds, in `TOUCH_KINDS` order; empty when none applies.
    """
    test_files = {p for paths in review_map.tested_at_head.values() for p in paths}
    test_files |= {p for link in review_map.test_links for p in (*link.gained, *link.lost)}
    linked = {link.ac_id for link in review_map.test_links if link.gained or link.lost}
    in_spec = {
        ac
        for change in review_map.spec_changes
        for ac in (*change.added, *change.changed, *change.removed)
    }
    how: dict[str, tuple[str, ...]] = {}
    for spec_id, refs in review_map.touched.items():
        spec_path = review_map.spec_files.get(spec_id)
        paths = {h.path for h in review_map.hunks.get(spec_id, ())}
        code_changed = any(p != spec_path and p not in test_files for p in paths)
        for ref in refs:
            kinds = {
                "code": code_changed,
                "tests": ref.ac_id in linked
                or bool(paths & set(review_map.tested_at_head.get(ref.ac_id, ()))),
                "spec": ref.ac_id in in_spec,
            }
            how[ref.ac_id] = tuple(kind for kind in TOUCH_KINDS if kinds[kind])
    return how


def severity_line(findings: Sequence[Finding]) -> str:
    """Returns the count of open findings for each of the four severities, worst first."""
    counts = ", ".join(
        f"{severity.label} {sum(f.severity == severity for f in findings)}"
        for severity in sorted(Severity, reverse=True)
    )
    return f"Open findings by severity: {counts}."


def render(
    *,
    notes: Sequence[str],
    touched: Sequence[str],
    untested: Sequence[str],
    findings: Sequence[Finding],
    settled: int = 0,
    not_covered: Sequence[str] = (),
    validate_errors: Mapping[str, Sequence[str]] | None = None,
    partials: Sequence[Partial] = (),
    selection: Selection | None = None,
    unconfirmed: Sequence[Finding] = (),
    cost: CostReport | None = None,
    verdicts: Mapping[str, str] | None = None,
    touched_how: Mapping[str, Sequence[str]] | None = None,
    earlier: Earlier | None = None,
    summary_only: frozenset[str] = frozenset(),
    review_line: str | None = None,
) -> str:
    """Returns the job summary of a run.

    Args:
        notes: What was skipped and why, one line each.
        touched: IDs of the ACs the pull request touches.
        untested: IDs of the touched ACs no test mentions.
        findings: The open findings.
        settled: Found findings already accepted or waived (FINDINGS-STORE-AC05).
        not_covered: Changed files no spec covers, listed once (REVIEW-MAP-AC04).
        validate_errors: Touched spec ID to its `specone validate` errors, each
            listed under its spec (REVIEW-MAP-AC05).
        partials: Why the run is partial; their notes head the summary.
        selection: How `findings` split by `min-severity` and `max-comments`:
            only its `inline` findings get table rows, the `over_limit` ones
            are listed after the table and the `below` ones only counted
            (COST-NOISE-AC01, AC02). None puts every finding in the table.
        unconfirmed: LLM findings one pass reported alone, listed in a
            collapsed block (COST-NOISE-AC03).
        cost: The run's LLM cost and token totals (COST-NOISE-AC06).
        verdicts: AC ID to the model's verdict (REVIEW-CHECKS-AC02). The
            `AC | touched | tested | verdict` table after the findings lists
            every touched AC; an AC without a verdict shows `-`
            (REVIEW-PUBLISH-AC03).
        touched_how: AC ID to how the pull request touches it
            (`touched_how`); None shows `yes`.
        earlier: Findings of earlier runs by status; None leaves the line out.
        summary_only: Fingerprints of shown findings with no line in the
            diff: their rows say "summary only" (REVIEW-PUBLISH-AC01).
        review_line: The line naming the review or why there is none
            (REVIEW-PUBLISH-AC07); None leaves it out.

    Returns:
        Markdown.
    """
    parts = [TITLE, ""]
    parts += [f"> {note}" for note in [*partial_notes(partials), *notes]]
    if notes or partials:
        parts.append("")
    parts.append(
        f"ACs touched: {len(touched)}; untested: {len(untested)}; "
        f"open findings: {len(findings)}; settled: {settled}."
    )
    parts.append(severity_line(findings))
    if earlier is not None:
        line = (
            f"{earlier.open} earlier findings still open, {earlier.fixed} fixed, "
            f"{earlier.settled} settled."
        )
        if earlier.unseen:
            line += " " + UNSEEN_NOTE.format(count=earlier.unseen)
        parts.append(line)
    if cost is not None:
        parts.append(_cost_line(cost))
    if review_line is not None:
        parts.append(review_line)
    rows = findings if selection is None else selection.inline
    if rows:
        parts += ["", "| Severity | Lens | AC | Finding | ID |", "|---|---|---|---|---|"]
        parts += [
            f"| {f.severity.label} | {f.lens} | {_cell(f.ac_id or '')} | {_cell(f.summary)}"
            f"{' (summary only)' if f.fingerprint in summary_only else ''} "
            f"| `{short(f.fingerprint, f.lens)}` |"
            for f in rows
        ]
    if selection is not None and selection.over_limit:
        parts += ["", f"Over `max-comments` ({len(selection.over_limit)}, not posted inline):", ""]
        parts += [_item(f) for f in selection.over_limit]
    if selection is not None and selection.below:
        counts = ", ".join(f"{s.label}: {n}" for s, n in _worst_first(selection.below))
        parts += ["", f"Below `min-severity` (counted here only, not posted): {counts}."]
    if unconfirmed:
        parts += [
            "",
            "<details>",
            f"<summary>Unconfirmed (found by one pass only): {len(unconfirmed)}</summary>",
            "",
        ]
        parts += [_item(f) for f in unconfirmed]
        parts += ["", "</details>"]
    if touched:
        parts += _ac_table(touched, untested, verdicts or {}, touched_how)
    if validate_errors:
        parts += ["", "specone validate errors in touched specs:", ""]
        for spec_id, messages in sorted(validate_errors.items()):
            parts.append(f"- **{_cell(spec_id)}**")
            parts += [f"  - {code(message)}" for message in messages]
    if len(not_covered) > NOT_COVERED_SHOWN:
        # Still one list naming each file once (REVIEW-MAP-AC04), folded.
        parts += [
            "",
            "<details>",
            f"<summary>Changed files no spec covers: {len(not_covered)}</summary>",
            "",
        ]
        parts += [f"- {code(path)}" for path in not_covered]
        parts += ["", "</details>"]
    elif not_covered:
        parts += ["", "Changed files no spec covers:", ""]
        parts += [f"- {code(path)}" for path in not_covered]
    return "\n".join(parts) + "\n"


def _ac_table(
    touched: Sequence[str],
    untested: Sequence[str],
    verdicts: Mapping[str, str],
    how: Mapping[str, Sequence[str]] | None,
) -> list[str]:
    """Returns the AC table: how touched, tested or not, and the verdict or `-`.

    REVIEW-CHECKS-AC02, REVIEW-PUBLISH-AC03.
    """
    rows = ["", "| AC | touched | tested | verdict |", "|---|---|---|---|"]
    for ac in touched:
        kinds = ", ".join(how.get(ac, ())) if how is not None else "yes"
        rows.append(
            f"| {_cell(ac)} | {kinds or '-'} | {'no' if ac in untested else 'yes'} "
            f"| {_cell(verdicts.get(ac, '-'))} |"
        )
    return rows


def _item(found: Finding) -> str:
    """Returns a finding as one list item (no table row)."""
    ac = f" {_cell(found.ac_id)}" if found.ac_id else ""
    return (
        f"- {found.severity.label} {found.lens}{ac}: "
        f"{_cell(found.summary)} `{short(found.fingerprint, found.lens)}`"
    )


def _worst_first(counts: Mapping[Severity, int]) -> list[tuple[Severity, int]]:
    return sorted(counts.items(), reverse=True)


def _cost_line(cost: CostReport) -> str:
    """Returns the cost line: the cost (or "unknown") and the token totals (COST-NOISE-AC06)."""
    usd = format_usd(cost)
    shown = usd if usd == "unknown" else f"{usd} USD"
    return (
        f"LLM cost: {shown}; tokens: input {cost.input_tokens}, "
        f"cached input {cost.cached_input_tokens}, "
        f"cache-write input {cost.cache_write_input_tokens}, "
        f"output {cost.output_tokens}; calls: {cost.calls}."
    )
