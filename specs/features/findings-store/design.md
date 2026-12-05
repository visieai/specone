# Design: Stable finding fingerprints and the findings store (FINDINGS-STORE)

## Host plan

None.

## Approach

`fingerprint.py` computes the two formulas; `store.py` holds the store
model, status rules, merge and the read/write on the state ref;
`markers.py` writes and reads hidden markers. All of it is pure except
`StoreRepo`, which talks to `GitHubClient` (tests: `FakeGitHub`).

- **Fingerprints (AC01, AC02):** fields joined with `"\x00"` and hashed
  with SHA-256 (hex). Code finding: `lens, rule, path, normalize(code),
  ac_id or ""`, where `normalize` collapses every whitespace run to one
  space and strips. AC-level: `lens, rule, spec_path, ac_hash, ac_id`.
  Short form `<lens>/<first 6 hex>`. Line numbers are never hashed.
- **Store file (AC03):** `store.json` on `state-ref`, schema
  `specone-review.store/1`, sorted keys. Entry: `fingerprint, status, who,
  reason, sha, date` plus what the status rules need without holding code:
  `lens, origin, ac_id, path, code_hash` (`<non-blank lines>:<SHA-256 of
  the normalized code>`, so every entry field is a string). Per pull
  request: `last_reviewed_sha`, `reuse_key`.
- **Write (AC03, AC07):** `create_commit(parent=<ref sha>, store.json)`,
  then `set_ref(force=false)`: GitHub accepts only a fast-forward, so the
  update fails when the ref moved. On failure: re-load, `merge`, retry,
  up to 3 times; then keep statuses in markers only and add the summary
  note. `run.py` calls `save` only in trusted runs (`mode` is `both` on a
  same-repo pull request, or `publish`); `analyze` never does.
- **Status rules (AC04, AC05):** `next_statuses` gets the found findings,
  the head tree, the deterministic checks' results, thread states and
  `/specone waive <reason>` replies with each author's permission
  (`StatusContext`; threads from `GitHubClient.review_threads`, read by
  `read_threads`, which trusts a thread only when its first comment holds a
  marker from the action's account). New:
  `open`. Open to `fixed` only when no window of `code_lines` lines in
  `path` at head has `code_hash`, or (deterministic) the check no longer
  raises it. Resolved thread by a user with `write`/`maintain`/`admin`:
  `accepted`. Waive reply by such a user: `waived` with name, reason,
  date. Bot account and users without write access: ignored. Found again
  while `accepted`/`waived`: not posted, counted as settled; found again
  while `fixed`: `open`.
- **Merge (AC07):** per fingerprint keep the higher of `waived > accepted
  > fixed > open`; same status: newer `date`. Union of all fingerprints.
- **Markers (AC06):** `read_markers(comments, bot_id)` drops every comment
  whose `user.id` is not the action's account. With no readable ref,
  `rebuild_from_markers` makes a store from the trusted markers and their
  thread states, and the summary says the store was not used.

Rejected: a store in a branch file (pollutes history); line-based
fingerprints (specone D0034); storing code to detect `fixed` (the store must
never hold code, so a hash of it is kept).

Risks: the GitHub Git refs API with a ref outside `refs/heads` and
`refs/tags` (`refs/specone-review/state`) must be verified on a real repo
before task 1.8; the spec's scenario on moved code now says "other lines
of the same file", because AC01 hashes the file path (scenario text only;
owner sign-off pending). The action's account comes from GraphQL
`viewer { databaseId login }`, which answers for a personal token, a
GitHub App installation token and the job token; only when that call is
refused is the fixed ID of `github-actions[bot]` (41898282, to verify)
assumed. Every run reads the store (analyze and fork runs too, so settled
findings stay settled); only a trusted run writes it. The store file is
read through git objects (commit, tree, blob), which work past the 1 MB
limit of the contents API.

## Files to change

