feat(SECRET-LIST): Common token files on the secret list

## What changed

The secret list now covers common token files (git and package manager logins, Terraform variables and state, PostgreSQL passwords, Docker and kube configs, keystores, `.ssh/`, `.aws/` and `secrets/` folders). `.env.example`, `.env.sample` and `.env.template` are allowed. Projects add or allow files with `[secrets] files` in `.specone/config.toml`; a bad setting fails safe. The hook, review diffs, CLI reads and `specone init` deny rules all use the list. In the review Action, a head-only `[secrets] files` entry that hides changed files gives a major finding.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SECRET-LIST-AC01 | The built-in list holds the new name patterns | `plugin/cli/tests/test_project.py`, `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC02 | Example env files are allowed | `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC03 | Path and folder patterns match only inside that folder | `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC04 | Projects add or allow files with `[secrets] files` | `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC05 | A bad or unreadable setting fails safe | `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC06 | The hook refuses the new files | `plugin/cli/tests/test_guard.py`, `plugin/cli/tests/test_secret_list.py` |
| SECRET-LIST-AC07 | Diffs, reviews and CLI reads leave secret files out | `plugin/cli/tests/test_secret_list.py`, `review/tests/test_clients.py`, `review/tests/test_review_secrets.py` |
| SECRET-LIST-AC08 | init writes deny rules for the list and the added entries | `plugin/cli/tests/test_init.py`, `plugin/cli/tests/test_secret_list.py`, `plugin/cli/tests/test_upgrade_release.py` |
| SECRET-LIST-AC09 | Skills, agents and docs name the list and its limits | `plugin/cli/tests/test_plugin_files.py`, `plugin/cli/tests/test_secret_list.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make check` | 2 | 2026-12-23T00:46:02Z |
| green | `make -C ../.. test-spec SPEC=SECRET-LIST` | 0 | 2026-12-23T17:55:49Z |

## Review

Review: 16 findings; by severity: blocker 1, major 6, minor 8, nit 1; by lens: security 2, spec-compliance 3, task 11; open 0, fixed 16, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-secret-list.md](changes/2026-12-24-secret-list.md)
