# Change note: Common token files on the secret list (SECRET-LIST)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/secret-list/spec.md`
- Commit range: 3eca7329..47aba24a
- Review: 16 findings; by severity: blocker 1, major 6, minor 8, nit 1; by lens: security 2, spec-compliance 3, task 11; open 0, fixed 16, waived 0.

## What changed

The secret list now covers common token files (git and package manager logins, Terraform variables and state, PostgreSQL passwords, Docker and kube configs, keystores, `.ssh/`, `.aws/` and `secrets/` folders). `.env.example`, `.env.sample` and `.env.template` are allowed. Projects add or allow files with `[secrets] files` in `.specone/config.toml`; a bad setting fails safe. The hook, review diffs, CLI reads and `specone init` deny rules all use the list. In the review Action, a head-only `[secrets] files` entry that hides changed files gives a major finding.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SECRET-LIST-AC01 | new | `plugin/cli/tests/test_project.py`, `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC02 | new | `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC03 | new | `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC04 | new | `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC05 | new | `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC06 | new | `plugin/cli/tests/test_guard.py`, `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC07 | new | `plugin/cli/tests/test_secret_list.py`, `review/tests/test_clients.py`, `review/tests/test_review_secrets.py` |
| SECRET-LIST-AC08 | new | `plugin/cli/tests/test_init.py`, `plugin/cli/tests/test_secret_list.py`, `plugin/cli/tests/test_upgrade_release.py` |
| SECRET-LIST-AC09 | new | `plugin/cli/tests/test_plugin_files.py`, `plugin/cli/tests/test_secret_list.py` |

## Decisions made during the work

- Waivers: none.
- Owner decisions 2026-12-23 amended AC01 and AC05 to AC09 (SECRET-LIST-MORE, pattern bound, links, ignored entries) and AC07 (head-only entry finding).
- Every review finding was fixed; none waived.
- Final audit fixes landed test-first (binary files, renames, late NUL bytes, `--text` diff).

## Follow-ups

- None.
