# Match recorded runs by a hash of the raw command

**Triage 2026-12-12 (v0.21.0 plan in `docs/PROGRESS.md`):** Part 1 (`command_sha256`) goes into v0.21.0 as PROOF-SCOPE; part 2 (flags) is a feature, frozen.

**Closed 2026-12-20 (proposals audit). Item 1 shipped (RUN-HASH, v0.21.0, `command_sha256`). Item 2 (`testrun --check/--test`) is a frozen idea in PROGRESS.**

**Earlier status (closed, see the line above): proposed 2026-12-06; waits for the owner (D0034).** Source:
VERIFY-CHECK review findings F4 and F5, accepted by the owner for that spec
with this proposal as the follow-up.

## Problem

1. **Masked matching (F4, CWE-697).** `specone testrun` stores each run's
   command with secret-looking values masked (CLI-WORKFLOW-AC04). The done
   guard then matches the configured test (`configured_tests`,
   `workflow.py:449-453`) and the app's `check` (`_check_problems`) against
   those masked strings. A masked unquoted value covers everything up to the
   next space, so when a command contains an assignment to a name like
   `TOKEN=...`, a different command can mask to the same text and count as
   the configured one.
2. **Quoting through the agent's shell (F5, CWE-78).** The verify skill has
   the agent pass the command as `--cmd "<check>"`. A value with `$`,
   backticks or `"` is expanded by the agent's own shell before `testrun`
   receives it, so part of it can run outside the recorded run and its
   timeout.

Both need a command that relies on these characters or on a secret in the
command line; specone's own values do not. Low risk, but the proof should not
rest on text that can collide.

## Proposal

1. Each run record also stores `command_sha256`, a SHA-256 of the raw
   command before masking. The done guard matches the test command and
   `check` on that hash; the masked text stays for display. Old runs without
   the hash keep the masked match.
2. `specone testrun <id> --phase verify --check` runs the app's configured
   `check` itself (and `--test` the configured test), so the agent never
   copies the command through its shell. The verify skill uses the flags.

Changes: CLI-WORKFLOW-AC04 (run record), CLI-WORKFLOW-AC03 and
VERIFY-CHECK-AC03 (matching), VERIFY-CHECK-AC02 and SKILL-VERIFY (skill text).

## Decision needed

Approve, change or drop.
