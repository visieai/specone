"""Tests for the evaluation suite (spec: EVAL-SUITE).

Every test names the AC it covers. Nothing touches the network, GitHub or a
real LLM: the model is `tests.support.eval_llm.OracleLlm` (answers from the
corpus labels) or `StubLlm`, specone is `tests.support.eval_specone.DiskSpeconeRunner`,
GitHub is `FakeGitHub`, PR-Agent is `tests.support.eval_pr_agent.FakePrAgentRunner`.
Git is the real `git` on local repositories inside temporary folders. The
seeded corpus (`tests.support.eval_corpus`, spec CALC with fake AC IDs from
`tests.support.ac`) has one case per defect kind plus a rename-only and a
reformat-only clean case; `copies=5` gives the v1 shape.

Contract these tests fix, from the EVAL-SUITE design (Interfaces), plus the
choices the design left open (marked "fixed here"):

- `corpus.Label(ac_id, lens, path, start_line, end_line, note)`;
  `corpus.Case(id, kind, clean_kind, title, pr_number, deleted, pushes,
  labels, verdicts, path)`; `corpus.check(root, *, v1=False) -> list[str]`
  (one problem per string, naming the case ID and the field: fixed here, the
  field word appears in the problem, such as `kind`, `lens`, `verdict`,
  `labels.json`, `case.json`, `.fixture`, `deleted`, `symlink`, `line`, or the
  offending path or AC ID); `corpus.load(root)` sorted by ID, raising
  `corpus.CorpusError` on any problem; `corpus.digest(root)` SHA-256 hex.
- `recorded.Repo(case, workspace, origin, base_sha, head_sha)`,
  `recorded.build(case, dest)`, `recorded.push(repo, files, message) -> sha`
  (a file mapped to None is deleted).
- `systems.Comment(ac_id, lens, path, start_line, end_line, fingerprint,
  inline)`; `systems.Outcome(comments, new_comments, settled, verdicts,
  llm_calls, cost_usd, tokens, seconds, exit_code)`; `systems.CountingLlm(inner)`
  with `calls`; `systems.SpeconeReview(llm, *, specone, provider, model, base_url,
  workdir, prices, clock)` with `review(repo, sha, github) -> Outcome`; it
  calls `run.run` through the module attribute (so a test can watch the
  environment it passes) and makes no LLM call of its own. An
  AC-level finding's comment sits at its AC heading line in the head
  `spec.md`. Fixed here: `tokens` = input + output tokens the model reported;
  `seconds` = clock at the end minus clock at the start.
- `metrics.matches`, `metrics.score -> RunScore(precision, recall,
  verdict_accuracy, comments, cost_usd, seconds)`, `metrics.summarize(runs)
  -> Summary`, `metrics.agreement(a, b)`, `metrics.gate(summary, cases, *,
  agreement, stability) -> list[str]`, `MIN_PRECISION`, `MIN_RECALL`,
  `MIN_AGREEMENT`. Fixed here: `Summary` has `precision`, `recall` (kind ->
  median), `verdict_accuracy`, `comments_per_pr`, `cost_per_pr_usd`,
  `seconds_per_pr`, and `comments` (case ID -> median comments).
- `stability.sequence(case, reviewer, workdir) -> StabilityResult(case_id,
  second_llm_calls, second_new_comments, unrelated_new_comments,
  moved_lost, waived, waived_posted, re_raised, note)`,
  `stability.count_re_raised(runs)`, `stability.NO_WAIVER`.
- `baselines.PlainPrompt(llm, *, model, prices)`; `baselines.PrAgent(command,
  runner)`. Fixed here: PR-Agent's runner is called as `runner(argv, cwd=...,
  timeout=..., env=...)` with an explicit environment, and its review is read
  from stdout (`tests/support/eval_pr_agent.py`; the format is unverified).
- `run.run(..., report=callable)` calls it once per run with
  `run.RunReport(findings, posted, settled, verdicts, cost, reused, partials)`.
- `suite.run(cases, primary, *, baselines, workdir, out, corpus_root, date,
  provider, model, versions, k=3, max_total_usd=None) -> dict`,
  `suite.exit_code(results)`, `suite.PRIMARY`. Fixed here, the results
  layout: `date`, `provider`, `model`, `versions`, `corpus.size`,
  `corpus.sha256`, `k`, `complete`, `gate.passed`, `gate.reasons`, and
  `systems[<name>]` with `runs`, `summary` (`precision`, `recall[<kind>]`,
  `verdict_accuracy`, `comments_per_pr`, `cost_per_pr_usd`, `seconds_per_pr`),
  `agreement`, and for the primary `stability` (`re_raised`, `cases`).
  `results.json` and `posts.json` go to `out`.
- `report.render(results) -> str`, `report.WINS_HEADING`.
- `cli.main(argv)`: `check CORPUS [--v1]`, `run --corpus --provider --model
  [--base-url] --specone PATH [--pr-agent CMD] --max-total-usd N --out DIR`,
  `publish RESULTS [--out PATH]`; exit 0, 1 or 2.
"""

from __future__ import annotations

import base64
import contextlib
import dataclasses
import gzip
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable, Iterator, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from specone_review import budget, gitcmd, markers, run
from specone_review.errors import ReviewError
from specone_review.evalsuite import (
    baselines,
    corpus,
    metrics,
    recorded,
    report,
    stability,
    suite,
    systems,
)
from specone_review.evalsuite import cli as eval_cli
from specone_review.event import Event
from specone_review.findings import Lens
from specone_review.github_fake import FakeGitHub
from specone_review.inputs import parse_inputs
from specone_review.llm import LlmError, LlmReply
from specone_review.specone_cli import SpeconeCli
from tests.support import eval_corpus as seed
from tests.support.ac import ac_id
from tests.support.eval_llm import INPUT_TOKENS, OUTPUT_TOKENS, OracleLlm
from tests.support.eval_pr_agent import SAMPLE_ISSUES, FakePrAgentRunner
from tests.support.eval_specone import DiskSpeconeRunner
from tests.support.git_repo import GIT_EXE, make_repo
from tests.support.real_specone import SPECONE_EXE
from tests.support.stub_llm import StubLlm
from tests.test_action_io import input_env

ROOT = Path(__file__).resolve().parents[1]
REAL_CORPUS = ROOT / "evals" / "corpus"
EVALSUITE_SRC = ROOT / "src" / "specone_review" / "evalsuite"

AC1 = seed.AC1
AC2 = seed.AC2
CODE = seed.CODE_PATH
SPEC = seed.SPEC_PATH
DEFECT_KINDS = seed.DEFECT_KINDS
MODEL = "model-x"
PRICE = budget.Price(
    input=Decimal("1"), output=Decimal("2"), cache_write=Decimal("0"), cache_read=Decimal("0")
)
PRICES = {MODEL: PRICE}
PER_CALL = (INPUT_TOKENS * PRICE.input + OUTPUT_TOKENS * PRICE.output) / Decimal(1_000_000)
VERSIONS = {"specone-review": "0.1.0", "specone": "1.2.3", "pr-agent": "0.29.0", "python": "3.11.9"}
HOSTILE = "<script>alert(1)</script>\n::warning title=x::injected"
FP_RE = re.compile(r"<!-- specone-review:fp=([0-9a-f]{64}) -->")


# --- helpers --------------------------------------------------------------


def lab(
    ac: str | None = AC2,
    lens: Lens = "ac-implemented",
    path: str = CODE,
    start: int = 8,
    end: int = 9,
) -> corpus.Label:
    """Returns a label."""
    return corpus.Label(ac_id=ac, lens=lens, path=path, start_line=start, end_line=end, note="")


def mkcase(
    case_id: str,
    kind: corpus.Kind,
    *labels: corpus.Label,
    verdicts: Mapping[str, str] | None = None,
    clean_kind: str | None = None,
) -> corpus.Case:
    """Returns a case built in memory (no files)."""
    return corpus.Case(
        id=case_id,
        kind=kind,
        clean_kind=clean_kind,
        title=case_id,
        pr_number=1,
        deleted=(),
        pushes={},
        labels=tuple(labels),
        verdicts=dict(verdicts or {}),
        path=Path(case_id),
    )


def cm(
    ac: str | None = AC2,
    lens: Lens | None = "ac-implemented",
    path: str = CODE,
    start: int = 9,
    end: int | None = None,
    fp: str = "f",
    inline: bool = True,
) -> systems.Comment:
    """Returns a posted comment."""
    return systems.Comment(
        ac_id=ac,
        lens=lens,
        path=path,
        start_line=start,
        end_line=start if end is None else end,
        fingerprint=fp,
        inline=inline,
    )


def on(label: corpus.Label, fp: str) -> systems.Comment:
    """Returns a comment that matches `label` on its first line."""
    return cm(label.ac_id, label.lens, label.path, label.start_line, fp=fp)


def out(
    *comments: systems.Comment,
    verdicts: Mapping[str, str] | None = None,
    cost: Decimal | None = Decimal("0.01"),
    seconds: float = 1.0,
    calls: int = 1,
    settled: Sequence[str] = (),
    new: Sequence[str] | None = None,
) -> systems.Outcome:
    """Returns an outcome; new comments default to every comment's fingerprint."""
    return systems.Outcome(
        comments=tuple(comments),
        new_comments=tuple(c.fingerprint for c in comments) if new is None else tuple(new),
        settled=tuple(settled),
        verdicts=dict(verdicts or {}),
        llm_calls=calls,
        cost_usd=cost,
        tokens=0,
        seconds=seconds,
        exit_code=0,
    )


def steady(case_id: str = "u1", **changes: Any) -> stability.StabilityResult:
    """Returns a stability result that passes every AC03 check, with `changes`."""
    values: dict[str, Any] = {
        "case_id": case_id,
        "second_llm_calls": 0,
        "second_new_comments": 0,
        "unrelated_new_comments": 0,
        "moved_lost": (),
        "waived": "w" * 64,
        "waived_posted": False,
        "re_raised": 0,
        "note": "",
    }
    values.update(changes)
    return stability.StabilityResult(**values)


def gate_cases() -> list[corpus.Case]:
    """One case per defect kind, each with one label, plus one clean case."""
    return [
        mkcase("d1", "ac-test-deleted", lab(AC2, "ac-tested", SPEC, 20, 20)),
        mkcase("w1", "ac-implemented-wrongly", lab(AC2, "ac-implemented", CODE, 8, 9)),
        mkcase("u1", "unrequested-behavior", lab(None, "unrequested-change", CODE, 12, 13)),
        mkcase("a1", "approved-ac-changed", lab(AC1, "spec-drift", SPEC, 14, 14)),
        mkcase("c1", "clean", clean_kind="rename"),
    ]


def perfect(cases: Sequence[corpus.Case]) -> dict[str, systems.Outcome]:
    """Outcomes that post exactly one matching comment per label."""
    return {
        c.id: out(*(on(label, f"{c.id}-{n}") for n, label in enumerate(c.labels))) for c in cases
    }


def summary_of(
    cases: Sequence[corpus.Case], runs: Sequence[Mapping[str, systems.Outcome]]
) -> metrics.Summary:
    """Scores each run and summarizes them."""
    return metrics.summarize([metrics.score(cases, outcomes) for outcomes in runs])


def has_reason(reasons: Sequence[str], *needles: str | tuple[str, ...]) -> bool:
    """Whether one reason holds every needle (a tuple means any of its words)."""
    for reason in reasons:
        text = reason.lower()
        if all(
            any(word.lower() in text for word in (n if isinstance(n, tuple) else (n,)))
            for n in needles
        ):
            return True
    return False


def hits(comment: systems.Comment, item: corpus.Label) -> bool:
    """The AC02 match rule, written out independently of `metrics.matches`."""
    return (
        comment.ac_id == item.ac_id
        and comment.lens == item.lens
        and comment.path == item.path
        and comment.start_line <= item.end_line
        and item.start_line <= comment.end_line
    )


