# Design: A git merge driver for state.json (STATE-MERGE)

## Host plan

None.

## Approach

- New module `state_merge.py` (no `register`, so command discovery skips it): `merge_states(base, ours, theirs, path) -> (merged | None, reasons)` is pure; `run_merge(args)` reads the three files, merges, writes and returns the `specone.state-merge/1` result.
- Reading (AC03): each file is read as UTF-8 within `secrets.MAX_TEXT_BYTES` and parsed with `state.loads_finite`; empty, unreadable, not an object, `runs`/`history` not lists, or `id`/`schema_version` not equal across the three is a reason.
- History (AC02): base must be a prefix of both sides; a side equal to base takes the other; equal extensions are kept; else `both sides moved <ID> (history differs)`.
- Runs (AC01): runs are compared as canonical JSON (`sort_keys`). A base run missing on either side is dropped. With runs added on one side only, that side's list (minus dropped base runs) is kept in its order. With runs added on both sides, ours then theirs' new runs are stable-sorted by `state.parse_time(started_at)`; a run without a parseable time is a reason. The result is trimmed with `workflow.trim_runs` after the merge.
- Other keys (AC02): equal on both sides, or changed on one side only, is taken; `last_review`/`last_sync` changed on both keep the later `at` (equal or missing time is a reason); else `both sides changed <key> of <ID>`. A key removed on the one changing side is removed. Order: ours' keys, then keys new in theirs. Finally `state` must equal the last history `to`.
- Writing: merged JSON as `write_json_atomic` writes it (size checked, over the limit is a reason) to the ours file, exit 0. On any reason: `git merge-file -L ours -L base -L theirs <ours> <base> <theirs>` (through `secrets.find_program`/`run_quietly`) writes git's line merge into ours; the first reason goes to stderr as `state.json merge: <reason>`; exit 1.
- CLI: `state.py` registers the `merge` action (`needs_config=False`, `config_errors_ok=True`, internal help) with positionals `base ours theirs path`, and imports `state_merge` lazily.
- Init (AC04): `_gitattributes_file(root, specs_dir)` plans `.gitattributes` like `_gitignore_file` (create, append the line, or skip; a symlink or unreadable file is skipped). `_merge_driver(root, dry_run)` checks `git rev-parse --show-prefix`; outside git it returns `merge_driver_not_set`; it reads `merge.specone-state.driver` with `git config --local --get`: equal is `unchanged`, another value is `kept` with `merge_driver_kept`, missing is `set` (written unless dry run; a failed write warns `merge_driver_not_set`). The driver is `<prefix>.specone/bin/specone state merge %O %A %B %P` (git runs drivers at the top level). The init payload gains `merge_driver: {action, driver}`; the text names it; the `git add` command names a written `.gitattributes`.
- specone's own `.gitattributes` gets the line.

Rejected: a schema validator in the driver (the inputs are specone's own records); merging `metrics.json` or `spec.md` (non-goal).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/state_merge.py | New: merge rules, read, write, conflict fallback | STATE-MERGE-AC01, STATE-MERGE-AC02, STATE-MERGE-AC03 |
| plugin/cli/src/specone/state.py | `state merge` action | STATE-MERGE-AC03 |
| plugin/cli/src/specone/init.py | `.gitattributes` line and git config | STATE-MERGE-AC04 |
| .gitattributes | the driver line | STATE-MERGE-AC04 |
| docs/schemas/state-merge-1.schema.json | New | STATE-MERGE-AC03 |
| docs/schemas/init-1.schema.json | `merge_driver` | STATE-MERGE-AC04 |
| docs/cli-json.md | `state merge`, init `merge_driver`, warnings | STATE-MERGE-AC03, STATE-MERGE-AC04 |
| docs/guide.md | merge driver note | STATE-MERGE-AC04 |
| plugin/cli/ARCHITECTURE.md | module map row | STATE-MERGE-AC01 |
| plugin/cli/tests/test_state_merge.py | New: AC tests | STATE-MERGE-AC01, STATE-MERGE-AC02, STATE-MERGE-AC03, STATE-MERGE-AC04 |
| specs/features/cli-init/spec.md | AC02, AC03 text and History | STATE-MERGE-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git `merge-file`, `config --local`, gitattributes `merge=` | git 2.x | `gitattributes(5)` "Defining a custom merge driver"; `git merge-file -L` |
| `specone.workflow.trim_runs` | in repo | plugin/cli/src/specone/workflow.py:1163 |

## New dependencies

None.

## Tasks

### 1. Failing tests (plugin/cli/tests/test_state_merge.py)

- [ ] 1.1 Write failing tests for joined runs, order, trim and written form (covers: STATE-MERGE-AC01; reuse: run_cli (plugin/cli/tests/support.py:128), check (plugin/cli/tests/schema_check.py:123))
- [ ] 1.2 Write failing tests for history, one-side fields, last_review and the state check (covers: STATE-MERGE-AC02; reuse: run_cli (plugin/cli/tests/support.py:128))
- [ ] 1.3 Write failing tests for conflicts, stderr, JSON and a real git merge (covers: STATE-MERGE-AC03; reuse: git (plugin/cli/tests/git_support.py:62))
- [ ] 1.4 Write failing tests for init's `.gitattributes` and git config (covers: STATE-MERGE-AC04; reuse: run_cli (plugin/cli/tests/support.py:128))

### 2. Code

- [ ] 2.1 Merge driver and `state merge` action, schema and docs (covers: STATE-MERGE-AC01, STATE-MERGE-AC02, STATE-MERGE-AC03; reuse: trim_runs (plugin/cli/src/specone/workflow.py:1163), write_text_atomic (plugin/cli/src/specone/state.py:762))
- [ ] 2.2 Init sets the driver up; specone's `.gitattributes` (covers: STATE-MERGE-AC04; reuse: _gitignore_file (plugin/cli/src/specone/init.py:804))

### 3. Records

- [ ] 3.1 Amend CLI-INIT-AC02 and CLI-INIT-AC03 (covers: STATE-MERGE-AC04; reuse: specone amend (plugin/cli/src/specone/amend.py))
