---
id: REVIEW-HARDEN
title: Review Action with a safe install, retries and cheaper prompts
status: active
owner: akmamun
app: action
code: [review/action.yml, review/src/specone_review/github.py, review/src/specone_review/run.py, review/src/specone_review/publish.py, review/src/specone_review/prompts.py, review/src/specone_review/llm.py, review/src/specone_review/budget.py, review/src/specone_review/store.py, review/src/specone_review/workspace.py, review/src/specone_review/gitcmd.py, review/README.md, review/ARCHITECTURE.md, review/src/specone_review/errors.py, review/src/specone_review/summary.py]
tests: [review/tests/test_review_harden.py]
depends_on: [FORK-SECURITY, ACTION-IO, FINDINGS-STORE, REVIEW-INCREMENTAL, COST-NOISE, PARTIAL-RUNS, REVIEW-PUBLISH]
last_reviewed: 2026-12-24
---

# Review Action with a safe install, retries and cheaper prompts

## Purpose

The v0.30.0 audit of the review Action found these problems:

- **Install step:** it runs `python -m pip` from the pull request's
  checkout, so a `pip.py` in the pull request runs code (against
  FORK-SECURITY-AC05).
- **GitHub errors:** one GitHub server error or dropped connection while
  publishing ends the run after the LLM was paid, with no summary or
  outputs. A GraphQL refusal for a missing permission crashes the run
  instead of taking the read-only path.
- **Cost:** the diff hunks, the same for every AC of a spec, are billed in
  full on every call because they sit outside the cached prompt prefix.
- **OpenAI budget:** with `llm-provider: openai`, the input budget counts
  bytes as tokens and trips three to four times too early.
- **Findings store:** it keeps every pull request's state forever, and the
  file is read and rewritten on each run.
- **Memory:** every blob of the head and base trees is held in memory.

D0056 item 5 decides the cost and store items; the rest are bugs.

## Users and scenarios

- A maintainer runs the Action on a pull request from a fork, and nothing
  from the pull request runs during install.
- A review keeps going through a short GitHub outage, and never posts the
  same review twice.
- A team pays less per review for specs with many ACs.

## Requirements

- When the Action installs its packages, the system shall not import code
  from the pull request's checkout.
- When GitHub answers with a server error or the connection fails, the
  system shall retry before it gives up, and never post a review twice.
- When GraphQL refuses a call for a missing permission, the system shall
  act as for a REST 403.
- When the Action builds the prompts for one spec, the system shall put the
  diff in the cached prefix.
- When `llm-provider` is `openai`, the system shall estimate input tokens
  as bytes divided by 3.
- When the Action saves the findings store, the system shall keep the state
  of at most 100 pull requests.
- When the Action writes a tree, the system shall read blobs in batches of
  at most 64 MB.

## Glossary

- **Cached prefix**: `LlmRequest.prefix`, the start of an LLM request
  marked for prompt caching and billed at the cache-read price when it
  repeats.
- **Findings store**: the file on `state-ref` that records each finding's
  status and each pull request's last review (FINDINGS-STORE).
- **Pull request state**: the last reviewed commit, reuse key and carried
  findings of one pull request.
- **Read-only path**: the run writes only the job summary because the
  token cannot write (ACTION-IO-AC07).
- **Server error**: an HTTP status from 500 to 599.
- **Blob**: the content of one file in git.
- **`-P`**: the Python option that keeps the current folder off the import
  path.

## Acceptance criteria

### REVIEW-HARDEN-AC01: Install never imports from the checkout

- **Given** `review/action.yml`
- **When** a test reads its install step
- **Then** every `python` call in that step has `-P`
- **And** `python -P -m pip --version`, run in a folder that holds a
  `pip.py` exiting 3 and a `pip/` package, exits 0 and runs neither

### REVIEW-HARDEN-AC02: GitHub server and network errors are retried safely

- **Given** a GitHub call that fails with a server error, a connection
  error or a timeout of the 30-second call limit
