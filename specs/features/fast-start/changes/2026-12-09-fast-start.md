# Change note: A command loads only its own code (FAST-START)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/fast-start/spec.md`
- Commit range: 2775e4e98bdd4451bb936c127b9d6b2246034512..HEAD

## What changed

A `specone` command now imports only its own module (and what that module
imports) instead of every command module. `main` reads argv first: when it
names one known command after only `--json` / `--root`, the parser is built
with that command alone. Help, no command, an unknown or misspelled command,
or any other leading option still build the full parser, so help text, error
text (the list of valid commands included) and exit codes are unchanged.

- The command's module is found without importing command modules: the
  module named like the command, else a search of the package's module
  sources for its `add_command` call. Discovery stays by module (D0028).
- No check or guard is dropped: `validate` imports every module that calls
  `register_check` on first use (every command module when no source can be
  read), and a state move imports every command module before its guards
  run, in the same name order as before.
- The waived-blocker check returns early when the spec has no
  `review.sarif`, so a plain `validate` does not load `findings`.
- `SARIF_NAME` now lives in `spec.py` (findings re-uses it).

### Speed (`make bench`: 200 specs x 7 ACs, 2,000 test files)

Before: medians of 3 runs on `main` before this change. After: medians of
5 runs of this branch (the middle run's medians shown; range in brackets).
Same machine; other work ran on it, so timings are noisy.

| Command | Before (ms) | After (ms) |
|---|---|---|
| `specone validate` | ~363 | 299.6 [277-322] |
| `specone status` | ~342 | 288.4 [258-296] |
| `specone context BENCH-S001` | ~324 | 265.4 [234-278] |
| `specone next` | ~283 | 203.5 [192-210] |

Goal (< 300 ms, not a CI gate): met for `status`, `context` and `next`;
`validate` is at the line (3 of 5 runs under 300 ms).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FAST-START-AC01 | new | `plugin/cli/tests/test_fast_start.py` |
| FAST-START-AC02 | new | `plugin/cli/tests/test_fast_start.py` |

## Decisions made during the work

- The spec outgrew the quick lane (6 files, limit 3) and moved to the full
  lane; `design.md` was written and a new red run recorded.
- `approve.py` was added to the plan's files: its waived-blocker check
  always imported `findings` (and `branch`), which AC01 forbids for
  `validate`; it now returns early without a `review.sarif`.
- Review findings F1-F5 (all minor or nit) were fixed; no waivers, no forced
  moves.

## Follow-ups

- Two `"review.sarif"` literals remain in `guard.py` and `workflow.py`
  (outside this change); they could use `SARIF_NAME`.
