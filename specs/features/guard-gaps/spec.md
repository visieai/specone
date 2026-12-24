---
id: GUARD-GAPS
title: Close the --force and human-only guard gaps from the FIX-BATCH-FOUR review
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/guard.py, plugin/skills/help/SKILL.md, plugin/cli/src/specone/templates/skills/specone-help/SKILL.md]
test: make -C ../.. test
tests: [plugin/cli/tests/test_guard_gaps.py]
depends_on: [FIX-BATCH-FOUR, HUMAN-ONLY, DESC-TRIM, CODEX-COMMAND-DISCOVERY, SECRET-GUARD]
last_reviewed: 2026-12-24
---

# Close the --force and human-only guard gaps from the FIX-BATCH-FOUR review

## Purpose

The FIX-BATCH-FOUR review left four open items, which the owner chose to
fix in v0.30.0 (D0057):

- **F3:** FIX-BATCH-FOUR-AC07 refuses `--force` only after a known wrapper.
  `eval specone state set A done --force`, `stdbuf -oL specone ...` and
  `flock x specone ...` get through, where the old guard refused them.
- **F1:** `python3 -Rm specone ... --force` gets through, because `-R` is not
  in the joined-flag rule.
- **F7:** `python3 -Imspecone approve A` is not found as a human-only
  command.
- **F6:** the FIX-BATCH-FOUR-AC01 test for `done` calls the claim code
  directly, not the real move.

The help skill's description also carries a Codex-only sentence that Claude
Code loads in every session.

## Users and scenarios

- An agent cannot force a state move by putting an unusual prefix before
  `specone`.
- An agent cannot run `approve` through `python -Imspecone`.
- Claude Code users stop paying tokens for Codex-only help text.

## Requirements

- When `specone`, followed by one of its own command names, comes before
  `--force` in a simple command, the system shall refuse the command.
- When a human-only command or `--force` is started through
  `python -m specone` with joined short flags, the system shall refuse the
  command.
- When a tool loads the help skill, the system shall show a description that names no other tool.

## Glossary

- **Simple command**: one command of a shell line, split at `;`, `&`, `&&`,
  `||`, `|`, newlines, subshells, `$(...)` and backticks, as the guard
  splits it today (HUMAN-ONLY).
- **Command name**: a name registered in the CLI's top-level subparsers
  (`state`, `approve`, `findings`, `lane`, ...); the guard takes the list
  from the parser, so a new command is covered with no guard change.
- **Global flags**: the options `specone` takes before its command name
  (`--root <dir>`, `--json`).
- **Joined short flags**: Python options written as one word, such as `-Im`
  or `-Imspecone`.

## Acceptance criteria

### GUARD-GAPS-AC01: --force behind any prefix is refused

- **Given** the command guard hook
- **When** a simple command has a word whose last path part is `specone`,
  then, after any global flags, a command name, and `--force` (or
  `--force=...`) comes after them
- **Then** the guard refuses it, whatever comes before the `specone` word;
  for example `eval specone state set A done --force`,
  `eval specone --root . state set A done --force`,
  `stdbuf -oL specone state set A done --force`,
  `flock x specone state set A done --force` and
  `uv --directory x run specone state set A done --force` are refused
- **And** a `-h` or `--help` after the `specone` word and before `--force`
  lets the command through, whatever the prefix (`specone --help --force`,
  `eval specone state set --help --force`)
- **And** `git -C ../specone push --force`, `rm -rf build/specone --force`
  and `echo specone --force` are still allowed, and every FIX-BATCH-FOUR-AC07
  example keeps its result

### GUARD-GAPS-AC02: Joined Python flags before -m are read

- **Given** the command guard hook
- **When** a command starts Python with `-m` joined to any of Python's
  short flags that take no value (`b`, `B`, `d`, `E`, `h`, `i`, `I`, `O`,
  `P`, `q`, `R`, `s`, `S`, `u`, `v`, `V`, `x`), with the module joined or
  separate: `python3 -Imspecone approve A`, `python3 -Im specone approve A`,
  `python3 -Rmspecone state set A done --force`,
  `python3 -IRm specone findings waive A F1 --reason -`
