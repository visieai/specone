# Design: Owner steps name the next step of the spec they acted on (OWNER-NEXT)

## Host plan

None.

## Approach

`specone owner` keeps running the inner command as today, and also notes the
spec IDs it acted on: from the inner result in typed order (`data.id`, or
`data.results[].id` without the `unknown_spec` refusals); when the inner
command raised a refusal that is not a usage error, the typed IDs (`approve`)
or the typed `<ID>` (`waive`, `accept`). A usage error, no config or an
unknown action leaves the list empty. The `Next:` line (and, on success, the
reason) then comes from `specone next <ID>` of the first ID whose step shows a
command (`_shown`), else from `specone next` with no ID, as today. `_shown`
rewrites `the skill specone-<name>` to `/specone:<name>`; every other form
stays. The delegated (launcher) path is unchanged. Rejected: changing
`skill_ref` or `specone next` (other tools keep their form; the spec forbids
it). Risk: an extra `next <ID>` call per owner step (cheap, local).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/owner.py | acted-on IDs, per-spec next step, plugin form in `_shown` | OWNER-NEXT-AC01, OWNER-NEXT-AC02 |
| plugin/cli/tests/test_owner_next.py | new tests | OWNER-NEXT-AC01, OWNER-NEXT-AC02 |
| specs/features/owner-commands/spec.md | History line | OWNER-NEXT-AC01 |
| specs/features/flow-trim/spec.md | History line | OWNER-NEXT-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python `re`, `argparse` (stdlib) | Python 3 as in stack.md | already used in owner.py |

## New dependencies

None.

## Tasks

- [ ] 1.1 Write failing tests for OWNER-NEXT-AC01 and OWNER-NEXT-AC02 (covers: OWNER-NEXT-AC01, OWNER-NEXT-AC02)
- [ ] 1.2 Note the acted-on IDs and show the first one's next step (covers: OWNER-NEXT-AC01; reuse: `run_next` (plugin/cli/src/specone/context.py:1719), `_shown` (plugin/cli/src/specone/owner.py))
- [ ] 1.3 Show `the skill specone-<name>` steps as `/specone:<name>` (covers: OWNER-NEXT-AC02; reuse: `_shown` (plugin/cli/src/specone/owner.py))
- [ ] 1.4 History lines in OWNER-COMMANDS and FLOW-TRIM (covers: OWNER-NEXT-AC01; reuse: the History line form of specs/features/owner-commands/spec.md)
