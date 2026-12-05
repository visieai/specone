"""Tests for incremental review and result reuse (spec: REVIEW-INCREMENTAL).

Every test names the AC it covers. Outside effects go through fakes only:
`HistoryGit` (a `FakeGit` with parents, a movable merge base and commits that
can be gone), the fake specone runner, `StubLlm` behind a scripted `reviewer`
and `FakeGitHub` holding the findings store on the state ref. Fixture AC IDs
are built with `tests.support.ac.ac_id`, so `specone validate` never reads
them as citations.

Contract these tests fix, from the REVIEW-INCREMENTAL design:

- `incremental.Decision(plan, recheck, carried, verdicts)` and
  `incremental.Done(head_sha, merge_base, key, findings, verdicts)`.
- `incremental.key_parts(inputs, review_map, diff, head) -> dict` and
  `incremental.reuse_key(parts) -> str` (SHA-256 hex of canonical JSON);
  the version comes from `specone_review.__version__` and the prompt version
  from `prompts.PROMPT_VERSION`.
- `incremental.choose(review_map, changed) -> frozenset[str]`.
- `incremental.decide(prev, key, merge_base, head_sha, git, review_map) ->
  Decision`; `Git.fetch(last)` raising `ReviewError` means the commit is
  gone, and so does `Git.is_ancestor` raising it.
- `incremental.advance(store, pr_number, done) -> Store`; `done=None`
  returns the store with `prs` as loaded.
- `incremental.encode(finding) -> dict[str, str]` (no `Location.code`) and
  `incremental.decode(data) -> Finding`.
- `PrState(last_reviewed_sha, reuse_key)` still builds an R1 state; the new
  fields `merge_base` (default "") and the carried findings have defaults.
- `run.run(..., reviewer=...)` asks the reviewer only about the ACs to
  re-check, builds its map from the merge base to head (through
  `run.build_map`), writes `reused` and `cost-usd`, and records the new
  `PrState` only after a complete run.

The "no duplicate post" half of REVIEW-INCREMENTAL-AC07 needs publishing
(REVIEW-PUBLISH, R3); these tests cover the "not reused, reviews again" half.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import re
import tempfile
import unittest
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

import specone_review
from specone_review import incremental, mapping, noise, prompts, run
from specone_review.diff import FileDiff, Hunk
from specone_review.errors import ReviewError
from specone_review.event import Event
from specone_review.findings import Finding, Location, Severity
from specone_review.github_fake import FakeGitHub
from specone_review.incremental import (
    Done,
    advance,
    choose,
    decide,
    decode,
    encode,
    key_parts,
    reuse_key,
)
from specone_review.inputs import Inputs, parse_inputs
from specone_review.llm import LlmClient, LlmError
from specone_review.mapping import AcRef, ReviewMap
from specone_review.specone_cli import SpeconeCli
from specone_review.store import Entry, PrState, Status, Store, StoreRepo
from tests.support.ac import ac_id
from tests.support.fake_git import FakeGit
from tests.support.fake_specone import FakeSpeconeRunner
from tests.support.spec_project import BASE_SHA, FixtureSpec, payloads
from tests.support.stub_llm import StubLlm
from tests.test_action_io import input_env, no_network_no_subprocess, read_outputs
from tests.test_cost_noise import (
    PRICE,
    ScriptedReviewer,
    ac_level_finding,
    code_finding,
    replies,
    request,
    sid,
)

REF = "refs/specone-review/state"
PR = 7

SHOP = FixtureSpec("SHOP", acs=1)
CART = FixtureSpec("CART", acs=1)
SHOP_AC = ac_id("SHOP", 1)
CART_AC = ac_id("CART", 1)

BASE = BASE_SHA
A = "c" * 40  # commit 1: implements SHOP and CART
B = "d" * 40  # commit 2: adds a SHOP test on top of A
C = "e" * 40  # a force-pushed replacement of A and B
BASE2 = "f" * 40  # the target branch moved on
B2 = "9" * 40  # B with BASE2 merged in

PARENTS: dict[str, tuple[str, ...]] = {
    BASE: (),
    A: (BASE,),
    B: (A,),
    C: (BASE,),
    BASE2: (BASE,),
    B2: (B, BASE2),
}

# Budgets for `ScriptedReviewer` requests (100 input tokens, 1000 max output
# tokens) at PRICE: the worst case of one call is 0.004125 USD and a reply
# costs 0.00014 USD.
NO_CALL_BUDGET = "0.001"
ONE_CALL_BUDGET = "0.0042"

HEX64 = re.compile(r"^[0-9a-f]{64}$")


# --- fixture project -----------------------------------------------------


def project() -> dict[str, dict[str, bytes]]:
    """Returns the commits of a pull request touching SHOP and CART."""
    base: dict[str, bytes] = {".specone/config.toml": b'specs_dir = "specs/features"\n'}
    for spec in (SHOP, CART):
        base[spec.spec_path] = spec.spec_md()
        base[spec.test_path] = b"def test_placeholder():\n    pass\n"
        base[spec.code_path] = b"v0 = 0\n"
    a = {
        **base,
        SHOP.code_path: b"def shop():\n    return 1\n",
        CART.code_path: b"def cart():\n    return 1\n",
    }
    shop_test = f"def test_{SHOP_AC.replace('-', '_')}():\n    assert shop() == 1\n".encode()
    b = {**a, SHOP.test_path: shop_test}
    c = {**b, SHOP.code_path: b"def shop():\n    return 2\n"}
    notes = {"docs/notes.md": b"target branch moved\n"}
    return {BASE: base, A: a, B: b, C: c, BASE2: {**base, **notes}, B2: {**b, **notes}}


class HistoryGit(FakeGit):
    """A `FakeGit` with commit parents, a movable merge base and gone commits.

    Attributes:
        base: What `merge_base` returns.
        gone: Commits that can no longer be fetched (dropped by a force-push).
        diffs: Every (a, b) passed to `diff`, in order.
    """

    def __init__(
        self, commits: Mapping[str, Mapping[str, bytes]], parents: Mapping[str, Sequence[str]]
    ) -> None:
        """Creates the fake with BASE as merge base and no gone commit."""
        super().__init__(commits, merge_base=BASE)
        self.base = BASE
        self.parents = {sha: tuple(ps) for sha, ps in parents.items()}
        self.gone: set[str] = set()
        self.diffs: list[tuple[str, str]] = []

    def _present(self, sha: str) -> None:
        if sha in self.gone:
            raise ReviewError(f"git: {sha} is not a valid commit")

    def fetch(self, *refs: str) -> None:
        """Records the refs; raises `ReviewError` for a gone commit."""
        for ref in refs:
            self._present(ref)
        super().fetch(*refs)

    def merge_base(self, a: str, b: str) -> str:
        """Returns the configured merge base."""
        return self.base

    def is_ancestor(self, a: str, b: str) -> bool:
        """Whether `a` is `b` or reachable from `b` through the parents."""
        self._present(a)
        todo, seen = [b], set()
        while todo:
            sha = todo.pop()
            if sha == a:
                return True
            if sha not in seen:
                seen.add(sha)
                todo.extend(self.parents.get(sha, ()))
        return False

    def diff(self, a: str, b: str) -> str:
        """Records the pair and returns the diff; raises for a gone commit."""
        self._present(a)
        self.diffs.append((a, b))
        return super().diff(a, b)


Ask = noise.Ask


class ImplementationReviewer:
    """A reviewer whose model says "implemented" only when it sees the code.

    It reads the spec's hunks in the map `run` built last: an added line in
    `src/<spec>.py` means implemented (no finding); otherwise it reports a
    major `ac-implemented` finding.

    Attributes:
        asked: AC IDs `ask` was called with, in order.
    """

    def __init__(self, maps: list[ReviewMap]) -> None:
        """Creates the reviewer over the maps `run` builds."""
        self.maps = maps
        self.asked: list[str] = []

    def __call__(self, client: LlmClient) -> Ask:
        """Returns the `ask` for one run."""

        def ask(ac: str) -> noise.Review:
            self.asked.append(ac)
            client.complete(request(user=ac))
            spec_id = ac.rsplit("-AC", 1)[0]
            code = f"src/{spec_id.lower()}.py"
            hunks = self.maps[-1].hunks.get(spec_id, ())
            if any(h.path == code and any(ln.startswith("+") for ln in h.lines) for h in hunks):
                return noise.Review((), "implemented")
            spec_path = f"specs/features/{spec_id.lower()}/spec.md"
            found = ac_level_finding(ac, Severity.MAJOR, spec_path=spec_path, rule="no-code")
            return noise.Review((found,), "not implemented")

        return ask


@dataclass
class RunResult:
    code: int
    outputs: dict[str, str]
    summary: str
    llm: StubLlm
    writes: list[tuple[str, tuple[Any, ...]]]


class IncrementalRunCase(unittest.TestCase):
    """Runs `run.run` several times on one pull request with every outside effect faked."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.git = HistoryGit(project(), PARENTS)
        self.github = FakeGitHub()
        self.maps: list[ReviewMap] = []
        self.runs = 0

    def run_at(
        self,
        head: str,
        reviewer: Callable[[LlmClient], Ask] | None = None,
        *,
        llm: StubLlm | None = None,
        base_sha: str = BASE,
        **inputs: str,
    ) -> RunResult:
        """Runs the action on `head`; inputs default to `reproduce: 1`, `fail-on: never`."""
        self.runs += 1
        output_file = self.tmp / f"out{self.runs}"
        summary_file = self.tmp / f"summary{self.runs}"
        output_file.write_text("")
        summary_file.write_text("")
        env = {
            **input_env(**{"reproduce": "1", "fail_on": "never", **inputs}),
            "GITHUB_OUTPUT": str(output_file),
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "RUNNER_TEMP": str(self.tmp),  # analyze runs write their artifact here (FORK-SECURITY)
        }
        stub = llm if llm is not None else StubLlm(replies(10))
        workdir = self.tmp / f"work{self.runs}"
        workdir.mkdir()
        event = Event(
            name="pull_request",
            repo="owner/repo",
            pr_number=PR,
            base_sha=base_sha,
            head_sha=head,
            head_repo="owner/repo",
            is_fork=False,
            workflow_run=None,
        )
        real_build_map = mapping.build_map

        def capture(*args: Any, **kwargs: Any) -> ReviewMap:
            built = real_build_map(*args, **kwargs)
            self.maps.append(built)
            return built

        writes_before = len(self.github.writes)
        log = io.StringIO()
        with (
            no_network_no_subprocess(),
            contextlib.redirect_stdout(log),
            contextlib.redirect_stderr(log),
            mock.patch("specone_review.run.build_map", side_effect=capture),
        ):
            code = run.run(
                parse_inputs(env, "specs/features"),
                event,
                env,
                git=self.git,
                specone=SpeconeCli(["specone"], runner=FakeSpeconeRunner(payloads([SHOP, CART]))),
                github=self.github,
                llm=stub,
                workdir=workdir,
                reviewer=reviewer if reviewer is not None else ScriptedReviewer(),
                prices={"model-x": PRICE},
            )
        return RunResult(
            code=code,
            outputs=read_outputs(output_file),
            summary=summary_file.read_text(encoding="utf-8"),
            llm=stub,
            writes=self.github.writes[writes_before:],
        )

    def store(self) -> Store:
        store, _ = StoreRepo(self.github, REF).load()
        return store

    def pr_state(self) -> PrState | None:
        return self.store().prs.get(PR)

    def set_status(self, fp: str, status: Status) -> None:
        """Changes one store entry's status on the state ref, as a waiver would."""
        store, parent = StoreRepo(self.github, REF).load()
        entry = store.entries[fp]
        entries = {**store.entries, fp: replace(entry, status=status, who="owner")}
        StoreRepo(self.github, REF).save(Store(entries, store.prs), parent)


