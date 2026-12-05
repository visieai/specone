# Design: Incremental review and result reuse (REVIEW-INCREMENTAL)

## Host plan

None.

## Approach

A new pure module `incremental.py` decides, after `build_map` and the
deterministic checks and before any LLM call (`review/ARCHITECTURE.md`,
Flow step 7), one of three plans: **reuse**, **incremental** or **full**.
It reads the pull request's `PrState` from the findings store and returns
which ACs the LLM step re-checks and which earlier LLM findings are carried
over. After the run, `advance` writes the new `PrState` only for a complete
run. Deterministic checks (`ac-tested`, the `spec-drift` blocker) still run
on every touched AC on every run; only LLM work is skipped or narrowed.

- **State kept per pull request (all ACs):** `PrState` grows two fields
  with defaults, so R1 store files still load: `merge_base` (the merge base
  the last complete run used) and `findings` (the LLM findings and AC
  verdicts of that run, encoded by `incremental.encode` as string-only
  dicts without `Location.code`, so the store still holds no code). The
  carried findings are needed because the store entries have no severity
  or summary, and the gate and AC table must work on a reused run
  (ACTION-IO-AC05).
- **First review (AC01):** no `PrState` for the pull request, or one with
  an empty `merge_base` (rebuilt from markers only, see Risks): plan
  `full`; every touched AC is re-checked against `merge base..head`, which
  is what `build_map` already gets. `advance` records head as
  `last_reviewed_sha`.
- **Reuse (AC04, AC05):** `reuse_key(key_parts(...))` is the SHA-256 of
  canonical JSON (sorted keys) of: path to SHA-256 of the head bytes of
  every path in the pull request diff except `mapping.SKIP_GLOBS` (`""`
  when gone at head); each touched `spec.md` path to the SHA-256 of its
  head text; each touched AC ID to its head AC hash; `specone_review.__version__`;
  `llm-provider`, `llm-base-url`, `llm-model`; `prompts.PROMPT_VERSION`
  (COST-NOISE); and the eight inputs of AC05 as text. Head SHA, merge base
  and other inputs (`fail-on`, `sarif`, `mode`, ...) are not in it, so a
  change to any other file keeps the key. Same non-empty key as
  `PrState.reuse_key`: plan `reuse`, the LLM client is never called, the
  carried findings go through `next_statuses`, `split_settled`, noise and
  the gate as usual, outputs say `reused=true` and `cost-usd` 0, and
  nothing new is posted (REVIEW-PUBLISH-AC04 updates the summary in place).
- **Incremental (AC02):** `last_reviewed_sha` fetched and an ancestor of
  head (`Git.is_ancestor`), and `merge_base` unchanged. `changed =` old and
  new paths of `parse_diff(git.diff(last, head))`. `choose(review_map,
  changed)` returns the touched AC IDs whose spec has a hunk path or
  `spec.md` in `changed`, plus ACs whose `tested_at_head` test files are in
  `changed`. Chosen ACs go to the LLM step with their full hunks from the
  existing map (merge base to head), so "implemented in commit 1, tested in
  commit 2" sees the implementation. Carried: earlier LLM findings whose
  `ac_id` is touched and not chosen; findings without an AC ID (for example
  `correctness`) are carried when their path is not in `changed`.
- **Full after force-push or new base (AC03):** fetch of the last SHA
  fails, it is not an ancestor, or `merge_base` differs: plan `full`, no
  carried findings. Settled statuses need nothing new: the store entries
  are untouched and `split_settled` still hides accepted and waived
  fingerprints.
- **No advance on failure (AC06, AC07):** `advance(store, pr, done)` takes
  `done: Done | None`; `run.py` passes None when the LLM step or publish
  ended with a `StopReason` (budget, input tokens, LLM error, GitHub rate
  limit, size cap). Then `store.prs` stays as loaded: previous SHA, previous
  key, previous carried findings. Status entries are still saved. An
  exception saves nothing. `advance` is called after publish, right before
  `StoreRepo.save`, so a rate-limit stop during publish counts too. The
  summary marker (written by REVIEW-PUBLISH in R3) takes its SHA and key
  only from the `Done` of a complete run, so a partial run writes neither.
  A re-run after a budget stop therefore compares against the older key,
  is not reused and reviews again; duplicate posts are stopped by
  REVIEW-PUBLISH-AC04.
- `next_statuses` stops setting `PrState` (today it sets
  `last_reviewed_sha` on every run); it passes `prs` through unchanged.

Rejected: building a second `ReviewMap` for `last..head` (a third tree and
more specone calls, same answer from path intersection); storing whole
findings in store entries (entries are global across pull requests, the
carry-over is per pull request); matching commits by patch after a
force-push (spec non-goal).

## Interfaces (`incremental.py`)