- **When** the call runs
- **Then** GET, PUT and PATCH calls, GraphQL queries, resolving a review
  thread, and the git blob, tree and commit POSTs are retried up to 3
  times, waiting 2, 4 and 8 seconds (injectable in tests), and succeed
  when a retry succeeds; a 200 reply that is not JSON is not retried
- **And** creating a review and replying to a comment are retried only
  after the Action re-reads the pull request and finds no review or reply
  with this run's markers for the head commit; a SARIF upload is retried
  without that check, as a new upload for the same commit and category
  replaces the old analysis; given
  creating a review answers 502 after GitHub stored it, the pull request
  holds exactly one review of this run
- **And** the server-error retries and the rate-limit retries each count to
  3 per call, so a call is sent at most 7 times
- **And** when every retry fails during publishing, the Action makes no
  more GitHub writes, writes the job summary with all findings and a note
  naming the failed call and its status (or "no response"), sets all eight
  outputs (`review-url` empty when no review was posted), records no reuse
  key and does not move the last reviewed commit; the job fails with exit
  code 1, or passes when `fail-on: never`
- **And** a call that still fails before the LLM step ends the run like a
  rate limit that stays (PARTIAL-RUNS-AC02); a store save that still fails
  keeps the FINDINGS-STORE-AC07 path

### REVIEW-HARDEN-AC03: A GraphQL permission refusal takes the read-only path

- **Given** a token that may not read or resolve review threads
- **When** the GraphQL API answers 200 with an error of type `FORBIDDEN`,
  or a message holding "Resource not accessible"
- **Then** the run does not crash: the job summary carries the ACTION-IO-AC07
  read-only note, the outputs are set, no further GitHub write is made, and
  the job does not fail for that reason; this holds when reading review
  threads at the start, in trusted and untrusted runs, and when resolving a
  thread after the review was posted (`review-url` stays set)
- **And** a reply that also holds a `RATE_LIMITED` error is treated as a
  rate limit, and any other GraphQL error is raised as today

### REVIEW-HARDEN-AC04: The diff sits in the cached prompt prefix

- **Given** a spec with three changed ACs and one diff
- **When** the Action builds the LLM requests for them
- **Then** each request's cached prefix holds the instructions, the spec
  without its AC sections and every hunk with its ID `H1`..`Hn`, and it is
  byte-identical across the three requests, both passes and the spec's
  correctness request; the user text holds that AC's text, its linked test
  files and the stack summary
- **And** `PROMPT_VERSION` changes, so no earlier result is reused under
  the new prompt
- **And** with the recorded replies of the existing review fixture, the
  findings are unchanged
- **And** a spec whose run makes one LLM call sends no cache marker; with
  `llm-provider: openai` the same text comes first in the user message;
  when the provider reports no cache read or write, the run finishes and
  `cost-usd` comes from the reported counts

### REVIEW-HARDEN-AC05: The OpenAI input count is an estimate in tokens

- **Given** `llm-provider: openai`
- **When** the Action counts input tokens for the budget and for
  `max-input-tokens`
- **Then** it counts ceil(UTF-8 bytes of system, prefix and user text / 3);
  for example 3,001 bytes count as 1,001 tokens and an empty request as 0
- **And** the `max-input-tokens` and `budget-usd` rows of the inputs table
  in `review/README.md` say that with `llm-provider: openai` input tokens
  are estimated as bytes divided by 3, so a run may pass either limit by at
  most one call

### REVIEW-HARDEN-AC06: The store keeps at most 100 pull requests

- **Given** a findings store with state for 105 pull requests
- **When** a run saves the store for pull request N
- **Then** the saved store keeps N's state and the states of the 99
  highest-numbered other pull requests, and every finding entry (open,
  fixed, accepted, waived)
- **And** when the ref moved and the save merges and retries
  (FINDINGS-STORE-AC07), the store finally written also meets the limit
- **And** a store with 100 or fewer pull request states is saved with all
  of them; a partial run, which keeps N's old state, prunes by the same
  rule; a pruned pull request that runs again is reviewed in full
  (REVIEW-INCREMENTAL-AC01), and its accepted and waived findings stay
  settled