def cart_finding(severity: Severity = Severity.MAJOR) -> Finding:
    """Returns the LLM finding the first review reports on CART."""
    return code_finding(CART_AC, severity, path=CART.code_path, line=1, rule="cart-bug")


def shop_finding() -> Finding:
    """Returns an LLM finding on SHOP."""
    return code_finding(SHOP_AC, Severity.MAJOR, path=SHOP.code_path, line=1, rule="shop-bug")


# --- unit fixtures -------------------------------------------------------


def ref(ac: str, head_hash: str = "1" * 64) -> AcRef:
    return AcRef(ac, "title", "text", head_hash, head_hash)


def hunk(path: str, text: str = "x") -> Hunk:
    return Hunk(path, 1, 1, 1, 2, (" context", f"+{text}"))


def unit_map(*, extra: Mapping[str, tuple[AcRef, ...]] | None = None) -> ReviewMap:
    """Returns a map of SHOP (code and test hunks) and CART (code hunk)."""
    touched = {"CART": (ref(CART_AC),), "SHOP": (ref(SHOP_AC),), **(extra or {})}
    return ReviewMap(
        touched=touched,
        hunks={
            "CART": (hunk(CART.code_path),),
            "SHOP": (hunk(SHOP.code_path), hunk(SHOP.test_path)),
        },
        spec_files={s: f"specs/features/{s.lower()}/spec.md" for s in touched},
        spec_changes=(),
        test_links=(),
        tested_at_head={SHOP_AC: (SHOP.test_path,), CART_AC: (CART.test_path,)},
        not_covered=(),
        validate_errors={},
    )


