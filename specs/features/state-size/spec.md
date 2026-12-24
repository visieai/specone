---
id: STATE-SIZE
title: State and metrics files stay readable
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/cli.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/metrics.py, plugin/cli/src/specone/knowledge.py, plugin/cli/src/specone/project.py, docs/cli-json.md]
test: make -C ../.. test-spec SPEC=STATE-SIZE
tests: [plugin/cli/tests/]
depends_on: [CLI-CORE, CLI-WORKFLOW, CLI-METRICS, CLI-KNOWLEDGE, VERIFY-ONCE]
last_reviewed: 2026-12-24
---

# State and metrics files stay readable

## Purpose

specone reads a spec's `state.json` and `metrics.json` only up to 1,000,000 bytes. Nothing stops a write from going past that. A long `--summary`, `--question` or `--note` text (for example from stdin), or a few hundred test runs (each run keeps up to 4,000 characters of output and runs are never removed), makes the file too large. After that every command for the spec fails with "cannot read it: larger than 1000000 bytes", and an agent cannot repair it, because the hook keeps agents out of `state.json`. `specone new --title -` has the same gap: a 600,000-character title gives a spec that no command can read. Titles and free text also accept bytes that are not UTF-8 (an internal error) and control characters such as NUL and ESC (written into `spec.md`). This fix caps free text and titles, refuses bad characters with a clear usage error, keeps the run history bounded without changing what any guard decides, and never writes a file the CLI cannot read back.

## Users and scenarios

- An agent pipes a long build log into `specone state set X blocked --question -`. The CLI refuses it with exit 2 and says the limit; the spec keeps working.
- A developer runs `specone testrun X --phase green` 300 times while fixing flaky tests. `state.json` stays small, and the red-green and verify guards decide as before.
- A script passes Latin-1 bytes or a NUL to `specone new X --title -`. The CLI says the title is not valid and writes nothing.
- A user saves `.specone/config.toml` in a non-UTF-8 encoding. Every command names the file and the fix, not an internal error.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Free-text or title length that makes a spec unreadable | about 1,000,000 characters, accepted with exit 0 | refused with exit 2 above 10,000 (free text) or 200 (title) characters |
| `state.json` size after 1,000 green runs with 5,000 characters of output each | unreadable after about 230 runs (over 1,000,000 bytes) | under 300,000 bytes; every command still works |
| Red-green, verify and proof decisions after the history is trimmed | n/a | identical to the decisions on the full history |
| Non-UTF-8 title or free text | `internal error: UnicodeEncodeError`, exit 1 | usage error naming the option, exit 2 |
| NUL or ESC in a title | written into `spec.md` | refused, exit 2, nothing written |
| Writes that produce a file over 1,000,000 bytes | possible | none; refused with exit 1 and the file unchanged |

## Requirements

- When a free-text option or a title is longer than its limit, the system shall refuse the command with a usage error and write nothing.
- When a free-text option or a title holds bytes that are not UTF-8, or a control character it does not allow, the system shall refuse the command with a usage error and write nothing.
- When a test run is added to a spec's state, the system shall keep the run history within a fixed bound while keeping every run a guard or proof check needs.
- When a write would make `state.json` or `metrics.json` larger than the CLI can read, the system shall refuse the write and leave the file unchanged.
- When `.specone/config.toml` is not valid UTF-8, the system shall report an error that names the file and how to fix it.

## Acceptance criteria

### STATE-SIZE-AC01: Free text has a length limit

- **Given** a value for `--note`, `--question`, `--reason`, `--summary` or `--spec-finding`, given inline or as `-` on stdin
- **When** any command that takes the option runs with a value longer than 10,000 characters (Unicode code points, counted after the one trailing newline is removed and before secret masking)
- **Then** it exits 2 with a usage error such as "--question: text is 12,345 characters; the limit is 10,000", and no file is created or changed (state, metrics, review.sarif, spec.md)
- **And** a value of exactly 10,000 characters is accepted and stored as today
- **And** `docs/cli-json.md` "Free text from stdin" names the limit

### STATE-SIZE-AC02: `new` refuses a title that is too long

- **Given** a title given inline or as `--title -` on stdin
- **When** `specone new <ID> --title <title>` runs with a title longer than 200 characters after trimming
- **Then** it exits 2 with a usage error naming the length and the limit, and writes no spec folder, `spec.md` or `state.json`, so `specone new <ID>` with a valid title then works
- **And** a 200-character title is accepted

