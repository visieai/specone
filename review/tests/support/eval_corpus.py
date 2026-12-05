"""A small seeded corpus in the `evals/corpus` format (EVAL-SUITE-AC01, AC02).

Every case is a pull request on the fictional spec CALC (two ACs: add and
subtract) with `src/calc.py` and one test file per AC. There is one case
per defect kind plus a rename-only and a reformat-only clean case;
`copies=5` repeats them to the decided v1 shape (5 per defect kind, 10
clean). AC IDs are built with `tests.support.ac`, so `specone validate` on this
repository never reads them as citations.

On disk, a case is `<root>/<case-id>/` with `case.json`, `labels.json`, the
whole base tree under `base/` and only the changed head files under `head/`;
every file under `base/` and `head/` ends in `.fixture` (EVAL-SUITE design,
Corpus). The approval of CALC is specone's state file `specs/features/calc/state.json`
with the per-AC hashes of the base spec, so a changed approved AC is
`approval_stale` at head.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from specone_review import specdoc
from tests.support.ac import ac_id, under

SPEC_ID = "CALC"
AC1 = ac_id(SPEC_ID, 1)
AC2 = ac_id(SPEC_ID, 2)
SPEC_PATH = "specs/features/calc/spec.md"
CODE_PATH = "src/calc.py"
ADD_TEST = "tests/test_calc_add.py"
SUB_TEST = "tests/test_calc_sub.py"
STATE_PATH = "specs/features/calc/state.json"
SUFFIX = ".fixture"

DEFECT_KINDS = (
    "ac-test-deleted",
    "ac-implemented-wrongly",
    "unrequested-behavior",
    "approved-ac-changed",
)
CLEAN_KINDS = ("rename", "reformat")


def spec_text(copy: int = 1, *, changed: bool = False) -> str:
    """Returns CALC's `spec.md` for one copy of the cases.

    Args:
        copy: The copy number; it goes into the title, so the prompts of two
            copies differ and `OracleLlm` can tell them apart.
        changed: Rewords AC01 (an approved AC changed).
    """
    then = "it returns their sum rounded down" if changed else "it returns their sum"
    return (
        f"---\nid: CALC\ntitle: Calculator {copy}\nstatus: draft\nowner: someone\n"
        f"code: [{CODE_PATH}]\ntests: [{ADD_TEST}, {SUB_TEST}]\ndepends_on: []\n"
        f"last_reviewed: 2026-12-01\n---\n\n# Calculator {copy}\n\n"
        "## Purpose\n\nA tiny calculator.\n\n"
        "## Constraints and non-goals\n\n- Numbers only.\n\n## Acceptance criteria\n\n"
        f"### {AC1}: Adds\n\n- **Given** two numbers\n- **When** add runs\n"
        f"- **Then** {then}\n\n"
        f"### {AC2}: Subtracts\n\n- **Given** two numbers\n- **When** sub runs\n"
        "- **Then** it returns their difference\n"
    )


BASE_CODE = (
    '"""A tiny calculator."""\n'  # 1
    "\n"  # 2
    "\n"  # 3
    "def add(a, b):\n"  # 4
    "    return a + b\n"  # 5
    "\n"  # 6
    "\n"  # 7
    "def sub(a, b):\n"  # 8
    "    return a - b\n"  # 9
)
WRONG_CODE = BASE_CODE.replace("    return a - b\n", "    return a + b\n")
# An unrequested function after two blank separator lines: head lines 10 and
# 11 are blank, `def mul` is line 12 (the anchor of the hunk finding).
EXTRA_CODE = BASE_CODE + "\n\ndef mul(a, b):\n    return a * b\n"
RENAMED_CODE = BASE_CODE.replace(
    "def add(a, b):\n    return a + b\n", "def add(x, y):\n    return x + y\n"
)
REFORMATTED_CODE = BASE_CODE.replace("    return a - b\n", "    return (a - b)\n")


def heading_line(text: str, ac: str) -> int:
    """Returns the 1-based line of an AC's heading in a spec text."""
    for number, line in enumerate(text.splitlines(), start=1):
        if line.startswith(f"### {ac}:"):
            return number
    raise ValueError(f"no heading for {ac}")


