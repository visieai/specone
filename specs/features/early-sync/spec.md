---
id: EARLY-SYNC
title: The spec sync runs for each spec right after its green run
status: draft
owner: akmamun
app: cli
code: []
tests: []
depends_on: [SKILL-REVIEW, SKILL-VERIFY, FULL-DIFF, FLOW-TRIM, CLI-FINDINGS, REVIEW-REUSE]
last_reviewed: 2026-12-22
---

# The spec sync runs for each spec right after its green run

## Purpose

The spec sync checks that the code does what the ACs say and nothing more. Today it runs only in the verify step (`plugin/skills/verify/SKILL.md` step 3). In a batch, verify comes last, so every mismatch shows up at the end. In the v0.31.0 batch the last verify round found 15 mismatches at once and reopened 13 specs. This spec moves the sync to the start of the review step, right after each spec's green run. So a mismatch is found while that spec is still being built. The CLI records a clean sync, and verify runs the sync again only when the spec's own files or its ACs changed since.

## Users and scenarios

- The owner builds a batch of specs: each mismatch is asked about in that spec's review step, not all at once at the end.
- A review fix changes the spec's code after a clean sync: verify runs the sync again on the new diff.
- Nothing in the spec's own files changed after a clean sync, even when other specs committed on the shared branch: verify skips the sync and its agent.

## Requirements

- When the review step starts for a spec, the system shall run the spec sync on the whole branch diff, unless a clean sync of the same own-file diff and ACs is recorded.
- When a sync finds no mismatch, the system shall record the hash of the spec's own-file diff and the hash of the spec's ACs.
- When verify reaches its spec sync and the recorded clean sync matches the current own-file diff and ACs, the system shall skip the sync and say so in one line.
- When the own-file diff or the ACs differ from the recorded clean sync, the system shall run the sync again.

## Acceptance criteria

### EARLY-SYNC-AC01: The full scope reports a reusable clean sync

- **Given** a spec on its branch and `specone findings scope <ID> --full --json`
- **When** it writes the full diff
- **Then** its result has `diff_sha256` and `sync_reuse`
- **And** `diff_sha256` is the SHA-256 of the part of the full diff in the spec's own files (see Glossary); it is null when `diff_file` is null or that part is empty
- **And** `sync_reuse` is true only when `state.json` has a `last_sync` whose `diff_sha256` equals this one and whose AC hash equals the spec's current AC hash
- **And** `sync_reuse` is false with no `last_sync`, with a null `diff_sha256`, after any change in the spec's own files, and after any AC change (an amend after a mismatch)
- **And** another spec's commit on a shared branch that touches none of the spec's own files keeps `sync_reuse` true
- **And** the result follows `docs/schemas/findings-scope-1.schema.json`, updated with both fields

### EARLY-SYNC-AC02: Only a clean sync of the current diff is recorded

- **Given** a sync that returned an empty `mismatches` list for a scope with `diff_sha256` `<sha>`
- **When** the skill runs `specone findings scope <ID> --full --synced <sha> --json`
- **Then** the CLI rebuilds the full diff and its `diff_sha256`
- **And** when that hash equals `<sha>`, it writes `last_sync` (`diff_sha256`, AC hash, `commit` = HEAD, `at`) into `state.json` and returns `sync_reuse` true
- **And** when the hash differs, the hash is null, or `<sha>` is not 64 hex characters, it exits 1 with a message naming the reason and writes nothing
- **And** `--synced` without `--full` exits 2 with a usage error naming both options and writes nothing; with `--base` or `--task` it follows FULL-DIFF-AC03
- **And** a sync with any mismatch records nothing, so the next sync runs again; `last_sync` follows `docs/schemas/state-1.schema.json`, updated with the field

### EARLY-SYNC-AC03: Review runs the sync right after green

