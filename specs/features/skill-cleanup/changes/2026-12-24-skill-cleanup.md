# Change note: specone init removes untouched skills a release no longer ships (SKILL-CLEANUP)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/skill-cleanup/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: no findings.

## What changed

- `specone init` removes a `specone-*` skill folder the release no longer ships when every file equals that skill in an earlier release.
- An edited retired copy is kept and reported as a conflict; `--replace-skills` moves it to the backup folder; `--dry-run` lists and writes nothing.
- Links to a retired skill are handled, and a failed removal loses nothing.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SKILL-CLEANUP-AC01 | new | plugin/cli/tests/test_skill_cleanup.py |
| SKILL-CLEANUP-AC02 | new | plugin/cli/tests/test_skill_cleanup.py |
| SKILL-CLEANUP-AC03 | new | plugin/cli/tests/test_skill_cleanup.py |
| SKILL-CLEANUP-AC04 | new | plugin/cli/tests/test_skill_cleanup.py |

## Decisions made during the work

- Created at the owner's request (leftover skills after a release drops or renames one).
- BACKUP-LIGHT amended AC04: with `--replace-skills` a copy changed since planning is moved whole with its changes.
- No waivers and no forced moves.

## Follow-ups

- None.
