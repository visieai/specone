"""Map a pull request to specs and ACs with no LLM (spec: REVIEW-MAP).

`build_map` reads the base and head trees, the diff and specone's JSON
contracts, and returns a `ReviewMap` whose lists and keys are sorted, so the
same input always gives the same result (REVIEW-MAP-AC06).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from specone_review import globs, specdoc
from specone_review.diff import FileDiff, Hunk
from specone_review.errors import ReviewError
from specone_review.specone_cli import SPEC_ID_RE, SpeconeCli, SpeconeStateError

SKIP_GLOBS = (
    "**/*.lock",
    "**/package-lock.json",
    "**/pnpm-lock.yaml",
    "**/go.sum",
    "vendor/**",
    "third_party/**",
    "**/node_modules/**",
    "dist/**",
    "build/**",
    "**/*.min.js",
    "**/*.min.css",
    "**/*_pb2.py",
    "**/*.pb.go",
    ".specone/**",
)
"""Changed files that are never listed as not covered (REVIEW-MAP-AC04)."""


@dataclass(frozen=True)
class AcRef:
    """A touched AC.

    Attributes:
        ac_id: The AC ID.
        title: The heading text after the ID.
        text: The AC section (head text, or base text for a removed AC).
        base_hash: The AC hash at base; None when the AC is not there.
        head_hash: The AC hash at head; None when the AC is not there.
    """

    ac_id: str
    title: str
    text: str
    base_hash: str | None
    head_hash: str | None


@dataclass(frozen=True)
class SpecChange:
    """The AC changes of one changed `spec.md` (REVIEW-MAP-AC03).

    Attributes:
        spec_id: The spec ID.
        path: The `spec.md` path.
        added: IDs of ACs only at head.
        changed: IDs of ACs whose hash differs.
        removed: IDs of ACs only at base.
        approved_on_base: IDs of added, changed or removed ACs that the base
            approval has a hash for.
        approval_stale: Whether head `specone validate` reports `approval_stale`.
    """

    spec_id: str
    path: str
    added: tuple[str, ...]
    changed: tuple[str, ...]
    removed: tuple[str, ...]
    approved_on_base: frozenset[str]
    approval_stale: bool


@dataclass(frozen=True)
class TestLinkChange:
    """The tests an AC gained or lost between base and head (REVIEW-MAP-AC02)."""

    ac_id: str
    gained: tuple[str, ...]
    lost: tuple[str, ...]


@dataclass(frozen=True)
class ReviewMap:
    """What a pull request touches.

    Attributes:
        touched: Spec ID to its touched ACs, sorted by AC ID.
        hunks: Spec ID to the hunks of its changed code, test and spec files.
        spec_files: Spec ID to its `spec.md` path, for every spec in `touched`.
        spec_changes: One entry per changed `spec.md`, sorted by spec ID.
        test_links: ACs that gained or lost tests, sorted by AC ID.
        tested_at_head: AC ID to the test files that mention it at head.
        not_covered: Changed files no spec covers, sorted after AC04 skips.
        validate_errors: Touched spec ID to its head `specone validate` errors, and
            a note when specone could not read its base approval state.
    """

    touched: dict[str, tuple[AcRef, ...]]
    hunks: dict[str, tuple[Hunk, ...]]
    spec_files: dict[str, str]
    spec_changes: tuple[SpecChange, ...]
    test_links: tuple[TestLinkChange, ...]
    tested_at_head: dict[str, tuple[str, ...]]
    not_covered: tuple[str, ...]
    validate_errors: dict[str, tuple[str, ...]]

    def to_json(self) -> dict[str, Any]:
        """Returns the map as plain JSON data with a stable key order."""
        return {
            "touched": {k: [dataclasses.asdict(r) for r in v] for k, v in self.touched.items()},
            "hunks": {k: [_hunk_json(h) for h in v] for k, v in self.hunks.items()},
            "spec_files": dict(self.spec_files),
            "spec_changes": [
                {
                    "spec_id": c.spec_id,
                    "path": c.path,
                    "added": list(c.added),
                    "changed": list(c.changed),
                    "removed": list(c.removed),
                    "approved_on_base": sorted(c.approved_on_base),
                    "approval_stale": c.approval_stale,
                }
                for c in self.spec_changes
            ],
            "test_links": [
                {"ac_id": t.ac_id, "gained": list(t.gained), "lost": list(t.lost)}
                for t in self.test_links
            ],
            "tested_at_head": {k: list(v) for k, v in self.tested_at_head.items()},
            "not_covered": list(self.not_covered),
            "validate_errors": {k: list(v) for k, v in self.validate_errors.items()},
        }


def _hunk_json(hunk: Hunk) -> dict[str, Any]:
    return {**dataclasses.asdict(hunk), "lines": list(hunk.lines)}


def build_map(
    base: Path,
    head: Path,
    diff: Sequence[FileDiff],
    specone: SpeconeCli,
    specs_path: str,
    *,
    head_approvals: bool = True,
) -> ReviewMap:
    """Maps a pull request to the specs and ACs it touches.

    Args:
        base: The base tree (merge base), written as plain files.
        head: The head tree, written as plain files.
        diff: The changed files from base to head, in any order.
        specone: The specone CLI, run on each tree with `--root`.
        specs_path: The specs folder, relative to the tree root.
        head_approvals: Whether a re-approval in the head state file counts.
            False for a fork pull request, which controls that file: a
            changed approved AC is then stale unless the base approval
            already holds its head hash (REVIEW-CHECKS-AC04).

    Returns:
        The map.
    """
    files = sorted(diff, key=lambda f: (f.path, f.old_path or ""))
    spec_glob = _spec_glob(specs_path)
    spec_folder_globs = tuple(
        sorted(
            {
                f"{spec.parent.relative_to(tree).as_posix()}/**"
                for tree in (base, head)
                for spec in (tree / specs_path).rglob("spec.md")
                if spec.is_file()
            }
        )
    )
    paths = sorted({p for f in files for p in (f.path, f.old_path) if p is not None})
    owners, spec_files = _owners(head, specone, specs_path, paths)

    hunks: dict[str, list[Hunk]] = {}
    spec_files_changed: list[FileDiff] = []
    for f in files:
        if globs.match(spec_glob, f.path):
            spec_files_changed.append(f)
            continue
        for spec_id in sorted({s for p in (f.path, f.old_path) if p for s in owners.get(p, ())}):
            hunks.setdefault(spec_id, []).extend(f.hunks)

    refs: dict[str, dict[str, AcRef]] = {}
    for spec_id in hunks:
        refs[spec_id] = _all_refs(base, head, spec_files.get(spec_id))
    head_validate = specone.validate(head)
    stale = {
        i.get("spec_id")
        for i in head_validate.get("issues", [])
        if i.get("code") == "approval_stale"
    }
    changes: list[SpecChange] = []
    errors: dict[str, list[str]] = {}
    for f in spec_files_changed:
        problems: list[str] = []
        change, change_refs = _spec_change(
            base, head, f, specone, stale, problems, head_approvals=head_approvals
        )
        if change is None:
            continue
        errors.setdefault(change.spec_id, []).extend(problems)
        changes.append(change)
        spec_files.setdefault(change.spec_id, change.path)
        hunks.setdefault(change.spec_id, []).extend(f.hunks)
        refs.setdefault(change.spec_id, {}).update(change_refs)

    base_links = links(specone.trace(base))
    head_links = links(specone.trace(head))
    test_links = []
    for ac_id in sorted(base_links.keys() | head_links.keys()):
        before, after = base_links.get(ac_id, set()), head_links.get(ac_id, set())
        if before != after:
            test_links.append(
                TestLinkChange(ac_id, tuple(sorted(after - before)), tuple(sorted(before - after)))
            )

    touched_ids = set(hunks) | {c.spec_id for c in changes}
    for i in head_validate.get("issues", []):
        if i.get("severity") == "error" and i.get("spec_id") in touched_ids:
            errors.setdefault(str(i["spec_id"]), []).append(str(i.get("message", "")))

    covered = {p for p, ids in owners.items() if ids}
    not_covered = tuple(
        p
        for p in paths
        if p not in covered
        and not globs.match(spec_glob, p)
        and not any(globs.match(g, p) for g in (*SKIP_GLOBS, *spec_folder_globs))
    )
    touched = {k: tuple(v[ac_id] for ac_id in sorted(v)) for k, v in sorted(refs.items()) if v}
    return ReviewMap(
        touched=touched,
        hunks={k: tuple(v) for k, v in sorted(hunks.items())},
        spec_files={k: spec_files[k] for k in sorted(touched) if k in spec_files},
        spec_changes=tuple(sorted(changes, key=lambda c: (c.spec_id, c.path))),
        test_links=tuple(test_links),
        tested_at_head={k: tuple(sorted(v)) for k, v in sorted(head_links.items()) if v},
        not_covered=not_covered,
        validate_errors={k: tuple(v) for k, v in sorted(errors.items()) if v},
    )


def _spec_glob(specs_path: str) -> str:
    prefix = specs_path.strip("/")
    return "**/spec.md" if prefix in ("", ".") else f"{prefix}/**/spec.md"


def _read(tree: Path, rel: str | None) -> str | None:
    if rel is None or not (tree / rel).is_file():
        return None
    return _read_text(tree / rel, rel)


def _read_text(path: Path, rel: str) -> str:
    """Returns the UTF-8 text of `path`; `rel` names it in the error.

    Raises:
        ReviewError: The file is not UTF-8 text (ACTION-HARDENING-AC02).
    """
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ReviewError(f"{rel} is not UTF-8 text") from None


def _owners(
    head: Path, specone: SpeconeCli, specs_path: str, paths: Sequence[str]
) -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
    """Returns file to spec IDs, and spec ID to `spec.md` path (REVIEW-MAP-AC01).

    `specone map` on head decides when specone has it; otherwise each spec's
    front matter `code:` and `tests:` globs do, with specone's glob rules.
    """
    if not paths:
        return {}, {}
    mapped = specone.map(head, paths)
    if mapped is not None:
        # specone echoes `./-x` for a file passed as `./-x` (`SpeconeCli.map`).
        owners = {
            str(e["file"]).removeprefix("./"): tuple(sorted(e["specs"])) for e in mapped["files"]
        }
        return owners, {str(s["id"]): str(s["file"]) for s in mapped["specs"]}
    spec_globs: list[tuple[str, list[str]]] = []
    spec_files: dict[str, str] = {}
    for path in sorted((head / specs_path).rglob("spec.md")):
        rel = path.relative_to(head).as_posix()
        meta = specdoc.front_matter(_read_text(path, rel))
        spec_id = meta.get("id")
        if not isinstance(spec_id, str) or not spec_id:
            continue
        entries = [e for key in ("code", "tests") for e in _as_list(meta.get(key, []))]
        spec_globs.append((spec_id, [f"{e}**" if e.endswith("/") else e for e in entries]))
        spec_files.setdefault(spec_id, rel)
    owners = {
        p: tuple(sorted({i for i, gs in spec_globs if any(globs.match(g, p) for g in gs)}))
        for p in paths
    }
    return owners, spec_files


def _as_list(value: str | list[str]) -> list[str]:
    return [value] if isinstance(value, str) else value


def _all_refs(base: Path, head: Path, rel: str | None) -> dict[str, AcRef]:
    """Returns every AC of a spec at head, with its base hash when it is there."""
    head_text = _read(head, rel)
    if head_text is None:
        return {}
    base_hashes = specdoc.ac_hashes(_read(base, rel) or "")
    return {
        ac.ac_id: AcRef(ac.ac_id, ac.title, ac.text, base_hashes.get(ac.ac_id), ac.hash)
        for ac in specdoc.parse_acs(head_text)
    }


STATE_UNREADABLE = (
    "specone could not read the base approval state of {spec} ({error}); its changed ACs "
    "count as not approved, so spec-drift was not checked for them"
)


def _spec_change(
    base: Path,
    head: Path,
    f: FileDiff,
    specone: SpeconeCli,
    stale: Iterable[object],
    problems: list[str],
    *,
    head_approvals: bool = True,
) -> tuple[SpecChange | None, dict[str, AcRef]]:
    """Returns the AC changes of one changed `spec.md` and their refs (REVIEW-MAP-AC03).

    A base state specone cannot read is added to `problems`, not hidden.
    Without `head_approvals`, an approved AC whose head hash the base
    approval does not hold is stale, whatever head `validate` says
    (REVIEW-CHECKS-AC04).
    """
    base_text = _read(base, f.old_path or f.path) or ""
    head_text = _read(head, f.path) or ""
    head_id = _spec_id(specdoc.front_matter(head_text).get("id"))
    base_id = _spec_id(specdoc.front_matter(base_text).get("id"))
    spec_id = head_id or base_id
    if spec_id is None:
        return None, {}
    before = {ac.ac_id: ac for ac in specdoc.parse_acs(base_text)}
    after = {ac.ac_id: ac for ac in specdoc.parse_acs(head_text)}
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    changed = sorted(k for k in before.keys() & after.keys() if before[k].hash != after[k].hash)
    refs: dict[str, AcRef] = {}
    for ac_id in (*added, *changed, *removed):
        old, new = before.get(ac_id), after.get(ac_id)
        shown = new or old
        if shown is None:  # pragma: no cover - every ID comes from one side
            continue
        refs[ac_id] = AcRef(
            ac_id, shown.title, shown.text, old.hash if old else None, new.hash if new else None
        )
    approved: frozenset[str] = frozenset()
    base_hashes: dict[str, Any] = {}
    version: object = None
    if refs and base_id is not None:
        # The approvals that count are the base branch's, under the base ID.
        try:
            state = specone.state(base, base_id)
        except SpeconeStateError as err:
            # Never silently "not approved": the summary names it (REVIEW-MAP-AC05).
            problems.append(STATE_UNREADABLE.format(spec=base_id, error=err))
            state = None
        approval = (state or {}).get("approval") or {}
        base_hashes = dict(approval.get("ac_hashes") or {})
        approved = frozenset(refs) & frozenset(base_hashes)
        version = approval.get("hash_version", 1)
    # Head `validate` checks approvals under the head ID, so a pull request
    # that renames the spec would hide a changed approved AC: a rename of a
    # spec with approved changed ACs is stale (REVIEW-CHECKS-AC04).
    renamed = base_id is not None and head_id != base_id
    unapproved = (
        set()
        if head_approvals
        else {k for k in approved & set(changed) if base_hashes.get(k) != _hash(after[k], version)}
    )
    change = SpecChange(
        spec_id=spec_id,
        path=f.path,
        added=tuple(added),
        changed=tuple(changed),
        removed=tuple(removed),
        approved_on_base=approved,
        approval_stale=spec_id in set(stale)
        or (renamed and bool(approved & set(changed)))
        or bool(unapproved),
    )
    return change, refs


def _hash(ac: specdoc.Ac, version: object) -> str | None:
    """Returns an AC's hash by an approval's `hash_version` rule, as the CLI checks it.

    An absent version is 1 (AC-HASH-FULL-AC03); a value other than 1 or 2
    matches no hash, so the approval counts as stale, as `validate` says.
    """
    if type(version) is not int or version not in (1, 2):
        return None
    return ac.hash_v1 if version == 1 else ac.hash


def _spec_id(value: object) -> str | None:
    """Returns a front matter `id` when it is in specone's format, else None."""
    return value if isinstance(value, str) and SPEC_ID_RE.fullmatch(value) else None


def links(trace: Mapping[str, Any]) -> dict[str, set[str]]:
    """Returns AC ID to the test files `specone trace` links to it.

    Public because the publish job reads an artifact's trace with it
    (FORK-PUBLISH-AC03); `fork.parse_artifact` checks the shape first.
    """
    return {
        str(ac["id"]): {str(t["file"]) for t in ac.get("tests", [])}
        for spec in trace.get("specs", [])
        for ac in spec.get("acs", [])
    }
