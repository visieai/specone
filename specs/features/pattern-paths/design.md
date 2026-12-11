# Design: Patterns name the files they apply to (PATTERN-PATHS)

## Host plan

None.

## Approach

A new registered knowledge check walks the project once per validate call (the
file list is kept in the check context's `ReadCache`, like FAST-STATUS) and
counts, per pattern entry, the files its `Paths` globs match with `GlobSet`.
More than 10 gives a `pattern_paths_broad` warning. The done skill and the
knowledge-curator agent (and their portable copies) get one rule: Paths lists
only the files the pattern is about, never a whole folder tree. Only entries
with an explicit `Paths` are checked (the fallback folder of `Use` is not
author-written). The repo's own patterns may warn until PR #85 lands; it is a
warning.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/knowledge.py | the check | AC01 |
| plugin/cli/src/specone/validate.py | `files` slot in `ReadCache` | AC01 |
| docs/cli-json.md | document the code | AC01 |
| plugin/skills/done/SKILL.md, plugin/agents/knowledge-curator.md | the rule | AC02 |
| plugin/cli/tests/test_pattern_paths.py | tests | AC01, AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib only | 3.11+ | stack.md |

## New dependencies

None.

## Tasks

- [ ] 1.1 Write failing tests (covers: PATTERN-PATHS-AC01, PATTERN-PATHS-AC02)
- [ ] 1.2 Add the check, the docs line and the skill and agent text (covers: PATTERN-PATHS-AC01, PATTERN-PATHS-AC02; reuse: register_check (plugin/cli/src/specone/knowledge.py:250))
