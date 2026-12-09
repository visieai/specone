feat(SKILL-UPGRADE): specone init updates skill copies nobody edited

## What changed

After a specone upgrade, `specone init --tools <tool>` (or a plain `specone init`) replaces a `specone-*` skill copy that is an untouched copy of an earlier release: method `update` ("updated", or "would update" with `--dry-run`, which writes nothing), not listed in `skills_conflict`, exit 0. Edited copies (changed, added or removed files, mixed releases, links, non-regular files, cache files) stay conflicts and are not touched.

A generated list of past releases ships with the CLI (`plugin/cli/src/specone/templates/skill-releases.json`); `make skill-releases` writes it from the `v*` tags and `make dist` refuses a stale committed list. An update writes the new folder first, re-checks that the copy did not change since planning, then swaps; a failure restores the old copy (or names the hidden folder holding it) and exits 1. A FIFO in a copy no longer hangs `init`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SKILL-UPGRADE-AC01 | Untouched old copies are updated | plugin/cli/tests/test_tools.py, plugin/cli/tests/test_dist.py |
| SKILL-UPGRADE-AC02 | Edited copies are still left alone | plugin/cli/tests/test_tools.py |

## Red and green

| Phase | Command | Exit code | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-09T00:38:20Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T07:05:48Z |

Review and spec-sync fixes each had their own red and green runs (5 red, 5 green in total).

## Review

Findings: 14 (blocker 0, major 3, minor 8, nit 3); by lens: task 6, spec-compliance 6, security 2. Fixed 11, open 3 (F14 minor: double failure of swap and rollback leaves the old copy only in the named hidden folder; F9/F13 nit: design.md staging layout), waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-skill-upgrade.md](changes/2026-12-09-skill-upgrade.md)
