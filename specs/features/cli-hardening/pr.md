feat(CLI-HARDENING): CLI hardening amended for the v0.32 input and CI changes

## What changed

- Amended only in v0.32 (first done in v0.21, change note `changes/2026-12-13-cli-hardening.md`); this note covers the v0.32 changes.
- AC01 (AUDIT-INPUTS): `audit --sarif` refuses a folder, a path under a file and `-`; an existing file is overwritten only when it is a specone SARIF report.
- AC02 (WAIVE-ONE): `findings accept` is removed; an old `accepted` record is still checked when read.
- AC06 (INPUT-ROBUST, WAIVE-ONE): every command that takes one spec ID refuses a duplicate ID, read-only commands included.
- AC09 (CI-SPEED-AC01): the `os-tests` steps run unless the event is `pull_request`; there is no `changes` job.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-HARDENING-AC01 | audit --sarif never overwrites a specone file | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC02 | Damaged specone files give a clean error | plugin/cli/tests/test_cli_hardening.py, plugin/cli/tests/test_hardening.py, plugin/cli/tests/test_skill_review.py |
| CLI-HARDENING-AC03 | Numbers stay finite and capped | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC04 | Bounded reads | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC05 | One-line values in new specs | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC06 | Duplicate spec IDs are refused | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC07 | The config test line lands in its table | plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC08 | Stored run output holds no local paths | plugin/cli/tests/test_clean_run.py, plugin/cli/tests/test_cli_hardening.py, plugin/cli/tests/test_skill_verify.py, plugin/cli/tests/test_workflow.py |
| CLI-HARDENING-AC09 | CI runs the OS tests unless the event is a pull request | plugin/cli/tests/test_ci_hygiene.py |
| CLI-HARDENING-AC10 | Tests copy the tracked files | plugin/cli/tests/git_support.py, plugin/cli/tests/test_cli_hardening.py |
| CLI-HARDENING-AC11 | The Go version is checked | plugin/cli/tests/test_cli_hardening.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-13T05:29:05Z |
| green | `make -C ../.. test-spec SPEC=CLI-HARDENING` | 0 | 2026-12-23T16:36:55Z |

The red run is from the original v0.21 build; v0.32 rebuilt after each amend with green runs only.

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-cli-hardening.md](changes/2026-12-24-cli-hardening.md)
