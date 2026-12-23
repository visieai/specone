# Design: The README shows what the security check does (README-SECURITY)

## Host plan

None.

## Approach

README text only: a `## Security check` section between `## How it works`
and `## Quick start`, under 30 source lines: how to start it in each tool,
five short bullets (code, dependencies, fixes, weekly, limits) that state
only what the security skill and `specone audit` do, with links to
`docs/security.md` and `#check-every-pull-request`, and one `text` example
in the SECURITY-CLARITY shown format with placeholders. A docs test checks
order, length, link, strings and the example with layout normalized.
Rejected: a separate page (out of scope). Risk: the released README
rewrites `docs/` links to plain text (accepted in the spec).

## Files to change

| File | Change | ACs |
|---|---|---|
| README.md | `## Security check` section | AC01-AC04 |
| plugin/cli/tests/test_readme_security.py | new docs test | AC01-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| none | - | README text only |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for README-SECURITY-AC01 to AC04 (covers: README-SECURITY-AC01, README-SECURITY-AC02, README-SECURITY-AC03, README-SECURITY-AC04; reuse: REPO (plugin/cli/tests/git_support.py))
- [x] 1.2 Add the Security check section with the example (covers: README-SECURITY-AC01, README-SECURITY-AC02, README-SECURITY-AC03, README-SECURITY-AC04; new pattern: README text only, as the "How it works" section)
