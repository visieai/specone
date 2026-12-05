# 0004: Stable, converging reviews

- Status: accepted (direction, by the product owner in fspec D0034; the concrete mechanics below accepted 2026-12-01 by owner-accepted recommendation, `docs/PROGRESS.md` owner question 2)
- Date: 2026-12-01
- Decided by: product owner (direction); mechanics proposed by the lead engineer

## Context
LLMs are not deterministic and find something new each time. fspec D0034
requires that reviews converge: stable fingerprints, no re-raising of
settled findings, review only what changed, reuse unchanged results, and
report only findings that reproduce. This is fspec-review's main selling
point (fspec D0033).

## Decision
1. **Fingerprint.** SHA-256 of: lens, rule, file path, the normalized code
   the finding points at (whitespace collapsed), and the AC ID. Line numbers
   are left out, so moved code keeps its fingerprint. A finding with no
   code location (for example `ac-tested`) uses lens, rule, spec path, AC
   hash and AC ID instead, so a waiver ends when the AC text changes. It is
   shown short (`<lens>/<first 6 hex>`) and also written to SARIF
   `partialFingerprints.primaryLocationLineHash`. Once fspec's CLI-FINDINGS
   defines fingerprints (D0034), fspec-review uses fspec's definition.
2. **Findings store.** A JSON file on the git ref
   `refs/fspec-review/state` (a ref not tied to any branch). Each entry:
   fingerprint, status (`open`, `fixed`, `accepted`, `waived`), who, reason,
   SHA, date. Only trusted runs write it (0003). Hidden markers in PR
   comments are the fallback when the ref cannot be read or written; only
   markers in comments written by the action's own account are read. An
   open finding becomes `fixed` only when its code is gone at head or a
   check that needs no LLM now passes, never because an LLM pass missed it.
3. **Never re-raise.** A fingerprint that is `fixed`, `accepted` or
   `waived` is not posted again while its code is unchanged.
4. **Incremental review.** `last_reviewed_sha..head` chooses which ACs to
   re-check; each chosen AC is checked with all its hunks since the merge
   base.
   The last reviewed SHA is kept in the store and in the summary marker.
   A force-push that drops that SHA, or a new merge base, triggers a full
   review; settled statuses still apply.
5. **Reuse.** Reuse key = hash of the touched file contents, touched spec
   and AC hashes, tool version, provider, model, prompt version and the
   inputs that change results (REVIEW-INCREMENTAL-AC05). Same key: no LLM
   call, nothing new posted, output `reused=true`. A failed or partial run
   records no reuse key.
6. **Two-pass reproduction.** LLM findings are reported only when a second
   independent pass finds the same fingerprint (or same AC and location).
   Deterministic findings (for example, trace shows no test) skip this.
7. **Measure churn.** Every run counts re-raised findings (target 0),
   reopened items and comments per push.

## Consequences
- Costs about twice the LLM tokens per new finding; reuse and incremental
  review more than pay for it on later pushes.
- `contents: write` is needed for the state ref in trusted runs. GitHub
  cannot limit it to that ref; the token can push to any branch.
