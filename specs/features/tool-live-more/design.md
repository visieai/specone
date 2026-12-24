# Design: Live check runs in Copilot CLI and keeps each run's output (TOOL-LIVE-MORE)

## Host plan

None.

## Approach

`scripts/tool_live.py` gains a fifth entry, `copilot`, in each per-tool table
(`TOOLS` last, `MODELS` = `default`, `START`, `INSTALL`, `COST` with the
premium-requests note, `SIGNIN` with the spec's fixed pattern list). It has
no `SIGNIN_CHECK` entry, so only the run-time rule (non-zero exit, sign-in
pattern, clean tree) skips it. `command()` builds `copilot -p <prompt>
--allow-all-tools --output-format json`, adding `--model <m>` only when the
model is not `default`. `version()` runs `copilot version` for Copilot and
`--version` for the others. `tool_calls()` reads Copilot's JSON Lines by the
spec's rule: an object whose `type` contains `tool` and none of `result`,
`complete`, `output`; all its strings joined in order.

Logs: `run_tool()` writes the captured stdout + stderr to
`LOGS / "<tool>.log"` (`LOGS = REPO / "build" / "tool-live"`, patched to a
temporary folder in tests) right after the run ends: before the signed-out
check, so a signed-out run keeps its log, and after a timeout. A write error
prints `tool-live: cannot write build/tool-live/<tool>.log: <error>` on
stderr and changes nothing else. The row gains `log`: the relative path or
`None`. Rows that never started (not installed, sign-in check, setup
failure, dry run) write no log. `start()` returns stdout and stderr in that
order already. After the table, `main()` prints one
`tool-live: output of <tool>: <path>` line per row with a log (text mode
only; JSON carries the field). On Ctrl-C the stopped tool's `start()`
raises before the write, so it has no log; earlier logs stay.

`docs/install.md` gets a `copilot | default | not yet run` row in Live
checks, like the other not-yet-run rows.

Rejected: a per-run log folder (owner: one log per tool, replaced).

## Files to change

| File | Change | ACs |
|---|---|---|
| `scripts/tool_live.py` | `copilot` tool row; run logs | TOOL-LIVE-MORE-AC01, TOOL-LIVE-MORE-AC02 |
| `docs/install.md` | `copilot` row in Live checks | TOOL-LIVE-MORE-AC01 |
| `plugin/cli/tests/test_tool_live_more.py` | New tests | TOOL-LIVE-MORE-AC01, TOOL-LIVE-MORE-AC02 |
| `plugin/cli/tests/test_tool_live.py` | Harness: logs to a temporary folder; fake answers `version` | TOOL-LIVE-MORE-AC02 |
| `plugin/cli/tests/test_tool_live_agy.py` | Five rows when no `--tools` | TOOL-LIVE-MORE-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library (`subprocess`, `json`, `pathlib`) | 3.11+ | already used by `scripts/tool_live.py` |
| GitHub Copilot CLI flags (`-p`, `--allow-all-tools`, `--output-format`, `--model`, `version`) | 1.0.127 | `copilot --help` and `copilot version` run locally on 2026-12-24 |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for TOOL-LIVE-MORE-AC01 and TOOL-LIVE-MORE-AC02 (covers: TOOL-LIVE-MORE-AC01, TOOL-LIVE-MORE-AC02; reuse: `LiveBase` (plugin/cli/tests/test_tool_live.py:158))
- [x] 1.2 Copilot tool row: tables, command, version, tool-call events (covers: TOOL-LIVE-MORE-AC01; reuse: `command` (scripts/tool_live.py:174), `tool_calls` (scripts/tool_live.py:340))
- [x] 1.3 Run logs, the printed log lines and the `log` field (covers: TOOL-LIVE-MORE-AC02; reuse: `run_tool` (scripts/tool_live.py:439))
- [x] 1.4 `copilot` row in the Live checks table of docs/install.md (covers: TOOL-LIVE-MORE-AC01; reuse: `antigravity` row (docs/install.md:158))
