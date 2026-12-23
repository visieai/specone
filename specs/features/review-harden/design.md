# Design: Review Action with a safe install, retries and cheaper prompts (REVIEW-HARDEN)

## Host plan

None.

## Approach

- AC01: `python -P -m pip` on the three install lines (`review/action.yml:118-120`).
- AC02: `HttpGitHub._api_request` gets a second counter for 5xx / no response (2, 4, 8 s through the injected `sleep`); on by default for GET, PUT, PATCH, opt-in for the GraphQL POST and the git blob, tree, commit POSTs. `GitHubError` gains `no_response` and `is_server_error`. `create_review`, `reply`, `upload_sarif` are retried by the caller after a re-read (the SARIF upload follows the review, so its re-read only confirms the pull request is still readable; it is retried up to 3 times). Exhaustion is a `Partial("github_error")` on the existing `stop` path, so no write, no save, fail closed; this adds one line to `errors.py` and one entry to `summary.py` (outside the spec's `code:` list; `map --fill` adds them at done).
- AC03: `_graphql` raises a FORBIDDEN / "Resource not accessible" reply as status 403 (not when `RATE_LIMITED` is present); `_load` turns a forbidden GraphQL thread read into the read-only path in trusted runs too. A REST 403 keeps today's behavior (the AC covers GraphQL only).
- AC04: one fixed `system`; `prefix` = both instruction blocks, spec without ACs, hunks `H1..Hn`; `user` = task, AC text, tests, stack. `LlmRequest.cache` (default True) drops the Anthropic marker for a one-call spec.
- AC05: `ceil(bytes / 3)`. AC06: `prune` in `StoreRepo.save` before each write. AC07: sizes from `cat-file --batch-check`, then `--batch` per group (task 1.7 runs one case on real git).
- Rejected: retry inside `HttpGitHub` for every POST (double review); a tokenizer (new dependency); pruning in `run.py` (misses the merge retry); `ls-tree -l` in `Git.tree` (changes its signature and `FakeGit`); the cache flag in `checks.AcReviewer` (it does not know `reproduce`); a note-only exhaustion path (second mechanism beside `Partial`).

## Files to change

| File | Change | ACs |
|---|---|---|
| review/tests/test_review_harden.py | New: all tests | REVIEW-HARDEN-AC01, REVIEW-HARDEN-AC02, REVIEW-HARDEN-AC03, REVIEW-HARDEN-AC04, REVIEW-HARDEN-AC05, REVIEW-HARDEN-AC06, REVIEW-HARDEN-AC07 |
| review/tests/test_action_io.py | install strings | REVIEW-HARDEN-AC01 |
| review/tests/test_cost_noise.py | prompt layout and OpenAI count asserts | REVIEW-HARDEN-AC04, REVIEW-HARDEN-AC05 |
| review/tests/test_clients.py | added in build: server errors are now retried (scripts need 4 errors), blob sizes come from `--batch-check` first | REVIEW-HARDEN-AC02, REVIEW-HARDEN-AC07 |
| review/tests/test_partial_runs.py | added in build: the "not retried" example 500 becomes 422 | REVIEW-HARDEN-AC02 |
| review/tests/test_findings_store.py | added in build: the unreadable ref is a 403, since a 5xx that stays now ends the run | REVIEW-HARDEN-AC02 |
| review/tests/test_review_checks.py | added in build: correctness requests are told apart by `user`, instructions and hunks are read from `prefix` | REVIEW-HARDEN-AC04 |
| review/tests/test_review_map.py | added in build: an AC request is told apart by `user` | REVIEW-HARDEN-AC04 |
| review/ARCHITECTURE.md | added in build: `LlmRequest` layout and the OpenAI count comment were stale | REVIEW-HARDEN-AC04, REVIEW-HARDEN-AC05 |
| review/tests/support/eval_llm.py | added in build: the oracle reads hunks from `prefix` and the task from `user` | REVIEW-HARDEN-AC04 |
| review/action.yml | `-P` on each `python` call | REVIEW-HARDEN-AC01 |
| review/src/specone_review/github.py | server-error retries; `is_server_error`; GraphQL 403 | REVIEW-HARDEN-AC02, REVIEW-HARDEN-AC03 |
| review/src/specone_review/errors.py | `StopReason` gains `github_error` | REVIEW-HARDEN-AC02 |
| review/src/specone_review/summary.py | `_PARTIAL_WHY["github_error"]` | REVIEW-HARDEN-AC02 |
| review/src/specone_review/publish.py | re-read, then retry for review and reply | REVIEW-HARDEN-AC02 |
| review/src/specone_review/run.py | stop paths, SARIF retry, read-only load, cache flag, `pr` to save | REVIEW-HARDEN-AC02, REVIEW-HARDEN-AC03, REVIEW-HARDEN-AC04, REVIEW-HARDEN-AC06 |
| review/src/specone_review/llm.py | `LlmRequest.cache`; OpenAI count | REVIEW-HARDEN-AC04, REVIEW-HARDEN-AC05 |
| review/src/specone_review/prompts.py | prefix layout; `PROMPT_VERSION` /4 | REVIEW-HARDEN-AC04 |
| review/src/specone_review/store.py | `MAX_PR_STATES`, `prune`, `save(pr=)` | REVIEW-HARDEN-AC06 |
| review/src/specone_review/gitcmd.py | batched `blobs`, strict headers | REVIEW-HARDEN-AC07 |
| review/README.md | `budget-usd`, `max-input-tokens` rows | REVIEW-HARDEN-AC05 |
| specs/features/cost-noise/spec.md | History line (D0056 item 5) | REVIEW-HARDEN-AC04, REVIEW-HARDEN-AC05 |
| review/src/specone_review/secrets.py | new: denylist and masking equal to the CLI's | REVIEW-HARDEN-AC08 |
| review/src/specone_review/run.py | amended AC08: adding `[secrets] files` entries of the base and head config (built by SECRET-LIST) | REVIEW-HARDEN-AC08 |
| review/src/specone_review/mapping.py | drop secret-named files | REVIEW-HARDEN-AC08 |
| review/src/specone_review/prompts.py | mask secret values in what is sent | REVIEW-HARDEN-AC08 |
| review/tests/test_review_secrets.py | new | REVIEW-HARDEN-AC08 |
| review/README.md | what a request holds | REVIEW-HARDEN-AC08 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python `-P` option | python >=3.11; setup-python `3.11` | https://docs.python.org/3.11/using/cmdline.html |
| `urllib.request`, `urllib.error`, `http.client` | stdlib, python >=3.11 | code in review/src/specone_review/github.py:263 |
| GitHub REST API | `2022-11-28` | code in review/src/specone_review/github.py:289 |
| Anthropic Messages `cache_control` | `anthropic-version: 2026-10-21` | code in review/src/specone_review/llm.py:155 |
| OpenAI-compatible Chat Completions | no version header | code in review/src/specone_review/llm.py:266 |
| `git cat-file --batch`, `--batch-check` | runner git | code in review/src/specone_review/gitcmd.py:109; task 1.7 runs real git |

## New dependencies

None.

## Tasks

### Phase 1: failing tests (review/tests/test_review_harden.py)

- [x] 1.1 Write failing tests for AC01: install step text, and `python -P -m pip --version` in a folder with `pip.py` and `pip/` (covers: REVIEW-HARDEN-AC01; reuse: `run_blocks` (review/tests/support/workflow_text.py:24))
- [x] 1.2 Write failing tests for AC02: HTTP retries, 7-send cap, not-JSON not retried, one review after a 502, exhaustion summary, outputs and exit code, pre-LLM stop, store save path (covers: REVIEW-HARDEN-AC02; reuse: `HttpCase` (review/tests/test_clients.py:95), `FakeGitHub.failures` (review/src/specone_review/github_fake.py:57))
- [x] 1.3 Write failing tests for AC03: FORBIDDEN on thread read (trusted, untrusted) and on resolve, `RATE_LIMITED` mix, other errors raised (covers: REVIEW-HARDEN-AC03; reuse: `HttpCase` (review/tests/test_clients.py:95))
- [x] 1.4 Write failing tests for AC04: identical prefix over three ACs, both passes and correctness; version change; unchanged findings; one-call spec without marker; OpenAI order; no cache counts (covers: REVIEW-HARDEN-AC04; reuse: `StubLlm` (review/tests/support/stub_llm.py:17))
- [x] 1.5 Write failing tests for AC05: 3,001 bytes give 1,001, empty gives 0, README rows (covers: REVIEW-HARDEN-AC05; reuse: `table_rows` (review/tests/test_cost_noise.py:161))
- [x] 1.6 Write failing tests for AC06: 105 states, merge retry, 100 or fewer, partial run, pruned pull request runs again (covers: REVIEW-HARDEN-AC06; reuse: `FakeGitHub` (review/src/specone_review/github_fake.py:17))
- [x] 1.7 Write failing tests for AC07: batch sums, one oversize blob, empty tree, `<sha> missing`; one case on real git (covers: REVIEW-HARDEN-AC07; reuse: `Git(bytes_runner=)` (review/src/specone_review/gitcmd.py:32))

### Phase 2: code

- [x] 2.1 `-P` on the three pip lines; update the install strings in review/tests/test_action_io.py (covers: REVIEW-HARDEN-AC01; reuse: install step (review/action.yml:118))
- [x] 2.2 Server-error retries in `_api_request` and `download_artifact`; `GitHubError.no_response`, `is_server_error` (covers: REVIEW-HARDEN-AC02; reuse: rate-limit loop and `sleep` (review/src/specone_review/github.py:261))
- [x] 2.3 `_graphql`: refusal raised as status 403 unless `RATE_LIMITED` (covers: REVIEW-HARDEN-AC03; reuse: `_REFUSED_LOWER` (review/src/specone_review/github.py:47))
- [x] 2.4 Stop reason `github_error` and its summary text (covers: REVIEW-HARDEN-AC02; reuse: `StopReason` (review/src/specone_review/errors.py:7), `_PARTIAL_WHY` (review/src/specone_review/summary.py:32))
- [x] 2.5 `publish.send`: on `is_server_error`, wait, re-read, resend only when this run's review or reply is absent; after 3 tries return `stop` (covers: REVIEW-HARDEN-AC02; reuse: `read_posted` (review/src/specone_review/publish.py:207))
- [x] 2.6 `run.py`: `github_error` partial beside the rate limit; SARIF upload through the 2.5 helper; `FAIL_CLOSED` gains it (covers: REVIEW-HARDEN-AC02; reuse: `_rate_limited` (review/src/specone_review/run.py:1125))
- [x] 2.7 `_load`: a forbidden GraphQL read gives `READ_ONLY_NOTE` once and no publish or save, trusted or not (covers: REVIEW-HARDEN-AC03; reuse: `_Loaded` (review/src/specone_review/run.py:724))
- [x] 2.8 `LlmRequest.cache`; Anthropic body omits `cache_control` when False (covers: REVIEW-HARDEN-AC04; reuse: `AnthropicClient.body` (review/src/specone_review/llm.py:196))
- [x] 2.9 `prompts.py`: one `system`, instructions and hunks in `spec_prefix`, task named in `user`, `PROMPT_VERSION` /4; update layout asserts in review/tests/test_cost_noise.py (covers: REVIEW-HARDEN-AC04; reuse: `spec_prefix` (review/src/specone_review/prompts.py:37))
- [x] 2.10 `_checks_reviewer`: `cache=False` for a spec with one call (covers: REVIEW-HARDEN-AC04; reuse: `ask` lambda (review/src/specone_review/run.py:687))
- [x] 2.11 OpenAI `count_input_tokens` = ceil(bytes / 3) (covers: REVIEW-HARDEN-AC05; reuse: `count_input_tokens` (review/src/specone_review/llm.py:278))
- [x] 2.12 README rows for `budget-usd` and `max-input-tokens`; COST-NOISE History line (covers: REVIEW-HARDEN-AC04, REVIEW-HARDEN-AC05; reuse: inputs table (review/README.md:128))
- [x] 2.13 `store.prune(store, keep)`; `save(pr=)` prunes before each `to_json` (covers: REVIEW-HARDEN-AC06; reuse: `StoreRepo.save` (review/src/specone_review/store.py:495))
- [x] 2.14 `Git.blobs`: sizes by `--batch-check`, groups of at most 64 MB, `ReviewError` for a bad header (covers: REVIEW-HARDEN-AC07; reuse: `Git.blobs` (review/src/specone_review/gitcmd.py:104))
- [x] 3.1 Failing tests: secret-named files never reach a request; secret values masked; rules equal the CLI's; README says what a request holds (covers: REVIEW-HARDEN-AC08; new pattern: a test that compares two packages' rule tables)
- [x] 3.2 `secrets.py` in the Action, used where hunks and test files enter a request (covers: REVIEW-HARDEN-AC08; reuse: `spec_prefix` (review/src/specone_review/prompts.py:51))
- [ ] 4.1 Write failing tests for amended AC08: path and folder rules and the base and head `[secrets] files` adding entries keep files out of a request; the mirror equals the CLI's 27 patterns (covers: REVIEW-HARDEN-AC08; reuse: _load_cli_secrets (review/tests/test_review_secrets.py:115))
- [ ] 4.2 The mirror's rules and the entries from base and head come from SECRET-LIST task 2.4; this task only checks the green run (covers: REVIEW-HARDEN-AC08; new pattern: none, no own code change)
