# Design: Review flags drift in other specs' ACs (DRIFT-CHECK)

## Host plan

None.

## Approach

`_scope` in `findings.py` already computes the kept files (`_kept_files`)
and the review diff text. Without `--task` and `--full`, a new
`_other_specs` takes the kept files that are not secret files and not under
the specs folder, and the diff text, and lists the other specs whose files
they are (AC01):

- the candidate specs are every other spec with approved ACs: `approval` in
  its state file or front matter `status: active`; never B, a `deprecated`
  spec, or one whose state file says `draft`, `spec_review` or `cancelled`;
- a file matches X by `map_files` (the same globs as `specone map`), or by
  its content naming one of X's AC IDs: `_names_ac` is split so the file's
  AC references are read once (`_file_ac_refs`) and reused for every spec;
- `acs` are the AC IDs found in the diff hunks of the matched files (lines
  after an `@@` header, per `diff --git` file block of the diff text); with
  none, those the matched files name; with none, all of X's ACs. Each is
  `{"id", "title"}` as in `map_files`.

`other_specs` is `[]` with `--task` or `--full`. The text adds
`other specs touched: <IDs>` when it is not empty.

`findings add` (AC02) accepts the optional input field `drift_ac`. It is
checked in `_check_one`: an AC-shaped ID, lens `spec-compliance`, severity
`minor` or `nit`, not an AC of B, and (from `_add`, which loads the other
specs only when a finding has `drift_ac`) an AC of another spec. A stored
finding keeps `drift_ac` and `drift_ac_sha256` (`ac_hash` of that AC at the
report, reset on every report); findings without it store neither field.

The close rule (`_keep_open`, AC03): an unreported open finding with
`drift_ac` closes when the hash of that AC's text now differs from
`drift_ac_sha256` (or the AC is gone); otherwise the FINDINGS-CLOSE rule
applies as today.

The review skill passes `other_specs` to the spec-compliance reviewer; the
agent gets a checklist item for drift and the `drift_ac` field; **Decide**
asks the owner amend or revert for each open `drift_ac` finding. The
schemas and `docs/cli-json.md` describe the new fields. CLI-FINDINGS-AC01
and FINDINGS-CLOSE-AC01 are amended through `specone amend`.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/findings.py | `_other_specs`, `_file_ac_refs`, hunk refs; `drift_ac` check, store, close | DRIFT-CHECK-AC01, DRIFT-CHECK-AC02, DRIFT-CHECK-AC03 |
| docs/schemas/findings-scope-1.schema.json, docs/schemas/findings-1.schema.json | `other_specs`; `drift_ac`, `drift_ac_sha256` | DRIFT-CHECK-AC01, DRIFT-CHECK-AC02 |
| docs/cli-json.md | the new fields and rules | DRIFT-CHECK-AC01, DRIFT-CHECK-AC02, DRIFT-CHECK-AC03 |
| plugin/agents/reviewer-spec-compliance.md, plugin/skills/review/SKILL.md, plugin/skills/review/findings.md (+ placed copies by `make skills`) | reviewer input, drift check, Decide | DRIFT-CHECK-AC02, DRIFT-CHECK-AC03 |
| specs/features/cli-findings/spec.md, specs/features/findings-close/spec.md | amends | DRIFT-CHECK-AC02, DRIFT-CHECK-AC03 |
| plugin/cli/tests/test_drift_check.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git (`diff` unified hunks, `@@` headers) | 2.x | run in this repo |

## New dependencies

None.

## Tasks

### Phase 1: CLI
- [x] 1.1 Write failing tests: other_specs matching, acs filter, specs folder, approved only, text, secret files; drift_ac checks; close on AC text change; skill and agent text (covers: DRIFT-CHECK-AC01, DRIFT-CHECK-AC02, DRIFT-CHECK-AC03)
- [x] 1.2 other_specs in findings scope (covers: DRIFT-CHECK-AC01; reuse: `map_files` (plugin/cli/src/specone/map.py), `_kept_files`, `_names_ac`, `_diff_text` (plugin/cli/src/specone/findings.py), `load_state` (plugin/cli/src/specone/state.py))
- [x] 1.3 drift_ac in findings add and the close rule (covers: DRIFT-CHECK-AC02, DRIFT-CHECK-AC03; reuse: `_check_one`, `merge`, `_keep_open` (plugin/cli/src/specone/findings.py), `ac_hash` (plugin/cli/src/specone/approve.py))
- [x] 1.4 Schemas, cli-json, review skill, reviewer agent and amends of CLI-FINDINGS and FINDINGS-CLOSE (covers: DRIFT-CHECK-AC01, DRIFT-CHECK-AC02, DRIFT-CHECK-AC03; reuse: the `findings-scope/1` and `findings/1` rows (docs/cli-json.md))
