# Design: LLM errors, GitHub rate limits and very large pull requests (PARTIAL-RUNS)

## Host plan

None.

## Approach

PARTIAL-RUNS is the first R2 spec built, so it lands the mechanisms and
the run-level outcome of a partial run; the LLM lenses (REVIEW-CHECKS),
the budget stop (COST-NOISE), the reuse key (REVIEW-INCREMENTAL), the
review (REVIEW-PUBLISH) and the analyze artifact (FORK-SECURITY) plug into
them later. Until REVIEW-PUBLISH, "posted as partial" means the job
summary; `summary.partial_notes` is the text the review body reuses in R3.

One shared type records why a run is partial (`limits.py`):

```python
@dataclass(frozen=True)
class Partial:
    reason: StopReason                   # errors.StopReason, already in R1
    acs: tuple[str, ...] = ()            # ACs not reviewed, sorted
    files: tuple[str, ...] = ()          # files skipped by the caps, sorted
    writes: tuple[str, ...] = ()         # GitHub writes that failed
```

`run.py` collects a `list[Partial]`; a non-empty list makes the run
partial: `summary.partial_notes(partials)` heads the summary, the run's
`PrState` is not advanced (`StatusContext.partial`), and the gate uses
`fail_closed` for `llm_error` and `github_rate_limit` only.

- **LLM errors (AC01):** `llm.py` gains `LlmError(status, retry_after)`,
  `LLM_TIMEOUT_S = 120.0` and `post_json(url, headers, body)`, the one
  HTTPS helper the provider clients will use: `urlopen(..., timeout=120)`;
  `HTTPError` becomes `LlmError(code, retry-after header as seconds)`,
  `URLError`/`TimeoutError` becomes `LlmError(None, None)`.
  `RetryingClient(inner, sleep=time.sleep)` wraps `complete` and
  `count_input_tokens`: a retryable error (`status` None, 429 or 5xx) is
  retried up to 3 times after `max(delay, retry_after)` with delays
  2, 4, 8; any other `LlmError` is raised at once. Then
  `noise.run_passes` (COST-NOISE) asks about each AC in the given order;
  on the first `LlmError` it stops and `run` records
  `Partial("llm_error", acs=<that AC and the rest>)`. No further LLM call
  is possible because the loop is the only caller. (R2 review: the
  separate `limits.review_acs` loop was removed as a duplicate.)
- **GitHub rate limits (AC02):** `HttpGitHub._api_request` retries a
  `rate_limited` error up to 3 times after `retry-after` seconds (60 when
  absent), sleep injected through `HttpGitHub(..., sleep=time.sleep)`.
  Writes stay sequential: no threads anywhere, and every write goes
  through `run.py` one call after another. `run._record` catches a
  `GitHubError` with `rate_limited` (read or write, after the retries),
  stops the GitHub phase there, so no later write is sent, and returns
  `Partial("github_rate_limit", writes=(<the failed call>,))`; the call is
  named by a new `GitHubError.call` attribute (`"POST /git/commits"`). The
  summary then lists every finding as open, since statuses could not all
  be read or saved.
- **Size caps (AC03):** `limits.cap(review_map, diff, first, *, max_files,
  max_diff_lines, max_bytes=None) -> Capped`. Counts are over the diff
  minus `mapping.SKIP_GLOBS` (REVIEW-MAP-AC04): files, and `+`/`-` lines.
  Within both caps: everything is kept, no `Partial`. Over a cap: touched
  ACs in fixed order (`first`, the AC IDs with a deterministic finding,
  sorted; then the rest, sorted); each AC brings its spec's hunks
  (`ReviewMap.hunks[spec_id]`, a file already counted counts once); ACs
  are kept while running totals stay within both caps (and `max_bytes`
  of hunk text, when given); the first AC that would go over and all
  after it are skipped. `Capped` holds the kept AC IDs, the kept hunks by
  spec, and `Partial("size_cap", acs=skipped, files=changed files not
  kept)`. Deterministic checks still run on every touched AC; only the
  LLM step and the artifact use the capped data. The gate is unchanged:
  size alone never fails the job.
