# Pilot: a real UI feature on the website pilot with v0.15.1 (2026-12-08)

The first UI feature built with specone on a real frontend (Next.js), and
the first run of the frontend support (FRONTEND-READY) outside specone's own
repo. Local branches only; nothing was pushed.

## Result

- Feature: the onboarding file dropzone rejects an empty file with a clear
  message and announces its errors with `role="alert"` (2 ACs).
- State `done`, AC coverage 1.0, no forced moves, no waivers; full lane
  (owner's choice, see friction 1).
- Red: 2 failed, 4 passed; green: 6 passed (Vitest + Testing Library in
  jsdom). Verify: `npm test` and `npm run lint` passed.
- Review (two reviewers): 0 blockers, 0 majors, 0 minors, 1 nit (the drop
  path has no test of its own).
- Code: 8 lines in one component; tests: one new file (4 tests).

## Setup

- The owner's Vitest setup was committed on its own branch first; `specone
  stack detect` then reported no `ui_test_runner_missing`, as designed.
- The upgrade from 0.4.0 needed the same manual skill-folder removal as the
  backend pilot.

## Friction found

All four come from one cause: the feature branch sits on two unmerged setup
branches (the Vitest setup and the specone upgrade), and specone measures
from `main`.

1. **The quick-lane file count includes the setup commits** (6 files counted;
   the feature changed 2), so the spec had to leave the quick lane.
2. **A quick-to-full lane switch drops valid red/green evidence.** The spec
   goes back to `approved`, and leaving `implementing` again needs a new red
   run. The change was taken out and put back to record red and green again.
3. **The review scope includes the setup files.** The reviewers had to be told
   which files belong to the spec.
4. **`map --fill` adds the setup files to the spec's `code` and `tests`.**
   The `tests` change makes the approval stale (PROOF-INPUTS), so the done
   step's own fill makes `done` refuse (`approval_stale`). The approved lists
   were put back by hand.

## Proposals

- Measure from the branch's real base: the newest commit the spec's branch
  shares with any branch it was started from (or a `base:` the spec names),
  not always `main`; this fixes 1, 3 and 4.
- Keep red/green on a lane switch: a run recorded since the approval on the
  same branch stays valid when the lane changes.
- `map --fill` never changes `tests:` after the approval (or the approval
  stops covering what `map --fill` adds).

Combined with the backend pilot (`pilot-backend-2026-12-08.md`): manual skill
upgrades, the `spec_review` move on a template draft, and these four.