def correctness_finding(path: str) -> Finding:
    """Returns an LLM correctness finding with no AC ID."""
    return code_finding(
        None, Severity.MAJOR, path=path, line=1, rule="likely-bug", lens="correctness"
    )


def earlier_state(
    findings: Sequence[Finding], verdicts: Mapping[str, str], *, key: str = "k" * 64
) -> PrState:
    """Returns the `PrState` a complete run at A (merge base BASE) recorded."""
    done = Done(
        head_sha=A, merge_base=BASE, key=key, findings=tuple(findings), verdicts=dict(verdicts)
    )
    return advance(Store({}, {}), PR, done).prs[PR]


def fingerprints(found: Sequence[Finding]) -> set[str]:
    return {f.fingerprint for f in found}


# --- REVIEW-INCREMENTAL-AC01: first review -------------------------------


class FirstReviewDecideTest(unittest.TestCase):
    def setUp(self) -> None:
        self.git = HistoryGit(project(), PARENTS)

    def test_REVIEW_INCREMENTAL_AC01_no_state_gives_full_plan_with_every_touched_ac(self) -> None:
        got = decide(None, "k" * 64, BASE, B, self.git, unit_map())
        self.assertEqual(got.plan, "full")
        self.assertEqual(got.recheck, frozenset({SHOP_AC, CART_AC}))
        self.assertEqual(got.carried, ())

    def test_REVIEW_INCREMENTAL_AC01_removed_ac_is_not_rechecked(self) -> None:
        removed = AcRef(ac_id("SHOP", 2), "gone", "text", "1" * 64, None)
        rmap = unit_map(extra={"SHOP": (ref(SHOP_AC), removed)})
        got = decide(None, "k" * 64, BASE, B, self.git, rmap)
        self.assertEqual(got.recheck, frozenset({SHOP_AC, CART_AC}))

    def test_REVIEW_INCREMENTAL_AC01_state_without_merge_base_counts_as_first_review(
        self,
    ) -> None:
        # An R1 store entry, or one rebuilt from markers only: SHA and key, no merge base.
        prev = PrState(A, "k" * 64)
        got = decide(prev, "k" * 64, BASE, B, self.git, unit_map())
        self.assertEqual(got.plan, "full")
        self.assertEqual(got.recheck, frozenset({SHOP_AC, CART_AC}))
        self.assertEqual(got.carried, ())


class AdvanceTest(unittest.TestCase):
    def done(self, *findings: Finding) -> Done:
        return Done(
            head_sha=B,
            merge_base=BASE,
            key="k" * 64,
            findings=findings,
            verdicts={SHOP_AC: "implemented"},
        )

    def test_REVIEW_INCREMENTAL_AC01_complete_run_records_head_merge_base_and_key(self) -> None:
        got = advance(Store({}, {}), PR, self.done(shop_finding()))
        state = got.prs[PR]
        self.assertEqual(state.last_reviewed_sha, B)
        self.assertEqual(state.merge_base, BASE)
        self.assertEqual(state.reuse_key, "k" * 64)

    def test_REVIEW_INCREMENTAL_AC01_advance_keeps_entries_and_other_pull_requests(self) -> None:
        entry = Entry("f" * 64, "waived", "owner", "ok", A, "2026-12-01")
        other = PrState("2" * 40, "o" * 64)
        store = Store({entry.fingerprint: entry}, {3: other})
        got = advance(store, PR, self.done())
        self.assertEqual(got.entries, store.entries)
        self.assertEqual(got.prs[3], other)

    def test_REVIEW_INCREMENTAL_AC01_new_state_round_trips_through_the_store_file(self) -> None:
        found = (
            shop_finding(),
            ac_level_finding(CART_AC, Severity.MAJOR, spec_path=CART.spec_path),
        )
        store = advance(Store({}, {}), PR, self.done(*found))
        self.assertEqual(Store.from_json(store.to_json()), store)

    def test_REVIEW_INCREMENTAL_AC01_store_file_holds_no_code(self) -> None:
        secret = code_finding(SHOP_AC, Severity.MAJOR, path=SHOP.code_path, rule="r")
        secret = replace(
            secret,
            location=Location(SHOP.code_path, 1, 1, "secret_marker_code = compute_token()"),
        )
        text = advance(Store({}, {}), PR, self.done(secret)).to_json()
        self.assertNotIn("secret_marker_code", text)
        self.assertNotIn("compute_token", text)

    def test_REVIEW_INCREMENTAL_AC01_r1_store_file_still_loads(self) -> None:
        text = json.dumps(
            {
                "schema": "specone-review.store/1",
                "entries": {},
                "prs": {str(PR): {"last_reviewed_sha": A, "reuse_key": "k" * 64}},
            }
        )
        state = Store.from_json(text).prs[PR]
        self.assertEqual((state.last_reviewed_sha, state.reuse_key), (A, "k" * 64))
        self.assertEqual(state.merge_base, "")


