"""The spec checks and the optional correctness check (spec: REVIEW-CHECKS).

`deterministic` holds the checks that need no LLM (`ac-tested`, the blocker
`spec-drift`); it runs before any LLM call and in `mode: analyze`.
`AcReviewer` builds one prompt per touched AC (and one correctness prompt per
spec when asked), sends each through the injected `ask`, and turns the
parsed replies into findings; `run.py` drives it through `noise.run_passes`.
`screen` is the last step before the store for every finding (REVIEW-CHECKS-AC06).
"""

from __future__ import annotations

import dataclasses
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from typing import Any, get_args

from specone_review import noise, prompts, replies
from specone_review.diff import FileDiff, Hunk
from specone_review.findings import Finding, Lens, Location, Severity
from specone_review.fingerprint import fingerprint
from specone_review.llm import LlmRequest
from specone_review.mapping import AcRef, ReviewMap

Ask = Callable[[LlmRequest], str | None]
"""Sends one request; returns the reply text, or None when the call was not made."""

INVALID_REPLY = "invalid-reply"
UNPLACEABLE = "unplaceable"
NOT_CHANGED_LINE = "not-changed-line"
NO_EVIDENCE = "no-evidence"
NO_PLACE = "no-location-or-ac"
OUTSIDE_DIFF = "outside-diff"
BAD_FORMAT = "bad-format"

_SLUG_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
_LENSES = frozenset(get_args(Lens))
_NOT_DONE = {"partly": "partly-implemented", "not implemented": "not-implemented"}


def _finished(finding: Finding) -> Finding:
    """Returns the finding with its fingerprint set."""
    return dataclasses.replace(finding, fingerprint=fingerprint(finding))


def ac_tested(ac_id: str, spec_path: str, ac_hash: str) -> Finding:
    """Returns the `ac-tested` finding for a touched AC that no test mentions.

    Args:
        ac_id: The AC ID.
        spec_path: The `spec.md` path, relative to the repository root.
        ac_hash: The hash of the AC's text (`specdoc.ac_hashes`).

    Returns:
        A major, AC-level finding with its fingerprint (FINDINGS-STORE-AC02).
    """
    return _finished(
        Finding(
            lens="ac-tested",
            rule="no-test",
            severity=Severity.MAJOR,
            summary=f"{ac_id} is touched by this pull request and no test mentions it.",
            evidence=f"specone trace: no test mentions {ac_id}",
            origin="deterministic",
            ac_id=ac_id,
            location=None,
            spec_path=spec_path,
            ac_hash=ac_hash,
            passes=1,
            fingerprint="",
        )
    )


def _approval_stale(ref: AcRef | None, ac_id: str, spec_id: str, spec_path: str) -> Finding:
    """Returns the blocker `spec-drift` finding for an approved AC changed without re-approval."""
    base_hash = ref.base_hash if ref else None
    head_hash = ref.head_hash if ref else None
    return _finished(
        Finding(
            lens="spec-drift",
            rule="approval-stale",
            severity=Severity.BLOCKER,
            summary=(
                f"{ac_id} was approved on the base branch and changed in this pull request "
                "without re-approval. Re-approve it with `specone approve` or undo the change."
            ),
            evidence=(
                f"base approval hash: {base_hash or 'unknown'}; "
                f"head AC hash: {head_hash or 'unknown'}; "
                f"`specone validate`: approval_stale for {spec_id}"
            ),
            origin="deterministic",
            ac_id=ac_id,
            location=None,
            spec_path=spec_path,
            ac_hash=head_hash,
            passes=1,
            fingerprint="",
        )
    )


def _drifted(review_map: ReviewMap) -> list[tuple[str, str, str]]:
    """Returns (spec ID, spec path, AC ID) of every changed AC approved on base."""
    return [
        (change.spec_id, change.path, ac_id)
        for change in review_map.spec_changes
        for ac_id in change.changed
        if ac_id in change.approved_on_base
    ]


def deterministic(review_map: ReviewMap) -> list[Finding]:
    """Runs the checks that need no LLM (REVIEW-CHECKS-AC01, AC04).

    Args:
        review_map: The pull request's map.

    Returns:
        An `ac-tested` finding for each touched AC with a head hash that no
        test mentions, sorted by AC ID, then a blocker `spec-drift` finding
        for each changed AC approved on base whose spec has `approval_stale`.
    """
    touched = sorted(
        (ref.ac_id, review_map.spec_files[spec_id], ref.head_hash)
        for spec_id, refs in review_map.touched.items()
        for ref in refs
        if ref.head_hash is not None
    )
    found = [
        ac_tested(ac_id, path, ac_hash)
        for ac_id, path, ac_hash in touched
        if ac_id not in review_map.tested_at_head
    ]
    refs = {ref.ac_id: ref for spec_refs in review_map.touched.values() for ref in spec_refs}
    stale = {change.spec_id for change in review_map.spec_changes if change.approval_stale}
    found += [
        _approval_stale(refs.get(ac_id), ac_id, spec_id, path)
        for spec_id, path, ac_id in _drifted(review_map)
        if spec_id in stale
    ]
    return found


