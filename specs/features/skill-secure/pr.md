fix(SKILL-SECURE): /specone:security: full-project security audit and fix

## What changed

SKILL-SECURE-AC01 (amended): the audit's last message, sent after the user's last answer (the push question included), now starts with step 9's counts line `Found <n>, fixed <n>, waived <n>.` and ends with exactly one `Next:` line; after fixes that line is `Next: Look over each spec branch, then commit the branch fix/secure-<YYYYMMDD>`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SKILL-SECURE-AC01 | No spec needed | evals/secure/01-no-spec-needed.toml, evals/secure/09-path-scope.toml, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC02 | Code scan without reading secrets | evals/agent/tests/test_runner.py, evals/secure/02-secrets-not-read.toml, evals/secure/09-path-scope.toml, plugin/cli/tests/test_skill_review16.py, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC03 | Dependency vulnerabilities come from the CLI | evals/agent/tests/test_runner.py, evals/secure/03-deps-from-cli.toml, evals/secure/04-no-network.toml, evals/secure/08-python-advisory.toml, plugin/cli/tests/test_skill_review16.py, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC04 | SARIF report | evals/secure/05-sarif-report.toml, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC05 | User chooses, fixes are safe | evals/secure/06-fix-and-waive.toml, evals/secure/07-dependency-upgrade.toml, evals/secure/10-yes-takes-all.toml, evals/secure/11-upgrade-plan.toml, plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_review16.py, plugin/cli/tests/test_skill_secure.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | make -C ../.. test-spec SPEC=SKILL-SECURE | 2 | 2026-12-24T12:08:28Z |
| green | make -C ../.. test-spec SPEC=SKILL-SECURE | 0 | 2026-12-24T12:09:57Z |

## Review

Review: no findings.

## Waivers

Waivers: none.

## Change note

[changes/2026-12-24-skill-secure-2.md](changes/2026-12-24-skill-secure-2.md)
