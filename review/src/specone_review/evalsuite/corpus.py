"""The labelled corpus: format, checks, loading and digest (EVAL-SUITE-AC01).

A corpus is a folder with one folder per case, `<root>/<case-id>/`:

- `case.json`: `id`, `kind`, `clean_kind`, `title`, `pr_number`, `deleted`
  and `pushes`;
- `labels.json`: `findings` (each `ac`, `lens`, `path`, `start_line`,
  `end_line`, `note`) and `verdicts` (AC ID to verdict);
- `base/**`: the whole base tree; `head/**`: only the files that change at
  head. Every file there ends in `.fixture`, which `recorded.build` strips,
  so this repository's own tools never read a corpus file as ours.

`check` returns one problem per string, each naming the case and the field;
`load` raises `CorpusError` when there is any. Case IDs and the fixed words
of a problem are the only corpus text the suite ever prints.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Final, Literal, cast, get_args

from specone_review import specdoc
from specone_review.findings import Lens

Kind = Literal[
    "ac-test-deleted",
    "ac-implemented-wrongly",
    "unrequested-behavior",
    "approved-ac-changed",
    "clean",
]
KINDS: Final = get_args(Kind)
DEFECT_KINDS: Final = tuple(kind for kind in KINDS if kind != "clean")
CLEAN_KINDS: Final = ("rename", "reformat", "feature")
LENSES: Final = frozenset(get_args(Lens))
AC_LENSES: Final = frozenset({"ac-tested", "ac-implemented", "spec-drift"})
"""Lenses whose findings always name an AC."""
VERDICTS: Final = ("implemented", "partly", "not implemented", "unclear")
SUFFIX: Final = ".fixture"
MAX_FILE_BYTES: Final = 256 * 1024
CASE_ID_RE: Final = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
V1_PER_DEFECT_KIND: Final = 5
V1_CLEAN: Final = 10
V1_CLEAN_REQUIRED: Final = ("rename", "reformat")


class CorpusError(Exception):
    """The corpus has problems; the message lists them, one per line."""


@dataclass(frozen=True)
class Label:
    """One labelled finding.

    Attributes:
        ac_id: The AC it is about; None for `unrequested-change`.
        lens: The lens that should raise it.
        path: The head file it is in (the AC's `spec.md` for AC-level findings).
        start_line: First line of the range a correct comment may overlap.
        end_line: Last line of that range.
        note: Why it is a defect (for people only).
    """

    ac_id: str | None
    lens: Lens
    path: str
    start_line: int
    end_line: int
    note: str


@dataclass(frozen=True)
class Case:
    """One recorded pull request with its labels.

    Attributes:
        id: The case ID (its folder name).
        kind: The seeded defect kind, or `clean`.
        clean_kind: `rename`, `reformat` or `feature` for a clean case; else None.
        title: The pull request title (outside text: printed only escaped).
        pr_number: The pull request number.
        deleted: Paths deleted at head.
        pushes: Extra pushes by name: path to new text, or None to delete.
        labels: The labelled findings; empty for a clean case.
        verdicts: AC ID to the labelled verdict.
        path: The case folder.
    """

    id: str
    kind: Kind
    clean_kind: str | None
    title: str
    pr_number: int
    deleted: tuple[str, ...]
    pushes: Mapping[str, Mapping[str, str | None]]
    labels: tuple[Label, ...]
    verdicts: Mapping[str, str]
    path: Path


def _safe_path(value: object) -> bool:
    """Whether `value` is a relative POSIX path inside the tree."""
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        return False
    pure = PurePosixPath(value)
    return not pure.is_absolute() and ".." not in pure.parts and value == pure.as_posix()


def _read_json(path: Path) -> tuple[Any, str | None]:
    """Returns (data, None), or (None, why) when the file is missing or not JSON."""
    if path.is_symlink() or not path.is_file():
        return None, "is missing"
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except (OSError, UnicodeDecodeError, ValueError):
        return None, "is not valid JSON"


def _tree(case_id: str, folder: Path, problems: list[str]) -> dict[str, bytes]:
    """Reads `base/` or `head/` (suffix stripped), adding a problem for each bad file."""
    files: dict[str, bytes] = {}
    if folder.is_symlink():
        problems.append(f"case {case_id}: {folder.name}/ is a symlink")
        return files
    if not folder.is_dir():
        return files
    for current, dirs, names in os.walk(folder):
        here = Path(current)
        for name in sorted(dirs):
            if (here / name).is_symlink():
                rel = (here / name).relative_to(folder.parent).as_posix()
                problems.append(f"case {case_id}: {rel} is a symlink")
        for name in sorted(names):
            path = here / name
            rel = path.relative_to(folder.parent).as_posix()
            if path.is_symlink():
                problems.append(f"case {case_id}: {rel} is a symlink")
                continue
            if not name.endswith(SUFFIX):
                problems.append(f"case {case_id}: {rel} does not end in {SUFFIX}")
                continue
            size = path.stat().st_size
            if size > MAX_FILE_BYTES:
                problems.append(f"case {case_id}: {rel} is over {MAX_FILE_BYTES} bytes ({size})")
                continue
            files[path.relative_to(folder).as_posix()[: -len(SUFFIX)]] = path.read_bytes()
    return files


def _text(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def _defined_acs(*trees: Mapping[str, bytes]) -> set[str]:
    """Returns every AC ID a `spec.md` in the trees defines."""
    return {
        ac.ac_id
        for tree in trees
        for rel, data in tree.items()
        if rel.endswith("spec.md")
        for ac in specdoc.parse_acs(_text(data))
    }


@dataclass(frozen=True)
class _Read:
    """A case as read from disk, before it becomes a `Case`."""

    meta: Mapping[str, Any]
    labels: Mapping[str, Any]
    base: Mapping[str, bytes]
    head: Mapping[str, bytes]


def _check_meta(case_id: str, meta: Any, problems: list[str]) -> Mapping[str, Any] | None:
    """Checks `case.json`; returns it when it can be used further."""
    if not isinstance(meta, dict):
        problems.append(f"case {case_id}: case.json is not an object")
        return None
    if meta.get("id") != case_id:
        problems.append(f"case {case_id}: case.json id must equal the folder name")
    kind = meta.get("kind")
    if kind not in KINDS:
        problems.append(f"case {case_id}: unknown kind {_shown(kind)}; use one of {list(KINDS)}")
    clean_kind = meta.get("clean_kind")
    if kind == "clean" and clean_kind not in CLEAN_KINDS:
        problems.append(
            f"case {case_id}: unknown clean_kind {_shown(clean_kind)}; use one of "
            f"{list(CLEAN_KINDS)}"
        )
    if kind != "clean" and clean_kind is not None:
        problems.append(f"case {case_id}: clean_kind must be null for kind {_shown(kind)}")
    if not isinstance(meta.get("title"), str):
        problems.append(f"case {case_id}: case.json title must be a string")
    number = meta.get("pr_number")
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        problems.append(f"case {case_id}: case.json pr_number must be a positive integer")
    deleted = meta.get("deleted", [])
    if not isinstance(deleted, list) or not all(_safe_path(p) for p in deleted):
        problems.append(f"case {case_id}: deleted must list relative paths inside the tree")
    pushes = meta.get("pushes", {})
    if not isinstance(pushes, dict) or not all(
        isinstance(files, dict)
        and all(_safe_path(p) and (t is None or isinstance(t, str)) for p, t in files.items())
        for files in pushes.values()
    ):
        problems.append(
            f"case {case_id}: pushes must map a name to relative paths and text or null"
        )
    return meta


def _shown(value: object) -> str:
    """Returns a short, single-line form of a corpus value for a problem."""
    text = json.dumps(value)
    return text if len(text) <= 40 else text[:37] + "..."


def _check_label(
    case_id: str,
    number: int,
    item: Any,
    head: Mapping[str, bytes],
    defined: set[str],
    problems: list[str],
) -> None:
    """Checks one `labels.json` finding."""
    where = f"case {case_id}: labels.json finding {number}"
    if not isinstance(item, dict):
        problems.append(f"{where} is not an object")
        return
    for key in ("ac", "lens", "path", "start_line", "end_line", "note"):
        if key not in item:
            problems.append(f"{where} has no {key}")
    lens, ac, path = item.get("lens"), item.get("ac"), item.get("path")
    if "lens" in item and lens not in LENSES:
        problems.append(f"{where}: unknown lens {_shown(lens)}; use one of {sorted(LENSES)}")
    if ac is not None and (not isinstance(ac, str) or ac not in defined):
        problems.append(f"{where}: AC {_shown(ac)} is not defined by a spec of the case")
    if ac is None and lens in AC_LENSES:
        problems.append(f"{where}: lens {lens} needs an ac")
    if "path" in item and not _safe_path(path):
        problems.append(f"{where}: path {_shown(path)} must be relative, with / and no ..")
        return
    start, end = item.get("start_line"), item.get("end_line")
    if not all(isinstance(n, int) and not isinstance(n, bool) for n in (start, end)):
        if "start_line" in item and "end_line" in item:
            problems.append(f"{where}: start_line and end_line must be integers")
        return
    if not isinstance(path, str):
        return
    if path not in head:
        problems.append(f"{where}: path {path} is not a file at head")
        return
    size = len(_text(head[path]).splitlines())
    if not 1 <= cast(int, start) <= cast(int, end) <= size:
        problems.append(
            f"{where}: lines {start}-{end} are outside {path} (1-{size}) or start after end"
        )


def _check_labels(
    case_id: str, kind: object, labels: Any, read: _Read, problems: list[str]
) -> Mapping[str, Any] | None:
    """Checks `labels.json`; returns it when it can be used further."""
    if not isinstance(labels, dict):
        problems.append(f"case {case_id}: labels.json is not an object")
        return None
    findings = labels.get("findings")
    verdicts = labels.get("verdicts", {})
    if not isinstance(findings, list):
        problems.append(f"case {case_id}: labels.json findings must be a list")
        findings = []
    defined = _defined_acs(read.head, read.base)
    for number, item in enumerate(findings, start=1):
        _check_label(case_id, number, item, read.head, defined, problems)
    if kind == "clean" and findings:
        problems.append(f"case {case_id}: a clean case must have no labelled findings")
    if kind in DEFECT_KINDS and not findings:
        problems.append(f"case {case_id}: a defect case needs at least one labelled finding")
    if not isinstance(verdicts, dict):
        problems.append(f"case {case_id}: labels.json verdicts must be an object")
        return None
    for ac, verdict in sorted(verdicts.items()):
        if ac not in defined:
            problems.append(f"case {case_id}: verdict for {_shown(ac)}, which no spec defines")
        if verdict not in VERDICTS:
            problems.append(
                f"case {case_id}: unknown verdict {_shown(verdict)} for {_shown(ac)}; "
                f"use one of {list(VERDICTS)}"
            )
    return labels


def _read_case(folder: Path, problems: list[str]) -> _Read | None:
    """Reads and checks one case folder; returns None when it cannot be loaded."""
    case_id = folder.name
    before = len(problems)
    if not CASE_ID_RE.match(case_id):
        problems.append(f"case {case_id}: case ID must match {CASE_ID_RE.pattern}")
    meta_raw, why = _read_json(folder / "case.json")
    if why:
        problems.append(f"case {case_id}: case.json {why}")
    labels_raw, why = _read_json(folder / "labels.json")
    if why:
        problems.append(f"case {case_id}: labels.json {why}")
    base = _tree(case_id, folder / "base", problems)
    changed = _tree(case_id, folder / "head", problems)
    meta = _check_meta(case_id, meta_raw, problems) if meta_raw is not None else None
    head = {**base, **changed}
    for rel in (meta or {}).get("deleted") or []:
        if isinstance(rel, str):
            if rel not in base:
                problems.append(f"case {case_id}: deleted path {_shown(rel)} is not in base/")
            head.pop(rel, None)
    read = _Read(meta or {}, {}, base, head)
    labels = (
        _check_labels(case_id, (meta or {}).get("kind"), labels_raw, read, problems)
        if labels_raw is not None
        else None
    )
    if len(problems) > before or meta is None or labels is None:
        return None
    return _Read(meta, labels, base, head)


def _case_folders(root: Path) -> list[Path]:
    return sorted(p for p in root.iterdir() if p.is_dir() or p.is_symlink())


def _check_v1(reads: Mapping[str, _Read], problems: list[str]) -> None:
    """Adds the problems of the decided v1 shape (EVAL-SUITE open question 3)."""
    kinds = [read.meta.get("kind") for read in reads.values()]
    for kind in DEFECT_KINDS:
        count = kinds.count(kind)
        if count != V1_PER_DEFECT_KIND:
            problems.append(f"corpus: kind {kind} has {count} cases; v1 needs {V1_PER_DEFECT_KIND}")
    clean = kinds.count("clean")
    if clean != V1_CLEAN:
        problems.append(f"corpus: kind clean has {clean} cases; v1 needs {V1_CLEAN}")
    clean_kinds = {
        r.meta.get("clean_kind") for r in reads.values() if r.meta.get("kind") == "clean"
    }
    for needed in V1_CLEAN_REQUIRED:
        if needed not in clean_kinds:
            problems.append(f"corpus: v1 needs at least one clean_kind {needed} case")


def _check_all(root: Path, *, v1: bool) -> tuple[list[str], dict[str, _Read]]:
    problems: list[str] = []
    reads: dict[str, _Read] = {}
    if not root.is_dir():
        return [f"corpus: {root.name} is not a folder"], reads
    for folder in _case_folders(root):
        if folder.is_symlink():
            problems.append(f"case {folder.name}: the case folder is a symlink")
            continue
        read = _read_case(folder, problems)
        if read is not None:
            reads[folder.name] = read
    if not reads and not problems:
        problems.append("corpus: no cases")
    if v1:
        _check_v1(reads, problems)
    return problems, reads


def check(root: Path, *, v1: bool = False) -> list[str]:
    """Returns the corpus problems, one per string; empty means the corpus is usable.

    Args:
        root: The corpus folder.
        v1: Also require the decided v1 shape: 5 cases per defect kind and
            10 clean ones, with at least one `rename` and one `reformat`.
    """
    return _check_all(root, v1=v1)[0]


def _label(item: Mapping[str, Any]) -> Label:
    return Label(
        ac_id=item["ac"],
        lens=cast(Lens, item["lens"]),
        path=item["path"],
        start_line=item["start_line"],
        end_line=item["end_line"],
        note=str(item["note"]),
    )


def load(root: Path) -> list[Case]:
    """Returns every case, sorted by ID.

    Raises:
        CorpusError: `check` found a problem; the message lists them all.
    """
    problems, reads = _check_all(root, v1=False)
    if problems:
        raise CorpusError("\n".join(problems))
    cases: list[Case] = []
    for case_id, read in sorted(reads.items()):
        meta = read.meta
        cases.append(
            Case(
                id=case_id,
                kind=cast(Kind, meta["kind"]),
                clean_kind=meta.get("clean_kind"),
                title=meta["title"],
                pr_number=meta["pr_number"],
                deleted=tuple(meta.get("deleted") or ()),
                pushes={name: dict(files) for name, files in (meta.get("pushes") or {}).items()},
                labels=tuple(_label(item) for item in read.labels["findings"]),
                verdicts=dict(read.labels.get("verdicts") or {}),
                path=root / case_id,
            )
        )
    return cases


def base_files(case: Case) -> dict[str, bytes]:
    """Returns the base tree of a case (suffix stripped)."""
    return _tree(case.id, case.path / "base", [])


def head_changes(case: Case) -> dict[str, bytes]:
    """Returns the files a case changes at head (suffix stripped), deletions not included."""
    return _tree(case.id, case.path / "head", [])


def digest(root: Path) -> str:
    """Returns the SHA-256 hex digest over every file's (relative path, bytes), sorted."""
    total = hashlib.sha256()
    files = sorted(
        (path.relative_to(root).as_posix(), path)
        for path in root.rglob("*")
        if path.is_file() and not path.is_symlink()
    )
    for rel, path in files:
        data = path.read_bytes()
        total.update(f"{rel}\0{len(data)}\0".encode())
        total.update(data)
    return total.hexdigest()