class EncodeTest(unittest.TestCase):
    def test_REVIEW_INCREMENTAL_AC01_encode_gives_strings_without_code(self) -> None:
        found = replace(
            shop_finding(),
            location=Location(SHOP.code_path, 3, 4, "secret_marker_code()"),
        )
        data = encode(found)
        self.assertTrue(all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()))
        self.assertNotIn("secret_marker_code", json.dumps(data))

    def test_REVIEW_INCREMENTAL_AC01_decode_restores_everything_but_code(self) -> None:
        code_level = replace(
            correctness_finding(CART.code_path),
            location=Location(CART.code_path, 3, 4, "x = 1"),
            passes=2,
        )
        ac_level = ac_level_finding(SHOP_AC, Severity.BLOCKER, spec_path=SHOP.spec_path)
        for found in (code_level, ac_level):
            with self.subTest(lens=found.lens):
                got = decode(encode(found))
                expected = (
                    found
                    if found.location is None
                    else replace(found, location=replace(found.location, code=""))
                )
                self.assertEqual(got, expected)


class FirstReviewRunTest(IncrementalRunCase):
    def test_REVIEW_INCREMENTAL_AC01_every_touched_ac_is_reviewed(self) -> None:
        reviewer = ScriptedReviewer()
        result = self.run_at(B, reviewer)
        self.assertEqual(sorted(reviewer.asked), [CART_AC, SHOP_AC])
        self.assertEqual(result.outputs["reused"], "false")

    def test_REVIEW_INCREMENTAL_AC01_whole_diff_against_merge_base(self) -> None:
        self.run_at(B)
        self.assertEqual(self.git.diffs, [(BASE, B)])
        paths = {h.path for hunks in self.maps[-1].hunks.values() for h in hunks}
        self.assertLessEqual({SHOP.code_path, CART.code_path, SHOP.test_path}, paths)

    def test_REVIEW_INCREMENTAL_AC01_head_sha_recorded_as_last_reviewed(self) -> None:
        self.run_at(B)
        state = self.pr_state()
        assert state is not None
        self.assertEqual(state.last_reviewed_sha, B)
        self.assertEqual(state.merge_base, BASE)
        self.assertRegex(state.reuse_key, HEX64)


# --- REVIEW-INCREMENTAL-AC02: only ACs touched by new changes ------------


class ChooseTest(unittest.TestCase):
    def test_REVIEW_INCREMENTAL_AC02_code_change_chooses_its_spec_acs(self) -> None:
        self.assertEqual(choose(unit_map(), frozenset({CART.code_path})), frozenset({CART_AC}))

    def test_REVIEW_INCREMENTAL_AC02_spec_change_chooses_its_acs(self) -> None:
        self.assertEqual(choose(unit_map(), frozenset({SHOP.spec_path})), frozenset({SHOP_AC}))

    def test_REVIEW_INCREMENTAL_AC02_trace_linked_test_chooses_only_its_ac(self) -> None:
        login1, login2 = ac_id("LOGIN", 1), ac_id("LOGIN", 2)
        rmap = dataclasses.replace(
            unit_map(extra={"LOGIN": (ref(login1), ref(login2))}),
            tested_at_head={login2: ("tests/test_login_two.py",)},
        )
        got = choose(rmap, frozenset({"tests/test_login_two.py"}))
        self.assertEqual(got, frozenset({login2}))

    def test_REVIEW_INCREMENTAL_AC02_unrelated_change_chooses_nothing(self) -> None:
        self.assertEqual(choose(unit_map(), frozenset({"README.md"})), frozenset())


class IncrementalDecideTest(unittest.TestCase):
    def setUp(self) -> None:
        self.git = HistoryGit(project(), PARENTS)
        self.shop = shop_finding()
        self.cart = ac_level_finding(CART_AC, Severity.MAJOR, spec_path=CART.spec_path)
        self.bug_kept = correctness_finding(CART.code_path)
        self.bug_changed = correctness_finding(SHOP.test_path)
        self.prev = earlier_state(
            [self.shop, self.cart, self.bug_kept, self.bug_changed],
            {SHOP_AC: "partly", CART_AC: "partly"},
        )

    def decide_b(self) -> incremental.Decision:
        # A..B changes only tests/test_shop.py.
        return decide(self.prev, "n" * 64, BASE, B, self.git, unit_map())

    def test_REVIEW_INCREMENTAL_AC02_ancestor_gives_incremental_plan(self) -> None:
        self.assertEqual(self.decide_b().plan, "incremental")

    def test_REVIEW_INCREMENTAL_AC02_new_changes_choose_the_acs_to_recheck(self) -> None:
        self.assertEqual(self.decide_b().recheck, frozenset({SHOP_AC}))
        self.assertIn((A, B), self.git.diffs)

    def test_REVIEW_INCREMENTAL_AC02_findings_of_acs_not_chosen_are_carried(self) -> None:
        carried = fingerprints(self.decide_b().carried)
        self.assertIn(self.cart.fingerprint, carried)
        self.assertNotIn(self.shop.fingerprint, carried)

    def test_REVIEW_INCREMENTAL_AC02_finding_without_ac_is_carried_by_path(self) -> None:
        carried = fingerprints(self.decide_b().carried)
        self.assertIn(self.bug_kept.fingerprint, carried)
        self.assertNotIn(self.bug_changed.fingerprint, carried)

    def test_REVIEW_INCREMENTAL_AC02_verdicts_carried_only_for_acs_not_chosen(self) -> None:
        self.assertEqual(self.decide_b().verdicts, {CART_AC: "partly"})

    def test_REVIEW_INCREMENTAL_AC02_findings_of_untouched_acs_are_not_carried(self) -> None:
        gone = code_finding(ac_id("GONE", 1), Severity.MAJOR, path="src/gone.py", rule="g")
        prev = earlier_state([self.cart, gone], {})
        got = decide(prev, "n" * 64, BASE, B, self.git, unit_map())
        self.assertNotIn(gone.fingerprint, fingerprints(got.carried))


