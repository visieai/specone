feat(CLI-INIT): Initialize specone in a project

## What changed

AC text amended in v0.32 only; the behavior was built and proven by the amending specs. `specone init --app NAME=PATH` with a name already in `[[apps]]` at another path warns `app_name_taken` (INPUT-ROBUST, AC03). Init writes the `.gitattributes` merge-driver line for `state.json` (appended to an existing file) and sets the driver in the local git config (STATE-MERGE-AC04, AC02 and AC03). The earlier change note `changes/2026-12-22-cli-init.md` covers v0.31.
- 2026-12-24: amended by INIT-AGENTS-AC03: an existing `AGENTS.md` without the specone section gets it appended between comment lines (code and tests in INIT-AGENTS; this spec's tests updated).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-INIT-AC01 | Detect apps | plugin/cli/tests/test_frontend_ready.py, plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_django_apps.py, plugin/cli/tests/test_init_root_name.py |
| CLI-INIT-AC02 | Write config, knowledge files and AGENTS.md | plugin/cli/tests/test_init.py |
| CLI-INIT-AC03 | Never overwrite | plugin/cli/tests/test_init.py |
| CLI-INIT-AC04 | Common knowledge starter files | plugin/cli/tests/test_init.py |
| CLI-INIT-AC05 | Launcher | evals/install-any-tool/04-dist-submodule-clone.toml, plugin/cli/tests/test_ci_dedup.py, plugin/cli/tests/test_dist.py, plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_nudge.py |
| CLI-INIT-AC06 | Knowledge mode common or app-based | plugin/cli/tests/test_context.py, plugin/cli/tests/test_init.py |
| CLI-INIT-AC07 | Old names are updated after an upgrade | plugin/cli/tests/test_upgrade.py |
| CLI-INIT-AC08 | A package folder inside a Python app is part of that app | plugin/cli/tests/test_init_django_apps.py, plugin/cli/tests/test_stack_drift.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| green | `make -C ../.. test-spec SPEC=CLI-INIT` (in `plugin/cli`) | 0 | 2026-12-23T11:23:07Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-cli-init.md](changes/2026-12-24-cli-init.md)
