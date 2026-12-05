"""Partial runs: why a run is partial, and the size caps.

PARTIAL-RUNS. `noise.run_passes` stops the LLM step at the first `LlmError`
(AC01); `cap` keeps touched ACs in a fixed order while their hunks fit
`max-files`, `max-diff-lines` and, for the analyze artifact, a byte budget
(AC03).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from specone_review import globs
from specone_review.diff import FileDiff, Hunk
from specone_review.errors import StopReason
from specone_review.mapping import SKIP_GLOBS, ReviewMap

ARTIFACT_HUNK_BYTES = 8 * 1024 * 1024
"""Hunk text an analyze artifact may hold, leaving 2 MB under FORK-PUBLISH-AC03's 10 MB."""


@dataclass(frozen=True)
class Partial:
    """Why a run is partial and what it left out.

    Attributes:
        reason: What stopped the run.
        acs: ACs not reviewed, sorted.
        files: Files skipped by the size caps, sorted.
        writes: GitHub calls that failed.
    """

    reason: StopReason
    acs: tuple[str, ...] = ()
    files: tuple[str, ...] = ()
    writes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Capped:
    """The touched ACs and hunks that fit the size caps.

    Attributes:
        acs: Kept AC IDs, in the fixed review order.
        hunks: Kept hunks by spec ID.
        partial: A `size_cap` `Partial` naming what was skipped; None within the caps.
        full: True only when the whole diff fits every cap, so nothing at
            all was cut, unmapped files included (FORK-PUBLISH-AC03).
    """

    acs: tuple[str, ...]
    hunks: dict[str, tuple[Hunk, ...]]
    partial: Partial | None
    full: bool = False


def _skipped(path: str) -> bool:
    return any(globs.match(pattern, path) for pattern in SKIP_GLOBS)


def _changed(hunks: Iterable[Hunk]) -> int:
    """Returns the `+` and `-` lines of `hunks`; context lines do not count."""
    return sum(1 for h in hunks for line in h.lines if line[:1] in ("+", "-"))


def _size(hunks: Iterable[Hunk]) -> int:
    """Returns the UTF-8 bytes of the hunk text."""
    return sum(len(line.encode()) + 1 for h in hunks for line in h.lines)


def cap(
    review_map: ReviewMap,
    diff: Sequence[FileDiff],
    first: Iterable[str],
    *,
    max_files: int,
    max_diff_lines: int,
    max_bytes: int | None = None,
) -> Capped:
    """Keeps the touched ACs whose hunks fit the caps, in the fixed order (AC03).

    Files matching `mapping.SKIP_GLOBS` are not counted. Within every cap
    all is kept. Otherwise ACs are taken in order (those in `first`, then
    the rest, each sorted by AC ID); each brings its spec's hunks, a file or
    hunk already counted counting once. The first AC that would go over a
    cap and every AC after it are skipped.

    Args:
        review_map: The pull request's map.
        diff: Every changed file.
        first: IDs of ACs with a finding from a check that needs no LLM.
        max_files: The `max-files` input.
        max_diff_lines: The `max-diff-lines` input.
        max_bytes: Hunk text limit (the analyze artifact); None for no limit.

    Returns:
        The kept ACs and hunks and, when an AC or a file mapped to a spec was
        skipped, the `Partial`.
    """
    # ACs removed at head are never reviewed, so they are never "not reviewed".
    spec_of = {
        ref.ac_id: spec
        for spec, refs in review_map.touched.items()
        for ref in refs
        if ref.head_hash is not None
    }
    first_ids = sorted(set(first) & spec_of.keys())
    order = first_ids + sorted(spec_of.keys() - set(first_ids))
    counted = [d for d in diff if not _skipped(d.path)]
    all_hunks = [h for d in counted for h in d.hunks]
    if (
        len(counted) <= max_files
        and _changed(all_hunks) <= max_diff_lines
        and (max_bytes is None or _size(all_hunks) <= max_bytes)
    ):
        return Capped(tuple(order), dict(review_map.hunks), None, full=True)
    files: set[str] = set()
    hunks: set[Hunk] = set()
    lines = size = 0
    kept: list[str] = []
    for ac in order:
        spec_hunks = dict.fromkeys(review_map.hunks.get(spec_of[ac], ()))
        new = [h for h in spec_hunks if h not in hunks and not _skipped(h.path)]
        new_files = {h.path for h in new} - files
        if (
            len(files) + len(new_files) > max_files
            or lines + _changed(new) > max_diff_lines
            or (max_bytes is not None and size + _size(new) > max_bytes)
        ):
            break
        kept.append(ac)
        files |= new_files
        hunks.update(new)
        lines += _changed(new)
        size += _size(new)
    kept_specs = {spec_of[ac] for ac in kept}
    mapped = {h.path for spec_hunks in review_map.hunks.values() for h in spec_hunks}
    skipped_acs = tuple(sorted(order[len(kept) :]))
    skipped_files = tuple(sorted(p for p in mapped - files if not _skipped(p)))
    # Over the caps only through files no spec covers: every AC and mapped
    # file was kept, so nothing was left out and the run is not partial.
    partial = (
        Partial("size_cap", skipped_acs, skipped_files) if skipped_acs or skipped_files else None
    )
    hunks_by_spec = {s: h for s, h in review_map.hunks.items() if s in kept_specs}
    return Capped(tuple(kept), hunks_by_spec, partial)
