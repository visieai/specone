# Change note: Audit reads every input it is given and reports it safely (AUDIT-INPUTS)

- Type: fix
- Date: 2026-12-24
- Spec: `specs/features/audit-inputs/spec.md`
- Commit range: 3eca7329..47aba24a
- Review: no findings.

## What changed

`specone audit` now reads every input it is given and reports it safely. An npm alias is checked under its real package name (also from `npm-shrinkwrap.json` and `bun.lock`). Included requirements files (`-r`) are read, or named when they cannot be read; an include on the secret list is never read and makes the app private. URL and VCS requirement lines are listed, shown as `<URL>`, not dropped. A `--sarif` path that is a folder or a file specone did not write is refused before any network call. The `--issue` text never passes 60,000 characters. A missing `[[apps]]` folder gives a warning. Text output keeps each item on one line. Go module upgrades keep their `v`.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| AUDIT-INPUTS-AC01 | new | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC02 | new | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC03 | new | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC04 | new | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC05 | new | `plugin/cli/tests/test_audit_inputs.py`, `plugin/cli/tests/test_cli_hardening.py` |
| AUDIT-INPUTS-AC06 | new | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC07 | new | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC08 | new | `plugin/cli/tests/test_audit_inputs.py` |
| AUDIT-INPUTS-AC09 | new | `plugin/cli/tests/test_audit_inputs.py`, `plugin/cli/tests/test_go_audit.py` |

## Decisions made during the work

- Waivers: none.
- Owner accepted the recommended answers to the two open questions (2026-12-23).
- AC01 amended by MORE-LOCKFILES and AC02 amended by the owner (secret-named includes count as unreadable), both 2026-12-23.
- An included requirements file that cannot be read counts as private (fail closed), fixed test-first during the review.

## Follow-ups

- None.
