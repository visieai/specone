# Change note: Patterns name the files they apply to (PATTERN-PATHS)

- Type: feature
- Date: 2026-12-11
- Spec: `specs/features/pattern-paths/spec.md`
- Commit range: <!-- d50ca59..HEAD -->

## What changed

`specone validate` now warns `pattern_paths_broad` when a pattern entry's `Paths` glob matches more than 10 files of the project (file, line and count in the message). The done skill and the knowledge-curator agent, with their portable copies, now tell the agent to list only the files a pattern is about.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| PATTERN-PATHS-AC01 | new | plugin/cli/tests/test_pattern_paths.py |
| PATTERN-PATHS-AC02 | new | plugin/cli/tests/test_pattern_paths.py |

## Decisions made during the work

None: no waivers, no forced moves.

## Follow-ups

-
