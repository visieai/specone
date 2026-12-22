# Design: One clean verify run at a commit counts for every spec with the same command (VERIFY-ONCE)

## Host plan

None.

## Approach

A new module `shared_proof.py` reads every `specs_dir/*/state.json` once
and answers two questions: which other spec has a clean passing source run
of a command (by `command_sha256` and `cwd`) at HEAD, and whether any spec
has a failed green or verify run of it at a commit (or a state file cannot
be read). `run_testrun --skip-proven` asks it after the own proof
(DONE-LEAN-AC02) and an earlier passing verify run of B fail, and records a
`proven_by` verify run copied from the source. `verify_problems` drops
`proven_by` runs that a failed run or an unreadable state file spoils
before its usual checks, so the done guard keeps its rules and names the
spec or file. Rejected: a shared cache file (a second record to keep in
step) and chained proofs (a reused run is never a source). Risk: the scan
reads every state file on each skip; it runs only with `--skip-proven` or
when a `proven_by` run exists.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/shared_proof.py` | New: scan state files, source run, failed run, spoiled `proven_by` | VERIFY-ONCE-AC01, VERIFY-ONCE-AC02, VERIFY-ONCE-AC03 |
| `plugin/cli/src/specone/workflow.py` | `run_testrun` reuse branch; `verify_problems` drops spoiled `proven_by` runs | VERIFY-ONCE-AC01, VERIFY-ONCE-AC02, VERIFY-ONCE-AC03 |
| `plugin/cli/src/specone/context.py` | Run line names `proven by <ID>`; context text shows the last run line | VERIFY-ONCE-AC04 |
| `docs/schemas/{testrun,context,handoff,state,state-list,move}-1.schema.json` | Optional `proven_by` on run records; testrun skip payload | VERIFY-ONCE-AC01 |
| `docs/cli-json.md` | Document `proven_by` and the reuse rules | VERIFY-ONCE-AC01 |
| `plugin/skills/verify/SKILL.md` and its portable copy | `check` with `--skip-proven`; name `proven_by` | VERIFY-ONCE-AC04 |
| `specs/features/{done-lean,flow-trim,verify-check}/spec.md` | History line for the amendment | VERIFY-ONCE-AC01, VERIFY-ONCE-AC04 |
| `plugin/cli/ARCHITECTURE.md` | Name `shared_proof.py` | VERIFY-ONCE-AC01 |
| `plugin/cli/tests/test_verify_once.py` | New tests | all |
| `plugin/cli/tests/test_skill_verify.py` | The amended check call (VERIFY-CHECK-AC02) | VERIFY-ONCE-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library (`pathlib`, `json`) | 3.11+ | already used by `state.py` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for VERIFY-ONCE-AC01, VERIFY-ONCE-AC02, VERIFY-ONCE-AC03 and VERIFY-ONCE-AC04 (covers: VERIFY-ONCE-AC01, VERIFY-ONCE-AC02, VERIFY-ONCE-AC03, VERIFY-ONCE-AC04)
- [x] 1.2 Scan state files: source run, failed run, unreadable file (covers: VERIFY-ONCE-AC01, VERIFY-ONCE-AC02; reuse: `same_command` (plugin/cli/src/specone/workflow.py:483), `load_state` (plugin/cli/src/specone/state.py:487))
- [x] 1.3 `testrun --skip-proven` records a `proven_by` run or runs the command (covers: VERIFY-ONCE-AC01, VERIFY-ONCE-AC02; reuse: `test_proven` (plugin/cli/src/specone/workflow.py:774))
- [x] 1.4 Done guard drops spoiled `proven_by` runs and names the cause (covers: VERIFY-ONCE-AC03; reuse: `verify_problems` (plugin/cli/src/specone/workflow.py:681))
- [x] 1.5 Schemas and `docs/cli-json.md` list `proven_by` (covers: VERIFY-ONCE-AC01; reuse: `ignored_loaders` schema entries (docs/schemas/testrun-1.schema.json:90))
- [x] 1.6 Verify skill passes `--skip-proven` with `check`; context run line names `proven by` (covers: VERIFY-ONCE-AC04; reuse: `_run_line` (plugin/cli/src/specone/context.py:1477))
