# Change note: Only the owner approves, waives, accepts or forces (HUMAN-ONLY)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/human-only/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: no findings.

## What changed

- v0.32 changes only (first done on 2026-12-07).
- The guard also refuses `python -m specone.<anything>` and `specone/__main__.py`, `audit waive` and `state merge`; a help word after `--` no longer exempts a command (AC01).
- Agents cannot write proof files in any letter case, nor through `dd of=`, `truncate`, `ln`, `rsync` or `git mv`; `.specone/audit-waivers.toml` is a proof file too (AC06).
- The guard reads heredocs, comments, fd-dup redirects, keywords, `cd` forms, star and `**` globs and folder links as bash does.
- The refusal names the owner's slash command, or a terminal run for `--force` and a `gh` approval; the skills show owner slash commands with no `--by`, and `findings accept` is gone (AC05).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| HUMAN-ONLY-AC01 The hook refuses human-only commands | changed | `plugin/cli/tests/test_guard_audit.py`, `plugin/cli/tests/test_guard_round_three.py`, `plugin/cli/tests/test_human_only.py`, `plugin/cli/tests/test_test_hygiene.py` |
| HUMAN-ONLY-AC02 Other commands are still allowed | unchanged | `plugin/cli/tests/test_guard_audit.py`, `plugin/cli/tests/test_guard_round_three.py`, `plugin/cli/tests/test_human_only.py` |
| HUMAN-ONLY-AC03 The CLI takes no shortened options | unchanged | `plugin/cli/tests/test_human_only.py` |
| HUMAN-ONLY-AC04 validate warns on waived blockers | unchanged | `plugin/cli/tests/test_human_only.py` |
| HUMAN-ONLY-AC05 The skills ask the owner | changed | `plugin/cli/tests/test_human_only.py`, `plugin/cli/tests/test_skill_fix.py`, `plugin/cli/tests/test_skill_review.py`, `plugin/cli/tests/test_skill_review16.py` |
| HUMAN-ONLY-AC06 Agents cannot write the proof files | changed | `plugin/cli/tests/test_guard_audit.py`, `plugin/cli/tests/test_guard_round_three.py`, `plugin/cli/tests/test_human_only.py` |

## Decisions made during the work

- AC01, AC05 and AC06 amended by GUARD-GAPS-TWO, WAIVER-STORE, WAIVER-HUMAN, WAIVE-ONE and the v0.32 final audit; owner re-approval.
- No waived findings and no forced moves.

## Follow-ups

- None.
