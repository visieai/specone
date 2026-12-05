#!/usr/bin/env python3
"""Spec parser fuzz: `specone validate` never crashes (QA-MASS-AC03).

Feeds `specone validate --json` real spec files (this repo's specs and any
`--corpus` folder) and broken ones (empty, cut-off front matter, invalid
UTF-8, very large, and seeded mutations of the real ones). Each case is the
only spec of its own temp project and runs in its own subprocess. A case
fails when the run crashes (`crash_reasons` of `evals/mass/runner.py`),
exits with anything but 0 or 1, or prints any schema but `specone.validate/1`.

Cases are made from a seed, so a run is repeatable; `--save DIR` writes each
failing input as `<case>.md`.

Usage:
    python3 evals/mass/fuzz.py [--seed 1] [--cases 300] [--corpus DIR]... [--jobs N]
                               [--save DIR] [--json]

Exit codes: 0 no failure, 1 any failure, 2 usage error. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import random
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[2]
CLI_SRC = REPO / "plugin" / "cli" / "src"
RUNNER_PATH = Path(__file__).resolve().parent / "runner.py"
SPECS = REPO / "specs" / "features"
# Made-up projects with Spec Kit specs, plans and tasks, Superpowers plans and
# specone specs and designs: every `*.md` in them is a seed.
SEEDS = REPO / "evals" / "seeds"
CONFIG = 'specs_dir = "specs/features"\n'
SPEC_REL = Path("specs") / "features" / "fuzz" / "spec.md"
MAX_SEED_BYTES = 2_000_000


def _load_runner() -> ModuleType:
    """Imports `evals/mass/runner.py` (crash checks shared with the matrix)."""
    name = "specone_mass_runner"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, RUNNER_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {RUNNER_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


RUNNER = _load_runner()
if str(CLI_SRC) not in sys.path:
    sys.path.insert(0, str(CLI_SRC))
from specone.secrets import is_secret  # noqa: E402 (needs CLI_SRC on sys.path)


@dataclass(frozen=True)
class Case:
    """One input file for `specone validate`.

    Attributes:
        name: A short unique name, used in reports and `--save`.
        data: The raw bytes of `spec.md`.
    """

    name: str
    data: bytes


@dataclass(frozen=True)
class Failure:
    """One case that crashed.

    Attributes:
        case: The case name.
        sha256: The hash of the input, to find it again.
        reason: What went wrong.
    """

    case: str
    sha256: str
    reason: str


_GOOD = (
    "---\nid: FUZZ\ntitle: Fuzz\nstatus: draft\nowner: qa\napp: cli\ncode: []\ntests: []\n"
    "depends_on: []\nlast_reviewed: 2026-12-01\n---\n\n# Fuzz\n\n## Purpose\n\nText.\n\n"
    "## Acceptance criteria\n\n### FUZZ-AC01: One\n\n- **Given** a\n- **When** b\n- **Then** c\n\n"
    "## Constraints and non-goals\n\n- none\n"
)


def fixed_cases() -> list[Case]:
    """Returns the hand-made broken files every run includes."""
    many_acs = "".join(
        f"### FUZZ-AC{n:02d}: x\n\n- **Given** a\n- **When** b\n- **Then** c\n\n"
        for n in range(1, 3001)
    )
    return [
        Case("empty", b""),
        Case("whitespace", b" \n\t\n\r\n"),
        Case("dashes-only", b"---\n"),
        Case("two-dashes", b"---\n---\n"),
        Case("cut-front-matter", b"---\nid: FUZZ\ntitle: Fu"),
        Case("front-matter-never-closed", _GOOD.replace("\n---\n\n# Fuzz", "\n\n# Fuzz").encode()),
        Case("invalid-utf8", b"---\nid: FUZZ\xff\xfe\n---\n\x80\x81 text\n"),
        Case("bom", b"\xef\xbb\xbf" + _GOOD.encode()),
        Case("crlf", _GOOD.replace("\n", "\r\n").encode()),
        Case("cr-only", _GOOD.replace("\n", "\r").encode()),
        Case("nul-bytes", _GOOD.encode().replace(b"Fuzz", b"F\x00z")),
        Case("very-large", (_GOOD + "word " * 1_000_000 + "\n").encode()),
        Case("one-long-line", b"x" * 1_000_000),
        Case("many-acs", _GOOD.replace("### FUZZ-AC01: One", many_acs).encode()),
        Case(
            "yaml-junk-values",
            b"---\nid: [\ntitle: {a: b\nstatus: !!python/object x\nowner: *anchor\n"
            b"code: [[[[\ntests: '\ndepends_on: -\n---\n",
        ),
        Case("duplicate-keys", _GOOD.replace("id: FUZZ\n", "id: FUZZ\nid: OTHER\n").encode()),
        Case("surrogate-escape", _GOOD.encode() + b"\xed\xa0\x80\n"),
        Case("deep-lists", ("- " * 5000 + "x\n").encode()),
        Case("heading-only-acs", b"## Acceptance criteria\n" + b"### \n" * 2000),
        Case("binary-noise", bytes(range(256)) * 64),
        Case("unicode-ids", _GOOD.replace("FUZZ", "FÜZZ​").encode()),
    ]


def corpus_files(dirs: Sequence[Path] = ()) -> list[Path]:
    """Lists real spec files to mutate.

    Always this repo's specs and every `*.md` in `evals/seeds/`; from each
    extra folder, the `*.md` files under a `specs` folder.

    Secret file names (the CLI denylist) are skipped and never opened.

    Args:
        dirs: Extra folders, for example other repos (read only).

    Returns:
        Sorted file paths.
    """
    found = set(SPECS.glob("*/spec.md"))
    found |= {
        p
        for p in SEEDS.rglob("*.md")
        if p.is_file()
        and not p.is_symlink()
        and not any(is_secret(x) for x in p.relative_to(SEEDS).parts)
    }
    for top in dirs:
        for path in top.rglob("*.md"):
            parts = path.relative_to(top).parts
            if "specs" not in parts[:-1] or any(is_secret(p) for p in parts):
                continue
            if path.is_file() and not path.is_symlink():
                found.add(path)
    return sorted(found)


def _mutations() -> list[tuple[str, Callable[[random.Random, bytes], bytes]]]:
    """The mutation kinds applied to real specs."""

    def truncate(rng: random.Random, data: bytes) -> bytes:
        return data[: rng.randrange(len(data) + 1)]

    def flip(rng: random.Random, data: bytes) -> bytes:
        out = bytearray(data)
        for _ in range(rng.randint(1, 20)):
            if out:
                out[rng.randrange(len(out))] = rng.randrange(256)
        return bytes(out)

    def insert(rng: random.Random, data: bytes) -> bytes:
        at = rng.randrange(len(data) + 1)
        return data[:at] + rng.randbytes(rng.randint(1, 64)) + data[at:]

    def delete(rng: random.Random, data: bytes) -> bytes:
        at = rng.randrange(len(data) + 1)
        return data[:at] + data[at + rng.randint(1, 200) :]

    def shuffle(rng: random.Random, data: bytes) -> bytes:
        lines = data.split(b"\n")
        rng.shuffle(lines)
        return b"\n".join(lines)

    def duplicate(rng: random.Random, data: bytes) -> bytes:
        lines = data.split(b"\n")
        at = rng.randrange(len(lines))
        return b"\n".join(lines[:at] + lines[at : at + 5] * rng.randint(2, 50) + lines[at:])

    def drop_line(rng: random.Random, data: bytes) -> bytes:
        lines = data.split(b"\n")
        del lines[rng.randrange(len(lines))]
        return b"\n".join(lines)

    def unicode(rng: random.Random, data: bytes) -> bytes:
        text = data.decode("utf-8", "replace")
        at = rng.randrange(len(text) + 1)
        junk = "".join(
            chr(rng.choice([0x2028, 0x200B, 0xFEFF, 0x1F600, 0x0301, 0x202E]))
            for _ in range(rng.randint(1, 10))
        )
        return (text[:at] + junk + text[at:]).encode("utf-8", "surrogatepass")

    return [
        ("truncate", truncate),
        ("flip", flip),
        ("insert", insert),
        ("delete", delete),
        ("shuffle", shuffle),
        ("duplicate", duplicate),
        ("drop-line", drop_line),
        ("unicode", unicode),
    ]


def make_cases(seed: int, count: int, corpus: Sequence[Path] = ()) -> list[Case]:
    """Builds the fixed cases plus `count` seeded cases.

    Every third seeded case is a real file unchanged; the rest are mutations.

    Args:
        seed: The random seed; the same seed gives the same cases.
        count: How many seeded cases to add.
        corpus: Extra folders with real specs.

    Returns:
        The cases, fixed ones first.
    """
    rng = random.Random(seed)  # noqa: S311 (test data, not security)
    seeds = [p for p in corpus_files(corpus) if p.stat().st_size <= MAX_SEED_BYTES]
    datas = [p.read_bytes() for p in seeds]
    kinds = _mutations()
    cases = fixed_cases()
    for n in range(count):
        pick = rng.randrange(len(datas))
        data = datas[pick]
        stem = seeds[pick].parent.name
        if n % 3 == 0:
            cases.append(Case(f"{n:04d}-real-{stem}", data))
            continue
        kind, mutate = kinds[rng.randrange(len(kinds))]
        cases.append(Case(f"{n:04d}-{kind}-{stem}", mutate(rng, data)))
    return cases


def run_case(case: Case, cli_src: Path = CLI_SRC) -> list[str]:
    """Runs `specone validate --json` on one case in its own temp project.

    Args:
        case: The input.
        cli_src: The folder that holds the `specone` package.

    Returns:
        Failure reasons; empty when the run is fine.
    """
    with tempfile.TemporaryDirectory(prefix="specone-fuzz-") as tmp:
        root = Path(tmp)
        (root / ".specone").mkdir()
        (root / ".specone" / "config.toml").write_text(CONFIG, encoding="utf-8")
        (root / SPEC_REL).parent.mkdir(parents=True)
        (root / SPEC_REL).write_bytes(case.data)
        run = RUNNER.run_specone(root, ["validate"], case.name, cli_src)
    reasons = list(RUNNER.crash_reasons(run))
    if run.exit_code not in (0, 1) and not any("exit code" in r for r in reasons):
        reasons.append(f"exit code {run.exit_code}")
    payload = RUNNER._payload(run)
    if payload is not None and payload.get("schema") != "specone.validate/1":
        reasons.append(f"schema {payload.get('schema')}, not specone.validate/1")
    return reasons


def run_fuzz(cases: Sequence[Case], cli_src: Path = CLI_SRC, jobs: int = 0) -> list[Failure]:
    """Runs every case, in parallel threads, and lists the failures in case order.

    Args:
        cases: The inputs.
        cli_src: The folder that holds the `specone` package.
        jobs: Worker threads; 0 means the CPU count.

    Returns:
        One failure per failed case.
    """
    workers = jobs or os.cpu_count() or 2
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda c: run_case(c, cli_src), cases))
    return [
        Failure(case.name, hashlib.sha256(case.data).hexdigest(), "; ".join(reasons))
        for case, reasons in zip(cases, results, strict=True)
        if reasons
    ]


def main(
    argv: Sequence[str] | None = None,
    cli_src: Path = CLI_SRC,
    extra: Sequence[Case] = (),
) -> int:
    """Runs the fuzz and prints the report.

    Args:
        argv: The arguments (default `sys.argv[1:]`).
        cli_src: The folder that holds the `specone` package (tests pass a fake).
        extra: More cases, for tests.

    Returns:
        0 without failures, 1 with any, 2 on a usage error.
    """
    parser = argparse.ArgumentParser(description="Fuzz `specone validate` (QA-MASS-AC03).")
    parser.add_argument("--seed", type=int, default=1, help="random seed (default 1)")
    parser.add_argument("--cases", type=int, default=300, help="seeded cases (default 300)")
    parser.add_argument("--corpus", action="append", default=[], help="folder with real specs")
    parser.add_argument("--jobs", type=int, default=0, help="parallel runs (default: CPUs)")
    parser.add_argument("--save", default=None, help="write failing inputs into this folder")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)
    corpus = [Path(c) for c in args.corpus]
    missing = [str(c) for c in corpus if not c.is_dir()]
    if missing or args.cases < 0:
        print(
            f"error: not a folder: {', '.join(missing)}" if missing else "error: --cases < 0",
            file=sys.stderr,
        )
        return 2
    start = time.monotonic()
    cases = [*make_cases(args.seed, args.cases, corpus), *extra]
    failures = run_fuzz(cases, cli_src, args.jobs)
    seconds = round(time.monotonic() - start, 2)
    if args.save and failures:
        out = Path(args.save)
        out.mkdir(parents=True, exist_ok=True)
        by_name = {c.name: c for c in cases}
        for f in failures:
            (out / f"{f.case}.md").write_bytes(by_name[f.case].data)
    if args.json:
        report = {
            "schema": "specone.fuzz-run/1",
            "ok": not failures,
            "seed": args.seed,
            "cases": len(cases),
            "failures": [f.__dict__ for f in failures],
            "seconds": seconds,
        }
        print(json.dumps(report, indent=2))
    else:
        for f in failures:
            print(f"FAIL {f.case} ({f.sha256[:12]}): {f.reason}")
        print(f"fuzz: {len(cases)} cases (seed {args.seed}), {len(failures)} failures, {seconds} s")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
