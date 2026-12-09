feat(PATTERNS-PER-SPEC): Each finished spec writes its patterns to its own file

## What changed

The done step writes a spec's new patterns to `patterns/<spec-id-lower>.md`
in the app's knowledge folder and never edits `patterns.md`, so parallel
specs no longer conflict on that file. `specone context` reads those files
next to `patterns.md` and lists their matching entries with their own file
and line; like `patterns.md`, a per-spec file is never sent whole. Other
`.md` files are still not read as patterns. No migration: existing
`patterns.md` entries stay.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| PATTERNS-PER-SPEC-AC01 | Patterns in a per-spec file are used | `plugin/cli/tests/test_patterns_per_spec.py` |
| PATTERNS-PER-SPEC-AC02 | The done step writes a per-spec file | `plugin/cli/tests/test_patterns_per_spec.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 (assertion failures in the new tests) | 2026-12-09T08:03:35Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T08:09:53Z |
| red (review fixes) | `make -C ../.. test` | 2 (assertion failures) | 2026-12-09T08:35:22Z |
| green (review fixes) | `make -C ../.. test` | 0 | 2026-12-09T08:41:27Z |
| green (AC01 clause, no behavior change) | `make -C ../.. test` | 0 | 2026-12-09T09:03:16Z |

## Review

Full lane: task review of 1.2, end review on two lenses, re-review after
fixes. Findings: 0 blockers, 0 majors, 3 minor, 2 nits; all fixed (F1-F5).
Security: no findings. Verify: `make -C ../.. check` and the spec's test
passed; `specone validate --require-tests`: 0 errors. Spec sync found one
behavior not in an AC; the owner added it to AC01 and re-approved.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-patterns-per-spec.md](changes/2026-12-09-patterns-per-spec.md)