@contextlib.contextmanager
def offline() -> Iterator[None]:
    """Blocks every network path and removes GitHub tokens; sets the LLM key variable."""

    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("network use in an offline EVAL-SUITE test")

    env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_TOKEN", "GH_TOKEN")}
    env["SPECONE_REVIEW_API_KEY"] = "sk-test-secret"
    with (
        mock.patch.dict(os.environ, env, clear=True),
        mock.patch("socket.socket", side_effect=refuse),
        mock.patch("socket.create_connection", side_effect=refuse),
        mock.patch("urllib.request.urlopen", side_effect=refuse),
    ):
        yield


def primary(
    llm: Any,
    workdir: Path,
    *,
    prices: Mapping[str, budget.Price] = PRICES,
    clock: Callable[[], float] | None = None,
) -> systems.SpeconeReview:
    """Returns the specone-review system on `llm` with specone answered from disk."""
    extra: dict[str, Any] = {} if clock is None else {"clock": clock}
    return systems.SpeconeReview(
        llm,
        specone=SpeconeCli(["specone"], runner=DiskSpeconeRunner()),
        provider="anthropic",
        model=MODEL,
        base_url=None,
        workdir=workdir,
        prices=prices,
        **extra,
    )


def written_corpus(tmp: Path, *, copies: int = 1) -> tuple[Path, list[corpus.Case]]:
    """Writes the seeded corpus under `tmp` and loads it."""
    root = tmp / "corpus"
    seed.write_corpus(root, copies=copies)
    return root, corpus.load(root)


def by_id(cases: Sequence[corpus.Case], case_id: str) -> corpus.Case:
    return next(c for c in cases if c.id == case_id)


def sarif_results(gh: FakeGitHub) -> list[dict[str, Any]]:
    """Returns the results of the last SARIF upload."""
    uploads = [args for method, args in gh.writes if method == "upload_sarif"]
    assert uploads, "no SARIF upload"
    _commit, _ref, encoded = uploads[-1]
    doc = json.loads(gzip.decompress(base64.b64decode(encoded)))
    results: list[dict[str, Any]] = doc["runs"][0]["results"]
    return results


def inline_markers(gh: FakeGitHub, pr: int) -> set[str]:
    return {fp for c in gh.inline_comments.get(pr, []) for fp in FP_RE.findall(c.get("body", ""))}


def review_bodies(gh: FakeGitHub, pr: int) -> list[str]:
    return [str(r.get("body", "")) for r in gh.pr_reviews.get(pr, [])]


class TempCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))


def needs_git(cls: type[unittest.TestCase]) -> type[unittest.TestCase]:
    return unittest.skipIf(GIT_EXE is None, "git is not installed")(cls)


# --- EVAL-SUITE-AC01: seeded corpus ---------------------------------------


class CorpusFormatTest(TempCase):
    def test_EVAL_SUITE_AC01_seeded_corpus_passes_check(self) -> None:
        root, _cases = written_corpus(self.tmp)
        self.assertEqual(corpus.check(root), [])

    def test_EVAL_SUITE_AC01_corpus_holds_every_defect_kind_and_clean_kinds(self) -> None:
        _root, cases = written_corpus(self.tmp)
        self.assertEqual({c.kind for c in cases}, {*DEFECT_KINDS, "clean"})
        self.assertEqual({c.clean_kind for c in cases if c.kind == "clean"}, {"rename", "reformat"})
        self.assertTrue(all(c.clean_kind is None for c in cases if c.kind != "clean"))

    def test_EVAL_SUITE_AC01_load_reads_every_field_sorted_by_id(self) -> None:
        root, cases = written_corpus(self.tmp)
        self.assertEqual([c.id for c in cases], sorted(c.id for c in cases))
        unrequested = by_id(cases, "unrequested-behavior-1")
        self.assertEqual(unrequested.kind, "unrequested-behavior")
        (only,) = unrequested.labels
        self.assertEqual(
            (only.ac_id, only.lens, only.path, only.start_line, only.end_line),
            (None, "unrequested-change", CODE, 12, 13),
        )
        self.assertEqual(dict(unrequested.verdicts), {AC1: "implemented", AC2: "implemented"})
        self.assertEqual(unrequested.pr_number, 112)
        self.assertTrue(unrequested.title)
        self.assertEqual(Path(unrequested.path).resolve(), (root / unrequested.id).resolve())
        self.assertEqual(by_id(cases, "ac-test-deleted-1").deleted, (seed.SUB_TEST,))

    def test_EVAL_SUITE_AC01_ac_level_labels_name_the_spec_heading_line(self) -> None:
        _root, cases = written_corpus(self.tmp)
        (tested,) = by_id(cases, "ac-test-deleted-1").labels
        self.assertEqual((tested.ac_id, tested.lens, tested.path), (AC2, "ac-tested", SPEC))
        self.assertEqual(tested.start_line, seed.heading_line(seed.spec_text(1), AC2))
        (drift,) = by_id(cases, "approved-ac-changed-1").labels
        self.assertEqual((drift.ac_id, drift.lens), (AC1, "spec-drift"))
        changed = seed.spec_text(1, changed=True)
        self.assertEqual(drift.start_line, seed.heading_line(changed, AC1))

    def test_EVAL_SUITE_AC01_clean_cases_list_no_findings(self) -> None:
        _root, cases = written_corpus(self.tmp, copies=5)
        clean = [c for c in cases if c.kind == "clean"]
        self.assertEqual(len(clean), 10)
        for case in clean:
            self.assertEqual(case.labels, (), case.id)
        renames = [c for c in clean if c.clean_kind == "rename"]
        self.assertTrue(renames)

    def test_EVAL_SUITE_AC01_v1_shape_passes_check_v1(self) -> None:
        root, cases = written_corpus(self.tmp, copies=5)
        self.assertEqual(len(cases), 30)
        self.assertEqual(corpus.check(root, v1=True), [])

    def test_EVAL_SUITE_AC01_v1_requires_five_cases_per_defect_kind(self) -> None:
        root = self.tmp / "corpus"
        seed.write_corpus(
            root, cases=[c for c in seed.seed_cases(5) if c.id != "ac-test-deleted-5"]
        )
        self.assertEqual(corpus.check(root), [])
        problems = corpus.check(root, v1=True)
        self.assertTrue(has_reason(problems, "ac-test-deleted"), problems)

    def test_EVAL_SUITE_AC01_v1_requires_ten_clean_with_rename_and_reformat(self) -> None:
        no_reformat = [
            dataclasses.replace(c, clean_kind="rename") if c.clean_kind == "reformat" else c
            for c in seed.seed_cases(5)
        ]
        root = self.tmp / "a"
        seed.write_corpus(root, cases=no_reformat)
        self.assertTrue(has_reason(corpus.check(root, v1=True), "reformat"))
        nine_clean = [c for c in seed.seed_cases(5) if c.id != "clean-rename-5"]
        other = self.tmp / "b"
        seed.write_corpus(other, cases=nine_clean)
        self.assertTrue(has_reason(corpus.check(other, v1=True), "clean"))
        no_rename = [
            dataclasses.replace(c, clean_kind="reformat") if c.clean_kind == "rename" else c
            for c in seed.seed_cases(5)
        ]
        third = self.tmp / "c"
        seed.write_corpus(third, cases=no_rename)
        self.assertTrue(has_reason(corpus.check(third, v1=True), "rename"))


Mutation = Callable[[Path], None]


def _json_edit(name: str, change: Callable[[dict[str, Any]], None]) -> Mutation:
    def apply(folder: Path) -> None:
        data = seed.read_json(folder / name)
        change(data)
        seed.write_json(folder / name, data)

    return apply


def _set_label(**fields: Any) -> Mutation:
    def change(data: dict[str, Any]) -> None:
        data["findings"][0].update(fields)

    return _json_edit("labels.json", change)


def _drop_label_field(name: str) -> Mutation:
    def change(data: dict[str, Any]) -> None:
        del data["findings"][0][name]

    return _json_edit("labels.json", change)


def _write_file(rel: str, data: bytes) -> Mutation:
    def apply(folder: Path) -> None:
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    return apply


def _symlink(folder: Path) -> None:
    os.symlink(folder / "base" / "README.md.fixture", folder / "base" / "link.md.fixture")


# (case ID, mutation, words one problem must hold besides the case ID)
PROBLEMS: dict[str, tuple[str, Mutation, tuple[str | tuple[str, ...], ...]]] = {
    "labels on a clean case": (
        "clean-rename-1",
        _json_edit(
            "labels.json",
            lambda d: d["findings"].append(seed.label(None, "unrequested-change", CODE, 4, 5)),
        ),
        ("clean",),
    ),
    "defect case without labels": (
        "unrequested-behavior-1",
        _json_edit("labels.json", lambda d: d.update(findings=[])),
        (("label", "finding"),),
    ),
    "missing labels.json": (
        "unrequested-behavior-1",
        lambda f: (f / "labels.json").unlink(),
        ("labels.json",),
    ),
    "malformed labels.json": (
        "unrequested-behavior-1",
        _write_file("labels.json", b"{"),
        ("labels.json",),
    ),
    "label without a lens": ("unrequested-behavior-1", _drop_label_field("lens"), ("lens",)),
    "unknown lens": ("unrequested-behavior-1", _set_label(lens="style"), ("lens",)),
    "unknown AC": (
        "ac-implemented-wrongly-1",
        _set_label(ac=ac_id("CALC", 9)),
        (ac_id("CALC", 9),),
    ),
    "range outside the head file": (
        "unrequested-behavior-1",
        _set_label(end_line=99),
        ("line",),
    ),
    "start after end": (
        "unrequested-behavior-1",
        _set_label(start_line=13, end_line=12),
        ("line",),
    ),
    "backslash in a label path": (
        "unrequested-behavior-1",
        _set_label(path="src\\calc.py"),
        ("path",),
    ),
    "unknown verdict": (
        "unrequested-behavior-1",
        _json_edit("labels.json", lambda d: d["verdicts"].update({AC1: "done"})),
        ("verdict",),
    ),
    "unknown kind": (
        "unrequested-behavior-1",
        _json_edit("case.json", lambda d: d.update(kind="typo")),
        ("kind",),
    ),
    "unknown clean kind": (
        "clean-rename-1",
        _json_edit("case.json", lambda d: d.update(clean_kind="refactor")),
        ("clean_kind",),
    ),
    "missing case.json": (
        "unrequested-behavior-1",
        lambda f: (f / "case.json").unlink(),
        ("case.json",),
    ),
    "file without the .fixture suffix": (
        "unrequested-behavior-1",
        _write_file("base/src/extra.py", b"x = 1\n"),
        ("fixture",),
    ),
    "parent folder in deleted": (
        "ac-test-deleted-1",
        _json_edit("case.json", lambda d: d.update(deleted=["../outside.py"])),
        ("deleted",),
    ),
    "absolute path in deleted": (
        "ac-test-deleted-1",
        _json_edit("case.json", lambda d: d.update(deleted=["/etc/passwd"])),
        ("deleted",),
    ),
    "symlink": ("unrequested-behavior-1", _symlink, (("symlink", "symbolic", "link.md"),)),
    "file over 256 KiB": (
        "unrequested-behavior-1",
        _write_file("base/big.txt.fixture", b"x" * (256 * 1024 + 1)),
        ("big.txt",),
    ),
}