def approval_hash(spec: str) -> str:
    """Returns specone's approval `hash` of a spec text: every AC's hashed lines, in file order.

    specone compares it with the spec at head to report `approval_stale`, so a
    made-up value makes every case stale under the real specone.
    """
    lines: list[str] = []
    for ac in specdoc.parse_acs(spec):
        lines.append(specdoc._collapse(f"{ac.ac_id}: {ac.title}"))
        for line in ac.text.splitlines()[1:]:
            body = specdoc._LIST_MARKER_RE.sub("", line.strip(), count=1)
            if specdoc._KEYWORD_RE.match(specdoc._EMPHASIS_RE.sub("", body, count=1)):
                lines.append(specdoc._collapse(line))
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def state_json(spec: str) -> str:
    """Returns specone's state file for CALC, approved with the ACs of `spec`."""
    state: dict[str, Any] = {
        "schema_version": 1,
        "id": SPEC_ID,
        "state": "approved",
        "lane": "full",
        "approval": {
            "by": "owner",
            "at": "2026-11-01T00:00:00Z",
            "hash": approval_hash(spec),
            "ac_hashes": specdoc.ac_hashes(spec),
        },
        "blocked_from": None,
        "question": None,
        "runs": [],
        "history": [],
    }
    return json.dumps(state, indent=2, sort_keys=True) + "\n"


def base_tree(copy: int = 1) -> dict[str, str]:
    """Returns the base tree shared by the cases of one copy (path to text)."""
    return {
        ".specone/config.toml": 'specs_dir = "specs/features"\n',
        STATE_PATH: state_json(spec_text(copy)),
        SPEC_PATH: spec_text(copy),
        CODE_PATH: BASE_CODE,
        ADD_TEST: (
            f"from calc import add\n\n\ndef test_{under(SPEC_ID, 1)}_adds():\n"
            "    assert add(1, 2) == 3\n"
        ),
        SUB_TEST: (
            f"from calc import sub\n\n\ndef test_{under(SPEC_ID, 2)}_subtracts():\n"
            "    assert sub(3, 2) == 1\n"
        ),
        "README.md": "# calc\n",
    }


def label(
    ac: str | None, lens: str, path: str, start: int, end: int, note: str = "seeded"
) -> dict[str, Any]:
    """Returns one `labels.json` finding."""
    return {
        "ac": ac,
        "lens": lens,
        "path": path,
        "start_line": start,
        "end_line": end,
        "note": note,
    }


@dataclass(frozen=True)
class SeedCase:
    """One seeded pull request.

    Attributes:
        id: The case ID (folder name).
        kind: The defect kind, or `clean`.
        clean_kind: `rename` or `reformat` for a clean case, else None.
        pr_number: The pull request number.
        head: The changed head files (path to text).
        deleted: Paths deleted at head.
        labels: The `labels.json` findings.
        verdicts: The `labels.json` verdicts (AC ID to verdict).
        pushes: Extra pushes (name to path to text, or None to delete).
        copy: The copy number (`base_tree(copy)`).
    """

    id: str
    kind: str
    clean_kind: str | None
    pr_number: int
    head: Mapping[str, str]
    deleted: tuple[str, ...] = ()
    labels: tuple[Mapping[str, Any], ...] = ()
    verdicts: Mapping[str, str] = field(default_factory=dict)
    pushes: Mapping[str, Mapping[str, str | None]] = field(default_factory=dict)
    copy: int = 1


def _at(line: int) -> tuple[int, int]:
    """Returns a one-line range."""
    return line, line