SECRETS_CONFIG = ".specone/config.toml"
HIDES_RULE = "secret-entry-hides-files"
_LISTED_PATHS = 20


def secret_entry_hides(entry: str, files: Sequence[str], diff: Sequence[FileDiff]) -> Finding:
    """Returns the major finding for a head-only `[secrets] files` entry (SECRET-LIST-AC07).

    The entry still hides the files from the model; the finding names the
    entry and the files (count and paths, never their contents) so a
    reviewer sees what the model did not. It points at the added config
    line that holds the entry, else at the config file's first added hunk,
    else at line 1 of the config (a rename or a deletion-only change):
    `screen` never drops it for its place; off the diff it is summary only.

    Args:
        entry: The adding entry that only the head config has.
        files: The changed files it alone hides, sorted.
        diff: Every changed file.
    """
    location = _entry_line(entry, diff)
    shown = ", ".join(files[:_LISTED_PATHS])
    more = f" and {len(files) - _LISTED_PATHS} more" if len(files) > _LISTED_PATHS else ""
    count = f"{len(files)} changed file{'s' if len(files) != 1 else ''}"
    return _finished(
        Finding(
            lens="unrequested-change",
            rule=HIDES_RULE,
            severity=Severity.MAJOR,
            summary=(
                f"The `[secrets] files` entry `{entry}`, added by this pull request, hides "
                f"{count} from the model review: {shown}{more}. Review them by hand, "
                "or move the entry to its own pull request."
            ),
            evidence=(
                f"entry `{entry}` is in the head config only; files it alone hides: "
                + ", ".join(files)
            ),
            origin="deterministic",
            ac_id=None,
            location=location,
            spec_path=None,
            ac_hash=None,
            passes=1,
            fingerprint="",
        )
    )


def _entry_line(entry: str, diff: Sequence[FileDiff]) -> Location:
    """Returns the added config line that holds `entry`, else the config's first hunk anchor.

    With neither, line 1 of the config, which `screen` keeps (SECRET-LIST-AC07).
    """
    hunks = [h for f in diff if f.path == SECRETS_CONFIG for h in f.hunks]
    quoted = (f'"{entry}"', f"'{entry}'")
    for line, text in _added_lines(diff).get(SECRETS_CONFIG, {}).items():
        if any(q in text for q in quoted):
            return Location(SECRETS_CONFIG, line, line, text)
    anchor = next((a for a in map(_hunk_anchor, hunks) if a is not None), None)
    return anchor or Location(SECRETS_CONFIG, 1, 1, f"[secrets] files = [{quoted[0]}]")


def checked(review_map: ReviewMap) -> frozenset[tuple[str, str]]:
    """Returns the `(lens, AC ID)` pairs `deterministic` evaluated.

    An open deterministic finding whose pair is here and that was not found
    again is fixed (FINDINGS-STORE-AC04): an AC now tested, or re-approved.
    """
    pairs = {
        ("ac-tested", ref.ac_id)
        for refs in review_map.touched.values()
        for ref in refs
        if ref.head_hash is not None
    }
    pairs |= {("spec-drift", ac_id) for _spec, _path, ac_id in _drifted(review_map)}
    return frozenset(pairs)


def _hunk_anchor(hunk: Hunk) -> Location | None:
    """Returns where a hunk finding points, or None when the hunk adds no line.

    The range runs from the first to the last non-blank added line, and its
    code is every head line in that range (added and context lines), so the
    fingerprint covers the whole change: a fix to any of those lines makes
    the code "no longer exist at head" (FINDINGS-STORE-AC04), while moving
    it, or adding blank lines above it, keeps the fingerprint (AC01). A
    blank separator line never starts or ends the range. When every added
    line is blank, the first added line is used.
    """
    line = hunk.new_start
    head: list[tuple[int, str]] = []  # head-side lines of the hunk
    added: list[tuple[int, str]] = []
    for text in hunk.lines:
        if text.startswith(("+", " ")):
            head.append((line, text[1:]))
            if text.startswith("+"):
                added.append((line, text[1:]))
            line += 1
    if not added:
        return None
    filled = [number for number, text in added if text.strip()]
    if not filled:
        number, text = added[0]
        return Location(hunk.path, number, number, text)
    first, last = filled[0], filled[-1]
    code = "\n".join(text for number, text in head if first <= number <= last)
    return Location(hunk.path, first, last, code)


