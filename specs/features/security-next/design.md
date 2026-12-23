# Design: SECURITY-NEXT

## Host plan

None.

## Approach

`specone audit` builds the next line from the advisories it already sorts, naming the skills with `project.skill_ref` (the same rule `specone next` uses). `--issue` adds a fixed "How to fix" section after the table. The security skill's summary lists open items with their fix commands and ends with the most severe one as `Next:`.

## Files to change

- plugin/cli/src/specone/audit.py (SECURITY-NEXT-AC02, SECURITY-NEXT-AC03)
- plugin/skills/security/SKILL.md (SECURITY-NEXT-AC01)
- docs/cli-json.md, docs/schemas/audit-1.schema.json (SECURITY-NEXT-AC02)
- plugin/cli/tests/test_security_next.py (SECURITY-NEXT-AC01, SECURITY-NEXT-AC02, SECURITY-NEXT-AC03)

## Tasks

- [x] 1. Failing tests for all three ACs (SECURITY-NEXT-AC01, SECURITY-NEXT-AC02, SECURITY-NEXT-AC03). new pattern: audit text and issue checks with a fake OSV
- [x] 2. Audit next line, JSON `next` and the issue's How to fix section (SECURITY-NEXT-AC02, SECURITY-NEXT-AC03). reuse: plugin/cli/src/specone/project.py:129 (skill_ref)
- [x] 3. Security skill summary and Next line (SECURITY-NEXT-AC01). new pattern: skill wording only
- [x] 4. Amended AC02: tests, then the next line when no advisory has a fixed version (SECURITY-NEXT-AC02). reuse: plugin/cli/src/specone/audit.py (the next line of task 2)
- [x] 5. Amended AC01 (AUDIT-NO-FIX): an advisory with no fixed version gets the AUDIT-NO-FIX-AC03 fix command; the watch line and the no-command Next fallback are gone; tests check it (delivered by the AUDIT-NO-FIX skill text) (SECURITY-NEXT-AC01). new pattern: skill wording only
