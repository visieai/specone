---
id: FINDINGS-CLOSE
title: A finding closes only when its code changed, and says which review closed it
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, docs/schemas/findings-1.schema.json, docs/cli-json.md]
tests: [plugin/cli/tests/]
depends_on: [CLI-FINDINGS, PROOF-INPUTS]
last_reviewed: 2026-12-24
---

# A finding closes only when its code changed, and says which review closed it

## Purpose

A review records its findings with `specone findings add`. Today, an open
finding that the next run of the same review does not report again is
marked fixed. So an empty review closes every open blocker of that lens,
even when nothing changed, and no record says which review closed it. An
agent could clear its own blockers this way. This spec closes a finding
automatically only when the code it points at changed since the last
review that reported it, and records which review closed it (decision
D0051, item 2).

## Users and scenarios

- A reviewer reports a blocker in `src/auth.py`. The agent fixes
  `src/auth.py`, and the next review does not report it: it is fixed, and
  the record names that review.
- A reviewer reports a blocker. The next review comes back empty, but
  `src/auth.py` did not change: the blocker stays open.

## Requirements

- When a review no longer reports an open finding, the system shall mark it
  fixed only if its file changed since the last review that reported it.
- When the system marks a finding fixed, it shall record which review
  closed it.

## Acceptance criteria

### FINDINGS-CLOSE-AC01: Unchanged code keeps a finding open

- **Given** an open finding that names a file, recorded or last reported
  while that file had some content (committed or not)
- **When** a later `specone findings add` run of the same lens (and task)
  does not report it, and the file's content is the same as at that
  baseline
- **Then** the finding stays open, and the command's JSON lists it in
  `kept_open` as `{"id": "F1", "reason": "file unchanged"}`
- **And** a finding with `drift_ac` is marked fixed instead when the text
  of that AC changed since it was last reported (DRIFT-CHECK-AC03)
- **And** a finding the reviewer claims fixed (`"fixed": true` with
  evidence) at a newer commit is marked fixed instead once both lenses have
  a clean end review at that commit (FIX-FIRST-AC01)

### FINDINGS-CLOSE-AC02: Changed code closes a finding

- **Given** an open finding that names a file
- **When** a later run of the same lens (and task) does not report it, and
  the file's content differs from its baseline, or the file is gone
- **Then** the finding is marked fixed

### FINDINGS-CLOSE-AC03: A finding without a file

- **Given** an open finding that names only an AC (no file)
- **When** a later run of the same lens (and task) does not report it
- **Then** it is marked fixed only if the project's feature files differ
  from its baseline (a new commit, or a different set or content of
  uncommitted feature files); otherwise it stays open and is listed in
  `kept_open` with the reason `no feature file changed`

### FINDINGS-CLOSE-AC04: Each closure names its review

- **Given** a finding marked fixed by a `specone findings add` run
- **When** `review.sarif` or the `findings` list of `specone findings
  add|waive --json` is read
- **Then** the finding has `fixed_by: {"lens", "task", "at", "commit"}`:
  the lens, the task or null, the same time as `fixed_at`, and HEAD or null
  outside git; an open or waived finding has `fixed_by: null`

### FINDINGS-CLOSE-AC05: The baseline moves with each report

- **Given** an open or fixed finding
- **When** a later run reports it again
- **Then** its baseline is reset to that run, and a fixed finding reopens
  with `fixed_at` and `fixed_by` set to null; so a later empty run closes
  it only after a new change

### FINDINGS-CLOSE-AC06: Findings recorded before this change

- **Given** an open finding with no baseline (recorded before this change)
- **When** a later run does not report it
- **Then** it is marked fixed only if its file (or, without a file, any
  feature file) changed between the last commit at or before its
  `first_seen` time (`git log -1 --before`, committer date) and the
  working tree; outside git, or with no such commit, it is marked fixed as
  before; with a stored baseline that is invalid, it stays open with the
  reason `baseline unknown`

## Constraints and non-goals