### REVIEW-HARDEN-AC07: Blobs are read in batches, and a missing one is an error

- **Given** a head tree whose regular files total more than 64 MB
- **When** the Action writes the head and base trees
- **Then** no single `git cat-file --batch` call is asked for blobs whose
  sizes sum to more than 64 MB, except a call for one blob that is larger
  alone, and the written files equal the blobs; an empty tree makes no call
- **And** when a reply is not `<sha> blob <size>` (for example
  `<sha> missing`), the run ends with the Action's review error naming the
  file path or the object, not an `IndexError`

### REVIEW-HARDEN-AC08: No secret goes to the model provider

- **Given** a pull request whose changed files include a file the CLI's secret denylist matches (`specone.secrets.DENYLIST` with its path and folder rules, such as `.env` or `*.pem`, plus the adding `[secrets] files` entries of the base and head config, SECRET-LIST-AC07), or whose changed lines or test files hold a secret value
- **When** the Action builds a request to the model provider
- **Then** no hunk or test file of a secret-named file is in it, and every secret value in the text it sends is replaced by `***` with the CLI's masking rules (`mask_secret_values`)
- **And** the Action's denylist and masking rules equal the CLI's, and review/README.md says what a request holds: one AC's text, its spec's changed hunks, the linked test files and the stack summary

## Constraints and non-goals

- Changes, by D0056 item 5: COST-NOISE-AC05 (the stable prefix is the
  instructions, the spec text and the spec's changed hunks) and
  COST-NOISE-AC04 for `llm-provider: openai` only (the budget there is an
  estimate). Each gets a History line.
- No new dependency; the Action stays stdlib only (review decision 0006).
  The OpenAI estimate is not a tokenizer.
- Rate-limit handling and LLM call retries are unchanged (PARTIAL-RUNS-AC01).
- Finding entries are never pruned (FINDINGS-STORE-AC05 needs them). The
  store schema stays `specone-review.store/1`.
- No new input or output.

## Spec review

- 2026-12-20: Written from the v0.30.0 audit of the review Action (owner
  choices D0056 item 5).
- 2026-12-20: Spec review: 19 findings applied (no blind re-post after a
  server error, the exhaustion path as PARTIAL-RUNS, count-based store
  limit with merge, the OpenAI estimate and the cached-prefix changes named
  against COST-NOISE, single-call specs, one install rule, GraphQL read-only
  path, batch rule, glossary). Owner's standard answers taken for the seven
  questions (D0056).

## History

- 2026-12-20: Draft.
- 2026-12-21: Done (full lane); change note changes/2026-12-21-review-harden.md.
- 2026-12-21: End review: AC02 also narrows FINDINGS-STORE-AC06 (a server error on the state ref read ends the run) and AC06 changes REVIEW-INCREMENTAL-AC02/AC04 (pruned pull requests are reviewed in full); each got a History line. AC text unchanged.
- 2026-12-21: Review F1 fixed: the one-call cache rule now reads `checks.AcReviewer.calls()`, so the rule lives in one place (refactor, no behavior change; v0.30.0 follow-ups item 6). AC text unchanged.
- 2026-12-22: fix: AC08 added: the Action filtered no secret files or values before calling the model provider (privacy check).
- 2026-12-22: REVIEW-HARDEN-AC02 amended: verify spec sync: the AC now names behavior the code already has (owner, v0.31)
- 2026-12-22: Done (full lane); change note changes/2026-12-22-review-harden.md.
- 2026-12-23: SECRET-LIST (draft) extends the secret list (token files, `.ssh/`, `.aws/` and `secrets/` folders, path rules), allows `.env.example`, `.env.sample` and `.env.template`, and adds `[secrets] files` in `.specone/config.toml`; the AC text here changes only through `specone amend` and the owner's approval once SECRET-LIST is approved.
- 2026-12-23: REVIEW-HARDEN-AC08 amended: SECRET-LIST (owner scope 2026-12-23): AC08 covers path and folder rules and [secrets] files adding entries from base and head
- 2026-12-24: Done (full lane); change note changes/2026-12-24-review-harden.md.
