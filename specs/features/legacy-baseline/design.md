# Design: One-time baseline approval for legacy specs (LEGACY-BASELINE)

## Host plan

None.

## Approach

- `state.py`: `is_baseline_only(state)`: state `draft`, empty `history`,
  `approval.baseline` true (the Glossary "Legacy spec").
- `approve.py`: `--baseline` on `specone approve`. `_run_baseline` checks
  the usage first (`--pr` or `--note`, a repeated ID, no approver name:
  exit 2, nothing written). With no ID it takes every legacy spec in
  `load_specs` (path) order: no `state.json`, not generated, not lost.
  Each spec on its own: unknown ID -> `unknown_spec`; broken state ->
  `state_unreadable`; a `state.json` that is not baseline-only, a
  generated or lost-state spec -> `not_legacy`; a baseline-only spec ->
  `unchanged` or, when stale, `approval_stale` naming the changed ACs;
  else `validation_errors`/`open_questions` as `_refusals` gives them,
  then one atomic write under the lock of the default state plus the
  approval record of `record` (shared `approval_record`) with
  `baseline: true`. Payload: `baseline: true` and `results` (id,
  approved false, outcome, acs, refusals, approval, state). Exit 1 when
  any is refused (AC01, AC03, AC04).
- `status.py` and `context.py` (`next_for_project`): a baseline-only spec
  counts as legacy (AC05).
- `amend.py`: a baseline-only `draft` spec is amendable; it moves
  `draft -> spec_review` (AC06).
- `owner.py`: `approve_argv` passes `--baseline`; usage names it; the
  approve skill's `argument-hint` names it (AC07).
- Schemas: `baseline`, `outcome`, `acs` in `approve-1`, `approval.baseline`
  in `approve-1` and `state-1`; `docs/cli-json.md` describes the option,
  outcomes and `not_legacy`.

## Tasks

1. [x] Tests in `test_legacy_baseline.py` (LEGACY-BASELINE-AC01,
   LEGACY-BASELINE-AC03, LEGACY-BASELINE-AC04, LEGACY-BASELINE-AC05,
   LEGACY-BASELINE-AC06, LEGACY-BASELINE-AC07); red run.
2. [x] Code and schemas as above (LEGACY-BASELINE-AC01, LEGACY-BASELINE-AC03,
   LEGACY-BASELINE-AC04, LEGACY-BASELINE-AC05, LEGACY-BASELINE-AC06,
   LEGACY-BASELINE-AC07); green run.
3. [x] Docs and the History lines of the amended specs.

## Files

- `plugin/cli/src/specone/approve.py`: `--baseline` (LEGACY-BASELINE-AC01, AC03, AC04).
- `plugin/cli/src/specone/state.py`: `is_baseline_only` (LEGACY-BASELINE-AC05).
- `plugin/cli/src/specone/status.py`, `context.py`: legacy rows and `next` (LEGACY-BASELINE-AC05).
- `plugin/cli/src/specone/amend.py`: amend a baselined draft (LEGACY-BASELINE-AC06).
- `plugin/cli/src/specone/owner.py`, `plugin/skills/approve/SKILL.md`: owner words (LEGACY-BASELINE-AC07).
- `docs/schemas/approve-1.schema.json`, `docs/schemas/state-1.schema.json`, `docs/cli-json.md`.
- `plugin/cli/tests/test_legacy_baseline.py`: the tests.

## Risks

- Fixture AC IDs are built from parts, so tracing this repository does not
  count them as mentions of real ACs.
- The front matter `test` stays as approved; red and green use `--cmd`
  with `make -C ../.. test-spec SPEC=LEGACY-BASELINE`, so the approval
  does not go stale.