- **Analyze artifact (AC03, third And):** `fork.artifact_diff` (it
  replaced `limits.trim_map`, removed as unused on 2026-12-02) keeps only the kept ACs and hunks; the artifact
  adds `"omitted": {"acs": [...], "files": [...]}`. `cap` is called with
  `max_bytes = ARTIFACT_HUNK_BYTES` (8 MB) in `mode: analyze`, leaving
  2 MB for the rest of the artifact under the 10 MB limit of
  FORK-PUBLISH-AC03. `fork.write_artifact` is R3, so its end-to-end test
  is task 1.9, written with FORK-SECURITY.
- **No reuse key, no advance (AC01, AC02, AC03):** `StatusContext` gains
  `partial: bool`; `next_statuses` keeps the earlier `PrState` (or none)
  when it is set, so neither `last_reviewed_sha` nor `reuse_key` moves
  (REVIEW-INCREMENTAL-AC06). REVIEW-INCREMENTAL and REVIEW-PUBLISH write
  their key and summary marker only when the partial list is empty.
- **Exit code (AC01, AC02):** `gate.exit_code(counted, fail_on, *,
  fail_closed=False)` returns 1 when `fail_closed` and `fail_on` is not
  None, else the R1 rule (decision 0006, item 7).

Rejected: a retry queue or retries across runs (spec constraint); a
thread-based timeout around `complete` (the socket timeout of `urlopen`
already bounds one call); a write-guard wrapper around `GitHubClient`
(stopping the one sequential write phase already sends no more writes);
dropping single files instead of whole ACs to fill the caps (the AC
orders by AC).

Risks and notes for the owner:

- **Non-retryable LLM errors** (400, 401, 404) are not retried but end the
  LLM step the same way, as `llm_error` (fail closed). The AC names only
  5xx, 429 and timeouts; recommended reading, please confirm.
- **`retry-after` has no upper bound** in AC01 or AC02; a provider asking
  for minutes makes the job wait that long. Kept as written (frozen ACs).
- **"While the totals stay within both caps"** is read as "stop at the
  first AC that does not fit", not "skip it and try smaller later ACs".
  This keeps the order fixed and the result easy to explain.
- **Primary rate limit:** `rate_limited` also covers `x-ratelimit-remaining:
  0`; that case gets the same 60 s waits, which rarely clear an hourly
  limit but end in the same partial path.
- **Wiring order:** the per-AC reviewer is REVIEW-CHECKS'
  `checks.AcReviewer`; AC01's tests drive `run_passes` and `run` with a
  `StubLlm` and a test reviewer. The 10 MB artifact test waits for
  `fork.py` (R3).
- **Over the caps only through unmapped files (R2 review):** when every
  touched AC and every mapped file is kept, `cap` returns no `Partial`
  (owner question in `docs/PROGRESS.md`).
- A run that is partial by size never records a reuse key, so a very large
  pull request is reviewed again on every push (spec constraint, no queue).

## Files to change

