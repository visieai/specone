# Design: State and metrics files stay readable (STATE-SIZE)

## Host plan

None.

## Approach

- AC01, AC03: `cli.read_free_text` becomes the one boundary check for every free-text option and the title. Stdin is read as bytes (`sys.stdin.buffer` when there is one) and decoded strictly; an inline value with a lone surrogate (argv bytes that are not UTF-8) is refused the same way. Then control characters (U+0000-U+001F, U+007F; free text allows tab, LF, CR) and the length (10,000 code points for free text, 200 for the stripped title) are checked. All of it runs before the project is loaded, so nothing is written.
- AC02: the title limit lives in the same check; `new` keeps its one-line check.
- AC04: `workflow.trim_runs(state)` runs inside the `update_state` callback of `testrun` and of the VERIFY-ONCE reuse append. With more than 50 runs it keeps the newest 50, per (phase, `command_sha256` else masked `command`, `dirty`) the latest run, the latest matched run and the first matched red run since `implementing_start`, and every failed green or verify run at the newest run's commit. Order and fields are kept.
- AC05: no guard changes; a test builds random histories and compares every named check on full and trimmed runs.
- AC06: `state.write_json_atomic` refuses a `state.json` or `metrics.json` over `MAX_TEXT_BYTES` (exit 1, file unchanged). `load_state` and `load_metrics` say a too-large file must be restored from git.
- AC07: `project.load_config` catches `UnicodeDecodeError` and raises the same `SpeconeError` form as invalid TOML, saying to save it as UTF-8.

Rejected: cutting text to the limit (Constraints: refuse); trimming history or metrics entries (non-goal).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/cli.py | free-text and title checks | STATE-SIZE-AC01, STATE-SIZE-AC02, STATE-SIZE-AC03 |
| plugin/cli/src/specone/workflow.py | `trim_runs`, called on each run append | STATE-SIZE-AC04, STATE-SIZE-AC05 |
| plugin/cli/src/specone/state.py | write size refusal, too-large read message | STATE-SIZE-AC06 |
| plugin/cli/src/specone/metrics.py | too-large read message | STATE-SIZE-AC06 |
| plugin/cli/src/specone/project.py | non-UTF-8 config error | STATE-SIZE-AC07 |
| docs/cli-json.md | limits in "Free text from stdin" | STATE-SIZE-AC01 |
| plugin/cli/tests/test_state_size.py | New: AC tests | STATE-SIZE-AC01, STATE-SIZE-AC02, STATE-SIZE-AC03, STATE-SIZE-AC04, STATE-SIZE-AC05, STATE-SIZE-AC06, STATE-SIZE-AC07 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `tomllib`, `json`, `random` | python >=3.11 | stack.md |
| `specone.cli.main` | in repo | plugin/cli/src/specone/cli.py:290 |

## New dependencies

None.

## Tasks

### 1. Failing tests (plugin/cli/tests/test_state_size.py)

- [x] 1.1 Tests for free-text and title limits (covers: STATE-SIZE-AC01, STATE-SIZE-AC02; reuse: run_cli (plugin/cli/tests/support.py:128))
- [x] 1.2 Tests for non-UTF-8 and control characters (covers: STATE-SIZE-AC03)
- [x] 1.3 Tests for the bounded run history and guard equality (covers: STATE-SIZE-AC04, STATE-SIZE-AC05; reuse: GuardHelpers (plugin/cli/tests/test_workflow.py:713))
- [x] 1.4 Tests for the write refusal, read message and config error (covers: STATE-SIZE-AC06, STATE-SIZE-AC07)

### 2. Code

- [x] 2.1 Boundary check in `read_free_text` and the docs line (covers: STATE-SIZE-AC01, STATE-SIZE-AC02, STATE-SIZE-AC03; reuse: read_free_text (plugin/cli/src/specone/cli.py:263))
- [x] 2.2 `trim_runs` on each run append (covers: STATE-SIZE-AC04, STATE-SIZE-AC05; reuse: implementing_start (plugin/cli/src/specone/workflow.py:1087))
- [x] 2.3 Write size refusal and read message (covers: STATE-SIZE-AC06; reuse: write_json_atomic (plugin/cli/src/specone/state.py:698))
- [x] 2.4 Non-UTF-8 config error (covers: STATE-SIZE-AC07; reuse: load_config (plugin/cli/src/specone/project.py:59))

### 3. Records

- [x] 3.1 Amend CLI-CORE-AC04, CLI-WORKFLOW-AC01, CLI-WORKFLOW-AC04, CLI-METRICS-AC01, CLI-KNOWLEDGE-AC02 (covers: STATE-SIZE-AC01, STATE-SIZE-AC02, STATE-SIZE-AC04, STATE-SIZE-AC06; reuse: specone amend (plugin/cli/src/specone/amend.py))
