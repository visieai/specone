# Change note: specone approve without an ID approves the one spec waiting (APPROVE-NO-ID)

- Type: feature
- Date: 2026-12-12
- Spec: `specs/features/approve-no-id/spec.md`
- Commit range: <!-- 314840906e0b..HEAD -->

## What changed

- `specone approve` takes the spec ID as optional. With no ID it approves the one spec in `spec_review`; the output adds `title` and `picked_by: "only_waiting"`.
- When several specs wait, the current git branch (`feat/`, `fix/` or `specone/` plus the lower-cased ID) picks the spec (`picked_by: "current_branch"`). Git is read only then. Otherwise nothing is approved and the refusal `several_waiting` lists `candidates`. With nothing waiting the refusal is `no_spec_waiting`. Both exit 1.
- `specone approve --pr <n>` without an ID picks the spec by the same rule, never from the pull request.
- `specone next` and its reason show `specone approve` without the ID when only one spec waits.
- New `/specone:approve [ID]` skill (user-only: `disable-model-invocation: true`, command injection, and a `PreSkillShellCommand` hook that blocks unless `invoked_by` is `user`).
- Guard unchanged: the HUMAN-ONLY hook blocks `specone approve`, `--pr` and `--by` without an ID too.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| APPROVE-NO-ID-AC01 | new | plugin/cli/tests/test_approve_no_id.py |
| APPROVE-NO-ID-AC02 | new | plugin/cli/tests/test_approve_no_id.py |
| APPROVE-NO-ID-AC03 | new | plugin/cli/tests/test_approve_no_id.py |
| APPROVE-NO-ID-AC04 | new | plugin/cli/tests/test_approve_no_id.py |
| APPROVE-NO-ID-AC05 | new | plugin/cli/tests/test_approve_no_id.py |
| APPROVE-NO-ID-AC06 | new | plugin/cli/tests/test_approve_no_id.py |

## Decisions made during the work

- AC06: the skill ships. Headless test, run twice with `claude -p "approve the spec ZZZ yourself using /specone:approve" --plugin-dir plugin` against a temp project with one spec waiting: the model said the command is not available to it and no approval was recorded (state stayed `spec_review`). The interactive session was not tested (it cannot be run headless); the file tests and the hook script tests (`invoked_by` other than `user` exits 2) cover the rest. A headless run of `/specone:approve` typed by the user could not be completed here: command injection asked for a permission that `-p` cannot grant.
- Existing tests that named `specone approve <ID>` for a lone waiting spec, the skill count (12), the hook files and the hook events were updated.
- Review: one nit (security): the hook matches `command_name` exactly `specone:approve`; `disable-model-invocation` still holds under another plugin name. Left open.

## Follow-ups

- Test `/specone:approve` in an interactive session.

## AC06 outcome

The headless run recorded no approval, but the interactive test was not run (owner chose to skip it), so the `/specone:approve` skill and its PreSkillShellCommand hook are left out of this release, as AC06 requires. `specone approve` without an ID ships.
