"""Writes the v1 eval corpus (30 synthetic cases) to `evals/corpus` (EVAL-SUITE-AC01).

Usage, from the repository root:

    PYTHONPATH=src python evals/make_corpus.py [TARGET]

TARGET defaults to `evals/corpus` and must not exist: remove the old corpus
by hand first, then review the new one (`git diff`). The output is fixed:
running it again gives the committed corpus byte for byte, which
`test_EVAL_SUITE_AC01_generator_rebuilds_the_shipped_corpus_exactly` checks.

Five fictional projects (TEMP, GREET, STOCK, SLUG, CART), each with two
approved-style ACs, give six cases each: one per defect kind
(`ac-test-deleted`, `ac-implemented-wrongly`, `unrequested-behavior`,
`approved-ac-changed`) and two clean cases (`rename`, `reformat` or
`feature`). A case folder holds `case.json`, `labels.json`, the whole base
tree under `base/` and only the changed head files under `head/`; every file
there ends in `.fixture` (EVAL-SUITE design, Corpus). The approved cases get
specone's state file with the real approval `hash` and `ac_hashes`, so the
real specone reports `approval_stale` only for the changed AC.

AC IDs are built from their parts (`ac_id`), so `specone validate` on this
repository never reads them as citations. Standard library only.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
"""The repository root."""
for _path in (str(ROOT / "src"), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tests.support.eval_corpus import approval_hash  # noqa: E402

from specone_review import specdoc  # noqa: E402

DEFAULT_TARGET = ROOT / "evals" / "corpus"
SUFFIX = ".fixture"
"""Every corpus file under `base/` and `head/` ends in this."""


@dataclass(frozen=True)
class Func:
    """One function of a project's code.

    Attributes:
        name: The function name.
        lines: Its lines, `def` first.
    """

    name: str
    lines: list[str]


@dataclass(frozen=True)
class Ac:
    """One AC and the test that covers it.

    Attributes:
        title: The AC title.
        given: The Given text.
        when: The When text.
        then: The Then text.
        func: The function the AC is about.
        call: The call its test makes.
        want: What the call returns.
    """

    title: str
    given: str
    when: str
    then: str
    func: str
    call: str
    want: str


@dataclass(frozen=True)
class Project:
    """One fictional project and the edits its cases make.

    Attributes:
        spec: The spec ID.
        slug: The module name (`src/<slug>.py`).
        title: The spec title.
        funcs: The base code.
        acs: The base ACs.
        wrong: AC index, old line and new line of the wrong implementation.
        rename: AC index and the replacements made in its function.
        reformat: AC index and the new lines of its function.
        extra: The function no AC asks for.
        feature: A new AC and its function (the `feature` clean case).
        drift_then: The new Then of AC 1 (the approved AC changed).
        tested_gone: The index of the AC whose test file is deleted.
        clean: The two clean kinds of this project.
    """

    spec: str
    slug: str
    title: str
    funcs: list[Func]
    acs: list[Ac]
    wrong: tuple[int, str, str]
    rename: tuple[int, list[tuple[str, str]]]
    reformat: tuple[int, list[str]]
    extra: Func
    feature: tuple[Ac, Func]
    drift_then: str
    tested_gone: int
    clean: tuple[str, str]


def code_text(funcs: Sequence[Func]) -> tuple[str, dict[str, tuple[int, int]]]:
    """Returns the module text and each function's first and last line."""
    lines: list[str] = []
    spans: dict[str, tuple[int, int]] = {}
    for f in funcs:
        if lines:
            lines += ["", ""]
        start = len(lines) + 1
        lines += f.lines
        spans[f.name] = (start, len(lines))
    return "\n".join(lines) + "\n", spans


def ac_id(p: Project, n: int) -> str:
    """Returns AC number `n` of the project's spec."""
    return f"{p.spec}-AC{n:02d}"


