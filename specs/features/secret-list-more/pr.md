feat(SECRET-LIST-MORE): More token files on the secret list

## What changed

Seven more token files go on the built-in secret list (27 to 34 patterns): Terraform variables in JSON (`*.tfvars.json`), Terraform state backups (`*.tfstate.*`), the Terraform CLI config (`.terraformrc`, `terraform.rc`), the Windows PostgreSQL password file (`postgresql/pgpass.conf`), the yarn 1 config (`.yarnrc`) and `.s3cfg`. The hook, deny rules, review diff, skills and the Action mirror use them through SECRET-LIST's mechanisms.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SECRET-LIST-MORE-AC01 | The list also holds the seven new patterns; SECRET-LIST's mechanisms apply unchanged | plugin/cli/tests/test_project.py, plugin/cli/tests/test_secret_list.py, plugin/cli/tests/test_secret_list_more.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=SECRET-LIST-MORE` | 2 | 2026-12-23T06:42:11Z |
| green | `make -C ../.. test-spec SPEC=SECRET-LIST-MORE` | 0 | 2026-12-23T13:09:34Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-secret-list-more.md](changes/2026-12-24-secret-list-more.md)
