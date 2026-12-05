# specone-review progress

> **Record (2026-12-02).** The review Action moved into this repo as `review/`
> (D0038). This file is its history up to the move; current status is in
> [`docs/PROGRESS.md`](../PROGRESS.md). Paths below are as they were in the
> old repo (`src/` is now `review/src/`, `docs/ARCHITECTURE.md` is
> `review/ARCHITECTURE.md`). The rename to specone (D0037) also changed names
> here: `SPECONE_SOURCE` was `FSPEC_SOURCE` at the time.

A new session must be able to continue from this file alone. Read
`docs/PROJECT_BRIEF.md`, then `docs/ROADMAP.md` and `docs/decisions/` as
needed.

## Current phase

**Phase 1 R1 to R4 built; owner-accepted recommendations of 2026-12-01
applied; checkpoint: waiting for the owner on the owner-only items
below.** All 11 specs (67 ACs) are designed and built. `make check` passes
(ruff and mypy now also cover `evals/`, 973 tests, 9 skipped without
`SPECONE_EXE`, branch coverage 95%), the full suite with `SPECONE_EXE` set
passes (0 skipped), and `specone validate --root . --require-tests` gives 0
errors and 0 warnings. Gate on `make check`, not on `validate` alone:
`--require-tests` matches test names only, not test results. Not
releasable until the owner items below are done (`SPECONE_SOURCE`,
`budget.PRICES`, the paid eval run).

## Done

- **0.1** (2026-12-01): repo created at `/Users/mamun/fspec-review`
  (`git init -b main`, no remote, nothing committed yet; the owner adds the
  GitHub remote). README, `.gitignore`, placeholder `LICENSE` (proprietary),
  `.specone/config.toml`, `docs/PROJECT_BRIEF.md`, decisions 0001 to 0005,
  `docs/research/review-product-research.md`.
- **0.2** (2026-12-01): 9 draft specs, 56 ACs. `specone validate --root .`
  gives 0 errors (warnings only: no tests yet, open questions).
- **0.2a** (2026-12-01): review fixes. An independent review found 20
  problems (2 blockers, 12 major, 6 minor); all 20 applied. Main changes:
  - Hidden markers are read only from the action's own comments; quoted
    text escapes `<!--`, `-->` and `@` (FINDINGS-STORE-AC06,
    REVIEW-PUBLISH-AC02, AC04).
  - New spec FORK-PUBLISH: the publish job finds the pull request through
    the API and rebuilds the diff and specone results itself; the artifact is
    only a hint.
  - Fork pull requests are gated only by checks that need no LLM, in the
    analyze job (FORK-SECURITY-AC03); no check runs in v1.
  - "Approved" follows specone's per-AC approval hashes and `approval_stale`
    (REVIEW-MAP-AC03, REVIEW-CHECKS-AC04); CLI-STATE and CLI-APPROVE added
    to the brief's contract table.
  - `fixed` no longer depends on an LLM pass; the action's own replies
    change no status (FINDINGS-STORE-AC04). AC-level fingerprint added
    (FINDINGS-STORE-AC02). Store retry fallback and merge rule (AC07).
  - Incremental review re-checks chosen ACs with all their hunks; the reuse
    key covers the inputs that change results; partial runs record no reuse
    key (REVIEW-INCREMENTAL).
  - New spec PARTIAL-RUNS: LLM errors, GitHub rate limits, very large pull
    requests. ACTION-IO-AC07: no API key or no write access.
  - REVIEW-CHECKS ACs test the system against a stubbed model; quality is
    measured by EVAL-SUITE labels. Eval precision is matched against labels,
    gated on the median of 3 runs; stability split into reuse on and off.
  - Exact budget check (COST-NOISE-AC04), SARIF `primaryLocationLineHash`
    and rejected uploads (REVIEW-PUBLISH-AC06), `concurrency` in the
    example workflows, skip globs and defaults written into the specs.
  ACs were renumbered inside FORK-SECURITY, FINDINGS-STORE and EVAL-SUITE
  (nothing was approved yet). `specone validate` gives 0 errors.