### STATE-SIZE-AC03: Titles and free text must be valid UTF-8 without control characters

- **Given** a title or a free-text option (AC01's list), inline or on stdin
- **When** it holds bytes that are not valid UTF-8 (`printf '\xff\xfe\n'`), or a control character: U+0000 to U+001F or U+007F, except tab, line feed and carriage return in free text
- **Then** the command exits 2 with a usage error naming the option and the problem ("--title: not valid UTF-8", "--note: holds a control character (U+0000)"), with no traceback and no `internal error`, and nothing is written
- **And** a title also refuses tab, line feed and carriage return (it stays one line, as today), and `printf 'x\0y\n' | specone new T14 --title -` writes nothing
- **And** non-ASCII text such as `é`, `日本` or an emoji is accepted and stored unchanged

### STATE-SIZE-AC04: The run history stays bounded

- **Given** a spec whose state holds more than 50 runs
- **When** `specone testrun` adds a run (and when a verify run is reused from another spec, VERIFY-ONCE)
- **Then** under the same lock and in the same write, the runs list keeps: the newest 50 runs; and for each phase, command (by `command_sha256`, else the masked `command`) and `dirty` value the latest run, the latest matched run, and the first matched red run since implementing began (`implementing_start`); every failed green or verify run whose `commit` equals the newest run's `commit`; and, for each command, `cwd` and `commit` among the newest 50 distinct commits in the runs list, the newest failed green or verify run, so a failed run that spoils another spec's `proven_by` run (VERIFY-ONCE-AC03) at those commits is never dropped
- **And** kept runs stay in their original order with their fields unchanged; every other run is removed
- **And** with 50 runs or fewer nothing is removed, and the history list is never trimmed
- **And** after 1,000 green runs with 5,000 characters of output each, at one commit or each at its own commit, `state.json` is under 300,000 bytes and `state get`, `status`, `next` and `testrun` still work

### STATE-SIZE-AC05: Trimming never changes a guard's decision

- **Given** generated state histories (a test builds them) with many red, green and verify runs over several commits, commands, `implementing` rounds and `proven_by` runs, each longer than 50 runs
- **When** the red-green guard (CLI-WORKFLOW-AC05), the verify step check (`_verify_problems`), the `done` guard's `done_verify_missing` check, `green_since_implementing`, `test_proven` and the shared-proof spoil check (VERIFY-ONCE-AC03) run on the full runs and on the trimmed runs
- **Then** each gives the same result and the same refusal codes
- **And** `context` and `handoff` show the same last run and the same last passing green commit

### STATE-SIZE-AC06: No write makes a file the CLI cannot read

- **Given** a spec whose `state.json` or `metrics.json` would be larger than 1,000,000 bytes after a write (for example many 10,000-character metrics questions)
- **When** any command writes that file (`state set`, `testrun`, `knowledge record`, `metrics add`, `findings add`, `amend`, `lane` and every other writer through the shared write helpers)
- **Then** the command exits 1 with a `specone.error/1` naming the file, its would-be size and the limit, and the file is left unchanged
- **And** reading a state or metrics file over the limit says the file is too large and to restore its last committed copy with git (the user does this; agents never edit the file), not "Save the file as UTF-8"

### STATE-SIZE-AC07: A non-UTF-8 config file gives a clear error

- **Given** `.specone/config.toml` holding bytes that are not valid UTF-8
- **When** any command that reads the config runs
- **Then** it exits with the same code and the same `specone.error/1` form as for invalid TOML today, naming `.specone/config.toml` and saying to save it as UTF-8, with no `internal error` or traceback
- **And** the guard hook and `superpowers hook` behave as their specs say for an unreadable config (they never fail a session)

## Constraints and non-goals

- Are the limits right: 10,000 characters for free text, 200 for titles, 50 kept runs? Recommended: yes (longest title today is 91; notes are a few hundred characters). Decided: the recommended answer (owner, 2026-12-23).
- Should a free-text value over the limit be refused, or cut to the limit with a warning? Recommended: refused with exit 2, so no text is lost without notice (same as `findings add` stdin cap). Decided: the recommended answer (owner, 2026-12-23).

- Evidence (read 2026-12-23): `read_free_text` in `plugin/cli/src/specone/cli.py:263-287` reads stdin with no limit and no check; `FREE_TEXT_OPTIONS` (`cli.py:260`) lists the options; `new` checks only for one non-empty line (`workflow.py:1453-1455`); `load_state` reads with `read_text_bounded`, limit `MAX_TEXT_BYTES` = 1,000,000 (`state.py:508-512`, `secrets.py:57`, `secrets.py:455-473`); `write_json_atomic` writes any size (`state.py:698-705`); a run is appended with no trim (`workflow.py:2261`, `workflow.py:2375`) and keeps 4,000 output characters (`workflow.py:131`); `load_metrics` uses the same limit (`metrics.py:64-81`); `load_config` catches only `TOMLDecodeError` (`project.py:72-77`). Findings reproduced in the flow and setup command checks of 2026-12-23 (flow 1; setup 4, 5, 6).
- Limits: 10,000 characters for free text and 200 for titles. Real notes and questions are a few hundred characters; the longest spec title is 91. GitHub caps issue titles at 256 and comments at 65,536; specone's limits are lower because a spec can hold many notes in one file.
- 50 kept runs: enough for several fix rounds of every command; the extra runs the guards need are a few per command.
- Characters, not bytes, are counted, so a limit does not depend on the language. A free-text limit of 10,000 characters is at most 40,000 bytes of UTF-8.
- Standard practice: refuse bad input at the boundary with a usage error (exit 2, `docs/cli-json.md`), as `findings add` already does for its 1 MB stdin cap.
- Not in scope: repairing a file that is already too large (the user restores it from git; AC06 says so); a UTF-8 BOM in `spec.md` or `config.toml`; trimming `history`, metrics entries or `review.sarif`; changing the 1,000,000-byte read limit; the guard-hook findings.
- No new dependency.
- Amends, each through `specone amend` and the owner's approval once this spec is approved: CLI-CORE-AC04 ("used exactly as if it had been given inline" gains the AC01 and AC03 refusals); CLI-WORKFLOW-AC01 (a title over 200 characters or with a control character is refused) and CLI-WORKFLOW-AC04 ("a run is added to the state" now trims old runs, AC04); CLI-METRICS-AC01 (text limit and the size refusal); CLI-KNOWLEDGE-AC02 (text limit). Each has a History line now.
- Tests name their AC IDs (`test_STATE_SIZE_AC04_...`).
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- Owns, for all of v0.32: limits, non-UTF-8 bytes and control characters in free text and titles, and a non-UTF-8 config (AC07). INPUT-ROBUST owns a file-level BOM.

## Glossary

- **Free text**: the value of `--note`, `--question`, `--reason`, `--summary` or `--spec-finding`.
- **Control character**: a character from U+0000 to U+001F, or U+007F (DEL).
- **Matched run**: a run whose result fits its phase (red failed, green or verify passed).
- **Trim**: removing old runs from `state.json` that no guard or check needs.

## Open questions


## History

- 2026-12-23: Created.
- 2026-12-23: Fix spec from the 2026-12-23 command check (flow finding 1, setup findings 4, 5 and 6).
- 2026-12-23: Spec review applied: runs kept per `dirty` value too, verify checks named, no promise about other files on a refused write.
- 2026-12-23: Redundancy pass: sole owner of free-text/title limits, encoding and control characters and the non-UTF-8 config (INPUT-ROBUST no longer restates AC07); "one constant" And-line cut.
- 2026-12-23: Open questions closed: the owner accepted every recommended answer (2); moved to Constraints.
- 2026-12-23: AC04: trimming also keeps the newest failed green or verify run per command, `cwd` and commit, so a failed run another spec's `proven_by` proof depends on is never dropped (owner decision 2026-12-23, review F1 trim-drops-cross-spec-spoiler).
- 2026-12-23: STATE-SIZE-AC04 amended: AC04: trimming keeps the newest failed run per command, cwd and commit (owner decision 2026-12-23, review F1)
- 2026-12-23: STATE-SIZE-AC04 amended: Owner decision 2026-12-23 (audit): AC04 - per-commit failed-run spoilers are kept only for the newest 50 distinct commits, so state.json stays bounded with many commits.
- 2026-12-23: Front matter `test` changed from `make check` (no Makefile in the app folder) to `make -C ../.. test-spec SPEC=STATE-SIZE` (v0.32 final audit); needs the owner's re-approval. AC text unchanged.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-state-size.md.
