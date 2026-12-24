feat(HUMAN-ONLY): Only the owner approves, waives, accepts or forces

## What changed

- v0.32 changes only (first done on 2026-12-07).
- The guard also refuses `python -m specone.<anything>` and `specone/__main__.py`, `audit waive` and `state merge`; a help word after `--` no longer exempts a command (AC01).
- Agents cannot write proof files in any letter case, nor through `dd of=`, `truncate`, `ln`, `rsync` or `git mv`; `.specone/audit-waivers.toml` is a proof file too (AC06).
- The guard reads heredocs, comments, fd-dup redirects, keywords, `cd` forms, star and `**` globs and folder links as bash does.
- The refusal names the owner's slash command, or a terminal run for `--force` and a `gh` approval; the skills show owner slash commands with no `--by`, and `findings accept` is gone (AC05).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| HUMAN-ONLY-AC01 | The hook refuses human-only commands | plugin/cli/tests/test_guard_audit.py, plugin/cli/tests/test_guard_round_three.py, plugin/cli/tests/test_human_only.py, plugin/cli/tests/test_test_hygiene.py |
| HUMAN-ONLY-AC02 | Other commands are still allowed | plugin/cli/tests/test_guard_audit.py, plugin/cli/tests/test_guard_round_three.py, plugin/cli/tests/test_human_only.py |
| HUMAN-ONLY-AC03 | The CLI takes no shortened options | plugin/cli/tests/test_human_only.py |
| HUMAN-ONLY-AC04 | validate warns on waived blockers | plugin/cli/tests/test_human_only.py |
| HUMAN-ONLY-AC05 | The skills ask the owner | plugin/cli/tests/test_human_only.py, plugin/cli/tests/test_skill_fix.py, plugin/cli/tests/test_skill_review.py, plugin/cli/tests/test_skill_review16.py |
| HUMAN-ONLY-AC06 | Agents cannot write the proof files | plugin/cli/tests/test_guard_audit.py, plugin/cli/tests/test_guard_round_three.py, plugin/cli/tests/test_human_only.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `PYTHONPATH=src python3 -m unittest tests.test_human_only` | 1 | 2026-12-07T12:25:20Z |
| green (last) | `make -C ../.. test-spec SPEC=HUMAN-ONLY` | 0 | 2026-12-23T18:05:26Z |

Verify: `make -C ../.. check` passed (exit 0).

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-human-only.md](changes/2026-12-24-human-only.md)