```python
Plan = Literal["reuse", "incremental", "full"]

@dataclass(frozen=True)
class Decision:
    plan: Plan
    recheck: frozenset[str]              # AC IDs for the LLM step (empty on reuse)
    carried: tuple[Finding, ...]         # earlier LLM findings kept as they are
    verdicts: dict[str, str]             # carried AC verdicts for the AC table

@dataclass(frozen=True)
class Done:                              # a complete run, the only thing that advances
    head_sha: str; merge_base: str; key: str
    findings: tuple[Finding, ...]; verdicts: dict[str, str]

def key_parts(inputs: Inputs, review_map: ReviewMap, diff: Sequence[FileDiff],
              head: Path) -> dict[str, Any]
def reuse_key(parts: Mapping[str, Any]) -> str            # sha256 hex of canonical JSON
def choose(review_map: ReviewMap, changed: frozenset[str]) -> frozenset[str]
def decide(prev: PrState | None, key: str, merge_base: str, head_sha: str,
           git: Git, review_map: ReviewMap) -> Decision
def advance(store: Store, pr_number: int, done: Done | None) -> Store
def encode(f: Finding) -> dict[str, str]                  # no Location.code
def decode(d: Mapping[str, str]) -> Finding
```

`Git.is_ancestor(a, b)`: `git merge-base --is-ancestor a b`, exit 0 true,
1 false, other `ReviewError`. `Git.fetch(last)` raising `ReviewError`
means the commit is gone.

## Test plan

`review/tests/test_review_incremental.py`, with `FakeGit` (commits as dicts),
the fake specone runner, `StubLlm` (records calls) and `FakeGitHub` holding
a store on the state ref. Fixture AC IDs come from `review/tests/support/ac.py`.

| AC | Test |
|---|---|
| REVIEW-INCREMENTAL-AC01 | No `PrState`: every touched AC gets an LLM request; saved `PrState` has head SHA, merge base and key |
| REVIEW-INCREMENTAL-AC02 | A ancestor of B, `A..B` only adds a test for one AC: one AC re-checked, its request holds the commit-1 implementation hunk; stub says `implemented`, so no `ac-implemented`; the other AC's open LLM finding is carried with no request; `choose` unit cases (code, spec, trace-linked test, no-AC finding by path) |
| REVIEW-INCREMENTAL-AC03 | Last SHA not an ancestor, last SHA not fetchable, merge base moved: each gives `full`; a waived fingerprint found again is counted settled, not open |
| REVIEW-INCREMENTAL-AC04 | Same key: `StubLlm` records 0 calls, `FakeGitHub.writes` has no review or comment, outputs `reused=true`, `cost-usd` numerically 0; gate fails on a carried blocker with `fail-on: blocker` |
| REVIEW-INCREMENTAL-AC05 | Table test: each listed part changed gives a new key; a file outside the pull request diff, a skip-glob file, `fail-on` and `sarif` keep it |
| REVIEW-INCREMENTAL-AC06 | Budget stop, LLM error and size cap after an earlier complete run: saved `PrState` equals the loaded one; on a first run no `PrState`; `Done` is None so no marker state; status entries still saved |
| REVIEW-INCREMENTAL-AC07 | Run on S stops on budget; second run on S: plan not `reuse`, LLM called again; the no-duplicate-post part is asserted once REVIEW-PUBLISH lands (R3) |

## Files to change

| File | Change | ACs |
|---|---|---|
| `review/ARCHITECTURE.md` | `PrState` fields, `incremental.py` interfaces, Flow step 7/8 order | REVIEW-INCREMENTAL-AC01, REVIEW-INCREMENTAL-AC06 |
| `review/src/specone_review/incremental.py` | New: `key_parts`, `reuse_key`, `choose`, `decide`, `advance`, `encode`, `decode` | REVIEW-INCREMENTAL-AC01, REVIEW-INCREMENTAL-AC02, REVIEW-INCREMENTAL-AC03, REVIEW-INCREMENTAL-AC04, REVIEW-INCREMENTAL-AC05, REVIEW-INCREMENTAL-AC06 |
| `review/src/specone_review/store.py` | `PrState.merge_base`, `PrState.findings` (defaults); load check accepts string-only dicts; `next_statuses` no longer sets `prs` | REVIEW-INCREMENTAL-AC01, REVIEW-INCREMENTAL-AC06 |
| `review/src/specone_review/gitcmd.py` | `Git.is_ancestor` | REVIEW-INCREMENTAL-AC02, REVIEW-INCREMENTAL-AC03 |
| `review/src/specone_review/run.py` | Call `decide` before the LLM step, pass `recheck`, merge carried findings, `advance` before save, `reused` and cost outputs | REVIEW-INCREMENTAL-AC01, REVIEW-INCREMENTAL-AC02, REVIEW-INCREMENTAL-AC03, REVIEW-INCREMENTAL-AC04, REVIEW-INCREMENTAL-AC06, REVIEW-INCREMENTAL-AC07 |
| `review/src/specone_review/summary.py` | Note "reused result of <short SHA>" | REVIEW-INCREMENTAL-AC04 |
| `review/tests/test_review_incremental.py` | Tests above | REVIEW-INCREMENTAL-AC01, REVIEW-INCREMENTAL-AC02, REVIEW-INCREMENTAL-AC03, REVIEW-INCREMENTAL-AC04, REVIEW-INCREMENTAL-AC05, REVIEW-INCREMENTAL-AC06, REVIEW-INCREMENTAL-AC07 |
| `review/tests/test_findings_store.py` | Drop the `last_reviewed_sha` assertion from the AC03 "recorded with run SHA" test (moved to AC01 here); round trip of the new fields | REVIEW-INCREMENTAL-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `hashlib.sha256`, `json` (`sort_keys`, `separators`) | Python 3.11+ stdlib | Python docs |
| `git merge-base --is-ancestor` (exit 0/1) | git 2.x on GitHub runners | git docs |
| `git fetch origin <sha>` of a dropped commit fails | git 2.x, GitHub allows fetch by reachable SHA | git docs; checked in the FakeGit test only |

