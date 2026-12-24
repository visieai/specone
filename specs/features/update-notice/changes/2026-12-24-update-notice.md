# Change note: specone tells the user when a newer release is out (UPDATE-NOTICE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/update-notice/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

- Amended only in v0.32 (first done in v0.31, change note `changes/2026-12-22-update-notice.md`); this note covers the v0.32 change.
- AC03 (WAIVE-ONE-AC06): `specone help` lists commands only, so it no longer shows the update notice; `next` still shows it as one line and the next step is unchanged.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| UPDATE-NOTICE-AC01 | unchanged | plugin/cli/tests/test_update_notice.py |
| UPDATE-NOTICE-AC02 | unchanged | plugin/cli/tests/__init__.py, plugin/cli/tests/test_update_notice.py |
| UPDATE-NOTICE-AC03 | changed | plugin/cli/tests/test_update_notice.py, plugin/cli/tests/test_update_notice_skills.py |
| UPDATE-NOTICE-AC04 | unchanged | plugin/cli/tests/test_update_notice.py |

## Decisions made during the work

- Owner re-approved AC03 on 2026-12-23 (v0.32 next-step check).
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