def _added_lines(diff: Sequence[FileDiff]) -> dict[str, dict[int, str]]:
    """Returns path to head line number to text, for every added line of the diff."""
    added: dict[str, dict[int, str]] = {}
    for file in diff:
        lines = added.setdefault(file.path, {})
        for hunk in file.hunks:
            number = hunk.new_start
            for text in hunk.lines:
                if text.startswith("+"):
                    lines[number] = text[1:]
                if text.startswith(("+", " ")):
                    number += 1
    return added


def _hunk_name(hunk_id: str, hunk: Hunk) -> str:
    """Returns how evidence names a hunk: its ID, file and head lines."""
    last = hunk.new_start + max(hunk.new_len, 1) - 1
    return f"hunk {hunk_id} in {hunk.path} (head lines {hunk.new_start}-{last})"


def _llm_finding(
    lens: Lens,
    rule: str,
    summary: str,
    evidence: str,
    *,
    ac: AcRef | None,
    location: Location | None,
    spec_path: str | None,
) -> Finding:
    """Returns a major LLM finding; AC-level (spec path and AC hash) when `location` is None."""
    return _finished(
        Finding(
            lens=lens,
            rule=rule,
            severity=Severity.MAJOR,
            summary=summary,
            evidence=evidence,
            origin="llm",
            ac_id=ac.ac_id if ac else None,
            location=location,
            spec_path=spec_path if location is None else None,
            ac_hash=ac.head_hash if ac and location is None else None,
            passes=1,
            fingerprint="",
        )
    )


class _Collector:
    """Collects the findings and drop counts of one `llm_checks` run."""

    def __init__(self) -> None:
        self.findings: list[Finding] = []
        self.dropped: Counter[str] = Counter()

    def drop(self, reason: str, count: int = 1) -> None:
        """Counts `count` drops for `reason`."""
        if count:
            self.dropped[reason] += count

    def on_hunk(
        self, hunk: Hunk, lens: Lens, rule: str, summary: str, evidence: str, ac: AcRef | None
    ) -> None:
        """Adds a finding on the added lines of `hunk`; one without such a line is dropped."""
        location = _hunk_anchor(hunk)
        if location is None:
            self.drop(UNPLACEABLE)
            return
        self.findings.append(
            _llm_finding(lens, rule, summary, evidence, ac=ac, location=location, spec_path=None)
        )


def _review_ac(
    collector: _Collector,
    ac: AcRef,
    reply: replies.AcReply,
    ids: Mapping[str, Hunk],
    spec_path: str,
) -> None:
    """Adds the `ac-implemented` and `contradicts` findings of one AC reply (AC02, AC04)."""
    reason = reply.reason or "the model gave no reason"
    rule = _NOT_DONE.get(reply.verdict)
    if rule is not None:
        hunk = ids.get(reply.evidence_hunk or "")
        collector.findings.append(
            _llm_finding(
                "ac-implemented",
                rule,
                f"{ac.ac_id} ({ac.title}) is {reply.verdict}: {reason}",
                f"{ac.text}\n\nModel: {reason}",
                ac=ac,
                location=_hunk_anchor(hunk) if hunk else None,
                spec_path=spec_path,
            )
        )
    for item in reply.hunks:
        if item.label == "contradicts":
            hunk = ids[item.hunk]
            collector.on_hunk(
                hunk,
                "spec-drift",
                "contradicts",
                f"This change contradicts {ac.ac_id} ({ac.title}): {item.reason}",
                f"{ac.text}\n\nModel on {_hunk_name(item.hunk, hunk)}: {item.reason}",
                ac,
            )


def _unrequested(
    collector: _Collector, labels: Mapping[str, list[replies.HunkLabel]], ids: Mapping[str, Hunk]
) -> None:
    """Adds one finding per hunk that every reply labelling it calls `unrequested` (AC03)."""
    for hunk_id, items in labels.items():
        if all(item.label == "unrequested" for item in items):
            hunk, reason = ids[hunk_id], items[0].reason
            collector.on_hunk(
                hunk,
                "unrequested-change",
                "unrequested",
                f"Which AC needs this change? {reason}",
                f"Every AC review that labelled {_hunk_name(hunk_id, hunk)} called it "
                f"unrequested. Model: {reason}",
                None,
            )


