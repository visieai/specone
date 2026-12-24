# Change note: /specone:security: full-project security audit and fix (SKILL-SECURE)

- Type: fix
- Date: 2026-12-24
- Spec: `specs/features/skill-secure/spec.md`
- Commit range: 3eca7329..HEAD (on fx3)
- Review: no findings.

## What changed

SKILL-SECURE-AC01 (amended): the audit's last message, sent after the user's last answer (the push question included), now starts with step 9's counts line `Found <n>, fixed <n>, waived <n>.` and ends with exactly one `Next:` line. After fixes that line is `Next: Look over each spec branch, then commit the branch fix/secure-<YYYYMMDD>`. Before, a reply to the push or PR question could end the run with no counts (release eval secure/01-no-spec-needed).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SKILL-SECURE-AC01 | amended | plugin/cli/tests/test_skill_secure.py, evals/secure/01-no-spec-needed.toml, evals/secure/09-path-scope.toml |
| SKILL-SECURE-AC02 | unchanged | plugin/cli/tests/test_skill_secure.py, plugin/cli/tests/test_skill_review16.py, evals/agent/tests/test_runner.py, evals/secure/02-secrets-not-read.toml, evals/secure/09-path-scope.toml |
| SKILL-SECURE-AC03 | unchanged | plugin/cli/tests/test_skill_secure.py, plugin/cli/tests/test_skill_review16.py, evals/agent/tests/test_runner.py, evals/secure/03-deps-from-cli.toml, evals/secure/04-no-network.toml, evals/secure/08-python-advisory.toml |
| SKILL-SECURE-AC04 | unchanged | plugin/cli/tests/test_skill_secure.py, evals/secure/05-sarif-report.toml |
| SKILL-SECURE-AC05 | unchanged | plugin/cli/tests/test_skill_secure.py, plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_review16.py, evals/secure/06-fix-and-waive.toml, evals/secure/07-dependency-upgrade.toml, evals/secure/10-yes-takes-all.toml, evals/secure/11-upgrade-plan.toml |

## Decisions made during the work

- Owner-approved amendment of AC01 (release eval secure/01); tests only for the changed clause.
- No waivers and no forced moves.

## Follow-ups

- Re-run the paid eval secure/01 at the next release eval.

Earlier note: [2026-12-24-skill-secure.md](2026-12-24-skill-secure.md).
