# Design: One full green run at a commit proves green for every spec (GREEN-ONCE)

## Host plan

None.

## Approach

Extend the VERIFY-ONCE reuse in `run_testrun` to `--phase green`. With
`--skip-proven` and `green`, the command is `--cmd`, else the app's `test`,
else the front matter `test`, never narrowed and never `test_spec`. Only a
spec in `implementing` may skip. `_shared_proof` takes the phase: its own
proof looks at green runs since implementing (or verify runs since
verifying), and `reused_record` writes a run of that phase. `source_run`
skips runs with `scope`. The `--no-behavior-change` check (`_green_refusal`)
treats a spoiled `proven_by` last green run as not passing and adds the
`spoiled` reason (which now names the run's phase). The red-green guard
skips `proven_by` green runs. The no-behavior fix steps in two skills pass
`--skip-proven`. Rejected: a lock or a shared cache (reuse is only an
optimisation). Risk: none new; the scan runs only with `--skip-proven` or
when a `proven_by` run exists.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/workflow.py` | `--skip-proven` with green: command choice, phase-aware own proof and reuse; red-green guard skips `proven_by` | GREEN-ONCE-AC01, GREEN-ONCE-AC02, GREEN-ONCE-AC03 |
| `plugin/cli/src/specone/shared_proof.py` | `reused_record` phase; `source_run` skips `scope`; `spoiled` names the phase | GREEN-ONCE-AC01, GREEN-ONCE-AC02, GREEN-ONCE-AC03 |
| `plugin/cli/src/specone/state.py` | `_green_refusal` refuses a spoiled reused green run and names why | GREEN-ONCE-AC03 |
| `plugin/skills/implement/when-stuck.md`, `plugin/skills/verify/failures.md` and portable copies | `--skip-proven` on the no-behavior green run | GREEN-ONCE-AC04 |
| `docs/cli-json.md`, `docs/guide.md` | `--skip-proven` with green; green runs may carry `proven_by` | GREEN-ONCE-AC01 |
| `specs/features/done-lean/spec.md` | AC02 amended text and History | GREEN-ONCE-AC01 |
| `plugin/cli/tests/test_green_once.py` | New tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library | 3.11+ | already used by `workflow.py` |

## New dependencies

None.

## Tasks

- [ ] 1.1 Write failing tests for GREEN-ONCE-AC01, GREEN-ONCE-AC02, GREEN-ONCE-AC03 and GREEN-ONCE-AC04 (covers: GREEN-ONCE-AC01, GREEN-ONCE-AC02, GREEN-ONCE-AC03, GREEN-ONCE-AC04)
- [ ] 1.2 `testrun --phase green --skip-proven` reuses or runs the command (covers: GREEN-ONCE-AC01, GREEN-ONCE-AC02; reuse: `_shared_proof` (plugin/cli/src/specone/workflow.py:2577), `source_run` (plugin/cli/src/specone/shared_proof.py:128))
- [ ] 1.3 No-behavior move counts an unspoiled reused green run; red-green guard ignores it (covers: GREEN-ONCE-AC03; reuse: `spoiled` (plugin/cli/src/specone/shared_proof.py:195), `green_since_implementing` (plugin/cli/src/specone/workflow.py:1219))
- [ ] 1.4 Skills pass `--skip-proven` on the no-behavior green run; docs; DONE-LEAN amend (covers: GREEN-ONCE-AC04, GREEN-ONCE-AC01; reuse: `make skills` (Makefile))