- **Then** it is read as `python -m specone`: the human-only command or
  the `--force` is refused, with the same message as for `specone approve`
  or `specone ... --force`

### GUARD-GAPS-AC03: The help description names no other tool

- **Given** the `help` skill and its portable copy
- **When** a tool reads their front matter
- **Then** the `description` of both copies is exactly `List Specone's main
  commands. Use when the user asks what Specone can do or asks to see all
  CLI commands.` (WAIVE-ONE-AC06);
  the body still tells Codex to show the full CLI inventory when the user
  asks for all commands (CODEX-COMMAND-DISCOVERY-AC01 and AC02 unchanged)

## Constraints and non-goals

- Amends, with the owner's approval of this spec (D0034, D0057):
  FIX-BATCH-FOUR-AC07 ("refuses only when", now also AC01's rule); the
  HUMAN-ONLY constraint that `eval` is not caught (narrowed to `eval` of a
  variable or built text, such as `eval "$cmd"`); and the DESC-TRIM
  constraint that the six user commands keep their descriptions (`help`
  only). Each gets a History line.
- Text inside one quoted word is not read as a command:
  `sh -c 'specone state set A done --force'` and
  `echo "specone state set A done --force"` are let through (best effort,
  HUMAN-ONLY). `python3 -m specone.__main__ ...` and other submodule forms
  were not caught here; GUARD-GAPS-TWO now catches them.
- A path whose last part is `specone`, followed by a word that is also a
  command name (`mv build/specone state --force`), may be refused; the agent
  can reword it.
- A 64,000-character command of repeated `eval specone state ` words with
  `--force` at the end is decided within the hook's time limit
  (SECRET-GUARD-AC03); the guard stays one linear pass over the words.
- The FIX-BATCH-FOUR-AC01 test for `done` runs the real
  `specone state set <ID> done` move from another folder (review F6); this
  adds a test, not a behavior.
- No new dependency.

## Spec review

- 2026-12-20: 10 findings applied (global flags, help forms, the HUMAN-ONLY
  `eval` constraint, quoted text and submodules as non-goals, a path
  followed by a command name, the command-name list from the parser, a
  timing check, AC02 merged into the joined-flags AC, CODEX-COMMAND-DISCOVERY,
  the simple-command split). Questions answered by the standard choice:
  `sh -c` stays best effort; both help copies get the same description.

## History

- 2026-12-20: Draft, from the FIX-BATCH-FOUR review (F1, F3, F6, F7) and
  the plugin revalidation (help description), owner choice "Everything".
- 2026-12-21: Done (full lane); change note changes/2026-12-21-guard-gaps.md.
- 2026-12-21: Review F2 (brace expansion and escaped `$'...'`) closed by FIX-BATCH-FIVE-AC01; the CLI word of AC01 widened to the Windows launcher names by FIX-BATCH-FIVE-AC02. AC text unchanged.
- 2026-12-23: GUARD-GAPS-TWO (draft) removes the non-goal that `python3 -m specone.__main__ ...` and other submodule forms are not caught (GUARD-GAPS-TWO-AC01); this text changes only through `specone amend` and the owner's approval once GUARD-GAPS-TWO is approved.
- 2026-12-23: The constraint that `python3 -m specone.__main__ ...` and other submodule forms are not caught is lifted by GUARD-GAPS-TWO-AC01 (owner approval of GUARD-GAPS-TWO, D0034): they are refused like `python -m specone`.
- 2026-12-23: GUARD-GAPS-AC03 amended: WAIVE-ONE: help lists commands only; its description no longer says what to do next
- 2026-12-23: GUARD-GAPS-AC03 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-guard-gaps.md.
