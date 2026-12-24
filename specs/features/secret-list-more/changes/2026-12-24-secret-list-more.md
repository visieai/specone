# Change note: More token files on the secret list (SECRET-LIST-MORE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/secret-list-more/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

Seven more token files go on the built-in secret list (27 to 34 patterns): Terraform variables in JSON (`*.tfvars.json`), Terraform state backups (`*.tfstate.*`), the Terraform CLI config (`.terraformrc`, `terraform.rc`), the Windows PostgreSQL password file (`postgresql/pgpass.conf`), the yarn 1 config (`.yarnrc`) and `.s3cfg`. The hook, deny rules, review diff, skills and the Action mirror use them through SECRET-LIST's mechanisms.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SECRET-LIST-MORE-AC01 | new | plugin/cli/tests/test_project.py, plugin/cli/tests/test_secret_list.py, plugin/cli/tests/test_secret_list_more.py |

## Decisions made during the work

- Owner put it into v0.32 on 2026-12-23.
- Review F1: Constraints name the move of the implement and spec skills' "Without subagents or hooks" sections into part files.
- Final audit: front matter `test` changed to `make -C ../.. test-spec SPEC=SECRET-LIST-MORE`; owner re-approval.
- Waivers: none. Forced moves: none.

## Follow-ups

- None.
