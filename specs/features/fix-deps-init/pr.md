feat(FIX-DEPS-INIT): Dependency audit, init and validate fixes from the v0.30.0 audit

## What changed

AC text amended in v0.32 only; the behavior was built and proven by AUDIT-INPUTS (22478195). FIX-DEPS-INIT-AC01: `-r` includes in a requirements file are read, or named in a warning when they cannot be read. The earlier change note `changes/2026-12-21-fix-deps-init.md` covers v0.30.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FIX-DEPS-INIT-AC01 | Hash-pinned requirements files are read | plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC02 | Direct non-registry dependencies stay private | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC03 | init handles non-BMP names and deep settings JSON | plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC04 | A cut-off OSV reply reads as "cannot reach" | plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC05 | App names and paths cannot leave the project | plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC06 | A spec that names two apps gets a warning | plugin/cli/tests/test_fix_deps_init.py |
| FIX-DEPS-INIT-AC07 | Generated reports are not committed | plugin/cli/tests/test_fix_deps_init.py, plugin/cli/tests/test_init.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-23T10:08:18Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |
| verify | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-24T00:51:22Z |

## Review

Review: 12 findings; by severity: blocker 0, major 5, minor 5, nit 2; by lens: security 1, spec-compliance 11; open 0, fixed 11, waived 1. Waived: false-positive 0, accepted-risk 1, wont-fix 0.

## Waivers

| ID | Slug | Type | Reason | By |
|---|---|---|---|---|
| F10 | uv-no-source-walk-change-undocumented | accepted-risk | accepted in review | akmamun (2026-12-21T13:40:25Z) |

F10 was waived in v0.30; nothing new was waived in v0.32.

## Change note

[changes/2026-12-24-fix-deps-init.md](changes/2026-12-24-fix-deps-init.md)