class CorpusProblemTest(TempCase):
    def corpus_with(self, case_id: str, mutation: Mutation) -> Path:
        root = self.tmp / "corpus"
        seed.write_corpus(root)
        mutation(root / case_id)
        return root

    def test_EVAL_SUITE_AC01_each_problem_is_named_with_case_and_field(self) -> None:
        for name, (case_id, mutation, words) in PROBLEMS.items():
            with self.subTest(name):
                self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
                root = self.corpus_with(case_id, mutation)
                problems = corpus.check(root)
                self.assertTrue(has_reason(problems, case_id, *words), problems)

    def test_EVAL_SUITE_AC01_load_raises_on_each_problem(self) -> None:
        for name, (case_id, mutation, _words) in PROBLEMS.items():
            with self.subTest(name):
                self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
                root = self.corpus_with(case_id, mutation)
                with self.assertRaises(corpus.CorpusError):
                    corpus.load(root)

    def test_EVAL_SUITE_AC01_bad_case_id_is_rejected(self) -> None:
        root = self.tmp / "corpus"
        bad = dataclasses.replace(seed.seed_cases()[0], id="Bad_ID")
        seed.write_corpus(root, cases=[bad])
        self.assertTrue(has_reason(corpus.check(root), "Bad_ID"))

    def test_EVAL_SUITE_AC01_missing_head_file_for_label_is_rejected(self) -> None:
        root = self.corpus_with("unrequested-behavior-1", _set_label(path="src/missing.py"))
        self.assertTrue(has_reason(corpus.check(root), "unrequested-behavior-1", "src/missing.py"))


class DigestTest(TempCase):
    def test_EVAL_SUITE_AC01_digest_is_stable_and_follows_every_byte(self) -> None:
        a = self.tmp / "a"
        b = self.tmp / "b"
        seed.write_corpus(a)
        seed.write_corpus(b)
        first = corpus.digest(a)
        self.assertRegex(first, r"^[0-9a-f]{64}$")
        self.assertEqual(first, corpus.digest(a))
        self.assertEqual(first, corpus.digest(b))
        head = b / "clean-rename-1" / "head" / (CODE + seed.SUFFIX)
        head.write_text(head.read_text(encoding="utf-8") + " ", encoding="utf-8")
        self.assertNotEqual(corpus.digest(b), first)
        labels = a / "unrequested-behavior-1" / "labels.json"
        labels.write_text(labels.read_text(encoding="utf-8").replace("12", "11", 1))
        self.assertNotEqual(corpus.digest(a), first)


class RealCorpusTest(unittest.TestCase):
    """The committed v1 corpus (design task 1.19)."""

    def test_EVAL_SUITE_AC01_real_corpus_has_thirty_cases_and_passes_v1(self) -> None:
        self.assertTrue(REAL_CORPUS.is_dir(), REAL_CORPUS)
        self.assertEqual(corpus.check(REAL_CORPUS, v1=True), [])
        cases = corpus.load(REAL_CORPUS)
        self.assertEqual(len(cases), 30)
        kinds: list[str] = [c.kind for c in cases]
        for kind in DEFECT_KINDS:
            self.assertEqual(kinds.count(kind), 5, kind)
        self.assertEqual(kinds.count("clean"), 10)

    def test_EVAL_SUITE_AC01_real_clean_cases_have_no_labels_and_include_rename(self) -> None:
        cases = corpus.load(REAL_CORPUS)
        clean = [c for c in cases if c.kind == "clean"]
        self.assertTrue(all(c.labels == () for c in clean))
        self.assertIn("rename", {c.clean_kind for c in clean})
        self.assertIn("reformat", {c.clean_kind for c in clean})
        for case in cases:
            if case.kind != "clean":
                self.assertTrue(case.labels, case.id)

    def test_EVAL_SUITE_AC01_real_corpus_files_are_fixtures_and_documented(self) -> None:
        for path in REAL_CORPUS.rglob("*"):
            rel = path.relative_to(REAL_CORPUS).parts
            if path.is_file() and len(rel) > 2 and rel[1] in ("base", "head"):
                self.assertTrue(path.name.endswith(".fixture"), path)
                self.assertFalse(path.is_symlink(), path)
        self.assertTrue((ROOT / "evals" / "README.md").is_file())

    def test_EVAL_SUITE_AC01_generator_rebuilds_the_shipped_corpus_exactly(self) -> None:
        # The corpus can be rebuilt: `evals/make_corpus.py` writes it byte for byte.
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "corpus"
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = make_corpus().main([str(target)])
            self.assertEqual(code, 0)
            self.assertEqual(len(out.getvalue().splitlines()), 30)
            made = {p.relative_to(target): p.read_bytes() for p in target.rglob("*") if p.is_file()}
            shipped = {
                p.relative_to(REAL_CORPUS): p.read_bytes()
                for p in REAL_CORPUS.rglob("*")
                if p.is_file()
            }
            self.assertEqual(sorted(made), sorted(shipped))
            for rel, data in shipped.items():
                self.assertEqual(made[rel], data, rel)

    def test_EVAL_SUITE_AC01_generator_refuses_an_existing_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stderr(io.StringIO()) as err:
                code = make_corpus().main([tmp])
            self.assertEqual(code, 2)
            self.assertIn("exists", err.getvalue())
            self.assertEqual(list(Path(tmp).iterdir()), [])


