# Change note: specone approve takes the approver's name from git (APPROVE-BY-DEFAULT)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/approve-by-default/spec.md`
- Commit range: 91336b8..HEAD

## What changed

`specone approve <ID>` no longer needs `--by`. Without it, or with a blank
one, the approval records the git `user.name` (trimmed) as `approval.by`,
equal to `approval.git.name`. An explicit non-blank `--by` still wins. With
no usable git name (git missing, outside a git repository, a failing
`git config`, or an unset or blank `user.name`) the command exits 2 with the
example `--by "Your Name"`, as before.

Every place that shows the approve command now shows the short form
`specone approve <ID>` and names `--by "<name>"` as the option for another
name: the CLI hints and refusals (one `approve_hint` helper in `state.py`),
the `next` step reasons, the spec and fix skills and their portable copies,
both `AGENTS.md` templates, the approve-1 schema description, `README.md`,
`docs/guide.md`, `docs/troubleshooting.md` and `docs/cli-json.md`. The
runnable `command`/`cli_command` stays `specone approve <ID>`. The HUMAN-ONLY
guard is unchanged and still refuses agent runs of `specone approve`, with or
without `--by` (a new test covers the short form). `state set ... --by` and
`findings waive ... --by` keep their required name.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| APPROVE-BY-DEFAULT-AC01 | new (changes CLI-APPROVE-AC01's missing-`--by` case, as the spec states) | `plugin/cli/tests/test_approve.py`, `plugin/cli/tests/test_approve_by_default.py`, `plugin/cli/tests/test_human_only.py`, `plugin/cli/tests/test_context.py`, `plugin/cli/tests/test_skill_help.py`, `plugin/cli/tests/test_skill_spec_review.py`, `plugin/cli/tests/test_skill_fix.py`, `plugin/cli/tests/test_plugin_files.py` |

## Decisions made during the work

- Review findings F1-F10 (2 major, 7 minor, 1 nit) were all fixed; none was
  waived or accepted. The plan was revised twice for review fixes (the
  `AGENTS.md` templates and the schema description added to the files; CLI
  hints name `--by` for another name).
- No forced moves.

## Follow-ups

- `docs/cli-json.md` next-step rule 3 describes the developer-review reason
  without the new "`--by` for another name" note the CLI now adds (docs
  wording only).
