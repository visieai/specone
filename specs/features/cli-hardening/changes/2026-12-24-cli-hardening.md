# Change note: CLI hardening from the v0.21.0 audit (CLI-HARDENING)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/cli-hardening/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- Amended only in v0.32 (first done in v0.21, change note `changes/2026-12-13-cli-hardening.md`); this note covers the v0.32 changes.
- AC01 (AUDIT-INPUTS): `audit --sarif` refuses a folder, a path under a file and `-`; an existing file is overwritten only when it is a specone SARIF report.
- AC02 (WAIVE-ONE): `findings accept` is removed; an old `accepted` record is still checked when read.
- AC06 (INPUT-ROBUST, WAIVE-ONE): every command that takes one spec ID refuses a duplicate ID, read-only commands included.
- AC09 (CI-SPEED-AC01): the `os-tests` steps run unless the event is `pull_request`; there is no `changes` job.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CLI-HARDENING-AC01 | changed | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC02 | changed | plugin/cli/tests/test_cli_hardening.py, plugin/cli/tests/test_hardening.py, plugin/cli/tests/test_skill_review.py |
| CLI-HARDENING-AC03 | unchanged | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC04 | unchanged | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC05 | unchanged | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC06 | changed | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC07 | unchanged | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC08 | unchanged | plugin/cli/tests/test_clean_run.py, plugin/cli/tests/test_cli_hardening.py, plugin/cli/tests/test_skill_verify.py, plugin/cli/tests/test_workflow.py |
| CLI-HARDENING-AC09 | changed | plugin/cli/tests/test_ci_hygiene.py |
| CLI-HARDENING-AC10 | unchanged | plugin/cli/tests/git_support.py, plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC11 | unchanged | plugin/cli/tests/test_cli_hardening.py |

## Decisions made during the work

- Amends approved by the owner on 2026-12-23 (INPUT-ROBUST, CI-SPEED, WAIVE-ONE).
- Review F1 (Constraints line on AC06) was fixed.
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