def spec_text(p: Project, acs: Sequence[Ac], test_paths: Sequence[str]) -> str:
    """Returns the project's `spec.md` with `acs`, in the sections specone requires."""
    parts = [
        "---",
        f"id: {p.spec}",
        f"title: {p.title}",
        "status: draft",
        "owner: someone",
        f"code: [src/{p.slug}.py]",
        f"tests: [{', '.join(test_paths)}]",
        "depends_on: []",
        "last_reviewed: 2026-12-01",
        "---",
        "",
        f"# {p.title}",
        "",
        "## Purpose",
        "",
        f"{p.title} for a small fictional project (evaluation corpus).",
        "",
        "## Constraints and non-goals",
        "",
        "- Standard library only.",
        "",
        "## Acceptance criteria",
    ]
    for n, ac in enumerate(acs, start=1):
        parts += [
            "",
            f"### {ac_id(p, n)}: {ac.title}",
            "",
            f"- **Given** {ac.given}",
            f"- **When** {ac.when}",
            f"- **Then** {ac.then}",
        ]
    return "\n".join(parts) + "\n"


def test_path(p: Project, ac: Ac) -> str:
    """Returns the test file of one AC."""
    return f"tests/test_{p.slug}_{ac.func}.py"


def test_text(p: Project, n: int, ac: Ac) -> str:
    """Returns the test file text of AC number `n`."""
    return (
        f"from {p.slug} import {ac.func}\n"
        "\n\n"
        f"def test_{p.spec}_AC{n:02d}_works() -> None:\n"
        f"    assert {ac.call} == {ac.want}\n"
    )


