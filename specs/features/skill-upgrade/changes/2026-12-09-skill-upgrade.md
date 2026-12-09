# Change note: specone init updates skill copies nobody edited (SKILL-UPGRADE)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/skill-upgrade/spec.md`
- Commit range: 91336b8..HEAD

## What changed

After a specone upgrade, `specone init --tools <tool>` (or a plain
`specone init`) now replaces a `specone-*` skill copy that is an untouched
copy of an earlier specone release. The item's method is `update` ("updated";
"would update" with `--dry-run`, which writes nothing), and the path is no
longer reported in the `skills_conflict` warning. A copy that anyone edited
(a file changed, added or removed, files mixed from two releases, a link, a
non-regular file, a cache file such as `.DS_Store`) is still a conflict and
is left as it is.

The CLI ships a generated list of past releases
(`plugin/cli/src/specone/templates/skill-releases.json`, SHA-256 of each
skill file at every earlier `v*` tag). `make skill-releases` writes it from
git tags; `make dist` refuses a stale or missing committed list. An update
writes the new folder first, checks again just before the swap that the copy
did not change since planning, then swaps; a failure puts the old copy back
(or names the hidden folder that holds it) and exits 1.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SKILL-UPGRADE-AC01 | new | plugin/cli/tests/test_tools.py, plugin/cli/tests/test_dist.py |
| SKILL-UPGRADE-AC02 | new | plugin/cli/tests/test_tools.py |

## Decisions made during the work

- Owner (2026-12-09), after verify's spec sync: keep the code and add four
  Constraints lines (re-check before replacing, a kept old copy when its
  removal fails, `make dist` refusing a stale list, what counts as an earlier
  release); spec re-approved with no AC change.
- No waivers and no forced moves.
- A FIFO in a skill copy no longer hangs `init` (the old compare opened it);
  found by the tests.

## Follow-ups

- Open minor F14: when both the swap and the rollback fail, the target path
  is empty and the old copy is only in the named hidden folder; the spec's
  "a failure leaves the old copy in place" does not cover that double
  failure (owner may add a Constraints line).
- Open nits F9/F13: design.md describes a `.old-` sibling; the code uses one
  hidden staging folder holding `new/` and `old/`.
