# Design: Live test of specone in Antigravity CLI (TOOL-LIVE-AGY)

## Host plan

None.

## Approach

`antigravity` becomes one more row of the per-tool tables that `scripts/tool_live.py` (TOOL-LIVE) already has: `TOOLS` (last), `MODELS` (`gemini-3.1-flash-lite`), `START` (`specone-spec`), `INSTALL`, `COST`, `SIGNIN` and the `command()` branch (`agy -p <prompt> --model <model> --dangerously-skip-permissions --output-format stream-json`). Setup, run, scoring, table, docs writer and exit codes are reused unchanged; no settings file is written for it (only Gemini gets one).

The tool name differs from its program, so one small map `PROGRAM = {"antigravity": "agy"}` (default: the tool name) is used where the script looks up or runs the program: `shutil.which`, `version()` and the sign-in check. The sign-in check becomes a per-tool table, `SIGNIN_CHECK = {"codex": (["login", "status"], 60), "antigravity": (["login", "--status"], 30)}`; `subprocess.run`'s timeout stops a hanging `agy login --status`, which counts as signed out. Codex keeps its command and limit.

Tool-call events: `agy`'s `stream-json` is read like Gemini CLI's (`tool_use` events, `parameters`), the format Antigravity CLI inherits. Any other shape gives no calls, so `ran_validate` fails (FAIL, never a false pass). The sign-in error pattern for a run that fails after a good `--status` is a fixed regex in `SIGNIN`.

Rejected: a tool class or plugin registry (four rows do not need one); a separate script for `agy` (would copy the whole flow).

Risks: `agy` is not installed on the build machine and the brief forbids running it, so its flags, `stream-json` event shape and sign-in error text come from the docs cited in the spec, not from `agy --help`, `agy models` or a real run. The owner's first live run confirms them; a mismatch shows as FAIL or a wrong skip, never as a false pass.

## Files to change

| File | Change | ACs |
|---|---|---|
| scripts/tool_live.py | `antigravity` row in the tool tables, `PROGRAM` map, `SIGNIN_CHECK` table, `agy` command line and `stream-json` tool calls | TOOL-LIVE-AGY-AC01, TOOL-LIVE-AGY-AC02, TOOL-LIVE-AGY-AC03 |
| docs/install.md | `antigravity` row (`not yet run`) in the `### Live checks` table | TOOL-LIVE-AGY-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (subprocess `timeout`, shutil.which) | >=3.11 | already used by scripts/tool_live.py |
| `agy -p --model --dangerously-skip-permissions --output-format stream-json`, `agy login --status`, `agy --version` | not installed | docs listed in the spec (antigravity.google, 2026-12-23) |
| TOOL-LIVE tables and flow | repo code | scripts/tool_live.py:70, 74, 86, 145 |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for TOOL-LIVE-AGY-AC01 to TOOL-LIVE-AGY-AC03 in plugin/cli/tests/test_tool_live_agy.py, with a fake `agy` program on `PATH` (covers: TOOL-LIVE-AGY-AC01, TOOL-LIVE-AGY-AC02, TOOL-LIVE-AGY-AC03)
- [x] 2.1 scripts/tool_live.py: `antigravity` row, program map, sign-in check table, `agy` command line and tool calls (covers: TOOL-LIVE-AGY-AC01, TOOL-LIVE-AGY-AC02, TOOL-LIVE-AGY-AC03; reuse: command (scripts/tool_live.py:145), signed_out (scripts/tool_live.py:181), tool_calls (scripts/tool_live.py:299))
- [x] 2.2 docs/install.md: `antigravity` `not yet run` row in the Live checks table (covers: TOOL-LIVE-AGY-AC03; reuse: update_docs (scripts/tool_live.py:466))

### Amend (2026-12-24)

- [x] 9.1 Five tools: Copilot CLI runs last (covers: TOOL-LIVE-AGY-AC01; reuse: `TOOLS` (scripts/tool_live.py:77); code and tests in TOOL-LIVE-MORE)