## New dependencies

None.

## Tasks

- [x] 1.1 Update `review/ARCHITECTURE.md`: `PrState` fields, `incremental.py` interfaces, `advance` after publish (covers: REVIEW-INCREMENTAL-AC01, REVIEW-INCREMENTAL-AC06)
- [x] 1.2 Write failing tests: no earlier state gives a full review and records head SHA, merge base and key; `PrState` new fields round-trip and R1 store files still load (covers: REVIEW-INCREMENTAL-AC01)
- [x] 1.3 Implement `PrState` fields, `encode`/`decode`, `advance`, `decide` (full path); `next_statuses` passes `prs` through (covers: REVIEW-INCREMENTAL-AC01)
- [x] 1.4 Write failing tests: reuse key parts changed one by one, other files and inputs unchanged (covers: REVIEW-INCREMENTAL-AC05)
- [x] 1.5 Implement `key_parts` and `reuse_key` (covers: REVIEW-INCREMENTAL-AC05)
- [x] 1.6 Write failing tests: same key makes no LLM call, no GitHub review or comment, `reused=true`, cost 0, gate on carried findings (covers: REVIEW-INCREMENTAL-AC04)
- [x] 1.7 Implement the reuse plan in `decide` and `run.py`, summary note (covers: REVIEW-INCREMENTAL-AC04)
- [x] 1.8 Write failing tests: `A..B` chooses ACs, full hunks sent, carried findings kept with no call, commit-1/commit-2 example (covers: REVIEW-INCREMENTAL-AC02)
- [x] 1.9 Implement `Git.is_ancestor`, `choose`, the incremental plan and `recheck` into the LLM step (covers: REVIEW-INCREMENTAL-AC02)
- [x] 1.10 Write failing tests: force-push, unfetchable last SHA and moved merge base give a full review; waived stays settled (covers: REVIEW-INCREMENTAL-AC03)
- [x] 1.11 Implement the full-review fallbacks in `decide` (covers: REVIEW-INCREMENTAL-AC03)
- [x] 1.12 Write failing tests: budget, LLM error and size-cap stops leave `PrState` as loaded and give no `Done` (covers: REVIEW-INCREMENTAL-AC06)
- [x] 1.13 Implement `Done | None` from the run's `StopReason` and `advance` before save (covers: REVIEW-INCREMENTAL-AC06)
- [x] 1.14 Write failing tests: re-run on the same SHA after a budget stop is not reused and calls the LLM (covers: REVIEW-INCREMENTAL-AC07)
- [x] 1.15 Make the AC07 test pass (expected to need no new code after 1.13) (covers: REVIEW-INCREMENTAL-AC07)
- [x] 1.16 Run `make check` and `specone validate` (covers: REVIEW-INCREMENTAL-AC01, REVIEW-INCREMENTAL-AC02, REVIEW-INCREMENTAL-AC03, REVIEW-INCREMENTAL-AC04, REVIEW-INCREMENTAL-AC05, REVIEW-INCREMENTAL-AC06, REVIEW-INCREMENTAL-AC07)

## Risks

- **Marker-only state (question for the owner).** When the state ref is
  unusable, `rebuild_from_markers` gives SHA and key but no merge base and
  no carried findings, so the gate could not run on a reused result.
  Recommended: treat marker-only state as "no earlier result" (full
  review; REVIEW-PUBLISH-AC04 prevents duplicate posts). Strict reading of
  AC04 would instead need the findings in the summary comment (R3).
- **AC04 says `cost-usd` is `0`; R1 writes `0.00`.** Tests compare the
  number; flag if the owner wants the literal text `0`.
- **Store growth:** carried findings per pull request grow the store file
  (no code, but summary and evidence text). Closed pull requests are never
  pruned in v1.
- **Reverted files:** a file changed in `A` and reverted by `B` leaves the
  pull request diff, so its AC may leave the touched set; its carried
  findings are dropped from the snapshot and stay `open` in the store until
  the status rules fix them (FINDINGS-STORE-AC04).
- Relies on the LLM step of REVIEW-CHECKS, COST-NOISE and PARTIAL-RUNS
  taking an AC set and returning findings, verdicts and a `StopReason | None`,
  and on `prompts.PROMPT_VERSION`; names follow `review/ARCHITECTURE.md` and
  are adjusted to those designs if they differ.
- The R1 test that checks `last_reviewed_sha` after `next_statuses`
  changes (one assertion moves here); no AC text changes.
