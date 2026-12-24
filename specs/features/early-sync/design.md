# Design: The spec sync runs for each spec right after its green run (EARLY-SYNC)

## Host plan

None.

## Approach

`_scope` in `findings.py` gains two output fields. With `--full`, the
own-file part of the full diff is the diff of the shown files under the
spec's `code` and `tests` entries (`_entry_matcher`, as REVIEW-REUSE); the
spec's folder is never in the full diff (FULL-DIFF-AC02). A spec with no
entries, or a bad entry, hashes every shown file. `diff_sha256` is the
SHA-256 of that diff text (masked like the diff file), null when
`diff_file` is null or no own file changed. `sync_reuse` compares it and
`spec_ac_sha256` with `state.json` `last_sync`. Without `--full`,
`diff_sha256` is null and `sync_reuse` false. A new `--synced <sha>` option
(only with `--full`) rebuilds the scope and writes
`last_sync {diff_sha256, ac_sha256, commit, at}` through `update_state`
when the hash matches; else exit 1 and nothing written. The review skill
starts the sync agent in step 1 (rules in `findings.md` **Spec sync**, to
keep the route size budget); verify step 3 skips only on `sync_reuse`.
Rejected: hashing the whole full diff (another spec's commit on a shared
branch would force a new sync). Risk: route size budget (SKILL-TRIM), so the
detail lives in the parts files.

Amendment (owner decision 2026-12-22): no diff hash. `last_sync` is
`{commit, ac_sha256, at}`. `sync_reuse` (with `--full`) is true when its
`ac_sha256` equals `spec_ac_sha256` and `review_untouched` (REVIEW-REUSE's
shared function) holds for `review_paths` from its `commit` to the working
tree. The internal action `specone findings synced <ID>` writes `last_sync`
with `commit` = HEAD; it exits 1 with no commit or when the same rule finds
an uncommitted change in the spec's own files. `diff_sha256`,
`_own_diff_sha256`, `_record_sync` and `--synced` go; schemas,
`docs/cli-json.md` and the review and verify skills follow.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/findings.py` | `diff_sha256`, `sync_reuse`, `--synced` | EARLY-SYNC-AC01, EARLY-SYNC-AC02 |
| `docs/schemas/findings-scope-1.schema.json` | both fields | EARLY-SYNC-AC01 |
| `docs/schemas/state-1.schema.json` | `last_sync` | EARLY-SYNC-AC02 |
| `docs/cli-json.md` | `findings-scope/1` row | EARLY-SYNC-AC01, EARLY-SYNC-AC02 |
| `plugin/skills/review/SKILL.md`, `plugin/skills/review/findings.md` (+ portable copies) | sync after green | EARLY-SYNC-AC03 |
| `plugin/skills/verify/SKILL.md` (+ portable copy) | skip only on `sync_reuse`, record a clean sync | EARLY-SYNC-AC04 |
| `specs/features/{skill-verify,flow-trim,skill-review,full-diff,review-reuse}/spec.md` | History line for the amendment | EARLY-SYNC-AC03, EARLY-SYNC-AC04 |
| `plugin/cli/tests/test_flow_trim.py` | FLOW-TRIM-AC05 skip rule is now `sync_reuse` (amended) | EARLY-SYNC-AC04 |
| `plugin/cli/tests/test_early_sync.py` | New tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `hashlib.sha256` | stdlib 3.11 | already used by `spec_ac_sha256` (findings.py) |
| git `diff <base> -- <files>` | 2.x | already used by `_diff_text` (findings.py) |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for EARLY-SYNC-AC01 to AC04 (covers: EARLY-SYNC-AC01, EARLY-SYNC-AC02, EARLY-SYNC-AC03, EARLY-SYNC-AC04)
- [x] 1.2 `diff_sha256` and `sync_reuse` in `findings scope` plus schema (covers: EARLY-SYNC-AC01; reuse: `_entry_matcher`, `_diff_text`, `spec_ac_sha256` (plugin/cli/src/specone/findings.py))
- [x] 1.3 `--synced` records `last_sync` plus state schema (covers: EARLY-SYNC-AC02; reuse: `update_state` (plugin/cli/src/specone/state.py:708))
- [x] 1.4 Review skill runs the sync after green (covers: EARLY-SYNC-AC03; reuse: **Blocked and handoff** (plugin/skills/review/findings.md:42), **Mismatches** (plugin/skills/verify/failures.md:26))
- [x] 1.5 Verify skill reuses a clean sync (covers: EARLY-SYNC-AC04; reuse: verify step 3 spec sync (plugin/skills/verify/SKILL.md:111))
- [x] 1.6 `docs/cli-json.md` and History lines of the amended specs (covers: EARLY-SYNC-AC01, EARLY-SYNC-AC02, EARLY-SYNC-AC03, EARLY-SYNC-AC04; reuse: `findings-scope/1` row (docs/cli-json.md:52))
- [x] 2.1 Change the tests for amended AC01 to AC03 (and AC04's record call): commit-based `sync_reuse`, `findings synced` (covers: EARLY-SYNC-AC01, EARLY-SYNC-AC02, EARLY-SYNC-AC03, EARLY-SYNC-AC04; reuse: `SyncCase` (plugin/cli/tests/test_early_sync.py))
- [x] 2.2 `sync_reuse` from `last_sync.commit` by `review_untouched`; `findings synced`; drop `diff_sha256`, `_own_diff_sha256` and `--synced`; schemas and `docs/cli-json.md` (covers: EARLY-SYNC-AC01, EARLY-SYNC-AC02; reuse: `review_untouched`, `review_paths` (plugin/cli/src/specone/findings.py))
- [x] 2.3 Review and verify skills call `specone findings synced <ID> --json` (covers: EARLY-SYNC-AC03, EARLY-SYNC-AC04; reuse: **Spec sync** (plugin/skills/review/findings.md))
