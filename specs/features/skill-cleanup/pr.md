feat(SKILL-CLEANUP): specone init removes untouched skills a release no longer ships

## What changed

- `specone init` removes a `specone-*` skill folder the release no longer ships when every file equals that skill in an earlier release.
- An edited retired copy is kept and reported as a conflict; `--replace-skills` moves it to the backup folder; `--dry-run` lists and writes nothing.
- Links to a retired skill are handled, and a failed removal loses nothing.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SKILL-CLEANUP-AC01 | Untouched retired copies are removed | plugin/cli/tests/test_skill_cleanup.py |
| SKILL-CLEANUP-AC02 | Edited retired copies are kept and reported | plugin/cli/tests/test_skill_cleanup.py |
| SKILL-CLEANUP-AC03 | Links to a retired skill | plugin/cli/tests/test_skill_cleanup.py |
| SKILL-CLEANUP-AC04 | A failed removal loses nothing | plugin/cli/tests/test_skill_cleanup.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test` | 2 | 2026-12-22T17:23:12Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-23T09:09:54Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-skill-cleanup.md](changes/2026-12-24-skill-cleanup.md)
