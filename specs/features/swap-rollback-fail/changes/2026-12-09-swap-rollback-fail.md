# Change note: init says where the old skill copy is when a swap and its undo both fail (SWAP-ROLLBACK-FAIL)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/swap-rollback-fail/spec.md`
- Commit range: 2775e4e..HEAD

## What changed

When `specone init` updates an untouched skill copy (SKILL-UPGRADE) and both
the swap and putting the old copy back fail, init now exits 1 and keeps the
hidden staging folder (old and new copies). Its error, in text and `--json`,
names the skill, the staging folder relative to the project, the folder that
holds the old copy, the exact restore move
(`mv <staging>/old <skill path>`, after removing an empty skill folder) and
the skills already updated in this run.

On the next run, a skill folder that is missing or empty with such a staging
folder next to it is never written again: it is a `conflict`, and the text
report and the `skills_conflict` warning name the leftover staging folder and
the restore step. Only staging folders of the `tempfile.mkdtemp` name form
count, so another skill's staging folder or a name with shell syntax is
never taken as a leftover or shown in a restore command. Other skills are
handled as usual; single failures behave as before.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SWAP-ROLLBACK-FAIL-AC01 | new | plugin/cli/tests/test_tools.py |
| SWAP-ROLLBACK-FAIL-AC02 | new | plugin/cli/tests/test_tools.py |

## Decisions made during the work

- Review findings F1 (major: duplicated restore wording), F2 (leftover-only
  warning said "exist and differ"), F3 (leftover glob matched another
  skill's staging folder) and F4 (security, CWE-78: a repo-controlled folder
  name in the shown `mv` command) were fixed with tests; the re-review found
  nothing.
- No waivers and no forced moves.

## Follow-ups

- Closes SKILL-UPGRADE's open minor F14.
