# Design: Robust input and clear errors (INPUT-ROBUST)

## Host plan

None.

## Approach

- AC01: `spec.decode_text` decodes with `utf-8-sig` (strips only a leading BOM); `load_specs` and `state._folder_id` use it. `project.load_config` reads the bytes and decodes the same way before `tomllib.loads`. `map --fill` strips a leading BOM from the text it rewrites. Approval hashes come from parsed ACs, so a BOM never changes them.
- AC02: `state.spec_warnings(project, specs, failures)` returns the specs `status` and `next` can show plus one `spec_unreadable` warning per broken spec (no id, invalid id, load failure) and one `spec_id_duplicate` warning per shared ID. `status` adds `warnings` (JSON) and `warning:` lines (text); project-wide `next` adds them to `warnings` and prints the lines above the step. `find_spec` prefixes an invalid-id error with the `spec.md` path. `Claims.describe` appends to `warnings` instead of replacing it.
- AC03: `find_spec` refuses a shared ID for every caller; the `writes` flag goes away.
- AC04: `map.fill` refuses a spec whose `frontmatter_error` is set, before any git work.
- AC05: `findings.check_findings` refuses two valid items with the same key, naming both 1-based item numbers.
- AC06: `testrun` refuses a set but blank `--cmd`; `state set <ID> blocked` on a blocked spec names the real cause; `run_next` drops "or any parent folder" when `--root` is given.
- AC07: `--version` becomes a flag handled in `main`: with `--json` (or `--json` alone) it prints `specone.version/1` with the commands in help order (`cli.help_order`). New `docs/schemas/version-1.schema.json` and a `docs/cli-json.md` row.
- AC08: `init` adds `app_name_taken` when `--app NAME=PATH` names a listed app with another path; text report gets `migrated <path>` lines; `context`'s `app_unknown` message no longer claims knowledge is not loaded.
- AC09: review `_integer` refuses more than 9 digits; `load_event` checks the payload shape and raises `ReviewError` (exit 1); `cli.py` gets a `__main__` guard.

Rejected: merging duplicate findings (Constraints: refuse); hiding knowledge of an unknown app (Constraints: message only).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/spec.py | `decode_text` with BOM strip | INPUT-ROBUST-AC01 |
| plugin/cli/src/specone/project.py | BOM-tolerant config read; --root message | INPUT-ROBUST-AC01 |
| plugin/cli/src/specone/state.py | `spec_warnings`, duplicate refusal for every caller, path in invalid-id error, blocked message | INPUT-ROBUST-AC02, INPUT-ROBUST-AC03, INPUT-ROBUST-AC06 |
| plugin/cli/src/specone/status.py | `warnings` | INPUT-ROBUST-AC02 |
| plugin/cli/src/specone/context.py | next warnings, --root message, app_unknown text | INPUT-ROBUST-AC02, INPUT-ROBUST-AC06, INPUT-ROBUST-AC08 |
| plugin/cli/src/specone/claims.py | append to `warnings` | INPUT-ROBUST-AC02 |
| plugin/cli/src/specone/map.py | front matter refusal, BOM strip | INPUT-ROBUST-AC01, INPUT-ROBUST-AC04 |
| plugin/cli/src/specone/findings.py | duplicate key refusal | INPUT-ROBUST-AC05 |
| plugin/cli/src/specone/workflow.py | blank --cmd | INPUT-ROBUST-AC06 |
| plugin/cli/src/specone/cli.py | version document | INPUT-ROBUST-AC07 |
| plugin/cli/src/specone/init.py | app_name_taken, migrated lines | INPUT-ROBUST-AC08 |
| review/src/specone_review/inputs.py, event.py, cli.py | digit cap, payload checks, main guard | INPUT-ROBUST-AC09 |
| docs/cli-json.md, docs/schemas/ | status warnings, version-1, init warning code | INPUT-ROBUST-AC02, INPUT-ROBUST-AC07, INPUT-ROBUST-AC08 |
| plugin/cli/tests/test_input_robust.py, review/tests/test_input_robust.py | New: AC tests | INPUT-ROBUST-AC01 to INPUT-ROBUST-AC09 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `codecs` `utf-8-sig`, `tomllib.loads` | python >=3.11 | stack.md |
| `specone.state.find_spec` | in repo | plugin/cli/src/specone/state.py:230 |

## New dependencies

None.

## Tasks

### 1. Failing tests

- [ ] 1.1 CLI tests (covers: INPUT-ROBUST-AC01, INPUT-ROBUST-AC02, INPUT-ROBUST-AC03, INPUT-ROBUST-AC04, INPUT-ROBUST-AC05, INPUT-ROBUST-AC06, INPUT-ROBUST-AC07, INPUT-ROBUST-AC08; reuse: GuardHelpers (plugin/cli/tests/test_workflow.py:713))
- [ ] 1.2 Review Action tests (covers: INPUT-ROBUST-AC09; reuse: parse_inputs (review/src/specone_review/inputs.py:161))

### 2. Code

- [ ] 2.1 BOM, broken and duplicate specs (covers: INPUT-ROBUST-AC01, INPUT-ROBUST-AC02, INPUT-ROBUST-AC03; reuse: load_specs (plugin/cli/src/specone/spec.py:306))
- [ ] 2.2 map --fill, findings, usage messages (covers: INPUT-ROBUST-AC04, INPUT-ROBUST-AC05, INPUT-ROBUST-AC06; reuse: check_findings (plugin/cli/src/specone/findings.py:299))
- [ ] 2.3 Version document, init and context messages, docs (covers: INPUT-ROBUST-AC07, INPUT-ROBUST-AC08; reuse: _TopParser.format_help (plugin/cli/src/specone/cli.py:144))
- [ ] 2.4 Review Action input and payload checks (covers: INPUT-ROBUST-AC09; reuse: _integer (review/src/specone_review/inputs.py:122))

### 3. Records

- [ ] 3.1 Amend CLI-CORE-AC01, CLI-CORE-AC02, CLI-HARDENING-AC06, CLI-WORKFLOW-AC06, CLI-INIT-AC03 (covers: INPUT-ROBUST-AC02, INPUT-ROBUST-AC03, INPUT-ROBUST-AC07, INPUT-ROBUST-AC08; reuse: specone amend (plugin/cli/src/specone/amend.py))
