# Design: Pipelined task review with a bounded fix loop (REVIEW-LOOP)

## Host plan

None.

## Approach

One cutoff rule for both counts. `state.py` gets `round_cutoff(project,
state, step)`: the later of the last move into `approved` and the latest
metrics `question` entry with that step (the rule `verify_rounds` uses
today, which now calls it too).

Task rounds (AC01), in `findings.py` `_add`. With `--task N` and a HEAD
commit, `last_review.task_rounds[N]` gains `{commit, at}` only when HEAD
differs from the list's last `commit`; a missing or malformed
`task_rounds` (older version) counts as empty. The end-review branch keeps
`task_rounds` as it keeps `task_reviews`. `_task_round(project, spec,
state, last_review, stored, task)` builds the result's `task_round
{task, fix_rounds, open, limit_reached}`: `fix_rounds` counts items after
the list's first whose `at` is after the `implement` cutoff; `open` lists
the open blocker and major findings with `task` N. `_result` gets an
optional `task_round` and a text line when the limit is reached.

End review rounds (AC02), in `state.py`: `review_fix_rounds(project,
state)` counts `reviewing -> implementing` moves after the `review`
cutoff. `state get` and `context --brief` add it next to
`verify_rounds`. A guard registered in `state.py` refuses `reviewing ->
implementing` with forceable `review_round_limit` when the count is 3 or
more, naming the 3 rounds and the `metrics add --question - --step
review` command.

Skills (AC03, AC04): `implement/full-lane.md` **Review next to the build**
gets the one-writer rule, the fix loop on `task_round.open` and the stop on
`limit_reached`; `review/SKILL.md` step 5 gets the `review_round_limit`
stop; `spec/SKILL.md` **When to stop and ask** item 4 gains the review fix
limit. SKILL-IMPLEMENT-AC07, SKILL-REVIEW-AC04 and SKILL-BUILD-AC01 are
amended through `specone amend`.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/state.py | `round_cutoff`, `review_fix_rounds`, `review_round_limit` guard, `state get` field | REVIEW-LOOP-AC02 |
| plugin/cli/src/specone/context.py | brief `review_fix_rounds` | REVIEW-LOOP-AC02 |
| plugin/cli/src/specone/findings.py | `task_rounds`, `task_round` result | REVIEW-LOOP-AC01 |
| docs/schemas/findings-1.schema.json, docs/schemas/findings-scope-1.schema.json, docs/schemas/state-1.schema.json, docs/schemas/context-brief-1.schema.json, docs/cli-json.md | new fields and refusal code | REVIEW-LOOP-AC01, REVIEW-LOOP-AC02 |
| plugin/skills/implement/full-lane.md, plugin/skills/review/SKILL.md, plugin/skills/spec/SKILL.md (+ placed copies by `make skills`) | fix loop and stops | REVIEW-LOOP-AC03, REVIEW-LOOP-AC04 |
| specs/features/skill-implement/spec.md, specs/features/skill-review/spec.md, specs/features/skill-build/spec.md | amends | REVIEW-LOOP-AC03, REVIEW-LOOP-AC04 |
| plugin/cli/tests/test_review_loop.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git (`rev-parse HEAD`) | 2.x | already used by `findings add` |

## New dependencies

None.

## Tasks

### Phase 1: CLI and skills
- [x] 1.1 Write failing tests: task_rounds items and task_round result, cutoffs, no HEAD, old data; review_fix_rounds in state get and brief, review_round_limit refusal and reset; schema and cli-json text; skill text (covers: REVIEW-LOOP-AC01, REVIEW-LOOP-AC02, REVIEW-LOOP-AC03, REVIEW-LOOP-AC04)
- [x] 1.2 Task rounds in findings add, review_fix_rounds and its guard, schemas and cli-json (covers: REVIEW-LOOP-AC01, REVIEW-LOOP-AC02; reuse: `verify_rounds`, `register_guard`, `load_metrics`, `parse_time` (plugin/cli/src/specone/state.py), `_add`, `_result` (plugin/cli/src/specone/findings.py))
- [x] 1.3 Implement, review and spec skills, amends of SKILL-IMPLEMENT-AC07, SKILL-REVIEW-AC04 and SKILL-BUILD-AC01 (covers: REVIEW-LOOP-AC03, REVIEW-LOOP-AC04; reuse: the **Review next to the build** item (plugin/skills/implement/full-lane.md), **When to stop and ask** (plugin/skills/spec/SKILL.md))
