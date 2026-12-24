---
id: GUARD-GAPS-TWO
title: Close the guard gaps from the v0.31 command check
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/guard.py, docs/cli-json.md, docs/schemas/guard-1.schema.json]
test: make -C ../.. test
tests: [plugin/cli/tests/test_guard_gaps_two.py]
depends_on: [HUMAN-ONLY, GUARD-GAPS, FIX-BATCH-FIVE, SECRET-GUARD]
last_reviewed: 2026-12-24
---

# Close the guard gaps from the v0.31 command check

## Purpose

The v0.31 command check found three gaps in the PreToolUse guard
(`specone guard`). An agent can run `python3 -m specone.__main__ approve A`,
because only the module name `specone` is read. An agent can write
`specs/features/login/STATE.JSON`, which on macOS and Windows is the same
file as `state.json`, and it can write a proof file with `dd of=`,
`truncate`, `ln -sf`, `rsync` or `git mv`. And `specone guard --json`
prints two JSON documents when it refuses a call. This fix closes all
three.

## Users and scenarios

- An agent cannot approve, waive, accept or force by naming the CLI's
  `__main__` module.
- An agent cannot rewrite a spec's `state.json` or `review.sarif` by
  changing the letter case or by using another file-writing tool.
- A script that runs `specone guard --json` gets exactly one JSON document.

## Requirements

- When a Bash call runs the CLI through a `specone` module or the
  package's `__main__.py` with a human-only command or `--force`, the
  system shall refuse it as it refuses `python -m specone`.
- When a tool call writes a proof file under any letter case, or a Bash
  call writes one with `dd`, `truncate`, `ln`, `rsync` or `git mv`, the
  system shall refuse it.
- When `specone guard --json` runs, the system shall print exactly one
  JSON document.

## Acceptance criteria

### GUARD-GAPS-TWO-AC01: Every module form that runs the CLI is read as specone

- **Given** the command guard hook
- **When** a Bash call starts Python with `-m` and a module named `specone`
  or `specone.<anything>` (`specone.__main__`, `specone.cli`), separate or
  joined to Python's short flags as in GUARD-GAPS-AC02
  (`python3 -m specone.__main__ approve A`,
  `python3 -Imspecone.__main__ findings waive A F1 --reason -`,
  `python3 -m specone.__main__ state set A done --force --note -`), or runs a
  file whose last two path parts are `specone/__main__.py` in any letter
  case (`python3 plugin/cli/src/specone/__main__.py approve A`), whatever
  prefix comes before Python (`eval`, `stdbuf -oL`, the wrappers of
  GUARD-GAPS-AC01)
- **Then** it is read as `python -m specone`: the human-only command or the
  `--force` is refused with the same message as for `specone approve` or
  `specone ... --force`
- **And** `python3 -m specone.__main__ --version`,
  `python3 -m specone.__main__ approve --help`, `python3 -m specone_review.cli`
  and `python3 -m speconex approve` are allowed

### GUARD-GAPS-TWO-AC02: Proof-file names match in any letter case

- **Given** the command guard hook and a spec folder `specs/features/login/`
- **When** an Edit, Write, MultiEdit or NotebookEdit call, or a Bash write
  that HUMAN-ONLY-AC06 lists, names `state.json` or `review.sarif` in any
  letter case (`specs/features/login/STATE.JSON`,
  `echo x > specs/features/login/State.Json`,
  `rm Specs/features/login/Review.Sarif`)
- **Then** the hook denies it with the HUMAN-ONLY-AC06 reason; the
  `specs` folder name is also matched in any letter case
- **And** reading these files in any case (`cat specs/features/login/STATE.JSON`)
  and a file named `state.json.bak` or `my-state.json` are allowed

### GUARD-GAPS-TWO-AC03: More file-writing tools are refused on proof files

- **Given** the command guard hook
- **When** a Bash call writes a proof file with `dd` (`of=<file>`),
  `truncate` (a file argument), `ln` (the link target, with or without
  `-s` and `-f`), `rsync` (the destination) or `git mv` (the destination),
  where a destination or link target that is a folder (a trailing `/`,
  `-t <folder>` for `ln`, or the current folder for `ln` with one file
  argument) counts for each source whose name is a proof file, as for
  `cp` today; for example
  `dd if=/tmp/x of=specs/features/login/state.json`,
  `truncate -s 0 specs/features/login/review.sarif`,
  `ln -sf /tmp/x specs/features/login/state.json`,
  `rsync /tmp/state.json specs/features/login/`,
  `git mv old.json specs/features/login/state.json`
