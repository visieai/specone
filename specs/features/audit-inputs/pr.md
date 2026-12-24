fix(AUDIT-INPUTS): Audit reads every input it is given and reports it safely

## What changed

`specone audit` now reads every input it is given and reports it safely. An npm alias is checked under its real package name (also from `npm-shrinkwrap.json` and `bun.lock`). Included requirements files (`-r`) are read, or named when they cannot be read; an include on the secret list is never read and makes the app private. URL and VCS requirement lines are listed, shown as `<URL>`, not dropped. A `--sarif` path that is a folder or a file specone did not write is refused before any network call. The `--issue` text never passes 60,000 characters. A missing `[[apps]]` folder gives a warning. Text output keeps each item on one line. Go module upgrades keep their `v`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| AUDIT-INPUTS-AC01 | An npm alias is checked under its real name | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC02 | Included requirements files are read or named | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC03 | URL and VCS requirement lines are listed, not dropped | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC04 | A bad `--sarif` path is refused before any network call | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC05 | `--sarif` overwrites only a report specone wrote | `plugin/cli/tests/test_audit_inputs.py`, `plugin/cli/tests/test_cli_hardening.py` |
| AUDIT-INPUTS-AC06 | The issue text never passes 60,000 characters | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC07 | A missing `[[apps]]` folder gives a warning | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC08 | Text output keeps each item on one line | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC09 | Go module upgrades keep the `v` | `plugin/cli/tests/test_audit_inputs.py`, `plugin/cli/tests/test_go_audit.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=AUDIT-INPUTS` | 2 | 2026-12-23T00:56:26Z |
| green | `make -C ../.. test-spec SPEC=AUDIT-INPUTS` | 0 | 2026-12-23T17:56:46Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-audit-inputs.md](changes/2026-12-24-audit-inputs.md)