| File | Change | ACs |
|---|---|---|
| `review/src/specone_review/fingerprint.py` | `normalize`, `fingerprint`, `short` | FINDINGS-STORE-AC01, FINDINGS-STORE-AC02 |
| `review/src/specone_review/store.py` | `Entry`, `Store`, `next_statuses`, `merge`, `StoreRepo`, `rebuild_from_markers` | FINDINGS-STORE-AC03, FINDINGS-STORE-AC04, FINDINGS-STORE-AC05, FINDINGS-STORE-AC06, FINDINGS-STORE-AC07 |
| `review/src/specone_review/markers.py` | Marker format, `read_markers`, `escape` | FINDINGS-STORE-AC06 |
| `review/src/specone_review/github.py` | Git data, threads, permission methods of `GitHubClient` and `HttpGitHub` | FINDINGS-STORE-AC03, FINDINGS-STORE-AC04, FINDINGS-STORE-AC07 |
| `review/src/specone_review/github_fake.py` | Same methods in memory; ref moves and failures on demand | FINDINGS-STORE-AC03, FINDINGS-STORE-AC07 |
| `review/src/specone_review/run.py` | Load store at start, save in trusted runs only | FINDINGS-STORE-AC03 |
| `review/tests/test_findings_store.py` | Tests | FINDINGS-STORE-AC01, FINDINGS-STORE-AC02, FINDINGS-STORE-AC03, FINDINGS-STORE-AC04, FINDINGS-STORE-AC05, FINDINGS-STORE-AC06, FINDINGS-STORE-AC07 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `hashlib.sha256`, `json`, `re` | Python 3.11+ stdlib | Python docs |
| REST `git/blobs`, `git/trees`, `git/commits`, `git/ref`, `git/refs` (PATCH `force: false`) | GitHub REST API 2022-11-28 | GitHub docs; custom ref namespace to verify (Risks) |
| GraphQL `pullRequest.reviewThreads { isResolved resolvedBy comments }`, `resolveReviewThread` | GitHub GraphQL API | GitHub docs |
| REST `collaborators/{user}/permission` | GitHub REST API 2022-11-28 | GitHub docs |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests: same code on other lines gives the same fingerprint; each of lens, rule, path, code (beyond whitespace) and AC ID changes it (covers: FINDINGS-STORE-AC01)
- [x] 1.2 Implement `normalize`, code fingerprint, `short` (covers: FINDINGS-STORE-AC01)
- [x] 1.3 Write failing tests: AC-level fingerprint uses spec path and AC hash; a waived "no test" finding is settled while the AC hash is unchanged, in a second pull request too, and posted again when it changes (covers: FINDINGS-STORE-AC02)
- [x] 1.4 Implement AC-level fingerprint (covers: FINDINGS-STORE-AC02)
- [x] 1.5 Write failing tests: a trusted run with `FakeGitHub` writes `store.json` on `state-ref` with status, who, reason, SHA, date for each fingerprint and no code; an `analyze` run makes no ref write (covers: FINDINGS-STORE-AC03)
- [x] 1.6 Implement `Store` JSON, `StoreRepo.load`/`save`, trusted-run rule in `run.py` (covers: FINDINGS-STORE-AC03)
- [x] 1.7 Write failing tests: new is open; open stays open when an LLM pass misses it; fixed when the code hash is gone at head or the deterministic check passes; resolved thread and `/specone waive` by a writer change status; by a reader or the bot change nothing (covers: FINDINGS-STORE-AC04)
- [x] 1.8 Implement `next_statuses` and the thread/permission reads (covers: FINDINGS-STORE-AC04)
- [x] 1.9 Write failing tests: accepted and waived are not posted and counted as settled, in another pull request too; a fixed one found again is reopened (covers: FINDINGS-STORE-AC05)
- [x] 1.10 Implement settled and reopen rules (covers: FINDINGS-STORE-AC05)
- [x] 1.11 Write failing tests: a valid marker in a user's comment is ignored; with the ref missing or unreadable, statuses come from trusted markers and threads and the summary says the store was not used (covers: FINDINGS-STORE-AC06)
- [x] 1.12 Implement `markers.py` and `rebuild_from_markers` (covers: FINDINGS-STORE-AC06)
- [x] 1.13 Write failing tests: the ref moved between load and save leads to re-read, merge and retry; 3 failed retries keep statuses in markers with the note; merge precedence and newest date; both runs' entries kept (covers: FINDINGS-STORE-AC07)
- [x] 1.14 Implement fast-forward save, retry and `merge` (covers: FINDINGS-STORE-AC07)
- [x] 1.15 Run `make check` and `specone validate` (covers: FINDINGS-STORE-AC01, FINDINGS-STORE-AC02, FINDINGS-STORE-AC03, FINDINGS-STORE-AC04, FINDINGS-STORE-AC05, FINDINGS-STORE-AC06, FINDINGS-STORE-AC07)