- **Then** the hook denies it with the HUMAN-ONLY-AC06 reason
- **And** the same tools on other files (`dd if=specs/features/login/state.json of=/tmp/x`,
  `rsync specs/features/login/state.json /tmp/`, `git mv a.md b.md`) are
  allowed

### GUARD-GAPS-TWO-AC04: guard --json prints one document

- **Given** a hook payload on stdin
- **When** `specone guard --json` runs, for a call that is refused, one
  that is allowed, and stdin that is empty or not a valid payload
- **Then** stdout holds exactly one JSON document that passes
  `guard-1.schema.json`: `{"schema": "specone.guard/1", "ok": true,
  "decision": <the hook's deny object>}` for a refused call and
  `"decision": null` for an allowed one; the exit code is 0 in both cases
- **And** `specone guard` without flags (the hook's own call) still prints
  only the deny object for a refused call and nothing for an allowed one
  (SECRET-GUARD-AC03 unchanged)

## Expected outcome

- Measure: the three command-check repros (the module form, the upper-case
  proof file, the five extra tools) are refused, and `specone guard --json`
  output parses as one JSON document; each is a test that fails before the
  fix and passes after it. The existing guard tests (`test_guard*.py`)
  still pass unchanged.

## Constraints and non-goals

- Amends, with the owner's approval of this spec (D0034):
  HUMAN-ONLY-AC01 (the module form: `-m specone` widened to
  `specone.<anything>` and the package's `__main__.py`), HUMAN-ONLY-AC06
  (any letter case; `dd`, `truncate`, `ln`, `rsync`, `git mv` added), and
  the GUARD-GAPS constraint that `python3 -m specone.__main__ ...` and other
  submodule forms are not caught. Each gets a History line; the AC text
  changes through `specone amend` after approval.
- `rsync` of a whole folder (`rsync -a src/ specs/features/login/`) is not
  caught: the guard cannot see the file names inside the source folder.
- Letter case is ignored on every system, not only on case-insensitive
  filesystems: the guard reads only the hook input and never probes the
  filesystem's case rule (SECRET-GUARD-AC03), and a Linux file named
  `STATE.JSON` beside a `spec.md` is rare; refusing it is harmless.
- Best effort, as in HUMAN-ONLY: a script that writes the file itself,
  `python3 -c "..."`, or `runpy` text inside a quoted word is not caught.
  Claude Code's permission rules and sandbox are the hard boundary.
- The guard stays one linear pass and decides a 64,000-character command
  within the hook's time limit (GUARD-GAPS); the long-command fallback
  also matches proof-file names in any case.
- The `decision` field is optional in `guard-1.schema.json`, a
  non-breaking change; `docs/cli-json.md` says what `--json` prints.
- Scope in `guard.py`: only the human-only module forms (AC01), proof-file
  letter case (AC02), the extra write tools (AC03) and `--json` (AC04).
  Secret-file rules, including refused writes to `.specone/config.toml`,
  are SECRET-LIST-AC06's and are not restated here.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- No new dependency.

## Glossary

- **Proof file:** a spec's `state.json` or `review.sarif`, written only by
  the specone CLI (HUMAN-ONLY-AC06).
- **Module form:** running the CLI as `python -m <module>`.
- **Deny object:** Claude Code's `hookSpecificOutput` with
  `permissionDecision: "deny"`.

## Open questions

## History

- 2026-12-23: Created, from the v0.31 command check (setup group findings
  1 to 3), owner choice "all fix must in 32".
- 2026-12-23: Spec review: 4 minor findings applied (module and
  `__main__.py` forms behind any prefix, `__main__.py` in any case, `ln`
  with one argument and folder `rsync` as a non-goal, `--json` with bad
  stdin).
- 2026-12-23: Redundancy pass: no AC change; a Constraint fixes the `guard.py` boundary with SECRET-LIST (secret-file rules stay there) and the test budget.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-guard-gaps-two.md.
