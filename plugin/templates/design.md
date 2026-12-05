# Design: {{TITLE}} ({{ID}})

<!-- Written during planning. Keep it short: specone's job is the evidence,
     not a second plan (D0031). -->

## Host plan

None.

<!-- Or: the path of the plan your spec tool already wrote for this work
     (for example its plan.md or tasks.md). Then do not repeat that plan
     here: keep Approach to one line, and in Tasks map every AC to the host
     tasks that serve it, e.g.
     "- [ ] 1.1 Host tasks T003, T004 (covers: <ID>-AC01)". -->

## Approach

<!-- How the change works, in a few sentences, following architecture.md
     and the patterns already in the code (D0021). Name rejected
     alternatives and the main risks. -->

## Files to change

<!-- Only these files, plus their tests, may change during implement
     (D0034 item 3). -->

| File | Change | ACs |
|---|---|---|
| | | |

## Stack check

<!-- Every library API the plan relies on, checked against stack.md. -->

| Library or API | Version in use | How it was verified |
|---|---|---|
| | | |

## New dependencies

None.

<!-- Or one row per package: | ecosystem | package@version | reason | specone deps check result | approved by | -->

## Tasks

<!-- Small tasks, each naming the ACs it serves. Tests come first. Without a
     host plan, the implement step checks tasks off as it goes ("- [x]") so
     work can resume here. -->

- [ ] 1.1 Write failing tests for <ID>-AC01 (covers: <ID>-AC01)
- [ ] 1.2 <change> (covers: <ID>-AC01; reuse: <helper> (<file>:<line>), or new pattern: <why>)