class IncrementalRunTest(IncrementalRunCase):
    def first_run(self) -> None:
        """Reviews commit 1 (A): SHOP is implemented, CART gets an open finding."""
        self.run_at(A, ScriptedReviewer({CART_AC: [[cart_finding()]]}))

    def test_REVIEW_INCREMENTAL_AC02_only_acs_touched_since_a_are_rechecked(self) -> None:
        self.first_run()
        reviewer = ScriptedReviewer()
        result = self.run_at(B, reviewer)
        self.assertEqual(reviewer.asked, [SHOP_AC])
        self.assertEqual(result.outputs["reused"], "false")

    def test_REVIEW_INCREMENTAL_AC02_chosen_ac_gets_hunks_from_merge_base(self) -> None:
        self.first_run()
        self.run_at(B)
        shop_paths = {h.path for h in self.maps[-1].hunks.get("SHOP", ())}
        self.assertIn(SHOP.code_path, shop_paths)
        self.assertIn((BASE, B), self.git.diffs)

    def test_REVIEW_INCREMENTAL_AC02_open_finding_of_ac_not_chosen_is_carried(self) -> None:
        self.first_run()
        reviewer = ScriptedReviewer()
        result = self.run_at(B, reviewer)
        self.assertNotIn(CART_AC, reviewer.asked)
        self.assertEqual(result.outputs["findings-count"], "1")
        self.assertIn(sid(cart_finding()), result.summary)
        self.assertEqual(self.store().entries[cart_finding().fingerprint].status, "open")

    def test_REVIEW_INCREMENTAL_AC02_implemented_in_commit_1_tested_in_commit_2(self) -> None:
        reviewer = ImplementationReviewer(self.maps)
        self.run_at(A, reviewer)
        result = self.run_at(B, reviewer)
        self.assertEqual(reviewer.asked[-1], SHOP_AC)
        self.assertNotIn("ac-implemented", result.summary)
        self.assertEqual(result.outputs["findings-count"], "0")

    def test_REVIEW_INCREMENTAL_AC02_last_reviewed_commit_moves_to_b(self) -> None:
        self.first_run()
        self.run_at(B)
        state = self.pr_state()
        assert state is not None
        self.assertEqual(state.last_reviewed_sha, B)


# --- REVIEW-INCREMENTAL-AC03: full review after force-push or new base ---


class FullDecideTest(unittest.TestCase):
    def setUp(self) -> None:
        self.git = HistoryGit(project(), PARENTS)
        self.prev = earlier_state(
            [ac_level_finding(CART_AC, Severity.MAJOR, spec_path=CART.spec_path)],
            {CART_AC: "partly"},
        )

    def assert_full(self, got: incremental.Decision) -> None:
        self.assertEqual(got.plan, "full")
        self.assertEqual(got.recheck, frozenset({SHOP_AC, CART_AC}))
        self.assertEqual(got.carried, ())

    def test_REVIEW_INCREMENTAL_AC03_last_sha_not_an_ancestor_gives_full(self) -> None:
        self.assert_full(decide(self.prev, "n" * 64, BASE, C, self.git, unit_map()))

    def test_REVIEW_INCREMENTAL_AC03_last_sha_not_fetchable_gives_full(self) -> None:
        self.git.gone.add(A)
        self.assert_full(decide(self.prev, "n" * 64, BASE, B, self.git, unit_map()))

    def test_REVIEW_INCREMENTAL_AC03_moved_merge_base_gives_full(self) -> None:
        # A is still an ancestor of B2, but the merge base is now BASE2.
        self.assert_full(decide(self.prev, "n" * 64, BASE2, B2, self.git, unit_map()))


class FullRunTest(IncrementalRunCase):
    def first_run(self) -> None:
        self.run_at(A, ScriptedReviewer({CART_AC: [[cart_finding()]]}))

    def assert_full_review(self, result: RunResult, reviewer: ScriptedReviewer) -> None:
        self.assertEqual(sorted(reviewer.asked), [CART_AC, SHOP_AC])
        # CART was not found again: nothing is carried over.
        self.assertEqual(result.outputs["findings-count"], "0")

    def test_REVIEW_INCREMENTAL_AC03_force_push_reviews_everything(self) -> None:
        self.first_run()
        reviewer = ScriptedReviewer()
        result = self.run_at(C, reviewer)
        self.assert_full_review(result, reviewer)
        self.assertNotIn((A, C), self.git.diffs)

    def test_REVIEW_INCREMENTAL_AC03_gone_last_commit_reviews_everything(self) -> None:
        self.first_run()
        self.git.gone.add(A)
        reviewer = ScriptedReviewer()
        result = self.run_at(B, reviewer)
        self.assert_full_review(result, reviewer)

    def test_REVIEW_INCREMENTAL_AC03_moved_merge_base_reviews_everything(self) -> None:
        self.first_run()
        self.git.base = BASE2
        reviewer = ScriptedReviewer()
        result = self.run_at(B2, reviewer, base_sha=BASE2)
        self.assert_full_review(result, reviewer)
        state = self.pr_state()
        assert state is not None
        self.assertEqual((state.last_reviewed_sha, state.merge_base), (B2, BASE2))

    def test_REVIEW_INCREMENTAL_AC03_waived_finding_stays_settled(self) -> None:
        self.first_run()
        fp = cart_finding().fingerprint
        self.set_status(fp, "waived")
        reviewer = ScriptedReviewer({CART_AC: [[cart_finding()]]})
        result = self.run_at(C, reviewer, fail_on="minor")
        self.assertIn(CART_AC, reviewer.asked)
        self.assertEqual(result.outputs["findings-count"], "0")
        self.assertEqual(result.code, 0)
        self.assertEqual(self.store().entries[fp].status, "waived")

    def test_REVIEW_INCREMENTAL_AC03_accepted_finding_stays_settled(self) -> None:
        self.first_run()
        fp = cart_finding().fingerprint
        self.set_status(fp, "accepted")
        result = self.run_at(C, ScriptedReviewer({CART_AC: [[cart_finding()]]}), fail_on="minor")
        self.assertEqual(result.outputs["findings-count"], "0")
        self.assertEqual(self.store().entries[fp].status, "accepted")


# --- REVIEW-INCREMENTAL-AC04: reuse with no AI call ----------------------


