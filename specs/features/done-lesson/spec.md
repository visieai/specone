---
id: DONE-LESSON
title: A build that hit a problem leaves one lesson
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/knowledge.py, plugin/skills/done/SKILL.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-KNOWLEDGE, DONE-LEAN, NEXT-HINT]
last_reviewed: 2026-12-12
---

# A build that hit a problem leaves one lesson

## Purpose

specone keeps `lessons.md` for mistakes worth not repeating, but nothing writes
to it: every project's file stays empty, so a new task repeats old mistakes
(for example the review lens typo on 2026-12-11, or the vitest stub needed on
2026-12-11). This change makes the done step record one short lesson when the
build had trouble, and sends recent lessons to later builds.

## Requirements

- When a spec reaches done after a failed verify round, a reopen or a fixed
  blocker or major finding, the system shall ask the done step for one lesson
  and store it with `specone knowledge lesson`.
- When a later build asks for context, the system shall include the most recent
  lessons within a token budget.

## Acceptance criteria

### DONE-LESSON-AC01: A troubled build records one lesson

- **Given** a spec whose metrics show a failed verify round, a reopen, or a
  fixed blocker or major finding
- **When** the done step runs
- **Then** it records one lesson of at most 2 lines with
  `specone knowledge lesson <ID> --text -` (stored in the app's `lessons.md`
  with the date and spec ID); a build with none of these records none

### DONE-LESSON-AC02: Later builds see recent lessons

- **Given** an app whose `lessons.md` has entries
- **When** `specone context <ID> --json` runs for a spec of that app
- **Then** `lessons` holds the newest entries that fit in 500 tokens, newest
  first, and they count in `estimated_tokens`

## Constraints and non-goals

- Lessons are text, data only; the CLI never runs or follows them.
- `knowledge lesson` and the `lessons` field are additive; documented in
  docs/cli-json.md.
- No new dependency.

## History

- 2026-12-12: Created (owner: "add all 4").