| File | Change | ACs |
|---|---|---|
| `review/src/specone_review/llm.py` | `LlmError`, `LLM_TIMEOUT_S`, `post_json`, `RetryingClient` | PARTIAL-RUNS-AC01 |
| `review/src/specone_review/limits.py` (new) | `Partial`, `review_acs`, `Capped`, `cap`, `ARTIFACT_HUNK_BYTES` (the artifact trim is `fork.artifact_diff`) | PARTIAL-RUNS-AC01, PARTIAL-RUNS-AC02, PARTIAL-RUNS-AC03 |
| `review/src/specone_review/github.py` | `GitHubError.call`; rate-limit retry with injected `sleep` | PARTIAL-RUNS-AC02 |
| `review/src/specone_review/github_fake.py` | `fail(method, status, rate_limited, times)` to script failures | PARTIAL-RUNS-AC02 |
| `review/src/specone_review/store.py` | `StatusContext.partial`; `next_statuses` keeps `PrState` | PARTIAL-RUNS-AC01, PARTIAL-RUNS-AC02, PARTIAL-RUNS-AC03 |
| `review/src/specone_review/gate.py` | `fail_closed` keyword | PARTIAL-RUNS-AC01, PARTIAL-RUNS-AC02 |
| `review/src/specone_review/summary.py` | `partial_notes(partials)`; `render(partials=...)` | PARTIAL-RUNS-AC01, PARTIAL-RUNS-AC02, PARTIAL-RUNS-AC03 |
| `review/src/specone_review/run.py` | Collect `Partial`s; `limits.cap` after the deterministic checks; LLM step through `review_acs`; rate-limit catch in `_record`; `fail_closed` | PARTIAL-RUNS-AC01, PARTIAL-RUNS-AC02, PARTIAL-RUNS-AC03 |
| `review/src/specone_review/cli.py` | Wrap the LLM client in `RetryingClient` | PARTIAL-RUNS-AC01 |
| `review/tests/test_partial_runs.py` (new) | Tests (StubLlm, FakeGitHub, patched `urlopen`, recorded sleeps) | PARTIAL-RUNS-AC01, PARTIAL-RUNS-AC02, PARTIAL-RUNS-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `urllib.request.urlopen(timeout=)`, `urllib.error.HTTPError.headers` | Python 3.11+ stdlib | Python docs |
| `retry-after` on 429/529/5xx | Anthropic and OpenAI API errors docs | provider docs; parsed as seconds, an unparsable value counts as absent |
| GitHub secondary rate limit: 403/429, `retry-after`, else wait at least 60 s | REST API 2022-11-28 | GitHub docs "Rate limits for the REST API"; research 1.4 |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests: a 5xx, a 429 and a timeout are retried 3 times with recorded sleeps 2, 4, 8; a longer `retry-after` wins; a 4th failure raises; a 400 is not retried; `post_json` uses a 120 s timeout and maps errors to `LlmError` (covers: PARTIAL-RUNS-AC01)
- [x] 1.2 Implement `LlmError`, `post_json` and `RetryingClient` in `llm.py`; wrap the client in `cli.py` (covers: PARTIAL-RUNS-AC01)
- [x] 1.3 Write failing tests: `review_acs` with a `StubLlm` that fails on the second AC makes no call after it and returns the first AC's findings and the ACs not reviewed; a `run` with that failure writes a summary naming those ACs as partial, keeps the store's `PrState`, and exits 1, or 0 with `fail-on: never` (covers: PARTIAL-RUNS-AC01)
- [x] 1.4 Implement `limits.Partial`, `review_acs`, `StatusContext.partial`, `gate` `fail_closed`, `summary.partial_notes` and the run wiring (covers: PARTIAL-RUNS-AC01)
- [x] 1.5 Write failing tests: `HttpGitHub` retries a secondary-rate-limit 403 and 429 up to 3 times, sleeping `retry-after` or 60; a store save that stays rate limited sends no later write (`FakeGitHub.writes`), the summary lists all findings and names the failed write, `PrState` is not advanced, exit 1, or 0 with `fail-on: never`; writes never overlap (a counting fake sees at most one in flight) (covers: PARTIAL-RUNS-AC02)
- [x] 1.6 Implement the retry in `github.py`, `GitHubError.call`, `FakeGitHub.fail` and the rate-limit catch in `run._record` (covers: PARTIAL-RUNS-AC02)
- [x] 1.7 Write failing tests: under both caps nothing is skipped; over `max-files` or `max-diff-lines` (skip-glob files not counted) ACs with a deterministic finding come first, then by AC ID, kept while within both caps; the summary names skipped ACs and files as partial; the exit code follows the gate only; `PrState` is not advanced; `trim_map` keeps only kept ACs and hunks and `max_bytes` bounds hunk text (covers: PARTIAL-RUNS-AC03)
- [x] 1.8 Implement `limits.cap`, `trim_map` (now `fork.artifact_diff`) and the cap step in `run.py` (covers: PARTIAL-RUNS-AC03)
- [x] 1.9 With FORK-SECURITY (R3): write the test that an analyze artifact of an over-cap pull request holds only the capped data, lists what it left out and is under 10 MB (covers: PARTIAL-RUNS-AC03)
- [x] 1.10 Run `make check` and `specone validate` (covers: PARTIAL-RUNS-AC01, PARTIAL-RUNS-AC02, PARTIAL-RUNS-AC03)
- [x] 1.11 Owner-accepted 2026-12-01 (PROGRESS owner question 10): failing tests, then `llm.MAX_RETRY_AFTER_S` and `github.MAX_RETRY_AFTER_S` (300 s) cap every `retry-after` wait (covers: PARTIAL-RUNS-AC01, PARTIAL-RUNS-AC02)