class ReuseDecideTest(unittest.TestCase):
    def setUp(self) -> None:
        self.git = HistoryGit(project(), PARENTS)
        self.found = [
            ac_level_finding(CART_AC, Severity.BLOCKER, spec_path=CART.spec_path),
            correctness_finding(SHOP.code_path),
        ]

    def test_REVIEW_INCREMENTAL_AC04_same_key_gives_reuse_with_nothing_to_recheck(self) -> None:
        prev = earlier_state(self.found, {CART_AC: "not implemented"}, key="k" * 64)
        got = decide(prev, "k" * 64, BASE, A, self.git, unit_map())
        self.assertEqual(got.plan, "reuse")
        self.assertEqual(got.recheck, frozenset())
        self.assertEqual(fingerprints(got.carried), fingerprints(self.found))
        self.assertEqual(got.verdicts, {CART_AC: "not implemented"})

    def test_REVIEW_INCREMENTAL_AC04_other_key_is_not_reused(self) -> None:
        prev = earlier_state(self.found, {}, key="k" * 64)
        got = decide(prev, "n" * 64, BASE, A, self.git, unit_map())
        self.assertNotEqual(got.plan, "reuse")

    def test_REVIEW_INCREMENTAL_AC04_empty_key_is_never_reused(self) -> None:
        prev = earlier_state(self.found, {}, key="")
        got = decide(prev, "", BASE, A, self.git, unit_map())
        self.assertNotEqual(got.plan, "reuse")


class ReuseRunTest(IncrementalRunCase):
    def first_run(self) -> RunResult:
        return self.run_at(B, ScriptedReviewer({CART_AC: [[cart_finding(Severity.BLOCKER)]]}))

    def test_REVIEW_INCREMENTAL_AC04_same_key_makes_no_llm_call(self) -> None:
        self.first_run()
        reviewer = ScriptedReviewer()
        result = self.run_at(B, reviewer, llm=StubLlm())
        self.assertEqual(result.llm.calls, 0)
        self.assertEqual(reviewer.asked, [])

    def test_REVIEW_INCREMENTAL_AC04_outputs_reused_true_and_cost_zero(self) -> None:
        first = self.first_run()
        self.assertNotEqual(Decimal(first.outputs["cost-usd"]), 0)
        result = self.run_at(B, llm=StubLlm())
        self.assertEqual(result.outputs["reused"], "true")
        self.assertEqual(Decimal(result.outputs["cost-usd"]), 0)

    def test_REVIEW_INCREMENTAL_AC04_nothing_new_is_posted(self) -> None:
        self.first_run()
        comments_before = len(self.github.inline_comments.get(PR, []))
        result = self.run_at(B, llm=StubLlm())
        # Updating the summary in place and re-uploading SARIF post no new
        # comment (REVIEW-PUBLISH-AC04, AC06).
        posted = {name for name, _ in result.writes} & {"create_review", "reply", "resolve_thread"}
        self.assertEqual(posted, set())
        self.assertEqual(len(self.github.inline_comments.get(PR, [])), comments_before)

    def test_REVIEW_INCREMENTAL_AC04_carried_findings_are_reported(self) -> None:
        first = self.first_run()
        result = self.run_at(B, llm=StubLlm())
        self.assertEqual(result.outputs["findings-count"], first.outputs["findings-count"])
        self.assertEqual(result.outputs["blockers-count"], "1")
        self.assertIn(sid(cart_finding(Severity.BLOCKER)), result.summary)
        self.assertIn("reused", result.summary.lower())

    def test_REVIEW_INCREMENTAL_AC04_gate_fails_on_carried_blocker(self) -> None:
        self.first_run()
        result = self.run_at(B, llm=StubLlm(), fail_on="blocker")
        self.assertEqual(result.outputs["reused"], "true")
        self.assertEqual(result.code, 1)


# --- REVIEW-INCREMENTAL-AC05: what the reuse key covers ------------------

SPEC_PATH = SHOP.spec_path
LOCK = "package-lock.json"
OUTSIDE = "README.md"


class ReuseKeyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.head = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.write(SHOP.code_path, "def shop():\n    return 1\n")
        self.write(SPEC_PATH, "spec text\n")
        self.write(LOCK, "lock 1\n")
        self.write(OUTSIDE, "readme 1\n")
        self.inputs = parse_inputs(input_env(), "specs/features")
        self.map = ReviewMap(
            touched={"SHOP": (ref(SHOP_AC),)},
            hunks={"SHOP": (hunk(SHOP.code_path),)},
            spec_files={"SHOP": SPEC_PATH},
            spec_changes=(),
            test_links=(),
            tested_at_head={},
            not_covered=(),
            validate_errors={},
        )
        self.diff = [
            FileDiff(SHOP.code_path, None, "M", (hunk(SHOP.code_path),)),
            FileDiff(LOCK, None, "M", (hunk(LOCK),)),
            FileDiff("src/old.py", None, "D", ()),
        ]
        self.before = self.key()

    def write(self, rel: str, text: str) -> None:
        path = self.head / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def key(self, inputs: Inputs | None = None, rmap: ReviewMap | None = None) -> str:
        parts = key_parts(inputs or self.inputs, rmap or self.map, self.diff, self.head)
        return reuse_key(parts)

    def test_REVIEW_INCREMENTAL_AC05_key_is_sha256_hex_and_stable(self) -> None:
        self.assertRegex(self.before, HEX64)
        self.assertEqual(self.key(), self.before)

    def test_REVIEW_INCREMENTAL_AC05_key_ignores_insertion_order(self) -> None:
        parts = key_parts(self.inputs, self.map, self.diff, self.head)
        reordered = dict(reversed(list(parts.items())))
        self.assertEqual(reuse_key(reordered), reuse_key(parts))

    def test_REVIEW_INCREMENTAL_AC05_touched_file_content_changes_key(self) -> None:
        self.write(SHOP.code_path, "def shop():\n    return 2\n")
        self.assertNotEqual(self.key(), self.before)

    def test_REVIEW_INCREMENTAL_AC05_touched_spec_text_changes_key(self) -> None:
        self.write(SPEC_PATH, "spec text, edited\n")
        self.assertNotEqual(self.key(), self.before)

    def test_REVIEW_INCREMENTAL_AC05_ac_text_changes_key(self) -> None:
        rmap = dataclasses.replace(self.map, touched={"SHOP": (ref(SHOP_AC, "2" * 64),)})
        self.assertNotEqual(self.key(rmap=rmap), self.before)

    def test_REVIEW_INCREMENTAL_AC05_tool_version_changes_key(self) -> None:
        with patched("__version__", "99.0.0", specone_review, incremental):
            self.assertNotEqual(self.key(), self.before)

    def test_REVIEW_INCREMENTAL_AC05_prompt_version_changes_key(self) -> None:
        with patched("PROMPT_VERSION", "specone-review-prompt/99", prompts, incremental):
            self.assertNotEqual(self.key(), self.before)

    def test_REVIEW_INCREMENTAL_AC05_each_listed_input_changes_key(self) -> None:
        other_reproduce = 1 if self.inputs.reproduce == 2 else 2
        changes: dict[str, Any] = {
            "llm_provider": "openai" if self.inputs.llm_provider == "anthropic" else "anthropic",
            "llm_base_url": "https://llm.example.test/v1",
            "llm_model": "model-y",
            "correctness": not self.inputs.correctness,
            "min_severity": Severity.NIT,
            "max_comments": self.inputs.max_comments + 1,
            "reproduce": other_reproduce,
            "budget_usd": self.inputs.budget_usd + Decimal("0.5"),
            "max_input_tokens": self.inputs.max_input_tokens + 1,
            "max_files": self.inputs.max_files + 1,
            "max_diff_lines": self.inputs.max_diff_lines + 1,
        }
        for name, value in changes.items():
            with self.subTest(input=name):
                self.assertNotEqual(getattr(self.inputs, name), value)
                self.assertNotEqual(self.key(replace(self.inputs, **{name: value})), self.before)

    def test_REVIEW_INCREMENTAL_AC05_other_inputs_keep_key(self) -> None:
        changes: dict[str, Any] = {
            "fail_on": None,
            "sarif": not self.inputs.sarif,
            "mode": "analyze",
            "state_ref": "refs/specone-review/other",
            "github_token": "other-token",
            "api_key": "sk-other",
        }
        for name, value in changes.items():
            with self.subTest(input=name):
                self.assertNotEqual(getattr(self.inputs, name), value)
                self.assertEqual(self.key(replace(self.inputs, **{name: value})), self.before)

    def test_REVIEW_INCREMENTAL_AC05_file_outside_the_diff_keeps_key(self) -> None:
        self.write(OUTSIDE, "readme 2\n")
        self.write("src/unrelated.py", "x = 1\n")
        self.assertEqual(self.key(), self.before)

    def test_REVIEW_INCREMENTAL_AC05_skip_glob_file_keeps_key(self) -> None:
        self.write(LOCK, "lock 2\n")
        self.assertEqual(self.key(), self.before)


