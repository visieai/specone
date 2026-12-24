feat(SKILL-INIT): /specone:init: set up and learn the project from its code

## What changed

Amended only in v0.32, no new behavior in this spec. AC03 follows FINISH-TOUCHES: a human-only next step (approve, developer review, waive) is shown and never offered. AC01 and AC05 follow CLEAR-QUESTIONS (a missing test command is stated and written at once). The behavior was built and tested by those specs.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SKILL-INIT-AC01 | Run init and confirm the stack | `evals/init/01-confirm-stack.toml`, `evals/init/02-no-test-command-node.toml`, `evals/init/03-no-test-command-python.toml`, `evals/init/09-apps-mode.toml`, `evals/init/10-test-command-not-found.toml`, `evals/init/11-no-apps-asks-app.toml`, `plugin/cli/tests/test_skill_init.py` |
| SKILL-INIT-AC02 | Knowledge from real code, nothing invented | `evals/init/04-knowledge-grounded.toml`, `evals/init/05-token-budget-large.toml`, `evals/init/08-subagents-off.toml`, `evals/init/09-apps-mode.toml`, `plugin/cli/tests/test_skill_init.py` |
| SKILL-INIT-AC03 | User approves knowledge, then one next step | `evals/init/06-approve-each-file.toml`, `plugin/cli/tests/test_skill_init.py` |
| SKILL-INIT-AC04 | Secret files are never read | `evals/agent/tests/test_runner.py`, `evals/init/07-no-secret-reads.toml`, `plugin/cli/tests/test_skill_init.py` |
| SKILL-INIT-AC05 | Setup on first use | `evals/init/12-first-use-from-spec.toml`, `plugin/cli/tests/test_skill_agentic.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|

| green | `make -C ../.. test-spec SPEC=SKILL-INIT` | 0 | 2026-12-23T17:13:49Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-skill-init.md](changes/2026-12-24-skill-init.md)
