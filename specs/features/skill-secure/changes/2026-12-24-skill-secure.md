# Change note: /specone:security: full-project security audit and fix (SKILL-SECURE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/skill-secure/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

Amended in v0.32 only. AC03 (SECURITY-CLARITY): findings show the standard severity word. AC05: "Which should I fix?" uses the picker or lettered form (CLEAR-QUESTIONS); a picked advisory with no fixed version may be waived with the user's reason (AUDIT-NO-FIX); a dependency upgrade runs without install scripts (AUDIT-SAFE-INSTALL); an advisory with an unexpired stored waiver is not offered (WAIVER-STORE); a new advisory waiver is stored only when the owner types the shown command (WAIVER-HUMAN). Two eval scenarios were added (one bare yes takes all; the upgrade plan).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SKILL-SECURE-AC01 | unchanged | evals/secure/01-no-spec-needed.toml, evals/secure/09-path-scope.toml, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC02 | unchanged | evals/agent/tests/test_runner.py, evals/secure/02-secrets-not-read.toml, evals/secure/09-path-scope.toml, plugin/cli/tests/test_skill_review16.py, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC03 | changed | evals/agent/tests/test_runner.py, evals/secure/03-deps-from-cli.toml, evals/secure/04-no-network.toml, evals/secure/08-python-advisory.toml, plugin/cli/tests/test_skill_review16.py, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC04 | unchanged | evals/secure/05-sarif-report.toml, plugin/cli/tests/test_skill_secure.py |
| SKILL-SECURE-AC05 | changed | evals/secure/06-fix-and-waive.toml, evals/secure/07-dependency-upgrade.toml, evals/secure/10-yes-takes-all.toml, evals/secure/11-upgrade-plan.toml, plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_review16.py, plugin/cli/tests/test_skill_secure.py |

## Decisions made during the work

- Owner approvals of CLEAR-QUESTIONS, SECURITY-CLARITY, AUDIT-NO-FIX, AUDIT-SAFE-INSTALL, WAIVER-STORE and WAIVER-HUMAN: AC03 and AC05 amended.
- Waivers: none. Forced moves: none.

## Follow-ups

- None.