@contextlib.contextmanager
def patched(name: str, value: str, *modules: ModuleType) -> Iterator[None]:
    """Sets `name` to `value` in each module that has it."""
    with contextlib.ExitStack() as stack:
        for module in modules:
            if hasattr(module, name):
                stack.enter_context(mock.patch.object(module, name, value))
        yield


class ReuseKeyRunTest(IncrementalRunCase):
    def test_REVIEW_INCREMENTAL_AC05_listed_input_change_reviews_again(self) -> None:
        self.run_at(B)
        reviewer = ScriptedReviewer()
        result = self.run_at(B, reviewer, max_comments="5")
        self.assertEqual(result.outputs["reused"], "false")
        self.assertEqual(sorted(reviewer.asked), [CART_AC, SHOP_AC])
        self.assertGreater(result.llm.calls, 0)

    def test_REVIEW_INCREMENTAL_AC05_other_input_change_is_reused(self) -> None:
        self.run_at(B)
        result = self.run_at(B, llm=StubLlm(), fail_on="minor", sarif="false")
        self.assertEqual(result.outputs["reused"], "true")
        self.assertEqual(result.llm.calls, 0)


# --- REVIEW-INCREMENTAL-AC06: failed and partial runs do not advance -----


class NoAdvanceTest(unittest.TestCase):
    def test_REVIEW_INCREMENTAL_AC06_no_done_keeps_loaded_state(self) -> None:
        store = Store({}, {PR: earlier_state([shop_finding()], {SHOP_AC: "partly"})})
        self.assertEqual(advance(store, PR, None), store)

    def test_REVIEW_INCREMENTAL_AC06_no_done_on_first_run_records_nothing(self) -> None:
        self.assertNotIn(PR, advance(Store({}, {}), PR, None).prs)


class PartialRunTest(IncrementalRunCase):
    def complete_then(self, **second: Any) -> tuple[PrState | None, RunResult]:
        """Reviews A completely, then runs on B with `second`; returns the state after A."""
        self.run_at(A, ScriptedReviewer({CART_AC: [[cart_finding()]]}))
        after_a = self.pr_state()
        result = self.run_at(B, **second)
        return after_a, result

    def test_REVIEW_INCREMENTAL_AC06_budget_stop_keeps_earlier_state(self) -> None:
        after_a, _ = self.complete_then(budget_usd=NO_CALL_BUDGET)
        self.assertIsNotNone(after_a)
        self.assertEqual(self.pr_state(), after_a)

    def test_REVIEW_INCREMENTAL_AC06_llm_error_keeps_earlier_state(self) -> None:
        after_a, _ = self.complete_then(llm=StubLlm([LlmError(500, None)]))
        self.assertIsNotNone(after_a)
        self.assertEqual(self.pr_state(), after_a)

    def test_REVIEW_INCREMENTAL_AC06_size_cap_keeps_earlier_state(self) -> None:
        after_a, _ = self.complete_then(max_files="1")
        self.assertIsNotNone(after_a)
        self.assertEqual(self.pr_state(), after_a)

    def test_REVIEW_INCREMENTAL_AC06_next_run_starts_from_commit_before_partial(self) -> None:
        self.complete_then(budget_usd=NO_CALL_BUDGET)
        reviewer = ScriptedReviewer()
        self.git.diffs.clear()
        result = self.run_at(B, reviewer)
        self.assertEqual(result.outputs["reused"], "false")
        self.assertIn((A, B), self.git.diffs)
        self.assertEqual(reviewer.asked, [SHOP_AC])

    def test_REVIEW_INCREMENTAL_AC06_partial_first_run_records_no_state(self) -> None:
        reviewer = ScriptedReviewer({SHOP_AC: [[shop_finding()]], CART_AC: [[cart_finding()]]})
        result = self.run_at(B, reviewer, budget_usd=ONE_CALL_BUDGET)
        self.assertEqual(len(result.llm.requests), 1)
        self.assertNotIn(PR, self.store().prs)

    def test_REVIEW_INCREMENTAL_AC06_partial_run_still_saves_statuses(self) -> None:
        reviewer = ScriptedReviewer({SHOP_AC: [[shop_finding()]], CART_AC: [[cart_finding()]]})
        self.run_at(B, reviewer, budget_usd=ONE_CALL_BUDGET)
        saved = set(self.store().entries)
        self.assertTrue(saved & {shop_finding().fingerprint, cart_finding().fingerprint})


