# Second backend pilot on specone 0.18.0 (2026-12-10)

A real feature in the pilot backend (FastAPI, about 230 offline tests), built
with specone 0.18.0 from idea to done. Names of the pilot project are left out.

## The feature

Ticket tags that differ only in letter case or spacing count as one tag: the
tag list shows each tag once, and the tag filter matches every spelling.
Quick lane, 2 ACs, then a third AC added on reopen.

## What happened

| Step | Result |
|---|---|
| Upgrade 0.15.1 to 0.18.0 (`specone init`) | 6 skill copies updated, 5 unchanged, no conflicts |
| Spec, lane, review | Quick lane refused at first (see friction 1); fine after the fix |
| Approval | Recorded by the owner without `--by` |
| Build (tests first, code, review, verify, done) | About 3 minutes, about 90k agent tokens; 226 tests pass |
| Review findings | 3 minors: the filter skipped the GIN index (F1), no length limit on `tag` (F3), a test reads route source (F2) |
| Fixing F1 and F3 | Reopen, one added AC, owner re-approval, about 2 minutes; 229 tests pass |
| Guard checks | Agents blocked from `approve`, `approve --pr`, `gh pr review --approve`, API approvals and `.env`; `gh pr review --comment` allowed |
| Speed | `status` about 175 ms, `validate` about 225 ms, `next` about 145 ms |

The review found a real product issue (F1, a slower tag filter) before merge.

## Friction found

1. A stale local `main` made a 3-file branch count 7 files and refused the
   quick lane. Fixed: STALE-MAIN (PR #81).
2. The approve command was shown with the long plugin path. Fixed:
   HUMAN-NEXT-STEP (PR #81).
3. `specone next` printed an agent `run:` line under a human-only step. Fixed:
   HUMAN-NEXT-STEP.
4. The next step was not always shown inline. Fixed: HUMAN-NEXT-STEP.
5. `specone trace` counts a test's `def` line and its comment as two tests.
6. A test file that fails to import is a collection error, not a valid red
   run; the skill only hints at it.
7. Fixing minor findings on a done spec needs a reopen and a re-approval, which
   is heavy for small fixes.
8. `specone next` for a spec in verifying says "continue from verifying",
   which is vague.
9. `specone testrun` leaves `state.json` changed after every run.
10. The done skill does not say which knowledge source line to use, and
    `validate` does not check it.
11. The skills are long (about 55 KB), and the quick-lane steps are spread over
    four step skills.

Items 5 to 11 are candidates for the next fix round.