def _correctness(
    collector: _Collector,
    text: str,
    ids: Mapping[str, Hunk],
    added: Mapping[str, Mapping[int, str]],
) -> None:
    """Adds the `correctness` findings of one correctness reply (AC05)."""
    bugs, dropped = replies.parse_bugs(text, ids)
    collector.drop(INVALID_REPLY, dropped)
    for bug in bugs:
        path = ids[bug.hunk].path
        code = added.get(path, {}).get(bug.line)
        # A blank added line has no code to fingerprint: its fingerprint would
        # change whenever blank lines move (FINDINGS-STORE-AC01).
        if code is None or not code.strip():
            collector.drop(NOT_CHANGED_LINE)
            continue
        collector.findings.append(
            _llm_finding(
                "correctness",
                "likely-bug",
                bug.summary,
                f"Failing input: {bug.failing_input}\n{path}:{bug.line}: {code}",
                ac=None,
                location=Location(path, bug.line, bug.line, code),
                spec_path=None,
            )
        )


class AcReviewer:
    """Reviews one AC per call with the LLM lenses: the `ask` of `noise.run_passes`.

    Each call sends the AC's request and turns the reply into the AC's
    verdict and its `ac-implemented` and `contradicts` findings (AC02,
    AC04). `run_passes` calls it once per pass, back to back, so the n-th
    call for an AC is pass n. The spec-level lenses need every AC reply of
    the spec in that pass, so they come with the spec's last AC in `order`:
    `unrequested-change` from that pass's hunk labels (AC03) and, with
    `correctness`, one correctness request (AC05). A spec with a live
    touched AC missing from `order` (capped or not chosen again) gets no
    spec-level lens on this run. Every finding goes through `screen` (AC06).

    Attributes:
        order: The ACs to review, in review order.
        not_reviewed: ACs whose request `ask` did not make (it returned None).
        dropped: Reason to the count of reply items and findings dropped.
    """

    def __init__(
        self,
        review_map: ReviewMap,
        diff: Sequence[FileDiff],
        *,
        ask: Ask,
        correctness: bool,
        stack: Mapping[str, Any],
        texts: Mapping[str, str],
        order: Sequence[str] | None = None,
    ) -> None:
        """Creates the reviewer.

        Args:
            review_map: The pull request's map.
            diff: Every changed file.
            ask: Sends one request; None means the call was not made. It may
                raise `Stopped` or `LlmError`, which end the passes.
            correctness: The `correctness` input.
            stack: The `specone stack detect --json` payload.
            texts: Head text by repository path, for `spec.md` files and the
                tests linked to each AC; missing files are left out.
            order: The ACs to review; None means every live touched AC, in
                spec and AC order.
        """
        self._map = review_map
        self._diff = diff
        self._ask = ask
        self._correctness = correctness
        self._stack = stack
        self._texts = texts
        self._added = _added_lines(diff)
        self._refs = {
            ref.ac_id: (spec_id, ref)
            for spec_id in sorted(review_map.touched)
            for ref in review_map.touched[spec_id]
            if ref.head_hash is not None
        }
        self.order = tuple(self._refs) if order is None else tuple(order)
        listed = set(self.order)
        self._last: dict[str, str] = {}
        for ac in self.order:
            self._last[self._refs[ac][0]] = ac
        self._last = {
            spec: ac
            for spec, ac in self._last.items()
            if all(a in listed for a, (s, _r) in self._refs.items() if s == spec)
        }
        self._ids = {spec: prompts.hunk_ids(review_map.hunks.get(spec, ())) for spec in self._last}
        self._calls: Counter[str] = Counter()
        self._labels: dict[tuple[str, int], dict[str, list[replies.HunkLabel]]] = {}
        self.not_reviewed: list[str] = []
        self.dropped: Counter[str] = Counter()

    def calls(self) -> dict[str, int]:
        """The LLM calls one pass makes per spec (REVIEW-HARDEN-AC04).

        One per AC in `order`, plus the correctness call for a spec whose every
        live touched AC is in `order` and that has hunks.
        """
        counts = Counter(self._refs[ac][0] for ac in self.order if ac in self._refs)
        if self._correctness:
            for spec_id in self._last:
                if self._ids.get(spec_id):
                    counts[spec_id] += 1
        return dict(counts)

    def prefix(self, spec_id: str) -> str:
        """The cached prompt prefix of one spec's calls."""
        ids = self._ids.get(spec_id) or prompts.hunk_ids(self._map.hunks.get(spec_id, ()))
        return prompts.spec_prefix(self._texts.get(self._map.spec_files.get(spec_id, ""), ""), ids)

    def __call__(self, ac_id: str) -> noise.Review:
        """Reviews `ac_id` in its next pass and returns its screened findings and verdict."""
        spec_id, ac = self._refs[ac_id]
        run = self._calls[ac_id]
        self._calls[ac_id] += 1
        ids = self._ids.get(spec_id) or prompts.hunk_ids(self._map.hunks.get(spec_id, ()))
        spec_path = self._map.spec_files.get(spec_id, "")
        spec_text = self._texts.get(spec_path, "")
        tested = self._map.tested_at_head.get(ac_id, ())
        tests = {path: self._texts[path] for path in tested if path in self._texts}
        collector = _Collector()
        verdict: str | None = None
        text = self._ask(prompts.ac_request(spec_text, ac, ids, tests, self._stack))
        labels = self._labels.setdefault((spec_id, run), {})
        if text is None:
            if run == 0:
                self.not_reviewed.append(ac_id)
        else:
            reply, dropped = replies.parse_ac_reply(text, ids)
            collector.drop(INVALID_REPLY, dropped)
            verdict = reply.verdict
            _review_ac(collector, ac, reply, ids, spec_path)
            for item in reply.hunks:
                labels.setdefault(item.hunk, []).append(item)
        if self._last.get(spec_id) == ac_id:
            _unrequested(collector, self._labels.pop((spec_id, run)), ids)
            if self._correctness and ids:
                answer = self._ask(prompts.correctness_request(spec_text, ids, self._stack))
                if answer is not None:
                    _correctness(collector, answer, ids, self._added)
        kept, screened = screen(collector.findings, self._diff)
        self.dropped.update(collector.dropped)
        self.dropped.update(screened)
        return noise.Review(tuple(kept), verdict)