# --- REVIEW-INCREMENTAL-AC07: re-run after a budget stop -----------------


class RerunAfterBudgetTest(IncrementalRunCase):
    def stopped_run(self) -> None:
        """A first run on S (= B) that stops on `budget-usd` after one AC."""
        self.run_at(B, budget_usd=ONE_CALL_BUDGET)

    def test_REVIEW_INCREMENTAL_AC07_rerun_on_same_sha_is_not_reused(self) -> None:
        self.stopped_run()
        reviewer = ScriptedReviewer()
        result = self.run_at(B, reviewer, budget_usd=ONE_CALL_BUDGET)
        self.assertEqual(result.outputs["reused"], "false")
        self.assertGreater(result.llm.calls, 0)
        self.assertNotEqual(reviewer.asked, [])

    def test_REVIEW_INCREMENTAL_AC07_rerun_with_raised_budget_reviews_everything(self) -> None:
        self.stopped_run()
        reviewer = ScriptedReviewer()
        result = self.run_at(B, reviewer, budget_usd="1.00")
        self.assertEqual(result.outputs["reused"], "false")
        self.assertEqual(sorted(reviewer.asked), [CART_AC, SHOP_AC])
        state = self.pr_state()
        assert state is not None
        self.assertEqual(state.last_reviewed_sha, B)

    def test_REVIEW_INCREMENTAL_AC07_stop_after_complete_run_is_not_reused_later(self) -> None:
        # A complete run on A, a stopped run on B, then B again: B is reviewed.
        self.run_at(A)
        self.run_at(B, budget_usd=NO_CALL_BUDGET)
        reviewer = ScriptedReviewer()
        result = self.run_at(B, reviewer, budget_usd=NO_CALL_BUDGET)
        self.assertEqual(result.outputs["reused"], "false")
        # `budget-usd` changed since the run on A, so B is a full review (AC05);
        # the budget stops it after the first AC it asks about.
        self.assertEqual(len(reviewer.asked), 1)


# --- R2 review fixes: settings changes and verdicts ----------------------


class SettingsChangeDecideTest(unittest.TestCase):
    def setUp(self) -> None:
        self.git = HistoryGit(project(), PARENTS)

    def test_REVIEW_INCREMENTAL_AC05_settings_change_with_new_commits_is_full(self) -> None:
        # A..B changes a file and a setting in the same push: nothing made
        # under the old settings is carried.
        prev = earlier_state([shop_finding()], {CART_AC: "partly"})
        got = decide(prev, "n" * 64, BASE, B, self.git, unit_map(), settings="s" * 64)
        self.assertEqual(got.plan, "full")
        self.assertEqual(got.carried, ())
        self.assertEqual(got.verdicts, {})

    def test_REVIEW_INCREMENTAL_AC05_same_settings_stays_incremental(self) -> None:
        prev = earlier_state([shop_finding()], {CART_AC: "partly"})
        settings = "s" * 64
        prev = dataclasses.replace(prev, settings_key=settings)
        got = decide(prev, "n" * 64, BASE, B, self.git, unit_map(), settings=settings)
        self.assertEqual(got.plan, "incremental")

    def test_REVIEW_INCREMENTAL_AC05_budget_written_differently_keeps_settings(self) -> None:
        inputs = parse_inputs(input_env(), "specs/features")
        same = replace(inputs, budget_usd=Decimal("1"))
        self.assertNotEqual(str(inputs.budget_usd), str(same.budget_usd))
        self.assertEqual(incremental.settings_key(inputs), incremental.settings_key(same))
        other = replace(inputs, budget_usd=Decimal("1.5"))
        self.assertNotEqual(incremental.settings_key(inputs), incremental.settings_key(other))


class SettingsChangeRunTest(IncrementalRunCase):
    def test_REVIEW_INCREMENTAL_AC05_new_commit_and_setting_reviews_everything(self) -> None:
        self.run_at(A, ScriptedReviewer({CART_AC: [[cart_finding()]]}))
        reviewer = ScriptedReviewer()
        result = self.run_at(B, reviewer, min_severity="minor")
        # A..B touches only SHOP, but `min-severity` changed: CART is asked again
        # and its old finding is not carried.
        self.assertEqual(sorted(reviewer.asked), [CART_AC, SHOP_AC])
        self.assertNotIn(sid(cart_finding()), result.summary)

    def test_REVIEW_INCREMENTAL_AC05_reproduce_change_is_full(self) -> None:
        self.run_at(A, ScriptedReviewer({CART_AC: [[cart_finding()]]}))
        reviewer = ScriptedReviewer()
        self.run_at(B, reviewer, reproduce="2")
        self.assertEqual(sorted(set(reviewer.asked)), [CART_AC, SHOP_AC])
        state = self.pr_state()
        assert state is not None
        self.assertTrue(all(item["passes"] == "2" for item in state.findings))


class VerdictsRecordedTest(IncrementalRunCase):
    def test_REVIEW_INCREMENTAL_AC02_new_verdicts_reach_table_and_store(self) -> None:
        result = self.run_at(A, ImplementationReviewer(self.maps))
        state = self.pr_state()
        assert state is not None
        self.assertEqual(state.verdicts, {SHOP_AC: "implemented", CART_AC: "implemented"})
        self.assertIn(f"| {SHOP_AC} | code | yes | implemented |", result.summary)

    def test_REVIEW_INCREMENTAL_AC02_carried_and_new_verdicts_are_merged(self) -> None:
        reviewer = ImplementationReviewer(self.maps)
        self.run_at(A, reviewer)
        self.run_at(B, reviewer)
        state = self.pr_state()
        assert state is not None
        self.assertEqual(set(state.verdicts), {SHOP_AC, CART_AC})


if __name__ == "__main__":
    unittest.main()