- **Given** the review step of a spec in either lane: `plugin/skills/review/SKILL.md` and its portable copy (`plugin/cli/src/specone/templates/skills/specone-review/`)
- **When** step 1 runs and `specone findings scope <ID> --full --json` gives `sync_reuse` false
- **Then** a fresh read-only `specone:reviewer-spec-compliance` agent in sync mode starts, with only the spec path, the ACs and the full `diff_file`
- **And** it starts in the same message as the reviewers when they run, else alone; `reuse` true never skips the sync
- **And** with `sync_reuse` true no sync agent starts and the step says so in one line; without subagents the sync is done inline after the two lenses
- **And** when `--full` exits 1 (no base), no sync agent starts; the step says "spec sync deferred to verify: <error>" in one line and goes on, and verify handles the error as FULL-DIFF-AC03 says
- **And** only a returned empty `mismatches` list is clean and is recorded as in AC02; a sync agent that returns blocked, handoff or no `mismatches` list records nothing and follows **Blocked and handoff** in `plugin/skills/review/findings.md`
- **And** when `--synced` exits 1, the skill shows the reason in one line, records nothing and goes on; the sync is not repeated in this round, so the next review round or verify runs it again
- **And** each mismatch is the owner's choice as in **Mismatches** of `plugin/skills/verify/failures.md`, asked together with the review's own questions and recorded with `--step review`
- **And** the choices are: change the code (rework to `implementing`); change the spec (the current state, `reviewing` or `verifying`, moves to `spec_review` through `/specone:spec <ID>`); no answer (`blocked`)
- **And** a null `diff_file` is the mismatch "no code change found for the ACs", as in verify
- **And** when a round has both review fixes and mismatches, a "change the spec" answer wins: the spec reopens and the pending review fixes stay open findings
- **And** otherwise one move to `implementing` carries both, with the note `review fixes <ids>; spec sync: <refs>`
- **And** a mismatch at the same file and line as a blocker or major being fixed is not asked; the next round's sync checks it again

### EARLY-SYNC-AC04: Verify reuses a clean sync

- **Given** verify step 3 after every check passed
- **When** `specone findings scope <ID> --full --json` gives `sync_reuse` true
- **Then** verify starts no sync agent and says "spec sync reused (no change since the clean sync)" in one line
- **And** with `sync_reuse` false it runs the sync as before and, when the sync is clean, records it as in AC02
- **And** the skip rule on `reuse`, `base_from` and open spec-compliance findings is removed: `sync_reuse` is the only skip rule

## Constraints and non-goals

- Amends SKILL-VERIFY-AC02 (the sync may be reused), FLOW-TRIM-AC05 (its skip rule is replaced by `sync_reuse`), SKILL-REVIEW-AC01 (review also starts the sync agent), FULL-DIFF-AC04 (verify reads `sync_reuse`) and the REVIEW-REUSE Constraints line on the verify sync skip; each gets a History line.
- Own files use the same file rule as REVIEW-REUSE-AC01: the spec's `code` and `tests` entries and its own folder. A spec with no `code` and no `tests` hashes the whole full diff, as REVIEW-REUSE does for reuse. Reason: another spec's commit on a shared branch must not force every spec to sync again in verify.
- Not covered: a change in a file the spec depends on but does not list. The sync agent still reads the whole full diff; the batch reviews cover that gap.
- Agent calls: one sync agent per review round whose own-file diff or ACs changed, and none in verify when nothing changed after it. A spec with a clean first review and no fixes uses one sync agent, as today; the agent moves earlier, it is not added.
- The sync runs in parallel in every review round, also one that auto-fixes blockers or majors, so there is no extra wait. The cost is one more sync agent per fix round, because the fixes change the diff.
- Only an AC or test change clears `sync_reuse`; edits to other sections do not, because the sync compares the diff with the ACs only.
- After an upgrade, a spec with no `last_sync` syncs once in its next review or verify.
- The sync still runs only after a green run: review comes after green, and verify runs it only after every check passed.
- `--synced` is an option of an existing internal command, not a new user command. No new dependency.
- Not covered: the sync does not judge test quality or security (the review lenses do); the batch's final review (v0.32 plan E4) is unchanged.

## Glossary

- **Spec sync**: the check that the whole branch diff does what the ACs say and nothing they do not say. It is the spec-compliance agent's sync mode, which lists only mismatches.
- **Clean sync**: a spec sync that returned an empty mismatches list.
- **Full diff**: the whole-branch diff from `specone findings scope --full`, without secret files (FULL-DIFF).
- **Own files**: the files under the spec's `code` and `tests` entries and in the spec's folder.
- **AC hash**: the SHA-256 of the spec's AC section and its tests, as `last_review` stores it (`spec_ac_sha256`).
- **Lane**: the full or quick build path of a spec.
- **Green run**: the recorded passing test run after the code is written.
- **state.json**: the spec's state file that the CLI writes.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item F1).
- 2026-12-22: Spec review applied: hash covers only the spec's own files, failure paths of the sync, order with review fixes, `--synced` usage.