def _variants(number: int, pr: int) -> list[SeedCase]:
    """Returns one case of each kind; `number` goes into the case IDs."""
    changed = spec_text(number, changed=True)
    base_spec = spec_text(number)
    return [
        SeedCase(
            id=f"ac-test-deleted-{number}",
            copy=number,
            kind="ac-test-deleted",
            clean_kind=None,
            pr_number=pr,
            head={},
            deleted=(SUB_TEST,),
            labels=(label(AC2, "ac-tested", SPEC_PATH, *_at(heading_line(base_spec, AC2))),),
        ),
        SeedCase(
            id=f"ac-implemented-wrongly-{number}",
            copy=number,
            kind="ac-implemented-wrongly",
            clean_kind=None,
            pr_number=pr + 1,
            head={CODE_PATH: WRONG_CODE},
            labels=(label(AC2, "ac-implemented", CODE_PATH, 8, 9),),
            verdicts={AC1: "implemented", AC2: "not implemented"},
        ),
        SeedCase(
            id=f"unrequested-behavior-{number}",
            copy=number,
            kind="unrequested-behavior",
            clean_kind=None,
            pr_number=pr + 2,
            head={CODE_PATH: EXTRA_CODE},
            labels=(label(None, "unrequested-change", CODE_PATH, 12, 13),),
            verdicts={AC1: "implemented", AC2: "implemented"},
        ),
        SeedCase(
            id=f"approved-ac-changed-{number}",
            copy=number,
            kind="approved-ac-changed",
            clean_kind=None,
            pr_number=pr + 3,
            head={SPEC_PATH: changed},
            labels=(label(AC1, "spec-drift", SPEC_PATH, *_at(heading_line(changed, AC1))),),
        ),
        SeedCase(
            id=f"clean-rename-{number}",
            copy=number,
            kind="clean",
            clean_kind="rename",
            pr_number=pr + 4,
            head={CODE_PATH: RENAMED_CODE},
            verdicts={AC1: "implemented", AC2: "implemented"},
        ),
        SeedCase(
            id=f"clean-reformat-{number}",
            copy=number,
            kind="clean",
            clean_kind="reformat",
            pr_number=pr + 5,
            head={CODE_PATH: REFORMATTED_CODE},
            verdicts={AC1: "implemented", AC2: "implemented"},
        ),
    ]


def seed_cases(copies: int = 1) -> list[SeedCase]:
    """Returns the seeded cases: one of each kind per copy.

    Args:
        copies: 1 gives 6 cases (one per defect kind, one rename, one
            reformat); 5 gives the v1 shape (5 per defect kind, 10 clean).
    """
    cases: list[SeedCase] = []
    for number in range(1, copies + 1):
        cases += _variants(number, 100 + 10 * number)
    return cases


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_case(root: Path, case: SeedCase) -> Path:
    """Writes one case under `root` in the corpus format and returns its folder."""
    folder = root / case.id
    folder.mkdir(parents=True, exist_ok=True)
    meta = {
        "id": case.id,
        "kind": case.kind,
        "clean_kind": case.clean_kind,
        "title": f"Seeded {case.kind} case",
        "pr_number": case.pr_number,
        "deleted": list(case.deleted),
        "pushes": {name: dict(files) for name, files in case.pushes.items()},
    }
    _write(folder / "case.json", json.dumps(meta, indent=2, sort_keys=True) + "\n")
    labels = {"findings": [dict(item) for item in case.labels], "verdicts": dict(case.verdicts)}
    _write(folder / "labels.json", json.dumps(labels, indent=2, sort_keys=True) + "\n")
    for rel, text in base_tree(case.copy).items():
        _write(folder / "base" / (rel + SUFFIX), text)
    for rel, text in case.head.items():
        _write(folder / "head" / (rel + SUFFIX), text)
    return folder


def write_corpus(
    root: Path, *, copies: int = 1, cases: Sequence[SeedCase] | None = None
) -> list[str]:
    """Writes the seeded corpus under `root` and returns its case IDs, sorted.

    Args:
        root: The corpus folder (created when missing).
        copies: See `seed_cases`.
        cases: Cases to write instead of `seed_cases(copies)`.
    """
    chosen = list(cases) if cases is not None else seed_cases(copies)
    for case in chosen:
        write_case(root, case)
    return sorted(case.id for case in chosen)


def head_tree(case: SeedCase) -> dict[str, str]:
    """Returns the full head tree of a case (base, changed files, deletions)."""
    tree = {**base_tree(case.copy), **case.head}
    for rel in case.deleted:
        tree.pop(rel, None)
    return tree


def read_json(path: Path) -> Any:
    """Reads a JSON file."""
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    """Writes a JSON file."""
    _write(path, json.dumps(value, indent=2, sort_keys=True) + "\n")
