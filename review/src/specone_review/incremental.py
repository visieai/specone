"""Incremental review and result reuse (REVIEW-INCREMENTAL).

Pure decisions over the pull request's `PrState`: whether the last
complete result is reused, which ACs the LLM step checks again, and which
earlier LLM findings and verdicts are carried over. Only a complete run
advances the state (AC06).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, cast, get_args

import specone_review
from specone_review import globs, prompts
from specone_review.diff import FileDiff, parse_diff
from specone_review.errors import ReviewError
from specone_review.findings import Finding, Lens, Location, Origin, Severity
from specone_review.gitcmd import Git
from specone_review.inputs import Inputs
from specone_review.mapping import SKIP_GLOBS, ReviewMap
from specone_review.store import PrState, Store

Plan = Literal["reuse", "incremental", "full"]


@dataclass(frozen=True)
class Decision:
    """What the LLM step does on this run.

    Attributes:
        plan: `reuse`, `incremental` or `full`.
        recheck: AC IDs the LLM step checks (empty on reuse).
        carried: Earlier LLM findings kept as they are.
        verdicts: Carried AC verdicts for the AC table.
    """

    plan: Plan
    recheck: frozenset[str]
    carried: tuple[Finding, ...] = ()
    verdicts: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Done:
    """A complete run: the only thing that advances a pull request's state.

    Attributes:
        head_sha: The head SHA reviewed.
        merge_base: The merge base the run diffed against.
        key: The run's reuse key.
        findings: The run's LLM findings (new and carried).
        verdicts: The run's AC verdicts (new and carried).
        settings_key: The run's `settings_key`.
    """

    head_sha: str
    merge_base: str
    key: str
    findings: tuple[Finding, ...]
    verdicts: dict[str, str]
    settings_key: str = ""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _head_hash(head: Path, rel: str) -> str:
    """Returns the SHA-256 of a file's head bytes, or "" when it is gone at head."""
    path = head / rel
    return _sha256(path.read_bytes()) if path.is_file() else ""


def key_parts(
    inputs: Inputs, review_map: ReviewMap, diff: Sequence[FileDiff], head: Path
) -> dict[str, Any]:
    """Returns everything that could change the review result (AC05).

    Head SHA, merge base and the inputs that do not change findings
    (`fail-on`, `sarif`, `mode`, ...) are left out, so a change to a file
    outside the pull request diff or a skip-glob file keeps the key.

    Args:
        inputs: The checked action inputs.
        review_map: The pull request's map.
        diff: Every file of the pull request diff.
        head: The head tree directory.

    Returns:
        Plain JSON data for `reuse_key`.
    """
    paths = {p for d in diff for p in (d.path, d.old_path) if p}
    kept = sorted(p for p in paths if not any(globs.match(g, p) for g in SKIP_GLOBS))
    return {
        "files": {p: _head_hash(head, p) for p in kept},
        "specs": {p: _head_hash(head, p) for p in sorted(set(review_map.spec_files.values()))},
        "acs": {
            ref.ac_id: ref.head_hash or "" for refs in review_map.touched.values() for ref in refs
        },
        **settings_parts(inputs),
    }


def settings_parts(inputs: Inputs) -> dict[str, Any]:
    """Returns the parts of the reuse key that are settings, not content (AC05).

    The specone-review version, the prompt version, the LLM settings and the
    inputs that change results.
    """
    return {
        "version": specone_review.__version__,
        "prompt_version": prompts.PROMPT_VERSION,
        "llm": {
            "llm-provider": inputs.llm_provider,
            "llm-base-url": inputs.llm_base_url,
            "llm-model": inputs.llm_model or "",
        },
        "inputs": {
            "correctness": str(inputs.correctness).lower(),
            "min-severity": inputs.min_severity.label,
            "max-comments": str(inputs.max_comments),
            "reproduce": str(inputs.reproduce),
            "budget-usd": format(inputs.budget_usd.normalize(), "f"),
            "max-input-tokens": str(inputs.max_input_tokens),
            "max-files": str(inputs.max_files),
            "max-diff-lines": str(inputs.max_diff_lines),
        },
    }


