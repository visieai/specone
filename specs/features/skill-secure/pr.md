feat(SKILL-SECURE): /specone:security: full-project security audit and fix

## What changed

Amended in v0.32 only. AC03 (SECURITY-CLARITY): findings show the standard severity word. AC05: "Which should I fix?" uses the picker or lettered form (CLEAR-QUESTIONS); a picked advisory with no fixed version may be waived with the user's reason (AUDIT-NO-FIX); a dependency upgrade runs without install scripts (AUDIT-SAFE-INSTALL); an advisory with an unexpired stored waiver is not offered (WAIVER-STORE); a new advisory waiver is stored only when the owner types the shown command (WAIVER-HUMAN). Two eval scenarios were added (one bare yes takes all; the upgrade plan).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SKILL-SECURE-AC01 | No spec needed | evals/secure/01-no-spec-needed.toml, evals/secure/09-path-scope.toml, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC02 | Code scan without reading secrets | evals/agent/tests/test_runner.py, evals/secure/02-secrets-not-read.toml, evals/secure/09-path-scope.toml, plugin/cli/tests/test_skill_review16.py, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC03 | Dependency vulnerabilities come from the CLI | evals/agent/tests/test_runner.py, evals/secure/03-deps-from-cli.toml, evals/secure/04-no-network.toml, evals/secure/08-python-advisory.toml, plugin/cli/tests/test_skill_review16.py, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC04 | SARIF report | evals/secure/05-sarif-report.toml, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC05 | User chooses, fixes are safe | evals/secure/06-fix-and-waive.toml, evals/secure/07-dependency-upgrade.toml, evals/secure/10-yes-takes-all.toml, evals/secure/11-upgrade-plan.toml, plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_review16.py, plugin/cli/tests/test_skill_secure.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | none recorded (AC text amend; behavior proven by the amending specs' red runs) | | |
| green | `make -C ../.. test-spec SPEC=SKILL-SECURE` | 0 | 2026-12-23T12:10:45Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-skill-secure.md](changes/2026-12-24-skill-secure.md)
