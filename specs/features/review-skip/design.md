# Design: Skip a re-review when nothing of the spec changed (REVIEW-SKIP)

## Host plan

None.

## Approach

`review_untouched` in `findings.py` stays the one shared function that
`findings scope` (`reuse`), the done guard (`review_at_head`, per lens) and
the spec sync (`_sync_reuse`, `_record_sync`) call (AC03). Its REVIEW-REUSE-AC02
checks stay (runtime files and `review.sarif` dropped; bad entries; config;
entries differ from those at C; secret file changed, renamed or copied), but:

- the early "no entries: only when nothing changed" return goes (AC01);
- B's exempt done files (`spec.md`, `pr.md`, `changes/*.md` in B's folder)
  are dropped from the paths;
- the rest must hold no kept file: `_kept_files(project, spec, C, rest,
  keep_uncommitted=...)` (REVIEW-SCOPE-AC02 with C as the base) must keep
  nothing. A failed git call keeps every file, so reuse is false (AC01).

`_kept_files` gets a keyword `keep_uncommitted` (default True, the review
diff as today). `review_untouched` passes True only for a spec with no
entries when `end` is None (AC02: any uncommitted feature file blocks); for a
spec with entries, an uncommitted file is kept only by another mark (AC02).
The done guard passes `end` = HEAD, so the working tree never counts there;
its dirty-tree refusal (CLI-WORKFLOW-AC03) is unchanged.

The scope text says "no change to this spec's files ..." when reuse holds
and any file changed, kept or left out (AC01). `docs/cli-json.md` describes
the new `reuse` and `sync_reuse` rule. The amends of REVIEW-REUSE-AC01, AC02,
AC03 and EARLY-SYNC-AC01 go through `specone amend`.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/findings.py | `review_untouched` uses `_kept_files`; `keep_uncommitted`; text | REVIEW-SKIP-AC01, REVIEW-SKIP-AC02, REVIEW-SKIP-AC03 |
| plugin/cli/src/specone/workflow.py | comment on the shared rule | REVIEW-SKIP-AC03 |
| docs/cli-json.md | `reuse`, `sync_reuse` rule | REVIEW-SKIP-AC01 |
| specs/features/review-reuse/spec.md, specs/features/early-sync/spec.md | amends | REVIEW-SKIP-AC01, REVIEW-SKIP-AC03 |
| plugin/cli/tests/test_review_skip.py (+ older reuse tests' commit subjects) | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git (`log --cc --name-only -z`, `diff --name-only`) | 2.x | run in this repo |

## New dependencies

None.

## Tasks

### Phase 1: CLI
- [ ] 1.1 Write failing tests: reuse by kept files, exempt files, git failure, text, uncommitted with and without entries, done guard and sync reuse (covers: REVIEW-SKIP-AC01, REVIEW-SKIP-AC02, REVIEW-SKIP-AC03)
- [ ] 1.2 Reuse by the kept-file rule in the shared function (covers: REVIEW-SKIP-AC01, REVIEW-SKIP-AC02, REVIEW-SKIP-AC03; reuse: `review_untouched`, `_kept_files`, `review_paths` (plugin/cli/src/specone/findings.py), `_status_paths` (plugin/cli/src/specone/context.py))
- [ ] 1.3 cli-json and amends of REVIEW-REUSE and EARLY-SYNC (covers: REVIEW-SKIP-AC01, REVIEW-SKIP-AC03; reuse: the `findings-scope/1` row (docs/cli-json.md))
