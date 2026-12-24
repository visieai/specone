feat(CLI-CORE): CLI core: version, launcher, JSON and exit codes

## What changed

- Baseline spec; this is its first change note and covers the v0.32 amendments only. The code changed under the specs named below.
- AC01 and AC02 (INPUT-ROBUST-AC07): `specone --version --json` and `specone --json` with no command print a `specone.version/1` document.
- AC04 (STATE-SIZE, FINISH-TOUCHES): text read from stdin gets the same 10,000-character limit and UTF-8 and control-character checks as inline text; the option list names `amend --note` and `audit waive --reason`.
- AC05 (COMMAND-CONSISTENCY-AC04, FINISH-TOUCHES-AC03): `specone --help` has three groups, "you use", "you decide" (`approve`) and "used by the skills"; `next` moves to the skills' group.
- A test checks that the old-Python launcher message goes to stderr with exit 2 (PLUGIN-BASE-AC02).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-CORE-AC01 | Version flag and launcher | plugin/cli/tests/test_cli_core.py, plugin/cli/tests/test_packaging.py, plugin/cli/tests/test_plugin_files.py |
| CLI-CORE-AC02 | Errors and exit codes | plugin/cli/tests/fake_command.py, plugin/cli/tests/support.py, plugin/cli/tests/test_cli_core.py |
| CLI-CORE-AC03 | Every JSON output names its schema | plugin/cli/tests/fake_command.py, plugin/cli/tests/schema_check.py, plugin/cli/tests/support.py, plugin/cli/tests/test_cli_core.py, plugin/cli/tests/test_skill_contract.py, plugin/cli/tests/test_trace.py, plugin/cli/tests/test_validate.py |
| CLI-CORE-AC04 | Free text from stdin | plugin/cli/tests/test_cli_core.py, plugin/cli/tests/test_skill_review16.py |
| CLI-CORE-AC05 | Help groups the commands | plugin/cli/tests/test_cli_core.py, plugin/cli/tests/test_skill_contract.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | none recorded (amended ACs only) | | |
| green (last) | `make -C ../.. test-spec SPEC=CLI-CORE` | 0 | 2026-12-23T17:13:43Z |

Verify: `make -C ../.. check` passed (exit 0).

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-cli-core.md](changes/2026-12-24-cli-core.md)
