# Proposal: follow-ups from the end-to-end test of 2026-12-01

- Date: 2026-12-01
- Status: decided 2026-12-01 (the owner accepted every recommendation)
- Raised by: the end-to-end fixer, from the end-to-end test of the action
  (real git, real specone, faked GitHub and LLM)
- Decision asked: accept or reject each item (D0034). Nothing here changes
  approved AC text until the owner accepts it.

The fixes that fit the approved ACs are built (PROGRESS, "End-to-end fixes
2026-12-01"). These items need AC text to change, or are product choices.

## 1. A first review without inline comments (REVIEW-PUBLISH-AC04)

- **Problem.** AC04 says a run "with no new inline comments" creates no
  new review and updates the last summary in place. On a first run there
  is no summary to update, so nothing is posted on the pull request even
  when the gate fails. The most common case: an `ac-tested` or
  `spec-drift` finding on an unchanged line of `spec.md` (no line to
  comment on), or every open finding below `min-severity`. The developer
  sees a red job and only the job summary explains it.
- **Built so far.** A partial run now creates a review without comments
  when there is no summary to update, because PARTIAL-RUNS-AC01 and AC03
  say the review "is posted as partial". The summary no longer says "no
  new findings to post" when open findings exist; it says no open finding
  has a new line to comment on.
- **Change.** AC04 Then: "no duplicate comment is created; the last
  specone-review summary is updated in place, or, when there is none and the
  run has open findings or fails the gate, one review with event `COMMENT`
  and no inline comments is created".
- **Recommendation:** accept. It keeps "one review per pull request" and
  never duplicates comments.
- **Outcome:** Accepted 2026-12-01, built. REVIEW-PUBLISH-AC04 text changed
  (History). `publish.plan(needs_review=)`; tests
  `test_REVIEW_PUBLISH_AC04_first_run_with_open_findings_creates_a_body_only_review`,
  `test_REVIEW_PUBLISH_AC04_first_run_with_only_unplaced_findings_posts_a_body_only_review`,
  `test_REVIEW_PUBLISH_AC04_first_run_failing_the_gate_posts_a_body_only_review`.

## 2. A reused run rewrites nothing (REVIEW-PUBLISH-AC04, AC06; U2)

- **Problem.** A reused run (REVIEW-INCREMENTAL-AC04) with no change still
  updates the review body and uploads SARIF again: two writes per re-run.
- **Change.** AC04 and AC06: a reused run whose summary text and SARIF
  equal the last run's sends neither.
- **Recommendation:** accept, low priority. Not built: AC04 says the
  summary "is updated in place" and AC06 says SARIF "is uploaded".
- **Outcome:** Accepted 2026-12-01, built. REVIEW-PUBLISH-AC04 and AC06
  text changed (History). The review body records the SARIF digest
  (`<!-- specone-review:sarif=<hex> -->`, `sarif.digest` covers the document
  and the head SHA); a reused run whose body equals the last summary's
  sends no update and no upload (`publish.send(reused=)`, `Sent.unchanged`).

## 3. No model needed without a key (ACTION-IO-AC02 wording)

- **Problem.** AC02 says a missing `llm-model` is an invalid input in
  `mode: both`. AC07 says a run without an API key runs the checks that
  need no LLM and does not fail for that reason. A team that copies the
  example before setting the secret and the model variable (or a
  Dependabot pull request, which gets no secrets) got exit 2.
- **Built.** In `mode: both` with an empty `api-key`, a missing
  `llm-model` is accepted (no LLM call is made); with a key, and in
  `mode: publish`, it is still invalid. AC07 decides the conflict.
- **Change.** AC02: "in `mode: publish`, and in `mode: both` when
  `api-key` is set, a missing `llm-model` is an invalid input".
- **Recommendation:** accept (matches what is built).
- **Outcome:** Accepted 2026-12-01, text changed (ACTION-IO-AC02, History).

## 4. No LLM on fork content in `mode: both` (FORK-SECURITY; U5)

- **Problem.** A fork pull request reviewed by a `mode: both` job that has
  a key (a self-hosted setup, or a repository that sends secrets to fork
  workflows) runs the LLM on fork content in a job that holds the key,
  and LLM findings can fail the gate. The two-job setup exists to avoid
  exactly that.
- **Change.** FORK-SECURITY: in `mode: both`, a pull request from a fork
  runs no LLM call (as with no key) and the summary says to use the
  two-job example; only the checks that need no LLM gate it.
- **Recommendation:** accept: refuse the LLM on fork content in
  `mode: both`.
- **Outcome:** Accepted 2026-12-01, built. New FORK-SECURITY-AC08
  (History); `summary.FORK_BOTH_NOTE`; tests `test_FORK_SECURITY_AC08_*`.

## 5. One big file skips a whole spec (PARTIAL-RUNS-AC03; U1)

- **Problem.** AC03 adds an AC's hunks only while the totals stay within
  both caps. One generated or very large file mapped to a spec (more
  changed lines than `max-diff-lines` on its own) skips every AC of that
  spec, even ACs whose code is elsewhere and small.
- **Change.** AC03: hunks of one file over the cap are left out and named
  as skipped, and the rest of the AC's hunks are still reviewed when they
  fit.
- **Recommendation:** accept for v1.1; keep v1 as built.
- **Outcome:** Accepted 2026-12-01 as recommended: deferred to v1.1; v1
  kept as built, nothing built, no AC text changed.

## 6. When a hunk finding counts as fixed (FINDINGS-STORE-AC04, owner choice)

- **Built.** A hunk finding now points at its hunk's first to last
  non-blank added line, and that code is its fingerprint's code (AC01). So
  a fix to any of those lines makes it `fixed` (AC04). Before, the code
  was only the first non-blank added line, and a fix that kept that line
  (for example `if b == 0:` above a wrong `return 0`) stayed open forever.
- **Cost.** A waived or accepted hunk finding is raised again when another
  line of the same hunk changes, because its code changed (decision 0004:
  "not posted again while its code is unchanged").
- **Alternative (needs an AC04 change).** Keep the fingerprint on the first
  line, and decide `fixed` on the whole hunk block: AC04 would read "an
  open finding becomes `fixed` only when the code block it was found in no
  longer exists at head".
- **Recommendation:** keep what is built; revisit with eval and dogfood
  data.
- **Outcome:** Accepted 2026-12-01 as recommended: kept as built (hunk
  fingerprint over the first to last non-blank added line); revisit with
  eval and dogfood data. Nothing built, no AC text changed.