- **0.3** (2026-12-01): owner approval.
  - All 11 specs: ACs approved; 19 open questions marked decided with the
    suggested answers; History updated.
  - Minimal AC changes needed by the answers (listed in each History):
    ACTION-IO-AC01 (specone-review installed from the action's own
    checkout), ACTION-IO-AC02 (`llm-provider` values `anthropic`/`openai`
    and new input `llm-base-url` with its default), ACTION-IO constraint
    on providers, REVIEW-INCREMENTAL-AC05 (reuse key covers
    `llm-base-url`).
  - Decisions 0002 and 0003 accepted; new decision 0006 records the
    answers that are decisions (providers, install, license and public
    repo deferred, forks, store, fingerprints to specone, fail closed).
  - Dev setup mirroring specone: `Makefile` (`make check` = ruff, mypy
    --strict, unittest with branch coverage at least 90%), `pyproject.toml`,
    `.editorconfig`, `requirements-dev.txt` (ruff 0.17.5, mypy 2.4.1,
    coverage 7.17.3, the pins approved for specone), CI workflow with the
    same SHA-pinned actions as specone, Dependabot config, `.venv`.
  - Package skeleton `src/specone_review/`, `tests/` (2 tests, ACTION-IO-AC01),
    placeholder `action.yml`.
  - `docs/ARCHITECTURE.md` (module map and interfaces for all 11 specs);
    `design.md` for ACTION-IO, FINDINGS-STORE and REVIEW-MAP.

- **R1** (2026-12-01): ACTION-IO, FINDINGS-STORE and REVIEW-MAP built
  from their `design.md` Tasks. An independent read-only review found 15
  problems (2 blockers, 4 major, 8 minor, 1 nit). All 15 are fixed:
  - Coverage was 84%. New AC-cited tests in `tests/test_clients.py`
    (`HttpGitHub` on a scripted `urlopen`, `Git` on fake runners, runner
    environments), plus CLI, event, input, store and summary tests.
  - `action.yml` no longer installs `specone==0.0.1` from PyPI, where the
    name is unowned (dependency confusion). specone is installed only from
    `SPECONE_SOURCE`, a git URL at a full commit SHA. The value is empty
    until the owner names the source, so the step stops with a clear
    error.
  - Diff paths come from `---`/`+++`, `rename from`/`rename to` or the
    header, with C-quoted names unquoted. git runs with
    `core.quotePath=false` and fixed `a/` and `b/` prefixes, so names with
    spaces, ` b/` or non-ASCII characters are no longer dropped.
  - Every run reads the store. Analyze and fork runs settle waived and
    accepted findings too, but only trusted runs write.
  - The action's account comes from GraphQL `viewer`, so App tokens work.
    The fixed job-token account is used only when that call is refused.
  - `state-ref` must be a valid ref name under `refs/`, outside
    `refs/heads/`, `refs/tags/`, `refs/pull/` and `refs/remotes/`.
  - `Store.from_json` rejects unknown statuses and non-string fields, so a
    bad store falls back to the markers.
  - `git cat-file` goes through an injected bytes runner that uses the
    same environment allowlist. The allowlist now includes the Windows
    variables and still excludes every secret.
  - Summary text from the pull request is inert: messages are HTML-escaped
    and code spans are backtick-safe.
  - Network errors and timeouts become `GitHubError`.
  - The store is read through git objects, which works past 1 MB.
  - `Inputs` repr hides `api_key` and `github_token`.
  - A file whose name starts with `-` is matched to its spec again.
  - The FINDINGS-STORE scenario "moves a function to another file" now
    reads "to other lines of the same file". This is scenario text only;
    no AC changed.

