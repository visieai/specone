feat(TOOL-CHECK-ALL): The tool check covers every supported AI tool and runs in CI

## What changed

`make tool-check` (`scripts/tool_check.py`) now checks every tool that
`specone init --tools` supports (`specone.tools.TOOL_NAMES`, 10 tools), not
only six. Its own table of documented skills folders gains Windsurf, Cline,
OpenCode and Zed, each read from the tool's official docs on 2026-12-09 and
cited by URL. The table stays separate from `tools.py`, so a wrong folder
there is still caught. A supported tool with no table entry makes the check
exit 1 and names the tool; a name the CLI does not support still exits 2.
CI's Linux `mass` job now runs `make tool-check PY=python` on every pull
request. The check stays file-level (D0054 item 3). Marking the job required
in branch protection is an owner step.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| TOOL-CHECK-ALL-AC01 | Every supported tool is checked | `plugin/cli/tests/test_tool_check.py` |
| TOOL-CHECK-ALL-AC02 | CI runs the tool check | `plugin/cli/tests/test_ci_tool_check.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 (5 assertion failures) | 2026-12-09T11:06:21Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T11:20:55Z |
| green (after the lane switch to full) | `make -C ../.. test` | 0 | 2026-12-09T11:29:30Z |
| red (review fixes) | `make -C ../.. test` | 2 (1 assertion failure) | 2026-12-09T11:39:12Z |
| green (review fixes) | `make -C ../.. test` | 0 | 2026-12-09T11:45:23Z |

## Review

Full lane (moved from quick: 4 files, the limit is 3). End review on two
lenses. Findings: 0 blockers, 2 major (duplicated test helpers), 3 minor (an
unknown-name check that also accepted table-only names, a repeated full run,
an AC02 test that did not check Linux), 1 nit (a stale docstring source); all
spec-compliance, all fixed, re-review clean. Security: no findings. Verify:
`make -C ../.. check` and the spec's test passed; `specone validate
--require-tests`: 0 errors.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-tool-check-all.md](changes/2026-12-09-tool-check-all.md)
