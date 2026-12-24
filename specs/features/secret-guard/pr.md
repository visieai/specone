feat(SECRET-GUARD): The AI cannot read or change secret files

## What changed

- AC03's one-second limit is replaced by a check that the hook does no waiting work, so a busy machine cannot fail it (owner decision 2026-12-23; test-only).
- AC01, AC03 and AC04 follow SECRET-LIST: path and folder patterns, `[secrets] files` in `.specone/config.toml`, and the hook reading that file (also another project's, to allow an edit that leaves `[secrets]` unchanged).
- Fixes: the hook's glob check stays linear on an unclosed `[`; curl form suffixes and Grep glob lists that name a secret file are refused; link lookup by folder.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SECRET-GUARD-AC01 | File tools refused on secret files | plugin/cli/tests/test_guard.py, plugin/cli/tests/test_secret_list.py |
| SECRET-GUARD-AC02 | Searches and shell commands that name a secret file are refused | plugin/cli/tests/test_guard.py, plugin/cli/tests/test_guard_audit.py, plugin/cli/tests/test_secret_list.py |
| SECRET-GUARD-AC03 | Everything else is allowed and the hook never breaks a session | plugin/cli/tests/test_fast_start.py, plugin/cli/tests/test_fix_batch_five.py, plugin/cli/tests/test_guard.py, plugin/cli/tests/test_guard_audit.py, plugin/cli/tests/test_guard_gaps.py, plugin/cli/tests/test_guard_round_three.py |
| SECRET-GUARD-AC04 | init adds the deny rules for Claude Code | plugin/cli/tests/test_init.py |
| SECRET-GUARD-AC05 | The plugin ships the hook | plugin/cli/tests/test_guard.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make check` | 2 | 2026-12-22T19:34:10Z |
| green (last) | `make check` | 0 | 2026-12-23T10:32:51Z |

Verify: `make check` passed (exit 0) at 2026-12-24T01:04:04Z.

## Review

Review: 8 findings; by severity: blocker 0, major 2, minor 6, nit 0; by lens: security 6, spec-compliance 2; open 1, fixed 7, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-secret-guard.md](changes/2026-12-24-secret-guard.md)
