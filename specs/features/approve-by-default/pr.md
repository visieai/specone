feat(APPROVE-BY-DEFAULT): specone approve takes the approver's name from git

## What changed

`specone approve <ID>` no longer needs `--by`. Without it, or with a blank one, the approval records the trimmed git `user.name` as `approval.by` (equal to `approval.git.name`). An explicit non-blank `--by` still wins. With no usable git name (git missing, outside a git repository, a failing `git config`, an unset or blank `user.name`) it exits 2 with the example `--by "Your Name"`, as before.

Every place that shows the approve command now shows `specone approve <ID>` and names `--by "<name>"` as the option for another name: CLI hints and refusals (one `approve_hint` helper), `next` step reasons, the spec and fix skills and their portable copies, both `AGENTS.md` templates, the approve-1 schema description, `README.md`, `docs/guide.md`, `docs/troubleshooting.md`, `docs/cli-json.md`. The HUMAN-ONLY guard is unchanged (agents still cannot run `specone approve`, with or without `--by`). `state set` and `findings waive` keep their required `--by`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| APPROVE-BY-DEFAULT-AC01 | The approver defaults to the git name | `plugin/cli/tests/test_approve.py`, `plugin/cli/tests/test_approve_by_default.py`, `plugin/cli/tests/test_human_only.py`, `plugin/cli/tests/test_context.py`, `plugin/cli/tests/test_skill_help.py`, `plugin/cli/tests/test_skill_spec_review.py`, `plugin/cli/tests/test_skill_fix.py`, `plugin/cli/tests/test_plugin_files.py` |

## Red and green

| Phase | Command | Exit code | Started (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-09T07:08:33Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T07:47:09Z |
| red (review fixes) | `make -C ../.. test` | 2 | 2026-12-09T08:18:16Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-09T09:08:10Z |
| verify | `make -C ../.. check` | 0 | 2026-12-09T09:14:54Z |
| verify | `make -C ../.. test` | 0 | 2026-12-09T09:20:42Z |

## Review

Findings: 10 (blocker 0, major 2, minor 7, nit 1); by lens: task 8, spec-compliance 2, security 0. Open 0, fixed 10, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-approve-by-default.md](changes/2026-12-09-approve-by-default.md)
