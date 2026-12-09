# Change note: specone init does not write settings nothing reads (INIT-UNREAD-SETTINGS)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/init-unread-settings/spec.md`
- Commit range: 45be9e9..HEAD

## What changed

`specone init` no longer writes `autonomy`, the `[dependencies]` table or
`[agents] max_failed_attempts` into a new `.specone/config.toml`: nothing in
specone reads them yet. `[reviewers] code` is still written, because it is in
the stable contract.

When `specone init` runs on an existing config that holds any of those keys,
or `[reviewers] code`, it leaves the file unchanged and warns
`unread_setting` once per key, naming the key and saying it has no effect
yet. The warning shows in the text output and in the `--json` `warnings`
list. A config that does not parse fails as before. The new warning code is
in `docs/cli-json.md` and the init-1 schema; `docs/guide.md`,
`docs/PROJECT_BRIEF.md` and `CHANGELOG.md` are updated.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| INIT-UNREAD-SETTINGS-AC01 | new | `plugin/cli/tests/test_init.py`, `plugin/cli/tests/test_skill_plan.py` |
| INIT-UNREAD-SETTINGS-AC02 | new | `plugin/cli/tests/test_init.py` |

## Decisions made during the work

- The spec moved from the quick lane to the full lane before the build: the
  change touches 8 files, over `quick.max_files` (3).
- No review findings; none waived or accepted. No forced moves.
- After done, CI's `mass` job showed that a second `init` on every fixture
  now warns `unread_setting` (for the `[reviewers] code` the first init
  wrote). The matrix runner (`evals/mass/runner.py`) now expects that one
  warning on a re-run, with a test naming INIT-UNREAD-SETTINGS-AC02.
- `plugin/cli/ARCHITECTURE.md` was left alone: the spec limits doc changes to
  the guide and the brief, and its warning list is not complete anyway.

## Follow-ups

- Every re-run of `init` on a new config warns about `[reviewers] code`,
  because init still writes it (as the spec requires). Dropping it from new
  configs would be a proposal (D0034, D0054).