- **R2** (2026-12-01): `design.md` and code for REVIEW-CHECKS,
  REVIEW-INCREMENTAL, PARTIAL-RUNS and COST-NOISE. An independent
  read-only review found 16 problems (3 blockers, 6 major, 5 minor, 2
  nits). All 16 are fixed; no AC text changed:
  - `make check` was red: the R1 HTTP tests now inject `sleep` and script
    every retry; the cap-order test expected GAMMA before DELTA ("the rest
    by AC ID" puts DELTA first).
  - The LLM step is wired into real runs: `AnthropicClient` and
    `OpenAICompatibleClient` (`llm.py`, documented token mapping and
    system/prefix/user order), `cli.build_llm` wraps them in
    `RetryingClient`, and `checks.AcReviewer` is the production per-AC
    `ask` of `noise.run_passes` (verdict, `ac-implemented`, `contradicts`;
    `unrequested-change` and correctness come with the spec's last AC in
    the order, and only when every live touched AC of the spec is
    reviewed). `llm_checks` runs the same reviewer once.
  - New verdicts reach the AC table and the store (`noise.Review`,
    `Passes.verdicts`).
  - `PrState.settings_key`: a settings change with new commits gives a
    full review, nothing carried; `budget-usd` is normalized in the key.
  - Header-less secondary rate limits (body text) and GraphQL
    `RATE_LIMITED` are rate limits; odd `retry-after` values count as
    absent; non-JSON replies and reset connections become `LlmError`.
  - `cap` is not partial when only unmapped files pass the caps (owner
    question below). The spec prefix is fenced as data (`PROMPT_VERSION`
    3). `limits.review_acs` and `run`'s `review_one` removed. Reproduction
    matches by location only for the same lens and a non-empty AC. The
    budget worst case scales by the largest reported/counted input ratio
    seen.

- **Repository restore** (2026-12-01): `/Users/mamun/fspec-review` was
  deleted during the first R3 fix round; it was restored from the R2
  snapshot. The R3 designs (REVIEW-PUBLISH, FORK-SECURITY, FORK-PUBLISH)
  and tests were written again, FORK-SECURITY and FORK-PUBLISH were built
  again with the R3 review fixes re-applied (exact artifact diff check,
  `errors.log_line`, hostile zip and trace shapes as named rejections,
  `_stopped_before_review` for rate-limited publish reads, https-only
  artifact redirect, `retention-days: 1`, `if-no-files-found: error`,
  `ARTIFACT_MAX_BYTES` 10 MiB, the analyze diff from GitHub's compare).
- **R4 EVAL-SUITE build** (2026-12-01, on the restored tree):
  `src/specone_review/evalsuite/` (corpus, recorded, systems, metrics,
  stability, baselines, suite, report, cli, `__main__`), `run.RunReport`
  and `run.run(report=...)`, `specdoc.ac_line`; `evals/corpus` (30
  synthetic cases on 5 fictional projects, passes `check --v1`, the label
  oracle passes the gate with K = 1 on it) and `evals/README.md`. The
  hunk anchor moved to the first non-blank added line (`checks._first_added`,
  REVIEW-CHECKS design Placement; owner sign-off below).
- **R3 REVIEW-PUBLISH build and R3/R4 review fixes** (2026-12-01): three
  read-only reviews (security, correctness, spec coverage) found 34 items
  after dedupe; all code items are fixed with AC-cited tests, no AC text
  changed:
  - REVIEW-PUBLISH built: `publish.py` (placement, comment body, posted
    markers from the action's own comments and review bodies, plan, one
    `COMMENT` review or the in-place summary update, 422 retry keeping
    finding markers, fixed threads replied once and resolved), `sarif.py`
    (build, check, gzip+base64, `$RUNNER_TEMP/specone-review.sarif`, upload
    with skip notes), the 4-column AC table, severity and earlier lines,
    review line, `review-url` and `sarif-file` outputs, review bodies in
    the marker fallback, store saved after publishing.
  - Security: a pull request that renames a spec `id` no longer hides a
    changed approved AC (base approvals under the base ID; rename is
    stale); spec IDs not in specone's format never reach an specone argv;
    markers are read only from a body's trailing marker lines, and code
    spans break `<!--`/`-->`; finding text in summaries and comments is
    inert (no live link, image, `#n`, mention or HTML); the API key and the
    GitHub token are unredirected headers (a redirect never receives
    them; a redirected LLM reply is refused); `bot_account` falls back to
    `github-actions[bot]` only on a refusal; the eval CLI refuses a
    non-https `--base-url`; CI jobs have `timeout-minutes: 15`; a test
    keeps the example pins equal to the CI pins; README notes on
    CODEOWNERS for `.specone/state/` and the shared bot account.
  - Correctness: one finding per fingerprint (no duplicate comments or
    counts); an open finding is marked fixed only by a run of the pull
    request that last saw it (`Entry.pr`); three-way store merge on save
    retries; an unreadable store on a retry gives up; a non-rate-limit
    store save failure is a note, not a crash; cut-off replies
    (`IncompleteRead`, `BadStatusLine`, reset, non-JSON) are named
    `GitHubError`/`LlmError`; carried LLM findings are screened against
    the current diff; a correctness bug on a blank added line is dropped;
    ACs removed at head are never listed as not reviewed; one failing
    review no longer ends the paid eval suite (the case is recorded as
    failed, results are written, the run is incomplete); a case the spend
    cap stopped gets no `posts.json` entry; a baseline that never ran or
    posted nothing wins nothing in the report; verdict systems that give
    no verdict score 0.0 (PR-Agent stays n/a).
  - Tests and docs: the misnamed log test is
    `test_FORK_SECURITY_AC06_llm_summary_in_gate_log_cannot_start_a_line`;
    the ACTION-IO-AC05 ordering test checks the review and SARIF come
    before the gate; run-level COST-NOISE-AC01/AC02 tests; finished design
    tasks ticked; `docs/ARCHITECTURE.md` (module map order fixed, imports
    only point down; publishing and SARIF interfaces; Flow steps 6 and 8);
    README status.
  - Test data changed (no AC text): three FINDINGS-STORE-AC04 tests record
    their finding in the same pull request as the run that fixes it; the
    REVIEW-MAP-AC04 inert-path test expects the broken `<!--`; the
    FORK-SECURITY-AC01 run test and the AC06 injection fixture edit AC02's
    section so its finding has a changed line (strict REVIEW-PUBLISH-AC04);
    the REVIEW-PUBLISH analyze-run test seeds GitHub's compare.

- **End-to-end fixes 2026-12-01.** An end-to-end test (real git, real
  specone, faked GitHub and LLM; scenario scripts s1, s34, s5c, s6) found
  the items below. Each fix has a failing test first; no approved AC text
  changed. The scenario scripts pass again and the offline eval with the
  label oracle passes its gate.
  - B1: a partial run with no new inline comment and no summary to update
    now posts a review without comments, as partial, naming the ACs and
    files not reviewed (`publish.plan(partial=)`;
    `test_PARTIAL_RUNS_AC01_review_posted_as_partial_without_inline_comments`,
    `test_PARTIAL_RUNS_AC03_review_posted_as_partial_naming_skipped_acs_and_files`,
    `test_PARTIAL_RUNS_AC01_partial_run_without_comments_creates_a_body_only_review`).
    The summary no longer says "no new findings to post" when open findings
    were not posted (`run.UNPOSTED_LINE`;
    `test_REVIEW_PUBLISH_AC04_unposted_open_findings_never_read_as_no_findings`).
    A non-partial first run without inline comments still posts no review
    (strict AC04): proposal item 1.
  - B2: a hunk finding now points at its first to last non-blank added
    line (`checks._hunk_anchor`, was `_first_added`), so a fix below the
    hunk's first line marks it `fixed`
    (`test_FINDINGS_STORE_AC04_fix_below_the_first_added_line_is_fixed`,
    `..._hunk_finding_points_at_all_its_added_lines`,
    `..._unfixed_hunk_finding_stays_open_when_moved`). REVIEW-CHECKS design
    Placement updated; owner question 22. The earlier line names open
    earlier findings this run did not report (`summary.UNSEEN_NOTE`;
    `test_REVIEW_PUBLISH_AC03_earlier_open_finding_not_reported_again_is_named`).
  - B3: the eval corpus is valid specone input: `## Purpose` and `## Constraints
    and non-goals` in every spec, spec folders named after the spec ID,
    `"schema_version": 1` and specone's real approval `hash` in
    `.specone/state/*.json` (`tests/support/eval_corpus.approval_hash`).
    `evals/corpus` regenerated (labels of AC-level findings moved with the
    headings). The real specone now reports `approval_stale` only for the
    changed AC (`test_EVAL_SUITE_AC01_shipped_corpus_reads_with_real_specone`,
    `test_EVAL_SUITE_AC02_disk_runner_agrees_with_real_specone` now also
    checks the expected staleness).
  - B4: `SpeconeCli.state` returns None only for "unknown spec"; any other
    specone error raises `SpeconeStateError`, and `build_map` lists it under the
    spec's validate errors (summary) instead of silently counting its ACs
    as not approved
    (`test_REVIEW_MAP_AC03_unreadable_base_state_is_reported_not_hidden`,
    `test_REVIEW_MAP_AC03_state_raises_when_specone_cannot_read_the_state`).
  - B5: `SPECONE_SOURCE` may end in `#subdirectory=plugin/cli` (only that
    fragment; the 40-hex SHA is still required, and a fragment before the
    `@` is now refused)
    (`test_ACTION_IO_AC01_specone_source_guard_allows_only_the_plugin_cli_subdirectory`).
  - B6: a finding with no line in the diff takes no `max-comments` slot
    (`noise.select(placeable=)`;
    `test_COST_NOISE_AC02_finding_with_no_line_takes_no_comment_slot`,
    `test_COST_NOISE_AC02_summary_only_finding_leaves_the_slot_to_a_comment`);
    an over-limit item without an AC no longer shows an empty AC
    (`test_COST_NOISE_AC02_over_limit_item_without_ac_has_no_empty_ac`).
    Test data: `test_COST_NOISE_AC02_summary_lists_the_other_four` now puts
    its 14 findings on changed lines.
  - B7: "earlier findings" also counts findings the store recorded for this
    pull request, so a fixed summary-only finding counts as fixed
    (`test_REVIEW_PUBLISH_AC03_fixed_summary_only_finding_counts_as_fixed`).
  - U3: more than 50 changed files no spec covers are folded in a
    `<details>` block, still one list naming each once (REVIEW-MAP-AC04)
    (`test_REVIEW_PUBLISH_AC03_long_not_covered_list_is_folded`).
  - ACTION-IO-AC07: `mode: both` with no API key and no `llm-model` runs
    the checks that need no LLM instead of exiting 2
    (`test_ACTION_IO_AC07_no_key_and_no_model_still_runs_the_checks`,
    `test_ACTION_IO_AC07_missing_llm_model_allowed_without_api_key_in_both`);
    proposal item 3 aligns AC02's wording.
  - Eval: `systems.SpeconeReview(api_key=)`; without a key it prints
    `NO_KEY_NOTE` (0 LLM calls, LLM lenses score 0) instead of failing
    silently (`test_EVAL_SUITE_AC07_offline_run_takes_the_key_as_an_argument`,
    `test_EVAL_SUITE_AC02_no_key_says_specone_review_makes_no_llm_call`).
  - Docs: README customer quick start (secret, variable, models, specone
    specs, `/specone waive`, no-key behaviour, inputs and outputs) separate
    from maintainer commands; `evals/README.md` offline run with the label
    oracle and corpus generation notes; ARCHITECTURE interfaces.
  - Not built (proposals in `docs/proposals/2026-12-01-e2e-review-followups.md`):
    body-only first review (item 1), U2 reused run rewrites nothing
    (item 2), U5 no LLM on fork content in `mode: both` (item 4), U1 one
    big file skips a whole spec (item 5).
  - Left for the owner (unchanged): empty `SPECONE_SOURCE`,
    `OWNER/RELEASE_SHA` placeholders, empty `budget.PRICES`.

- **Owner-accepted recommendations** (2026-12-01; the owner: "accept
  recommendations and continue with workflow"). Every item test-first; AC
  and decision text changed only where a recommendation said so, each with
  a History line "Changed by owner-accepted recommendation (...)".
  - Proposal `docs/proposals/2026-12-01-e2e-review-followups.md`: item 1
    built (REVIEW-PUBLISH-AC04: a first run with open findings or a
    failing gate and no summary creates one review with no inline comments;
    `run.UNPOSTED_LINE` removed); item 2 built (AC04, AC06: a reused run
    whose summary text and SARIF equal the last run's sends neither; the
    review body records `<!-- specone-review:sarif=<digest> -->`, the digest
    covers the SARIF and the head SHA); item 3 text only (ACTION-IO-AC02);
    item 4 built (new FORK-SECURITY-AC08: no LLM call on a fork pull
    request in `mode: both`, `summary.FORK_BOTH_NOTE`; decision 0003
    History); item 5 deferred to v1.1, item 6 kept as built (nothing
    built). Each item carries its outcome.
  - Owner question 2: decision 0004 mechanics accepted (status line).
  - Question 10 built: `retry-after` waits capped at 300 s
    (`llm.MAX_RETRY_AFTER_S`, `github.MAX_RETRY_AFTER_S`; PARTIAL-RUNS-AC01,
    AC02 text).
  - Question 12: `upload-artifact` v7.0.2 pin confirmed;
    `requirements-dev.txt` now pins every dev package (ruff, mypy,
    coverage and mypy's dependencies ast-serialize, librt, mypy-extensions,
    pathspec, typing-extensions, which were already installed with mypy)
    with the sha256 of every file PyPI publishes; CI and `make setup` use
    `--require-hashes` (checked with `pip install --dry-run
    --require-hashes`; nothing installed).
  - Question 15: compare-only analyze diff confirmed; FORK-SECURITY tasks
    1.9 and 1.10 ticked.
  - Question 16 built: brief 4.2 analyze row and decision 0003 give the
    analyze job `pull-requests: read`; the review example has it; README
    limit removed.
  - Question 17 built: REVIEW-CHECKS-AC04 text; `mapping.build_map(
    head_approvals=)`, `run._build` passes `not event.is_fork`, so a fork's
    own re-approval counts only when the base approval already holds the
    AC's head hash. README notes updated.
  - Question 25 built: `evals/make_corpus.py` (the v1 generator, typed,
    linted) rebuilds `evals/corpus` byte for byte; `evals/README.md` says
    how.
  - Confirmed as built, nothing changed: questions 6 (FINDINGS-STORE
    scenario wording), 8 (unmapped files do not count against the caps),
    9 (reuse after a rebase with equal head content), 13/22 (hunk
    findings span first to last non-blank added line), 14 (REVIEW-PUBLISH
    design answers), 18 (`Entry.pr`), 19 (eval metric edge values), 20
    (unredirected token header), 24 (unreadable base state fails open with
    a note).
  - New tests: `test_REVIEW_PUBLISH_AC04_first_run_with_open_findings_creates_a_body_only_review`,
    `..._open_findings_update_an_existing_summary_instead`,
    `..._first_run_with_only_unplaced_findings_posts_a_body_only_review`
    (replaces `..._unposted_open_findings_never_read_as_no_findings`),
    `..._first_run_failing_the_gate_posts_a_body_only_review`,
    `..._reused_run_with_the_same_body_sends_nothing`,
    `..._same_body_is_still_sent_when_the_run_is_not_reused`,
    `..._summary_review_keeps_its_body`,
    `..._reused_run_with_an_unchanged_summary_sends_no_update`;
    `test_REVIEW_PUBLISH_AC06_review_body_carries_the_sarif_marker_before_the_summary`,
    `..._sarif_digest_changes_with_the_document_and_the_commit`,
    `..._reused_run_with_unchanged_sarif_uploads_nothing`,
    `..._summary_records_the_uploaded_sarif`,
    `..._reused_run_with_a_different_sarif_uploads_again`;
    `test_FORK_SECURITY_AC08_fork_in_mode_both_makes_no_llm_call`,
    `..._only_free_checks_gate_a_fork_in_mode_both`,
    `..._note_points_to_the_two_job_example`,
    `..._same_repo_in_mode_both_has_no_fork_note`;
    `test_REVIEW_CHECKS_AC04_fork_reapproval_in_the_pull_request_does_not_count`,
    `..._same_repo_reapproval_still_counts`,
    `..._untrusted_head_reapproval_does_not_count`,
    `..._trusted_head_reapproval_counts`,
    `..._untrusted_head_counts_hashes_the_base_already_holds`;
    `test_PARTIAL_RUNS_AC01_retry_after_wait_is_capped_at_300_seconds`,
    `test_PARTIAL_RUNS_AC02_retry_after_wait_is_capped_at_300_seconds`;
    `test_EVAL_SUITE_AC01_generator_rebuilds_the_shipped_corpus_exactly`,
    `test_EVAL_SUITE_AC01_generator_refuses_an_existing_folder`. Changed:
    `test_FORK_SECURITY_AC07_each_job_has_exactly_its_brief_permissions`
    (analyze row), `test_REVIEW_MAP_AC06_build_map_takes_no_llm_client`
    (new keyword).

- **specone checkpoint answer** (2026-12-01): specone answered the
  `--require-tests` ask (Waiting item 2). New regression test
  `test_REVIEW_MAP_AC05_test_syntax_error_warning_is_accepted_and_not_an_error`;
  no source change was needed (unknown warning codes were already
  ignored). This repository has no CHANGELOG; this file is the record.

## Specs (ACs approved 2026-12-01)

| Spec | ACs | Release | design.md |
|---|---|---|---|
| ACTION-IO | 7 | R1 | yes |
| REVIEW-MAP | 6 | R1 | yes |
| REVIEW-CHECKS | 6 | R2 | yes |
| FINDINGS-STORE | 7 | R1 | yes |
| REVIEW-INCREMENTAL | 7 | R2 | yes |
| REVIEW-PUBLISH | 7 | R3 | yes |
| FORK-SECURITY | 8 | R3 | yes |
| FORK-PUBLISH | 3 | R3 | yes |
| PARTIAL-RUNS | 3 | R2 | yes |
| COST-NOISE | 6 | R2 | yes |
| EVAL-SUITE | 7 | R4 | yes |
| **Total** | **67** | | |

Approved ACs changed on 2026-12-01 by owner-accepted recommendations
(History in each spec): ACTION-IO-AC02, REVIEW-PUBLISH-AC04, AC06,
PARTIAL-RUNS-AC01, AC02, REVIEW-CHECKS-AC04; FORK-SECURITY-AC08 is new.

## Waiting for the owner

Settled items (accepted 2026-12-01) are listed under Done and are not
raised again. Open:

1. Build backend for `pip install` from the action checkout (build-time
   only; decision 0006; ACTION-IO task 1.2). No recommendation was made;
   a new build-time dependency needs your explicit choice.
2. In specone (for the specone lead, not this repository). Answered at
   specone's Phase 1 checkpoint (2026-12-01): the `--require-tests` ask.
   specone does a syntax-only check (`ast.parse`, Python files only; it
   never imports, collects or runs test code), reported as the warning
   `test_syntax_error` with file and line (specone's CLI-TRACE spec, AC 5); the AC
   still counts as tested and the exit code never changes. specone-review
   accepts the new code: it reads only `approval_stale` and severity
   `error` from `specone.validate/1`, so the warning is never a spec error
   (test `test_REVIEW_MAP_AC05_test_syntax_error_warning_is_accepted_and_not_an_error`).
   Still open (not decided at this checkpoint): a proposal for
   CLI-FINDINGS fingerprints (decision 0006 item 6); ask specone to print
   per-AC hashes (REVIEW-MAP design, Risks); the `specone map` proposal
   still needs your decision.
3. Before the first public release: the Action's license and a public
   wrapper repo (decision 0006 item 3); the example workflows use
   `OWNER/specone-review@RELEASE_SHA` until then. App pricing later
   (decision 0005).
4. `SPECONE_SOURCE` in `action.yml`: a git URL under the project's control,
   pinned to a full commit SHA (may end in `#subdirectory=plugin/cli`).
   Until then the action stops at install.
5. Fill `budget.PRICES` from the providers' pricing pages before the first
   release and the paid eval run; until then `budget-usd` is not enforced
   (only `max-input-tokens`) and the cost shows "unknown".
6. COST-NOISE-AC04 exactness: Anthropic's `count_tokens` is an estimate;
   the first call still relies on the count (noted, no recommendation).
7. EVAL-SUITE: spot-check 6 corpus cases (task 1.19), pick the PR-Agent
   release (task 1.15), then the paid run (task 1.21).
8. Deferred: proposal item 5 (one big file skips a whole spec) for v1.1.

## Next

The owner items above. Then verify on a real repository: the state-ref
and GraphQL `viewer` behaviour with the job token and an App token
(FINDINGS-STORE design, Risks), the fork fetch by SHA (FORK-PUBLISH task
1.9), and that the fork job token with `pull-requests: read` can read
review threads; the paid eval run (EVAL-SUITE task 1.21) once
`budget.PRICES` is filled. The owner commits the tree (nothing is
committed yet).