def findings_format_problems(f: Finding) -> list[str]:
    """Returns what breaks the specone findings field rules (CLI-FINDINGS), or [].

    A copy of the documented rules until `specone findings` can be called: a
    known lens, a rule slug, a severity name, a summary, evidence, and a
    file and line or an AC ID.

    Args:
        f: The finding.

    Returns:
        One message per problem.
    """
    problems = []
    if f.lens not in _LENSES:
        problems.append(f"unknown lens {f.lens!r}")
    if not _SLUG_RE.match(f.rule):
        problems.append(f"rule {f.rule!r} is not a slug")
    if not isinstance(f.severity, Severity):
        problems.append(f"unknown severity {f.severity!r}")
    if not f.summary.strip():
        problems.append("summary is empty")
    if not f.evidence.strip():
        problems.append("evidence is empty")
    if f.location is None and not f.ac_id:
        problems.append("needs a file and line or an AC ID")
    if f.location is not None and not 1 <= f.location.start_line <= f.location.end_line:
        problems.append("line range is invalid")
    return problems


def _in_diff(location: Location, diff: Sequence[FileDiff]) -> bool:
    """Whether the location's lines lie inside one head-side hunk of its file."""
    return any(
        hunk.new_start <= location.start_line and location.end_line < hunk.new_start + hunk.new_len
        for file in diff
        if file.path == location.path
        for hunk in file.hunks
    )


def _drop_reason(f: Finding, diff: Sequence[FileDiff]) -> str | None:
    """Returns why `screen` drops a finding, or None when it is kept."""
    if not f.evidence.strip():
        return NO_EVIDENCE
    if f.location is None and not f.ac_id:
        return NO_PLACE
    # A head-only `[secrets]` entry is reported even off the diff (SECRET-LIST-AC07).
    if f.location is not None and f.rule != HIDES_RULE and not _in_diff(f.location, diff):
        return OUTSIDE_DIFF
    if findings_format_problems(f):
        return BAD_FORMAT
    return None


def screen(
    findings: Sequence[Finding], diff: Sequence[FileDiff]
) -> tuple[list[Finding], dict[str, int]]:
    """Keeps only findings with evidence, a place in the diff and a valid format (AC06).

    Args:
        findings: Findings of any check.
        diff: Every changed file.

    Returns:
        The kept findings in their order, and reason to count of the dropped ones.
    """
    kept: list[Finding] = []
    dropped: Counter[str] = Counter()
    for f in findings:
        reason = _drop_reason(f, diff)
        if reason is None:
            kept.append(f)
        else:
            dropped[reason] += 1
    return kept, dict(sorted(dropped.items()))