- This spec amends CLI-FINDINGS-AC01 ("an open finding of the same lens
  that this run no longer reports is marked fixed"): it now also needs a
  code change. CLI-FINDINGS gets a History line citing D0051 item 2.
- New finding fields, optional in the findings schema: `baseline` (for a
  file: the SHA-256 of its content, or null when it is missing; for an
  AC-only finding: one SHA-256 over HEAD and the uncommitted feature files
  with their contents, leaving out the spec's own `review.sarif`) and
  `fixed_by`. The output gets
  `kept_open` (a list of `{id, reason}`, empty for waive and accept).
- Feature files are decided by `tools.not_proof_file` (so
  `.specone/config.toml` counts). A commit found through `first_seen` is
  checked with `secrets.COMMIT_RE` before git sees it. A stored path that
  leaves the project, or a git state that cannot be read, keeps a finding
  open (`baseline unknown`). Outside git an AC-only finding cannot see a
  change, so it stays open (`baseline unknown`) until it is waived.
- A file over the read limit (8 MB) or a secret file is hashed by size and
  modification time only, never opened.
- Waivers and acceptances do not change.
- Non-goal: detecting hand edits of `review.sarif`; the review diff and
  D0051 item 5 cover that.
- Non-goal: a human command to close a finding; that is the owner's
  waiver (`specone findings waive`).
- No new dependency.

## Glossary

- **Finding:** one problem a review reported, stored in the spec's
  `review.sarif` with a status (open, fixed, waived or accepted).
- **Lens:** the kind of review, such as `spec-compliance` or `security`.
- **Baseline:** the state of a finding's file (or, without a file, of the
  feature files) when a review last reported it; a later change is
  measured against it.
- **Feature file:** a file that counts for review, verify and done, as
  `tools.not_proof_file` decides: not specone's own files, caches or the
  spec's state, except `.specone/config.toml`, which counts.
- **HEAD:** the current commit of the checked-out branch.
- **kept_open:** the list in `findings add` output of findings this run
  did not report but that stay open, each with a reason.

## Open questions

## History

- 2026-12-07: Created (owner: "do", D0051 item 2).
- 2026-12-07: Spec review findings applied: content-hash baseline (covers
  uncommitted files); baseline reset on each report (new AC05); invalid
  baselines stay open; `kept_open` and `fixed_by` shapes; glossary.
- 2026-12-07: Owner approved the ACs; AC05 refines D0051 item 2 ("changed since
  first seen") to "changed since the last report", so a reopened finding
  needs a new change to close again.
- 2026-12-20: FIX-BATCH-THREE-AC01 applies the Constraints rule "a stored
  path that leaves the project keeps a finding open" before AC06's "outside
  git, or with no such commit, it is marked fixed"; FIX-BATCH-THREE-AC03:
  a folder or other unreadable path is not "gone" (AC02), so the finding
  stays open with `baseline unknown`.
- 2026-12-23: Amended by DRIFT-CHECK-AC03: FINDINGS-CLOSE-AC01: an unreported `drift_ac` finding also closes when that AC's text changed since it was last reported. Applies only through `specone amend` after the owner approves DRIFT-CHECK. AC text unchanged.
- 2026-12-23: Changed by DRIFT-CHECK-AC03: FINDINGS-CLOSE-AC01 gets an And: a `drift_ac` finding closes when that AC's text changed since it was last reported.
- 2026-12-23: Amended by FIX-FIRST-AC01: FINDINGS-CLOSE-AC01: a finding kept open as `file unchanged` closes on a fixed claim confirmed by a full two-lens review at a newer commit. Applies only through `specone amend` after the owner approves FIX-FIRST. AC text unchanged.
- 2026-12-23: FINDINGS-CLOSE-AC01 amended: DRIFT-CHECK-AC03: an unreported drift_ac finding also closes when that AC's text changed since it was last reported.
- 2026-12-23: Changed by FIX-FIRST-AC01: FINDINGS-CLOSE-AC01 gets an And: an unchanged-file finding closes on a fixed claim confirmed by a full two-lens review at a newer commit.
- 2026-12-23: FINDINGS-CLOSE-AC04 amended: WAIVE-ONE: findings accept removed; old accepted findings read as waived
- 2026-12-23: FINDINGS-CLOSE-AC04 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-findings-close.md.
