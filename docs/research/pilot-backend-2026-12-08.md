# Pilot: a real feature on the backend pilot with v0.15.1 (2026-12-08)

The first feature on a real product codebase since v0.5.0: a small fix in
the pilot backend (FastAPI, pytest, 215 offline tests), built with specone
v0.15.1 in the quick lane. Local branches only; nothing was pushed.

## Result

- Feature: ticket tags join a tag's words with one space, like lead tags;
  tags that differ only by spacing or case are kept once (2 ACs).
- State `done`, AC coverage 1.0, no forced moves, no waivers.
- Red: 3 failed, 215 passed. Green: 218 passed. Verify: the suite passed;
  lint and typecheck are not configured in the pilot.
- Review (one reviewer, both lenses): 0 blockers, 0 majors, 0 minors, 1 nit
  (zero-width characters are not removed).
- Code: one line in the shared tag function; tests: one new file.
- Wall time from spec to done: about 30 minutes, most of it the owner's
  approval and the reviewer.

## Upgrade from 0.5.0

- `specone init` updated nothing old to migrate, and the stack was unchanged.
- The Codex skill copies from 0.5.0 counted as "conflict"; init updates them
  only after the folders are removed by hand (documented, but a manual step
  on every upgrade).
- With `SPECONE_CLI` set, init warns `launcher_absolute`: the launcher would
  point at one machine. The launcher file was left as it was.

## Friction found

1. **Upgrading tool skills is manual.** Proposal: `specone init` replaces a
   skill folder that matches an older specone release exactly (no user
   edits), and keeps the conflict only for edited folders.
2. **`state set <ID> spec_review` is allowed on a draft that still has
   template placeholders** (5 `placeholder_text` errors). Proposal: the move
   to `spec_review` runs `validate` and refuses on errors.
3. **A failed file edit followed by a chained commit** recorded a green run
   on unchanged code (counted as one failed green attempt). This was the
   agent's own slip; the implement skill already commits per task, but a
   note to commit only after a confirmed edit would help.
4. **No lint or typecheck in the pilot**, so verify ran only the tests.
   That is the project's choice; init could suggest a `check` command when
   ruff or mypy is installed.

## Next

The website pilot (W1, the onboarding dropzone) waits for the owner's
Vitest commit. The two older cancelled draft specs of this pilot were moved
out of the repo (untracked; a backup is kept outside it).
