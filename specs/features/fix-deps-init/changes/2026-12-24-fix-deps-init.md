# Change note: Dependency audit, init and validate fixes from the v0.30.0 audit (FIX-DEPS-INIT)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/fix-deps-init/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 12 findings; by severity: blocker 0, major 5, minor 5, nit 2; by lens: security 1, spec-compliance 11; open 0, fixed 11, waived 1. Waived: false-positive 0, accepted-risk 1, wont-fix 0.

## What changed

AC text amended in v0.32 only; the behavior was built and proven by AUDIT-INPUTS (22478195). FIX-DEPS-INIT-AC01: `-r` includes in a requirements file are read, or named in a warning when they cannot be read. The earlier change note `changes/2026-12-21-fix-deps-init.md` covers v0.30.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FIX-DEPS-INIT-AC01 | changed | plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC02 | unchanged | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC03 | unchanged | plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC04 | unchanged | plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC05 | unchanged | plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC06 | unchanged | plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC07 | unchanged | plugin/cli/tests/test_fix_deps_init.py, plugin/cli/tests/test_init.py |

## Decisions made during the work

- FIX-DEPS-INIT-AC01 amended by AUDIT-INPUTS (v0.32 audit input fixes); re-approved by the owner.
- Rebuilt with `--no-behavior-change`: full suite green.
- No new review findings in v0.32. The review totals include the v0.30 findings; F10 (minor) was waived in v0.30 (see Waivers). No forced moves.

## Follow-ups

- None.
