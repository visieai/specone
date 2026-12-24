# Design: Init sets up every agent it finds in the project (INIT-AGENTS)

## Host plan

None.

## Approach

Detection lives in `tools.py`: a `MARKERS` table (tool name to marker paths, in
the Glossary order) and `detect_tools(root)`, which returns
`{"tool", "marker"}` items in tool order for each tool whose first existing
marker path is a file or a folder (`os.path.exists`, so a broken link does not
match). `init.run` calls it only when `--tools` is absent and the config has no
`tools` key; the detected names then act like `--tools` (planned, recorded),
and `tools_detected` plus a `detected:` text line are added. The AGENTS.md
append is planned in `plan_init`: an existing, non-link `AGENTS.md` with no
specone section, read as bytes and decoded as strict UTF-8, becomes an
`update` whose content is the old text plus the comment-marked block, with the
file's own line ending (CRLF when the first line ends in CRLF). The write goes
through `apply_plan`, which already writes `update` files byte for byte
(`newline="\n"` keeps `\r`); an `OSError` on `AGENTS.md` alone falls back to
today's printed section instead of exit 1. Rejected: a new `--detect` flag (the
owner asked for one command); editing inside an existing section (risky).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/tools.py | `MARKERS`, `detect_tools` | INIT-AGENTS-AC01, INIT-AGENTS-AC02 |
| plugin/cli/src/specone/init.py | detection in `run`, `tools_detected`, `detected:` line; AGENTS.md append in `plan_init`, write fallback in `apply_plan` | INIT-AGENTS-AC01, INIT-AGENTS-AC02, INIT-AGENTS-AC03 |
| plugin/cli/tests/test_init_agents.py | new tests | INIT-AGENTS-AC01, INIT-AGENTS-AC02, INIT-AGENTS-AC03 |
| plugin/cli/tests/test_init.py | `test_CLI_INIT_AC03_agents_section_shown` follows amended CLI-INIT-AC03 | INIT-AGENTS-AC03 |
| docs/install.md, README.md | say a plain init detects agents and updates AGENTS.md | INIT-AGENTS-AC01, INIT-AGENTS-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `os.path.exists`, bytes `decode("utf-8")` | Python 3.11+ stdlib | Python docs; already used in init.py |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for INIT-AGENTS-AC01, INIT-AGENTS-AC02, INIT-AGENTS-AC03 (covers: INIT-AGENTS-AC01, INIT-AGENTS-AC02, INIT-AGENTS-AC03; reuse: `InitTestCase` (plugin/cli/tests/test_init.py:224))
- [x] 1.2 `MARKERS` and `detect_tools`; detection in `init.run` (covers: INIT-AGENTS-AC01, INIT-AGENTS-AC02; reuse: `order_tools` (plugin/cli/src/specone/tools.py), `recorded_tools` (plugin/cli/src/specone/init.py:392))
- [x] 1.3 AGENTS.md append and write fallback (covers: INIT-AGENTS-AC03; reuse: `_gitignore_file` (plugin/cli/src/specone/init.py:806), `agents_section` (plugin/cli/src/specone/init.py:634))
- [x] 1.4 Docs (covers: INIT-AGENTS-AC01, INIT-AGENTS-AC03; new pattern: doc lines only)

### Fix (2026-12-24): a failed flush also restores

A failed write or flush is cut back by path, after the handle is closed,
with `os.truncate(path, len(old))`: `handle.truncate` on a buffered file
flushes first, so after a failed flush it fails too and the extra bytes stay.

- [x] 2.1 Write a failing test where flush raises after part of the block reached the disk (covers: INIT-AGENTS-AC03; reuse: `AgentsWriteFailureAC03` (plugin/cli/tests/test_init_agents.py:179))
- [x] 2.2 Cut back with `os.truncate(path, len(old))` when the write or flush fails (covers: INIT-AGENTS-AC03; reuse: `_append_agents` (plugin/cli/src/specone/init.py:1655))