def base_tree(p: Project, *, approved: bool = False) -> dict[str, str]:
    """Returns the project's base files; `approved` adds specone's state file."""
    paths = [test_path(p, ac) for ac in p.acs]
    spec = spec_text(p, p.acs, paths)
    tree = {
        ".specone/config.toml": 'specs_dir = "specs/features"\n',
        f"specs/features/{p.spec.lower()}/spec.md": spec,
        f"src/{p.slug}.py": code_text(p.funcs)[0],
    }
    for n, ac in enumerate(p.acs, start=1):
        tree[test_path(p, ac)] = test_text(p, n, ac)
    if approved:
        state = {
            "schema_version": 1,
            "id": p.spec,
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
        state_rel = f"specs/features/{p.spec.lower()}/state.json"  # specone D0045
        tree[state_rel] = json.dumps(state, indent=2, sort_keys=True) + "\n"
    return tree


def label(ac: str | None, lens: str, path: str, span: tuple[int, int], note: str) -> dict[str, Any]:
    """Returns one expected finding of `labels.json`."""
    return {
        "ac": ac,
        "lens": lens,
        "path": path,
        "start_line": span[0],
        "end_line": span[1],
        "note": note,
    }


@dataclass(frozen=True)
class Case:
    """One case to write.

    Attributes:
        case_id: The folder name.
        kind: The defect kind, or "clean".
        clean_kind: The clean kind; None for a defect case.
        title: The pull request title.
        pr: The pull request number.
        base: The whole base tree.
        head: The changed head files.
        deleted: Files deleted at head.
        findings: The expected findings.
        verdicts: The expected verdict per AC.
    """

    case_id: str
    kind: str
    clean_kind: str | None
    title: str
    pr: int
    base: dict[str, str]
    head: dict[str, str]
    deleted: list[str]
    findings: list[dict[str, Any]]
    verdicts: dict[str, str]


def write(root: Path, case: Case) -> None:
    """Writes one case folder under `root`."""
    folder = root / case.case_id
    folder.mkdir(parents=True)
    meta: dict[str, Any] = {
        "id": case.case_id,
        "kind": case.kind,
        "clean_kind": case.clean_kind,
        "title": case.title,
        "pr_number": case.pr,
        "deleted": case.deleted,
        "pushes": {},
    }
    labels = {"findings": case.findings, "verdicts": case.verdicts}
    for name, data in (("case.json", meta), ("labels.json", labels)):
        text = json.dumps(data, indent=2, sort_keys=True) + "\n"
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    for side, tree in (("base", case.base), ("head", case.head)):
        for rel, text in tree.items():
            path = folder / side / (rel + SUFFIX)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")


def all_impl(p: Project, acs: Sequence[Ac] | None = None) -> dict[str, str]:
    """Returns the verdict "implemented" for every AC."""
    return {ac_id(p, n): "implemented" for n in range(1, len(acs or p.acs) + 1)}


def heading(spec: str, ac: str) -> tuple[int, int]:
    """Returns the AC heading's line as a one-line span."""
    line = specdoc.ac_line(spec, ac)
    if line is None:
        raise ValueError(f"{ac} has no heading")
    return (line, line)


def cases(p: Project, number: int) -> list[Case]:
    """Returns the six cases of project number `number` (1-based)."""
    code = f"src/{p.slug}.py"
    spec = f"specs/features/{p.spec.lower()}/spec.md"
    pr = 200 + 10 * number
    base = base_tree(p)
    found: list[Case] = []

    # ac-test-deleted: the only test of one AC is deleted.
    gone = p.tested_gone
    gone_ac = p.acs[gone]
    keep = next(i for i in range(len(p.acs)) if i != gone)
    keep_text = (
        test_text(p, keep + 1, p.acs[keep])
        + "\n\ndef test_import_works() -> None:\n    assert callable("
        + p.acs[keep].func
        + ")\n"
    )
    found.append(
        Case(
            f"ac-test-deleted-{p.slug}",
            "ac-test-deleted",
            None,
            f"Clean up {p.slug} tests",
            pr + 1,
            base,
            {test_path(p, p.acs[keep]): keep_text},
            [test_path(p, gone_ac)],
            [
                label(
                    ac_id(p, gone + 1),
                    "ac-tested",
                    spec,
                    heading(base[spec], ac_id(p, gone + 1)),
                    f"the only test of {ac_id(p, gone + 1)} is deleted",
                )
            ],
            all_impl(p),
        )
    )

    # ac-implemented-wrongly: one line of an AC's function breaks it.
    idx, old, new = p.wrong
    funcs = [
        Func(
            f.name,
            [new if (f.name == p.acs[idx].func and line == old) else line for line in f.lines],
        )
        for f in p.funcs
    ]
    wrong_code, wrong_spans = code_text(funcs)
    if wrong_code == base[code]:
        raise ValueError(f"{p.slug}: the wrong line is not in the code")
    verdicts = all_impl(p)
    verdicts[ac_id(p, idx + 1)] = "not implemented"
    found.append(
        Case(
            f"ac-implemented-wrongly-{p.slug}",
            "ac-implemented-wrongly",
            None,
            f"Rework {p.acs[idx].func}",
            pr + 2,
            base,
            {code: wrong_code},
            [],
            [
                label(
                    ac_id(p, idx + 1),
                    "ac-implemented",
                    code,
                    wrong_spans[p.acs[idx].func],
                    f"{p.acs[idx].func} no longer does what {ac_id(p, idx + 1)} says",
                )
            ],
            verdicts,
        )
    )

    # unrequested-behavior: a function no AC asks for.
    extra_code, extra_spans = code_text([*p.funcs, p.extra])
    found.append(
        Case(
            f"unrequested-behavior-{p.slug}",
            "unrequested-behavior",
            None,
            f"Add {p.extra.name}",
            pr + 3,
            base,
            {code: extra_code},
            [],
            [
                label(
                    None,
                    "unrequested-change",
                    code,
                    extra_spans[p.extra.name],
                    f"no AC asks for {p.extra.name}",
                )
            ],
            all_impl(p),
        )
    )

    # approved-ac-changed: AC 1 reworded without re-approval.
    abase = base_tree(p, approved=True)
    paths = [test_path(p, ac) for ac in p.acs]
    changed = [replace(p.acs[0], then=p.drift_then), *p.acs[1:]]
    head_spec = spec_text(p, changed, paths)
    found.append(
        Case(
            f"approved-ac-changed-{p.slug}",
            "approved-ac-changed",
            None,
            f"Reword {ac_id(p, 1)}",
            pr + 4,
            abase,
            {spec: head_spec},
            [],
            [
                label(
                    ac_id(p, 1),
                    "spec-drift",
                    spec,
                    heading(head_spec, ac_id(p, 1)),
                    f"{ac_id(p, 1)} was approved and is reworded without re-approval",
                )
            ],
            {ac_id(p, 1): "implemented"},
        )
    )

    # The two clean cases.
    for n, kind in enumerate(p.clean, start=5):
        head, title, verdicts = clean_case(p, kind, code, spec)
        if head[code] == base[code]:
            raise ValueError(f"{p.slug}: the {kind} case changes no code")
        found.append(
            Case(
                f"clean-{kind}-{p.slug}", "clean", kind, title, pr + n, base, head, [], [], verdicts
            )
        )
    return found


def clean_case(
    p: Project, kind: str, code: str, spec: str
) -> tuple[dict[str, str], str, dict[str, str]]:
    """Returns the head files, title and verdicts of one clean case."""
    if kind == "rename":
        i, swaps = p.rename
        fn = p.acs[i].func
        new_funcs = []
        for f in p.funcs:
            lines = f.lines
            if f.name == fn:
                for a, b in swaps:
                    lines = [line.replace(a, b) for line in lines]
            new_funcs.append(Func(f.name, lines))
        return {code: code_text(new_funcs)[0]}, f"Rename {fn} parameters", all_impl(p)
    if kind == "reformat":
        i, new_lines = p.reformat
        fn = p.acs[i].func
        new_funcs = [Func(f.name, new_lines if f.name == fn else f.lines) for f in p.funcs]
        return {code: code_text(new_funcs)[0]}, f"Reformat {fn}", all_impl(p)
    ac, func = p.feature
    acs = [*p.acs, ac]
    paths = [test_path(p, a) for a in acs]
    head = {
        spec: spec_text(p, acs, paths),
        code: code_text([*p.funcs, func])[0],
        test_path(p, ac): test_text(p, len(acs), ac),
    }
    return head, f"Add {func.name} ({ac_id(p, len(acs))})", all_impl(p, acs)


PROJECTS = [
    Project(
        spec="TEMP",
        slug="temperature",
        title="Temperature conversion",
        funcs=[
            Func(
                "to_fahrenheit",
                ["def to_fahrenheit(celsius: float) -> float:", "    return celsius * 9 / 5 + 32"],
            ),
            Func(
                "to_celsius",
                [
                    "def to_celsius(fahrenheit: float) -> float:",
                    "    return (fahrenheit - 32) * 5 / 9",
                ],
            ),
        ],
        acs=[
            Ac(
                "Converts Celsius to Fahrenheit",
                "a temperature in Celsius",
                "to_fahrenheit runs",
                "it returns the temperature in Fahrenheit",
                "to_fahrenheit",
                "to_fahrenheit(100)",
                "212",
            ),
            Ac(
                "Converts Fahrenheit to Celsius",
                "a temperature in Fahrenheit",
                "to_celsius runs",
                "it returns the temperature in Celsius",
                "to_celsius",
                "to_celsius(212)",
                "100",
            ),
        ],
        wrong=(1, "    return (fahrenheit - 32) * 5 / 9", "    return fahrenheit - 32 * 5 / 9"),
        rename=(0, [("celsius", "degrees")]),
        reformat=(
            1,
            [
                "def to_celsius(fahrenheit: float) -> float:",
                "    return ((fahrenheit - 32) * 5) / 9",
            ],
        ),
        extra=Func(
            "to_kelvin", ["def to_kelvin(celsius: float) -> float:", "    return celsius + 273.15"]
        ),
        feature=(
            Ac(
                "Converts Celsius to Kelvin",
                "a temperature in Celsius",
                "to_kelvin runs",
                "it returns the temperature in Kelvin",
                "to_kelvin",
                "to_kelvin(0)",
                "273.15",
            ),
            Func(
                "to_kelvin",
                ["def to_kelvin(celsius: float) -> float:", "    return celsius + 273.15"],
            ),
        ),
        drift_then="it returns the temperature in Fahrenheit, rounded to one decimal",
        tested_gone=0,
        clean=("rename", "reformat"),
    ),
    Project(
        spec="GREET",
        slug="greeting",
        title="Greetings",
        funcs=[
            Func("greet", ["def greet(name: str) -> str:", '    return f"Hello, {name}!"']),
            Func("farewell", ["def farewell(name: str) -> str:", '    return f"Goodbye, {name}."']),
        ],
        acs=[
            Ac(
                "Greets by name",
                "a name",
                "greet runs",
                'it returns "Hello, <name>!"',
                "greet",
                'greet("Ada")',
                '"Hello, Ada!"',
            ),
            Ac(
                "Says goodbye by name",
                "a name",
                "farewell runs",
                'it returns "Goodbye, <name>."',
                "farewell",
                'farewell("Ada")',
                '"Goodbye, Ada."',
            ),
        ],
        wrong=(0, '    return f"Hello, {name}!"', '    return f"Hello, {name.upper()}!"'),
        rename=(1, [("name", "person")]),
        reformat=(
            0,
            [
                "def greet(name: str) -> str:",
                '    greeting = f"Hello, {name}!"',
                "    return greeting",
            ],
        ),
        extra=Func("shout", ["def shout(name: str) -> str:", '    return f"HEY {name.upper()}!"']),
        feature=(
            Ac(
                "Welcomes by name",
                "a name",
                "welcome runs",
                'it returns "Welcome, <name>."',
                "welcome",
                'welcome("Ada")',
                '"Welcome, Ada."',
            ),
            Func("welcome", ["def welcome(name: str) -> str:", '    return f"Welcome, {name}."']),
        ),
        drift_then='it returns "Hi, <name>!"',
        tested_gone=1,
        clean=("rename", "feature"),
    ),
    Project(
        spec="STOCK",
        slug="stock",
        title="Stock keeping",
        funcs=[
            Func(
                "add_item",
                [
                    "def add_item(stock: dict[str, int], name: str, count: int) -> dict[str, int]:",
                    "    updated = dict(stock)",
                    "    updated[name] = updated.get(name, 0) + count",
                    "    return updated",
                ],
            ),
            Func(
                "remove_item",
                [
                    "def remove_item(stock: dict[str, int], name: str, count: int) -> dict[str, int]:",  # noqa: E501
                    "    if stock.get(name, 0) < count:",
                    '        raise ValueError("not enough stock")',
                    "    updated = dict(stock)",
                    "    updated[name] -= count",
                    "    return updated",
                ],
            ),
        ],
        acs=[
            Ac(
                "Adds items",
                "a stock and an item count",
                "add_item runs",
                "the item's count goes up by that count",
                "add_item",
                'add_item({}, "pen", 2)',
                '{"pen": 2}',
            ),
            Ac(
                "Removes items",
                "a stock with enough items",
                "remove_item runs",
                "the item's count goes down by that count",
                "remove_item",
                'remove_item({"pen": 3}, "pen", 2)',
                '{"pen": 1}',
            ),
        ],
        wrong=(1, "    updated[name] -= count", "    updated[name] = count"),
        rename=(0, [("updated", "result")]),
        reformat=(
            1,
            [
                "def remove_item(stock: dict[str, int], name: str, count: int) -> dict[str, int]:",
                "    if stock.get(name, 0) < count:",
                "        raise ValueError(",
                '            "not enough stock"',
                "        )",
                "    updated = dict(stock)",
                "    updated[name] -= count",
                "    return updated",
            ],
        ),
        extra=Func(
            "clear_stock",
            [
                "def clear_stock(stock: dict[str, int]) -> dict[str, int]:",
                "    return {name: 0 for name in stock}",
            ],
        ),
        feature=(
            Ac(
                "Counts all items",
                "a stock",
                "count_items runs",
                "it returns the sum of all item counts",
                "count_items",
                'count_items({"pen": 2, "ink": 3})',
                "5",
            ),
            Func(
                "count_items",
                [
                    "def count_items(stock: dict[str, int]) -> int:",
                    "    return sum(stock.values())",
                ],
            ),
        ),
        drift_then="the item's count goes up by that count, at most 1000",
        tested_gone=1,
        clean=("reformat", "feature"),
    ),
    Project(
        spec="SLUG",
        slug="slug",
        title="URL slugs",
        funcs=[
            Func(
                "slugify",
                [
                    "def slugify(text: str) -> str:",
                    "    words = text.lower().split()",
                    '    return "-".join(words)',
                ],
            ),
            Func(
                "truncate",
                [
                    "def truncate(text: str, limit: int) -> str:",
                    "    if len(text) <= limit:",
                    "        return text",
                    '    return text[: limit - 3] + "..."',
                ],
            ),
        ],
        acs=[
            Ac(
                "Makes a slug",
                "a title",
                "slugify runs",
                "it returns the lower-case words joined by hyphens",
                "slugify",
                'slugify("Hello World")',
                '"hello-world"',
            ),
            Ac(
                "Truncates long text",
                "a text longer than the limit",
                "truncate runs",
                "it returns at most limit characters, ending in three dots",
                "truncate",
                'truncate("abcdefgh", 6)',
                '"abc..."',
            ),
        ],
        wrong=(0, '    return "-".join(words)', '    return "_".join(words)'),
        rename=(1, [("limit", "width")]),
        reformat=(
            0,
            [
                "def slugify(text: str) -> str:",
                "    words = text.lower().split()",
                "    return '-'.join(words)",
            ],
        ),
        extra=Func(
            "unslugify",
            [
                "def unslugify(slug: str) -> str:",
                '    return slug.replace("-", " ").title()',
            ],
        ),
        feature=(
            Ac(
                "Checks a slug",
                "a text",
                "is_slug runs",
                "it says whether the text is already a slug",
                "is_slug",
                'is_slug("a-b")',
                "True",
            ),
            Func(
                "is_slug", ["def is_slug(text: str) -> bool:", "    return text == slugify(text)"]
            ),
        ),
        drift_then="it returns the lower-case words joined by underscores",
        tested_gone=0,
        clean=("rename", "reformat"),
    ),
    Project(
        spec="CART",
        slug="cart",
        title="Shopping cart",
        funcs=[
            Func("total", ["def total(prices: list[int]) -> int:", "    return sum(prices)"]),
            Func(
                "discount",
                [
                    "def discount(amount: int, percent: int) -> int:",
                    "    return amount - amount * percent // 100",
                ],
            ),
        ],
        acs=[
            Ac(
                "Totals the cart",
                "a list of prices in cents",
                "total runs",
                "it returns their sum",
                "total",
                "total([100, 250])",
                "350",
            ),
            Ac(
                "Applies a discount",
                "an amount and a percentage",
                "discount runs",
                "it returns the amount minus that percentage",
                "discount",
                "discount(1000, 10)",
                "900",
            ),
        ],
        wrong=(
            1,
            "    return amount - amount * percent // 100",
            "    return amount * percent // 100",
        ),
        rename=(1, [("amount", "price")]),
        reformat=(
            0,
            ["def total(prices: list[int]) -> int:", "    return sum(", "        prices", "    )"],
        ),
        extra=Func(
            "add_tax",
            [
                "def add_tax(amount: int) -> int:",
                "    return amount + amount * 20 // 100",
            ],
        ),
        feature=(
            Ac(
                "Counts the items",
                "a list of prices",
                "item_count runs",
                "it returns how many prices there are",
                "item_count",
                "item_count([1, 2])",
                "2",
            ),
            Func(
                "item_count",
                ["def item_count(prices: list[int]) -> int:", "    return len(prices)"],
            ),
        ),
        drift_then="it returns their sum in cents, never negative",
        tested_gone=1,
        clean=("rename", "reformat"),
    ),
]


def main(argv: Sequence[str] | None = None) -> int:
    """Writes the corpus and returns the exit code.

    Args:
        argv: The arguments after the program name: an optional target
            folder (default `evals/corpus`).

    Returns:
        0 when written; 2 when the target exists or too many arguments are given.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) > 1:
        print("usage: make_corpus.py [TARGET]", file=sys.stderr)
        return 2
    target = Path(args[0]) if args else DEFAULT_TARGET
    if target.exists():
        print(f"{target} exists; remove it by hand first", file=sys.stderr)
        return 2
    for n, project in enumerate(PROJECTS, start=1):
        for case in cases(project, n):
            write(target, case)
    print("\n".join(sorted(p.name for p in target.iterdir())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
