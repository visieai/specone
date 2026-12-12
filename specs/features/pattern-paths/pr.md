feat(PATTERN-PATHS): Patterns name the files they apply to

## What changed

`specone validate` warns `pattern_paths_broad` when a pattern's `Paths` glob matches more than 10 files (one shared file walk). The done skill and knowledge-curator agent, with portable copies, now say to list only the files a pattern is about.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| PATTERN-PATHS-AC01 | A whole-tree pattern glob is warned about | plugin/cli/tests/test_pattern_paths.py |
| PATTERN-PATHS-AC02 | The done step writes narrow paths | plugin/cli/tests/test_pattern_paths.py |

## Red and green

- red: `make -C ../.. test`, exit 2 (3 failing tests)
- green: `make -C ../.. test`, exit 0 (981 tests OK)

## Review

Review: no findings

## Waivers

Waivers: none

## Change note

[2026-12-11-pattern-paths](changes/2026-12-11-pattern-paths.md)