def reuse_key(parts: Mapping[str, Any]) -> str:
    """Returns the SHA-256 hex of the canonical JSON (sorted keys) of `parts`."""
    text = json.dumps(parts, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _sha256(text.encode("utf-8"))


def settings_key(inputs: Inputs) -> str:
    """Returns the hash of `settings_parts`: findings made under another one are not carried."""
    return reuse_key(settings_parts(inputs))


def _live(review_map: ReviewMap) -> dict[str, str]:
    """Returns touched AC IDs still at head, mapped to their spec ID."""
    return {
        ref.ac_id: spec_id
        for spec_id, refs in review_map.touched.items()
        for ref in refs
        if ref.head_hash is not None
    }


def choose(review_map: ReviewMap, changed: frozenset[str]) -> frozenset[str]:
    """Returns the touched ACs the changes since the last review choose (AC02).

    An AC is chosen when its spec has a hunk path or its `spec.md` in
    `changed`, or when a test file that mentions it at head is in `changed`.
    ACs removed at head are never chosen.

    Args:
        review_map: The pull request's map (merge base to head).
        changed: Old and new paths of the diff from the last reviewed commit to head.
    """
    chosen: set[str] = set()
    for ac, spec_id in _live(review_map).items():
        spec_paths = {h.path for h in review_map.hunks.get(spec_id, ())}
        spec_paths.add(review_map.spec_files.get(spec_id, ""))
        tests = set(review_map.tested_at_head.get(ac, ()))
        if (spec_paths | tests) & changed:
            chosen.add(ac)
    return frozenset(chosen)


def _carried_from(prev: PrState) -> tuple[tuple[Finding, ...], dict[str, str]]:
    return tuple(decode(item) for item in prev.findings), dict(prev.verdicts)


def _changed_since(git: Git, last: str, head_sha: str) -> frozenset[str] | None:
    """Returns the paths changed from `last` to head, or None when `last` is gone (AC03)."""
    try:
        git.fetch(last)
        if not git.is_ancestor(last, head_sha):
            return None
        return frozenset(
            p for d in parse_diff(git.diff(last, head_sha)) for p in (d.path, d.old_path) if p
        )
    except ReviewError:
        return None


def decide(
    prev: PrState | None,
    key: str,
    merge_base: str,
    head_sha: str,
    git: Git,
    review_map: ReviewMap,
    *,
    settings: str = "",
) -> Decision:
    """Decides the plan of this run's LLM step (AC01 to AC05).

    Args:
        prev: The pull request's state as loaded; None when there is none.
        key: This run's reuse key.
        merge_base: This run's merge base.
        head_sha: This run's head SHA.
        git: The repository (fetch, ancestry, diff from the last reviewed commit).
        review_map: The pull request's map (merge base to head).
        settings: This run's `settings_key`.

    Returns:
        `reuse` when the key is the recorded non-empty one; `full` with
        every touched AC when there is no usable earlier result, the
        settings changed (AC05: findings and verdicts made under other
        settings are not carried), the last reviewed commit is gone or not
        an ancestor, the merge base moved, or no file changed since the last
        review; otherwise `incremental` with the ACs the new changes choose.
    """
    live = _live(review_map)
    full = Decision("full", frozenset(live))
    if prev is None or not prev.merge_base:
        return full
    if key and prev.reuse_key == key:
        carried, verdicts = _carried_from(prev)
        return Decision("reuse", frozenset(), carried, verdicts)
    if prev.settings_key != settings or prev.merge_base != merge_base:
        return full
    changed = _changed_since(git, prev.last_reviewed_sha, head_sha)
    # No file changed since the last review, so the key moved for a version,
    # prompt, LLM or input change: every AC is checked again (AC05).
    if not changed:
        return full
    recheck = choose(review_map, changed)
    kept = set(live) - recheck
    findings, verdicts = _carried_from(prev)
    carried = tuple(
        f for f in findings if (f.ac_id in kept if f.ac_id else _path(f) not in changed)
    )
    return Decision(
        "incremental",
        recheck,
        carried,
        {ac: verdict for ac, verdict in verdicts.items() if ac in kept},
    )


def _path(found: Finding) -> str:
    """Returns the file a finding points at: its code path or its spec path."""
    return found.location.path if found.location is not None else found.spec_path or ""


def advance(store: Store, pr_number: int, done: Done | None) -> Store:
    """Returns the store with the pull request's state after this run (AC01, AC06).

    Args:
        store: The store to update; its entries are kept.
        pr_number: The pull request.
        done: The complete run; None for a failed or partial run, which
            leaves `prs` as given (no SHA, key or findings move).
    """
    if done is None:
        return store
    state = PrState(
        last_reviewed_sha=done.head_sha,
        reuse_key=done.key,
        merge_base=done.merge_base,
        findings=tuple(encode(f) for f in done.findings),
        verdicts=dict(done.verdicts),
        settings_key=done.settings_key,
    )
    return Store(store.entries, {**store.prs, pr_number: state})


def encode(f: Finding) -> dict[str, str]:
    """Returns a finding as a string-only dict without `Location.code` (the store holds no code).

    Fields that are None are left out.
    """
    data = {
        "lens": f.lens,
        "rule": f.rule,
        "severity": f.severity.label,
        "summary": f.summary,
        "evidence": f.evidence,
        "origin": f.origin,
        "passes": str(f.passes),
        "fingerprint": f.fingerprint,
    }
    if f.ac_id is not None:
        data["ac_id"] = f.ac_id
    if f.location is not None:
        data["path"] = f.location.path
        data["start_line"] = str(f.location.start_line)
        data["end_line"] = str(f.location.end_line)
    if f.spec_path is not None:
        data["spec_path"] = f.spec_path
    if f.ac_hash is not None:
        data["ac_hash"] = f.ac_hash
    return data


def decode(d: Mapping[str, str]) -> Finding:
    """Returns the finding `encode` wrote; its location's `code` is empty.

    Raises:
        ReviewError: The data is not an encoded finding.
    """
    try:
        location = (
            Location(d["path"], int(d["start_line"]), int(d["end_line"]), "")
            if "path" in d
            else None
        )
        if d["lens"] not in get_args(Lens) or d["origin"] not in get_args(Origin):
            raise ValueError(f"lens {d['lens']!r}, origin {d['origin']!r}")
        return Finding(
            lens=cast(Lens, d["lens"]),
            rule=d["rule"],
            severity=Severity.parse(d["severity"]),
            summary=d["summary"],
            evidence=d["evidence"],
            origin=cast(Origin, d["origin"]),
            ac_id=d.get("ac_id"),
            location=location,
            spec_path=d.get("spec_path"),
            ac_hash=d.get("ac_hash"),
            passes=int(d["passes"]),
            fingerprint=d["fingerprint"],
        )
    except (KeyError, ValueError) as err:
        raise ReviewError(f"findings store: carried finding is not readable: {err}") from None