def make_corpus() -> Any:
    """Loads `evals/make_corpus.py`, which is a script, not a package module."""
    path = ROOT / "evals" / "make_corpus.py"
    name = "make_corpus"
    cached = sys.modules.get(name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Python 3.11 dataclasses look the module up in sys.modules.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@needs_git
class RecordedTest(TempCase):
    def built(self, case_id: str, dest: str = "r") -> recorded.Repo:
        _root, cases = written_corpus(self.tmp)
        target = self.tmp / dest
        target.mkdir()
        return recorded.build(by_id(cases, case_id), target)

    def git(self, repo: recorded.Repo) -> gitcmd.Git:
        return gitcmd.Git(repo.workspace)

    def test_EVAL_SUITE_AC01_same_case_gives_same_shas_every_time(self) -> None:
        first = self.built("unrequested-behavior-1", "one")
        hostile = {
            "GIT_AUTHOR_NAME": "Someone Else",
            "GIT_AUTHOR_DATE": "2001-01-01T00:00:00+0000",
            "GIT_COMMITTER_DATE": "2001-01-01T00:00:00+0000",
            "GIT_COMMITTER_EMAIL": "other@example.invalid",
            "TZ": "Asia/Dhaka",
        }
        with mock.patch.dict(os.environ, hostile):
            second = self.built("unrequested-behavior-1", "two")
        self.assertEqual((first.base_sha, first.head_sha), (second.base_sha, second.head_sha))
        self.assertRegex(first.head_sha, r"^[0-9a-f]{40}$")
        self.assertNotEqual(first.base_sha, first.head_sha)

    def test_EVAL_SUITE_AC01_head_tree_is_head_without_suffix(self) -> None:
        repo = self.built("unrequested-behavior-1")
        self.assertEqual((repo.workspace / CODE).read_text(encoding="utf-8"), seed.EXTRA_CODE)
        paths = {path for _mode, _sha, path in self.git(repo).tree(repo.head_sha)}
        self.assertEqual(paths, set(seed.base_tree(1)))
        self.assertFalse(any(p.endswith(".fixture") for p in paths))
        self.assertEqual(repo.case.id, "unrequested-behavior-1")

    def test_EVAL_SUITE_AC01_deleted_files_are_gone_at_head(self) -> None:
        repo = self.built("ac-test-deleted-1")
        head = {path for _mode, _sha, path in self.git(repo).tree(repo.head_sha)}
        base = {path for _mode, _sha, path in self.git(repo).tree(repo.base_sha)}
        self.assertIn(seed.SUB_TEST, base)
        self.assertNotIn(seed.SUB_TEST, head)

    def test_EVAL_SUITE_AC03_push_adds_a_commit_and_can_delete(self) -> None:
        repo = self.built("unrequested-behavior-1")
        sha = recorded.push(repo, {"docs/notes.txt": b"note\n", "README.md": None}, "notes")
        git = self.git(repo)
        git.fetch(sha)
        self.assertNotEqual(sha, repo.head_sha)
        self.assertTrue(git.is_ancestor(repo.head_sha, sha))
        paths = {path for _mode, _sha, path in git.tree(sha)}
        self.assertIn("docs/notes.txt", paths)
        self.assertNotIn("README.md", paths)

    def test_EVAL_SUITE_AC07_commits_are_fetched_from_the_local_origin(self) -> None:
        repo = self.built("unrequested-behavior-1")
        git = self.git(repo)
        with offline():
            git.fetch(repo.base_sha, repo.head_sha)
        self.assertEqual(git.merge_base(repo.base_sha, repo.head_sha), repo.base_sha)
        self.assertTrue(repo.origin.is_dir())
        self.assertTrue(repo.origin.resolve().is_relative_to(self.tmp.resolve()))


class CheckCommandTest(TempCase):
    def main(self, *argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = eval_cli.main(list(argv))
        return code, buffer.getvalue()

    def test_EVAL_SUITE_AC01_check_command_exit_codes(self) -> None:
        root, _cases = written_corpus(self.tmp)
        self.assertEqual(self.main("check", str(root))[0], 0)
        self.assertEqual(self.main("check", str(root), "--v1")[0], 2)
        (root / "clean-rename-1" / "case.json").unlink()
        code, text = self.main("check", str(root))
        self.assertEqual(code, 2)
        self.assertIn("clean-rename-1", text)

    def test_EVAL_SUITE_AC01_module_runs_as_a_program(self) -> None:
        root, _cases = written_corpus(self.tmp)
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        done = subprocess.run(
            [sys.executable, "-m", "specone_review.evalsuite", "check", str(root)],
            cwd=self.tmp,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        self.assertEqual(done.returncode, 0, done.stderr)


# --- EVAL-SUITE-AC02: quality metrics and gate ----------------------------


class MatchTest(unittest.TestCase):
    LABEL = lab(AC2, "ac-implemented", CODE, 8, 9)

    def test_EVAL_SUITE_AC02_same_ac_lens_file_and_overlap_matches(self) -> None:
        self.assertTrue(metrics.matches(cm(start=9), self.LABEL))
        self.assertTrue(metrics.matches(cm(start=5, end=8), self.LABEL))
        self.assertTrue(metrics.matches(cm(start=9, end=20), self.LABEL))

    def test_EVAL_SUITE_AC02_each_differing_field_fails(self) -> None:
        cases = {
            "ac": cm(ac=AC1),
            "lens": cm(lens="spec-drift"),
            "file": cm(path="src/other.py"),
            "lines before": cm(start=1, end=7),
            "lines after": cm(start=10, end=12),
        }
        for name, comment in cases.items():
            with self.subTest(name):
                self.assertFalse(metrics.matches(comment, self.LABEL))

    def test_EVAL_SUITE_AC02_no_ac_matches_only_no_ac(self) -> None:
        unrequested = lab(None, "unrequested-change", CODE, 12, 13)
        self.assertTrue(metrics.matches(cm(None, "unrequested-change", start=12), unrequested))
        self.assertFalse(metrics.matches(cm(AC1, "unrequested-change", start=12), unrequested))
        self.assertFalse(metrics.matches(cm(None, "ac-implemented", start=9), self.LABEL))

    def test_EVAL_SUITE_AC02_location_only_ignores_ac_and_lens(self) -> None:
        pr_agent = cm(None, None, CODE, 9)
        self.assertFalse(metrics.matches(pr_agent, self.LABEL))
        self.assertTrue(metrics.matches(pr_agent, self.LABEL, location_only=True))
        self.assertFalse(metrics.matches(cm(None, None, "x.py", 9), self.LABEL, location_only=True))
        self.assertFalse(metrics.matches(cm(None, None, CODE, 10), self.LABEL, location_only=True))


class ScoreTest(unittest.TestCase):
    def test_EVAL_SUITE_AC02_precision_is_pooled_over_the_corpus(self) -> None:
        a = mkcase("a", "ac-implemented-wrongly", lab())
        b = mkcase("b", "unrequested-behavior", lab(None, "unrequested-change", CODE, 12, 13))
        outcomes = {
            "a": out(cm(fp="1")),
            "b": out(
                cm(None, "unrequested-change", start=12, fp="2"),
                cm(None, "unrequested-change", start=1, fp="3"),
                cm(None, "unrequested-change", start=2, fp="4"),
            ),
        }
        score = metrics.score([a, b], outcomes)
        self.assertAlmostEqual(score.precision, 2 / 4)

    def test_EVAL_SUITE_AC02_no_posted_comment_gives_precision_one(self) -> None:
        cases = [mkcase("a", "ac-implemented-wrongly", lab())]
        self.assertEqual(metrics.score(cases, {"a": out()}).precision, 1.0)

    def test_EVAL_SUITE_AC02_recall_is_per_defect_kind(self) -> None:
        cases = [
            mkcase("w1", "ac-implemented-wrongly", lab()),
            mkcase("w2", "ac-implemented-wrongly", lab()),
            mkcase("u1", "unrequested-behavior", lab(None, "unrequested-change", CODE, 12, 13)),
            mkcase("c1", "clean", clean_kind="rename"),
        ]
        outcomes = {
            "w1": out(cm(fp="1"), cm(fp="2")),  # one label hit twice counts once
            "w2": out(),
            "u1": out(cm(None, "unrequested-change", start=13, fp="3")),
            "c1": out(),
        }
        score = metrics.score(cases, outcomes)
        self.assertEqual(
            dict(score.recall), {"ac-implemented-wrongly": 0.5, "unrequested-behavior": 1.0}
        )
        self.assertEqual(score.precision, 1.0)

    def test_EVAL_SUITE_AC02_verdict_accuracy_counts_missing_as_wrong(self) -> None:
        cases = [
            mkcase(
                "a",
                "ac-implemented-wrongly",
                lab(),
                verdicts={AC1: "implemented", AC2: "not implemented"},
            ),
            mkcase(
                "b",
                "unrequested-behavior",
                lab(None, "unrequested-change", CODE, 12, 13),
                verdicts={AC1: "implemented"},
            ),
        ]
        outcomes = {
            "a": out(verdicts={AC1: "implemented"}),
            "b": out(verdicts={AC1: "implemented", AC2: "partly"}),
        }
        self.assertAlmostEqual(metrics.score(cases, outcomes).verdict_accuracy or 0.0, 2 / 3)
        wrong = {"a": out(verdicts={AC1: "partly", AC2: "not implemented"}), "b": out()}
        self.assertAlmostEqual(metrics.score(cases, wrong).verdict_accuracy or 0.0, 1 / 3)

    def test_EVAL_SUITE_AC02_verdict_accuracy_is_none_without_any_verdict(self) -> None:
        cases = [mkcase("a", "ac-implemented-wrongly", lab(), verdicts={AC2: "partly"})]
        self.assertIsNone(metrics.score(cases, {"a": out(cm())}).verdict_accuracy)

    def test_EVAL_SUITE_AC02_verdict_system_with_no_verdict_scores_zero(self) -> None:
        # A system meant to give verdicts that gives none failed them all; n/a
        # would hide that (only PR-Agent, which never gives one, is n/a).
        cases = [mkcase("a", "ac-implemented-wrongly", lab(), verdicts={AC2: "partly"})]
        got = metrics.score(cases, {"a": out(cm())}, makes_verdicts=True)
        self.assertEqual(got.verdict_accuracy, 0.0)
        self.assertFalse(baselines.PrAgent.makes_verdicts)

    def test_EVAL_SUITE_AC02_comments_cost_and_time_per_pull_request(self) -> None:
        cases = [
            mkcase("a", "ac-implemented-wrongly", lab()),
            mkcase("c", "clean", clean_kind="rename"),
        ]
        outcomes = {
            "a": out(cm(fp="1"), cm(fp="2"), cost=Decimal("0.25"), seconds=3.5),
            "c": out(cost=None, seconds=1.0),
        }
        score = metrics.score(cases, outcomes)
        self.assertEqual(dict(score.comments), {"a": 2, "c": 0})
        self.assertEqual(dict(score.cost_usd), {"a": Decimal("0.25"), "c": None})
        self.assertEqual(dict(score.seconds), {"a": 3.5, "c": 1.0})


class SummarizeTest(unittest.TestCase):
    def test_EVAL_SUITE_AC02_summary_is_the_median_of_three_runs(self) -> None:
        cases = [
            mkcase("w1", "ac-implemented-wrongly", lab()),
            mkcase("w2", "ac-implemented-wrongly", lab()),
            mkcase("c1", "clean", clean_kind="rename"),
        ]
        wrong = cm(AC1, fp="x")
        runs = [
            # precision 2/3, recall 1.0, c1 1 comment
            {"w1": out(cm(fp="1")), "w2": out(cm(fp="2")), "c1": out(wrong)},
            # precision 1/1, recall 0.5, c1 0 comments
            {"w1": out(cm(fp="1")), "w2": out(), "c1": out()},
            # precision 2/5, recall 1.0, c1 3 comments
            {"w1": out(cm(fp="1")), "w2": out(cm(fp="2")), "c1": out(wrong, wrong, wrong)},
        ]
        summary = summary_of(cases, runs)
        self.assertAlmostEqual(summary.precision, 2 / 3)
        self.assertEqual(dict(summary.recall), {"ac-implemented-wrongly": 1.0})
        self.assertEqual(dict(summary.comments), {"w1": 1, "w2": 1, "c1": 1})
        self.assertAlmostEqual(summary.comments_per_pr, 1.0)

    def test_EVAL_SUITE_AC02_per_case_medians_are_averaged(self) -> None:
        cases = [
            mkcase("a", "ac-implemented-wrongly", lab()),
            mkcase("c", "clean", clean_kind="rename"),
        ]
        runs = [
            {
                "a": out(cost=Decimal("0.1"), seconds=1.0),
                "c": out(cost=Decimal("0.3"), seconds=3.0),
            },
            {
                "a": out(cost=Decimal("0.2"), seconds=2.0),
                "c": out(cost=Decimal("0.5"), seconds=9.0),
            },
            {
                "a": out(cost=Decimal("0.9"), seconds=8.0),
                "c": out(cost=Decimal("0.4"), seconds=4.0),
            },
        ]
        summary = summary_of(cases, runs)
        self.assertEqual(summary.cost_per_pr_usd, (Decimal("0.2") + Decimal("0.4")) / 2)
        self.assertAlmostEqual(summary.seconds_per_pr, (2.0 + 4.0) / 2)


class GateTest(unittest.TestCase):
    def gate(
        self,
        runs: Sequence[Mapping[str, systems.Outcome]],
        cases: Sequence[corpus.Case] | None = None,
        *,
        agreement: float = 1.0,
        stable: Sequence[stability.StabilityResult] = (),
    ) -> list[str]:
        chosen = list(cases or gate_cases())
        return metrics.gate(
            summary_of(chosen, runs),
            chosen,
            agreement=agreement,
            stability=list(stable) or [steady()],
        )

    def test_EVAL_SUITE_AC02_thresholds(self) -> None:
        self.assertEqual(metrics.MIN_PRECISION, 0.80)
        self.assertEqual(metrics.MIN_RECALL, 0.60)
        self.assertEqual(metrics.MIN_AGREEMENT, 0.80)

    def test_EVAL_SUITE_AC02_perfect_runs_pass(self) -> None:
        self.assertEqual(self.gate([perfect(gate_cases())] * 3), [])

    def test_EVAL_SUITE_AC02_precision_at_threshold_passes_and_below_fails(self) -> None:
        cases = gate_cases()
        at = perfect(cases)
        at["u1"] = out(*at["u1"].comments, cm(AC1, "ac-implemented", CODE, 1, fp="wrong"))
        self.assertEqual(self.gate([at] * 3), [])  # 4 of 5 = 0.80
        below = perfect(cases)
        u1 = cases[2].labels[0]
        extra = [on(u1, f"u{n}") for n in range(75)]
        wrong = [cm(AC1, "ac-implemented", CODE, 1, fp=f"w{n}") for n in range(21)]
        below["u1"] = out(*below["u1"].comments, *extra, *wrong)  # 79 of 100
        reasons = self.gate([below] * 3)
        self.assertTrue(has_reason(reasons, "precision", "79", ("0.8", "80")), reasons)

    def test_EVAL_SUITE_AC02_one_kind_below_recall_fails(self) -> None:
        def with_recall(hit: int) -> list[str]:
            labels = [lab(AC2, "ac-implemented", CODE, 100 + n, 100 + n) for n in range(100)]
            cases = [c for c in gate_cases() if c.id != "w1"]
            cases.append(mkcase("w1", "ac-implemented-wrongly", *labels))
            outcomes = perfect(cases)
            outcomes["w1"] = out(*(on(labels[n], f"h{n}") for n in range(hit)))
            return self.gate([outcomes] * 3, cases)

        self.assertEqual(with_recall(60), [])
        reasons = with_recall(59)
        self.assertTrue(
            has_reason(reasons, "recall", "ac-implemented-wrongly", "59", ("0.6", "60")), reasons
        )

    def test_EVAL_SUITE_AC02_clean_case_with_median_comment_fails(self) -> None:
        cases = gate_cases()
        noisy = perfect(cases)
        noisy["c1"] = out(cm(None, "unrequested-change", CODE, 4, fp="n"))
        reasons = self.gate([noisy, noisy, perfect(cases)], cases)
        self.assertTrue(has_reason(reasons, "c1"), reasons)

    def test_EVAL_SUITE_AC02_clean_case_with_zero_zero_five_passes(self) -> None:
        cases = gate_cases()
        loud = perfect(cases)
        loud["c1"] = out(*(cm(None, "unrequested-change", CODE, 4, fp=f"n{n}") for n in range(5)))
        clean = perfect(cases)
        summary = summary_of(cases, [clean, clean, loud])
        self.assertEqual(dict(summary.comments)["c1"], 0)
        reasons = metrics.gate(summary, cases, agreement=1.0, stability=[steady()])
        self.assertFalse(has_reason(reasons, "c1"), reasons)


@needs_git
class SpeconeReviewTest(unittest.TestCase):
    """Reviews every seeded case once with a steady oracle (production reviewer)."""

    tmp: ClassVar[Path]
    root: ClassVar[Path]
    cases: ClassVar[list[corpus.Case]]
    oracle: ClassVar[OracleLlm]
    outcomes: ClassVar[dict[str, systems.Outcome]]
    githubs: ClassVar[dict[str, FakeGitHub]]
    calls: ClassVar[dict[str, int]]
    envs: ClassVar[list[Mapping[str, str]]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.root, cls.cases = written_corpus(cls.tmp)
        cls.oracle = OracleLlm(cls.root)
        cls.outcomes, cls.githubs, cls.calls, cls.envs = {}, {}, {}, []
        real_run = run.run

        def spy(*args: Any, **kwargs: Any) -> int:
            cls.envs.append(dict(args[2] if len(args) > 2 else kwargs["env"]))
            return real_run(*args, **kwargs)

        work = cls.tmp / "work"
        work.mkdir()
        reviewer = primary(cls.oracle, work)
        with offline(), mock.patch.object(run, "run", side_effect=spy):
            for case in cls.cases:
                dest = cls.tmp / case.id
                dest.mkdir()
                repo = recorded.build(case, dest)
                gh = FakeGitHub()
                before = cls.oracle.calls
                cls.outcomes[case.id] = reviewer.review(repo, repo.head_sha, gh)
                cls.githubs[case.id] = gh
                cls.calls[case.id] = cls.oracle.calls - before

    def test_EVAL_SUITE_AC02_every_seeded_case_posts_exactly_its_labels(self) -> None:
        for case in self.cases:
            with self.subTest(case.id):
                outcome = self.outcomes[case.id]
                for item in case.labels:
                    self.assertTrue(any(hits(c, item) for c in outcome.comments), (item, outcome))
                for comment in outcome.comments:
                    self.assertTrue(any(hits(comment, item) for item in case.labels), comment)
                if case.kind == "clean":
                    self.assertEqual(outcome.comments, ())

    def test_EVAL_SUITE_AC02_verdicts_follow_the_labels(self) -> None:
        for case in self.cases:
            with self.subTest(case.id):
                got = self.outcomes[case.id].verdicts
                for ac, verdict in case.verdicts.items():
                    self.assertEqual(got.get(ac), verdict, ac)

    def test_EVAL_SUITE_AC02_added_function_after_blank_lines_is_on_its_def_line(self) -> None:
        (comment,) = self.outcomes["unrequested-behavior-1"].comments
        self.assertEqual((comment.path, comment.start_line), (CODE, 12))
        self.assertTrue(comment.inline)

    def test_EVAL_SUITE_AC02_ac_level_finding_sits_on_the_ac_heading(self) -> None:
        (comment,) = self.outcomes["ac-test-deleted-1"].comments
        self.assertEqual((comment.ac_id, comment.lens, comment.path), (AC2, "ac-tested", SPEC))
        self.assertEqual(comment.start_line, seed.heading_line(seed.spec_text(1), AC2))

    def test_EVAL_SUITE_AC02_outcome_counts_calls_tokens_cost_and_exit(self) -> None:
        for case in self.cases:
            with self.subTest(case.id):
                outcome = self.outcomes[case.id]
                calls = self.calls[case.id]
                self.assertGreater(calls, 0)
                self.assertEqual(outcome.llm_calls, calls)
                self.assertEqual(outcome.tokens, calls * (INPUT_TOKENS + OUTPUT_TOKENS))
                self.assertEqual(outcome.cost_usd, calls * PER_CALL)
                self.assertGreaterEqual(outcome.seconds, 0.0)
                expected = 1 if case.kind == "approved-ac-changed" else 0
                self.assertEqual(outcome.exit_code, expected)

    def test_EVAL_SUITE_AC02_first_review_reports_its_comments_as_new(self) -> None:
        outcome = self.outcomes["unrequested-behavior-1"]
        (comment,) = outcome.comments
        self.assertEqual(outcome.new_comments, (comment.fingerprint,))
        self.assertEqual(outcome.settled, ())

    def test_EVAL_SUITE_AC02_posted_comments_agree_with_github_and_sarif(self) -> None:
        for case in self.cases:
            with self.subTest(case.id):
                gh = self.githubs[case.id]
                outcome = self.outcomes[case.id]
                inline = {c.fingerprint for c in outcome.comments if c.inline}
                self.assertEqual(inline, inline_markers(gh, case.pr_number))
                results = {
                    r["partialFingerprints"]["primaryLocationLineHash"]: r
                    for r in sarif_results(gh)
                }
                for comment in outcome.comments:
                    result = results[comment.fingerprint]
                    self.assertTrue(str(result["ruleId"]).startswith(f"{comment.lens}/"))
                    where = result["locations"][0]["physicalLocation"]
                    self.assertEqual(where["artifactLocation"]["uri"], comment.path)
                    self.assertEqual(where["region"]["startLine"], comment.start_line)

    def test_EVAL_SUITE_AC07_review_runs_without_a_github_token(self) -> None:
        self.assertEqual(len(self.envs), len(self.cases))
        for env in self.envs:
            self.assertNotIn("GITHUB_TOKEN", env)
            self.assertLessEqual(set(env), {"GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY", "RUNNER_TEMP"})

    def test_EVAL_SUITE_AC07_review_writes_only_to_the_stand_in(self) -> None:
        gh = self.githubs["unrequested-behavior-1"]
        self.assertIn("create_review", [method for method, _args in gh.writes])


@needs_git
class SpeconeReviewEdgeTest(TempCase):
    def review(
        self,
        case_id: str,
        *,
        gh: FakeGitHub | None = None,
        clock: Callable[[], float] | None = None,
        **oracle: Any,
    ) -> tuple[systems.Outcome, FakeGitHub, corpus.Case]:
        root, cases = written_corpus(self.tmp)
        case = by_id(cases, case_id)
        dest = self.tmp / "repo"
        dest.mkdir()
        work = self.tmp / "work"
        work.mkdir()
        github = gh or FakeGitHub()
        with offline():
            repo = recorded.build(case, dest)
            got = primary(OracleLlm(root, **oracle), work, clock=clock).review(
                repo, repo.head_sha, github
            )
        return got, github, case

    def test_EVAL_SUITE_AC02_oracle_miss_and_false_positive_reach_the_outcome(self) -> None:
        missed, _gh, _case = self.review(
            "unrequested-behavior-1", misses={"unrequested-behavior-1"}
        )
        self.assertEqual(missed.comments, ())
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        noisy, _gh, _case = self.review("clean-rename-1", false_positives={"clean-rename-1"})
        (comment,) = noisy.comments
        self.assertEqual((comment.lens, comment.path), ("unrequested-change", CODE))

    def test_EVAL_SUITE_AC02_refused_comment_keeps_markers_in_the_review_body(self) -> None:
        normal, _gh, _case = self.review("unrequested-behavior-1")
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        refusing = FakeGitHub()
        refusing.fail("create_review", 422)
        fallback, gh, case = self.review("unrequested-behavior-1", gh=refusing)
        self.assertEqual(
            {c.fingerprint for c in fallback.comments}, {c.fingerprint for c in normal.comments}
        )
        body = review_bodies(gh, case.pr_number)[-1]
        for comment in fallback.comments:
            self.assertIn(markers.finding_marker(comment.fingerprint), body)
        self.assertEqual(set(fallback.new_comments), {c.fingerprint for c in fallback.comments})

    def review_with_key(self, key: str | None) -> tuple[systems.Outcome, str]:
        """Reviews one LLM case with the key variable removed and `key` passed."""
        root, cases = written_corpus(self.tmp)
        case = by_id(cases, "unrequested-behavior-1")
        dest, work = self.tmp / "repo", self.tmp / "work"
        dest.mkdir()
        work.mkdir()
        err = io.StringIO()
        with offline(), contextlib.redirect_stderr(err):
            del os.environ[systems.API_KEY_ENV]
            repo = recorded.build(case, dest)
            system = systems.SpeconeReview(
                OracleLlm(root),
                specone=SpeconeCli(["specone"], runner=DiskSpeconeRunner()),
                provider="anthropic",
                model=MODEL,
                base_url=None,
                workdir=work,
                prices=PRICES,
                api_key=key,
            )
            got = system.review(repo, repo.head_sha, FakeGitHub())
        return got, err.getvalue()

    def test_EVAL_SUITE_AC07_offline_run_takes_the_key_as_an_argument(self) -> None:
        # An offline run with a local stand-in LLM needs no real key variable.
        got, err = self.review_with_key("offline")
        self.assertGreater(got.llm_calls, 0)
        self.assertEqual(len(got.comments), 1)
        self.assertNotIn(systems.NO_KEY_NOTE, err)

    def test_EVAL_SUITE_AC02_no_key_says_specone_review_makes_no_llm_call(self) -> None:
        # Without a key the action skips its LLM step (ACTION-IO-AC07); the
        # suite says so instead of silently scoring the LLM lenses at 0.
        got, err = self.review_with_key(None)
        self.assertEqual(got.llm_calls, 0)
        self.assertIn(systems.NO_KEY_NOTE, err)

    def test_EVAL_SUITE_AC02_seconds_come_from_the_injected_clock(self) -> None:
        ticks = iter([10.0, 12.5])
        last = [12.5]

        def clock() -> float:
            last[0] = next(ticks, last[0])
            return last[0]

        outcome, _gh, _case = self.review("clean-rename-1", clock=clock)
        self.assertEqual(outcome.seconds, 2.5)


class CountingLlmTest(unittest.TestCase):
    def test_EVAL_SUITE_AC02_counting_llm_counts_complete_calls(self) -> None:
        reply = LlmReply(text="{}", input_tokens=5, output_tokens=1, cached_input_tokens=0)
        inner = StubLlm([reply, reply], tokens=7)
        counting = systems.CountingLlm(inner)
        request = mock.sentinel.request
        self.assertEqual(counting.count_input_tokens(request), 7)
        self.assertEqual(counting.complete(request), reply)
        self.assertEqual(counting.complete(request), reply)
        self.assertEqual(counting.calls, 2)
        self.assertEqual(inner.requests, [request, request])


@needs_git
class RunReportTest(TempCase):
    """`run.run(..., report=...)`: what the pipeline already knows, reported once per run."""

    def run_case(
        self,
        case_id: str,
        gh: FakeGitHub,
        llm: Any,
        *,
        report: Callable[[run.RunReport], None] | None,
        tag: str,
    ) -> tuple[int, str]:
        case = next(c for c in seed.seed_cases() if c.id == case_id)
        if not hasattr(self, "repo"):
            target = self.tmp / "repo"
            target.mkdir()
            base = {k: v.encode() for k, v in seed.base_tree(case.copy).items()}
            head = {k: v.encode() for k, v in seed.head_tree(case).items()}
            self.repo = make_repo(target, base, head)
        folder = self.tmp / tag
        folder.mkdir()
        (folder / "out").write_text("")
        (folder / "summary").write_text("")
        (folder / "work").mkdir()
        env = {
            **input_env(),
            "GITHUB_OUTPUT": str(folder / "out"),
            "GITHUB_STEP_SUMMARY": str(folder / "summary"),
            "RUNNER_TEMP": str(folder),
        }
        event = Event(
            name="pull_request",
            repo="owner/repo",
            pr_number=case.pr_number,
            base_sha=self.repo.base_sha,
            head_sha=self.repo.head_sha,
            head_repo="owner/repo",
            is_fork=False,
            workflow_run=None,
        )
        log = io.StringIO()
        extra: dict[str, Any] = {} if report is None else {"report": report}
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            code = run.run(
                parse_inputs(env, "specs/features"),
                event,
                env,
                git=gitcmd.Git(self.repo.work),
                specone=SpeconeCli(["specone"], runner=DiskSpeconeRunner()),
                github=gh,
                llm=llm,
                workdir=folder / "work",
                prices=PRICES,
                **extra,
            )
        return code, (folder / "summary").read_text(encoding="utf-8")

    def corpus_oracle(self) -> OracleLlm:
        root = self.tmp / "corpus"
        seed.write_corpus(root)
        return OracleLlm(root)

    def test_EVAL_SUITE_AC02_report_gives_posted_findings_verdicts_and_cost(self) -> None:
        reports: list[run.RunReport] = []
        gh = FakeGitHub()
        self.run_case(
            "unrequested-behavior-1", gh, self.corpus_oracle(), report=reports.append, tag="a"
        )
        (got,) = reports
        (finding,) = [f for f in got.findings if f.lens == "unrequested-change"]
        self.assertEqual(got.posted, (finding.fingerprint,))
        self.assertEqual(inline_markers(gh, 112), {finding.fingerprint})
        self.assertEqual(got.settled, ())
        self.assertEqual(dict(got.verdicts), {AC1: "implemented", AC2: "implemented"})
        self.assertIsInstance(got.cost, budget.CostReport)
        self.assertFalse(got.reused)
        self.assertEqual(tuple(got.partials), ())

    def test_EVAL_SUITE_AC03_reused_run_reports_reused_and_makes_no_call(self) -> None:
        reports: list[run.RunReport] = []
        gh = FakeGitHub()
        oracle = self.corpus_oracle()
        self.run_case("unrequested-behavior-1", gh, oracle, report=reports.append, tag="a")
        calls = oracle.calls
        self.run_case("unrequested-behavior-1", gh, oracle, report=reports.append, tag="b")
        self.assertEqual(oracle.calls, calls)
        self.assertEqual(len(reports), 2)
        self.assertTrue(reports[1].reused)
        self.assertEqual(
            {f.fingerprint for f in reports[1].findings},
            {f.fingerprint for f in reports[0].findings},
        )

    def test_EVAL_SUITE_AC02_no_report_changes_nothing(self) -> None:
        with_report, without = FakeGitHub(), FakeGitHub()
        reports: list[run.RunReport] = []
        first = self.run_case(
            "unrequested-behavior-1",
            with_report,
            self.corpus_oracle(),
            report=reports.append,
            tag="a",
        )
        second = self.run_case(
            "unrequested-behavior-1", without, self.corpus_oracle(), report=None, tag="b"
        )
        self.assertEqual(first, second)
        self.assertEqual([m for m, _a in with_report.writes], [m for m, _a in without.writes])
        self.assertEqual(len(reports), 1)


# --- EVAL-SUITE-AC03: stability with reuse on -----------------------------


class ReRaisedTest(unittest.TestCase):
    def test_EVAL_SUITE_AC03_re_raised_counts_new_posts_of_earlier_fingerprints(self) -> None:
        a = cm(fp="a")
        runs = [
            out(a, settled=("w",)),
            out(a, new=()),  # same comment, not posted again
            out(a, cm(fp="c"), new=("c",)),  # a first-time finding is not re-raised
        ]
        self.assertEqual(stability.count_re_raised(runs), 0)
        self.assertEqual(stability.count_re_raised([*runs, out(a, new=("a",))]), 1)
        self.assertEqual(stability.count_re_raised([*runs, out(cm(fp="w"), new=("w",))]), 1)
        self.assertEqual(stability.count_re_raised([*runs, out(cm(fp="c"), new=("c",))]), 1)

    def test_EVAL_SUITE_AC03_gate_fails_on_any_stability_check(self) -> None:
        cases = gate_cases()
        summary = summary_of(cases, [perfect(cases)] * 3)
        failing = {
            "re_raised": steady(re_raised=1),
            "second_llm_calls": steady(second_llm_calls=2),
            "second_new_comments": steady(second_new_comments=1),
            "unrelated_new_comments": steady(unrelated_new_comments=1),
            "moved_lost": steady(moved_lost=("f" * 64,)),
            "waived_posted": steady(waived_posted=True),
        }
        for name, result in failing.items():
            with self.subTest(name):
                reasons = metrics.gate(
                    summary, cases, agreement=1.0, stability=[steady("w1"), result]
                )
                self.assertTrue(has_reason(reasons, "u1"), reasons)

    def test_EVAL_SUITE_AC03_no_waiver_tested_is_not_a_failure(self) -> None:
        cases = gate_cases()
        summary = summary_of(cases, [perfect(cases)] * 3)
        quiet = steady("c1", waived=None, note=stability.NO_WAIVER)
        self.assertEqual(metrics.gate(summary, cases, agreement=1.0, stability=[quiet]), [])
        self.assertEqual(stability.NO_WAIVER, "no waiver tested")


class StorelessReview(systems.SpeconeReview):
    """Forgets everything between runs: each review gets a fresh GitHub (no store, no markers)."""

    def review(self, repo: recorded.Repo, sha: str, github: FakeGitHub) -> systems.Outcome:
        return super().review(repo, sha, FakeGitHub())


@needs_git
class StabilitySequenceTest(TempCase):
    def sequence(
        self, case_id: str, *, storeless: bool = False
    ) -> tuple[stability.StabilityResult, OracleLlm]:
        root, cases = written_corpus(self.tmp)
        oracle = OracleLlm(root)
        work = self.tmp / "work"
        work.mkdir()
        reviewer: systems.SpeconeReview
        if storeless:
            reviewer = StorelessReview(
                oracle,
                specone=SpeconeCli(["specone"], runner=DiskSpeconeRunner()),
                provider="anthropic",
                model=MODEL,
                base_url=None,
                workdir=work,
                prices=PRICES,
            )
        else:
            reviewer = primary(oracle, work)
        seq = self.tmp / "seq"
        seq.mkdir()
        with offline():
            result = stability.sequence(by_id(cases, case_id), reviewer, seq)
        return result, oracle

    def test_EVAL_SUITE_AC03_reuse_on_sequence_posts_nothing_new(self) -> None:
        for case_id in ("unrequested-behavior-1", "ac-implemented-wrongly-1"):
            with self.subTest(case_id):
                self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
                result, _oracle = self.sequence(case_id)
                self.assertEqual(result.case_id, case_id)
                self.assertEqual(result.second_llm_calls, 0)
                self.assertEqual(result.second_new_comments, 0)
                self.assertEqual(result.unrelated_new_comments, 0)
                self.assertEqual(tuple(result.moved_lost), ())
                self.assertIsNotNone(result.waived)
                self.assertFalse(result.waived_posted)
                self.assertEqual(result.re_raised, 0)

    def test_EVAL_SUITE_AC03_nothing_posted_reports_no_waiver_tested(self) -> None:
        result, _oracle = self.sequence("clean-rename-1")
        self.assertIsNone(result.waived)
        self.assertEqual(result.note, stability.NO_WAIVER)
        self.assertEqual(result.re_raised, 0)
        self.assertEqual(result.second_llm_calls, 0)

    def test_EVAL_SUITE_AC03_storeless_reviewer_re_raises_and_is_counted(self) -> None:
        result, _oracle = self.sequence("unrequested-behavior-1", storeless=True)
        self.assertGreater(result.re_raised, 0)
        self.assertGreater(result.second_new_comments, 0)
        cases = gate_cases()
        summary = summary_of(cases, [perfect(cases)] * 3)
        reasons = metrics.gate(summary, cases, agreement=1.0, stability=[result])
        self.assertTrue(has_reason(reasons, "unrequested-behavior-1"), reasons)


# --- EVAL-SUITE-AC04: agreement with reuse off ----------------------------


class AgreementTest(unittest.TestCase):
    def test_EVAL_SUITE_AC04_agreement_is_pooled_intersection_over_union(self) -> None:
        a = {"c1": out(cm(fp="x"), cm(fp="y")), "c2": out(cm(fp="z"))}
        b = {"c1": out(cm(fp="x")), "c2": out(cm(fp="z"))}
        self.assertAlmostEqual(metrics.agreement(a, b), 2 / 3)

    def test_EVAL_SUITE_AC04_same_fingerprint_in_two_cases_counts_twice(self) -> None:
        self.assertEqual(metrics.agreement({"c1": out(cm(fp="x"))}, {"c2": out(cm(fp="x"))}), 0.0)

    def test_EVAL_SUITE_AC04_summary_only_findings_count(self) -> None:
        a = {"c1": out(cm(fp="s", inline=False))}
        b = {"c1": out(cm(fp="s", inline=False), cm(fp="t", inline=False))}
        self.assertAlmostEqual(metrics.agreement(a, b), 1 / 2)

    def test_EVAL_SUITE_AC04_empty_cases_add_nothing_and_nothing_posted_is_one(self) -> None:
        a = {"c1": out(cm(fp="x")), "c2": out()}
        b = {"c1": out(cm(fp="x")), "c2": out()}
        self.assertEqual(metrics.agreement(a, b), 1.0)
        self.assertEqual(metrics.agreement({"c1": out()}, {"c1": out()}), 1.0)

    def test_EVAL_SUITE_AC04_one_of_three_changed_gives_two_of_four(self) -> None:
        a = {"c1": out(cm(fp="x"), cm(fp="y"), cm(fp="z"))}
        b = {"c1": out(cm(fp="x"), cm(fp="y"), cm(fp="q"))}
        self.assertAlmostEqual(metrics.agreement(a, b), 2 / 4)

    def test_EVAL_SUITE_AC04_gate_needs_eighty_percent(self) -> None:
        cases = gate_cases()
        summary = summary_of(cases, [perfect(cases)] * 3)
        self.assertEqual(metrics.gate(summary, cases, agreement=0.80, stability=[steady()]), [])
        reasons = metrics.gate(summary, cases, agreement=0.79, stability=[steady()])
        self.assertTrue(has_reason(reasons, "agreement", "79", ("0.8", "80")), reasons)


# --- the whole suite, offline (AC02 to AC07) ------------------------------


@needs_git
class OfflineSuiteTest(unittest.TestCase):
    """Runs the whole suite once on the 6-case seeded corpus with the network blocked."""

    tmp: ClassVar[Path]
    root: ClassVar[Path]
    cases: ClassVar[list[corpus.Case]]
    oracle: ClassVar[OracleLlm]
    pr_agent: ClassVar[FakePrAgentRunner]
    results: ClassVar[dict[str, Any]]
    printed: ClassVar[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.root, cls.cases = written_corpus(cls.tmp)
        cls.oracle = OracleLlm(cls.root, flaky={"clean-reformat-1"}, reason=HOSTILE)
        cls.pr_agent = FakePrAgentRunner()
        (cls.tmp / "work").mkdir()
        buffer = io.StringIO()
        with offline(), contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            cls.results = suite.run(
                cls.cases,
                primary(cls.oracle, cls.tmp / "work"),
                baselines={
                    "plain-prompt": baselines.PlainPrompt(cls.oracle, model=MODEL, prices=PRICES),
                    "pr-agent": baselines.PrAgent(["pr-agent"], cls.pr_agent),
                },
                workdir=cls.tmp / "work",
                out=cls.tmp / "out",
                corpus_root=cls.root,
                date="2026-12-01",
                provider="anthropic",
                model=MODEL,
                versions=VERSIONS,
            )
        cls.printed = buffer.getvalue()

    def system(self, name: str) -> dict[str, Any]:
        value: dict[str, Any] = self.results["systems"][name]
        return value

    def test_EVAL_SUITE_AC02_suite_runs_k_three_and_reports_every_metric(self) -> None:
        self.assertEqual(self.results["k"], 3)
        mine = self.system(suite.PRIMARY)
        self.assertEqual(len(mine["runs"]), 3)
        summary = mine["summary"]
        for key in (
            "precision",
            "recall",
            "verdict_accuracy",
            "comments_per_pr",
            "cost_per_pr_usd",
            "seconds_per_pr",
        ):
            self.assertIn(key, summary)
        self.assertEqual(set(summary["recall"]), set(DEFECT_KINDS))
        self.assertEqual(suite.PRIMARY, "specone-review")

    def test_EVAL_SUITE_AC02_label_oracle_passes_the_gate(self) -> None:
        mine = self.system(suite.PRIMARY)["summary"]
        self.assertEqual(mine["precision"], 1.0)
        self.assertTrue(all(value == 1.0 for value in mine["recall"].values()))
        self.assertEqual(mine["verdict_accuracy"], 1.0)
        self.assertTrue(self.results["gate"]["passed"], self.results["gate"]["reasons"])
        self.assertEqual(self.results["gate"]["reasons"], [])
        self.assertTrue(self.results["complete"])
        self.assertEqual(suite.exit_code(self.results), 0)

    def test_EVAL_SUITE_AC03_suite_reports_re_raised_per_case(self) -> None:
        stable = self.system(suite.PRIMARY)["stability"]
        self.assertEqual(stable["re_raised"], 0)
        self.assertEqual(len(stable["cases"]), len(self.cases))

    def test_EVAL_SUITE_AC04_agreement_uses_quality_runs_one_and_two(self) -> None:
        # The flaky clean case adds one wrong comment in run 2 only: 4 of 5.
        self.assertAlmostEqual(self.system(suite.PRIMARY)["agreement"], 4 / 5)

    def test_EVAL_SUITE_AC05_baselines_are_scored_with_the_same_metrics(self) -> None:
        for name in ("plain-prompt", "pr-agent"):
            with self.subTest(name):
                summary = self.system(name)["summary"]
                self.assertEqual(len(self.system(name)["runs"]), 3)
                self.assertIn("precision", summary)
                self.assertIn("recall", summary)
        self.assertEqual(self.system("plain-prompt")["summary"]["precision"], 1.0)
        pr_agent = self.system("pr-agent")["summary"]
        self.assertEqual(pr_agent["precision"], 0.0)
        self.assertIsNone(pr_agent["verdict_accuracy"])
        self.assertIsNone(pr_agent["cost_per_pr_usd"])

    def test_EVAL_SUITE_AC05_baseline_losses_do_not_fail_the_gate(self) -> None:
        self.assertTrue(self.results["gate"]["passed"])
        for reason in self.results["gate"]["reasons"]:
            self.assertNotIn("pr-agent", reason)

    def test_EVAL_SUITE_AC05_report_shows_systems_side_by_side_with_location_table(self) -> None:
        text = report.render(self.results)
        for name in (suite.PRIMARY, "plain-prompt", "pr-agent"):
            self.assertIn(name, text)
        self.assertRegex(text, re.compile("location", re.IGNORECASE))

    def test_EVAL_SUITE_AC05_pr_agent_got_a_head_checkout_and_no_token(self) -> None:
        self.assertTrue(self.pr_agent.calls)
        for call in self.pr_agent.calls:
            self.assertEqual(call.argv[0], "pr-agent")
            self.assertNotIn("GITHUB_TOKEN", call.env)
            self.assertNotIn("GH_TOKEN", call.env)

    def test_EVAL_SUITE_AC06_results_json_holds_inputs_versions_and_metrics(self) -> None:
        saved = json.loads((self.tmp / "out" / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, json.loads(json.dumps(self.results, default=str)))
        self.assertEqual(saved["date"], "2026-12-01")
        self.assertEqual(saved["provider"], "anthropic")
        self.assertEqual(saved["model"], MODEL)
        for key, value in VERSIONS.items():
            self.assertEqual(saved["versions"][key], value)
        self.assertEqual(saved["corpus"]["size"], 6)
        self.assertEqual(saved["corpus"]["sha256"], corpus.digest(self.root))
        self.assertIn("passed", saved["gate"])

    def test_EVAL_SUITE_AC06_report_lists_date_versions_model_size_and_metrics(self) -> None:
        text = report.render(self.results)
        for value in ("2026-12-01", "anthropic", MODEL, *VERSIONS.values()):
            self.assertIn(value, text)
        self.assertIn(corpus.digest(self.root), text)
        self.assertRegex(text, r"\b6\b")
        self.assertIn("n/a", text)
        for word in ("precision", "recall", "agreement", "re-raised"):
            self.assertIn(word, text.lower())
        for kind in DEFECT_KINDS:
            self.assertIn(kind, text)

    def test_EVAL_SUITE_AC06_report_is_deterministic(self) -> None:
        again = json.loads(json.dumps(self.results, default=str))
        self.assertEqual(report.render(self.results), report.render(self.results))
        self.assertEqual(report.render(again), report.render(self.results))

    def test_EVAL_SUITE_AC06_where_a_baseline_wins_names_the_metric(self) -> None:
        results = json.loads(json.dumps(self.results, default=str))
        results["systems"][suite.PRIMARY]["summary"]["precision"] = 0.5
        results["systems"]["plain-prompt"]["summary"]["precision"] = 0.9
        text = report.render(results)
        self.assertIn(report.WINS_HEADING, text)
        wins = text.split(report.WINS_HEADING, 1)[1].split("\n#", 1)[0]
        self.assertIn("precision", wins.lower())
        self.assertIn("plain-prompt", wins)
        alone = json.loads(json.dumps(self.results, default=str))
        alone["systems"] = {suite.PRIMARY: alone["systems"][suite.PRIMARY]}
        text = report.render(alone)
        wins = text.split(report.WINS_HEADING, 1)[1].split("\n#", 1)[0]
        self.assertIn("none", wins.lower())

    def test_EVAL_SUITE_AC06_incomplete_results_say_so(self) -> None:
        results = json.loads(json.dumps(self.results, default=str))
        results["complete"] = False
        self.assertIn("incomplete", report.render(results).lower())
        self.assertEqual(suite.exit_code(results), 1)

    def test_EVAL_SUITE_AC06_no_model_or_pr_agent_text_reaches_the_report(self) -> None:
        posts = (self.tmp / "out" / "posts.json").read_text(encoding="utf-8")
        self.assertIn("script", posts)  # the hostile text was posted to the stand-in
        text = report.render(self.results)
        self.assertNotIn("<script>", text)
        self.assertNotIn("::warning", text)
        self.assertNotIn("alert(1)", text)

    def test_EVAL_SUITE_AC06_bad_version_string_is_not_printed(self) -> None:
        results = json.loads(json.dumps(self.results, default=str))
        results["versions"]["pr-agent"] = "1.0\n<b>x</b>"
        text = report.render(results)
        self.assertNotIn("<b>x</b>", text)

    def test_EVAL_SUITE_AC06_publish_writes_the_rendered_report(self) -> None:
        path = self.tmp / "out" / "results.json"
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "eval-results.md"
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
                code = eval_cli.main(["publish", str(path), "--out", str(target)])
            self.assertEqual(code, 0, buffer.getvalue())
            expected = report.render(json.loads(path.read_text(encoding="utf-8")))
            self.assertEqual(target.read_text(encoding="utf-8"), expected)

    def test_EVAL_SUITE_AC07_suite_completes_offline_without_token(self) -> None:
        self.assertTrue(self.results["complete"])
        self.assertGreater(self.oracle.calls, 0)

    def test_EVAL_SUITE_AC07_every_write_is_recorded_in_posts_json(self) -> None:
        posts = (self.tmp / "out" / "posts.json").read_text(encoding="utf-8")
        self.assertIn("create_review", posts)
        self.assertIn("specone-review:fp=", posts)

    def test_EVAL_SUITE_AC07_printed_lines_cannot_start_a_workflow_command(self) -> None:
        for line in self.printed.splitlines():
            self.assertFalse(line.lstrip().startswith("::"), line)


@needs_git
class SuiteEdgeTest(TempCase):
    def run_suite(
        self,
        cases: Sequence[corpus.Case],
        oracle: OracleLlm,
        *,
        root: Path,
        prices: Mapping[str, budget.Price] = PRICES,
        **kwargs: Any,
    ) -> dict[str, Any]:
        work = self.tmp / "work"
        work.mkdir(exist_ok=True)
        buffer = io.StringIO()
        with offline(), contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            results: dict[str, Any] = suite.run(
                cases,
                primary(oracle, work, prices=prices),
                workdir=work,
                out=self.tmp / "out",
                corpus_root=root,
                date="2026-12-01",
                provider="anthropic",
                model=MODEL,
                versions=VERSIONS,
                **kwargs,
            )
        self.printed = buffer.getvalue()
        return results

    def test_EVAL_SUITE_AC05_perfect_baseline_does_not_pass_a_failing_primary(self) -> None:
        root, cases = written_corpus(self.tmp)
        chosen = [by_id(cases, "unrequested-behavior-1"), by_id(cases, "clean-rename-1")]
        missing = OracleLlm(root, misses={"unrequested-behavior-1"})
        results = self.run_suite(
            chosen,
            missing,
            root=root,
            baselines={
                "plain-prompt": baselines.PlainPrompt(OracleLlm(root), model=MODEL, prices=PRICES)
            },
        )
        self.assertEqual(
            results["systems"]["plain-prompt"]["summary"]["recall"]["unrequested-behavior"], 1.0
        )
        self.assertFalse(results["gate"]["passed"])
        self.assertTrue(has_reason(results["gate"]["reasons"], "recall", "unrequested-behavior"))
        self.assertEqual(suite.exit_code(results), 1)

    def test_EVAL_SUITE_AC07_spend_cap_stops_before_passing_it(self) -> None:
        root, cases = written_corpus(self.tmp)
        oracle = OracleLlm(root)
        # 0.2 USD a call: a 4-call review (0.8) stays inside the action's own
        # `budget-usd` default of 1.00, and a second one would pass the cap.
        dear = {MODEL: dataclasses.replace(PRICE, input=Decimal("2000"), output=Decimal("0"))}
        cap = Decimal("1")
        results = self.run_suite(
            cases, oracle, root=root, prices=dear, baselines={}, max_total_usd=cap
        )
        self.assertFalse(results["complete"])
        self.assertLessEqual(oracle.calls * Decimal("0.2"), cap)
        self.assertGreater(oracle.calls, 0)
        self.assertEqual(suite.exit_code(results), 1)
        self.assertIn("incomplete", report.render(results).lower())

    def test_EVAL_SUITE_AC07_failed_review_keeps_the_suite_and_marks_it_incomplete(self) -> None:
        root, cases = written_corpus(self.tmp)
        chosen = [by_id(cases, "clean-rename-1")]

        class Failing:
            def review(self, repo: Any, sha: str, github: FakeGitHub) -> systems.Outcome:
                raise LlmError(500, None)

        results = self.run_suite(
            chosen, OracleLlm(root), root=root, baselines={"plain-prompt": Failing()}
        )
        self.assertFalse(results["complete"])
        self.assertEqual(suite.exit_code(results), 1)
        self.assertTrue(any("failed" in r for r in results["gate"]["reasons"]))
        self.assertTrue((self.tmp / "out" / "results.json").is_file())
        self.assertTrue((self.tmp / "out" / "posts.json").is_file())
        self.assertEqual(len(results["systems"]["specone-review"]["runs"]), 3)

    def test_EVAL_SUITE_AC07_case_the_cap_stopped_has_no_posts_entry(self) -> None:
        root, cases = written_corpus(self.tmp)
        dear = {MODEL: dataclasses.replace(PRICE, input=Decimal("2000"), output=Decimal("0"))}
        results = self.run_suite(
            cases, OracleLlm(root), root=root, prices=dear, baselines={}, max_total_usd=Decimal("1")
        )
        posts = json.loads((self.tmp / "out" / "posts.json").read_text())["specone-review"]
        for one_run, written in zip(
            results["systems"]["specone-review"]["runs"], posts, strict=True
        ):
            self.assertLessEqual(set(written), set(one_run["outcomes"]))

    def test_EVAL_SUITE_AC06_baseline_that_never_ran_or_posted_wins_nothing(self) -> None:
        ours = {"precision": 0.85, "recall": {}, "comments": {"a": 1}, "seconds_per_pr": 5.0}
        idle = {"precision": 1.0, "recall": {}, "comments": {"a": 0}, "seconds_per_pr": 0.0}
        ran: list[dict[str, Any]] = [{"outcomes": {"a": {}}}]
        results = {
            "systems": {
                "specone-review": {"summary": ours, "agreement": 0.9, "runs": ran},
                "plain-prompt": {"summary": idle, "agreement": 1.0, "runs": ran},
                "pr-agent": {"summary": idle, "agreement": None, "runs": []},
            }
        }
        wins = report._wins(results, ["specone-review", "plain-prompt", "pr-agent"])
        self.assertFalse(any("precision" in line or "pr-agent" in line for line in wins), wins)

    def test_EVAL_SUITE_AC07_hostile_case_title_prints_as_one_escaped_line(self) -> None:
        root = self.tmp / "corpus"
        hostile = seed.seed_cases()[2]  # unrequested-behavior-1
        seed.write_corpus(root, cases=[hostile])
        meta = seed.read_json(root / hostile.id / "case.json")
        meta["title"] = "A title\n::warning title=x::forged"
        seed.write_json(root / hostile.id / "case.json", meta)
        oracle = OracleLlm(root, reason=HOSTILE)
        self.run_suite(corpus.load(root), oracle, root=root, baselines={})
        for line in self.printed.splitlines():
            self.assertFalse(line.lstrip().startswith("::"), line)


# --- EVAL-SUITE-AC05: baselines -------------------------------------------


@needs_git
class PlainPromptTest(TempCase):
    def setUp(self) -> None:
        super().setUp()
        self.root, self.cases = written_corpus(self.tmp)

    def repo(self, case_id: str) -> recorded.Repo:
        dest = self.tmp / f"repo-{case_id}"
        dest.mkdir()
        return recorded.build(by_id(self.cases, case_id), dest)

    def test_EVAL_SUITE_AC05_one_request_with_specs_and_diff(self) -> None:
        oracle = OracleLlm(self.root)
        repo = self.repo("unrequested-behavior-1")
        with offline():
            baselines.PlainPrompt(oracle, model=MODEL, prices=PRICES).review(
                repo, repo.head_sha, FakeGitHub()
            )
        (request,) = oracle.requests
        self.assertIn(seed.spec_text(1), request.prefix + request.user)
        self.assertIn("+def mul(a, b):", request.user)
        self.assertRegex(request.user, r"@@ -\d+(,\d+)? \+\d+(,\d+)? @@")

    def test_EVAL_SUITE_AC05_oracle_reply_finds_the_seeded_defect(self) -> None:
        oracle = OracleLlm(self.root)
        repo = self.repo("unrequested-behavior-1")
        with offline():
            got = baselines.PlainPrompt(oracle, model=MODEL, prices=PRICES).review(
                repo, repo.head_sha, FakeGitHub()
            )
        (comment,) = got.comments
        (item,) = by_id(self.cases, "unrequested-behavior-1").labels
        self.assertTrue(hits(comment, item))
        self.assertEqual(dict(got.verdicts), {AC1: "implemented", AC2: "implemented"})
        self.assertEqual(got.llm_calls, 1)
        self.assertEqual(got.cost_usd, PER_CALL)

    def test_EVAL_SUITE_AC05_bad_items_are_dropped(self) -> None:
        good = {
            "ac": None,
            "lens": "unrequested-change",
            "path": CODE,
            "line": 12,
            "summary": "adds mul",
        }
        reply = {
            "comments": [
                good,
                {**good, "lens": "style"},
                {**good, "line": "twelve"},
                {k: v for k, v in good.items() if k != "path"},
                "not an object",
            ],
            "verdicts": {AC1: "implemented", AC2: "nonsense"},
        }
        stub = StubLlm(
            [
                LlmReply(
                    text=json.dumps(reply), input_tokens=1, output_tokens=1, cached_input_tokens=0
                )
            ]
        )
        repo = self.repo("unrequested-behavior-1")
        with offline():
            got = baselines.PlainPrompt(stub, model=MODEL, prices=PRICES).review(
                repo, repo.head_sha, FakeGitHub()
            )
        (comment,) = got.comments
        self.assertEqual(
            (comment.ac_id, comment.lens, comment.path, comment.start_line),
            (None, "unrequested-change", CODE, 12),
        )
        self.assertEqual(dict(got.verdicts), {AC1: "implemented"})
        unreadable = StubLlm(
            [LlmReply(text="not json", input_tokens=1, output_tokens=1, cached_input_tokens=0)]
        )
        with offline():
            nothing = baselines.PlainPrompt(unreadable, model=MODEL, prices=PRICES).review(
                repo, repo.head_sha, FakeGitHub()
            )
        self.assertEqual(nothing.comments, ())

    def test_EVAL_SUITE_AC05_fingerprints_follow_moved_code(self) -> None:
        def answer(line: int) -> LlmReply:
            item = {
                "ac": None,
                "lens": "unrequested-change",
                "path": CODE,
                "line": line,
                "summary": "s",
            }
            text = json.dumps({"comments": [item], "verdicts": {}})
            return LlmReply(text=text, input_tokens=1, output_tokens=1, cached_input_tokens=0)

        repo = self.repo("unrequested-behavior-1")
        stub = StubLlm([answer(12), answer(15), answer(16)])
        plain = baselines.PlainPrompt(stub, model=MODEL, prices=PRICES)
        with offline():
            before = plain.review(repo, repo.head_sha, FakeGitHub())
            moved = recorded.push(repo, {CODE: ("\n\n\n" + seed.EXTRA_CODE).encode()}, "move")
            after = plain.review(repo, moved, FakeGitHub())
            other = plain.review(repo, moved, FakeGitHub())
        self.assertEqual(after.comments[0].fingerprint, before.comments[0].fingerprint)
        self.assertNotEqual(other.comments[0].fingerprint, before.comments[0].fingerprint)


@needs_git
class PrAgentTest(TempCase):
    def review(self, runner: FakePrAgentRunner) -> tuple[systems.Outcome, corpus.Case]:
        _root, cases = written_corpus(self.tmp)
        case = by_id(cases, "unrequested-behavior-1")
        dest = self.tmp / "repo"
        dest.mkdir()
        env = {"GITHUB_TOKEN": "ghs-secret", "GH_TOKEN": "ghs-secret2"}
        with offline(), mock.patch.dict(os.environ, env):
            repo = recorded.build(case, dest)
            got = baselines.PrAgent(["pr-agent", "--x"], runner).review(
                repo, repo.head_sha, FakeGitHub()
            )
        return got, case

    def test_EVAL_SUITE_AC05_runs_the_command_in_a_head_checkout_without_tokens(self) -> None:
        runner = FakePrAgentRunner()
        self.review(runner)
        (call,) = runner.calls
        self.assertEqual(call.argv[:2], ("pr-agent", "--x"))
        self.assertEqual(call.files.get(CODE), seed.EXTRA_CODE)
        self.assertGreater(call.timeout, 0)
        for value in call.env.values():
            self.assertNotIn("ghs-secret", value)
        self.assertNotIn("GITHUB_TOKEN", call.env)

    def test_EVAL_SUITE_AC05_issues_become_comments_without_ac_lens_or_verdict(self) -> None:
        got, _case = self.review(FakePrAgentRunner())
        self.assertEqual(
            [(c.path, c.start_line, c.end_line) for c in got.comments], list(SAMPLE_ISSUES)
        )
        self.assertTrue(all(c.ac_id is None and c.lens is None for c in got.comments))
        self.assertEqual(dict(got.verdicts), {})
        self.assertIsNone(got.cost_usd)

    def test_EVAL_SUITE_AC05_label_score_zero_location_score_from_sample(self) -> None:
        got, case = self.review(FakePrAgentRunner())
        strict = metrics.score([case], {case.id: got})
        located = metrics.score([case], {case.id: got}, location_only=True)
        self.assertEqual(strict.precision, 0.0)
        self.assertEqual(located.precision, 0.5)
        self.assertEqual(dict(located.recall), {"unrequested-behavior": 1.0})

    def test_EVAL_SUITE_AC05_failure_and_timeout_raise_review_error(self) -> None:
        for runner in (FakePrAgentRunner(returncode=1), FakePrAgentRunner(timeout=True)):
            with self.subTest(returncode=runner.returncode, timeout=runner.timeout):
                self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
                with self.assertRaises(ReviewError):
                    self.review(runner)


# --- EVAL-SUITE-AC06 and AC07: the command line ---------------------------


class CommandTest(TempCase):
    def main(self, *argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = eval_cli.main(list(argv))
        return code, buffer.getvalue()

    def test_EVAL_SUITE_AC06_missing_or_malformed_results_exit_two(self) -> None:
        target = self.tmp / "out.md"
        self.assertEqual(
            self.main("publish", str(self.tmp / "none.json"), "--out", str(target))[0], 2
        )
        bad = self.tmp / "bad.json"
        bad.write_text("{", encoding="utf-8")
        self.assertEqual(self.main("publish", str(bad), "--out", str(target))[0], 2)
        self.assertFalse(target.exists())

    def run_args(self, root: Path, *extra: str, model: str = MODEL) -> list[str]:
        return [
            "run",
            "--corpus",
            str(root),
            "--provider",
            "anthropic",
            "--model",
            model,
            "--specone",
            "specone",
            "--out",
            str(self.tmp / "out"),
            *extra,
        ]

    def refused(self, argv: Sequence[str]) -> tuple[int, str]:
        with offline(), mock.patch.dict(budget.PRICES, PRICES):
            return self.main(*argv)

    def test_EVAL_SUITE_AC02_run_refuses_a_model_without_a_price(self) -> None:
        root, _cases = written_corpus(self.tmp, copies=5)
        code, text = self.refused(self.run_args(root, "--max-total-usd", "5", model="no-price"))
        self.assertEqual(code, 2)
        self.assertNotIn("sk-test-secret", text)

    def test_EVAL_SUITE_AC07_run_refuses_a_base_url_that_is_not_https(self) -> None:
        root, _cases = written_corpus(self.tmp, copies=5)
        args = self.run_args(root, "--max-total-usd", "5", "--base-url", "http://llm.test")
        code, text = self.refused(args)
        self.assertEqual(code, 2)
        self.assertIn("https://", text)
        self.assertNotIn("sk-test-secret", text)

    def test_EVAL_SUITE_AC07_run_refuses_a_missing_or_non_positive_cap(self) -> None:
        root, _cases = written_corpus(self.tmp, copies=5)
        for extra in ((), ("--max-total-usd", "0"), ("--max-total-usd", "-1")):
            with self.subTest(extra=extra):
                code, text = self.refused(self.run_args(root, *extra))
                self.assertEqual(code, 2)
                self.assertNotIn("sk-test-secret", text)

    def test_EVAL_SUITE_AC01_run_refuses_a_corpus_that_fails_check_v1(self) -> None:
        root, _cases = written_corpus(self.tmp)  # 6 cases: not the v1 shape
        code, _text = self.refused(self.run_args(root, "--max-total-usd", "5"))
        self.assertEqual(code, 2)


class SourceTest(unittest.TestCase):
    def test_EVAL_SUITE_AC07_sources_never_name_the_real_client_or_token(self) -> None:
        files = sorted(EVALSUITE_SRC.glob("*.py"))
        self.assertTrue(files)
        for path in files:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path.name):
                self.assertNotIn("HttpGitHub", text)
                self.assertNotIn("GITHUB_TOKEN", text)

    def test_EVAL_SUITE_AC07_action_never_imports_the_suite(self) -> None:
        for path in sorted((ROOT / "src" / "specone_review").glob("*.py")):
            with self.subTest(path.name):
                self.assertNotIn("evalsuite", path.read_text(encoding="utf-8"))


def tested_acs(cli: SpeconeCli, tree: Path) -> dict[str, bool]:
    """Returns AC ID -> whether `specone trace` links a test to it."""
    return {ac["id"]: bool(ac["tests"]) for spec in cli.trace(tree)["specs"] for ac in spec["acs"]}


def is_stale(cli: SpeconeCli, tree: Path) -> bool:
    """Whether `specone validate` reports `approval_stale`."""
    return any(i["code"] == "approval_stale" for i in cli.validate(tree)["issues"])


class RealSpeconeContractTest(TempCase):
    def test_EVAL_SUITE_AC02_disk_runner_agrees_with_real_specone(self) -> None:
        real = SpeconeCli([SPECONE_EXE])
        fake = SpeconeCli(["specone"], runner=DiskSpeconeRunner())
        for case in seed.seed_cases():
            with self.subTest(case.id):
                tree = self.tmp / case.id
                for rel, text in seed.head_tree(case).items():
                    (tree / rel).parent.mkdir(parents=True, exist_ok=True)
                    (tree / rel).write_text(text, encoding="utf-8")
                self.assertEqual(tested_acs(fake, tree), tested_acs(real, tree))
                self.assertEqual(is_stale(fake, tree), is_stale(real, tree))
                self.assertEqual(is_stale(real, tree), case.kind == "approved-ac-changed")

    def test_EVAL_SUITE_AC01_shipped_corpus_reads_with_real_specone(self) -> None:
        # The v1 corpus must be valid specone input: a changed approved AC is
        # `approval_stale` at head and no other case is, and no spec has errors.
        real = SpeconeCli([SPECONE_EXE])
        for case in corpus.load(ROOT / "evals" / "corpus"):
            with self.subTest(case.id):
                tree = self.tmp / case.id
                files = {**corpus.base_files(case), **corpus.head_changes(case)}
                for rel in case.deleted:
                    files.pop(rel, None)
                for rel, data in files.items():
                    (tree / rel).parent.mkdir(parents=True, exist_ok=True)
                    (tree / rel).write_bytes(data)
                issues = real.validate(tree)["issues"]
                errors = [i["code"] for i in issues if i["severity"] == "error"]
                self.assertEqual(
                    [c for c in errors if c != "approval_stale"], [], json.dumps(issues)[:800]
                )
                self.assertEqual(is_stale(real, tree), case.kind == "approved-ac-changed")
                base = self.tmp / f"{case.id}-base"
                for rel, data in corpus.base_files(case).items():
                    (base / rel).parent.mkdir(parents=True, exist_ok=True)
                    (base / rel).write_bytes(data)
                self.assertFalse(is_stale(real, base), "an approval must be valid at base")
