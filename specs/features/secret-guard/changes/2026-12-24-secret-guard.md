# Change note: The AI cannot read or change secret files (SECRET-GUARD)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/secret-guard/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: 8 findings; by severity: blocker 0, major 2, minor 6, nit 0; by lens: security 6, spec-compliance 2; open 1, fixed 7, waived 0.

## What changed

- AC03's one-second limit is replaced by a check that the hook does no waiting work, so a busy machine cannot fail it (owner decision 2026-12-23; test-only).
- AC01, AC03 and AC04 follow SECRET-LIST: path and folder patterns, `[secrets] files` in `.specone/config.toml`, and the hook reading that file (also another project's, to allow an edit that leaves `[secrets]` unchanged).
- Fixes: the hook's glob check stays linear on an unclosed `[`; curl form suffixes and Grep glob lists that name a secret file are refused; link lookup by folder.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SECRET-GUARD-AC01 | changed | plugin/cli/tests/test_guard.py, plugin/cli/tests/test_secret_list.py |
| SECRET-GUARD-AC02 | unchanged | plugin/cli/tests/test_guard.py, plugin/cli/tests/test_guard_audit.py, plugin/cli/tests/test_secret_list.py |
| SECRET-GUARD-AC03 | changed | plugin/cli/tests/test_fast_start.py, plugin/cli/tests/test_fix_batch_five.py, plugin/cli/tests/test_guard.py, plugin/cli/tests/test_guard_audit.py, plugin/cli/tests/test_guard_gaps.py, plugin/cli/tests/test_guard_round_three.py |
| SECRET-GUARD-AC04 | changed | plugin/cli/tests/test_init.py |
| SECRET-GUARD-AC05 | unchanged | plugin/cli/tests/test_guard.py |

## Decisions made during the work

- Owner decision 2026-12-23: timing checks must not fail on a busy machine.
- SECRET-LIST (owner scope 2026-12-23) and the owner's SECRET-LIST F15 decision amended AC01, AC03 and AC04.
- No waivers and no forced moves.

## Follow-ups

- F8 (minor, ac03-other-config-read-not-in-spec) stays open in `review.sarif`; AC03 now names that read.
