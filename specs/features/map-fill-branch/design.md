# Design: map --fill uses a spec branch only when it is based on the current base branch (MAP-FILL-BRANCH)

## Host plan

None.

## Approach

`fill` in `map.py` stops taking the first existing spec branch blindly. It
lists the existing local spec branches in `spec_branches` order and checks
each one: its base is the first of `main`, `master` that exists and has a
merge base with the branch (as `branch_start` picks it); the branch is usable
when the local base tip or `origin/<base>` tip (if that ref exists) is an
ancestor of it (`git merge-base --is-ancestor`). The first usable branch goes
to `_branch_files` as today. When none is usable, `fill` raises one
`SpeconeError` naming each branch with its reason and ending with the fix,
before anything is written. With neither `main` nor `master`, the branch is
taken unchecked, so a valid `branch_base` fills as today (BRANCH-BASE-AC02)
and otherwise today's "no merge base" error stays. The checks are git reads
only. Rejected: putting the check into `branch_start` (it is shared with
`findings scope` and the lane count, out of scope here). Risk: a branch made
before `main` moved is refused (deliberate, per spec).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/map.py` | pick the first spec branch that contains the base tip; refuse with reasons | AC01-AC04 |
| `plugin/cli/tests/test_map_fill_branch.py` | new tests | AC01-AC04 |
| `plugin/skills/done/SKILL.md` | exit-1 wording gains "or an old branch" | AC01 |
| `plugin/cli/src/specone/templates/skills/specone-done/SKILL.md` | regenerated copy (`make skills`) | AC01 |
| `specs/features/cli-map/spec.md` | History line: AC05 gains one exit-1 case | AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git `merge-base --is-ancestor`, `rev-parse --verify` | git in use | already used by `branch.py` (`branch_start`, `_merged`) |

## New dependencies

None.

## Tasks

- [ ] 1.1 Write failing tests for MAP-FILL-BRANCH-AC01..AC04 (covers: MAP-FILL-BRANCH-AC01, MAP-FILL-BRANCH-AC02, MAP-FILL-BRANCH-AC03, MAP-FILL-BRANCH-AC04)
- [ ] 1.2 Choose the usable branch and refuse old ones in `fill` (covers: MAP-FILL-BRANCH-AC01, MAP-FILL-BRANCH-AC02, MAP-FILL-BRANCH-AC04; reuse: `git` (plugin/cli/src/specone/secrets.py:313), `spec_branches` (plugin/cli/src/specone/branch.py:40))
- [ ] 1.3 Keep fresh branches and the no-main `branch_base` path as today (covers: MAP-FILL-BRANCH-AC02, MAP-FILL-BRANCH-AC03; reuse: `_branch_files` (plugin/cli/src/specone/map.py:151), `branch_start` (plugin/cli/src/specone/branch.py:65))
- [ ] 1.4 Done skill wording, regenerated copy, CLI-MAP History line (covers: MAP-FILL-BRANCH-AC01; reuse: `make skills` (Makefile:85))
